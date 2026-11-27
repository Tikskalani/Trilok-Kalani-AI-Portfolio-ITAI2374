"""Pre-flight check: tests all 12 parts of Buddy one by one, with a PASS/FAIL table.

Run this first every time you sit down with the robot:
    sudo python3 -m buddy check
Each step tells you what to do (for example "clap on my left side").
"""

from __future__ import annotations

import time
import traceback
from collections.abc import Callable

from .config import Settings, load_openai_key, mask_key
from .events import EventBus


def run_checks(mock: bool = False, skip_audio: bool = False) -> int:
    s = Settings()
    s.ensure_dirs()
    bus = EventBus()
    results: list[tuple[str, bool, str]] = []
    ctx: dict = {}

    def step(name: str, fn: Callable[[], str]) -> None:
        print(f"\n--- {name} ---", flush=True)
        try:
            detail = fn()
            results.append((name, True, detail))
            print(f"PASS  {detail}")
        except Exception as exc:
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
            print(f"FAIL  {type(exc).__name__}: {exc}")
            traceback.print_exc(limit=1)

    def key() -> str:
        ctx["key"] = load_openai_key()
        return f"key format OK ({mask_key(ctx['key'])})"

    def cloud() -> str:
        from .llm import OpenAIClient
        ctx["model"] = OpenAIClient(ctx["key"], s.chat_model, s.vision_model, s.transcribe_model,
                                    s.request_timeout_s, s.max_retries)
        t0 = time.monotonic()
        reply = ctx["model"].chat([{"role": "user", "content": "Reply with the single word: ready"}])
        return f"{s.chat_model} answered '{(reply.get('content') or '').strip()}' in {time.monotonic() - t0:.1f}s"

    def body() -> str:
        if mock:
            from .mock import MockBody
            ctx["body"] = MockBody(s, bus, delay_s=0)
        else:
            from .body import RealBody
            ctx["body"] = RealBody(s, bus)
        st = ctx["body"].status()
        v = st["battery_v"]
        warn = "  (LOW: plug in the charger!)" if v is not None and v < s.low_battery_v else ""
        return f"battery {v} V{warn}, distance ahead {st['distance_cm']} cm"

    def head() -> str:
        b = ctx["body"]
        for yaw, pitch in [(40, 0), (-40, 0), (0, 15), (0, 0)]:
            b.look(yaw, pitch)
        return "head moved left, right, up, center"

    def moves() -> str:
        b = ctx["body"]
        b.do_action("stand")
        b.do_action("wag tail")
        b.do_action("sit")
        b.play_sound("single_bark_1")
        return "stand, wag tail, sit, bark"

    def voice() -> str:
        if mock:
            return "skipped in mock mode"
        from .audio import PiperVoice
        PiperVoice(s, bus).say("Testing my voice. One, two, three.")
        return "did you hear 'Testing my voice'? If not, check the speaker switch and volume"

    def camera() -> str:
        if mock:
            from .mock import MockEyes
            ctx["eyes"] = MockEyes(ctx["body"])
            return "mock camera"
        from .eyes import RealEyes
        eyes = RealEyes()
        eyes.start()
        ctx["eyes"] = eyes
        path = eyes.snapshot(s.data_dir / "snapshots" / "check.jpg")
        if path is None:
            raise RuntimeError("camera started but no photo was saved")
        ctx["photo"] = path
        return f"photo saved to {path}"

    def vision() -> str:
        if "photo" not in ctx:
            return "skipped (no photo)"
        text = ctx["model"].describe_image(ctx["photo"].read_bytes(), "Describe this photo in one sentence.")
        return f"vision model says: {text}"

    def face() -> str:
        input("Stand about 1 m in front of Buddy, look at his nose camera, then press Enter... ")
        ctx["body"].look(0, 10)
        for _ in range(10):
            obs = ctx["eyes"].find_face()
            if obs["found"]:
                return f"face found: offset {obs['x_offset']} px, size {obs['width_px']} px"
        raise RuntimeError("no face detected: face the camera, improve the light, stand a bit closer")

    def sound_dir() -> str:
        input("Sound direction test: press Enter, then clap twice on Buddy's LEFT side... ")
        end = time.monotonic() + 5
        while time.monotonic() < end:
            d = ctx["body"].sound_direction()
            if d is not None:
                yaw = ctx["body"].yaw_for_sound(d)
                side = "left" if yaw and yaw > 0 else ("right" if yaw and yaw < 0 else "front/behind")
                if side != "left":
                    raise RuntimeError(f"heard {d} degrees ({side} side) but you clapped on the left: "
                                       "clap closer to his left ear, or check the sensor cable")
                return f"heard sound at {d} degrees, the left side, correct"
            time.sleep(0.05)
        raise RuntimeError("no sound direction detected in 5 seconds")

    def mic() -> str:
        if mock or skip_audio:
            return "skipped"
        from .audio import Ears
        ears = Ears(s, ctx["model"], bus)
        ctx["ears"] = ears
        input("Mic level test: press Enter, then talk normally for 3 seconds... ")
        levels = ears.measure_noise(3.0)
        suggestion = max(200.0, (levels["quiet"] + levels["loud"]) / 2)
        return (f"quiet {levels['quiet']:.0f}, loud {levels['loud']:.0f}. Current threshold "
                f"{s.speech_rms_threshold:.0f}; a good value here is about {suggestion:.0f} "
                "(change speech_rms_threshold in buddy/config.py if far off)")

    def whisper() -> str:
        if "ears" not in ctx:
            return "skipped"
        input("Speech test: press Enter, then say 'what is the weather in Houston' ... ")
        wav = ctx["ears"].record_command()
        if wav is None:
            raise RuntimeError("no speech detected: lower speech_rms_threshold or speak closer")
        return f"Whisper heard: '{ctx['model'].transcribe(wav)}'"

    step("1. API key", key)
    if "key" in ctx:
        step("2. Cloud brain (chat)", cloud)
    step("3. Body, battery, distance sensor", body)
    if "body" in ctx:
        step("4. Head servos", head)
        step("5. Moves and sound", moves)
    step("6. Voice (Piper)", voice)
    if "body" in ctx:
        step("7. Camera", camera)
    if "model" in ctx:
        step("8. Vision model", vision)
    if "eyes" in ctx:
        step("9. Face detection", face)
    if "body" in ctx:
        step("10. Sound direction", sound_dir)
    if "model" in ctx:
        step("11. Microphone level", mic)
        step("12. Whisper speech recognition", whisper)

    if "ears" in ctx:
        ctx["ears"].close()
    if "eyes" in ctx:
        ctx["eyes"].close()
    if "body" in ctx:
        ctx["body"].close()

    print("\n================ RESULT ================")
    failed = 0
    for name, ok, detail in results:
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    print("========================================")
    print("All good, run:  sudo python3 -m buddy" if not failed else f"{failed} check(s) failed. Fix those first.")
    return 1 if failed else 0
