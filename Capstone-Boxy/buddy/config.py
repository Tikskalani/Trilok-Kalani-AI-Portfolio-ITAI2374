"""Settings for Buddy, the agent-driven PiDog.

All tunable numbers live here so they can be adjusted on demo day without
touching the logic. Values marked CALIBRATE should be checked on the real robot.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent


def real_user_home() -> Path:
    """Home folder of the person who ran the program, even under sudo.

    PiDog scripts must run with sudo, which makes Path.home() return /root.
    SUDO_USER tells us who actually ran the command.
    """
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and sudo_user != "root":
        return Path("/home") / sudo_user
    return Path.home()


_KEY_PATTERN = re.compile(r"""OPENAI_API_KEY\s*=\s*["']([^"']+)["']""")


class KeyProblem(ValueError):
    """Raised when the API key is missing or obviously wrong."""


def load_openai_key(search_paths: list[Path] | None = None) -> str:
    """Find the OpenAI key without ever printing it.

    Order: OPENAI_API_KEY environment variable, then secret.py files.
    The secret.py file is read as text (not imported), so nothing in it runs.
    """
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        paths = search_paths or [
            PROJECT_DIR / "secret.py",
            real_user_home() / "pidog" / "examples" / "secret.py",
        ]
        for path in paths:
            if path.is_file():
                match = _KEY_PATTERN.search(path.read_text(encoding="utf-8"))
                if match:
                    key = match.group(1).strip()
                    break
    validate_openai_key(key)
    return key


def validate_openai_key(key: str) -> None:
    """Catch the common mistakes before the first API call."""
    if not key:
        raise KeyProblem(
            "No OpenAI key found. Put OPENAI_API_KEY = \"sk-...\" in "
            "~/pidog/examples/secret.py or in this project's secret.py."
        )
    if key.startswith("sk-ant-"):
        raise KeyProblem(
            "That is an Anthropic key, not an OpenAI key. Buddy calls OpenAI, "
            "so secret.py needs the key from platform.openai.com."
        )
    if not key.startswith("sk-"):
        raise KeyProblem("The OpenAI key should start with 'sk-'. Check secret.py.")


def mask_key(key: str) -> str:
    return f"{key[:5]}...{key[-4:]}" if len(key) > 12 else "***"


@dataclass(slots=True)
class Settings:
    # Identity and voice
    name: str = "Boxy"
    # The offline recognizer rarely spells "Boxy" right, so accept what it usually hears instead.
    wake_keywords: tuple[str, ...] = ("boxy", "boxie", "boxey", "boxi", "boxing", "bossy", "foxy",
                                      "boxhe", "boxe", "moxie", "roxy", "box")
    max_followups: int = 4  # after a question, listen again without the wake word this many times
    wake_engine: str = "whisper"  # "whisper" (cloud, knows the word Boxy) or "vosk" (offline)
    min_speech_s: float = 0.4          # shorter sounds are ignored (claps, coughs, echo)
    quiet_after_speech_s: float = 1.5  # ignore the mic right after Buddy talks (his own echo)
    piper_voice: str = "en_US-ryan-low"

    # Cloud models (OpenAI)
    chat_model: str = "gpt-4o-mini"
    vision_model: str = "gpt-4o-mini"
    transcribe_model: str = "whisper-1"
    request_timeout_s: float = 30.0
    max_retries: int = 3

    # Speech capture
    stt_mode: str = "cloud"  # "cloud" (Whisper, accurate) or "vosk" (offline)
    speech_start_timeout_s: float = 5.0
    silence_to_stop_s: float = 1.0
    max_command_s: float = 8.0
    speech_rms_threshold: float = 500.0  # CALIBRATE with `python3 -m buddy check`

    # Agent
    timezone: str = "America/Chicago"
    home_city: str = "Houston, Texas"
    max_agent_steps: int = 12
    history_turns: int = 6

    # Safety
    max_walk_steps_per_call: int = 6
    safe_distance_cm: float = 20.0
    low_battery_v: float = 6.8
    battery_warning_every_s: float = 60.0
    critical_battery_v: float = 6.5

    # Ball finding (CALIBRATE)
    turn_degrees_per_step: float = 15.0
    center_tolerance_px: int = 60
    arrive_width_px: int = 220
    arrive_distance_cm: float = 25.0
    max_approach_steps: int = 30
    scan_yaws: tuple[int, ...] = (0, -40, 40, -75, 75)
    scan_pitch: int = -15

    # Guard mode
    max_guard_minutes: float = 10.0
    guard_trigger_cm: float = 100.0
    guard_cooldown_s: float = 10.0
    guard_max_alerts: int = 3
    guard_arm_s: float = 5.0  # time for the presenter to step out of view before guarding starts

    # Personality
    idle_behaviors: bool = True
    idle_fidget_after_s: float = 60.0   # small idle moves after a minute of quiet
    sleep_after_s: float = 240.0        # falls asleep after four quiet minutes

    # Dashboard
    dashboard_port: int = 8000
    camera_stream_port: int = 9000  # served by vilib
    require_token: bool = True
    dashboard_token: str = ""  # fixed token (--token) so shared links stay the same after a restart

    # Storage
    data_dir: Path = field(default_factory=lambda: PROJECT_DIR / "data")

    def ensure_dirs(self) -> None:
        (self.data_dir / "logs").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "snapshots").mkdir(parents=True, exist_ok=True)
