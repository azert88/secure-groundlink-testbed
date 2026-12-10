"""detect/interference_v5: both scores are put on the same scale before averaging, so neither model dominates."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect.interference_v5 import combine, network_scores  # noqa: E402

SCALE = {"gbm": [-12.0, -2.0], "srnet": [-8.0, 1.0]}          # [clean median, clean 99th percentile]


def test_clean_is_zero_and_the_99th_percentile_is_one():
    assert np.allclose(combine([-12.0], [-8.0], SCALE), 0.0)
    assert np.allclose(combine([-2.0], [1.0], SCALE), 1.0)


def test_one_model_alone_counts_for_half():
    assert np.allclose(combine([-2.0], [-8.0], SCALE), 0.5)
    assert np.allclose(combine([-12.0], [1.0], SCALE), 0.5)


def test_piecewise_network_equals_whole_recording():
    torch = pytest.importorskip("torch")
    from dl.model import SRNet, window_score
    torch.manual_seed(0)
    net, x = SRNet(1).eval(), torch.randn(1, 500, 90)
    with torch.no_grad():
        whole = window_score(net(x[None])[0]).numpy()
    assert np.allclose(network_scores(net, x)[0], whole, atol=1e-4)
