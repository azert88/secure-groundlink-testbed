"""detect/contrast_features: a short weak line raises the burst features where it is, and only there."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect.contrast_features import NAMES, contrast_features  # noqa: E402


def test_burst_is_seen_only_while_it_is_on():
    rng = np.random.default_rng(0)
    db = rng.normal(-80, 1, (200, 300)) - np.linspace(0, 20, 300)      # coloured receiver noise
    clean = contrast_features(db)
    db[80:100, 150] += 6
    hit = contrast_features(db)
    assert set(hit) == set(NAMES) and all(len(v) == 200 for v in hit.values())
    on, off = hit["burst_w1_n3"][83:97], np.r_[hit["burst_w1_n3"][:60], hit["burst_w1_n3"][120:]]
    assert on.min() > off.max()
    assert abs(np.median(contrast_features(db + 30)["burst_w3_n9"]) - np.median(hit["burst_w3_n9"])) < 1e-3  # gain cancels
    assert clean["burst_w1_n3"].max() < on.min()
