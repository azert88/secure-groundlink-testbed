"""Charts of docs/PHASE2_REPORT.md, drawn from the result files, so no number is typed by hand.

    python scripts/report_figures.py     -> docs/figures/paper_{sir,radio,v5}.svg

Same look as the Phase 1 report: framed axes, light blue bars, orange line, one column wide (3.5 in).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"
FILL, EDGE, ORANGE = "#9ecae1", "#3182bd", "#d95f02"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5, "axes.linewidth": 0.7, "svg.hashsalt": "report",
                     "legend.fontsize": 7})


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=0.02, metadata={"Date": None})
    plt.close(fig)


def sir(h: dict) -> None:
    by = h["detection_known"]["v2.1"]["interference_snrgrid"]["by_snr_db"]
    xs = sorted(int(k) for k in by)
    rate, lo, hi = ([by[str(x)][i] for x in xs] for i in range(3))
    fig, ax = plt.subplots(figsize=(3.5, 2.05))
    err = [[max(0, r - a) for r, a in zip(rate, lo)], [max(0, b - r) for r, b in zip(rate, hi)]]
    ax.errorbar(xs, rate, yerr=err, color=ORANGE, marker="o", markersize=3.5, linewidth=1.1, elinewidth=0.8, capsize=2)
    ax.set(xlabel="SIR (dB)  (low = strong interference)", ylabel="Detection probability", ylim=(-0.03, 1.05), xticks=xs)
    save(fig, "paper_sir.svg")


def radio(p: dict, v: dict) -> None:
    t = [i * p["step_s"] for i in range(len(p["level_dbfs"]))]
    pts = [(x, y) for x, y in zip(t, p["level_dbfs"]) if 2.4 <= x <= 12.4]
    fig, ax = plt.subplots(figsize=(3.5, 1.85))
    ax.plot(*zip(*pts), color=EDGE, linewidth=0.8)
    for r in v["rows"]:
        ax.text(r["rx_s"] + (0.13 if r["counter"] < 15 else 0.05), -51.5, str(r["counter"]), ha="center", fontsize=5.5)
    ax.text(3.75, -24, "transmitter start-up", fontsize=6.5)
    ax.set(xlabel="Time in the station capture (s)", ylabel="Received level (dBFS)", xlim=(2.4, 12.4), ylim=(-82, -14))
    save(fig, "paper_radio.svg")


def v5(d: dict) -> None:
    bins, names = ["-10..0", "0..10", "10..20", "20..35"], ["[−10, 0)", "[0, 10)", "[10, 20)", "[20, 35]"]
    fig, ax = plt.subplots(figsize=(3.5, 1.95))
    for dx, key, label, face in ((-0.19, "gbm", "Gradient boosting alone", "#ffffff"), (0.19, "v5", "Version 5", FILL)):
        y = [d["models"][key]["by"]["snr_bin"][b][0] for b in bins]
        bars = ax.bar([i + dx for i in range(4)], y, width=0.36, color=face, edgecolor=EDGE, linewidth=0.8, label=label)
        ax.bar_label(bars, [f"{a:.2f}" for a in y], fontsize=6.5, padding=1.5)
    ax.set(xlabel="SIR (dB)", ylabel="Recordings found", ylim=(0, 1.28), yticks=[0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xticks(range(4), names)
    ax.legend(loc="upper center", ncol=2, frameon=False)
    save(fig, "paper_v5.svg")


def main() -> int:
    def load(p: str) -> dict:
        return json.loads((ROOT / p).read_text(encoding="utf-8"))

    sir(load("eval/out/holdout_p2.json"))
    radio(load("eval/out/radio_link/rx_signed_1.power_10ms.json"), load("eval/out/radio_link/rx_signed_1.verify.json"))
    v5(load("eval/out/v5/report.json"))
    print(f"written {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
