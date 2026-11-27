# Boxy, an AI agent that drives a robot dog

ITAI 2374 final capstone, Fall 2026, Houston Community College. Trilok Kalani.

Boxy is a SunFounder PiDog (Raspberry Pi 5, 12 servos, nose camera, ultrasonic sensor, touch sensors, sound direction sensor) controlled by a language model agent. You say "hey Boxy" and give it a goal in normal speech. The agent decides which steps to take, runs them on the robot through tools, looks at each result and then answers out loud. A web dashboard shows the camera and every step the agent takes while it happens.

![Dashboard in mock mode](results/dashboard_mock_mode.png)

*The dashboard running in mock mode on a laptop (no robot attached, so the camera panel is empty).*

## Problem

In the class labs the PiDog could already talk using SunFounder's voice example (Lab 11 and 12). The problem with that example is that the model writes one reply plus a fixed list of actions at the end. It never finds out what actually happened. If the camera sees nothing, or there is a wall in front of the robot, the model still answers as if everything worked. It also can't do anything that takes more than one step, like "look around and tell me what you see, then wave at whoever is there".

I wanted a robot that can act, check, and adjust, the way an agent does. I also wanted it to be safe enough to run in a classroom full of people.

## Approach

The main idea is an agent loop using OpenAI function calling (gpt-4o-mini):

1. The request comes in from the wake word ("hey Boxy", recorded and transcribed with Whisper), the dashboard, or the keyboard.
2. The model gets the request plus a list of 27 tools (move, walk, look, describe what the camera sees, weather, remember a fact, invent a trick, guard the room and so on).
3. It calls one tool. The tool runs on the robot and returns a JSON result, for example the distance in front of the robot or a description of the camera image.
4. The model reads the result and picks the next tool, or answers. The loop stops after at most 12 steps.

Some design decisions I made along the way:

- **Safety lives in one place.** `body.py` is the only file allowed to move servos. It has an action whitelist, a cap on walking steps, an automatic stop when the ultrasonic sensor sees an obstacle, a battery check and a STOP button. The model can ask for anything, but body.py decides what actually happens.
- **The model is forced to act before it talks** when a request needs the robot (seeing, moving, weather). Early versions sometimes made up what the camera saw without ever calling the camera tool. Setting `tool_choice` to "required" on the first step fixed that.
- **Loop guards.** If the same tool fails twice, or the same call repeats more than twice, the agent is told to stop and answer honestly. Before this was added, one test run did six push-ups in a row and then claimed it did something else.
- **Wake word.** I started with Vosk (offline) for the wake word, but it could not recognize the made-up name "Boxy". I switched to Whisper with a prompt hint that contains the name.
- **A mock robot** (`mock.py`) simulates the body, camera and sensors, so I could test everything on a laptop without the dog.
- **When a sensor fails, the robot keeps going.** For example, if the sound direction sensor's GPIO pin is busy, Boxy turns that one feature off, shows a warning on the dashboard and keeps working.

### What came from the class examples and what I built

| From SunFounder / class labs | Built for this project |
|---|---|
| `pidog` library: servo control, ActionFlow and preset actions (sit, stand, wag and so on) | The agent loop, the 27 tools and their JSON results (`agent.py`, `tools.py`) |
| `vilib` camera library: video stream, color and face detection, photos | The safety layer around the robot (`body.py`) |
| Voice example from Lab 11/12 (Vosk, Piper text to speech, one-shot GPT reply) | Wake word with Whisper, follow-up questions without the wake word (`audio.py`) |
| Hand shake and high five leg angles | Paw control for left and right paw, trick creation and saving (`tricks.py`) |
| | Live dashboard with watch-only links for classmates, and an optional public link (`dashboard.py`, `tunnel.py`) |
| | Mood and idle behavior, guard mode, live weather (Open-Meteo), reminders, a notebook of remembered facts |
| | Mock robot for testing, pre-flight check, 64 automated tests |

