# Labs 05 and 06: Sensor-Driven Behavior and Remote Control (Part 1, and Part 2: Web Applications)

**Problem.** Lab 05 was behaviors the robot runs on its own, where a sensor reading decides what happens next. Lab 06 moved the decision back to a person controlling the robot over the network.

**Approach (Lab 06).** I used keyboard control over SSH as a baseline, then the SunFounder Controller phone app talking to a Flask server and an MJPEG camera stream on the Pi (port 9000). I also tested starting the app script at boot.

| Activity | Script |
|---|---|
| Keyboard control | `11_keyboard_control.py` |
| Phone app control | `12_app_control.py` |
| App autostart on boot | `~/pidog/bin/pidog_app_install.sh` |

**Results.** We drove the robot from the phone with the joystick, pose and action widgets while watching the live camera and the ultrasonic distance readout. Report: [L06_Web_and_App_Control_Trilok_Kalani_ITAI2374.pdf](results/L06_Web_and_App_Control_Trilok_Kalani_ITAI2374.pdf)

Lab 05 (Part 1) was the autonomous side: behaviors where a sensor reading, mainly the ultrasonic distance, decides what the robot does next. Lab 06 showed that same distance reading to a human operator instead.

**How to run**

```bash
git clone https://github.com/sunfounder/sunfounder-controller.git
cd sunfounder-controller && sudo python3 setup.py install
cd ~/pidog/examples
sudo python3 12_app_control.py      # then connect with the SunFounder Controller app on the same Wi-Fi
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No stored dataset. The robot streams live camera frames (MJPEG on port 9000) and ultrasonic readings to the app. Nothing was recorded.

**What I learned.** Remote control is a client and server problem as much as a robotics one: discovery, latency, video bandwidth and who is allowed to connect. The app's stream has no login at all, which is fine on a lab bench but not anywhere else. My capstone dashboard needs a password link, and classmates get a separate watch-only link. Also, only one process can drive the hardware at a time, so the autostart service has to be disabled before running anything else.
