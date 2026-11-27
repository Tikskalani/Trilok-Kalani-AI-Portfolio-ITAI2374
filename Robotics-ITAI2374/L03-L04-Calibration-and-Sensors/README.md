# Labs 03 and 04: Foundational Motion and Action Control (Part 1, and Part 2: Sensors, Lights and Interactive Shells)

**Problem.** After Lab 01 the stance was uneven. Lab 03 had to fix the joint calibration, and Lab 04 had to bring the sensors online. The two depended on each other: sensor readings only make sense when the robot stands in a repeatable posture.

**Approach.**
- Lab 03: zeroed one servo at a time. Each servo was set to zero before seating the horn, the linkage was mounted as close to neutral as the spline allowed, and the software calibration values took out the last few degrees. I checked the stance after every leg instead of doing all four and hoping.
- Lab 04: connected and checked each sensor: the camera (ribbon cable, confirmed a live image before closing the head), the ultrasonic distance sensor (hand at known distances), the 6-DOF IMU (tilting the chassis by hand), the touch sensor and the sound direction board.

**Results.** A stance that is close to level and that the robot returns to consistently, and every sensor reporting sensible values. Report: [L03_L04_Calibration_and_Sensors_Trilok_Kalani_ITAI2374.pdf](results/L03_L04_Calibration_and_Sensors_Trilok_Kalani_ITAI2374.pdf)

| | | |
|---|---|---|
| ![Body with servos](results/body_with_servos.jpg) | ![Legs attached](results/legs_attached.jpg) | ![Robot HAT wiring](results/robot_hat_wiring.jpg) |

**How to run.** SunFounder's scripts for this step:

```bash
cd ~/pidog/examples
sudo python3 servo_zeroing.py     # puts every servo at zero before the horns are seated
sudo python3 0_calibration.py     # fine-tune each joint's offset in software
sudo python3 imu_calibration.py   # IMU offsets
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No dataset. Calibration offsets are saved on the robot by SunFounder's scripts, and sensor readings were checked live (hand at known distances, tilting the chassis). Photos are in `results/`.

**What I learned.** Calibration isn't housekeeping before the real work. It's what makes the sensor data meaningful, because a reading is only useful relative to a known body position. The ultrasonic sensor also has real limits: it reads a cone, not a point, and soft or angled surfaces scatter the pulse.
