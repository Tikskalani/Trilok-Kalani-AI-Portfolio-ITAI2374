# A03: Raspberry Pi 5 hardware components

**Problem.** Understand the computer that runs the PiDog: what each part of the Raspberry Pi 5 is and what job it does on a robot.

**Approach.** I made a table of the main parts (BCM2712 CPU, VideoCore VII GPU, RAM, the RP1 I/O chip, ports, power and cooling) with specs from Raspberry Pi's documentation, and mapped each one to sense, think or act on the PiDog. I drew a labeled board sketch with matplotlib. The slides were a group presentation with Oman and Rauf.

**Results**

- Report: [A03_RaspberryPi5_Hardware_Trilok_Kalani_ITAI2374.pdf](results/A03_RaspberryPi5_Hardware_Trilok_Kalani_ITAI2374.pdf)
- Group slides: [A03_RaspberryPi5_Presentation_Trilok_Oman_Rauf_ITAI2374.pdf](results/A03_RaspberryPi5_Presentation_Trilok_Oman_Rauf_ITAI2374.pdf)

![Raspberry Pi 5 board sketch](results/fig_pi5.png)

**How to run the figure code**

```bash
pip install -r requirements.txt
cd results
python ../code/board_figure.py    # writes fig_pi5.png
```

**Data.** No dataset. Specs come from the Raspberry Pi 5 documentation, cited in the report. The figure is drawn from values typed into the script.

**What I learned.** The Pi 5's GPIO goes through the new RP1 chip and only works at 3.3 V, so the Pi can't drive servos or read analog sensors by itself. That's why the Robot HAT (A04) exists.
