"""Tests that run without the robot (simulated body, eyes and AI)."""

from __future__ import annotations

import json
import threading
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from buddy.agent import Agent, speakable
from buddy.audio import wake_match
from buddy.body import SafetyStop
from buddy.config import KeyProblem, Settings, load_openai_key, validate_openai_key
from buddy.dashboard import Dashboard
from buddy.events import EventBus
from buddy.llm import LLMError, OpenAIClient, ScriptedModel, tool_call
from buddy.mock import MockBody, MockEyes, PrintVoice
from buddy.scenes import SCENES
from buddy.tools import Toolbox
from buddy.tricks import TrickError, TrickStore


@pytest.fixture(autouse=True)
def offline_weather(monkeypatch):
    """Tests never touch the internet: the weather service is faked."""
    monkeypatch.setattr("buddy.knowledge.requests.get", _FakeHTTP().get)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path, guard_cooldown_s=0.05, guard_arm_s=0)
    s.ensure_dirs()
    return s


@pytest.fixture
def rig(settings: Settings):
    bus = EventBus()
    body = MockBody(settings, bus, delay_s=0)
    eyes = MockEyes(body)
    voice = PrintVoice(bus)
    model = ScriptedModel([])
    tricks = TrickStore(settings.data_dir / "tricks.json")
    tb = Toolbox(settings, body, eyes, model, tricks, voice, bus)
    return {"bus": bus, "body": body, "eyes": eyes, "voice": voice, "model": model, "tricks": tricks, "tb": tb}


# ---------------------------------------------------------------- config
def test_key_validation_catches_anthropic_key():
    with pytest.raises(KeyProblem, match="Anthropic"):
        validate_openai_key("sk-ant-abc123")
    with pytest.raises(KeyProblem):
        validate_openai_key("")
    validate_openai_key("sk-proj-abcdef123456")


