"""False-alarm gate of the secure runner's checks on clean train + calib recordings (docs/GATES_PHASE2_SEC.md).
Frames only (isolated_bursts needs audio and is not covered). Resumable: one JSON per recording.

  python eval/sec_advisory_fa.py [--raw-dir data/raw] [--out out/sec_advisory_fa]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from detect import guard, run_secure as RS  # noqa: E402
from detect.frames_io import read_metadata, stream_from_dir  # noqa: E402
from detect.hash_store import HashStore, qc_view  # noqa: E402

GATE = {"input_checks": 0.01, "copy_of_archived_frames": 0.02, "unusual_content": 0.02}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw-dir", default="data/raw")
    ap.add_argument("--out", default="out/sec_advisory_fa")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    archive = HashStore.load(Path(cfg["detectors"]["replay"]["store"]))
    splits = json.loads(Path("data/splits.json").read_text(encoding="utf-8"))
    dev = sorted(int(i) for s in splits["satellites"].values() for k, ids in s["splits"].items()
                 if k in ("train", "calib") for i in ids)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    missing = 0
    for oid in dev:
        d, done = Path(a.raw_dir) / str(oid), out / f"{oid}.json"
        if not (d / "demoddata").is_dir():
            missing += 1
            continue
        if done.exists():
            continue
        problems = guard.check_input(d, cfg, archive)
        flags = ["input_checks"] if problems else []
        if not any(p["level"] == "reject" for p in problems):
            frames, norad = stream_from_dir(d / "demoddata", qc_view(cfg), read_metadata(d).get("norad"))
            flags += [x["code"] for x in (RS.copies_advisory(frames, norad, archive),
                                          RS.content_advisory(frames, norad, cfg)) if x]
        done.write_text(json.dumps({"obs_id": oid, "flags": flags, "problems": problems}) + "\n", encoding="utf-8")
        print(oid, flags or "clean", flush=True)
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in out.glob("[0-9]*.json")]
    report = {"recordings": len(rows), "dev_without_frames": missing, "checks": {}}
    for name, limit in GATE.items():
        k = sum(name in r["flags"] for r in rows)
        report["checks"][name] = {"flagged": k, "rate": round(k / len(rows), 4) if rows else None, "limit": limit,
                                  "pass": bool(rows) and k / len(rows) <= limit}
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
