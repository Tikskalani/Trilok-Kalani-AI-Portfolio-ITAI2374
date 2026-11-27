"""Buddy's body: the only module that talks to the PiDog hardware.

Every motion goes through Body, which enforces the safety rules:
- only known actions can run
- walking is capped per call and stops for obstacles
- walking is refused when the battery is critical
- head angles are clamped to the ranges SunFounder's own examples use
"""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from typing import Any

from .config import Settings
from .events import EventBus

log = logging.getLogger("buddy.body")

WALK_DIRECTIONS = ("forward", "backward", "turn_left", "turn_right")
SOUNDS = (
    "single_bark_1", "single_bark_2", "woohoo", "pant", "howling", "snoring",
    "growl_1", "growl_2", "angry", "confused_1", "confused_2", "confused_3",
)
LIGHT_COLORS = ("white", "red", "green", "blue", "yellow", "cyan", "pink", "purple", "orange")
# ActionFlow names that move the legs across the floor or are internal; walking
# goes through walk() instead so the safety checks always apply.
_NOT_TRICKS = {"forward", "backward", "turn left", "turn right", "stop", "waiting"}
HEAD_YAW_RANGE = (-80, 80)
PAW_STYLES = ("raise", "wave", "high_five")

# Leg angle lists are [LF shoulder, LF knee, RF shoulder, RF knee, LH, LH, RH, RH], taken from
# SunFounder's own hand_shake() and high_five() presets (right paw). The left paw uses the
# same numbers mirrored, because the left legs' servos are mounted the other way round.
_SIT = [30, 60, -30, -60, 80, -45, -80, 45]
_PAW_UP = {"raise": (-20, 65), "wave_a": (10, -25), "wave_b": (10, -35), "five_up": (50, 30),
           "five_down": (70, -50), "withdraw": (-40, 30)}
_PAW_DOWN = [(-30, -40), (-30, -50), (-30, -58), (-30, -60)]


def paw_frame(side: str, pair: tuple[int, int]) -> list[int]:
    """A full 8-angle sitting pose with one front leg set to `pair` (given for the right paw)."""
    frame = list(_SIT)
    if side == "right":
        frame[2], frame[3] = pair
    else:
        frame[0], frame[1] = -pair[0], -pair[1]
    return frame
HEAD_PITCH_RANGE = (-40, 20)


