"""Live facts Buddy can look up: weather, date and time, and his own notebook.

Weather comes from Open-Meteo (free, no API key). The notebook is a small JSON
file of facts people asked him to remember ("my name is Trilok"), which he
reads back into every conversation.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# WMO weather codes used by Open-Meteo
WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm",
    96: "thunderstorm with hail", 99: "thunderstorm with heavy hail",
}


class KnowledgeError(RuntimeError):
    pass


def get_weather(city: str, timeout_s: float = 10.0, session: Any = requests) -> dict[str, Any]:
    city = str(city).strip()[:80]
    if not city:
        raise KnowledgeError("Which city?")
    try:
        geo = session.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "en"}, timeout=timeout_s)
        geo.raise_for_status()
        places = geo.json().get("results") or []
        if not places:
            raise KnowledgeError(f"I couldn't find a place called {city}.")
        p = places[0]
        fc = session.get(FORECAST_URL, timeout=timeout_s, params={
            "latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto", "forecast_days": 1,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        })
        fc.raise_for_status()
        data = fc.json()
    except requests.RequestException as exc:
        raise KnowledgeError(f"The weather service did not answer ({type(exc).__name__}).") from exc
    cur, day = data.get("current", {}), data.get("daily", {})

    def first(key: str) -> Any:
        values = day.get(key) or [None]
        return values[0]

    return {
        "place": ", ".join(x for x in (p.get("name"), p.get("admin1"), p.get("country")) if x),
        "as_of": cur.get("time"),
        "now_f": cur.get("temperature_2m"),
        "feels_like_f": cur.get("apparent_temperature"),
        "conditions": WEATHER_CODES.get(cur.get("weather_code"), "unknown"),
        "humidity_pct": cur.get("relative_humidity_2m"),
        "wind_mph": cur.get("wind_speed_10m"),
        "today_high_f": first("temperature_2m_max"),
        "today_low_f": first("temperature_2m_min"),
        "rain_chance_pct": first("precipitation_probability_max"),
        "source": "Open-Meteo",
    }


def now_info(tz: str) -> dict[str, Any]:
    try:
        now = datetime.now(ZoneInfo(tz))
    except Exception:
        now = datetime.now().astimezone()
    return {"date": now.strftime("%A, %B %d, %Y"), "time": now.strftime("%I:%M %p").lstrip("0"),
            "timezone": str(now.tzinfo)}


class Notebook:
    """Facts Buddy was asked to remember. Small, local, and shown to the AI every turn."""

    MAX_FACTS = 30

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        try:
            self.facts: list[str] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        except (json.JSONDecodeError, OSError):
            self.facts = []

    def remember(self, fact: str) -> int:
        fact = " ".join(str(fact).split())[:200]
        if not fact:
            raise KnowledgeError("There was nothing to remember.")
        with self._lock:
            if fact not in self.facts:
                self.facts.append(fact)
                self.facts = self.facts[-self.MAX_FACTS:]
                self._write()
            return len(self.facts)

    def forget(self, words: str) -> int:
        words = str(words).lower().strip()
        with self._lock:
            before = len(self.facts)
            self.facts = [f for f in self.facts if words not in f.lower()]
            self._write()
            return before - len(self.facts)

    def prompt_block(self) -> str:
        with self._lock:
            if not self.facts:
                return ""
            return "Things people asked you to remember:\n" + "\n".join(f"- {f}" for f in self.facts)

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.facts, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
