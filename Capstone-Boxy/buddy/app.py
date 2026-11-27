"""Buddy's runtime: wires the parts together and runs one job at a time.

Inputs (all feed one job queue, so the body never gets two orders at once):
- wake word "hey boxy" (then Whisper hears the command)
- terminal keys: 1-6 scenes, f1-f6 scripted fallbacks, Enter = talk, s = stop, q = quit
- dashboard buttons and text box
- petting the head (touch sensors)
"""

from __future__ import annotations

import json
import logging
import queue
import random
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

from .agent import Agent
from .audio import clean_transcript
from .body import Body
from .config import KeyProblem, Settings, load_openai_key, mask_key
from .dashboard import Dashboard
from .events import EventBus
from .eyes import Eyes
from .llm import ChatModel, OpenAIClient, ScriptedModel
from .mood import Mood
from .scenes import SCENES
from .tools import Toolbox
from .tricks import TrickStore
from .tunnel import QuickTunnel, TunnelError

log = logging.getLogger("buddy.app")

LIKED_TOUCH = {"R", "RS"}     # front pat, front-to-back stroke
DISLIKED_TOUCH = {"LS"}       # back-to-front stroke
CLOUD_FAILURE_PREFIX = "My cloud brain is not answering"
# Tools the dashboard's Move pad may run directly, with no AI in between.
DIRECT_TOOLS = {"walk", "do_move", "look", "paw", "dance", "zoomies", "play_dead", "crazy_mode",
                "play_sound", "take_selfie", "watch_me", "describe_view", "get_weather"}


@dataclass(frozen=True)
class Job:
    kind: str                  # text | scene | fallback | talk | touch | fidget | sleep
    text: str = ""


