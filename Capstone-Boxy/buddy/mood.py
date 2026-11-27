"""Buddy's mood: energy and happiness that change with what happens to him.

Petting makes him happy, finishing a mission makes him proud, being blocked or
ignored makes him grumpy, and walking tires him out. The mood is shown on the
dashboard and added to the AI's instructions, so it changes how he talks.
When nobody talks to him he does small idle behaviors, then falls asleep.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


def _clamp(v: float) -> float:
    return max(0.0, min(100.0, v))


@dataclass(frozen=True)
class MoodSnapshot:
    label: str
    energy: int
    happiness: int
    idle_s: int


class Mood:
    def __init__(self, energy: float = 80, happiness: float = 70) -> None:
        self._lock = threading.Lock()
        self.energy = energy
        self.happiness = happiness
        self.last_interaction = time.monotonic()
        self.asleep = False

    # --- things that happen ---
    def interacted(self) -> bool:
        """Someone talked to or touched Buddy. Returns True if he was asleep."""
        with self._lock:
            was_asleep = self.asleep
            self.asleep = False
            self.last_interaction = time.monotonic()
            if was_asleep:
                self.energy = _clamp(self.energy + 25)  # a nap restores energy
            return was_asleep

    def petted(self, liked: bool) -> None:
        with self._lock:
            self.happiness = _clamp(self.happiness + (15 if liked else -10))

    def mission(self, succeeded: bool) -> None:
        with self._lock:
            self.happiness = _clamp(self.happiness + (8 if succeeded else -6))
            self.energy = _clamp(self.energy - 4)

    def walked(self, steps: int) -> None:
        with self._lock:
            self.energy = _clamp(self.energy - 0.6 * steps)

    def fell_asleep(self) -> None:
        with self._lock:
            self.asleep = True

    def tick(self, seconds: float) -> None:
        """Slow drift: loneliness lowers happiness while idle; sleep restores energy."""
        with self._lock:
            idle = time.monotonic() - self.last_interaction
            if self.asleep:
                self.energy = _clamp(self.energy + 0.5 * seconds / 10)
            elif idle > 120:
                self.happiness = _clamp(self.happiness - 0.3 * seconds / 10)

    # --- reading the mood ---
    def snapshot(self) -> MoodSnapshot:
        with self._lock:
            if self.asleep:
                label = "asleep"
            elif self.energy < 25:
                label = "sleepy"
            elif self.happiness >= 80:
                label = "excited"
            elif self.happiness >= 55:
                label = "happy"
            elif self.happiness >= 35:
                label = "curious"
            else:
                label = "grumpy"
            return MoodSnapshot(label, round(self.energy), round(self.happiness),
                                round(time.monotonic() - self.last_interaction))

    def prompt_line(self) -> str:
        m = self.snapshot()
        return (f"Your mood right now: {m.label} (energy {m.energy}/100, happiness {m.happiness}/100). "
                "Let it show a little in your words, but always do what you are asked.")
