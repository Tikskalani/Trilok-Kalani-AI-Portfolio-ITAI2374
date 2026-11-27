# Functional sketch of SunFounder Robot HAT V5 for Assignment 4.
# Ports are grouped by job. Positions are not the exact board layout.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

fig, ax = plt.subplots(figsize=(10.0, 4.05))
ax.set_xlim(-40, 128)
ax.set_ylim(-10, 58.5)
ax.set_aspect("equal")
ax.axis("off")

FS = 8.8
LINE = dict(color="black", lw=0.7)


def box(x, y, w, h, fc="white", lw=1.0):
    ax.add_patch(Rectangle((x, y), w, h, fc=fc, ec="black", lw=lw))


def pins(x0, y0, cols, rows, dx=2.4, dy=2.4, r=0.55):
    box(x0 - 1.3, y0 - 1.3, (cols - 1) * dx + 2.6, (rows - 1) * dy + 2.6)
    for i in range(cols):
        for j in range(rows):
            ax.add_patch(Circle((x0 + i * dx, y0 + j * dy), r, fc="black"))


def callout(px, py, tx, ty, text, ha="left", fs=FS):
    ax.plot([px, tx], [py, ty], **LINE)
    ax.plot(px, py, "o", ms=2.6, color="black")
    off = 1.0 if ha == "left" else -1.0
    ax.text(tx + off, ty, text, ha=ha, va="center", fontsize=fs)


# board outline
ax.add_patch(FancyBboxPatch((0, 0), 85, 56, boxstyle="round,pad=0,rounding_size=3",
                            fc="#e9efe9", ec="black", lw=1.4))

# 40-pin socket that sits on the Pi
box(7, 49.5, 51, 5.2, fc="#cfcfcf")
for i in range(20):
    for j in range(2):
        ax.add_patch(Circle((8.3 + i * 2.54, 50.8 + j * 2.6), 0.55, fc="white", ec="black", lw=0.4))

# PWM P0-P11: 12 channels x 3 pins (signal, +5 V, GND)
pins(5, 36, 12, 3)
ax.text(18.2, 44.4, "P0  .  .  .  .  .  .  .  .  .  .  P11", ha="center", fontsize=6.4)

# ADC A0-A3 and digital D0-D3, 4 channels x 3 pins each
pins(5, 22, 4, 3)
ax.text(8.6, 29.8, "A0-A3", ha="center", fontsize=6.6)
pins(19, 22, 4, 3)
ax.text(22.6, 29.8, "D0-D3", ha="center", fontsize=6.6)

# MCU
box(34, 23, 10, 10, fc="#8a8a8a", lw=1.2)
ax.text(39, 28, "MCU", ha="center", va="center", fontsize=8, fontweight="bold", color="white")
ax.text(39, 19.6, "makes the PWM,\nreads the ADC", ha="center", va="center", fontsize=6.2)

# I2C (4-pin + SH1.0), SPI 7-pin, UART 4-pin
pins(50, 41, 4, 1)
box(61, 40, 5, 2.4, fc="#cfcfcf")
pins(50, 33, 7, 1)
pins(50, 25, 4, 1)
ax.text(55.0, 44.4, "I2C", ha="center", fontsize=6.6)
ax.text(57.2, 36.4, "SPI", ha="center", fontsize=6.6)
ax.text(53.6, 28.4, "UART", ha="center", fontsize=6.6)

# speaker and mic
ax.add_patch(Circle((75, 15), 5.5, fc="white", ec="black", lw=1.0))
ax.add_patch(Circle((75, 15), 3.0, fc="#d6d6d6", ec="black", lw=0.6))
ax.add_patch(Circle((75, 26), 1.0, fc="black"))

# motor ports M1-M4 along the bottom right
for k in range(4):
    box(47 + k * 9, 1.5, 7, 4.2)
    ax.text(50.5 + k * 9, 3.6, f"M{k+1}", ha="center", va="center", fontsize=6.4)

# buttons
for k, name in enumerate(["USR", "RST", "ZERO"]):
    box(5 + k * 7, 10, 4, 4, fc="white")
    ax.add_patch(Circle((7 + k * 7, 12), 1.1, fc="#8a8a8a"))
    ax.text(7 + k * 7, 15.4, name, ha="center", fontsize=5.8)

# status LEDs with tiny labels
for k, name in enumerate(["PWR", "CHG", "B1", "B2", "LED"]):
    ax.add_patch(Circle((29 + k * 4.0, 12.5), 0.9, fc="white", ec="black", lw=0.8))
    ax.text(29 + k * 4.0, 9.6, name, ha="center", fontsize=5.0)

# power: battery XH2.54 3-pin, USB-C, switch
box(3, -1.0, 9, 5, fc="white")
for k in range(3):
    ax.add_patch(Circle((5 + k * 2.5, 1.5), 0.55, fc="black"))
box(16, -1.5, 9, 4.0, fc="white")
box(29, -1.5, 6, 3.5, fc="white")
box(31, -1.0, 2, 2.5, fc="#8a8a8a")

# ---- callouts left ----
callout(3.7, 40, -6, 41.5, "12-channel PWM, P0-P11\n(servo ports, 5 V)", ha="right")
callout(3.7, 25, -6, 27, "A0-A3: 12-bit ADC inputs\n(A4 reads the battery)\nD0-D3: digital pins", ha="right")
callout(5, 12, -6, 12, "USR, RST, ZERO buttons\n(ZERO centers every servo)", ha="right")
callout(7.5, -1.0, -6, -5.5, "Battery in: 2x 18650,\n6.0-8.4 V, XH2.54", ha="right")

# ---- callouts top / bottom ----
callout(7.0, 52.1, -6, 53.5, "40-pin socket: plugs onto\nthe Pi's GPIO header", ha="right")
callout(45.9, 12.5, 50, 11.5, "")
ax.text(51, 11.5, "status LEDs", ha="left", va="center", fontsize=6.6)
callout(20.5, -1.5, 20.5, -6.5, "")
ax.text(21.5, -7.0, "USB-C charging", ha="left", va="center", fontsize=FS)
callout(32, -1.5, 44, -7.0, "")
ax.text(45, -7.0, "Power switch", ha="left", va="center", fontsize=FS)

# ---- callouts right ----
callout(66, 41.2, 92, 45, "I2C x2: 4-pin header and\nSH1.0 port (Qwiic / STEMMA QT)")
callout(64.6, 33, 92, 35.5, "SPI 7-pin (with BSY line)\nand UART 4-pin headers")
callout(76, 26, 92, 26.5, "Onboard I2S mic (new on V5)")
callout(80.5, 15, 92, 17, "I2S speaker, 4 ohm 2.5 W")
callout(83, 3.6, 92, 7, "4 DC motor ports,\n5 V / 1.8 A each")

fig.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
fig.savefig("fig_hat.png", dpi=220)
print("saved")