class Buddy:
    def __init__(self, mock: bool = False, voice: bool = True, mic: bool = True,
                 camera: bool = True, ai: bool = True, settings: Settings | None = None,
                 public: bool = False) -> None:
        self.s = settings or Settings()
        self.public = public
        self.tunnel: QuickTunnel | None = None
        self.s.ensure_dirs()
        self.mock = mock
        self.bus = EventBus(self.s.data_dir / "logs" / f"session_{time.strftime('%Y%m%d_%H%M%S')}.jsonl")
        self.jobs: queue.Queue[Job] = queue.Queue()
        self.busy = threading.Event()
        self.running = threading.Event()
        self.ai = ai

        # brain
        if ai:
            key = load_openai_key()
            print(f"OpenAI key loaded ({mask_key(key)})")
            self.model: ChatModel = OpenAIClient(key, self.s.chat_model, self.s.vision_model,
                                                 self.s.transcribe_model, self.s.request_timeout_s,
                                                 self.s.max_retries)
        else:
            self.model = ScriptedModel([])

        # body, eyes, voice, ears
        if mock:
            from .mock import MockBody, MockEyes, PrintVoice
            self.body: Body = MockBody(self.s, self.bus, auto_visitor=True)
            self.eyes: Eyes | None = MockEyes(self.body) if camera else None  # type: ignore[arg-type]
            self.voice: Any = PrintVoice(self.bus)
            self.ears = None
        else:
            from .body import RealBody
            self.body = RealBody(self.s, self.bus)
            self.eyes = None
            if camera:
                from .eyes import RealEyes
                self.eyes = RealEyes()
            if voice:
                from .audio import PiperVoice
                self.voice = PiperVoice(self.s, self.bus)
            else:
                from .mock import PrintVoice
                self.voice = PrintVoice(self.bus)
            self.ears = None
            if mic and ai:
                from .audio import Ears
                self.ears = Ears(self.s, self.model, self.bus)

        self.tricks = TrickStore(self.s.data_dir / "tricks.json")
        self.mood = Mood()
        self.idle_behaviors = self.s.idle_behaviors
        self.last_voice: tuple[int, float] | None = None  # (direction, when) of the latest loud sound
        self.toolbox = Toolbox(self.s, self.body, self.eyes, self.model, self.tricks, self.voice, self.bus,
                               mood=self.mood)
        self.toolbox.scheduler = self.schedule_reminder
        self.agent = Agent(self.s, self.model, self.toolbox, self.bus)
        self.dashboard = Dashboard(
            self.bus, self.s.dashboard_port, self.s.camera_stream_port,
            on_command=lambda text: self.submit(Job("text", text)),
            on_scene=lambda key: self.submit(Job("scene", key)),
            on_talk=lambda: self.submit(Job("talk")),
            on_stop=self.stop_now,
            snapshot_dir=self.s.data_dir / "snapshots",
            require_token=self.s.require_token,
            on_idle=self.toggle_idle,
            robot_name=self.s.name,
            on_action=lambda tool, args, label="": self.submit(
                Job("tool", json.dumps({"tool": tool, "args": args, "label": label}))),
            fixed_token=self.s.dashboard_token,
        )

    # ------------------------------------------------------------------ control
    def submit(self, job: Job) -> None:
        if self.busy.is_set() and job.kind == "touch":
            return  # ignore petting while busy
        self.jobs.put(job)
        if self.ears:
            self.ears.stop()  # free the mic from the wake-word listener

    def toggle_idle(self) -> None:
        self.idle_behaviors = not self.idle_behaviors
        self.bus.publish("mode", text=f"Idle moves {'ON' if self.idle_behaviors else 'OFF'}",
                         idle_behaviors=self.idle_behaviors)

    def stop_now(self) -> None:
        self.body.emergency_stop()
        # drop anything waiting so the robot does not start the next job
        while not self.jobs.empty():
            try:
                self.jobs.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------------ jobs
    def _speak(self, text: str) -> None:
        if not text:
            return
        if self.toolbox.last_spoken and _same(text, self.toolbox.last_spoken):
            return  # the agent already said this with the say tool
        self.toolbox.say(text)

    def _face_speaker(self) -> None:
        """Turn the head toward the voice that said "hey buddy", then make eye contact."""
        heard = self.last_voice
        yaw = self.body.yaw_for_sound(heard[0]) if heard and time.monotonic() - heard[1] < 4 else None
        if yaw is not None:
            self.bus.publish("mode", text=f"Heard you from {heard[0]} degrees, turning to look")
            self.body.look(yaw, 10)
        if self.eyes:
            try:
                self.toolbox.look_at_person(scan=False)
            except Exception:
                log.exception("eye contact failed")

    def _maybe_follow_up(self, answer: str, job: Job) -> None:
        """If Boxy asked a question, listen for the answer without needing the wake word."""
        if not self.ears or not answer.rstrip().endswith("?"):
            return
        count = int(job.text.removeprefix("followup") or 0) + 1 if job.text.startswith("followup") else 1
        if count <= self.s.max_followups:
            self.submit(Job("talk", f"followup{count}"))

    def schedule_reminder(self, seconds: float, message: str) -> None:
        timer = threading.Timer(seconds, lambda: self.submit(Job("reminder", message)))
        timer.daemon = True
        timer.start()

    def _wake_from_nap(self) -> None:
        self.bus.publish("mode", text=f"{self.s.name} woke up from a nap")
        self.toolbox.call("do_move", {"name": "stretch"})
        self._speak(random.choice(["Huh? Oh! I was napping. I'm awake now!",
                                   "Yawn! Sorry, I dozed off. What's up?"]))

    def handle(self, job: Job) -> None:
        self.body.stop_event.clear()
        if job.kind not in ("fidget", "sleep", "greet", "reminder"):
            if self.mood.interacted():
                self._wake_from_nap()
            self._publish_mood(force=True)
        self.body.set_light("yellow", "listen")
        match job.kind:
            case "text":
                if not self.ai:
                    self._speak("My AI brain is switched off. Use the demo scenes.")
                    return
                answer = self.agent.run_safely(job.text)
                self._speak(answer)
                self._maybe_follow_up(answer, job)
            case "tool":
                request = json.loads(job.text)
                tool = request.get("tool", "")
                if tool not in DIRECT_TOOLS:
                    self.bus.publish("error", where="move pad", message=f"'{tool}' is not allowed from the Move pad")
                    return
                args = request.get("args") or {}
                self.bus.publish("heard", text=f"Move pad: {request.get('label') or tool}")
                self.bus.publish("tool_call", step=1, tool=tool, args=args)
                result = json.loads(self.toolbox.call(tool, args))
                if tool in ("describe_view", "take_selfie") and result.get("description"):
                    self._speak(result["description"].removeprefix("(simulated camera) "))
                self.bus.publish("answer", text="Done!" if result.get("ok") else
                                 f"Could not do that: {result.get('safety_stop') or result.get('error')}")
            case "reminder":
                self.toolbox.call("play_sound", {"name": "single_bark_1"})
                self._speak(f"Reminder! {job.text}")
            case "scene":
                scene = SCENES.get(job.text)
                if scene is None:
                    return
                self.bus.publish("mode", text=f"Scene {scene.key}: {scene.title}")
                answer = self.agent.run_safely(scene.prompt, force_tool=True) if self.ai else ""
                if not self.ai or answer.startswith(CLOUD_FAILURE_PREFIX):
                    answer = self.agent.run_script(scene.fallback, scene.fallback_closing)
                self._speak(answer)
            case "fallback":
                scene = SCENES.get(job.text)
                if scene:
                    self.bus.publish("mode", text=f"Scripted scene {scene.key}: {scene.title}")
                    self._speak(self.agent.run_script(scene.fallback, scene.fallback_closing))
            case "talk":
                if not self.ears:
                    self.bus.publish("mode", text="No microphone in this mode. Type the command instead.")
                    return
                followup = job.text.startswith("followup")
                if job.text == "wake":
                    self._face_speaker()
                if followup:
                    self.body.set_light("green", "listen")  # green = "I'm listening for your answer"
                    self.bus.publish("mode", text="Listening for your answer (no wake word needed)")
                else:
                    self._speak("Yes?")
                time.sleep(0.3)  # let his own voice fade so the mic doesn't record it
                text = self.ears.listen_command()
                if text:
                    answer = self.agent.run_safely(text)
                    self._speak(answer)
                    self._maybe_follow_up(answer, job)
                elif not followup:
                    self._speak("Sorry, I didn't catch that.")
            case "touch":
                self.bus.publish("touch", style=job.text)
                self.mood.petted(job.text in LIKED_TOUCH)
                if job.text in LIKED_TOUCH:
                    self.toolbox.call("play_sound", {"name": "pant"})
                    self.toolbox.call("do_move", {"name": "wag tail"})
                    self._speak(random.choice(["That feels nice!", "Hehe, more please!", "I love head pats."]))
                else:
                    self.toolbox.call("do_move", {"name": "shake head"})
                    self._speak(random.choice(["Hey, wrong direction!", "Not like that, silly!"]))
            case "greet":
                # never say the wake word out loud: the mic would hear it and wake him up
                self._speak(f"Hi, I'm {self.s.name}. Call my name when you need me.")
            case "fidget":
                tool, args = random.choice([
                    ("do_move", {"name": "wag tail"}),
                    ("look", {"yaw": random.choice([-45, 45]), "pitch": 10}),
                    ("do_move", {"name": "think"}),
                    ("play_sound", {"name": "pant"}),
                    ("do_move", {"name": "shake head"}),
                ])
                self.bus.publish("mode", text=f"(idle) {self.s.name} is fidgeting")
                self.toolbox.call(tool, args)
                if tool == "look":
                    self.body.look(0, 0)
            case "sleep":
                self.toolbox.call("do_move", {"name": "doze off"})
                self.mood.fell_asleep()
                self.bus.publish("mode", text=f"{self.s.name} fell asleep. "
                                 f"Pet him or say hey {self.s.name} to wake him.")
                self.body.set_light("purple", "breath")
                self._publish_mood(force=True)
                return
        self._publish_mood(force=True)
        self.body.set_light("cyan")

    # ------------------------------------------------------------------ threads
    def _worker(self) -> None:
        while self.running.is_set():
            try:
                job = self.jobs.get(timeout=0.2)
            except queue.Empty:
                continue
            self.busy.set()
            try:
                self.handle(job)
            except Exception as exc:  # keep the show going
                log.exception("job failed")
                self.bus.publish("error", where=job.kind, message=f"{type(exc).__name__}: {exc}")
            finally:
                time.sleep(self.s.quiet_after_speech_s)  # let his own voice die away before listening
                self.busy.clear()
                self.bus.publish("idle")

    def _wake_listener(self) -> None:
        assert self.ears is not None
        while self.running.is_set():
            if self.busy.is_set() or not self.jobs.empty():
                time.sleep(0.1)
                continue
            try:
                woke, rest = self.ears.wait_for_wake()
            except Exception:
                log.exception("wake listener error")
                time.sleep(1)
                continue
            if not woke or self.busy.is_set():
                continue  # also drops anything heard while Buddy was talking
            rest = clean_transcript(rest)
            if len(rest.split()) >= 2:
                self.submit(Job("text", rest))  # "hey boxy, sit down" in one breath
            else:
                self.submit(Job("talk", "wake"))

    def _sensor_watcher(self) -> None:
        """Polls the head touch sensors and the sound direction sensor while idle."""
        last = 0.0
        while self.running.is_set():
            time.sleep(0.1)
            if self.busy.is_set():
                continue
            direction = self.body.sound_direction()
            if direction is not None:
                self.last_voice = (direction, time.monotonic())
            style = self.body.touch()
            if (style in LIKED_TOUCH or style in DISLIKED_TOUCH) and time.monotonic() - last > 3:
                last = time.monotonic()
                self.submit(Job("touch", style))

    def _publish_mood(self, force: bool = False) -> None:
        m = self.mood.snapshot()
        key = (m.label, m.energy // 5, m.happiness // 5)
        if force or key != getattr(self, "_last_mood_key", None):
            self._last_mood_key = key
            self.bus.publish("mood", label=m.label, energy=m.energy, happiness=m.happiness)

    def _life(self) -> None:
        """Mood drift and idle behaviors: fidget after a quiet minute, nap after four."""
        next_fidget = time.monotonic() + self.s.idle_fidget_after_s
        while self.running.is_set():
            time.sleep(2)
            self.mood.tick(2)
            self._publish_mood()
            if not self.idle_behaviors or self.busy.is_set() or not self.jobs.empty():
                next_fidget = max(next_fidget, time.monotonic() + 20)
                continue
            m = self.mood.snapshot()
            if m.label == "asleep":
                continue
            if m.idle_s >= self.s.sleep_after_s or (m.energy < 15 and m.idle_s > 30):
                self.submit(Job("sleep"))
            elif m.idle_s >= self.s.idle_fidget_after_s and time.monotonic() >= next_fidget:
                self.submit(Job("fidget"))
                next_fidget = time.monotonic() + random.uniform(40, 80)

    def _status_reporter(self) -> None:
        while self.running.is_set():
            st = self.body.status()
            self.bus.publish("status", battery_v=st["battery_v"], distance_cm=st["distance_cm"])
            now = time.monotonic()
            if st.get("warning") and now - getattr(self, "_last_batt_warn", -1e9) >= self.s.battery_warning_every_s:
                self._last_batt_warn = now
                self.bus.publish("warning", where="battery",
                                 message=f"Battery low: {st['battery_v']} V. Keep the charger plugged in.")
            for _ in range(50):
                if not self.running.is_set():
                    return
                time.sleep(0.1)

    def _terminal(self) -> None:
        help_text = ("Keys: 1-6 scene | f1-f6 scripted scene | Enter talk | s stop | i idle moves on/off | "
                     "m mood | q quit | anything else = command")
        print(help_text)
        while self.running.is_set():
            line = sys.stdin.readline()
            if not line:  # stdin closed (e.g. running as a service)
                return
            cmd = line.strip()
            low = cmd.lower()
            if low in ("q", "quit", "exit"):
                self.running.clear()
                return
            if low in ("s", "stop"):
                self.stop_now()
            elif low in SCENES:
                self.submit(Job("scene", low))
            elif len(low) == 2 and low[0] == "f" and low[1] in SCENES:
                self.submit(Job("fallback", low[1]))
            elif low in ("", "t", "talk"):
                self.submit(Job("talk"))
            elif low in ("h", "help", "?"):
                print(help_text)
            elif low == "i":
                self.toggle_idle()
                print(f"Idle behaviors {'ON' if self.idle_behaviors else 'OFF'}")
            elif low == "m":
                print(self.mood.snapshot())
            else:
                self.submit(Job("text", cmd))

    # ------------------------------------------------------------------ lifecycle
    def run(self) -> None:
        self.running.set()
        if self.eyes:
            self.eyes.start()
        self.dashboard.start()
        lan = self.dashboard.lan_base()
        print("\nSame Wi-Fi as the robot:")
        print(f"  CONTROL (you only):            {self.dashboard.url_hint(lan)}")
        print(f"  WATCH (share with classmates): {self.dashboard.view_url(lan)}")
        if self.public:
            self._start_tunnel()
        print()
        threads = [threading.Thread(target=self._worker, name="worker", daemon=True),
                   threading.Thread(target=self._sensor_watcher, name="sensors", daemon=True),
                   threading.Thread(target=self._life, name="life", daemon=True),
                   threading.Thread(target=self._status_reporter, name="status", daemon=True),
                   threading.Thread(target=self._terminal, name="terminal", daemon=True)]
        if self.ears:
            threads.append(threading.Thread(target=self._wake_listener, name="wake", daemon=True))
        for t in threads:
            t.start()
        self.bus.publish("mode", text=f"{self.s.name} is awake" + (" (MOCK robot)" if self.mock else ""),
                         idle_behaviors=self.idle_behaviors)
        self.submit(Job("greet"))
        try:
            while self.running.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def _start_tunnel(self) -> None:
        print("Creating the public link (takes up to 45 seconds)...")
        self.tunnel = QuickTunnel(self.s.dashboard_port, on_closed=lambda: self.bus.publish(
            "warning", where="tunnel", message="The public link dropped. Wi-Fi links still work; restart Boxy "
            "for a new public link."))
        try:
            url = self.tunnel.start()
        except TunnelError as exc:
            self.tunnel = None
            print(f"  Public link not available: {exc}")
            self.bus.publish("warning", where="tunnel", message=f"Public link not available: {exc}")
            return
        self.dashboard.public_url = url
        print("ANY device, any network (phones on mobile data too):")
        print(f"  CONTROL (you only):            {self.dashboard.url_hint()}")
        print(f"  WATCH (share with classmates): {self.dashboard.view_url()}")
        print("  These public links change every time Boxy starts and stop working when he stops.")
        self.bus.publish("mode", text="Public link is live: open Share to get it")

    def shutdown(self) -> None:
        self.running.clear()
        print(f"\nShutting down, {self.s.name} will lie down...")
        if self.tunnel:
            self.tunnel.stop()
        if self.ears:
            self.ears.stop()
            self.ears.close()
        self.dashboard.stop()
        if self.eyes:
            self.eyes.close()
        self.body.close()
        self.bus.close()


def _same(a: str, b: str) -> bool:
    def norm(t: str) -> str:
        return "".join(c for c in t.lower() if c.isalnum())
    return norm(a) == norm(b) or norm(a) in norm(b)


def build_or_explain(**kwargs: Any) -> Buddy | None:
    try:
        return Buddy(**kwargs)
    except KeyProblem as exc:
        print(f"\nAPI key problem: {exc}\nTip: run with --no-ai to use scripted scenes only.\n")
        return None
