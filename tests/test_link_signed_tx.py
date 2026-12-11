"""bench/link_signed_tx.py: sealed TX file, then verification of simulated captures (throwaway keys, no hardware)."""

import json
import secrets

import numpy as np
import pytest

from bench import dsp, iqfile
from bench import link_phy as PHY
from bench import link_signed_tx as L
from bench.link_signed import load_frames
from trust.envelope import OVERHEAD


@pytest.fixture(scope="module")
def link(tmp_path_factory):
    d = tmp_path_factory.mktemp("signed")
    key = secrets.token_bytes(32)
    doc = L.seal(key, L.state_file(d / "tx", "sender", True), load_frames(), d / "tx_signed")
    tx = dsp.from_cs16(iqfile.open_cs16(d / "tx_signed"), L.FULL_SCALE)
    rx = PHY.channel(0.01 * tx, cfo_hz=1160.0, snr_db=20.0, seed=1)
    dsp.to_cs16(rx, 2048.0).tofile(iqfile.paths(d / "rx")[0])
    iqfile.write_meta(d / "rx", PHY.FS, L.CENTER_HZ, extra={"full_scale": 2048.0})
    return d, key, doc


def test_file_shape(link):
    d, key, doc = link
    raw = np.asarray(iqfile.open_cs16(d / "tx_signed"), np.int32)
    assert OVERHEAD == 102 and doc["frames"] == 16
    assert len(raw) // 2 == 12 * PHY.FS
    assert np.abs(raw).max() <= 0.2 * 16384 + 1
    assert not raw[: 2 * int(0.99 * PHY.FS)].any()
    assert doc["bursts_end_s"] <= 12 - L.MIN_TAIL_S and not raw[2 * int((doc["bursts_end_s"] + 0.01) * PHY.FS):].any()
    for p in (d / "tx_signed.truth.json", iqfile.paths(d / "tx_signed")[1]):
        assert key.hex() not in p.read_text()


def test_accept_once_then_rollback(link):
    d, key, _ = link
    truth = d / "tx_signed.truth.json"
    r = L.verify(key, L.state_file(d / "rx1", "receiver", True), d / "rx", truth)
    assert (r["crc_ok"], r["accepted"], r["missing"], r["rejected"]) == (16, 16, 0, {})
    assert r["identical_to_sent"] == 16 and r["same_order"]
    again = L.verify(key, L.state_file(d / "rx1", "receiver", False), d / "rx", truth)
    assert again["accepted"] == 0 and again["rejected"] == {"rollback": 16}


def test_wrong_key_rejected(link):
    d, _, _ = link
    r = L.verify(secrets.token_bytes(32), L.state_file(d / "rx2", "receiver", True), d / "rx")
    assert r["accepted"] == 0 and r["rejected"] == {"bad_tag": 16}


def test_refusals(link, tmp_path):
    d, key, _ = link
    with pytest.raises(SystemExit):
        L.state_file(tmp_path / "none", "receiver", False)
    before = json.loads((d / "tx" / "sender_epoch.json").read_text())
    with pytest.raises(SystemExit):                                    # never overwrites a TX file, no epoch used
        L.seal(key, L.state_file(d / "tx", "sender", False), load_frames(), d / "tx_signed")
    with pytest.raises(ValueError):                                    # too long for 12 s, no epoch used
        L.seal(key, L.state_file(d / "tx", "sender", False), load_frames() * 2, d / "long")
    assert json.loads((d / "tx" / "sender_epoch.json").read_text()) == before


def test_burst_level_uses_each_burst_length(link):
    """The last frame of the pass is shorter: its level must not be averaged over the idle time after it."""
    from bench import phy_test
    d, _, _ = link
    rep = phy_test.analyze(d / "rx", d / "tx_signed.truth.json")
    assert len({r["len"] for r in rep["bursts"]}) > 1
    assert rep["burst_level_dbfs"]["max"] - rep["burst_level_dbfs"]["min"] < 0.5
