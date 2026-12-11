"""Charts of docs/PHASE2_REPORT.md, drawn from the result files, so no number is typed by hand.

    python scripts/report_figures.py     -> docs/figures/{detection,false_alarms,v5_strength,snr_grid,radio_link}.svg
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
plt.rcParams.update({"font.family": ["Liberation Sans", "Arial", "DejaVu Sans"], "font.size": 10, "text.color": INK,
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


def snr_grid(h: dict) -> None:
    by = h["detection_known"]["v2.1"]["interference_snrgrid"]["by_snr_db"]
    xs = sorted(int(k) for k in by)
    rate, lo, hi = ([100 * by[str(x)][i] for x in xs] for i in range(3))
    fig, ax = plt.subplots(figsize=(7.4, 2.6))
    ax.fill_between(xs, lo, hi, color=BLUE, alpha=0.16, linewidth=0)
    ax.plot(xs, rate, color=BLUE, linewidth=2, marker="o", markersize=8, markeredgecolor="white", markeredgewidth=1.5, clip_on=False)
    for x in (-5, 10, 20, 35):
        ax.annotate(f"{rate[xs.index(x)]:.0f} %", (x, hi[xs.index(x)]), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=9, fontweight="bold")
    ax.set_xticks(xs)
    ax.set_xlabel("Signal-to-interference level (dB): strong interference on the left, weak on the right")
    ax.set_ylim(-3, 108)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25 %", "50 %", "75 %", "100 %"])
    bare(ax, "y")
    save(fig, "snr_grid.svg")


def radio_link(p: dict, v: dict) -> None:
    y = p["level_dbfs"]
    t = [i * p["step_s"] for i in range(len(y))]
    keep = [i for i, x in enumerate(t) if 2.4 <= x <= 13.0]
    fig, ax = plt.subplots(figsize=(7.4, 2.7))
    ax.plot([t[i] for i in keep], [y[i] for i in keep], color=BLUE, linewidth=1.3)
    for r in v["rows"]:
        ax.text(r["rx_s"] + (0.13 if r["counter"] < 15 else 0.03), -50.5, str(r["counter"]), ha="center", fontsize=8, color=INK)
    ax.text(7.95, -43.5, f"{v['accepted']} signed frames, {v['accepted']} accepted (number = frame counter)", ha="center", fontsize=9.5, fontweight="bold")
    ax.annotate("transmitter start-up", (3.45, max(y[i] for i in keep)), textcoords="offset points", xytext=(12, -8), fontsize=9, color=MUTED)
    ax.text(12.95, -76.5, "noise floor", ha="right", fontsize=9, color=MUTED)
    ax.set_xlim(2.4, 13)
    ax.set_xlabel("Time in the station capture (s)")
    ax.set_ylabel("Received level (dBFS)")
    bare(ax, "y")
    save(fig, "radio_link.svg")


def main() -> int:
    h = json.loads((ROOT / "eval/out/holdout_p2.json").read_text(encoding="utf-8"))
    detection(h)
    false_alarms(h)
    v5_strength(json.loads((ROOT / "eval/out/v5/report.json").read_text(encoding="utf-8")))
    snr_grid(h)
    link = ROOT / "eval/out/radio_link"
    radio_link(*(json.loads((link / f).read_text(encoding="utf-8")) for f in ("rx_signed_1.power_10ms.json", "rx_signed_1.verify.json")))
    print(f"written {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
