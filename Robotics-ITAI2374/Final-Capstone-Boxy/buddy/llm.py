"""OpenAI client: chat with function calling, image description, transcription.

Uses plain `requests` (already installed with SunFounder's libraries), so no
new packages are needed on the Pi. Retries on rate limits, server errors and
network drops with exponential backoff. Error messages never contain the key.
"""

from __future__ import annotations

import base64
import json
import logging
import random
import time
from typing import Any, Protocol

import requests

log = logging.getLogger("buddy.llm")

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """The cloud model could not be reached or refused the request."""


class ChatModel(Protocol):
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
             tool_choice: str = "auto") -> dict[str, Any]: ...
    def describe_image(self, jpeg: bytes, question: str) -> str: ...
    def transcribe(self, wav: bytes, prompt: str = "") -> str: ...


class OpenAIClient:
    def __init__(self, api_key: str, chat_model: str, vision_model: str, transcribe_model: str,
                 timeout_s: float = 30.0, max_retries: int = 3,
                 base_url: str = "https://api.openai.com/v1") -> None:
        self._session = requests.Session()
        self._session.headers["Authorization"] = f"Bearer {api_key}"
        self.chat_model = chat_model
        self.vision_model = vision_model
        self.transcribe_model = transcribe_model
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.base_url = base_url.rstrip("/")

    # --- transport ---
    def _post(self, path: str, *, json_body: dict[str, Any] | None = None,
              files: dict[str, Any] | None = None, data: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        last_problem = "unknown error"
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._session.post(url, json=json_body, files=files, data=data, timeout=self.timeout_s)
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_problem = f"network problem ({type(exc).__name__})"
            else:
                if resp.status_code == 200:
                    return resp.json()
                detail = _error_detail(resp)
                if resp.status_code == 401:
                    raise LLMError("OpenAI rejected the API key (401). Check secret.py.")
                if resp.status_code == 429 and "insufficient_quota" in detail:
                    raise LLMError("The OpenAI account has no credit left (insufficient_quota).")
                if resp.status_code not in RETRY_STATUS:
                    raise LLMError(f"OpenAI error {resp.status_code}: {detail}")
                last_problem = f"OpenAI {resp.status_code}: {detail}"
                retry_after = resp.headers.get("retry-after")
                if retry_after and retry_after.replace(".", "", 1).isdigit():
                    time.sleep(min(float(retry_after), 10.0))
                    continue
            if attempt < self.max_retries:
                delay = min(2 ** attempt, 8) + random.uniform(0, 0.5)
                log.warning("retrying %s in %.1fs after %s", path, delay, last_problem)
                time.sleep(delay)
        raise LLMError(f"Gave up after {self.max_retries + 1} tries: {last_problem}")

    # --- features ---
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
             tool_choice: str = "auto") -> dict[str, Any]:
        body: dict[str, Any] = {"model": self.chat_model, "messages": messages, "temperature": 0.6}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice  # "required" = must act through a tool first
            body["parallel_tool_calls"] = False  # a body can only do one thing at a time
        result = self._post("/chat/completions", json_body=body)
        try:
            return result["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise LLMError("OpenAI returned an unexpected response shape") from exc

    def describe_image(self, jpeg: bytes, question: str) -> str:
        b64 = base64.b64encode(jpeg).decode("ascii")
        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"}},
            ],
        }]
        body = {"model": self.vision_model, "messages": messages, "max_tokens": 200}
        result = self._post("/chat/completions", json_body=body)
        return (result["choices"][0]["message"].get("content") or "").strip()

    def transcribe(self, wav: bytes, prompt: str = "") -> str:
        data = {"model": self.transcribe_model, "language": "en"}
        if prompt:
            data["prompt"] = prompt  # teaches Whisper unusual words, e.g. the name "Boxy"
        result = self._post("/audio/transcriptions", files={"file": ("command.wav", wav, "audio/wav")}, data=data)
        return str(result.get("text", "")).strip()


def _error_detail(resp: requests.Response) -> str:
    try:
        err = resp.json().get("error", {})
        text = f"{err.get('code') or err.get('type') or ''} {err.get('message', '')}".strip()
    except (ValueError, AttributeError):
        text = resp.text[:200]
    # never echo anything that looks like a key back into logs
    return " ".join(w if not w.startswith("sk-") else "sk-***" for w in text.split())


class ScriptedModel:
    """Offline stand-in for tests and rehearsal: replays prepared responses."""

    def __init__(self, replies: list[dict[str, Any]], description: str = "a test room",
                 transcript: str = "hello") -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, Any]]] = []
        self.tool_choices: list[str] = []
        self.description = description
        self.transcript = transcript

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
             tool_choice: str = "auto") -> dict[str, Any]:
        self.calls.append(json.loads(json.dumps(messages)))
        self.tool_choices.append(tool_choice)
        if not self.replies:
            return {"role": "assistant", "content": "Done!"}
        return self.replies.pop(0)

    def describe_image(self, jpeg: bytes, question: str) -> str:
        return self.description

    def transcribe(self, wav: bytes, prompt: str = "") -> str:
        return self.transcript


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> dict[str, Any]:
    """Build an assistant message that calls one tool (used by ScriptedModel scripts)."""
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": call_id, "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args)}}],
    }
