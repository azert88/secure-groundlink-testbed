"""detect/run.py with interference v5 (gradient boosting + SRNet) in place of v2; replay, sequence, line screen and
fusion rules unchanged. If PyTorch or the v5 model is missing, the result is the default v2 one and says so.
v5 is a candidate: its files are NOT signed (docs/GATES_PHASE2_V5.md). The default detector is still detect/run.py.

  python detect/run_v5.py --obs-dir <folder> [--out out.json] [--md out.md]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from detect import fusion as F  # noqa: E402
from detect import run as RUN  # noqa: E402
from detect import sequence_det  # noqa: E402
from detect.audio_front import window_psds  # noqa: E402
from detect.hash_store import qc_view  # noqa: E402
from detect.interference_v5 import MODEL_DIR, DetectorV5  # noqa: E402


def run(obs_dir: Path, cfg: dict, model_dir: Path = MODEL_DIR) -> dict:
    t0 = time.perf_counter()
    out = RUN.run(obs_dir, cfg, full=True)
    raw = out.pop("raw")
    try:
        det = DetectorV5(model_dir)
    except (ImportError, FileNotFoundError) as e:
        out["interference_version"] = f"v2 (fallback, v5 unavailable: {type(e).__name__}: {e})"
        return out
    if "audio" not in out:
        out["interference_version"] = "none (no audio)"
        return out
    win, y, sr, info = RUN.audio_windows(Path(obs_dir) / "audio.ogg", cfg)
    lo, hi = info["band_hz"]
    freqs, pxx = window_psds(y, sr, cfg["qc"]["psd"])
    spec = 10 * np.log10(pxx[:, (freqs >= lo) & (freqs <= hi)] + 1e-30)
    del y, pxx
    inter = det.run(win, spec, out["norad"], lo)
    base = F.load(F.DEFAULT_FUSION)
    fcfg = {**base, "confidence": {**base["confidence"], "interference_model": det.p["calibration"]},
            "quarantine_min_score": {**base["quarantine_min_score"], "interference_model": det.p["tau_quarantine"]}}
    tau = lambda name: out["detectors"].get(name, {}).get("tau", float("inf"))
    spc = sequence_det.sat_params(out["norad"], qc_view(cfg))["spc"] if raw["sequence"] is not None else None
    out["fusion"] = F.fuse(raw["replay"], raw["sequence"], inter, raw["lines"], fcfg, tau("replay"), tau("sequence"),
                           spc, info["f_edge_hz"], hi)
    out["verdict"] = out["fusion"]["verdict"]
    out["interference_version"] = "v5 (candidate, unsigned)"
    out["detectors"]["interference"] = {"model": Path(model_dir).as_posix(), "n_windows": inter["n_windows"],
                                        "tau": inter["tau"], "smoothing": inter["smoothing"],
                                        "n_alert_windows": inter["n_alert_windows"], "n_events": len(inter["events"])}
    out["runtime_s"] = round(time.perf_counter() - t0, 2)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the detectors with interference v5 on one raw recording folder")
    ap.add_argument("--obs-dir", required=True)
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--model-dir", default=str(MODEL_DIR))
    ap.add_argument("--out", default=None, help="JSON output (default: stdout)")
    ap.add_argument("--md", default=None, help="short Markdown report")
    ap.add_argument("--no-verify", action="store_true", help="skip the signed-model check (development only)")
    a = ap.parse_args(argv)
    if not a.no_verify:
        ok, msg = RUN.verify_models()
        if not ok:
            print(json.dumps({"error": msg}), file=sys.stderr)
            return 2
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    res = run(Path(a.obs_dir), cfg, Path(a.model_dir))
    txt = json.dumps(res, indent=1, default=str)
    Path(a.out).write_text(txt + "\n", encoding="utf-8") if a.out else print(txt)
    if a.md:
        Path(a.md).write_text(F.markdown(res), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
