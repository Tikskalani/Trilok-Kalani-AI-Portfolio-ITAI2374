# Lab 07: Balance, Recovery and Motion Refinement

**Problem.** How well does the robot hold itself together when the ground tilts or someone picks it up? This lab focused on the 6-DOF IMU and how its readings feed back into posture.

**Approach.** I ran four SunFounder examples and read through how each one uses the servos and the IMU.

| Activity | Script | Focus |
|---|---|---|
| Balance | `10_balance.py` | Keeping the body level on a tilted surface while walking |
| Be Picked Up | `6_be_picked_up.py` | Detecting a lift and a set-down from the accelerometer |
| Wake Up | `1_wake_up.py` | Recovering from rest into a stable stance |
| Push Up | `8_pushup.py` | Repeated motion, a good calibration check |

**Results.** Report: [L07_Balance_and_IMU_Trilok_Kalani_ITAI2374.pdf](results/L07_Balance_and_IMU_Trilok_Kalani_ITAI2374.pdf). Things I found in the code:
- The balance target roll, pitch and yaw are always zero. `set_rpy(..., pid=True)` makes the library correct the legs toward that target using the IMU.
- Be Picked Up uses two thresholds on the x-axis acceleration (below -18000, then above -13000, where 1 G is about -16384). The gap between them is hysteresis, so servo vibration doesn't make the robot flip between flying and standing.
- The balance example shares state between two threads without a lock.

**How to run**

```bash
cd ~/pidog/examples
sudo python3 10_balance.py    # W/S walk, A/D turn, R/F raise or lower the body
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No stored dataset. The IMU's accelerometer and gyroscope readings are used live inside the examples (1 G is about -16384 raw on the x axis).

**What I learned.** The difference between open loop motion (Push Up and Wake Up send positions and assume they worked) and closed loop control (Balance keeps measuring and correcting). Raw IMU data is noisy and mixes gravity with motion, so it needs thresholds and hysteresis before it can drive a decision.
