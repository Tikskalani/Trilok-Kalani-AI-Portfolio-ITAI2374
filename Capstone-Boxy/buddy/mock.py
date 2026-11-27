"""A simulated PiDog so the whole system can run on a laptop with no robot.

The simulated room has a red ball. Turning, walking and looking change what
the fake camera and fake ultrasonic sensor report, so the agent's ball hunt
behaves like it will on the real robot.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .body import SOUNDS, Body, SafetyStop
from .config import Settings
from .events import EventBus
from .eyes import COLORS, FRAME_CENTER_X, Eyes

log = logging.getLogger("buddy.mock")

MOCK_ACTIONS = sorted([
    "bark", "bark harder", "doze off", "feet shake", "fluster", "handshake", "high five",
    "howling", "lick hand", "lie", "nod", "pant", "push up", "recall", "relax neck",
    "scratch", "shake head", "sit", "stand", "stretch", "surprise", "think",
    "twist body", "wag tail",
])

CAMERA_FOV_DEG = 60.0  # the real ov5647 is roughly this wide


@dataclass
class World:
    heading_deg: float = 0.0         # where the body points
    ball_bearing_deg: float = 50.0   # where the ball is, in room coordinates
    ball_distance_cm: float = 110.0
    ball_color: str = "red"
    wall_distance_cm: float = 150.0
    battery_v: float = 7.6
    step_cm: float = 6.0
    turn_deg: float = 15.0
    person_bearing_deg: float = -30.0   # the presenter stands front-right
    visitor_at: float | None = None     # guard mode test: when someone walks up

    def schedule_visitor(self, seconds: float) -> None:
        self.visitor_at = time.monotonic() + seconds

    def visitor_here(self) -> bool:
        return self.visitor_at is not None and time.monotonic() >= self.visitor_at


class MockBody(Body):
    def __init__(self, settings: Settings, bus: EventBus, world: World | None = None,
                 delay_s: float = 0.15, auto_visitor: bool = False) -> None:
        super().__init__(settings, bus)
        self.world = world or World(turn_deg=settings.turn_degrees_per_step)
        self.delay_s = delay_s
        self.posture = "sit"
        self.pending_touch: list[str] = []
        self.sounds_played: list[str] = []
        self.actions_done: list[str] = []
        if auto_visitor:  # practice guard mode: a "student" walks up 8 s after guarding starts
            threading.Thread(target=self._visitor_director, daemon=True).start()

    def _visitor_director(self) -> None:
        sub = self.bus.subscribe()
        while True:
            event = sub.get()
            if event["kind"] == "guard" and event.get("state") == "on":
                self.world.schedule_visitor(8)
            elif event["kind"] == "guard" and event.get("state") == "off":
                self.world.visitor_at = None

    def _pause(self) -> None:
        if self.delay_s:
            time.sleep(self.delay_s)

    def available_actions(self) -> list[str]:
        return list(MOCK_ACTIONS)

    def _do_action(self, name: str) -> None:
        self.actions_done.append(name)
        if name in ("sit", "stand", "lie"):
            self.posture = name
        self._pause()

    def _stand(self) -> None:
        self.posture = "stand"

    def _step(self, direction: str) -> None:
        w = self.world
        if direction == "turn_left":
            w.heading_deg += w.turn_deg
        elif direction == "turn_right":
            w.heading_deg -= w.turn_deg
        elif direction in ("forward", "backward"):
            sign = 1 if direction == "forward" else -1
            rel = math.radians(w.ball_bearing_deg - w.heading_deg)
            # move the robot by step_cm along its heading, update ball polar coords
            bx = w.ball_distance_cm * math.cos(rel) - sign * w.step_cm
            by = w.ball_distance_cm * math.sin(rel)
            w.ball_distance_cm = max(1.0, math.hypot(bx, by))
            w.ball_bearing_deg = w.heading_deg + math.degrees(math.atan2(by, bx))
            w.wall_distance_cm = max(5.0, w.wall_distance_cm - sign * w.step_cm)
        self._pause()

    def _move_head(self, yaw: int, pitch: int) -> None:
        self._pause()

    def _paw(self, side: str, style: str, hold_s: float) -> None:
        self.posture = "sit"
        self.actions_done.append(f"paw {side} {style}")
        self._pause()

    def ball_relative_deg(self) -> float:
        """Angle of the ball relative to where the camera points (+ is left)."""
        w = self.world
        rel = (w.ball_bearing_deg - (w.heading_deg + self.head_yaw) + 180) % 360 - 180
        return rel

    def distance_cm(self) -> float | None:
        w = self.world
        body_rel = (w.ball_bearing_deg - w.heading_deg + 180) % 360 - 180
        if w.visitor_here() and abs(self.head_yaw) < 30:
            return 45.0
        if abs(body_rel) < 12 and abs(self.head_yaw) < 20:
            return round(w.ball_distance_cm, 1)
        return round(w.wall_distance_cm, 1)

    def sound_direction(self) -> int | None:
        rel = (self.world.person_bearing_deg - self.world.heading_deg) % 360
        return int((360 - rel) % 360)  # SunFounder convention: clockwise, right side is 0-160

    def battery_v(self) -> float | None:
        return self.world.battery_v

    def touch(self) -> str:
        return self.pending_touch.pop(0) if self.pending_touch else "N"

    def play_sound(self, name: str) -> None:
        if name not in SOUNDS:
            raise SafetyStop(f"I don't have a sound called '{name}'.")
        self.sounds_played.append(name)

    def set_light(self, color: str | None, style: str = "breath") -> None:
        pass

    def rest(self) -> None:
        self.posture = "sit"
        self.head_yaw = self.head_pitch = 0

    def close(self) -> None:
        self.posture = "lie"


class MockEyes(Eyes):
    def __init__(self, body: MockBody) -> None:
        self.body = body

    def start(self) -> None:
        pass

    def find_color(self, color: str) -> dict[str, Any]:
        if color not in COLORS:
            raise ValueError(f"color must be one of {COLORS}")
        w = self.body.world
        rel = self.body.ball_relative_deg()
        visible = color == w.ball_color and abs(rel) < CAMERA_FOV_DEG / 2
        if not visible:
            return {"found": False, "x_offset": None, "width_px": 0}
        x_offset = int(-rel / (CAMERA_FOV_DEG / 2) * FRAME_CENTER_X)  # ball on the left -> negative x
        width = int(min(640, 6000 / max(w.ball_distance_cm, 1)))
        return {"found": True, "x_offset": x_offset, "width_px": width}

    def find_face(self) -> dict[str, Any]:
        w = self.body.world
        if w.visitor_here() and abs(self.body.head_yaw) < 30:
            rel = 0.0
        else:
            rel = (w.person_bearing_deg - (w.heading_deg + self.body.head_yaw) + 180) % 360 - 180
            if abs(rel) >= CAMERA_FOV_DEG / 2:
                return {"found": False, "people": 0, "x_offset": None, "y_offset": None, "width_px": 0}
        x_offset = int(-rel / (CAMERA_FOV_DEG / 2) * FRAME_CENTER_X)
        return {"found": True, "people": 1, "x_offset": x_offset, "y_offset": -40, "width_px": 90}

    def snapshot(self, path: Path) -> Path | None:
        return None  # no camera; the vision tool reports a simulated view instead

    def close(self) -> None:
        pass


class PrintVoice:
    """Speaks by printing. Used in mock mode and with --no-voice."""

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self.spoken: list[str] = []

    def say(self, text: str) -> None:
        self.spoken.append(text)
        print(f"\n  [Boxy says] {text}\n", flush=True)
