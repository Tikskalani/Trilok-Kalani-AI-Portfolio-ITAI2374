"""Turn a session log into numbers for the capstone report.

    python3 -m buddy.report data/logs/session_YYYYMMDD_HHMMSS.jsonl

Prints, per request: what was heard, how many tool calls, total time, and
whether any step was blocked; then averages per tool. All numbers come from
the log, so they are real measurements from the robot.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def summarize(path: Path) -> str:
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows: list[tuple[str, int, float, int]] = []
    tool_times: dict[str, list[float]] = defaultdict(list)
    current: dict | None = None
    for ev in events:
        kind = ev["kind"]
        if kind == "heard":
            current = {"text": ev.get("text", ""), "start": ev["ts"], "tools": 0, "blocked": 0}
        elif kind == "tool_result":
            res = ev.get("result", {})
            tool_times[ev.get("tool", "?")].append(float(res.get("seconds", 0)))
            if current is not None:
                current["tools"] += 1
                current["blocked"] += 0 if res.get("ok") else 1
        elif kind == "answer" and current is not None:
            rows.append((current["text"][:50], current["tools"], ev["ts"] - current["start"], current["blocked"]))
            current = None
    out = [f"Session: {path.name}", "", f"{'Request':52} {'tools':>5} {'seconds':>8} {'blocked':>7}"]
    out += [f"{t:52} {n:>5} {s:>8.1f} {b:>7}" for t, n, s, b in rows]
    if rows:
        durations = [r[2] for r in rows]
        out += ["", f"Requests: {len(rows)}   median time: {statistics.median(durations):.1f}s   "
                    f"longest: {max(durations):.1f}s"]
    out += ["", f"{'Tool':20} {'calls':>5} {'avg s':>7} {'max s':>7}"]
    for tool, times in sorted(tool_times.items()):
        out.append(f"{tool:20} {len(times):>5} {statistics.mean(times):>7.2f} {max(times):>7.2f}")
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(summarize(Path(sys.argv[1])))
