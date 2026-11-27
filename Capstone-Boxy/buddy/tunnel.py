"""Public link: a Cloudflare quick tunnel so the dashboard works from any device on any network.

How it works: `cloudflared` on the Pi opens an OUTBOUND encrypted connection to
Cloudflare and gets a random https://<words>.trycloudflare.com address. Visitors
reach Cloudflare, Cloudflare forwards to the Pi through that connection. Nothing
is opened on the college network (no port forwarding), and the link stops working
the moment Boxy stops.

Free, no account. Trade-offs: the address changes every time Boxy starts, and
Cloudflare gives no uptime guarantee for quick tunnels (fine for a class demo).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger("buddy.tunnel")

URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
# cloudflared prints the address BEFORE it has connected; only this line means visitors can get through
CONNECTED_RE = re.compile(r"Registered tunnel connection", re.I)
BIN_DIR = Path(__file__).resolve().parent.parent / "bin"


class TunnelError(RuntimeError):
    """The public link could not be created."""


def find_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    for name in ("cloudflared", "cloudflared.exe"):  # a copy next to the project (Linux or Windows)
        if (BIN_DIR / name).is_file():
            return str(BIN_DIR / name)
    return None


def parse_url(line: str) -> str | None:
    match = URL_RE.search(line)
    # cloudflared also prints https://api.trycloudflare.com in some messages; that is not our link
    if match and not match.group(0).startswith("https://api."):
        return match.group(0)
    return None


class QuickTunnel:
    def __init__(self, local_port: int, binary: str | None = None, timeout_s: float = 45.0,
                 on_closed: Callable[[], None] | None = None) -> None:
        self.local_port = local_port
        self.on_closed = on_closed
        self.binary = binary or find_cloudflared()
        self.timeout_s = timeout_s
        self.url = ""
        self.connected = False
        self.last_error = ""
        self._proc: subprocess.Popen[str] | None = None
        self._ready = threading.Event()
        self._stopping = False

    def start(self) -> str:
        """Start cloudflared and wait for the public address. Raises TunnelError."""
        if not self.binary:
            raise TunnelError("cloudflared is not installed. Run: bash ~/buddy_capstone/setup_public.sh")
        cmd = [self.binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.local_port}"]
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          text=True, bufsize=1)
        except OSError as exc:
            raise TunnelError(f"could not start cloudflared: {exc}") from exc
        threading.Thread(target=self._read_output, name="tunnel", daemon=True).start()
        if not self._ready.wait(self.timeout_s) or not (self.url and self.connected):
            self.stop()
            hint = f" Last message: {self.last_error}" if self.last_error else ""
            raise TunnelError("could not connect to Cloudflare (no internet, or this network blocks "
                              f"tunnels). The Wi-Fi links still work.{hint}")
        return self.url

    def _read_output(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:  # keep draining so cloudflared never blocks on a full pipe
            log.debug("cloudflared: %s", line.rstrip())
            if " ERR " in line:
                self.last_error = line.split(" ERR ", 1)[1].strip()[:160]
            if not self.url:
                self.url = parse_url(line) or ""
            if self.url and not self.connected and CONNECTED_RE.search(line):
                self.connected = True
                self._ready.set()
        self._ready.set()  # process exited; unblock start()
        if self.connected:
            log.warning("public tunnel closed")
            self.connected = False
            if self.on_closed and not self._stopping:
                self.on_closed()

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self) -> None:
        self._stopping = True
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