def test_key_read_from_secret_file_without_importing(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secret = tmp_path / "secret.py"
    secret.write_text('import os\nos.system("echo hacked")\nOPENAI_API_KEY = "sk-test-1234567890"\n')
    assert load_openai_key([secret]) == "sk-test-1234567890"


# ---------------------------------------------------------------- body safety
def test_walk_stops_before_obstacle(rig, settings):
    body = rig["body"]
    body.world.ball_bearing_deg = 180  # ball behind, so the sensor sees the wall
    body.world.wall_distance_cm = settings.safe_distance_cm + 10
    result = body.walk("forward", 6)
    assert result["steps_done"] < 6
    assert "stopped_for_obstacle_cm" in result


def test_walk_refused_on_critical_battery(rig, settings):
    rig["body"].world.battery_v = settings.critical_battery_v - 0.2
    with pytest.raises(SafetyStop, match="battery"):
        rig["body"].walk("forward", 1)


def test_walk_steps_are_capped(rig, settings):
    rig["body"].world.ball_bearing_deg = 180
    rig["body"].world.wall_distance_cm = 10_000
    assert rig["body"].walk("forward", 99)["steps_done"] == settings.max_walk_steps_per_call


def test_unknown_action_and_stop_button(rig):
    with pytest.raises(SafetyStop):
        rig["body"].do_action("backflip")
    rig["body"].emergency_stop()
    with pytest.raises(SafetyStop, match="operator"):
        rig["body"].do_action("sit")


def test_head_angles_clamped(rig):
    assert rig["body"].look(500, -500) == {"yaw": 80, "pitch": -40}


# ---------------------------------------------------------------- tools
def test_tool_errors_become_results_not_crashes(rig):
    out = json.loads(rig["tb"].call("walk", '{"direction": "fly", "steps": 1}'))
    assert out["ok"] is False and "safety_stop" in out
    out = json.loads(rig["tb"].call("no_such_tool", "{}"))
    assert out["ok"] is False
    out = json.loads(rig["tb"].call("walk", "not json"))
    assert out["ok"] is False


def test_scan_then_approach_reaches_ball(rig):
    tb = rig["tb"]
    scan = json.loads(tb.call("scan_for_color", {"color": "red"}))
    assert scan["ok"] and scan["found"]
    approach = json.loads(tb.call("approach_color", {"color": "red"}))
    assert approach["ok"] and approach["arrived"], approach
    assert rig["body"].world.ball_distance_cm < 60


def test_scan_reports_not_found_for_missing_color(rig):
    out = json.loads(rig["tb"].call("scan_for_color", {"color": "blue"}))
    assert out["ok"] and out["found"] is False


def test_trick_create_and_replay(rig):
    steps = SCENES["4"].fallback[0][1]["steps"]
    out = json.loads(rig["tb"].call("create_trick", {"name": "Superhero", "steps": steps}))
    assert out["ok"] and out["saved"] == "superhero"
    out = json.loads(rig["tb"].call("do_trick", {"name": "superhero"}))
    assert out["ok"] and out["steps"] == len(steps)
    assert "woohoo" in rig["body"].sounds_played
    # persisted to disk, survives a restart
    again = TrickStore(rig["tricks"].path)
    assert again.names() == ["superhero"]


def test_trick_validation_rejects_unsafe_steps(rig):
    actions = rig["body"].available_actions()
    with pytest.raises(TrickError):
        rig["tricks"].save("bad", [{"legs": [0] * 8}], actions)
    with pytest.raises(TrickError):
        rig["tricks"].save("bad", [{"wait": 60}], actions)
    with pytest.raises(TrickError):
        rig["tricks"].save("bad", [{"action": "stand"}] * 13, actions)
    with pytest.raises(TrickError):
        rig["tricks"].save("../../etc", [{"action": "stand"}], actions)


# ---------------------------------------------------------------- agent loop
def test_agent_multi_step_ball_hunt(rig, settings):
    model = ScriptedModel([
        tool_call("say", {"text": "Let me look for it."}, "c1"),
        tool_call("scan_for_color", {"color": "red"}, "c2"),
        tool_call("approach_color", {"color": "red"}, "c3"),
        {"role": "assistant", "content": "**Found it!** It was about 110 cm away. 🎉"},
    ])
    tb = rig["tb"]
    tb.model = model
    agent = Agent(settings, model, tb, rig["bus"])
    answer = agent.run("find the red ball")
    assert answer == "Found it! It was about 110 cm away."
    # each tool result was fed back to the model with the matching id
    last_messages = model.calls[-1]
    tool_msgs = [m for m in last_messages if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c1", "c2", "c3"]
    assert json.loads(tool_msgs[2]["content"])["arrived"] is True
    assert agent.history[-1]["content"] == answer


def test_agent_step_limit(rig, settings):
    settings.max_agent_steps = 3
    model = ScriptedModel([tool_call("get_status", {}, f"c{i}") for i in range(10)])
    agent = Agent(settings, model, rig["tb"], rig["bus"])
    assert "tangled" in agent.run("loop forever")


def test_agent_cloud_failure_is_spoken_not_raised(rig, settings):
    class Broken(ScriptedModel):
        def chat(self, messages, tools=None, tool_choice="auto"):
            raise LLMError("network down")
    agent = Agent(settings, Broken([]), rig["tb"], rig["bus"])
    assert agent.run_safely("hello").startswith("My cloud brain")


@pytest.mark.parametrize("key", sorted(SCENES))
def test_every_scene_fallback_runs_cleanly(rig, settings, key):
    agent = Agent(settings, rig["model"], rig["tb"], rig["bus"])
    rig["body"].world.schedule_visitor(0)  # guard scene: someone walks up right away
    scene = SCENES[key]
    agent.run_script(scene.fallback, scene.fallback_closing)
    failures = [e for e in rig["bus"].history() if e["kind"] == "tool_result" and not e["result"]["ok"]]
    assert failures == [], failures


def test_speakable_strips_symbols():
    assert speakable("# Hi *there* 🐶") == "Hi there"


def test_wake_match():
    assert wake_match("hey buddy sit down", ("buddy",)) == (True, "sit down")
    assert wake_match("hey body", ("buddy", "body")) == (True, "")
    assert wake_match("what's up", ("buddy",)) == (False, "")


# ---------------------------------------------------------------- LLM client
class _Resp:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body, self.headers, self.text = status, body, headers or {}, json.dumps(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_llm_retries_then_succeeds(monkeypatch):
    client = OpenAIClient("sk-test-123456789", "m", "m", "w", max_retries=3)
    replies = [_Resp(503, {"error": {"message": "busy"}}),
               _Resp(200, {"choices": [{"message": {"role": "assistant", "content": "ready"}}]})]
    monkeypatch.setattr(client._session, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr("buddy.llm.time.sleep", lambda s: None)
    assert client.chat([{"role": "user", "content": "hi"}])["content"] == "ready"


def test_llm_bad_key_fails_fast_without_leaking(monkeypatch):
    client = OpenAIClient("sk-secret-999999999", "m", "m", "w")
    monkeypatch.setattr(client._session, "post",
                        lambda *a, **k: _Resp(401, {"error": {"message": "Incorrect API key sk-secret-999999999"}}))
    with pytest.raises(LLMError) as exc:
        client.chat([])
    assert "sk-secret" not in str(exc.value)


def test_llm_no_credit_is_explained(monkeypatch):
    client = OpenAIClient("sk-test-123456789", "m", "m", "w")
    monkeypatch.setattr(client._session, "post",
                        lambda *a, **k: _Resp(429, {"error": {"code": "insufficient_quota", "message": "x"}}))
    with pytest.raises(LLMError, match="credit"):
        client.chat([])


# ---------------------------------------------------------------- dashboard
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_dashboard_requires_token_and_accepts_commands():
    bus = EventBus()
    got: list[str] = []
    port = _free_port()
    dash = Dashboard(bus, port, 9000, on_command=got.append, on_scene=got.append,
                     on_talk=lambda: got.append("talk"), on_stop=lambda: got.append("stop"))
    dash.start()
    time.sleep(0.2)
    base = f"http://127.0.0.1:{port}"
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{base}/")
        assert exc.value.code == 403
        page = urllib.request.urlopen(f"{base}/?t={dash.token}").read().decode()
        assert "Boxy Control Center" in page and "/cam?t=" in page and "{{" not in page
        req = urllib.request.Request(f"{base}/api/command", data=b'{"text": "sit"}', method="POST",
                                     headers={"X-Buddy-Token": dash.token, "Content-Type": "application/json"})
        urllib.request.urlopen(req)
        req = urllib.request.Request(f"{base}/api/stop", data=b"{}", method="POST",
                                     headers={"X-Buddy-Token": dash.token})
        urllib.request.urlopen(req)
        assert got == ["sit", "stop"]
    finally:
        dash.stop()


# ---------------------------------------------------------------- new features
from buddy.body import Body  # noqa: E402
from buddy.mood import Mood  # noqa: E402


def test_sound_direction_to_head_yaw():
    assert Body.yaw_for_sound(30) == -30      # right side
    assert Body.yaw_for_sound(150) == -80     # far right, clamped
    assert Body.yaw_for_sound(330) == 30      # left side
    assert Body.yaw_for_sound(180) is None    # behind: the head cannot turn that far
    assert Body.yaw_for_sound(None) is None


def test_mood_changes_with_events():
    m = Mood(energy=50, happiness=50)
    m.petted(True)
    m.petted(True)
    assert m.snapshot().label in ("happy", "excited")
    m.fell_asleep()
    assert m.snapshot().label == "asleep"
    assert m.interacted() is True              # waking him up
    assert m.snapshot().label != "asleep"
    m.walked(100)
    assert m.snapshot().energy < 50
    assert "mood right now" in m.prompt_line()


def test_look_at_person_makes_eye_contact(rig):
    out = json.loads(rig["tb"].call("look_at_person", {}))
    assert out["ok"] and out["found"]
    assert -45 <= rig["body"].head_yaw <= -15  # the simulated presenter stands front-right


def test_guard_mode_raises_alerts_then_ends(rig, settings):
    rig["body"].world.schedule_visitor(0.2)
    out = json.loads(rig["tb"].call("guard_room", {"minutes": 0.5}))
    assert out["ok"] and out["alerts"] == settings.guard_max_alerts
    kinds = [e["kind"] for e in rig["bus"].history()]
    assert "alert" in kinds and kinds.count("guard") == 2
    assert any("Intruder alert" in t for t in rig["voice"].spoken)


def test_guard_mode_stops_on_stop_button(rig):
    import threading
    threading.Timer(0.3, rig["body"].stop_event.set).start()
    out = json.loads(rig["tb"].call("guard_room", {"minutes": 1}))
    assert out["ok"] and out["ended"] == "stopped by operator"


def test_agent_prompt_carries_mood(rig, settings):
    model = ScriptedModel([{"role": "assistant", "content": "Hi!"}])
    rig["tb"].mood.fell_asleep()
    Agent(settings, model, rig["tb"], rig["bus"]).run("hello")
    assert "asleep" in model.calls[0][0]["content"]


def test_dashboard_serves_only_buddy_photos(tmp_path):
    (tmp_path / "view_123.jpg").write_bytes(b"\xff\xd8jpeg")
    (tmp_path / "secret.txt").write_text("nope")
    port = _free_port()
    dash = Dashboard(EventBus(), port, 9000, on_command=print, on_scene=print, on_talk=print,
                     on_stop=print, snapshot_dir=tmp_path)
    dash.start()
    time.sleep(0.2)
    base = f"http://127.0.0.1:{port}"
    try:
        assert urllib.request.urlopen(f"{base}/snap/view_123.jpg?t={dash.token}").read() == b"\xff\xd8jpeg"
        for bad in ("secret.txt", "..%2Fsecret.txt", "view_1.jpg"):
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(f"{base}/snap/{bad}?t={dash.token}")
            assert exc.value.code == 404
    finally:
        dash.stop()


def test_app_nap_and_petting_in_mock(tmp_path):
    from buddy.app import Buddy, Job
    buddy = Buddy(mock=True, ai=False, settings=Settings(data_dir=tmp_path))
    buddy.body.delay_s = 0
    before = buddy.mood.snapshot().happiness
    buddy.handle(Job("touch", "RS"))
    assert buddy.mood.snapshot().happiness > before
    buddy.handle(Job("sleep"))
    assert buddy.mood.snapshot().label == "asleep"
    buddy.handle(Job("fallback", "1"))           # any real job wakes him with a stretch
    assert buddy.mood.snapshot().label != "asleep"
    assert "stretch" in buddy.body.actions_done
    assert any("nap" in t or "dozed" in t for t in buddy.voice.spoken)
    buddy.bus.close()


# ---------------------------------------------------------------- fixes from the first live robot run
from buddy.audio import clean_transcript  # noqa: E402


def test_whisper_hallucinations_are_ignored():
    for noise in ("Bye.", "bye", "Thank you.", "  ", "Yeah.", "Thanks for watching!"):
        assert clean_transcript(noise) == ""
    assert clean_transcript("Show me the trick.") == "Show me the trick."
    assert clean_transcript("bye buddy, see you tomorrow") != ""


def test_wake_word_is_strict_now():
    s = Settings()
    assert wake_match("everybody listen", s.wake_keywords) == (False, "")
    assert wake_match("nice body language", s.wake_keywords) == (False, "")
    assert wake_match("hey boxy sit", s.wake_keywords) == (True, "sit")
    assert wake_match("hey box he what's the weather", s.wake_keywords) == (True, "what's the weather")
    assert wake_match("hey bossy, dance!", s.wake_keywords) == (True, "dance")
    assert wake_match("hey buddy", s.wake_keywords) == (False, "")


def test_trick_steps_with_several_keys_are_split(rig):
    steps = [{"action": "wag tail", "look": {"yaw": 0, "pitch": 0}, "sound": "woohoo", "light": "yellow"},
             {"action": "shake head", "wait": 0.5}]
    key, clean = rig["tricks"].save("no leg trick", steps, rig["body"].available_actions())
    assert [list(s)[0] for s in clean] == ["light", "look", "sound", "action", "action", "wait"]
    with pytest.raises(TrickError, match="not an allowed step type"):
        rig["tricks"].save("bad", [{"action": "sit", "legs": [1, 2]}], rig["body"].available_actions())


def test_agent_stops_repeating_a_failing_tool(rig, settings):
    bad = {"name": "x", "steps": [{"dance": 1}]}
    model = ScriptedModel([tool_call("create_trick", bad, f"c{i}") for i in range(8)]
                          + [{"role": "assistant", "content": "Sorry, I could not make that trick."}])
    agent = Agent(settings, model, rig["tb"], rig["bus"])
    agent.run("invent a trick")
    real_calls = [e for e in rig["bus"].history() if e["kind"] == "tool_result" and e["tool"] == "create_trick"]
    assert len(real_calls) == 2  # third and later attempts are refused without running


def test_zero_volt_reading_is_ignored(tmp_path):
    from buddy.body import RealBody

    class FakeDog:
        def get_battery_voltage(self):
            return 0.0
    body = RealBody.__new__(RealBody)
    body.dog = FakeDog()
    assert body.battery_v() is None


def test_answer_not_spoken_twice(tmp_path):
    from buddy.app import Buddy
    buddy = Buddy(mock=True, ai=False, settings=Settings(data_dir=tmp_path))
    buddy.toolbox.say("Hey there! Time to wake up!")
    buddy._speak("Hey there! Time to wake up!")
    assert buddy.voice.spoken.count("Hey there! Time to wake up!") == 1
    buddy.bus.close()


# ---------------------------------------------------------------- knowledge and new abilities
from buddy.knowledge import Notebook, get_weather, now_info  # noqa: E402


class _FakeHTTP:
    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        if "geocoding" in url:
            body = {"results": [{"name": "Houston", "admin1": "Texas", "country": "United States",
                                 "latitude": 29.76, "longitude": -95.36}]}
        else:
            body = {"current": {"time": "2026-11-20T14:45", "temperature_2m": 61.2, "apparent_temperature": 59.0,
                                "relative_humidity_2m": 55, "weather_code": 2, "wind_speed_10m": 8.1},
                    "daily": {"temperature_2m_max": [66.0], "temperature_2m_min": [48.5],
                              "precipitation_probability_max": [10]}}
        return _Resp(200, body)


def test_weather_lookup_parses_open_meteo():
    w = get_weather("Houston", session=_FakeHTTP())
    assert w["place"] == "Houston, Texas, United States"
    assert w["now_f"] == 61.2 and w["conditions"] == "partly cloudy" and w["today_high_f"] == 66.0


def test_date_time_and_notebook(tmp_path):
    info = now_info("America/Chicago")
    assert info["date"] and info["time"]
    nb = Notebook(tmp_path / "nb.json")
    nb.remember("Trilok likes cricket")
    nb.remember("Trilok likes cricket")
    assert Notebook(tmp_path / "nb.json").facts == ["Trilok likes cricket"]
    assert "cricket" in nb.prompt_block()
    assert nb.forget("cricket") == 1 and nb.prompt_block() == ""


def test_remember_reaches_the_agent_prompt(rig, settings):
    rig["tb"].call("remember", {"fact": "The presenter is Trilok"})
    model = ScriptedModel([{"role": "assistant", "content": "Hi Trilok!"}])
    Agent(settings, model, rig["tb"], rig["bus"]).run("hello")
    assert "The presenter is Trilok" in model.calls[0][0]["content"]


def test_dance_stays_in_place(rig):
    start = (rig["body"].world.heading_deg, rig["body"].world.ball_distance_cm)
    out = json.loads(rig["tb"].call("dance", {"seconds": 5}))
    assert out["ok"] and out["moves"]
    assert (rig["body"].world.heading_deg, rig["body"].world.ball_distance_cm) == start
    assert all(m != "forward" for m in rig["body"].actions_done)


def test_weather_tool_failure_is_a_clean_error(rig, monkeypatch):
    import requests
    def boom(*a, **k):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr("buddy.knowledge.requests.get", boom)
    out = json.loads(rig["tb"].call("get_weather", {"city": "Houston"}))
    assert out["ok"] is False and "weather service" in out["error"]


# ---------------------------------------------------------------- honesty: no pretending in words
from buddy.agent import needs_action  # noqa: E402


def test_action_requests_force_a_tool_first(rig, settings):
    model = ScriptedModel([tool_call("describe_view", {"question": "what is here"}, "c1"),
                           {"role": "assistant", "content": "I see a test room."}])
    Agent(settings, model, rig["tb"], rig["bus"]).run("What do you see?")
    assert model.tool_choices[0] == "required" and model.tool_choices[1] == "auto"


def test_plain_questions_do_not_force_tools(rig, settings):
    model = ScriptedModel([{"role": "assistant", "content": "Neural networks learn by adjusting weights."}])
    Agent(settings, model, rig["tb"], rig["bus"]).run("Explain how a neural network learns")
    assert model.tool_choices == ["auto"]
    assert needs_action("what's the weather right now") and not needs_action("who was Alan Turing")


def test_prompt_sets_default_city(rig, settings):
    model = ScriptedModel([{"role": "assistant", "content": "Hi"}])
    Agent(settings, model, rig["tb"], rig["bus"]).run("hello")
    assert "Houston, Texas" in model.calls[0][0]["content"]



def test_reminder_selfie_and_watch_me(rig):
    fired = []
    rig["tb"].scheduler = lambda seconds, msg: fired.append((seconds, msg))
    out = json.loads(rig["tb"].call("set_reminder", {"minutes": 2, "message": "Time to stretch"}))
    assert out["ok"] and fired == [(120.0, "Time to stretch")]
    out = json.loads(rig["tb"].call("take_selfie", {}))
    assert out["ok"] and "simulated" in out
    out = json.loads(rig["tb"].call("watch_me", {"seconds": 5}))
    assert out["ok"] and out["saw_a_face"] is True


def test_question_answers_trigger_follow_up_listening(tmp_path):
    from buddy.app import Buddy, Job
    buddy = Buddy(mock=True, ai=False, settings=Settings(data_dir=tmp_path))
    class FakeEars:
        def stop(self):
            pass
    buddy.ears = FakeEars()  # pretend a microphone exists
    buddy._maybe_follow_up("Want to play a riddle game?", Job("text", "play a game"))
    assert buddy.jobs.get_nowait() == Job("talk", "followup1")
    buddy._maybe_follow_up("Correct!", Job("talk", "followup1"))
    assert buddy.jobs.empty()
    buddy._maybe_follow_up("Next one?", Job("talk", f"followup{buddy.s.max_followups}"))
    assert buddy.jobs.empty()  # stops after a few follow-ups
    buddy.bus.close()


# ---------------------------------------------------------------- paws, crazy moves, roles, move pad
def test_paw_frames_mirror_left_and_right():
    from buddy.body import paw_frame
    right = paw_frame("right", (-20, 65))
    left = paw_frame("left", (-20, 65))
    assert right[:2] == [30, 60] and right[2:4] == [-20, 65]   # only the right front leg moves
    assert left[2:4] == [-30, -60] and left[:2] == [20, -65]   # mirrored for the left leg
    assert right[4:] == left[4:] == [80, -45, -80, 45]         # back legs never move


def test_paw_and_crazy_moves_run(rig):
    for tool, args in [("paw", {"side": "left", "style": "wave"}), ("paw", {"side": "right", "style": "high_five"}),
                       ("zoomies", {}), ("play_dead", {}), ("crazy_mode", {})]:
        out = json.loads(rig["tb"].call(tool, args))
        assert out["ok"], (tool, out)
    out = json.loads(rig["tb"].call("paw", {"side": "back", "style": "wave"}))
    assert out["ok"] is False


def test_bare_yaw_pitch_trick_step_is_accepted(rig):
    _, clean = rig["tricks"].save("peek", [{"yaw": 30, "pitch": 10}, {"action": "nod"}],
                                  rig["body"].available_actions())
    assert clean[0] == {"look": {"yaw": 30.0, "pitch": 10.0}}


def test_agent_stops_identical_repeats(rig, settings):
    model = ScriptedModel([tool_call("do_move", {"name": "push up"}, f"c{i}") for i in range(6)]
                          + [{"role": "assistant", "content": "I can only do push-ups, not lift a back leg."}])
    Agent(settings, model, rig["tb"], rig["bus"]).run("raise your back leg")
    done = [e for e in rig["bus"].history() if e["kind"] == "tool_result" and e["tool"] == "do_move"
            and e["result"]["ok"]]
    assert len(done) == 2


def test_dashboard_watch_link_cannot_control():
    bus = EventBus()
    got: list = []
    port = _free_port()
    dash = Dashboard(bus, port, 9000, on_command=got.append, on_scene=got.append, on_talk=lambda: None,
                     on_stop=lambda: got.append("stop"), fixed_token="boxy2374",
                     on_action=lambda tool, args, label="": got.append((tool, args)))
    dash.start()
    time.sleep(0.2)
    base = f"http://127.0.0.1:{port}"
    try:
        assert dash.view_token.startswith("watch-") and "boxy2374" not in dash.view_token
        page = urllib.request.urlopen(f"{base}/?t={dash.view_token}").read().decode()
        assert "const ROLE = \"viewer\"" in page and dash.view_token in page and "boxy2374" not in page
        req = urllib.request.Request(f"{base}/api/stop", data=b"{}", method="POST",
                                     headers={"X-Buddy-Token": dash.view_token})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 403
        req = urllib.request.Request(f"{base}/api/action", method="POST",
                                     data=b'{"tool":"paw","args":{"side":"right","style":"wave"}}',
                                     headers={"X-Buddy-Token": "boxy2374"})
        urllib.request.urlopen(req)
        assert got == [("paw", {"side": "right", "style": "wave"})]
    finally:
        dash.stop()


def test_move_pad_rejects_unlisted_tools(tmp_path):
    from buddy.app import Buddy, Job
    buddy = Buddy(mock=True, ai=False, settings=Settings(data_dir=tmp_path))
    buddy.body.delay_s = 0
    buddy.handle(Job("tool", json.dumps({"tool": "forget", "args": {"words": "x"}})))
    assert any(e["kind"] == "error" and "not allowed" in e["message"] for e in buddy.bus.history())
    buddy.handle(Job("tool", json.dumps({"tool": "paw", "args": {"side": "right", "style": "raise", "seconds": 1}})))
    assert "paw right raise" in buddy.body.actions_done
    buddy.bus.close()


def test_sound_sensor_gpio_failure_warns_once_then_recovers(monkeypatch):
    from buddy import body as body_mod
    from buddy.events import EventBus

    class GpioBusy(Exception):
        pass

    class FlakyEars:
        def __init__(self):
            self.broken = True
            self.detect_calls = 0

        def isdetected(self):
            self.detect_calls += 1
            if self.broken:
                raise GpioBusy("'GPIO not allocated'")
            return True

        def read(self):
            return 90

        def busy_reset(self):
            if self.broken:
                raise GpioBusy("'GPIO busy'")

    class Dog:
        ears = FlakyEars()

    clock = [1000.0]
    monkeypatch.setattr(body_mod.time, "monotonic", lambda: clock[0])
    bus = EventBus()
    sub = bus.subscribe()
    rb = body_mod.RealBody.__new__(body_mod.RealBody)
    rb.bus, rb.dog = bus, Dog()

    for _ in range(50):  # the watcher polls every 0.1 s
        assert rb.sound_direction() is None
    assert Dog.ears.detect_calls == 1  # sensor switched off after the first failure
    warnings = []
    while not sub.empty():
        ev = sub.get_nowait()
        if ev.get("kind") == "warning":
            warnings.append(ev)
    assert len(warnings) == 1 and warnings[0]["where"] == "sensor"

    clock[0] += rb.SOUND_RETRY_S + 1  # still broken: retry fails quietly
    assert rb.sound_direction() is None
    Dog.ears.broken = False
    clock[0] += rb.SOUND_RETRY_S + 1  # fixed: recovers and reads again
    assert rb.sound_direction() == 90
    assert rb.sound_direction() == 90


# ---------------------------------------------------------------- public link
def test_tunnel_url_parsing_ignores_api_host():
    from buddy.tunnel import parse_url
    line = "2026-11-20T21:00:00Z INF |  https://brave-otter-sing-lamp.trycloudflare.com  |"
    assert parse_url(line) == "https://brave-otter-sing-lamp.trycloudflare.com"
    assert parse_url("failed to reach https://api.trycloudflare.com/tunnel") is None
    assert parse_url("INF Starting tunnel") is None


def test_tunnel_reports_missing_binary():
    from buddy.tunnel import QuickTunnel, TunnelError
    tunnel = QuickTunnel(8000, binary="")
    tunnel.binary = None
    with pytest.raises(TunnelError, match="setup_public.sh"):
        tunnel.start()


def test_tunnel_reads_url_from_fake_cloudflared(tmp_path):
    from buddy.tunnel import QuickTunnel
    fake = tmp_path / "cloudflared"
    fake.write_text("#!/bin/sh\necho 'INF Requesting new quick Tunnel'\n"
                    "echo 'INF |  https://demo-boxy-test.trycloudflare.com  |'\n"
                    "echo 'INF Registered tunnel connection connIndex=0 location=dfw01'\nsleep 30\n")
    fake.chmod(0o755)
    tunnel = QuickTunnel(8000, binary=str(fake), timeout_s=5)
    try:
        assert tunnel.start() == "https://demo-boxy-test.trycloudflare.com"
        assert tunnel.alive()
    finally:
        tunnel.stop()
    assert not tunnel.alive()


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_dashboard_relays_camera_and_uses_public_links():
    import http.server
    import urllib.request

    class FakeCamera(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = b"--frame\r\nContent-Type: image/jpeg\r\n\r\nJPEGDATA\r\n"
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    cam_port, port = _free_port(), _free_port()
    cam = http.server.ThreadingHTTPServer(("127.0.0.1", cam_port), FakeCamera)
    threading.Thread(target=cam.serve_forever, daemon=True).start()
    dash = Dashboard(EventBus(), port, cam_port, on_command=print, on_scene=print, on_talk=print,
                     on_stop=print, fixed_token="x" * 22)
    dash.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/cam?t={dash.view_token}", timeout=5) as r:
            assert r.headers["Content-Type"].startswith("multipart/x-mixed-replace")
            assert b"JPEGDATA" in r.read()
        dash.public_url = "https://demo-boxy-test.trycloudflare.com"
        assert dash.view_url().startswith("https://demo-boxy-test.trycloudflare.com/?t=watch-")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/?t={dash.token}", timeout=5) as r:
            page = r.read().decode()
        assert "https://demo-boxy-test.trycloudflare.com/?t=" in page and "{{" not in page
    finally:
        dash.stop()
        cam.shutdown()


def test_dashboard_blocks_password_guessing_per_visitor():
    import urllib.error
    import urllib.request
    port = _free_port()
    dash = Dashboard(EventBus(), port, 9000, on_command=print, on_scene=print, on_talk=print,
                     on_stop=print, fixed_token="y" * 22)
    dash.start()
    try:
        def status(token: str, ip: str) -> int:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/?t={token}", headers={"CF-Connecting-IP": ip})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as exc:
                return exc.code
        codes = [status(f"guess{i}", "203.0.113.9") for i in range(25)]
        assert codes[0] == 403 and codes[-1] == 429
        assert status(dash.token, "203.0.113.9") == 429  # blocked even with the right password
        assert status(dash.token, "198.51.100.7") == 200  # other visitors are not affected
    finally:
        dash.stop()


def test_tunnel_that_prints_url_but_never_connects_is_a_failure(tmp_path):
    from buddy.tunnel import QuickTunnel, TunnelError
    fake = tmp_path / "cloudflared"
    fake.write_text("#!/bin/sh\necho 'INF |  https://dead-link-test.trycloudflare.com  |'\n"
                    "echo '2026-11-20T22:06:06Z ERR edge discovery: the DNS query failed'\nexit 1\n")
    fake.chmod(0o755)
    with pytest.raises(TunnelError, match="edge discovery"):
        QuickTunnel(8000, binary=str(fake), timeout_s=5).start()
