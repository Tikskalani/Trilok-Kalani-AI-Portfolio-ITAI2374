# Robotics, ITAI 2374 (Fall 2026)

Robotics Operating and Autonomous Systems and Platforms, Houston Community College. All hands-on work was done on a SunFounder PiDog V2 (Raspberry Pi 5, Robot HAT V5). Each folder below is one project, with its own README (problem, approach, results, how to run, data, what I learned), a `results/` folder, and code and a `requirements.txt` where the project has code.

## Final project

| Project | What it is |
|---|---|
| [Final-Capstone-Boxy](Final-Capstone-Boxy) | An LLM agent that drives the PiDog through 27 tools, with a safety layer, live dashboard and 64 automated tests. All of this code is mine. |

## Labs

The labs worked through SunFounder's example scripts in `~/pidog/examples`. In each one I ran the example, read how it works and tested where it breaks, so each folder has my report and the exact commands to reproduce it.

| Lab | Topic |
|---|---|
| [L01](L01-Assembly-and-Setup) | Robotics Hardware and Software Introduction |
| [L02](L02-Kit-Assembly) | Assembling and Calibrating the PiDog |
| [L03-L04](L03-L04-Calibration-and-Sensors) | Foundational Motion and Action Control: calibration, then sensors, lights and interactive shells |
| [L05-L06](L05-L06-Autonomous-Behaviors-and-Remote-Control) | Sensor-Driven Behavior and Remote Control, including web applications |
| [L07](L07-Balance-and-IMU) | Balance, Recovery and Motion Refinement |
| [L08](L08-Computer-Vision-Face-Track) | Computer Vision Fundamentals |
| [L09-L10](L09-L10-Face-Tracking-and-Navigation) | Vision-Guided Behavior and Autonomous Navigation with Multi-Sensor Fusion |
| [L11-L12](L11-L12-Voice-and-LLM-Agents) | Voice Interaction and Speech Processing, LLM Agent Integration |

The midterm covered Labs 01 to 06 (assembly and calibration through sensor-driven behavior and remote control), shown as a working demo of the PiDog.

## Assignments

| Assignment | Topic |
|---|---|
| [A01](A01-Robotics-Glossary) | Robotics glossary, 26 terms with PiDog examples |
| [A02](A02-Robot-Sensors-Boston-Dynamics-Spot) | Sensors and actuators of Boston Dynamics Spot |
| [A03](A03-Raspberry-Pi-5-Hardware) | Raspberry Pi 5 hardware (report, plus a group presentation with Oman and Rauf) |
| [A04](A04-Robot-HAT-Hardware) | Robot HAT V5 hardware (report, plus a group presentation with Oman and Rauf) |

## Robot setup used by every lab

From SunFounder's PiDog README (robot-hat 2.5.x on Raspberry Pi OS 64-bit):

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
