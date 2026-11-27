"""Event bus: everything Buddy hears, thinks and does is published here.

The dashboard streams these events live, and every event is also appended to a
JSON-lines log file so the session can be reviewed for the final report.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

log = logging.getLogger("buddy.events")


class EventBus:
    def __init__(self, log_path: Path | None = None, history: int = 300) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._history: deque[dict[str, Any]] = deque(maxlen=history)
        self._log_file = log_path.open("a", encoding="utf-8") if log_path else None

    def publish(self, kind: str, **data: Any) -> dict[str, Any]:
        event = {"ts": round(time.time(), 3), "kind": kind, **data}
        with self._lock:
            self._history.append(event)
            subscribers = list(self._subscribers)
            if self._log_file:
                self._log_file.write(json.dumps(event, default=str) + "\n")
                self._log_file.flush()
        for sub in subscribers:
            try:
                sub.put_nowait(event)
            except queue.Full:
                log.debug("dropping event for a slow dashboard client")
        log.info("%s %s", kind, {k: v for k, v in data.items() if k != "image"})
        return event

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=500)
        with self._lock:
            for event in self._history:
                q.put_nowait(event)
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._history)

    def close(self) -> None:
        with self._lock:
            if self._log_file:
                self._log_file.close()
                self._log_file = None
