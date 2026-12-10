"""Interference v5 (candidate, unsigned): the gradient boosting score and the SRNet score, put on a common scale and
averaged. Needs PyTorch (requirements-dl.txt). Training and evaluation: dl/ensemble.py. Gate: docs/GATES_PHASE2_V5.md.
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from detect.interference_det import derive, k_of_n

MODEL_DIR = Path("models/interference_v5")
BIN_HZ = 48000 / 2048
CHUNK, CONTEXT = 128, 64          # windows; CONTEXT exceeds the network's reach in time (49 windows each side)


def combine(gbm: np.ndarray, net: np.ndarray, scale: dict) -> np.ndarray:
    """Mean of the two scores after mapping each one's clean median to 0 and clean 99th percentile to 1."""
    def z(s, key):
        mid, high = scale[key]
        return (np.asarray(s, float) - mid) / (high - mid)
    return (z(gbm, "gbm") + z(net, "srnet")) / 2


def network_scores(net, x):
    """x: (1, windows, bins) network input. Window scores and strongest bin, computed piece by piece so that a long
    pass fits in the memory of a Raspberry Pi; the result equals one pass over the whole recording."""
    import torch

    from dl.model import window_score
    n, scores, bins = x.shape[1], [], []
    with torch.no_grad():
        for a in range(0, n, CHUNK):
            lo = max(0, a - CONTEXT)
            cells = net(x[:, lo:a + CHUNK + CONTEXT][None])[0][a - lo:a - lo + CHUNK]
            scores.append(window_score(cells))
            bins.append(cells.argmax(-1))
    return torch.cat(scores).numpy(), torch.cat(bins).numpy()


class DetectorV5:
    def __init__(self, model_dir: Path = MODEL_DIR):
        import torch

        from dl.model import SRNet
        self.p = json.loads((Path(model_dir) / "params.json").read_text(encoding="utf-8"))
        with open(Path(model_dir) / "gbm.pkl", "rb") as fh:
            self.gbm = pickle.load(fh)
        self.net = SRNet(1)
        self.net.load_state_dict(torch.load(Path(model_dir) / "srnet.pt", map_location="cpu", weights_only=True))
        self.net.eval()

    def run(self, win: pd.DataFrame, spec_db: np.ndarray, norad: int | None, band_lo_hz: float) -> dict:
        """win: window features of one recording; spec_db: its (windows, bins) spectrogram from band_lo_hz up.

        Returns the same structure as interference_det.Detector.run, so detect/fusion.py takes it unchanged
        ('max_probability' holds the v5 score; the caller gives fusion the matching confidence map).
        """
        import torch

        from dl.model import views
        n = min(len(win), len(spec_db))
        win = win.iloc[:n].reset_index(drop=True)
        g = self.gbm["model"].decision_function(
            derive(win, norad, self.gbm["template"])[self.p["features"]].to_numpy(np.float32))
        s, strongest = network_scores(self.net, views(torch.from_numpy(np.asarray(spec_db[:n], np.float32)), raw=True))
        score = combine(g, s, self.p["scale"])
        alert = k_of_n(score > self.p["tau_flag"], 3, 5)
        hop = float(np.median(np.diff(win["t_start_s"]))) if n > 1 else 0.5
        events, i = [], 0
        while i < n:
            if not alert[i]:
                i += 1
                continue
            j = i
            while j + 1 < n and alert[j + 1]:
                j += 1
            top = i + int(np.argmax(score[i:j + 1]))
            freq = band_lo_hz + float(strongest[top]) * BIN_HZ
            events.append({"t_start_s": float(win.loc[i, "t_start_s"]), "t_end_s": float(win.loc[j, "t_start_s"] + 2 * hop),
                           "n_windows": int(j - i + 1), "max_probability": round(float(score[i:j + 1].max()), 4),
                           "peak_freq_hz": round(freq, 1),
                           "reason": f"interference around {freq:.0f} Hz (combined score {score[top]:.2f}, alarm above "
                                     f"{self.p['tau_flag']:.2f}; deep network places it at this frequency)"})
            i = j + 1
        return {"detector": "interference", "version": "v5", "n_windows": n, "tau": self.p["tau_flag"],
                "smoothing": "3 of 5", "n_alert_windows": int(alert.sum()), "events": events,
                "windows": {"t_start_s": win["t_start_s"].round(3).tolist(), "score": np.round(score, 4).tolist(),
                            "alert": alert.astype(int).tolist()}}