class SafetyStop(RuntimeError):
    """A motion was refused for safety reasons. The message is spoken-friendly."""


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class Body(ABC):
    def __init__(self, settings: Settings, bus: EventBus) -> None:
        self.settings = settings
        self.bus = bus
        self.lock = threading.RLock()
        self.stop_event = threading.Event()  # set by the STOP button
        self.head_yaw = 0
        self.head_pitch = 0

    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise SafetyStop("Stopped by the operator.")

    def emergency_stop(self) -> None:
        """Called from another thread: freeze motion now, without waiting for the lock."""
        self.stop_event.set()
        self.bus.publish("error", where="operator", message="STOP pressed")
        try:
            self._halt()
        except Exception:
            log.exception("halt failed")

    def _halt(self) -> None:  # noqa: B027 - optional hook, a no-op for the mock
        """Hardware-level stop; overridden by RealBody."""

    # --- hardware primitives each implementation provides ---
    @abstractmethod
    def available_actions(self) -> list[str]: ...
    @abstractmethod
    def _do_action(self, name: str) -> None: ...
    @abstractmethod
    def _step(self, direction: str) -> None: ...
    @abstractmethod
    def _stand(self) -> None: ...
    @abstractmethod
    def _move_head(self, yaw: int, pitch: int) -> None: ...
    @abstractmethod
    def distance_cm(self) -> float | None: ...
    @abstractmethod
    def battery_v(self) -> float | None: ...
    @abstractmethod
    def touch(self) -> str: ...
    @abstractmethod
    def sound_direction(self) -> int | None:
        """Direction of the last loud sound, 0-359 degrees (0 = straight ahead), or None."""
    @abstractmethod
    def play_sound(self, name: str) -> None: ...
    @abstractmethod
    def set_light(self, color: str | None, style: str = "breath") -> None: ...
    @abstractmethod
    def _paw(self, side: str, style: str, hold_s: float) -> None: ...
    @abstractmethod
    def rest(self) -> None: ...
    @abstractmethod
    def close(self) -> None: ...

    # --- safe public API used by the tools ---
    def do_action(self, name: str) -> None:
        if name not in self.available_actions():
            raise SafetyStop(f"I don't know the move '{name}'.")
        self._check_stop()
        with self.lock:
            self.bus.publish("motion", action=name)
            self._do_action(name)

    def walk(self, direction: str, steps: int) -> dict[str, Any]:
        if direction not in WALK_DIRECTIONS:
            raise SafetyStop(f"I can't walk '{direction}'.")
        steps = int(clamp(steps, 1, self.settings.max_walk_steps_per_call))
        volts = self.battery_v()
        if volts is not None and volts < self.settings.critical_battery_v:
            raise SafetyStop(f"My battery is too low to walk ({volts:.1f} volts). Please charge me.")
        done = 0
        blocked_at: float | None = None
        with self.lock:
            self._check_stop()
            self._stand()
            for _ in range(steps):
                self._check_stop()
                if direction == "forward":
                    d = self.distance_cm()
                    if d is not None and d < self.settings.safe_distance_cm:
                        blocked_at = d
                        break
                self._step(direction)
                done += 1
        result: dict[str, Any] = {"direction": direction, "steps_done": done}
        if blocked_at is not None:
            result["stopped_for_obstacle_cm"] = round(blocked_at, 1)
        self.bus.publish("motion", walk=direction, **result)
        return result

    def look(self, yaw: float, pitch: float) -> dict[str, int]:
        yaw_i = int(clamp(yaw, *HEAD_YAW_RANGE))
        pitch_i = int(clamp(pitch, *HEAD_PITCH_RANGE))
        self._check_stop()
        with self.lock:
            self._move_head(yaw_i, pitch_i)
            self.head_yaw, self.head_pitch = yaw_i, pitch_i
        self.bus.publish("motion", look={"yaw": yaw_i, "pitch": pitch_i})
        return {"yaw": yaw_i, "pitch": pitch_i}

    def paw(self, side: str, style: str = "raise", hold_s: float = 2.0) -> dict[str, Any]:
        """Lift a front paw while sitting: raise (hold it up), wave, or high_five."""
        if side not in ("left", "right"):
            raise SafetyStop("Paw side must be left or right.")
        if style not in PAW_STYLES:
            raise SafetyStop(f"Paw style must be one of {', '.join(PAW_STYLES)}.")
        hold_s = float(clamp(hold_s, 0.5, 5.0))
        self._check_stop()
        with self.lock:
            self.bus.publish("motion", paw=side, style=style)
            self._paw(side, style, hold_s)
        return {"paw": side, "style": style, "held_s": hold_s}

    @staticmethod
    def yaw_for_sound(direction: int | None) -> int | None:
        """Convert a sound direction into a head yaw, like SunFounder's face_track example.

        0-160 is to the right (negative yaw), 200-359 to the left (positive yaw).
        160-200 is behind the dog, where turning the head cannot help: None.
        """
        if direction is None or direction < 0:
            return None
        if 0 <= direction < 160:
            return int(-min(direction, 80))
        if 200 < direction < 360:
            return int(min(360 - direction, 80))
        return None

    def status(self) -> dict[str, Any]:
        volts = self.battery_v()
        d = self.distance_cm()
        state: dict[str, Any] = {
            "battery_v": volts,
            "distance_cm": None if d is None else round(d, 1),
            "head": {"yaw": self.head_yaw, "pitch": self.head_pitch},
        }
        if volts is not None and volts < self.settings.low_battery_v:
            state["warning"] = "battery low"
        return state


