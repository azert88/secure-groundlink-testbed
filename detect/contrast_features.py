"""Narrowband-excess features of the 1 s windows of ONE recording, from its own spectrogram (v4 candidate).

The recording is its own reference, so the receiver's colour cancels: how much a few frequency bins stand out from
their neighbours, and from the same bins at other times, accumulated over several widths and durations.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

BURSTS = ((1, 3), (3, 9), (3, 21), (7, 9), (15, 3))      # (frequency bins, windows); the wide short one is for drift
LINES = (9, 61)                                          # windows
NAMES = [f"burst_w{w}_n{n}" for w, n in BURSTS] + [f"line_n{n}" for n in LINES] + ["on_off_duty"]


def contrast_features(db: np.ndarray) -> dict[str, np.ndarray]:
    """db: (windows, bins) power spectral density in dB. Returns one value per window for each of NAMES."""
    db = np.asarray(db, np.float32)
    contrast = db - median_filter(db, size=(1, 41), mode="nearest")          # against neighbouring frequencies
    c = contrast - np.median(contrast, axis=0)                               # against the same bin at other times
    z = c / np.maximum(1.4826 * np.median(np.abs(c), axis=0), 0.5)
    out = {}
    for w, n in BURSTS:
        s = uniform_filter1d(uniform_filter1d(z, w, axis=1), n, axis=0) * np.sqrt(w * n)
        out[f"burst_w{w}_n{n}"] = s.max(axis=1)
    for n in LINES:                                                          # keeps whole-pass lines visible
        out[f"line_n{n}"] = uniform_filter1d(contrast, n, axis=0).max(axis=1)
    out["on_off_duty"] = uniform_filter1d((z > 3).astype(np.float32), 41, axis=0).max(axis=1)
    return out
