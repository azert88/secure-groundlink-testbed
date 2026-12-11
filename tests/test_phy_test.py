"""bench/phy_test.py: TX file + truth, then analysis of a simulated capture (no hardware)."""

import json

import numpy as np

from bench import dsp, iqfile
from bench import link_phy as PHY
from bench import phy_test


def _capture(tmp_path, iq, name):
    base = tmp_path / name
    dsp.to_cs16(iq, 2048.0).tofile(iqfile.paths(base)[0])
    iqfile.write_meta(base, PHY.FS, phy_test.CENTER_HZ, extra={"full_scale": 2048.0, "rx_gain_db": 30.0})
    return base


def test_make_respects_limits(tmp_path):
    doc = phy_test.make(tmp_path / "tx", tmp_path / "truth.json")
    assert len(doc["payloads_hex"]) == 16 and len(set(doc["payloads_hex"])) == 16
    assert all(len(bytes.fromhex(h)) == 64 for h in doc["payloads_hex"])
    assert doc["duration_s"] <= 15.0 and doc["gap_s"] >= 0.02
    meta = iqfile.read_meta(tmp_path / "tx")["global"]
    assert meta["core:sample_rate"] == 528000.0 and meta["bench:full_scale"] == 16384.0
    raw = iqfile.open_cs16(tmp_path / "tx")
    assert np.abs(np.asarray(raw, np.int32)).max() <= 0.2 * 16384 + 1
    assert json.loads((tmp_path / "truth.json").read_text())["data_sha256"] == doc["data_sha256"]


def test_file_is_12_whole_blocks_with_bursts_first(tmp_path):
    """tx_play pushes 1 s blocks (sample_rate samples): the file must be exactly 12 of them (attempt 1 failure)."""
    doc = phy_test.make(tmp_path / "tx", tmp_path / "truth.json")
    n = len(iqfile.open_cs16(tmp_path / "tx")) // 2
    assert n == 12 * PHY.FS and n % PHY.FS == 0 and doc["samples"] == n
    assert doc["duration_s"] == 12.0 and doc["bursts_end_s"] <= 7.0 + 0.96 and doc["bursts_end_s"] < 8.0
    x = dsp.from_cs16(iqfile.open_cs16(tmp_path / "tx"), 16384.0)
    assert np.all(x[int(doc["bursts_end_s"] * PHY.FS):] == 0)           # silence after the bursts
    rep = phy_test.analyze(tmp_path / "tx", tmp_path / "truth.json")
    assert rep["bursts_crc_ok"] == 16 and rep["identical_to_truth"] == 16
    assert max(r["t_s"] for r in rep["bursts"]) < 7.0


def test_analyze_simulated_capture_and_noise(tmp_path):
    phy_test.make(tmp_path / "tx", tmp_path / "truth.json")
    tx = dsp.from_cs16(iqfile.open_cs16(tmp_path / "tx"), 16384.0)
    rx = PHY.channel(0.01 * tx / 0.2, cfo_hz=-7000.0, snr_db=25.0, seed=3)
    rep = phy_test.analyze(_capture(tmp_path, rx, "rx"), tmp_path / "truth.json")
    assert rep["bursts_crc_ok"] == 16 and rep["identical_to_truth"] == 16 and rep["missing_or_wrong"] == []
    assert abs(rep["cfo_hz"]["median"] + 7000.0) < 200.0
    assert rep["burst_level_dbfs"]["median"] > rep["linkband_floor_dbfs"] + 15
    rng = np.random.default_rng(0)
    noise = 1e-4 * (rng.standard_normal(5 * PHY.FS) + 1j * rng.standard_normal(5 * PHY.FS))
    ctrl = phy_test.analyze(_capture(tmp_path, noise, "ctrl"), None)
    assert ctrl["bursts_crc_ok"] == 0
