"""Run detect.run on one capture already on disk (receive side only) and write what the demo UI shows.

    python -m demo.detect_capture --obs-dir data/sample/14932721 --out-dir demo/out

Writes <out-dir>/<name>.json = the detect.run JSON (run(..., full=True), signed models verified as detect.run does)
and <out-dir>/<name>.spectrum.json = the line screen's own statistic for the plot: per bin, the mean over windows of
the PSD normalised by its local baseline (detect/line_screen.screen, same estimator and parameters), the per-window
threshold line_threshold_db, and the band. Refuses any path under a held-out folder. Started by the demo server in a
separate process (memory freed when it ends); nothing is transmitted.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from demo import model as M  # noqa: E402

MAX_POINTS = 1200


def spectrum(obs_dir: Path, cfg: dict, band: list[float]) -> dict:
    import soundfile as sf
    from detect import line_screen as LS
    from detect.audio_front import common_chain, window_psds
    x, sr = sf.read(str(obs_dir / "audio.ogg"), dtype="float32")
    x = x.mean(axis=1) if x.ndim > 1 else x
    y = common_chain(x, sr, cfg["tables"]["chain"])
    del x
    qc = cfg["qc"]
    p = {**qc["psd"], **{k: qc[k] for k in ("line_threshold_db", "line_min_frac_windows", "line_max_width_hz",
                                             "signal_band_margin_hz")}}
    freqs, psd = window_psds(y, sr, qc["psd"])
    sel = (freqs >= band[0]) & (freqs <= band[1])
    f = freqs[sel]
    norm = LS.local_baseline_norm(10 * np.log10(psd[:, sel].astype(np.float64) + 1e-30), float(freqs[1] - freqs[0]), p)
    prof = 10 * np.log10(np.mean(10 ** (norm / 10), axis=0))
    k = max(1, int(np.ceil(len(f) / MAX_POINTS)))                 # max-pool for display: a line is never hidden
    n = len(f) // k * k
    return {"freq_hz": np.round(f[:n].reshape(-1, k).mean(axis=1), 1).tolist(),
            "level_db": np.round(prof[:n].reshape(-1, k).max(axis=1), 2).tolist(),
            "threshold_db": float(p["line_threshold_db"]), "min_frac_windows": float(p["line_min_frac_windows"]),
            "band_hz": band, "pooled_bins": k,
            "what": "mean over windows of the PSD normalised by its local baseline (dB), line screen statistic"}


def main(argv: list[str] | None = None) -> int:
    import yaml
    from detect import run as R
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--obs-dir", required=True)
    ap.add_argument("--out-dir", default=str(M.DETECT_DIR))
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    a = ap.parse_args(argv)
    obs = Path(a.obs_dir)
    if not obs.is_absolute():
        obs = ROOT / obs
    if not M.allowed(obs) or not obs.is_dir():
        print(json.dumps({"error": f"not an allowed capture folder: {a.obs_dir}"}), file=sys.stderr)
        return 2
    import os
    os.chdir(ROOT)                                                 # detect.run and the lock use repo-relative paths
    ok, msg = R.verify_models()
    if not ok:
        print(json.dumps({"error": msg}), file=sys.stderr)
        return 2
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    res = R.run(obs, cfg, full=True)
    name = obs.relative_to(ROOT).as_posix().replace("/", "_")
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    if "audio" in res:
        sp = spectrum(obs, cfg, res["audio"]["band_hz"])
        (out / f"{name}.spectrum.json").write_text(json.dumps(sp) + "\n", encoding="utf-8")
    print(json.dumps({"written": f"{name}.json", "verdict": res.get("verdict")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
