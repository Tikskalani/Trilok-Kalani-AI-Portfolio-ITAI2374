import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

fig, ax = plt.subplots(figsize=(9.6, 3.6))
ax.set_xlim(0, 100); ax.set_ylim(0, 42); ax.axis("off")

BY, BH, BW = 14.0, 18.5, 22.5
xs = [1.5, 26.0, 50.5, 75.0]
titles = ["Sense", "Process", "Decide", "Actuate"]
bodies = [
    "5 stereo camera pairs\n(360 deg, about 4 m)\nIMU: pitch, roll, accel\n12 joint encoders\nPayloads: LiDAR, thermal",
    "Stereo depth becomes a\nterrain and obstacle map\n\nBody pose estimated\nagainst the taught map",
    "Mission sequencer\nreplays the Autowalk route\nHazard avoidance\nFootstep and body\ntrajectory planner",
    "12 joint actuators,\n3 per leg\nEach runs its own\nclosed position loop\nOptional arm and gripper",
]

for x, t, b in zip(xs, titles, bodies):
    ax.add_patch(FancyBboxPatch((x, BY), BW, BH, boxstyle="round,pad=0.3,rounding_size=0.9",
                                linewidth=1.1, edgecolor="black", facecolor="white"))
    ax.text(x + BW/2, BY + BH - 2.9, t, ha="center", va="center", fontsize=11.5, fontweight="bold")
    ax.text(x + BW/2, BY + BH/2 - 3.0, b, ha="center", va="center", fontsize=8.0, linespacing=1.55)

for x in xs[:-1]:
    ax.add_patch(FancyArrowPatch((x + BW + 0.15, BY + BH/2), (x + BW + 1.85, BY + BH/2),
                                 arrowstyle="-|>", mutation_scale=14, linewidth=1.3, color="black"))

# feedback path routed underneath the boxes
ax.plot([86.0, 86.0], [BY, 7.0], color="black", lw=1.0, ls="--")
ax.plot([86.0, 12.75], [7.0, 7.0], color="black", lw=1.0, ls="--")
ax.add_patch(FancyArrowPatch((12.75, 7.0), (12.75, BY - 0.3), arrowstyle="-|>",
                             mutation_scale=14, linewidth=1.0, color="black", linestyle="--"))
ax.text(49.5, 4.4, "state feedback every control cycle: joint positions and body attitude go straight back in",
        ha="center", va="center", fontsize=8.2, style="italic")

# operator / fleet software input
ax.add_patch(FancyArrowPatch((61.0, 39.0), (61.0, BY + BH + 0.35), arrowstyle="-|>",
                             mutation_scale=14, linewidth=1.1, color="black"))
ax.text(59.3, 39.9, "Operator tablet or Orbit fleet software:\nstart mission, set goals, emergency stop",
        ha="right", va="center", fontsize=8.2, linespacing=1.5)

fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
fig.savefig("pipeline.png", dpi=210)
print("ok")
