"""Render the user story map (activities x stage) to docs/assets/01-story-map.png.

Same layout as the course template: orange activities on top, blue stories below,
stage rows (MVP, Release I, Final) as the priority axis. Edit STORIES, then run
scripts/build-diagrams.sh.
"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ACTIVITIES = ["Set preferences", "Find a room", "Use the room", "Monitor the system", "Administer",
              "Integrate (APIs)"]
STAGES = ["MVP", "Release I", "Final"]
# activity index -> stage -> [(task, story id)]
STORIES = {
    0: {"Release I": [("Time window", "US3"), ("Criteria importance", "US4"), ("Desired temperature", "US5")],
        "Final": [("Presets", "US8"), ("Saved sets", "US24")]},
    1: {"Release I": [("Ranked room list", "US1"), ("Facility filter", "US2"), ("Score breakdown", "US6")],
        "Final": [("User login", "US20"), ("Accessible rooms", "US9"), ("Rooms left out", "US23")]},
    2: {"MVP": [("Current readings", "US7")],
        "Final": [("Book", "US21"), ("My bookings", "US22"), ("Danger warning", "US25")]},
    3: {"MVP": [("Verify input data", "US12")],
        "Release I": [("Sensor plots", "US10"), ("Disconnections", "US11"), ("Stale sensors", "US14"),
                      ("Booking calendar", "US27")],
        "Final": [("Room history", "US18"), ("Alerts", "US28")]},
    4: {"Final": [("Admin login", "US13"), ("Accounts", "US26"), ("Edit rooms", "US19")]},
    5: {"MVP": [("Input data API", "US15")],
        "Release I": [("Ranking API", "US16")],
        "Final": [("Secured API", "US17")]},
}

COL_W, BOX_H, GAP = 2.9, 0.62, 0.14
LEFT, TOP = 1.7, 2.3
rows = {s: max([len(STORIES[a].get(s, [])) for a in STORIES] + [1]) for s in STAGES}
row_h = {s: rows[s] * (BOX_H + GAP) + 0.35 for s in STAGES}
total_h = TOP + sum(row_h.values()) + 0.4
total_w = LEFT + len(ACTIVITIES) * (COL_W + 0.25) + 1.5

fig, ax = plt.subplots(figsize=(total_w, total_h))
ax.set_xlim(0, total_w)
ax.set_ylim(total_h, 0)
ax.axis("off")
ax.text(0.15, 0.45, "User story map: RoomRank", fontsize=22, fontweight="bold", va="center")
ax.text(0.15, TOP - 0.58, "Activities", fontsize=12, va="center")
ax.text(0.15, TOP + 0.25, "Tasks required", fontsize=12, va="center")

def box(x, y, w, h, text, fc, tc="white", fs=10, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.04",
                                fc=fc, ec="#7a3a10" if fc == "#C8651B" else "#2f4f8f", lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fs,
            fontweight="bold" if bold else "normal", wrap=True)

for i, name in enumerate(ACTIVITIES):
    x = LEFT + i * (COL_W + 0.25)
    box(x, TOP - 0.95, COL_W, 0.75, name, "#C8651B", fs=11, bold=True)

y = TOP + 0.05
for s in STAGES:
    for i in range(len(ACTIVITIES)):
        x = LEFT + i * (COL_W + 0.25)
        for k, (task, sid) in enumerate(STORIES[i].get(s, [])):
            box(x, y + k * (BOX_H + GAP), COL_W, BOX_H, f"{task} ({sid})", "#4472C4", fs=9.5)
    ax.text(total_w - 1.35, y + row_h[s] - 0.35, s, fontsize=13, va="bottom")
    ax.plot([LEFT - 0.2, total_w - 1.5], [y + row_h[s] - 0.08] * 2, color="#888888", lw=1)
    y += row_h[s]

for i in range(len(ACTIVITIES) + 1):
    x = LEFT - 0.12 + i * (COL_W + 0.25)
    ax.plot([x, x], [TOP - 1.0, y - 0.08], color="#bbbbbb", lw=0.8)
ax.annotate("", xy=(total_w - 1.6, TOP - 0.9), xytext=(total_w - 1.6, y - 0.1),
            arrowprops=dict(arrowstyle="-|>", lw=3, color="black"))
ax.text(total_w - 1.35, TOP - 0.7, "Priority", fontsize=12, rotation=90, va="center")
fig.savefig(sys.argv[1], dpi=130, bbox_inches="tight")
