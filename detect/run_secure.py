"""Hardened entry point for a recording you do not trust. The locked detectors run unchanged; this can only raise a
verdict, never lower it (gate: docs/GATES_PHASE2_SEC.md; threat model: docs/SECURITY.md).

  1. trust     signed locks of fusion and replay v2.1 (the second also covers config.yaml); optional pinned
               public-key fingerprint kept OUTSIDE the repository. No option skips this or loads another model.
  2. input     detect/guard.py. reject -> quarantine without running; unverified -> at best flag.
  3. detectors detect/run_p2.py. A crash gives quarantine, not a stack trace and no verdict.
  4. advisories reported always; with --strict any advisory turns accept into flag. Thresholds not yet measured.

An unsigned recording is never authenticated: accept means "no evidence of attack found".

  python -m detect.run_secure --obs-dir <folder> [--strict] [--out report.json]
  GROUNDLINK_PUBKEY_SHA256=<hex> python -m detect.run_secure ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from detect import guard, sequence_det  # noqa: E402
from detect import run_p2 as P  # noqa: E402
from detect.frames_io import read_metadata, stream_from_dir  # noqa: E402
from detect.hash_store import HashStore, qc_view  # noqa: E402
from trust import manifest as tm  # noqa: E402

VERSION = "v2.1"
SHIFT_S, MIN_COPIES, MIN_BURST_WINDOWS = 20.0, 3, 5           # docs/GATES_PHASE2_SEC.md
NOTE = "unsigned recording: 'accept' means no evidence of attack was found, not that the data is authentic"


def verify_trust(pubkey_sha256: str | None = None) -> tuple[bool, str]:
    if pubkey_sha256:
        actual = hashlib.sha256(tm.DEFAULT_PUB.read_bytes()).hexdigest()
        if actual != pubkey_sha256.strip().lower():
            return False, f"public key fingerprint is {actual}, expected {pubkey_sha256}: the key was replaced"
    return P.verify(VERSION)


def copies_advisory(frames: list[dict], norad: int | None, archive: HashStore) -> dict | None:
    """Frames also archived, but only at another time. Uses no metadata, so editing it does not hide them."""
    n = 0
    for f in frames:
        hits = archive.lookup(norad, f["sha256"], None)
        n += bool(hits) and min(abs((f["t_utc"] - h[2]).total_seconds()) for h in hits) > SHIFT_S
    if n < MIN_COPIES:
        return None
    return {"code": "copy_of_archived_frames",
            "detail": f"{n} frames are byte-identical to archived frames received more than {SHIFT_S:.0f} s apart"}


def content_advisory(frames: list[dict], norad: int | None, cfg: dict) -> dict | None:
    sc = cfg["detectors"]["sequence"]
    model = json.loads(Path(sc["profile"]).read_text(encoding="utf-8"))
    tau = json.loads(Path(sc["threshold"]).read_text(encoding="utf-8"))["tau"]
    res = sequence_det.detect(frames, norad, qc_view(cfg), model, causal=False)
    n = sum("content" in r["evidence"] and r["score"] >= tau for r in res["frames"])
    if not n:
        return None
    return {"code": "unusual_content", "detail": f"{n} frame(s) change bytes that are constant in clean telemetry"}


def burst_advisory(interference: dict | None) -> dict | None:
    """Short bursts never reach the 3-of-5 rule, however strong."""
    if not interference or interference.get("n_alert_windows") or \
            interference.get("n_raw_alert_windows", 0) < MIN_BURST_WINDOWS:
        return None
    return {"code": "isolated_bursts",
            "detail": f"{interference['n_raw_alert_windows']} separate windows over the interference threshold"}


def assess(obs_dir: Path, strict: bool = False) -> dict:
    """Verdict for one folder. Run from the repository root (the locked detectors use relative paths)."""
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    store_path = Path(cfg["detectors"]["replay"]["store"])
    archive = HashStore.load(store_path)
    obs_dir = Path(obs_dir)
    problems = guard.check_input(obs_dir, cfg, archive)
    advisories, report = [], None
    if not any(p["level"] == "reject" for p in problems):
        try:
            report = P.run(obs_dir, cfg, VERSION, full=True)
            raw = report.pop("raw")
            if (obs_dir / "demoddata").is_dir():
                meta = read_metadata(obs_dir)
                frames, norad = stream_from_dir(obs_dir / "demoddata", qc_view(cfg), meta.get("norad"))
                advisories += [copies_advisory(frames, norad, archive), content_advisory(frames, norad, cfg)]
            advisories.append(burst_advisory(raw["interference"]))
        except Exception as e:                          # noqa: BLE001 - fail closed
            problems.append({"code": "detector_error", "level": "reject", "detail": f"{type(e).__name__}: {e}"})
    advisories = [a for a in advisories if a]
    if any(p["level"] == "reject" for p in problems):
        verdict = "quarantine"
    elif report["verdict"] == "accept" and (problems or (strict and advisories)):
        verdict = "flag"
    else:
        verdict = report["verdict"]
    return {"verdict": verdict, "authentication": "none", "note": NOTE, "strict": strict,
            "input_problems": problems, "advisories": advisories, "detector_report": report}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hardened detector run on an untrusted recording folder",
                                 allow_abbrev=False)
    ap.add_argument("--obs-dir", required=True)
    ap.add_argument("--strict", action="store_true", help="any advisory turns accept into flag (more false alarms)")
    ap.add_argument("--pubkey-sha256", default=os.environ.get("GROUNDLINK_PUBKEY_SHA256"),
                    help="expected SHA-256 of keys/public/ed25519_public.pem, kept outside the repository")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    obs, out = Path(a.obs_dir).absolute(), Path(a.out).absolute() if a.out else None
    os.chdir(ROOT)
    ok, msg = verify_trust(a.pubkey_sha256)
    if not ok:
        print(json.dumps({"error": msg}), file=sys.stderr)
        return 2
    if not a.pubkey_sha256:
        print("warning: public key not pinned (--pubkey-sha256 or GROUNDLINK_PUBKEY_SHA256)", file=sys.stderr)
    txt = json.dumps(assess(obs, a.strict), indent=1, default=str)
    out.write_text(txt + "\n", encoding="utf-8") if out else print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
