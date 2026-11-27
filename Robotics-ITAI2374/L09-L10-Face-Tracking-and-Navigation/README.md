# Labs 09 and 10: Vision-Guided Behavior (Face Tracking) and Autonomous Navigation with Multi-Sensor Fusion

**Problem.** Lab 09: connect face tracking to whole-body movement so the robot can greet or follow a person. Lab 10: bring in the ultrasonic, touch and sound sensors and run an obstacle course that uses vision and distance together.

**Approach.** We drove the robot through the SunFounder Controller app (`12_app_control.py`) with face detection on, and walked it toward the detected person. For Lab 10 we went through the seeded examples, then ran an obstacle course using the live ultrasonic reading and camera feed in the app.

| Example | Script | What it covers |
|---|---|---|
| Patrol | `3_patrol.py` | Walks forward, stops and barks under 15 cm |
| Response | `4_response.py` | Backs away from close objects, reacts to head pats |
| Read distance, sound direction, head pat | Easy Coding 8, 11, 12 | Raw sensor readings |

**Results.** Report: [L09_L10_Face_Tracking_and_Navigation_Trilok_Kalani_ITAI2374.pdf](results/L09_L10_Face_Tracking_and_Navigation_Trilok_Kalani_ITAI2374.pdf)

Observations from testing:
- Neither Patrol nor Response goes around an obstacle. They stop or back up, and the new direction was left to us.
- Thin or angled objects like chair legs reflect the ultrasonic pulse away, so the reading jumps.
- The live distance on the phone was more useful than the video, which runs a little behind the robot.
- Servo noise while walking confuses the sound direction sensor.

**How to run**

```bash
cd ~/pidog/examples
sudo python3 3_patrol.py
sudo python3 12_app_control.py
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No stored dataset. Camera, ultrasonic, touch and sound direction readings were used live, and the obstacle course was set up in the classroom.

**What I learned.** In our setup the sensors measured and we made the decisions. An autonomous version needs the same split, with code making the choices we were making on the phone. That idea is what my capstone does with an LLM agent.
