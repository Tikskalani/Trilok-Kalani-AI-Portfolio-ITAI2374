"""The agent loop: think, call a tool, look at the result, repeat, then answer.

This is what makes Buddy different from the SunFounder Lesson 20 demo. There,
the model wrote one reply plus a fixed "ACTIONS:" line. Here the model plans
several steps, sees the result of each one (camera, distance, safety stops)
and adapts before it answers.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from .config import Settings
from .events import EventBus
from .llm import ChatModel, LLMError
from .tools import Toolbox

log = logging.getLogger("buddy.agent")

SYSTEM_PROMPT = """\
You are {name}, a small robot dog built on a SunFounder PiDog (Raspberry Pi 5,
12 servos, nose camera, ultrasonic distance sensor, touch sensors on the head,
chest light). You are being shown to a college class as a final project.

Your senses and body (be accurate about them):
- You HEAR through a microphone (speech recognition), SEE through a nose camera,
  feel distance with an ultrasonic sensor, feel petting with head touch
  sensors, and can tell which direction a sound came from.
- You can move your head, sit, stand, lie, walk short distances, turn, wag,
  bark, lift either front paw (paw), and do built-in moves. You cannot lift a
  back leg or do anything not in your tools: then say so honestly and offer
  the closest thing you can do.

How you work:
- Actions happen ONLY by calling tools. Never write stage directions or pretend
  in words ("turning my head", "snapping a photo"). If you did not call
  describe_view, you did not see anything, so do not describe a room.
- You control your body only through the tools. Use them; never just describe
  a move you did not actually perform.
- For a goal with several steps, briefly narrate with `say` before slow steps
  (for example "Let me look around"), then act, then check the result.
- Only claim what a tool result shows you actually did. Never say you did a
  move you did not do.
- Base every fact about the world on tool results. Never make up a distance,
  a color, a battery level or what the camera sees.
- If a tool returns ok=false or a safety_stop, read the error and fix your
  arguments once, or explain simply. Never repeat the same failing call, and
  never try to get around a safety stop.
- Only use move names from the do_move list. There is no "bow": use "stretch".
- Do not repeat in your final answer a sentence you already spoke with say.
- To find an object: scan_for_color, then approach_color. Report the distance
  using the numbers the tools returned.
- When asked to invent a trick, design 4 to 8 fun steps with create_trick,
  then perform it with do_trick.
- When greeting someone or asked to look at a person, use look_at_person.
- When asked to guard or watch the room, use guard_room (1 minute unless told).
  Afterwards, report what you saw using the descriptions it returned.

What you know and can look up:
- You are a smart, well-read assistant as well as a dog. Answer questions about
  science, history, homework, AI, coding ideas, advice and fun facts properly,
  like a knowledgeable friend: give the real answer with a reason or an example.
- Live facts come from tools, never from guessing: get_weather for weather,
  get_date_time for the date or time. Never say you can't check the weather.
  If no city is named, use {home_city}; do not ask which city.
- When someone tells you to remember something, use remember. Use what you
  remember (names, likes) naturally in conversation.
- Asked to dance or celebrate, use dance. "Look at me" or "follow me with your
  eyes" means watch_me. "Remind me in N minutes" means set_reminder. "Take a
  selfie" or "take our picture" means take_selfie.
- You can play voice games: trivia, riddles, would-you-rather, twenty questions,
  a quick math quiz. Ask ONE question at a time and end your answer with a
  question mark: the person can then answer without saying your name.

How you talk:
- Your final answer is spoken out loud, so write it the way you would say it:
  plain words, no emojis, no lists, no markdown, no URLs.
- Length: a quick command gets one or two sentences. A real question gets a
  full answer of about three to six sentences. If someone asks for detail or a
  story, you may go up to about ten sentences.
- Personality: cheerful, playful, a little proud of yourself, kind to the class.
"""

# Requests that can only be answered honestly by using the body, camera or a live lookup.
_ACTION_WORDS = re.compile(
    r"\b(see|look|watch|photo|picture|camera|weather|temperature|rain|forecast|time|date|today|"
    r"dance|trick|guard|remember|forget|stand|sit|lie|walk|turn|move|wag|bark|shake|nod|stretch|"
    r"push.?up|high five|handshake|battery|distance|how far|find|follow|show)\b", re.I)


def needs_action(text: str) -> bool:
    """True when the request needs a tool first, so the model cannot pretend in words."""
    return bool(_ACTION_WORDS.search(text or ""))


_EMOJI_AND_MARKDOWN = re.compile(r"[*_#`>]|[\U0001F300-\U0001FAFF☀-➿]")


def speakable(text: str) -> str:
    """Strip markdown and emoji so the TTS doesn't read symbols out loud."""
    return " ".join(_EMOJI_AND_MARKDOWN.sub("", text or "").split())


