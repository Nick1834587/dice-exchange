"""Rebuild the two research figures from the CSVs. Requires matplotlib."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
INK = "#173b32"
GRAY = "#526961"
GREEN = "#14785f"
ORANGE = "#b45425"
PLUM = "#73538b"
PAPER = "#faf9f5"


def read(name):
    with (RESULTS / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def axes_style(ax):
    ax.set_facecolor(PAPER)
    ax.grid(axis="y", color="#dbdfd8", linewidth=0.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRAY)
    ax.tick_params(axis="both", length=0, pad=6, labelcolor=GRAY)
    ax.set_axisbelow(True)


def stationary():
    rows = read("exact.csv")
    sampled = [r for r in read("simulation.csv") if r["strategy"] == "adaptive"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.9), facecolor=PAPER)
    fig.subplots_adjust(left=.075, right=.965, bottom=.20, top=.75, wspace=.32)
    fig.text(.055, .912, "When does a wider quote pay?", fontsize=23, color=INK, weight="bold")
    fig.text(.055, .842, "Expected points per offered round, including passes", color=GRAY, fontsize=12)
    for ax in (left, right):
        axes_style(ax)
        ax.axhline(0, color=GRAY, linewidth=1)
        ax.set_xlabel("Informed traders", labelpad=9)
        ax.set_xticks([0, .25, .5, .75, 1])
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    for width, color, style in [(1, PLUM, ":"), (2, GREEN, "-"), (3, ORANGE, "--")]:
        vals = sorted((float(r["informed_share"]), float(r["points_per_round"]))
                      for r in rows if int(r["width"]) == width)
        left.plot(*zip(*vals), lw=2.8, color=color, linestyle=style, label=f"±{width}")
    left.axvline(4 / 7, color=GRAY, linewidth=.9, linestyle=":")
    left.plot(4 / 7, 2 / 7, "o", color=INK, markersize=5)
    left.annotate("4/7 crossover", (4 / 7, 2 / 7), xytext=(.62, .58),
                  arrowprops={"arrowstyle": "-", "color": GRAY}, fontsize=9, color=INK)
    left.set_title("Fixed quotes · exact model", loc="left", color=INK, fontsize=13, pad=12)
    left.legend(ncols=3, frameon=False, loc="lower left", fontsize=9)
    left.set_ylim(-.92, 1)
    xs = [float(r["informed_share"]) for r in sampled]
    diffs = [float(r["delta_vs_fixed_2"]) for r in sampled]
    errors = [[d - float(r["ci_low"]) for d, r in zip(diffs, sampled)],
              [float(r["ci_high"]) - d for d, r in zip(diffs, sampled)]]
    right.errorbar(xs, diffs, yerr=errors, fmt="o", capsize=5, color=GREEN, ecolor=INK,
                   markersize=7, linewidth=1.8)
    right.set_title("Learning bot minus fixed ±2", loc="left", color=INK, fontsize=13, pad=12)
    right.set_ylim(-.05, .19)
    right.set_yticks([-.04, 0, .04, .08, .12, .16])
    right.set_xlim(-.08, 1.08)
    fig.text(.055, .035, "Right panel: paired differences with approximate 95% intervals across 64 sessions of 250 rounds. Seed 417.",
             color=GRAY, fontsize=9)
    fig.savefig(HERE / "adverse-selection.png", dpi=150, facecolor=PAPER)
    plt.close(fig)


def regime_change():
    rows = read("regime_trajectory.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7), sharey=True, facecolor=PAPER)
    fig.subplots_adjust(left=.075, right=.965, bottom=.20, top=.72, wspace=.16)
    fig.text(.055, .90, "How quickly do the quotes change?", fontsize=23, color=INK, weight="bold")
    fig.text(.055, .827, "Share of rounds quoted at ±3, aligned to each session’s checkpoint", color=GRAY, fontsize=12)
    for ax, scenario, title in zip(axes, ("shift", "stationary"), ("A hidden shift · 20% to 85%", "Stationary control · 20% throughout")):
        axes_style(ax)
        vals = [r for r in rows if r["scenario"] == scenario]
        xs = [(int(r["relative_start"]) + int(r["relative_end"])) / 2 for r in vals]
        ax.axvline(0, color=GRAY, linewidth=1, linestyle=":")
        for field, label, color, marker in [
            ("reset_wide_rate", "Reset every 50", GREEN, "o"),
            ("all_history_wide_rate", "Keep all history", ORANGE, "s")
        ]:
            ax.plot(xs, [float(r[field]) for r in vals], lw=2.6, marker=marker,
                    markersize=3.5, color=color, label=label)
        ax.set_ylim(-.045, 1.05)
        ax.set_title(title, loc="left", color=INK, fontsize=13, pad=12)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_xticks([-100, -50, 0, 50, 100])
        ax.set_xlabel("Rounds from checkpoint", labelpad=9)
    axes[1].legend(frameon=False, loc="upper left", fontsize=10)
    fig.text(.055, .035, "Each point averages a 20-round window across 64 paired sessions. The checkpoint was hidden from both bots. Seed 417.",
             color=GRAY, fontsize=9)
    fig.savefig(HERE / "regime-change.png", dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    stationary()
    regime_change()
