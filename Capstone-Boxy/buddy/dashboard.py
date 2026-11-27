"""Live "thinking screen": a small web server on the Pi (standard library only).

Open http://<pi-ip>:8000/?t=<token> on the projector laptop. It shows the
camera feed, every thought and tool call as it happens, and big buttons for
the demo scenes and an emergency stop.

The token keeps classmates on the same Wi-Fi from driving the robot.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import queue
import re
import secrets
import threading
import time
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from collections.abc import Callable
from urllib.parse import parse_qs, urlparse

from .events import EventBus

log = logging.getLogger("buddy.dashboard")
STATIC = Path(__file__).resolve().parent / "static" / "index.html"
SNAP_NAME = re.compile(r"^[a-z]+_\d+\.jpg$")  # only Buddy's own photo names, no paths
MAX_CAMERA_VIEWERS = 8  # each viewer is one MJPEG stream the Pi must send; protect its CPU and Wi-Fi
BAD_TOKEN_LIMIT = 20  # wrong passwords allowed per visitor per minute before they are blocked


def _lan_ip() -> str:
    """This machine's address on the local network, so the printed link works as-is."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))  # no packet is sent; this only picks the outgoing interface
            return sock.getsockname()[0]
    except OSError:
        return "localhost"


class Dashboard:
    def __init__(self, bus: EventBus, port: int, camera_port: int,
                 on_command: Callable[[str], None], on_scene: Callable[[str], None],
                 on_talk: Callable[[], None], on_stop: Callable[[], None],
                 snapshot_dir: Path | None = None, require_token: bool = True,
                 on_idle: Callable[[], None] | None = None, robot_name: str = "Boxy",
                 on_action: Callable[[str, dict[str, Any], str], None] | None = None,
                 fixed_token: str = "") -> None:
        self.bus = bus
        self.port = port
        self.camera_port = camera_port
        self.snapshot_dir = snapshot_dir
        # Two links: the control token can drive the robot, the watch token can only look.
        # A fixed token (--token) keeps the links the same every time Boxy starts, so they can be shared.
        if not require_token:
            self.token, self.view_token = "", ""
        elif fixed_token:
            # the watch token is a one-way hash, so nobody can turn a watch link into a control link
            digest = hashlib.sha256(f"boxy-watch:{fixed_token}".encode()).hexdigest()[:10]
            self.token, self.view_token = fixed_token, f"watch-{digest}"
        else:
            self.token, self.view_token = secrets.token_hex(3), secrets.token_hex(4)
        self.handlers = {"command": on_command, "scene": on_scene, "talk": on_talk, "stop": on_stop}
        if on_idle is not None:
            self.handlers["idle"] = on_idle
        self.on_action = on_action
        self.robot_name = robot_name
        self.public_url = ""  # set when the Cloudflare tunnel is up; then links work from anywhere
        self._server: ThreadingHTTPServer | None = None
        self._camera_slots = threading.BoundedSemaphore(MAX_CAMERA_VIEWERS)
        self._bad_tokens: dict[str, deque[float]] = {}
        self._bad_lock = threading.Lock()

    def lan_base(self) -> str:
        return f"http://{_lan_ip()}:{self.port}"

    def base(self) -> str:
        return self.public_url or self.lan_base()

    def url_hint(self, base: str | None = None) -> str:
        suffix = f"/?t={self.token}" if self.token else "/"
        return f"{base or self.base()}{suffix}"

    def view_url(self, base: str | None = None) -> str:
        suffix = f"/?t={self.view_token}" if self.view_token else "/"
        return f"{base or self.base()}{suffix}"

    def note_bad_token(self, client: str) -> bool:
        """Record a wrong password. True when this visitor has now tried too many times."""
        now = time.monotonic()
        with self._bad_lock:
            hits = self._bad_tokens.setdefault(client, deque())
            while hits and now - hits[0] > 60:
                hits.popleft()
            hits.append(now)
            if len(self._bad_tokens) > 1000:  # never let the table grow without bound
                self._bad_tokens = {client: hits}
            return len(hits) > BAD_TOKEN_LIMIT

    def is_blocked(self, client: str) -> bool:
        now = time.monotonic()
        with self._bad_lock:
            hits = self._bad_tokens.get(client)
            return bool(hits) and sum(1 for t in hits if now - t <= 60) > BAD_TOKEN_LIMIT

    def role_for(self, supplied: str) -> str | None:
        """'control', 'viewer', or None (no access)."""
        if not self.token:
            return "control"
        if supplied and secrets.compare_digest(supplied, self.token):
            return "control"
        if supplied and self.view_token and secrets.compare_digest(supplied, self.view_token):
            return "viewer"
        return None

    def start(self) -> None:
        dashboard = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:  # keep the terminal clean
                log.debug(fmt, *args)

            def _role(self) -> str | None:
                query = parse_qs(urlparse(self.path).query)
                supplied = self.headers.get("X-Buddy-Token") or (query.get("t") or [""])[0]
                return dashboard.role_for(supplied)

            def _client(self) -> str:
                ip = self.client_address[0]
                # through the tunnel every visitor arrives from cloudflared on this Pi; Cloudflare
                # puts the real address in a header. Only trust that header from loopback.
                if ip in ("127.0.0.1", "::1"):
                    return self.headers.get("CF-Connecting-IP") or ip
                return ip

            def _authorized(self) -> bool:
                client = self._client()
                if dashboard.is_blocked(client):
                    return False
                if self._role() is not None:
                    return True
                dashboard.note_bad_token(client)
                return False

            def _send(self, status: int, body: bytes, ctype: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _deny(self) -> None:
                if dashboard.is_blocked(self._client()):
                    self._send(HTTPStatus.TOO_MANY_REQUESTS, b"Too many wrong links. Wait a minute.", "text/plain")
                else:
                    self._send(HTTPStatus.FORBIDDEN, b"Add ?t=<token> from the terminal to the URL.", "text/plain")

            def do_GET(self) -> None:
                if not self._authorized():
                    self._deny()
                    return
                path = urlparse(self.path).path
                if path == "/":
                    role = self._role() or "viewer"
                    html = (STATIC.read_text(encoding="utf-8")
                            .replace("{{CAMERA_PORT}}", str(dashboard.camera_port))
                            .replace("{{NAME}}", dashboard.robot_name)
                            .replace("{{ROLE}}", role)
                            .replace("{{VIEW_URL}}", dashboard.view_url())
                            .replace("{{CONTROL_URL}}", dashboard.url_hint() if role == "control" else "")
                            .replace("{{PUBLIC}}", "yes" if dashboard.public_url else ""))
                    self._send(HTTPStatus.OK, html.encode(), "text/html; charset=utf-8")
                elif path == "/events":
                    self._stream_events()
                elif path == "/cam":
                    self._proxy_camera()
                elif path.startswith("/snap/"):
                    self._send_photo(path.removeprefix("/snap/"))
                else:
                    self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

            def do_POST(self) -> None:
                if not self._authorized():
                    self._deny()
                    return
                if self._role() != "control":  # watchers can look but never drive
                    self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain")
                    return
                path = urlparse(self.path).path.removeprefix("/api/")
                length = min(int(self.headers.get("Content-Length") or 0), 10_000)
                try:
                    payload = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    self._send(HTTPStatus.BAD_REQUEST, b"bad json", "text/plain")
                    return
                if path == "action" and dashboard.on_action is not None:
                    tool = str(payload.get("tool", ""))
                    args = payload.get("args") or {}
                    if not isinstance(args, dict):
                        self._send(HTTPStatus.BAD_REQUEST, b"args must be an object", "text/plain")
                        return
                    dashboard.on_action(tool, args, str(payload.get("label", ""))[:60])
                    self._send(HTTPStatus.OK, b'{"ok":true}', "application/json")
                    return
                handler = dashboard.handlers.get(path)
                if handler is None:
                    self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
                    return
                if path == "command":
                    text = str(payload.get("text", "")).strip()[:500]
                    if not text:
                        self._send(HTTPStatus.BAD_REQUEST, b"empty", "text/plain")
                        return
                    handler(text)
                elif path == "scene":
                    handler(str(payload.get("key", "")))
                else:
                    handler()
                self._send(HTTPStatus.OK, b'{"ok":true}', "application/json")

            def _send_photo(self, name: str) -> None:
                folder = dashboard.snapshot_dir
                if folder is None or not SNAP_NAME.match(name) or not (folder / name).is_file():
                    self._send(HTTPStatus.NOT_FOUND, b"no such photo", "text/plain")
                    return
                self._send(HTTPStatus.OK, (folder / name).read_bytes(), "image/jpeg")

            def _proxy_camera(self) -> None:
                """Relay vilib's camera stream through this port.

                The browser then needs only one address, which is what makes the camera work
                through the public https link (a separate http://...:9000 address would be
                blocked by the browser as mixed content, and is not reachable from outside).
                """
                if not dashboard._camera_slots.acquire(blocking=False):
                    self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"too many camera viewers", "text/plain")
                    return
                conn = http.client.HTTPConnection("127.0.0.1", dashboard.camera_port, timeout=10)
                try:
                    try:
                        conn.request("GET", "/mjpg")
                        upstream = conn.getresponse()
                    except OSError:
                        self._send(HTTPStatus.BAD_GATEWAY, b"camera is not running", "text/plain")
                        return
                    if upstream.status != 200:
                        self._send(HTTPStatus.BAD_GATEWAY, b"camera is not running", "text/plain")
                        return
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", upstream.getheader("Content-Type",
                                                                        "multipart/x-mixed-replace"))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    while True:
                        chunk = upstream.read1(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
                    pass  # the viewer closed the tab, or the camera stopped
                finally:
                    conn.close()
                    dashboard._camera_slots.release()

            def _stream_events(self) -> None:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                sub = dashboard.bus.subscribe()
                try:
                    while True:
                        try:
                            event = sub.get(timeout=15)
                            line = f"data: {json.dumps(event, default=str)}\n\n"
                        except queue.Empty:
                            line = ": keepalive\n\n"
                        self.wfile.write(line.encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    dashboard.bus.unsubscribe(sub)

        self._server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, name="dashboard", daemon=True).start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
