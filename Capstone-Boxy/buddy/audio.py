"""Buddy's ears and voice on the real robot.

Ears:
- wake word: SunFounder's offline Vosk recognizer, matched loosely ("buddy"
  anywhere in the phrase) because Vosk often mishears it
- the command after the wake word: recorded with the mic and transcribed by
  OpenAI Whisper (much more accurate than Vosk small); falls back to Vosk
  if the cloud fails
Voice: SunFounder's Piper text-to-speech.
"""

from __future__ import annotations

import io
import logging
import threading
import time
import wave

from .config import Settings
from .events import EventBus
from .llm import ChatModel, LLMError

log = logging.getLogger("buddy.audio")


class PiperVoice:
    def __init__(self, settings: Settings, bus: EventBus) -> None:
        from pidog.tts import Piper  # also switches the Robot HAT speaker on

        self.bus = bus
        self.tts = Piper(model=settings.piper_voice)
        self._lock = threading.Lock()

    def say(self, text: str) -> None:
        if not text:
            return
        with self._lock:
            try:
                self.tts.say(text)
            except Exception:
                log.exception("TTS failed")
                print(f"\n  [Boxy says] {text}\n", flush=True)


# Whisper invents these on silence or noise; never treat them as commands.
_HALLUCINATIONS = {
    "bye", "bye bye", "goodbye", "thank you", "thanks", "thank you for watching", "thanks for watching",
    "you", "yeah", "okay", "ok", "so", "hmm", "uh", "um", "the end", "subtitles by the amara org community",
}


def clean_transcript(text: str) -> str:
    """Return the command text, or "" when it is empty or a known Whisper hallucination."""
    norm = " ".join("".join(c for c in (text or "").lower() if c.isalnum() or c.isspace()).split())
    return "" if not norm or norm in _HALLUCINATIONS else (text or "").strip()


def wake_match(text: str, keywords: tuple[str, ...]) -> tuple[bool, str]:
    """Return (woke, rest_of_sentence). "hey boxy sit down" -> (True, "sit down").

    Also matches a wake word split in two ("box he" -> "boxhe").
    """
    words = [w.strip(".,!?") for w in (text or "").lower().split()]
    for i, word in enumerate(words):
        if i + 1 < len(words) and word + words[i + 1] in keywords:  # "box he" -> "boxhe"
            return True, " ".join(words[i + 2:])
        if word in keywords:
            return True, " ".join(words[i + 1:])
    return False, ""


