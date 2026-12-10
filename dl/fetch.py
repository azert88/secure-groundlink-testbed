"""Resumable download of the TRAIN + CALIB audio listed in data/raw/manifest.csv, SHA-256 verified.
Run from the repo root. Test and held-out recordings are never fetched."""
import csv, hashlib, json, sys, time
from pathlib import Path
import urllib.request

sp = json.load(open("data/splits.json"))
want = {int(i) for s in sp["satellites"].values() for k, ids in s["splits"].items() if k in ("train", "calib") for i in ids}
rows = [r for r in csv.DictReader(open("data/raw/manifest.csv")) if r["file"] == "audio.ogg" and int(r["obs_id"]) in want]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


bad = []
streak = 0
for n, r in enumerate(rows, 1):
    dest = Path("data/raw") / r["obs_id"] / "audio.ogg"
    if dest.exists() and sha(dest) == r["sha256"]:
        continue
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    for attempt in range(4):
        try:
            time.sleep(3)  # SatNOGS client politeness interval used by the repo
            req = urllib.request.Request(r["url"], headers={"User-Agent": "dataset-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=120) as u:
                part.write_bytes(u.read())
            if sha(part) != r["sha256"]:
                raise ValueError("SHA-256 mismatch")
            part.replace(dest)
            streak = 0
            print(f"{n}/{len(rows)} {r['obs_id']} ok", flush=True)
            break
        except Exception as e:
            print(f"{n}/{len(rows)} {r['obs_id']} attempt {attempt + 1}: {e}", flush=True)
            part.unlink(missing_ok=True)
            time.sleep(5 * (attempt + 1))
    else:
        bad.append(r["obs_id"])
        streak += 1
        if streak >= 2:  # server is down: do not walk the whole list against it
            print("server unavailable, stopping this round", flush=True)
            sys.exit(1)
print(f"done: {len(rows) - len(bad)}/{len(rows)} verified, failed: {bad}")
sys.exit(1 if bad else 0)
