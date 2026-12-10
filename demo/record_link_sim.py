"""Record the link simulation of `python -m bench.demo_link --sim` as one JSON session for the demo UI.

SIMULATION ONLY: runs bench.link_attacks.run for every scenario in bench.link_attacks.ATTACKS (the same calls as
bench.demo_link), nothing is transmitted, no Pluto is opened.

    python -m demo.record_link_sim                    # needs data/tables/frames.csv (obs 14934136 + 14932721)
    python -m demo.record_link_sim --substitute-sample-frames

--substitute-sample-frames: when data/tables is missing (fresh clone, P2-40), every pass uses the committed sample
frames of obs 14932721. The scenarios then differ from demo_link (earlier and live pass carry the same frames, 16
instead of the live pass's own count), so `as_expected` may be false; the session file and the UI say so.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from bench import demo_link as D  # noqa: E402  (titles only; its main() is not called)
from bench import link_attacks as A  # noqa: E402

SAMPLE_OBS = 14932721


def record(substitute: bool = False, attacks=A.ATTACKS) -> dict:
    orig = A.LS.load_frames
    if substitute:
        A.LS.load_frames = lambda obs_id, *a, **k: orig(SAMPLE_OBS, *a, **k)
    scen = []
    try:
        for name in attacks:
            tracemalloc.start()
            t0 = time.perf_counter()
            r = A.run(name)
            r["runtime_s"] = round(time.perf_counter() - t0, 2)
            r["peak_traced_mb"] = round(tracemalloc.get_traced_memory()[1] / 2 ** 20, 1)
            tracemalloc.stop()
            r["title"] = D.TITLES.get(name)
            scen.append(r)
    finally:
        A.LS.load_frames = orig
    return {"recorded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tool": "bench.link_attacks.run (scenarios of bench.demo_link --sim), simulation only, nothing transmitted",
            "channel": {"cfo_sat_hz": A.CFO_SAT, "cfo_attacker_hz": A.CFO_ATK, "snr_db": A.SNR_DB},
            "substitute_frames": substitute,
            "frames_source": (f"sample obs {SAMPLE_OBS} for every pass (data/sample/{SAMPLE_OBS}/frames.csv)"
                              if substitute else f"live obs {A.LIVE_OBS}, earlier obs {A.EARLIER_OBS} (data/tables)"),
            "scenarios": scen}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--substitute-sample-frames", action="store_true")
    ap.add_argument("--out", default=None, help="default demo/sessions/link_sim_<UTC>.json")
    a = ap.parse_args(argv)
    try:
        s = record(a.substitute_sample_frames)
    except ValueError as e:
        print(f"{e}\n(data/tables missing? see P2-40; or use --substitute-sample-frames)", file=sys.stderr)
        return 2
    tag = "_sample" if a.substitute_sample_frames else ""
    out = Path(a.out) if a.out else ROOT / "demo" / "sessions" / f"link_sim{tag}_{s['recorded_utc'].replace(':', '')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, indent=1) + "\n", encoding="utf-8")
    for r in s["scenarios"]:
        print(f"{r['attack']:<9} sent {r['sent']:>3} accepted {r['accepted']:>3} missing {r['missing']} "
              f"rejected {r['rejected']} as_expected {r['as_expected']}")
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