class Ears:
    def __init__(self, settings: Settings, model: ChatModel, bus: EventBus) -> None:
        import sounddevice as sd
        from pidog.stt import Vosk

        self.s = settings
        self.model = model
        self.bus = bus
        self.sd = sd
        self.vosk = Vosk(language="en-us")
        info = sd.query_devices(None, "input")
        self.samplerate = int(info["default_samplerate"])
        self.cloud_ok = settings.stt_mode == "cloud"
        # only one thing may hold the microphone at a time (wake listener vs. command)
        self._mic = threading.Lock()
        self._abort = threading.Event()

    def stop(self) -> None:
        """Abort a listen in progress (Vosk returns None, a recording returns None)."""
        self._abort.set()
        self.vosk.stop_listening()

    def _whisper_prompt(self) -> str:
        return f"Hey {self.s.name}! {self.s.name} is a robot dog."

    def _take_mic(self) -> None:
        while not self._mic.acquire(timeout=0.2):
            self.stop()  # keep nudging the wake listener until it lets go

    def wait_for_wake(self) -> tuple[bool, str]:
        """Block until a phrase is heard. Returns (woke, words after the wake word).

        Whisper mode: every spoken phrase is transcribed in the cloud with a hint that
        "Boxy" is a word, because the small offline model does not know that name.
        """
        if not self._mic.acquire(timeout=0.1):
            return False, ""
        try:
            self._abort.clear()
            if self.s.wake_engine == "whisper" and self.cloud_ok:
                wav = self.record_command(start_timeout_s=30.0)
                text = ""
                if wav is not None:
                    try:
                        text = self.model.transcribe(wav, self._whisper_prompt())
                    except LLMError as exc:
                        self.bus.publish("error", where="wake", message=f"{exc} (switching to offline wake word)")
                        self.cloud_ok = False
            else:
                text = self.vosk.listen(stream=False)
        finally:
            self._mic.release()
        if not text:
            return False, ""
        woke, rest = wake_match(text, self.s.wake_keywords)
        if woke:
            self.bus.publish("wake", heard=text)
        else:
            self.bus.publish("overheard", text=text)  # shows on the screen what the mic picked up
        return woke, rest

    def record_command(self, start_timeout_s: float | None = None) -> bytes | None:
        """Record until the speaker stops talking. Returns WAV bytes or None if silent or aborted."""
        start_timeout = start_timeout_s if start_timeout_s is not None else self.s.speech_start_timeout_s
        import numpy as np

        block_s = 0.1
        frames: list[bytes] = []
        started = False
        silent_for = 0.0
        loud_for = 0.0
        waited = 0.0
        total = 0.0
        with self.sd.RawInputStream(samplerate=self.samplerate, channels=1, dtype="int16",
                                    blocksize=int(self.samplerate * block_s)) as stream:
            while total < self.s.max_command_s:
                if self._abort.is_set():
                    return None
                data, _ = stream.read(int(self.samplerate * block_s))
                chunk = bytes(data)
                rms = float(np.sqrt(np.mean(np.frombuffer(chunk, dtype=np.int16).astype(np.float32) ** 2)))
                loud = rms >= self.s.speech_rms_threshold
                if not started:
                    waited += block_s
                    if loud:
                        started = True
                        loud_for = block_s
                        frames.append(chunk)
                    elif waited >= start_timeout:
                        return None
                    continue
                frames.append(chunk)
                total += block_s
                if loud:
                    loud_for += block_s
                silent_for = 0.0 if loud else silent_for + block_s
                if silent_for >= self.s.silence_to_stop_s:
                    break
        if loud_for < self.s.min_speech_s:
            return None  # too short to be a command (a clap, a cough, an echo)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.samplerate)
            wf.writeframes(b"".join(frames))
        return buf.getvalue()

    def listen_command(self) -> str:
        """Capture one spoken command as text. Empty string if nothing was said."""
        self.bus.publish("listening")
        self._take_mic()
        try:
            self._abort.clear()
            if self.cloud_ok:
                wav = self.record_command()
            else:
                return self.vosk.listen(stream=False) or ""
        finally:
            self._mic.release()
        if wav is None:
            return ""
        try:
            heard = self.model.transcribe(wav, self._whisper_prompt())
            cleaned = clean_transcript(heard)
            if heard and not cleaned:
                self.bus.publish("mode", text=f"Ignored noise heard as '{heard}'")
            return cleaned
        except LLMError as exc:
            self.bus.publish("error", where="transcribe", message=str(exc))
            self.cloud_ok = False  # switch to offline ears for the rest of the session
            return ""

    def measure_noise(self, seconds: float = 3.0) -> dict[str, float]:
        """Used by `check` to pick speech_rms_threshold: talk during the measurement."""
        import numpy as np

        levels: list[float] = []
        end = time.monotonic() + seconds
        with self.sd.RawInputStream(samplerate=self.samplerate, channels=1, dtype="int16",
                                    blocksize=int(self.samplerate * 0.1)) as stream:
            while time.monotonic() < end:
                data, _ = stream.read(int(self.samplerate * 0.1))
                arr = np.frombuffer(bytes(data), dtype=np.int16).astype(np.float32)
                levels.append(float(np.sqrt(np.mean(arr ** 2))))
        levels.sort()
        return {"quiet": levels[len(levels) // 10], "loud": levels[-max(1, len(levels) // 10)]}

    def close(self) -> None:
        self.vosk.close()
