"""Buddy's eyes: the PiDog camera through SunFounder's vilib.

Two kinds of seeing:
- fast local color detection (runs on the Pi, used to find and chase the ball)
- photos that the cloud vision model describes ("what do you see?")

vilib also serves the live camera at http://<pi>:9000/mjpg, which the
dashboard shows next to Buddy's thinking.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

log = logging.getLogger("buddy.eyes")

COLORS = ("red", "orange", "yellow", "green", "blue", "purple")
FRAME_CENTER_X = 320  # vilib frames are 640x480


class Eyes(ABC):
    @abstractmethod
    def start(self) -> None: ...
    @abstractmethod
    def find_color(self, color: str) -> dict[str, Any]: ...
    @abstractmethod
    def find_face(self) -> dict[str, Any]: ...
    @abstractmethod
    def snapshot(self, path: Path) -> Path | None: ...
    @abstractmethod
    def close(self) -> None: ...


class RealEyes(Eyes):
    def __init__(self) -> None:
        from vilib import Vilib

        self.vilib = Vilib
        self._color: str | None = None
        self._faces_on = False

    def start(self) -> None:
        self.vilib.camera_start(vflip=False, hflip=False)
        self.vilib.display(local=False, web=True)
        time.sleep(1.0)

    def find_color(self, color: str) -> dict[str, Any]:
        if color not in COLORS:
            raise ValueError(f"color must be one of {COLORS}")
        if color != self._color:
            self.vilib.color_detect(color=color)
            self._color = color
            time.sleep(0.4)  # let a few frames pass through the new detector
        else:
            time.sleep(0.15)
        p = self.vilib.detect_obj_parameter
        width = int(p.get("color_w", 0) or 0)
        count = int(p.get("color_n", 0) or 0)
        found = count > 0 and width > 0
        return {
            "found": found,
            "x_offset": int(p.get("color_x", FRAME_CENTER_X)) - FRAME_CENTER_X if found else None,
            "width_px": width if found else 0,
        }

    def find_face(self) -> dict[str, Any]:
        if not self._faces_on:
            self.vilib.face_detect_switch(True)
            self._faces_on = True
            time.sleep(1.0)  # the face detector needs a few frames to start
        # a face can flicker in and out between frames: look several times before saying "nobody"
        for _ in range(4):
            p = self.vilib.detect_obj_parameter
            count = int(p.get("human_n", 0) or 0)
            width = int(p.get("human_w", 0) or 0)
            found = count > 0 and width > 0
            if found:
                break
            time.sleep(0.15)
        return {
            "found": found,
            "people": count,
            "x_offset": int(p.get("human_x", FRAME_CENTER_X)) - FRAME_CENTER_X if found else None,
            "y_offset": int(p.get("human_y", 240)) - 240 if found else None,
            "width_px": width if found else 0,
        }

    def snapshot(self, path: Path) -> Path | None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.vilib.take_photo(path.stem, str(path.parent))
        return path if path.is_file() else None

    def close(self) -> None:
        try:
            self.vilib.close_color_detection()
            self.vilib.face_detect_switch(False)
        except Exception:
            pass
        self.vilib.camera_close()