class RealBody(Body):
    """Runs on the PiDog. Must be started with sudo, like SunFounder's examples."""

    def __init__(self, settings: Settings, bus: EventBus) -> None:
        super().__init__(settings, bus)
        from pidog import Pidog
        from pidog.action_flow import ActionFlow, Posetures

        self._posetures = Posetures
        self.dog = Pidog()
        self.flow = ActionFlow(self.dog)
        time.sleep(1)
        self.flow.change_poseture(Posetures.SIT)
        self._actions = sorted(k for k in ActionFlow.OPERATIONS if k not in _NOT_TRICKS)

    def available_actions(self) -> list[str]:
        return list(self._actions)

    def _do_action(self, name: str) -> None:
        # ActionFlow.run is synchronous: it changes posture if needed, runs the
        # move and waits until the servos finish.
        self.flow.run(name)
        self.dog.wait_all_done()

    def _stand(self) -> None:
        if self.flow.posture != self._posetures.STAND:
            self.flow.change_poseture(self._posetures.STAND)

    def _step(self, direction: str) -> None:
        self.dog.do_action(direction, step_count=1, speed=98)
        self.dog.wait_all_done()

    def _move_head(self, yaw: int, pitch: int) -> None:
        self.flow.head_yrp = [yaw, 0, pitch]
        self.dog.head_move([[yaw, 0, pitch]], pitch_comp=self.flow.head_pitch_init,
                           immediately=True, speed=80)
        self.dog.wait_head_done()

    def distance_cm(self) -> float | None:
        try:
            d = float(self.dog.read_distance())
        except Exception:  # sensor glitch should never crash the demo
            log.exception("ultrasonic read failed")
            return None
        return d if d > 1 else None  # SunFounder treats <= 1 as an invalid reading

    def battery_v(self) -> float | None:
        try:
            v = float(self.dog.get_battery_voltage())
        except Exception:
            log.exception("battery read failed")
            return None
        return v if v > 3.0 else None  # 0.0 V is a failed ADC read, not an empty battery

    def touch(self) -> str:
        try:
            return str(self.dog.dual_touch.read())
        except Exception:
            return "N"

    SOUND_RETRY_S = 60.0  # after a GPIO failure, try to recover the sensor once a minute

    def sound_direction(self) -> int | None:
        """Direction of the last loud sound (0-359), or None.

        The sound sensor's busy line is GPIO 6. If another process holds that pin
        (usually an old Boxy or SunFounder example still running), every read
        fails. Instead of flooding the log 10 times a second, we warn once,
        switch the sensor off and quietly try to recover it once a minute.
        Everything else keeps working; Boxy just won't turn toward voices.
        """
        now = time.monotonic()
        if getattr(self, "_ears_down_until", 0.0) > now:
            return None
        try:
            if getattr(self, "_ears_down_until", 0.0):  # recovering: re-claim the pin first
                self.dog.ears.busy_reset()
                self._ears_down_until = 0.0
                log.warning("sound direction sensor recovered")
                self.bus.publish("warning", where="sensor", message="Sound direction sensor is working again.")
            if self.dog.ears.isdetected():
                d = int(self.dog.ears.read())
                return d if d >= 0 else None
        except Exception as exc:  # lgpio.error, OSError from SPI, etc.
            first = not getattr(self, "_ears_down_until", 0.0)
            self._ears_down_until = now + self.SOUND_RETRY_S
            if first:
                log.warning("sound direction sensor unavailable (%s); turning toward voices is off. "
                            "Another program may be holding GPIO 6: run stop_boxy.sh or reboot.", exc)
                self.bus.publish("warning", where="sensor",
                                 message="Sound direction sensor is busy, so Boxy won't turn "
                                 "toward voices. Everything else works.")
        return None

    def play_sound(self, name: str) -> None:
        if name not in SOUNDS:
            raise SafetyStop(f"I don't have a sound called '{name}'.")
        self.dog.speak(name, volume=90)

    def set_light(self, color: str | None, style: str = "breath") -> None:
        try:
            if color is None:
                self.dog.rgb_strip.close()
            else:
                self.dog.rgb_strip.set_mode(style, color, 1)
        except Exception:
            log.exception("light change failed")

    def _halt(self) -> None:
        self.dog.body_stop()  # clears the servo action buffers immediately

    def _paw(self, side: str, style: str, hold_s: float) -> None:
        if self.flow.posture != self._posetures.SIT:
            self.flow.change_poseture(self._posetures.SIT)
        move = self.dog.legs_move
        if style == "high_five":
            move([paw_frame(side, _PAW_UP["five_up"])], immediately=False, speed=80)
            self.dog.wait_all_done()
            move([paw_frame(side, _PAW_UP["five_down"])], immediately=False, speed=94)
            self.dog.wait_all_done()
            time.sleep(0.5)
        else:
            move([paw_frame(side, _PAW_UP["raise"])], immediately=False, speed=80)
            self.dog.wait_all_done()
            if style == "wave":
                for _ in range(max(2, int(hold_s * 2))):
                    move([paw_frame(side, _PAW_UP["wave_a"]), paw_frame(side, _PAW_UP["wave_b"])],
                         immediately=False, speed=90)
                    self.dog.wait_all_done()
            else:
                time.sleep(hold_s)
        move([paw_frame(side, _PAW_UP["withdraw"])], immediately=False, speed=80)
        move([paw_frame(side, pair) for pair in _PAW_DOWN], immediately=False, speed=80)
        self.dog.wait_all_done()

    def rest(self) -> None:
        with self.lock:
            self.dog.body_stop()
            self.flow.change_poseture(self._posetures.SIT)
            self.head_yaw = self.head_pitch = 0

    def close(self) -> None:
        with self.lock:
            try:
                self.dog.rgb_strip.close()
            finally:
                self.dog.close()  # SunFounder's close() lies the dog down safely
