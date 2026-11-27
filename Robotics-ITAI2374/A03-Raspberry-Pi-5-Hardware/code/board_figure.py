# Labeled layout sketch of the Raspberry Pi 5 for Assignment 3.
# Simplified, not to scale. Positions are approximate, grouped by board edge.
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


def callout(px, py, tx, ty, text, ha="left", fs=FS):
    ax.plot([px, tx], [py, ty], **LINE)
    ax.plot(px, py, "o", ms=2.6, color="black")
    off = 1.0 if ha == "left" else -1.0
    ax.text(tx + off, ty, text, ha=ha, va="center", fontsize=fs)


# board outline, 85 x 56 mm
ax.add_patch(FancyBboxPatch((0, 0), 85, 56, boxstyle="round,pad=0,rounding_size=3",
                            fc="#eeeeee", ec="black", lw=1.4))

# 40-pin GPIO header along the top edge (2 x 20)
box(7.0, 49.5, 51, 5.2)
for i in range(20):
    for j in range(2):
        ax.add_patch(Circle((8.3 + i * 2.54, 50.8 + j * 2.6), 0.62, fc="black"))

box(62, 50, 5, 3.4)                      # fan header
box(68, 36, 20, 13); ax.text(78, 42.5, "USB", ha="center", va="center", fontsize=7.5)
box(68, 21, 20, 13); ax.text(78, 27.5, "USB", ha="center", va="center", fontsize=7.5)
box(66, 2.5, 22, 16); ax.text(77, 10.5, "RJ45", ha="center", va="center", fontsize=7.5)
box(6, -1.5, 9, 4.5)                     # USB-C
box(20, -1.5, 7.5, 4.0)                  # micro-HDMI 0
box(32, -1.5, 7.5, 4.0)                  # micro-HDMI 1
box(45, 3.5, 3.0, 11)                    # CSI/DSI 0
box(51, 3.5, 3.0, 11)                    # CSI/DSI 1
box(-1.0, 18, 3.2, 16)                   # PCIe FPC
ax.add_patch(Circle((3.2, 6.0), 1.5, fc="white", ec="black", lw=1.0))   # power button
box(7.5, 10, 4.0, 2.6)                   # RTC battery connector

# chips
box(19, 21, 15, 15, fc="#bbbbbb", lw=1.2)
ax.text(26.5, 28.5, "BCM2712\nSoC", ha="center", va="center", fontsize=8, fontweight="bold")
ax.text(26.5, 17.2, "4x Cortex-A76, 2.4 GHz\nVideoCore VII GPU", ha="center", va="center", fontsize=6.6)
box(37, 23, 11, 11, fc="#d6d6d6")
ax.text(42.5, 28.5, "RAM", ha="center", va="center", fontsize=8)
ax.text(42.5, 19.0, "LPDDR4X\n1 to 16 GB", ha="center", va="center", fontsize=6.6)
box(53, 22, 9, 9, fc="#d6d6d6")
ax.text(57.5, 26.5, "RP1", ha="center", va="center", fontsize=8, fontweight="bold")
ax.text(57.5, 18.2, "I/O chip:\nGPIO, USB,\nEthernet, MIPI", ha="center", va="center", fontsize=6.4)
box(7, 37, 10, 8, fc="#d6d6d6")
ax.text(12, 41, "Wi-Fi\nBT", ha="center", va="center", fontsize=7.2)

# PCIe x4 link between SoC and RP1, routed over the RAM
ax.plot([26.5, 26.5, 57.5], [36, 41.5, 41.5], color="black", lw=0.9, ls="--")
ax.annotate("", xy=(57.5, 31), xytext=(57.5, 41.6),
            arrowprops=dict(arrowstyle="-|>", lw=0.9, ls="--", color="black"))
ax.text(42, 43.2, "PCIe 2.0 x4 link", ha="center", fontsize=6.8, style="italic")

# left side callouts
callout(7, 41, -6, 41.5, "Wi-Fi 802.11ac and\nBluetooth 5.0 / BLE", ha="right")
callout(0.6, 26, -6, 28, "PCIe 2.0 x1 connector\n(M.2 HAT: SSD or AI card)", ha="right")
callout(7.5, 11.3, -6, 14, "RTC battery connector", ha="right")
callout(1.7, 6.0, -6, 5.5, "Power button", ha="right")
callout(10.5, -1.5, -6, -6.5, "USB-C power in,\n5 V / 5 A with PD", ha="right")

# top callouts
callout(7.0, 52.1, -6, 54.5, "40-pin GPIO header, 3.3 V logic\n(I2C, SPI, UART, PWM; Robot HAT\nstacks on top of this)", ha="right")
callout(67, 51.7, 92, 55, "4-pin PWM fan header")

# bottom callouts
ax.plot([23.75, 23.75], [-1.5, -4.2], **LINE)
ax.plot([35.75, 35.75], [-1.5, -4.2], **LINE)
ax.plot([23.75, 35.75], [-4.2, -4.2], **LINE)
ax.text(29.75, -7.0, "2x micro-HDMI (4Kp60)", ha="center", va="center", fontsize=FS)
callout(52.5, 3.5, 54, -5.5, "2x CSI/DSI camera/display\n(22-pin, 4-lane MIPI)")

# right side callouts
callout(88, 42.5, 92, 46, "2x USB 3.0 (5 Gbps)\n2x USB 2.0")
callout(88, 10.5, 92, 13, "Gigabit Ethernet\n(PoE+ needs a HAT)")
ax.text(92, 30, "microSD slot is on\nthe underside", ha="left", va="center", fontsize=7.8, style="italic")

fig.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
fig.savefig("fig_pi5.png", dpi=220)
print("saved")
