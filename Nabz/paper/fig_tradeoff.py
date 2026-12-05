"""Figure: medicines in the note (test speakers) against estimated seconds per note on a Pixel 8 Pro (p90).
Numbers from results/RUN_NOTES.md ("Nabz-Note: choice and the test run of record", "stock baselines").

    python paper/fig_tradeoff.py      # -> paper/fig_tradeoff.pdf and .png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
STOCK, OURS = "#257de0", "#f47230"   # categorical slots 1 and 2 of the reference palette
TEXT, MUTE, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"

# (label, phone s p90, test med_recall %, ours?, label offset)
PTS = [("Qwen3.5-0.8B", 22.6, 30, False, (6, -4)),
       ("Qwen3.5-2B", 30.1, 54, False, (6, 4)),
       ("Qwen3.5-4B Q4_0", 58.3, 42, False, (6, -10)),
       ("4B Q4_0, both transcripts", 55.2, 44, False, (-8, 8)),
       ("Qwen3.5-4B IQ3_M", 157, 50, False, (-10, 8)),
       ("Nabz-Note 0.8B (ours)", 4.4, 50, True, (8, -3))]

plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans"})
fig, ax = plt.subplots(figsize=(5.2, 3.1), dpi=200)
ax.axvspan(0, 30, color="#f4f4f4", zorder=0)
ax.axvline(30, color=MUTE, lw=1, ls=(0, (3, 3)), zorder=1)
ax.text(29, 63, "30 s budget", ha="right", va="top", color=MUTE, fontsize=8)
for name, x, y, ours, off in PTS:
    ax.scatter(x, y, s=70 if ours else 45, marker="D" if ours else "o", color=OURS if ours else STOCK,
               edgecolor="white", linewidth=1.5, zorder=3)
    ha = "left" if off[0] >= 0 else "right"
    ax.annotate(name, (x, y), xytext=off, textcoords="offset points", ha=ha, va="center", color=TEXT,
                fontsize=8, fontweight="bold" if ours else "normal")
ax.set_xscale("log")
ax.set_xlim(3, 260)
ax.set_ylim(20, 65)
ax.set_xticks([5, 10, 30, 60, 150])
ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
ax.set_xlabel("Seconds per note on a Pixel 8 Pro (p90, estimated)", color=TEXT)
ax.set_ylabel("Medicines in the note, test (%)", color=TEXT)
ax.grid(True, axis="y", color=GRID, lw=0.8)
ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(MUTE)
ax.tick_params(colors=MUTE)
ax.scatter([], [], marker="o", color=STOCK, label="stock Qwen3.5, JSON note")
ax.scatter([], [], marker="D", color=OURS, label="Nabz-Note, NabzNote lines")
ax.legend(loc="lower right", frameon=False, fontsize=8)
fig.tight_layout()
for ext in ("pdf", "png"):
    fig.savefig(HERE / f"fig_tradeoff.{ext}")
print("wrote", HERE / "fig_tradeoff.pdf")
