"""dl/: the evaluation must use the detector's real decision rule, and the report must render. Needs torch."""

import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect.interference_det import k_of_n  # noqa: E402
from dl import train_eval as T  # noqa: E402
from dl.model import SRNet, views, window_score  # noqa: E402
from dl.prep import dev_observations, window_labels  # noqa: E402


def test_three_of_five_is_the_detector_rule():
    s = np.random.default_rng(0).normal(size=200)
    for tau in (-0.5, 0.3, 1.2):
        assert np.array_equal(T.three_of_five(s) >= tau, k_of_n(s >= tau, 3, 5))


def test_threshold_respects_budget_in_every_group():
    rng = np.random.default_rng(1)
    v, g = np.r_[rng.normal(0, 1, 900), rng.normal(2, 1, 100)], np.r_[np.zeros(900), np.ones(100)]
    tau = T.thr(v, 0.01, g)
    assert all((v[g == k] > tau).mean() <= 0.01 for k in (0, 1)) and (v > tau).mean() <= 0.01


def test_only_dev_observations_and_labels():
    import json
    sp = json.loads(Path("data/splits.json").read_text(encoding="utf-8"))
    test_ids = {int(i) for s in sp["satellites"].values() for i in s["splits"]["test"]}
    ids = {o["obs_id"] for o in dev_observations()}
    assert not test_ids & ids
    assert not {14971294, 15081287, 15299816} & ids          # rejected by the Phase 1 audio QC
    lab = window_labels(np.arange(0, 5, 0.5), [{"type": "interference", "segments": [[2.2, 3.2]]}])
    assert lab.tolist() == [0, 0, 0, -1, 1, 1, -1, 0, 0, 0]


def test_model_takes_any_size_and_synthetic_data_is_labelled():
    L = torch.randn(150, 300) * 3 - 80
    net = SRNet().eval()
    assert window_score(net(views(L)[None])).shape == (1, 150)
    for seed in range(5):
        y, mask, row = T.synth(L, np.random.default_rng(seed))
        assert y.shape == L.shape and torch.isfinite(y).all()
        assert not mask[row != 1].any() and mask[row == 1].any(-1).all()
