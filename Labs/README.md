# ITAI 2374 labs

All labs ran on a SunFounder PiDog V2 (Raspberry Pi 5, Robot HAT V5). Most labs worked through SunFounder's example scripts in `~/pidog/examples`. The point of each lab was to run the example, read how it works and test where it breaks, so each folder has my report and the exact commands to reproduce it. The code I wrote myself is in [Capstone-Boxy](../Capstone-Boxy).

| Lab | Topic | Report |
|---|---|---|
| [L01](L01-Assembly-and-Setup) | Finishing the build, first software bring-up | yes |
| [L02](L02-Kit-Assembly) | Assembling and calibrating the PiDog | photos |
| [L03-L04](L03-L04-Calibration-and-Sensors) | Servo zeroing, calibration and sensor bring-up | yes |
| [L05-L06](L05-L06-Autonomous-Behaviors-and-Remote-Control) | Sensor-driven behavior, keyboard and phone app control | yes (Lab 6) |
| [L07](L07-Balance-and-IMU) | Balance and the IMU (closed loop vs open loop motion) | yes |
| [L08](L08-Computer-Vision-Face-Track) | Computer vision: tracking a person with the head | yes |
| [L09-L10](L09-L10-Face-Tracking-and-Navigation) | Vision-guided behavior, obstacle course with sensor fusion | yes |
| [L11-L12](L11-L12-Voice-and-LLM-Agents) | Speech (TTS/STT, wake word) and LLM control | yes |

Setup used by every lab (from SunFounder's PiDog README, robot-hat 2.5.x on Raspberry Pi OS 64-bit):

```bash
cd ~
git clone -b 2.5.x --depth=1 https://github.com/sunfounder/robot-hat.git
cd robot-hat && sudo python3 install.py && cd ~
git clone --depth=1 https://github.com/sunfounder/vilib.git
cd vilib && sudo python3 install.py && cd ~
git clone --depth=1 https://github.com/sunfounder/pidog.git
sudo pip3 install ~/pidog --break-system-packages
cd ~/pidog && sudo bash i2samp.sh     # speaker driver
```

Every example then runs from `~/pidog/examples` with `sudo`, because the servo and audio drivers need hardware access.
