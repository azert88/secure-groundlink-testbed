"""Dev spectrograms + baseline features, train + calib only. Resumable.

data/raw/<obs>/audio.ogg + recipes (clean, benign, interference, S3 dev SNR grid) -> data/cache/dl/<obs>__<variant>.npz
Same chain as the dataset (recipe applied to the raw audio, then Ogg Vorbis round trip). Frames are not needed.

  python dl/prep.py [--workers 4]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
import soundfile as sf
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from attacks.apply import apply_recipe  # noqa: E402
from attacks.interference import reference_powers  # noqa: E402
from detect import line_screen as LS  # noqa: E402
from detect.audio_front import common_chain, window_psds  # noqa: E402
from detect.features import FEATURES, window_features  # noqa: E402

CACHE = Path("data/cache/dl")
GROUPS = ("clean", "benign", "interference", "s3dev_snrgrid")


def dev_observations() -> list[dict]:
    """Train + calib observations with their station. Test observations are never listed."""
    out = []
    for norad, sat in json.loads(Path("data/splits.json").read_text(encoding="utf-8"))["satellites"].items():
        for split in ("train", "calib"):
            for oid in sat["splits"][split]:
                o = sat["obs"][str(oid)]
                if not o["audio"]:          # failed the Phase 1 audio QC
                    continue
                out.append({"obs_id": int(oid), "station": int(o["station_id"]), "norad": int(norad), "split": split})
    return out


def recipes_of(oid: int) -> list[Path]:
    paths = sorted(Path("data/recipes", str(oid)).glob("*.json")) + sorted(Path("data/recipes_s3dev", str(oid)).glob("*.json"))
    return [p for p in paths if json.loads(p.read_text(encoding="utf-8"))["group"] in GROUPS]


def window_labels(t: np.ndarray, ops: list[dict], win_s: float = 1.0) -> np.ndarray:
    """1 = interference active for >= 0.5 s of the window, 0 = none, -1 = partial (ignored)."""
    ov = np.zeros(len(t))
    for op in ops:
        if op["type"] == "interference":
            for a, b in op["segments"]:
                ov = np.maximum(ov, np.clip(np.minimum(t + win_s, b) - np.maximum(t, a), 0, None))
    return np.where(ov >= 0.5, 1, np.where(ov > 0, -1, 0)).astype(np.int8)


def do_obs(oid: int, recipes: list[Path] | None = None, cache: Path = CACHE) -> str:
    todo = [p for p in (recipes_of(oid) if recipes is None else recipes) if not (cache / f"{oid}__{p.stem}.npz").exists()]
    audio = Path("data/raw", str(oid), "audio.ogg")
    if not audio.exists():
        return f"{oid}: no audio"
    if not todo:
        return f"{oid}: cached"
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    psd = {**cfg["qc"]["psd"], "chunk_windows": cfg["tables"]["features_chunk_windows"]}
    x, sr = sf.read(str(audio), dtype="float32")
    x = x.mean(axis=1) if x.ndim > 1 else x
    freqs, pxx = window_psds(x, sr, psd)
    f_edge, f_drop = LS.estimate_f_edge(freqs, 10 * np.log10(pxx + 1e-30), cfg["qc"]["psd"])
    lo, hi = float(psd["f_low_hz"]), float(f_drop - cfg["tables"]["feature_band_top_margin_hz"])
    del pxx
    clean = {"obs_id": oid, "audio": x, "sr": sr, "frames": [], "f_low": lo, "f_edge": float(f_edge),
             "ref": reference_powers(x, sr, psd, lo, f_edge, hi, None)}
    for path in todo:
        recipe = json.loads(path.read_text(encoding="utf-8"))
        y = common_chain(apply_recipe(recipe, clean)["audio"], sr, cfg["tables"]["chain"])
        w = window_features(y, sr, psd, lo, hi)
        f, p = window_psds(y, sr, psd)
        spec = (10 * np.log10(p[:, (f >= lo) & (f <= hi)] + 1e-30)).astype(np.float16)
        n = min(len(spec), len(w["t_start_s"]))
        out = cache / f"{oid}__{path.stem}.npz"
        np.savez(out.with_suffix(".tmp.npz"), spec=spec[:n], label=window_labels(w["t_start_s"][:n], recipe["operations"]),
                 recipe=str(path), **{k: np.asarray(w[k][:n], np.float32) for k in ["t_start_s"] + FEATURES})
        out.with_suffix(".tmp.npz").replace(out)
    return f"{oid}: {len(todo)} variants"


def main() -> int:
    ap = argparse.ArgumentParser(description="Dev spectrogram cache for dl/train_eval.py")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    ids = [o["obs_id"] for o in dev_observations()]
    with Pool(a.workers, maxtasksperchild=2) as pool:
        for i, msg in enumerate(pool.imap_unordered(do_obs, ids), 1):
            print(f"{i}/{len(ids)} {msg}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
