"""Figure for the writeup: each user's preference score for the three methods, plus the mean over all 20 scenarios.

One row per user. Each dot is a method's mean score over that user's five scenarios; the grey bar spans the lowest
and highest of the three. Marker shapes repeat the colour coding so the figure also reads in greyscale.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from load_runs import METHODS, NAME, USERS

COLOUR = {"google": "#2a78d6", "deepseek": "#eb6834", "advisor": "#1baf7a"}   # validated: CVD dE >= 9
MARKER = {"google": "o", "deepseek": "s", "advisor": "D"}
INK, MUTED, GRID, BAR = "#1F2933", "#5F6B76", "#E3E7EB", "#D5DBE0"


def plot_scores(scenarios, score, pref, out_dirs):
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Source Sans Pro", "Source Sans 3", "Helvetica Neue", "Arial"],
        "font.size": 8, "axes.edgecolor": MUTED, "axes.linewidth": 0.6, "axes.labelcolor": INK,
        "xtick.color": MUTED, "ytick.color": INK, "xtick.labelsize": 7.5, "ytick.labelsize": 8,
        "xtick.major.size": 2.5, "ytick.major.size": 0, "pdf.fonttype": 42,
    })
    rows = [(uid, pref["by_user"][u]) for u, uid in USERS.items()] + [("All 20", pref["overall"])]
    fig, ax = plt.subplots(figsize=(6.5, 2.15))
    for y, (label, vals) in enumerate(reversed(rows)):
        lo, hi = min(vals.values()), max(vals.values())
        ax.plot([lo, hi], [y, y], color=BAR, lw=5, solid_capstyle="round", zorder=1)
        for m in METHODS:
            ax.scatter(vals[m], y, s=34, marker=MARKER[m], color=COLOUR[m], edgecolors="white", linewidths=1.0, zorder=3)
        if label == "All 20":
            for m in METHODS:
                ax.annotate(f"{vals[m]:.2f}", (vals[m], y), xytext=(0, 6.5), textcoords="offset points",
                            ha="center", va="bottom", fontsize=7, color=INK)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in reversed(rows)])
    ax.get_yticklabels()[0].set_fontweight("bold")
    ax.axhline(0.5, color=GRID, lw=0.8, zorder=0)
    ax.set_xlim(0.35, 0.85)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel("Preference score (0 = worst value on every metric, 1 = best)", labelpad=3)
    ax.grid(axis="x", color=GRID, lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    handles = [Line2D([], [], marker=MARKER[m], ls="", color=COLOUR[m], markeredgecolor="white", markersize=6.5, label=NAME[m])
               for m in METHODS]
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False, fontsize=8, handletextpad=0.3,
               columnspacing=1.8, bbox_to_anchor=(0.55, 1.02), labelcolor=INK)
    fig.subplots_adjust(left=0.1, right=0.985, bottom=0.2, top=0.86)
    for folder in out_dirs:
        folder.mkdir(parents=True, exist_ok=True)
        fig.savefig(folder / "preference_score.pdf")
        fig.savefig(folder / "preference_score.png", dpi=200)
    plt.close(fig)
