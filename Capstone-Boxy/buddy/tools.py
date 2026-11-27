"""The tools the AI agent can call. Each tool is a safe, validated robot skill.

The model never touches servos directly. It picks a tool and arguments, the
toolbox validates them, Body applies the safety rules, and a JSON result goes
back to the model so it can decide the next step.
"""

from __future__ import annotations

import json
import logging
import random
import time
from typing import Any, Protocol
from collections.abc import Callable

from .body import SOUNDS, WALK_DIRECTIONS, Body, SafetyStop
from .config import Settings
from .events import EventBus
from .eyes import COLORS, Eyes
from .knowledge import KnowledgeError, Notebook, get_weather, now_info
from .llm import ChatModel, LLMError
from .mood import Mood
from .tricks import TrickError, TrickStore

log = logging.getLogger("buddy.tools")


class Voice(Protocol):
    def say(self, text: str) -> None: ...


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required, "additionalProperties": False},
    }}


class Toolbox:
    def __init__(self, settings: Settings, body: Body, eyes: Eyes | None, model: ChatModel,
                 tricks: TrickStore, voice: Voice, bus: EventBus, mood: Mood | None = None) -> None:
        self.s = settings
        self.mood = mood or Mood()
        self.last_spoken = ""
        self.notebook = Notebook(settings.data_dir / "notebook.json")
        self.scheduler: Callable[[float, str], None] | None = None  # set by the app
        self.body = body
        self.eyes = eyes
        self.model = model
        self.tricks = tricks
        self.voice = voice
        self.bus = bus
        self._handlers: dict[str, Callable[..., dict[str, Any]]] = {
            "say": self.say,
            "do_move": self.do_move,
            "walk": self.walk,
            "look": self.look,
            "get_status": self.get_status,
            "describe_view": self.describe_view,
            "find_color": self.find_color,
            "scan_for_color": self.scan_for_color,
            "approach_color": self.approach_color,
            "create_trick": self.create_trick,
            "do_trick": self.do_trick,
            "list_tricks": self.list_tricks,
            "play_sound": self.play_sound,
            "look_at_person": self.look_at_person,
            "guard_room": self.guard_room,
            "get_weather": self.weather,
            "get_date_time": self.date_time,
            "remember": self.remember,
            "forget": self.forget,
            "dance": self.dance,
            "watch_me": self.watch_me,
            "set_reminder": self.set_reminder,
            "take_selfie": self.take_selfie,
            "paw": self.paw,
            "zoomies": self.zoomies,
            "play_dead": self.play_dead,
            "crazy_mode": self.crazy_mode,
        }

    # ------------------------------------------------------------------ schemas
    def schemas(self) -> list[dict[str, Any]]:
        actions = self.body.available_actions()
        step_schema = {"type": "object", "description": (
            "One thing per step, for example {\"action\": \"wag tail\"}, {\"look\": {\"yaw\": 30, \"pitch\": 10}}, "
            "{\"sound\": \"woohoo\"}, {\"light\": \"red\"} or {\"wait\": 0.5}.")}
        return [
            _fn("say", "Speak a short sentence out loud right now, e.g. to narrate what you are doing.",
                {"text": {"type": "string", "description": "One or two short sentences."}}, ["text"]),
            _fn("do_move", "Perform one built-in body move or trick.",
                {"name": {"type": "string", "enum": actions}}, ["name"]),
            _fn("walk", "Walk or turn. Forward walking stops automatically before obstacles.",
                {"direction": {"type": "string", "enum": list(WALK_DIRECTIONS)},
                 "steps": {"type": "integer", "minimum": 1, "maximum": self.s.max_walk_steps_per_call}},
                ["direction", "steps"]),
            _fn("look", "Point the head. yaw: +left / -right (-80..80). pitch: +up / -down (-40..20).",
                {"yaw": {"type": "number"}, "pitch": {"type": "number"}}, ["yaw", "pitch"]),
            _fn("get_status", "Read battery voltage, ultrasonic distance ahead (cm) and head direction.", {}, []),
            _fn("describe_view", "Take a photo with the nose camera and get a description of it.",
                {"question": {"type": "string", "description": "What to look for or ask about the photo."}},
                ["question"]),
            _fn("find_color", "Check if an object of a color is visible right now, where you are looking.",
                {"color": {"type": "string", "enum": list(COLORS)}}, ["color"]),
            _fn("scan_for_color", "Turn the head left and right searching for an object of a color.",
                {"color": {"type": "string", "enum": list(COLORS)}}, ["color"]),
            _fn("approach_color", "Turn toward and walk up to a visible object of a color, then stop near it. "
                "Use after scan_for_color found it.",
                {"color": {"type": "string", "enum": list(COLORS)}}, ["color"]),
            _fn("create_trick", "Invent and save a new named trick from safe steps, so it can be repeated later.",
                {"name": {"type": "string"},
                 "steps": {"type": "array", "items": step_schema, "minItems": 1, "maxItems": 12}},
                ["name", "steps"]),
            _fn("do_trick", "Perform a saved trick by name.", {"name": {"type": "string"}}, ["name"]),
            _fn("list_tricks", "List the names of saved tricks.", {}, []),
            _fn("play_sound", "Play a dog sound.", {"name": {"type": "string", "enum": list(SOUNDS)}}, ["name"]),
            _fn("look_at_person", "Find a person's face with the camera and turn the head to look at them "
                "(eye contact). Use when greeting or talking to someone.", {}, []),
            _fn("guard_room", "Guard mode: sit still and watch. If someone walks up, bark, take their photo "
                "and describe them. Ends after the time limit, when petted, or when STOP is pressed.",
                {"minutes": {"type": "number", "minimum": 0.5, "maximum": self.s.max_guard_minutes}},
                ["minutes"]),
            _fn("get_weather", "Current weather and today's forecast for a city (live data).",
                {"city": {"type": "string", "description": "City name, e.g. Houston"}}, ["city"]),
            _fn("get_date_time", "Today's date and the current local time.", {}, []),
            _fn("remember", "Save a fact someone asks you to remember (their name, a favorite thing, a reminder).",
                {"fact": {"type": "string", "description": "One short sentence, e.g. 'Trilok likes cricket'"}},
                ["fact"]),
            _fn("forget", "Forget remembered facts that contain these words.",
                {"words": {"type": "string"}}, ["words"]),
            _fn("dance", "Do a fun dance in place (no walking) with lights and sounds.",
                {"seconds": {"type": "integer", "minimum": 5, "maximum": 30}}, ["seconds"]),
            _fn("watch_me", "Follow a person's face with your head for some seconds, like a curious dog.",
                {"seconds": {"type": "integer", "minimum": 5, "maximum": 60}}, ["seconds"]),
            _fn("set_reminder", "Remind someone of something later: you will bark and say the message.",
                {"minutes": {"type": "number", "minimum": 0.1, "maximum": 120},
                 "message": {"type": "string", "description": "What to say, e.g. 'Time to stretch!'"}},
                ["minutes", "message"]),
            _fn("take_selfie", "Look at the people in front of you, take a photo and describe it in a fun way.",
                {}, []),
            _fn("paw", "Lift a FRONT paw while sitting. Use for: raise/lift your left or right leg or paw, "
                "shake hands, wave, give a high five. style: raise = hold it up, wave = wave it, high_five.",
                {"side": {"type": "string", "enum": ["left", "right"]},
                 "style": {"type": "string", "enum": ["raise", "wave", "high_five"]},
                 "seconds": {"type": "number", "minimum": 0.5, "maximum": 5}},
                ["side", "style"]),
            _fn("zoomies", "Get the zoomies: spin around in place left and right, barking with flashing lights.",
                {}, []),
            _fn("play_dead", "Dramatically play dead (collapse, snore), then jump back up: 'just kidding!'", {}, []),
            _fn("crazy_mode", "The big party routine: lights, howl, push-ups, both paws, spins and a dance. "
                "Use when asked to do something crazy, wild or amazing.", {}, []),
        ]

    # ------------------------------------------------------------------ dispatch
    def call(self, name: str, raw_args: str | dict[str, Any] | None) -> str:
        started = time.monotonic()
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) and raw_args.strip() else (raw_args or {})
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
            handler = self._handlers.get(name)
            if handler is None:
                raise ValueError(f"no tool named '{name}'")
            result = {"ok": True, **handler(**args)}
        except SafetyStop as exc:
            result = {"ok": False, "safety_stop": str(exc)}
        except (TrickError, ValueError, TypeError) as exc:
            result = {"ok": False, "error": str(exc)}
        except LLMError as exc:
            result = {"ok": False, "error": f"cloud problem: {exc}"}
        except Exception as exc:  # a hardware hiccup must not crash the demo
            log.exception("tool %s failed", name)
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        result["seconds"] = round(time.monotonic() - started, 2)
        self.bus.publish("tool_result", tool=name, result=result)
        return json.dumps(result)

    # ------------------------------------------------------------------ tools
    def say(self, text: str) -> dict[str, Any]:
        text = str(text).strip()[:400]
        self.last_spoken = text
        self.bus.publish("speech", text=text)
        self.body.set_light("pink", "speak")
        try:
            self.voice.say(text)
        finally:
            self.body.set_light("cyan")
        return {"spoken": True}

    def do_move(self, name: str) -> dict[str, Any]:
        self.body.do_action(name)
        return {"done": name}

    def walk(self, direction: str, steps: int) -> dict[str, Any]:
        result = self.body.walk(direction, steps)
        self.mood.walked(result["steps_done"])
        return result

    def look(self, yaw: float, pitch: float) -> dict[str, Any]:
        return self.body.look(yaw, pitch)

    def get_status(self) -> dict[str, Any]:
        return self.body.status()

    def describe_view(self, question: str) -> dict[str, Any]:
        if self.eyes is None:
            return {"description": "My camera is turned off right now."}
        return self._photo(question, kind="view",
                           simulated="A classroom with desks, people watching, and a red ball on the floor to my left.")

    def _photo(self, question: str, kind: str, simulated: str) -> dict[str, Any]:
        """Take a photo, have the vision model describe it, and show both on the dashboard."""
        assert self.eyes is not None
        path = self.s.data_dir / "snapshots" / f"{kind}_{int(time.time() * 1000)}.jpg"
        saved = self.eyes.snapshot(path)
        if saved is None:  # mock mode or a camera failure: be honest about it
            description = f"(simulated camera) {simulated}"
            self.bus.publish("photo", photo_type=kind, file=None, description=description)
            return {"description": description, "simulated": True}
        prompt = (f"You are the eyes of a small robot dog standing on the floor. {question} "
                  "Answer in at most two short sentences. Only describe what is clearly visible.")
        description = self.model.describe_image(saved.read_bytes(), prompt)
        self.bus.publish("photo", photo_type=kind, file=saved.name, description=description)
        return {"description": description, "photo": saved.name}

    def find_color(self, color: str) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        obs = self.eyes.find_color(color)
        self.bus.publish("vision", color=color, **obs)
        return obs

    def scan_for_color(self, color: str) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        for yaw in self.s.scan_yaws:
            self.body.look(yaw, self.s.scan_pitch)
            obs = self.eyes.find_color(color)
            self.bus.publish("vision", color=color, head_yaw=yaw, **obs)
            if obs["found"]:
                side = "straight ahead" if abs(yaw) < 15 else ("to my left" if yaw > 0 else "to my right")
                return {"found": True, "head_yaw": yaw, "where": side, **obs}
        self.body.look(0, 0)
        return {"found": False, "searched_yaws": list(self.s.scan_yaws)}

    def approach_color(self, color: str) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        s = self.s
        # 1. turn the body to face where the head is looking, then center the head
        if abs(self.body.head_yaw) >= s.turn_degrees_per_step / 2:
            turns = max(1, round(abs(self.body.head_yaw) / s.turn_degrees_per_step))
            direction = "turn_left" if self.body.head_yaw > 0 else "turn_right"
            self.body.look(0, s.scan_pitch)
            self.body.walk(direction, min(turns, s.max_walk_steps_per_call))
        else:
            self.body.look(0, s.scan_pitch)
        # 2. closed loop: keep the object centered and step toward it
        steps_taken, lost_count = 0, 0
        first_distance: float | None = None
        last_turn: str | None = None  # detects left-right wobbling when one turn overshoots
        while steps_taken < s.max_approach_steps:
            obs = self.eyes.find_color(color)
            dist = self.body.distance_cm()
            if first_distance is None:
                first_distance = dist
            self.bus.publish("vision", color=color, distance_cm=dist, **obs)
            if not obs["found"]:
                lost_count += 1
                if lost_count >= 3:
                    return {"arrived": False, "reason": "lost sight of it", "steps": steps_taken}
                continue
            lost_count = 0
            close_by_eye = obs["width_px"] >= s.arrive_width_px
            close_by_sonar = dist is not None and dist <= s.arrive_distance_cm
            if close_by_eye or close_by_sonar:
                return {"arrived": True, "steps": steps_taken, "final_distance_cm": dist,
                        "start_distance_cm": first_distance, "width_px": obs["width_px"]}
            wanted: str | None = None
            if obs["x_offset"] > s.center_tolerance_px:
                wanted = "turn_right"
            elif obs["x_offset"] < -s.center_tolerance_px:
                wanted = "turn_left"
            if wanted and last_turn and wanted != last_turn:
                wanted = None  # the last turn overshot: the object is as centered as turning can get
            if wanted:
                self.body.walk(wanted, 1)
                last_turn = wanted
            else:
                last_turn = None
                far = obs["width_px"] < s.arrive_width_px / 3
                result = self.body.walk("forward", 3 if far else 1)  # bigger strides while far away
                if "stopped_for_obstacle_cm" in result:
                    return {"arrived": True, "steps": steps_taken, "note": "stopped by the obstacle sensor",
                            "final_distance_cm": result["stopped_for_obstacle_cm"],
                            "start_distance_cm": first_distance}
            steps_taken += 1
        return {"arrived": False, "reason": "step limit reached", "steps": steps_taken}

    def look_at_person(self, scan: bool = True) -> dict[str, Any]:
        """Find a face (optionally scanning), then nudge the head until it is centered."""
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        yaw, pitch = self.body.head_yaw, max(self.body.head_pitch, 0)
        obs = self.eyes.find_face()
        if not obs["found"] and not scan:
            return {"found": False}
        if not obs["found"]:
            for scan_yaw in (0, 40, -40):
                self.body.look(scan_yaw, 20)  # faces are above a small dog: look up
                obs = self.eyes.find_face()
                if obs["found"]:
                    yaw, pitch = scan_yaw, 10
                    break
            else:
                self.body.look(0, 0)
                return {"found": False}
        for _ in range(4):  # small corrections, like SunFounder's face_track example
            if abs(obs["x_offset"]) < 40 and abs(obs["y_offset"]) < 40:
                break
            yaw -= obs["x_offset"] / 12      # about 12 px per degree on the 640 px frame
            pitch -= obs["y_offset"] / 16
            looked = self.body.look(yaw, pitch)
            yaw, pitch = looked["yaw"], looked["pitch"]
            obs = self.eyes.find_face()
            if not obs["found"]:
                break
        self.bus.publish("vision", target="person", **obs)
        return {"found": True, "people": obs.get("people", 1), "head": {"yaw": self.body.head_yaw,
                                                                       "pitch": self.body.head_pitch}}

    def guard_room(self, minutes: float) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("Guard mode needs my camera.")
        minutes = max(0.5, min(float(minutes), self.s.max_guard_minutes))
        self.body.do_action("sit")
        self.body.look(0, 5)
        time.sleep(0.5)
        baseline = self.body.distance_cm()
        self.bus.publish("guard", state="on", minutes=minutes, baseline_cm=baseline)
        self.body.set_light("blue", "breath")
        armed_at = time.monotonic() + self.s.guard_arm_s  # lets the presenter step out of view
        end = armed_at + minutes * 60
        alerts: list[str] = []
        last_alert = 0.0
        ended = "time limit"
        try:
            while time.monotonic() < end:
                if self.body.stop_event.is_set():
                    ended = "stopped by operator"
                    break
                if self.body.touch() in ("R", "RS"):
                    ended = "petted by owner"
                    break
                if time.monotonic() < armed_at:
                    time.sleep(0.2)
                    continue
                d = self.body.distance_cm()
                face = self.eyes.find_face()
                approached = (d is not None and d < self.s.guard_trigger_cm
                              and (baseline is None or d < baseline - 20))
                if (approached or face["found"]) and time.monotonic() - last_alert > self.s.guard_cooldown_s:
                    last_alert = time.monotonic()
                    reason = "face seen" if face["found"] else f"something {d:.0f} cm away"
                    self.body.set_light("red", "boom")
                    self.body.play_sound("single_bark_2")
                    seen = self._photo("Describe the person or thing that just came close to you.",
                                       kind="alert", simulated="A student walking up to me and waving.")
                    alerts.append(seen["description"])
                    self.bus.publish("alert", reason=reason, description=seen["description"],
                                     photo=seen.get("photo"))
                    self.say("Intruder alert! " + seen["description"].removeprefix("(simulated camera) "))
                    self.body.set_light("blue", "breath")
                    if len(alerts) >= self.s.guard_max_alerts:
                        ended = f"{len(alerts)} alerts"
                        break
                time.sleep(0.3)
        finally:
            self.bus.publish("guard", state="off", alerts=len(alerts), ended=ended)
            self.body.set_light("cyan")
        return {"alerts": len(alerts), "what_i_saw": alerts[-3:], "ended": ended}

    def weather(self, city: str) -> dict[str, Any]:
        try:
            return get_weather(city, self.s.request_timeout_s)
        except KnowledgeError as exc:
            raise ValueError(str(exc)) from exc

    def date_time(self) -> dict[str, Any]:
        return now_info(self.s.timezone)

    def remember(self, fact: str) -> dict[str, Any]:
        try:
            count = self.notebook.remember(fact)
        except KnowledgeError as exc:
            raise ValueError(str(exc)) from exc
        self.bus.publish("mode", text=f"Remembered: {fact}")
        return {"remembered": fact, "facts_stored": count}

    def forget(self, words: str) -> dict[str, Any]:
        return {"forgot": self.notebook.forget(words)}

    def dance(self, seconds: int) -> dict[str, Any]:
        seconds = max(5, min(int(seconds), 30))
        moves = [m for m in ("wag tail", "nod", "shake head", "twist body", "feet shake", "high five",
                             "stretch", "push up", "howling") if m in self.body.available_actions()]
        colors = ["red", "yellow", "green", "cyan", "blue", "purple", "pink"]
        self.body.play_sound("woohoo")
        end = time.monotonic() + seconds
        done: list[str] = []
        while time.monotonic() < end:
            self.body.set_light(random.choice(colors), "boom")
            move = random.choice(moves)
            self.body.do_action(move)
            self.body.look(random.choice([-30, 0, 30]), random.choice([0, 10]))
            done.append(move)
        self.body.look(0, 0)
        self.body.set_light("cyan")
        self.mood.walked(len(done))  # dancing is tiring too
        return {"danced_seconds": seconds, "moves": done}

    def watch_me(self, seconds: int) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        seconds = max(5, min(int(seconds), 60))
        end = time.monotonic() + seconds
        yaw, pitch = self.body.head_yaw, max(self.body.head_pitch, 0)
        seen = 0
        while time.monotonic() < end:
            if self.body.stop_event.is_set():
                break
            obs = self.eyes.find_face()
            if obs["found"]:
                seen += 1
                yaw -= obs["x_offset"] / 15  # gentle steps so the head follows smoothly
                pitch -= obs["y_offset"] / 20
                looked = self.body.look(yaw, pitch)
                yaw, pitch = looked["yaw"], looked["pitch"]
        self.body.look(0, 0)
        return {"watched_seconds": seconds, "saw_a_face": seen > 0}

    def set_reminder(self, minutes: float, message: str) -> dict[str, Any]:
        if self.scheduler is None:
            raise ValueError("Reminders are not available right now.")
        minutes = max(0.1, min(float(minutes), 120.0))
        message = str(message).strip()[:200] or "Here is your reminder!"
        self.scheduler(minutes * 60, message)
        self.bus.publish("mode", text=f"Reminder set for {minutes:g} min: {message}")
        return {"reminder_in_minutes": minutes, "message": message}

    def take_selfie(self) -> dict[str, Any]:
        if self.eyes is None:
            raise SafetyStop("My camera is turned off.")
        self.look_at_person(scan=True)
        self.body.play_sound("woohoo")
        return self._photo("Describe the people in this photo in a fun, kind way: how many, what they are "
                           "doing, any smiles.", kind="selfie",
                           simulated="Two students smiling and waving at the camera.")

    def paw(self, side: str, style: str = "raise", seconds: float = 2.0) -> dict[str, Any]:
        return self.body.paw(side, style, seconds)

    def zoomies(self) -> dict[str, Any]:
        colors = ["red", "yellow", "green", "cyan", "blue", "purple"]
        self.body.play_sound("woohoo")
        for i, direction in enumerate(("turn_left", "turn_right", "turn_left")):
            self.body.set_light(colors[i % len(colors)], "boom")
            self.body.walk(direction, 4)
            self.body.play_sound("single_bark_2")
        self.body.set_light("cyan")
        self.mood.walked(12)
        return {"zoomies": "done", "spins": 3}

    def play_dead(self) -> dict[str, Any]:
        self.body.do_action("surprise")
        self.body.play_sound("confused_2")
        self.body.do_action("lie")
        self.body.set_light(None)
        self.body.do_action("doze off")
        self.body.play_sound("snoring")
        time.sleep(2.5)
        self.body.set_light("cyan")
        self.body.do_action("stretch")
        self.say("Just kidding! I'm alive!")
        return {"played_dead": True}

    def crazy_mode(self) -> dict[str, Any]:
        self.say("Crazy mode activated!")
        done: list[str] = []
        for color, step in [("red", lambda: self.body.do_action("howling")),
                            ("yellow", lambda: self.body.do_action("push up")),
                            ("green", lambda: self.body.paw("right", "high_five")),
                            ("blue", lambda: self.body.paw("left", "wave", 1.5)),
                            ("purple", lambda: self.body.do_action("twist body")),
                            ("pink", lambda: self.zoomies()),
                            ("orange", lambda: self.dance(8))]:
            self.body.set_light(color, "boom")
            step()
            done.append(color)
        self.body.play_sound("woohoo")
        self.body.do_action("wag tail")
        self.body.set_light("cyan")
        return {"crazy_mode": "complete", "parts": len(done)}

    def create_trick(self, name: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
        key, clean = self.tricks.save(name, steps, self.body.available_actions())
        self.bus.publish("trick_saved", name=key, steps=clean)
        return {"saved": key, "steps": len(clean)}

    def do_trick(self, name: str) -> dict[str, Any]:
        steps = self.tricks.get(name)
        for step in steps:
            (kind, value), = step.items()
            match kind:
                case "action":
                    self.body.do_action(value)
                case "look":
                    self.body.look(value["yaw"], value["pitch"])
                case "sound":
                    self.body.play_sound(value)
                case "light":
                    self.body.set_light(value)
                case "wait":
                    time.sleep(float(value))
        return {"performed": name, "steps": len(steps)}

    def list_tricks(self) -> dict[str, Any]:
        return {"tricks": self.tricks.names()}

    def play_sound(self, name: str) -> dict[str, Any]:
        self.body.play_sound(name)
        return {"played": name}
