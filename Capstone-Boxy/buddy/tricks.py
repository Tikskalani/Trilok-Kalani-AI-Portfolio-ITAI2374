"""Trick memory: tricks Buddy invents are validated and saved to disk.

A trick is a short list of safe steps. Raw leg angles are deliberately not
allowed, because a bad leg pose can tip the robot over. Each step is one of:
  {"action": "<known move>"}           e.g. "stand", "wag tail", "high five"
  {"look": {"yaw": 30, "pitch": 10}}   head direction
  {"sound": "<sound name>"}            e.g. "woohoo"
  {"light": "<color>"}                 chest light color
  {"wait": 0.5}                        pause in seconds (max 3)
"""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from .body import LIGHT_COLORS, SOUNDS

MAX_STEPS = 12
_STEP_ORDER = ("light", "look", "sound", "action", "wait")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9 _-]{0,29}$")


class TrickError(ValueError):
    pass


def normalize_name(name: str) -> str:
    clean = " ".join(str(name).lower().strip().split())
    if not NAME_RE.match(clean):
        raise TrickError("Trick names must be 1 to 30 letters, numbers or spaces.")
    return clean


def validate_steps(steps: Any, known_actions: list[str]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise TrickError("A trick needs at least one step.")
    if len(steps) > MAX_STEPS:
        raise TrickError(f"A trick can have at most {MAX_STEPS} steps.")
    # Models often pack several things into one step ({"action":..., "look":..., "sound":...}).
    # Split those into single steps in a natural order instead of rejecting the whole trick.
    expanded: list[dict[str, Any]] = []
    for i, step in enumerate(steps, 1):
        if isinstance(step, dict) and ("yaw" in step or "pitch" in step) and "look" not in step:
            # models often write {"yaw": 30, "pitch": 10} instead of {"look": {...}}
            step = dict(step)
            step["look"] = {"yaw": step.pop("yaw", 0), "pitch": step.pop("pitch", 0)}
        if not isinstance(step, dict) or not step:
            raise TrickError(f"Step {i} must be an object like {{\"action\": \"wag tail\"}}.")
        unknown = set(step) - set(_STEP_ORDER)
        if unknown:
            raise TrickError(f"Step {i}: '{sorted(unknown)[0]}' is not an allowed step type. "
                             f"Use one of {', '.join(_STEP_ORDER)}.")
        expanded.extend({k: step[k]} for k in _STEP_ORDER if k in step)
    if len(expanded) > MAX_STEPS * 2:
        raise TrickError(f"A trick can have at most {MAX_STEPS} steps.")
    clean: list[dict[str, Any]] = []
    for i, step in enumerate(expanded, 1):
        (kind, value), = step.items()
        match kind:
            case "action":
                if value not in known_actions:
                    raise TrickError(f"Step {i}: unknown move '{value}'.")
                clean.append({"action": value})
            case "look":
                if not isinstance(value, dict):
                    raise TrickError(f"Step {i}: look needs yaw and pitch.")
                yaw = float(value.get("yaw", 0))
                pitch = float(value.get("pitch", 0))
                clean.append({"look": {"yaw": max(-80, min(80, yaw)), "pitch": max(-40, min(20, pitch))}})
            case "sound":
                if value not in SOUNDS:
                    raise TrickError(f"Step {i}: unknown sound '{value}'.")
                clean.append({"sound": value})
            case "light":
                if value not in LIGHT_COLORS:
                    raise TrickError(f"Step {i}: unknown light color '{value}'.")
                clean.append({"light": value})
            case "wait":
                seconds = float(value)
                if not 0 <= seconds <= 3:
                    raise TrickError(f"Step {i}: wait must be between 0 and 3 seconds.")
                clean.append({"wait": seconds})
            case _:
                raise TrickError(f"Step {i}: '{kind}' is not an allowed step type.")
    return clean


class TrickStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._tricks: dict[str, list[dict[str, Any]]] = {}
        if path.is_file():
            try:
                self._tricks = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                backup = path.with_suffix(".corrupt.json")
                path.replace(backup)  # keep the bad file for inspection, start fresh

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._tricks)

    def get(self, name: str) -> list[dict[str, Any]]:
        key = normalize_name(name)
        with self._lock:
            if key not in self._tricks:
                raise TrickError(f"I don't know a trick called '{key}' yet.")
            return list(self._tricks[key])

    def save(self, name: str, steps: Any, known_actions: list[str]) -> tuple[str, list[dict[str, Any]]]:
        key = normalize_name(name)
        clean = validate_steps(steps, known_actions)
        with self._lock:
            self._tricks[key] = clean
            self._write()
        return key, clean

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._tricks, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: a crash never leaves a half-written file
