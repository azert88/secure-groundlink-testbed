"""Charts of docs/PHASE2_REPORT.md, drawn from the result files, so no number is typed by hand.

    python scripts/report_figures.py     -> docs/figures/{detection,false_alarms,v5_strength}.svg
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7"
plt.rcParams.update({"font.family": ["Liberation Sans", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK, "svg.hashsalt": "report"})


def bare(ax, grid_axis: str) -> None:
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis=grid_axis, color=GRID, linewidth=1)
    ax.set_axisbelow(True)


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)


def bars(ax, rows: list[tuple[str, dict]]) -> None:
    """Horizontal bars of {k, n, rate_wilson95: [rate, lo, hi]}, one hue, whisker = 95 % interval."""
    y = list(range(len(rows)))[::-1]
    for yi, (label, m) in zip(y, rows):
        rate, lo, hi = (100 * v for v in m["rate_wilson95"])
        ax.barh(yi, rate, height=0.58, color=BLUE)
        ax.plot([lo, hi], [yi, yi], color=INK, linewidth=1, solid_capstyle="butt")
        for edge in (lo, hi):
            ax.plot([edge, edge], [yi - 0.13, yi + 0.13], color=INK, linewidth=1)
        ax.text(max(hi, rate) + 1.5, yi, f"{rate:.0f} %", va="center", fontsize=9.5, fontweight="bold")
    ax.set_yticks(y, [label for label, _ in rows])
    ax.set_xlim(0, 112)
    ax.set_xticks([0, 25, 50, 75, 100], ["0", "25 %", "50 %", "75 %", "100 %"])
    bare(ax, "x")


def detection(h: dict) -> None:
    k, u = h["detection_known"]["v2.1"], h["detection_unknown"]["v2.1"]
    frames = [("Standard combined attack (any alarm)", k["standard_combo"]["alarm"]),
              ("Replay inside a pass", k["replay_intra_pass"]["replay_detected"]),
              ("Replay from another pass (any alarm)", u["evasion_cross_pass"]["alarm"]),
              ("Replay disguised: one byte changed", u["near_copy"]["replay_detected"]),
              ("Sequence anomaly", k["sequence"]["sequence_detected"])]
    jam = [("Interference", k["interference"]["interference_detected"]),
           ("Evasion: hidden in the strongest signal", u["evasion_strongest"]["interference_detected"]),
           ("Evasion: intermittent", u["evasion_intermittent"]["interference_detected"]),
           ("Evasion: drifting in frequency", u["evasion_drift"]["interference_detected"]),
           ("Evasion: just below threshold", u["evasion_near_threshold"]["interference_detected"])]
    fig, (a, b) = plt.subplots(2, 1, figsize=(7.4, 4.5), gridspec_kw={"hspace": 0.45})
    bars(a, frames)
    bars(b, jam)
    a.set_title("Replay and forgery: strong", loc="left", fontsize=11, fontweight="bold")
    b.set_title("Interference: partial", loc="left", fontsize=11, fontweight="bold")
    a.set_xticklabels([])
    save(fig, "detection.svg")


def false_alarms(h: dict) -> None:
    f = h["false_alarms"]["v2.1"]
    fig, ax = plt.subplots(figsize=(7.4, 1.35))
    bars(ax, [("Stations seen in Phase 1", f["seen_stations"]), ("Stations never seen", f["new_stations"]), ("All", f["all"])])
    ax.set_xlim(0, 56)
    ax.set_xticks([0, 10, 20, 30, 40, 50], ["0", "10 %", "20 %", "30 %", "40 %", "50 %"])
    save(fig, "false_alarms.svg")


def v5_strength(v: dict) -> None:
    bins = ["-10..0", "0..10", "10..20", "20..35"]
    x = range(len(bins))
    fig, ax = plt.subplots(figsize=(7.4, 2.7))
    for key, label, colour in (("v5", "With the deep network (v5)", BLUE), ("gbm", "Gradient boosting alone", ORANGE)):
        y = [100 * v["models"][key]["by"]["snr_bin"][b][0] for b in bins]
        ax.plot(x, y, color=colour, linewidth=2, marker="o", markersize=8, markeredgecolor="white",
                markeredgewidth=1.5, label=label, clip_on=False)
        for xi, yi in zip(x, y):
            ax.annotate(f"{yi:.0f} %", (xi, yi), textcoords="offset points", xytext=(0, 9 if key == "v5" or yi < 10 else -16),
                        ha="center", fontsize=9)
    ax.set_xticks(list(x), ["very strong\n(-10 to 0 dB)", "strong\n(0 to 10 dB)", "medium\n(10 to 20 dB)",
                            "weak\n(20 to 35 dB)"])
    ax.set_ylim(-8, 115)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25 %", "50 %", "75 %", "100 %"])
    ax.set_xlim(-0.35, 3.35)
    bare(ax, "y")
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    save(fig, "v5_strength.svg")


def main() -> int:
    h = json.loads((ROOT / "eval/out/holdout_p2.json").read_text(encoding="utf-8"))
    detection(h)
    false_alarms(h)
    v5_strength(json.loads((ROOT / "eval/out/v5/report.json").read_text(encoding="utf-8")))
    print(f"written {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
