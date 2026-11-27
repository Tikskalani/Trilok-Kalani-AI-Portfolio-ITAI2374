# A04: Robot HAT hardware components

**Problem.** Understand the SunFounder Robot HAT V5, the board between the Raspberry Pi and the PiDog's servos and sensors.

**Approach.** I listed the main parts of the V5 board (12 PWM outputs, the 12-bit ADC, motor drivers, I2C and SPI, audio, the battery and power system) with specs from SunFounder's documentation, and explained how PiDog uses each one. I drew a functional sketch of the board with matplotlib. The slides were a group presentation with Oman and Rauf.

**Results**

- Report: [A04_RobotHAT_Hardware_Trilok_Kalani_ITAI2374.pdf](results/A04_RobotHAT_Hardware_Trilok_Kalani_ITAI2374.pdf)
- Group slides: [A04_RobotHAT_Presentation_Trilok_Oman_Rauf_ITAI2374.pdf](results/A04_RobotHAT_Presentation_Trilok_Oman_Rauf_ITAI2374.pdf)

![Robot HAT sketch](results/fig_hat.png)

**How to run the figure code**

```bash
pip install -r requirements.txt
cd results
python ../code/board_figure.py    # writes fig_hat.png
```

**Data.** No dataset. Specs come from SunFounder's Robot HAT V5 documentation, cited in the report. The figure is drawn from values typed into the script.

**What I learned.** The HAT's microcontroller keeps the servo pulses going, so the Pi only sends target angles over I2C. The HAT also powers both boards from the two 18650 batteries, which is why a low battery can reset the whole robot. I ran into exactly that later in Lab 11.
