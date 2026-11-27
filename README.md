# Trilok Kalani - AI and Robotics Portfolio (ITAI 2374)

Applied AI and Robotics student at Houston Community College (AAS in Artificial Intelligence, finishing December 2026).

This repository is my portfolio for ITAI 2374 (Robotics). Most of the work here was done on a SunFounder PiDog, a robot dog built on a Raspberry Pi 5. The final capstone, Boxy, turns the PiDog into an AI agent that plans its own steps, uses its camera and sensors as tools, and explains what it is doing on a live dashboard.

## Skills and tools

- Python, Raspberry Pi 5, Linux and SSH
- Robot control with the SunFounder `pidog`, `robot-hat` and `vilib` libraries (servos, ultrasonic, touch, camera)
- Speech: Vosk, OpenAI Whisper, Piper text to speech
- LLM agents with function calling (OpenAI API), vision models
- Testing with pytest, linting with ruff, Git and GitHub

## Featured project: Boxy, the robot dog agent (final capstone)

You say "hey Boxy" and give it a goal. A language model agent picks from 27 tools (move, walk, look, describe the camera view, weather, remember, invent a trick, guard the room and more), runs them on the robot, reads each result and decides the next step. A safety layer controls every servo move, and classmates can follow along on a watch-only dashboard link.

Results: tested on the real robot in class with voice commands, camera descriptions, live weather, memory, reminders and guard mode, backed by 64 automated tests.

[Open the Capstone-Boxy folder](Capstone-Boxy)

## Labs

Each lab folder has my report, the commands to reproduce it, and what I learned. The labs build on each other and lead up to the capstone.

| Lab | What I did |
|---|---|
| [L01](Labs/L01-Assembly-and-Setup) | Finished the build and installed the robot software on the Raspberry Pi 5 |
| [L02](Labs/L02-Kit-Assembly) | Assembled the kit and did a first calibration pass |
| [L03-L04](Labs/L03-L04-Calibration-and-Sensors) | Servo zeroing one joint at a time, then brought up the camera, ultrasonic, IMU, touch and sound sensors |
| [L05-L06](Labs/L05-L06-Autonomous-Behaviors-and-Remote-Control) | Sensor-driven behaviors, then remote control from a phone app over a Flask and MJPEG server on the Pi |
| [L07](Labs/L07-Balance-and-IMU) | Balance with the IMU: closed loop vs open loop motion, hysteresis in pick-up detection |
| [L08](Labs/L08-Computer-Vision-Face-Track) | Person tracking with vilib: centering loop, dead zone, sound plus vision fusion |
| [L09-L10](Labs/L09-L10-Face-Tracking-and-Navigation) | Vision-guided greeting and an obstacle course using camera and ultrasonic together |
| [L11-L12](Labs/L11-L12-Voice-and-LLM-Agents) | Text to speech, speech to text and wake word, then local vs cloud LLMs driving the robot |

## Assignments

| | |
|---|---|
| [A01](Assignments/A01-Robotics-Glossary) | Robotics glossary, 26 terms with PiDog examples |
| [A02](Assignments/A02-Robot-Sensors-Boston-Dynamics-Spot) | Sensors and actuators of Boston Dynamics Spot |
| [A03](Assignments/A03-Raspberry-Pi-5-Hardware) | Raspberry Pi 5 hardware (report plus group presentation) |
| [A04](Assignments/A04-Robot-HAT-Hardware) | Robot HAT V5 hardware (report plus group presentation) |

## Midterm

The midterm covered everything from assembly and calibration through sensor-driven behavior and remote control (Labs 01 to 06), shown as a working demo of the PiDog.

## Other course work

- [Computer Vision, ITAI 1378](https://github.com/Tikskalani/Trilok-Kalani-AI-Portfolio): image processing, CNNs, object detection, PPE compliance checker final project
- [PPE Compliance Checker, ITAI 1378 final](https://github.com/Tikskalani/ITAI-1378-Final_PPE-Compliance-Checker)
- [Natural Language Processing, ITAI 2373](https://github.com/Tikskalani/ITAI2373-Portfolio)
- [AI Applications, ITAI 2372](https://github.com/Tikskalani/ITAI-2372-AI-Applications)

## Repository layout

```
Trilok-Kalani-AI-Portfolio-ITAI2374/
├── README.md            this page
├── Capstone-Boxy/       final project: code, tests, setup guide, results
├── Labs/                one folder per lab: report, commands, photos
└── Assignments/         written assignments and the code for their figures
```

## Contact

- Email: tikskalani@gmail.com
- LinkedIn: [linkedin.com/in/trilok-kalani-979ab137a](https://www.linkedin.com/in/trilok-kalani-979ab137a)
- GitHub: [github.com/Tikskalani](https://github.com/Tikskalani)