### Use of AI tools

I used Claude (Anthropic's AI assistant) as a coding partner on this project: for planning the architecture, writing and debugging code, and fixing problems that came up during the live robot tests. I tested everything on the robot myself, made the design decisions, and I can explain each part of the code.

## Results

What works on the real robot (tested in class, November 2026):

- Wake word and spoken commands, with follow-up questions without saying the name again
- "What do you see?" (camera photo described by the vision model)
- Live weather and date/time answers
- Remembering facts ("my name is Trilok, remember that") and using them later
- Reminders ("remind me in 2 minutes")
- Guard mode
- Live dashboard on the projector, plus watch-only links for classmates

Testing:

- 64 automated tests (pytest) and a clean ruff lint check. Latest run: see `results/test_results.txt`.
- A pre-flight check (`sudo python3 -m buddy check`) that tests each part of the robot before a demo.

| | |
|---|---|
| ![The PiDog in class](results/pidog_in_class.jpg) | ![PiDog hardware: Raspberry Pi 5, Robot HAT and servos](results/pidog_hardware.jpg) |
| Working on the PiDog in class | The hardware Boxy runs on: Raspberry Pi 5, Robot HAT V5, 12 servos |

Every session also writes a log, and `python3 -m buddy.report <log file>` turns it into per-request step counts and response times.

Known limits:

- It needs internet for the language model, Whisper and the weather. With no internet, the demo scenes fall back to scripted versions (`--no-ai`).
- Response time depends on the network. A multi-step request can take several seconds.
- The battery matters a lot. Below about 7 V the Pi can reset in the middle of a move, so I keep the charger plugged in during demos.
- The paw waving, crazy mode and the dashboard move pad were added last. They pass on the mock robot, and I'm still testing them on the real one.

## How to run

On a laptop with the mock robot (no hardware needed, Python 3.11 or newer):

```bash
cd Robotics-ITAI2374/Final-Capstone-Boxy
pip install requests pytest ruff
python -m buddy --mock --no-voice --no-mic --no-ai
```

It prints a CONTROL link with a token (`?t=...`). Open it in a browser. `--no-ai` uses scripted answers. To use the real model, set `OPENAI_API_KEY` first and leave out `--no-ai`.

Run the tests:

```bash
python -m pytest
```

On the PiDog (SunFounder's PiDog setup already installs `pidog`, `robot-hat`, `vilib` and the voice assistant packages):

```bash
# put the OpenAI key in secret.py next to the buddy folder (not committed)
sudo python3 -m buddy check      # pre-flight test of every part
sudo python3 -m buddy            # run Boxy
sudo python3 -m buddy --public   # also make a public link (run setup_public.sh once first)
```

The full setup steps are in `docs/SETUP_GUIDE.md`.

Note: the Python package is still called `buddy` because the robot was named Buddy before I renamed it Boxy.

## Data

There is no training dataset. Boxy works with live sensor data: camera frames, distance readings, microphone audio and touch. Every session writes a log file (`data/logs/session_*.jsonl`) with each request, tool call and answer. Logs and photos are not committed because they contain classroom audio transcripts and pictures of people. `buddy/report.py` turns a log into summary numbers.

Outside services: OpenAI (chat, vision, Whisper transcription) and Open-Meteo (weather, free, no key).

## What I learned

- Giving the model tools is only half the work. Most of my time went into the results the tools return, so the model knows what really happened, and into guard rails for when it tries to repeat itself or guess.
- Real hardware fails in ways a simulation does not: low battery resets, a GPIO pin held by an old process, a camera still in use by the last run. I had to make the program handle those without crashing.
- Speech recognition struggles with unusual names. A short prompt hint for Whisper fixed what a different model could not.

Next steps: run the language model locally on the Pi or a laptop so the robot can work offline, and add a map of the room so "go to the door" is possible.
