# Lab 01: Robotics Hardware and Software Introduction

**Problem.** Get the PiDog from a box of parts to a robot that runs code.

**Approach.** I finished the build (body panels, four legs, servo cable routing back to the Robot HAT), calibrated the legs, then installed the robot-hat, vilib and pidog libraries on the Raspberry Pi 5 and ran the first examples.

**Results.** The robot moved, but the stance was uneven and the gait was not smooth. My first calibration pass was off, which I fixed properly in Lab 03. Report: [L01_Assembly_and_Setup_Trilok_Kalani_ITAI2374.pdf](results/L01_Assembly_and_Setup_Trilok_Kalani_ITAI2374.pdf)

**How to run.** Library setup is in the [course README](../README.md). A first test:

```bash
cd ~/pidog/examples
sudo python3 1_wake_up.py
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No dataset. The robot's own hardware and the SunFounder libraries are the only inputs.

**What I learned.** Debugging a robot starts with deciding which layer is at fault. I assumed the bad walk was a software problem, but it was my calibration. A joint a few degrees off at rest becomes a visible limp once the robot walks.