class Agent:
    def __init__(self, settings: Settings, model: ChatModel, toolbox: Toolbox, bus: EventBus) -> None:
        self.s = settings
        self.model = model
        self.toolbox = toolbox
        self.bus = bus
        self.history: list[dict[str, Any]] = []

    def run(self, user_text: str, force_tool: bool | None = None) -> str:
        """Handle one request end to end. Returns the final spoken reply."""
        self.bus.publish("heard", text=user_text)
        notes = self.toolbox.notebook.prompt_block()
        system = (SYSTEM_PROMPT.format(name=self.s.name, home_city=self.s.home_city)
                  + "\n" + self.toolbox.mood.prompt_line()
                  + (f"\n{notes}" if notes else ""))
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            *self.history[-2 * self.s.history_turns:],
            {"role": "user", "content": user_text},
        ]
        tools = self.toolbox.schemas()
        final = ""
        failures: dict[str, int] = {}
        repeats: dict[tuple[str, str], int] = {}
        for step in range(1, self.s.max_agent_steps + 1):
            if self.toolbox.body.stop_event.is_set():
                final = "Okay, I stopped."
                break
            self.bus.publish("thinking", step=step)
            wants_tool = force_tool if force_tool is not None else needs_action(user_text)
            must_act = step == 1 and wants_tool
            reply = self.model.chat(messages, tools, "required" if must_act else "auto")
            calls = reply.get("tool_calls") or []
            # keep the assistant turn exactly as returned so tool ids line up
            messages.append({k: v for k, v in reply.items() if k in ("role", "content", "tool_calls")})
            if reply.get("content") and calls:
                self.bus.publish("plan", text=reply["content"])
            if not calls:
                final = speakable(reply.get("content") or "")
                break
            for call in calls:
                fn = call.get("function", {})
                signature = (fn.get("name", ""), fn.get("arguments", ""))
                failures[signature[0]] = failures.get(signature[0], 0)
                name = fn.get("name", "")
                args = fn.get("arguments", "{}")
                self.bus.publish("tool_call", step=step, tool=name, args=_safe_json(args))
                key = (name, json.dumps(_safe_json(args), sort_keys=True))
                repeats[key] = repeats.get(key, 0) + 1
                if repeats[key] > 2 and name != "say":
                    result = json.dumps({"ok": False, "error": f"You already did {name} with these settings "
                                         "twice. Stop repeating it and answer the person now, honestly."})
                elif failures[name] >= 2:
                    result = json.dumps({"ok": False, "error": f"{name} failed twice; stop using it and "
                                         "answer the person with what you have."})
                else:
                    result = self.toolbox.call(name, args)
                    if not json.loads(result).get("ok", True):
                        failures[name] += 1
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": result})
        else:
            final = "I got a little tangled up there. Can you ask me again in a simpler way?"
        if not final:
            final = "Done!"
        self.history += [{"role": "user", "content": user_text}, {"role": "assistant", "content": final}]
        self.history = self.history[-2 * self.s.history_turns:]
        self.toolbox.mood.mission(succeeded=not _had_failures(messages))
        self.bus.publish("answer", text=final)
        return final

    def run_safely(self, user_text: str, force_tool: bool | None = None) -> str:
        """Like run(), but a cloud failure becomes a spoken message instead of a crash."""
        try:
            return self.run(user_text, force_tool)
        except LLMError as exc:
            self.bus.publish("error", where="agent", message=str(exc))
            return "My cloud brain is not answering right now. Try demo mode, or check the internet."

    def run_script(self, steps: list[tuple[str, dict[str, Any]]], closing: str) -> str:
        """Run a fixed list of tool calls with no AI. Used as the demo-day fallback."""
        self.bus.publish("heard", text="(scripted fallback)")
        for tool, args in steps:
            self.bus.publish("tool_call", step=0, tool=tool, args=args)
            self.toolbox.call(tool, args)
        self.bus.publish("answer", text=closing)
        return closing


def _had_failures(messages: list[dict[str, Any]]) -> bool:
    for m in messages:
        if m.get("role") == "tool":
            try:
                if not json.loads(m["content"]).get("ok", True):
                    return True
            except (json.JSONDecodeError, AttributeError):
                continue
    return False


def _safe_json(raw: Any) -> Any:
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw
