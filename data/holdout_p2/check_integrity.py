"""Integrity check of the held-out download: existence, size and SHA-256 against data/holdout_p2/manifest.csv.

    .venv\\Scripts\\python data\\holdout_p2\\check_integrity.py

Reads file bytes only to hash them; prints paths and counts, never content (no decoding, no parsing of
audio or frames). Per satellite (from download/plan.json): complete / incomplete / not started observations;
observations recorded in download/failures.json are counted as download_failed (excluded, P2-41).
Exit code 1 if any manifest file is missing, empty or mismatching, or a file on disk is not in the manifest.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main(holdout: Path = HERE) -> int:
    raw = holdout / "raw"
    man = {}
    with open(holdout / "manifest.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            man[(r["obs_id"], r["file"])] = r
    plan = json.loads((holdout / "download" / "plan.json").read_text(encoding="utf-8"))
    fpath = holdout / "download" / "failures.json"
    failed = set(json.loads(fpath.read_text(encoding="utf-8"))) if fpath.exists() else set()

    missing, zero, bad = [], [], []
    for (o, rel), r in man.items():
        p = raw / o / rel
        if not p.exists():
            missing.append(f"{o}/{rel}")
            continue
        size = p.stat().st_size
        if size == 0:
            zero.append(f"{o}/{rel}")
        if size != int(r["size_bytes"]) or sha256(p) != r["sha256"]:
            bad.append(f"{o}/{rel}")
    on_disk = set()
    if raw.exists():
        for p in raw.rglob("*"):
            if p.is_file():
                rel = p.relative_to(raw).as_posix().split("/", 1)
                on_disk.add((rel[0], rel[1] if len(rel) > 1 else ""))
    extra = sorted(f"{o}/{r}" for o, r in on_disk - set(man))

    broken = set(missing + bad)
    for sat, obs in plan.items():
        n = {"complete": 0, "incomplete": 0, "not_started": 0, "download_failed": 0}
        for o in obs:
            oid = str(o["obs_id"])
            good = {r for (x, r) in man if x == oid and f"{oid}/{r}" not in broken}
            if oid in failed:
                n["download_failed"] += 1
            elif not (raw / oid).exists():
                n["not_started"] += 1
            elif {"metadata.json", "audio.ogg", "waterfall.png"} <= good and \
                    sum(r.startswith("demoddata/") for r in good) == o["n_demod"]:
                n["complete"] += 1
            else:
                n["incomplete"] += 1
        print(f"norad {sat}: plan {len(obs)}, " + ", ".join(f"{k} {v}" for k, v in n.items()))
    print(f"manifest rows {len(man)} | missing {missing} | zero-size {zero} | mismatch {bad}")
    print(f"on disk, not in manifest: {extra}")
    return 1 if (missing or zero or bad or extra) else 0


if __name__ == "__main__":
    sys.exit(main())
