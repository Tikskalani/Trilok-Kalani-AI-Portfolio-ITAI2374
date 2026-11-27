# Setup guide

## 1. Try it on a laptop first (no robot)

Needs Python 3.11 or newer.

```bash
git clone https://github.com/Tikskalani/Trilok-Kalani-AI-Portfolio-ITAI2374.git
cd Trilok-Kalani-AI-Portfolio-ITAI2374/Robotics-ITAI2374/Final-Capstone-Boxy
pip install -r requirements.txt
python -m pytest                                  # should end with "64 passed"
python -m buddy --mock --no-voice --no-mic --no-ai
```

Open the CONTROL link it prints. On the same laptop, `http://localhost:8000/?t=<token>` with the same token also works. The mock robot has a simulated room, so the demo scenes, the move pad and guard mode all work. Type `q` in the terminal to quit.

To try it with the real model, set your key and leave out `--no-ai`:

```bash
export OPENAI_API_KEY="sk-..."        # PowerShell: $env:OPENAI_API_KEY="sk-..."
python -m buddy --mock --no-voice --no-mic
```

## 2. Copy it to the PiDog

The PiDog needs SunFounder's normal PiDog setup first (it installs `pidog`, `robot-hat`, `vilib` and the voice assistant packages). Then from your laptop:

```bash
scp -r Final-Capstone-Boxy <user>@<robot-ip>:~/buddy_capstone
ssh <user>@<robot-ip>
cd ~/buddy_capstone
```

Put the OpenAI key in `~/buddy_capstone/secret.py` (this file is ignored by git):

```python
OPENAI_API_KEY = "sk-..."
```

Then `chmod 600 secret.py`.

## 3. Pre-flight check

```bash
sudo python3 -m buddy check
```

It tests the servos, sensors, camera, microphone and the OpenAI connection one at a time and says what to fix if something fails. Keep the charger plugged in. Below about 7 V the Pi can reset.

## 4. Run Boxy

```bash
sudo python3 -m buddy
```

It prints two dashboard links: a control link for you and a watch-only link for others on the same Wi-Fi. Say "hey Boxy" and then your request, or type in the dashboard.

Useful options:

| Option | What it does |
|---|---|
| `--no-ai` | No OpenAI calls, scenes use scripted fallbacks |
| `--no-mic` | No wake word, use the dashboard or keyboard |
| `--token <word>` | Fixed dashboard password so the links stay the same after a restart |
| `--public` | Also makes a public https link through a Cloudflare tunnel (run `bash setup_public.sh` once first) |
| `-v` | More detailed logs |

## 5. If something goes wrong

- "GPIO busy" or "camera busy" on start: an older run is still going. Run `bash stop_boxy.sh`, or reboot the Pi.
- The Pi turns off or the SSH session drops when the robot moves: the battery is low. Charge it.
- The dashboard shows "reconnecting": Boxy was stopped or the laptop left the Wi-Fi.

## 6. Session numbers

Every run writes a log to `data/logs/`. To summarize one:

```bash
python3 -m buddy.report data/logs/<file>.jsonl
```
