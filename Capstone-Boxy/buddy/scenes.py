"""The six demo scenes, each with a scripted fallback that needs no AI.

On demo day press 1 to 6 (terminal or dashboard). Normally the scene's prompt
goes to the AI agent. If the internet or API fails, the fallback script runs
the same idea with fixed tool calls so the show goes on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SUPERHERO_STEPS: list[dict[str, Any]] = [
    {"action": "stand"},
    {"light": "red"},
    {"look": {"yaw": 0, "pitch": 20}},
    {"sound": "woohoo"},
    {"action": "push up"},
    {"look": {"yaw": 40, "pitch": 10}},
    {"look": {"yaw": -40, "pitch": 10}},
    {"action": "wag tail"},
]


@dataclass(frozen=True)
class Scene:
    key: str
    title: str
    prompt: str
    fallback: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    fallback_closing: str = ""


SCENES: dict[str, Scene] = {s.key: s for s in [
    Scene("1", "Wake up and introduce",
          "Introduce yourself to the class in two short sentences. "
          "Look at the person talking to you, then stand up and wag your tail while you do it.",
          [("look_at_person", {}), ("do_move", {"name": "stand"}), ("do_move", {"name": "wag tail"}),
           ("say", {"text": "Hi everyone, I'm Boxy, a robot dog with an AI brain."})],
          "I can see, listen, plan and move all by myself. Let's have some fun!"),
    Scene("2", "What do you see?",
          "Look around the room and tell the class what you see. Turn your head to look.",
          [("look", {"yaw": 40, "pitch": 5}), ("look", {"yaw": -40, "pitch": 5}), ("look", {"yaw": 0, "pitch": 0}),
           ("describe_view", {"question": "Describe what you see."})],
          "I see a classroom full of people watching me. Hello, everyone!"),
    Scene("3", "Live weather report",
          "Look at me, then give the class today's weather in Houston: the temperature now, today's high "
          "and low, and whether we need a jacket or an umbrella.",
          [("look_at_person", {}), ("say", {"text": "Let me check the live weather for Houston."}),
           ("get_weather", {"city": "Houston"}), ("play_sound", {"name": "single_bark_1"})],
          "That's today's Houston weather. The full numbers are on the screen!"),
    Scene("4", "Invent a trick",
          "Invent a brand new trick called superhero, save it, and show it to the class.",
          [("create_trick", {"name": "superhero", "steps": SUPERHERO_STEPS}),
           ("say", {"text": "I just invented a new trick. It's called superhero!"}),
           ("do_trick", {"name": "superhero"})],
          "Ta-da! I will remember that one."),
    Scene("5", "Guard mode",
          "Guard the room for one minute. When it is over, tell me what you saw.",
          [("say", {"text": "Guard mode on. Everybody step back, nobody gets past me!"}),
           ("guard_room", {"minutes": 1})],
          "Guard duty complete. The room is safe!"),
    Scene("6", "Remember and say goodbye",
          "Do your superhero trick again from memory, then say goodbye to the class and stretch "
          "as a bow. If you don't know the superhero trick yet, invent it first.",
          [("create_trick", {"name": "superhero", "steps": SUPERHERO_STEPS}),  # in case scene 4 was skipped
           ("do_trick", {"name": "superhero"}), ("do_move", {"name": "stretch"})],
          "Thank you for watching. Bye, everyone!"),
]}
