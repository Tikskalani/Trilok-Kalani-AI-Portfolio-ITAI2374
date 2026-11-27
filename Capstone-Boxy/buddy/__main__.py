"""Command line entry point.

    sudo python3 -m buddy             run Buddy on the robot
    sudo python3 -m buddy check       pre-flight test of every part
    python3 -m buddy --mock           run on a laptop with a simulated robot
    sudo python3 -m buddy --no-ai     scripted scenes only (no internet needed)
"""

from __future__ import annotations

import argparse
import logging
import secrets
import signal
import sys

from .app import build_or_explain
from .check import run_checks
from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="buddy", description="Buddy, the AI agent robot dog")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "check"])
    parser.add_argument("--mock", action="store_true", help="simulated robot (runs on any computer)")
    parser.add_argument("--no-voice", action="store_true", help="print speech instead of speaking")
    parser.add_argument("--no-mic", action="store_true", help="no wake word; use keyboard or dashboard")
    parser.add_argument("--no-camera", action="store_true", help="run without the camera")
    parser.add_argument("--no-ai", action="store_true", help="no OpenAI calls; scenes use scripted fallbacks")
    parser.add_argument("--skip-audio", action="store_true", help="check: skip mic and Whisper tests")
    parser.add_argument("--port", type=int, default=8000, help="dashboard port (default 8000)")
    parser.add_argument("--token", default="", help="fixed dashboard password so shared links never change")
    parser.add_argument("--public", action="store_true",
                        help="also make a public https link that works on any device, any network")
    parser.add_argument("-v", "--verbose", action="store_true", help="show detailed logs")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if args.command == "check":
        return run_checks(mock=args.mock, skip_audio=args.skip_audio)

    token = args.token.strip()
    if args.public and len(token) < 16:
        # On the open internet a short password could be guessed, so public mode always
        # uses a long random one (the public address changes every start anyway).
        if token:
            print("Note: --token is too short for a public link, using a strong random one instead.")
        token = secrets.token_urlsafe(16)
    buddy = build_or_explain(mock=args.mock, voice=not args.no_voice, mic=not args.no_mic,
                             camera=not args.no_camera, ai=not args.no_ai, public=args.public,
                             settings=Settings(dashboard_port=args.port, dashboard_token=token))
    if buddy is None:
        return 2

    def _stop_on_signal(signum: int, _frame: object) -> None:
        # "pkill" sends SIGTERM: treat it like Ctrl+C so the camera, GPIO and servos are released cleanly
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop_on_signal)
    if hasattr(signal, "SIGHUP"):  # Linux only (the SSH window was closed); Windows has no SIGHUP
        signal.signal(signal.SIGHUP, _stop_on_signal)
    buddy.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
