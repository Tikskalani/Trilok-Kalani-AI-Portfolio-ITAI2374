# Lab 02: Assembling and Calibrating the PiDog

**Problem.** Build the PiDog V2 kit from loose parts into a robot that can be powered on, and give the servos a first calibration.

**Approach.** In class on September 25, 2026 we mounted the Raspberry Pi 5, stacked the Robot HAT V5 on top, connected the camera ribbon and speaker, then built up the body, legs and servo cabling, following the SunFounder PiDog assembly guide. After that we did a first calibration pass on the servos.

**Results.** An assembled robot, ready for the software setup and the more careful calibration in [Labs 03 and 04](../L03-L04-Calibration-and-Sensors). Photos from the session:

| | |
|---|---|
| ![Parts laid out](results/parts_laid_out.jpg) | ![Pi 5 on its mount](results/pi5_on_mount.jpg) |
| ![Robot HAT stacked on the Pi](results/robot_hat_stacked.jpg) | ![HAT and cabling](results/hat_and_cabling.jpg) |

**How to run.** This lab is hardware assembly, so there is no code. The build follows SunFounder's PiDog V2 assembly instructions (docs.sunfounder.com, PiDog), and the calibration script is `~/pidog/examples/0_calibration.py`.

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No dataset. The photos in `results/` are from the build session (metadata removed).

**What I learned.** How the stack fits together physically: the Pi at the bottom, the Robot HAT on its 40-pin header, the camera on its own ribbon cable to the Pi, and all twelve servos running back to the HAT. Getting the calibration right turned out to need more care than one pass, which is what Labs 03 and 04 were for.
