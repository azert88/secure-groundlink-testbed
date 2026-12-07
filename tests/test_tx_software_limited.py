"""TX safety mode "software_limited" (decision P2-42). FakePluto only: nothing is transmitted, no hardware opened."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from bench import fake_pluto, iqfile, tx_play
from bench.fake_pluto import FakePluto
from bench.safety import (DEFAULT_CONFIG, PLUTO_TX_GAIN_MIN_DB, SW_LIMITED_GAIN_CAP_DB, SafetyError, check_tx,
                          check_tx_software_limited, load_config)


def sw_cfg(**safety) -> dict:
    c = copy.deepcopy(load_config())
    c["devices"] = {r: f"fake:{r}" for r in ("satellite", "attacker", "station")}
    c["safety"].update({"tx_mode": "software_limited", "no_antenna": True, "declared_attenuation_db": 0})
    c["safety"].update(safety)
    return c


def write_cfg(tmp_path: Path, cfg: dict) -> Path:
    p = tmp_path / "bench.yaml"
    p.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return p


def run_tx(monkeypatch, argv) -> None:
    monkeypatch.setattr(sys, "argv", ["bench.tx_play"] + [str(a) for a in argv])
    tx_play.main()


# ------------------------------------------------------------------ guard (no device)
def test_accepts_full_declaration():
    banner = check_tx_software_limited(sw_cfg(), -40, transmit=True, no_attenuator_ack=True)
    assert any("SOFTWARE_LIMITED" in line for line in banner)
    check_tx_software_limited(sw_cfg(), PLUTO_TX_GAIN_MIN_DB, transmit=True, no_attenuator_ack=True)


@pytest.mark.parametrize("gain", [-39.75, -30, -10, 0, -90])
def test_gain_outside_range_refused(gain):
    with pytest.raises(SafetyError, match="outside the software_limited range"):
        check_tx_software_limited(sw_cfg(), gain, transmit=True, no_attenuator_ack=True)


def test_cap_not_raisable_from_config():
    c = sw_cfg(tx_gain_max_db=0, sw_limited_gain_cap_db=0, tx_gain_db=-20)
    with pytest.raises(SafetyError, match="outside the software_limited range"):
        check_tx_software_limited(c, -20, transmit=True, no_attenuator_ack=True)
    assert SW_LIMITED_GAIN_CAP_DB == -40.0


def test_missing_transmit_refused():
    with pytest.raises(SafetyError, match="--transmit"):
        check_tx_software_limited(sw_cfg(), -40, transmit=False, no_attenuator_ack=True)


def test_missing_no_attenuator_ack_refused():
    with pytest.raises(SafetyError, match="--no-attenuator-ack"):
        check_tx_software_limited(sw_cfg(), -40, transmit=True, no_attenuator_ack=False)


@pytest.mark.parametrize("value", [False, None, "true", 1])
def test_no_antenna_not_true_refused(value):
    c = sw_cfg(no_antenna=value)
    with pytest.raises(SafetyError, match="no_antenna"):
        check_tx_software_limited(c, -40, transmit=True, no_attenuator_ack=True)


def test_attenuation_flag_and_fake_30db_refused():
    with pytest.raises(SafetyError, match="contradicts"):
        check_tx_software_limited(sw_cfg(), -40, True, True, confirmed_attenuation=True)
    with pytest.raises(SafetyError, match="use tx_mode: attenuated"):
        check_tx_software_limited(sw_cfg(declared_attenuation_db=30), -40, True, True)
    with pytest.raises(SafetyError, match="declared_attenuation_db"):
        check_tx_software_limited(sw_cfg(declared_attenuation_db=-1), -40, True, True)


# ------------------------------------------------------------------ tx_play end to end (FakePluto)
@pytest.fixture()
def iq(tmp_path):
    base = tmp_path / "tone"
    n = 528000 // 2
    x = 0.1 * 16384 * np.exp(2j * np.pi * 10000 * np.arange(n) / 528000)
    raw = np.empty(2 * n, np.int16)
    raw[0::2], raw[1::2] = np.round(x.real), np.round(x.imag)
    raw.tofile(str(base) + ".sigmf-data")
    meta = {"global": {"core:datatype": "ci16_le", "core:sample_rate": 528000, "bench:full_scale": 16384},
            "captures": [], "annotations": []}
    Path(str(base) + ".sigmf-meta").write_text(json.dumps(meta), encoding="utf-8")
    return base


class Spy(FakePluto):
    """Records every gain write and tx() call, in order."""
    events: list = []
    readback_offset = 0.0
    fail_tx: BaseException | None = None

    def __init__(self, uri):
        super().__init__(uri)
        Spy.events = []

    def __setattr__(self, k, v):
        if k == "tx_hardwaregain_chan0":
            Spy.events.append(("gain", float(v)))
            object.__setattr__(self, "_gain", float(v))
            return
        object.__setattr__(self, k, v)

    def __getattr__(self, k):
        if k == "tx_hardwaregain_chan0":
            g = self.__dict__["_gain"]
            return g + Spy.readback_offset if g != PLUTO_TX_GAIN_MIN_DB else g
        raise AttributeError(k)

    def tx(self, data):
        Spy.events.append(("tx", float(self.tx_hardwaregain_chan0)))
        if Spy.fail_tx is not None:
            raise Spy.fail_tx
        super().tx(data)

    def tx_destroy_buffer(self):
        Spy.events.append(("destroy", None))
        super().tx_destroy_buffer()


@pytest.fixture()
def spy(monkeypatch):
    Spy.readback_offset, Spy.fail_tx, Spy.events = 0.0, None, []
    monkeypatch.setattr(tx_play, "open_pluto", lambda uri: Spy(uri))
    fake_pluto.reset_cable()
    return Spy


def sessions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_session_gain_set_before_tx_and_reset(tmp_path, iq, spy, monkeypatch):
    log = tmp_path / "sessions.jsonl"
    run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, sw_cfg()),
                         "--transmit", "--no-attenuator-ack", "--session-log", log])
    ev = spy.events
    first_tx = next(i for i, e in enumerate(ev) if e[0] == "tx")
    assert ev[0] == ("gain", PLUTO_TX_GAIN_MIN_DB) and ("gain", -40.0) in ev[:first_tx]
    assert all(e[1] == -40.0 for e in ev if e[0] == "tx")
    assert ev[-2] == ("destroy", None) and ev[-1] == ("gain", PLUTO_TX_GAIN_MIN_DB)
    (rec,) = sessions(log)
    assert rec["status"] == "completed" and rec["mode"] == "software_limited"
    assert rec["tx_gain_db"] == -40 and rec["tx_gain_readback_db"] == -40 and rec["tx_gain_after_db"] == -89.75
    assert rec["declared_attenuation_db"] == 0 and rec["center_hz"] == 433920000
    assert rec["flags"]["transmit"] and rec["flags"]["no_attenuator_ack"]
    assert rec["utc_start"].endswith("Z") and rec["utc_end"].endswith("Z")


@pytest.mark.parametrize("argv, match", [
    (["--no-attenuator-ack"], "--transmit"),
    (["--transmit"], "--no-attenuator-ack"),
    (["--transmit", "--no-attenuator-ack", "--tx-gain-db", -30], "outside"),
    (["--transmit", "--no-attenuator-ack", "--i-have-30db-attenuation", "--tx-gain-db", -5], "outside|contradicts"),
])
def test_cli_refusals_open_no_device(tmp_path, iq, spy, monkeypatch, argv, match):
    log = tmp_path / "sessions.jsonl"
    with pytest.raises(SafetyError, match=match):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, sw_cfg()),
                             "--session-log", log] + argv)
    assert spy.events == [] and not log.exists()


def test_cli_no_antenna_false_refused(tmp_path, iq, spy, monkeypatch):
    with pytest.raises(SafetyError, match="no_antenna"):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq,
                             "--config", write_cfg(tmp_path, sw_cfg(no_antenna=False)),
                             "--transmit", "--no-attenuator-ack", "--session-log", tmp_path / "s.jsonl"])
    assert spy.events == []


@pytest.mark.parametrize("offset", [0.75, 0.25])     # -39.25 (> tol) ; -39.75 (within tol but above the cap)
def test_readback_mismatch_aborts_and_resets(tmp_path, iq, spy, monkeypatch, offset):
    spy.readback_offset = offset
    log = tmp_path / "sessions.jsonl"
    with pytest.raises(SafetyError, match="read back"):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, sw_cfg()),
                             "--transmit", "--no-attenuator-ack", "--session-log", log])
    assert not any(e[0] == "tx" for e in spy.events)                    # nothing pushed
    assert spy.events[-2:] == [("destroy", None), ("gain", PLUTO_TX_GAIN_MIN_DB)]
    (rec,) = sessions(log)
    assert rec["status"] == "aborted" and "read back" in rec["error"] and rec["tx_gain_after_db"] == -89.75


def test_readback_within_tolerance_accepted(tmp_path, iq, spy, monkeypatch):
    spy.readback_offset = -0.25                                         # -40.25: within 0.5 dB, below the cap
    log = tmp_path / "sessions.jsonl"
    run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, sw_cfg()),
                         "--transmit", "--no-attenuator-ack", "--session-log", log])
    assert sessions(log)[0]["tx_gain_readback_db"] == -40.25


@pytest.mark.parametrize("exc, status", [(RuntimeError("driver error"), "aborted"),
                                         (KeyboardInterrupt(), "interrupted")])
def test_exception_during_tx_resets_gain(tmp_path, iq, spy, monkeypatch, exc, status):
    spy.fail_tx = exc
    log = tmp_path / "sessions.jsonl"
    with pytest.raises(type(exc)):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, sw_cfg()),
                             "--transmit", "--no-attenuator-ack", "--session-log", log])
    assert spy.events[-2:] == [("destroy", None), ("gain", PLUTO_TX_GAIN_MIN_DB)]
    (rec,) = sessions(log)
    assert rec["status"] == status and rec["tx_gain_after_db"] == -89.75


# ------------------------------------------------------------------ 30 dB mode unchanged
def test_shipped_config_is_attenuated_mode():
    c = yaml.safe_load(Path(DEFAULT_CONFIG).read_text(encoding="utf-8"))
    assert c["safety"]["tx_mode"] == "attenuated" and c["safety"]["declared_attenuation_db"] == 0


def test_attenuated_mode_unchanged(tmp_path, iq, spy, monkeypatch):
    c = sw_cfg(tx_mode="attenuated", declared_attenuation_db=30)
    check_tx(c, -40)
    with pytest.raises(SafetyError, match="above the bench limit"):
        check_tx(c, -5)
    check_tx(c, -5, confirmed_attenuation=True)
    log = tmp_path / "sessions.jsonl"
    run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, c),
                         "--session-log", log])                       # no --transmit needed, as before
    assert [e for e in spy.events if e[0] == "gain"] == [("gain", -40.0)]   # old sequence: one gain write
    assert spy.events[-1] == ("destroy", None) and not log.exists()
    with pytest.raises(SafetyError, match="no-attenuator-ack"):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, c),
                             "--no-attenuator-ack"])
    c0 = sw_cfg(tx_mode="attenuated", declared_attenuation_db=0)
    with pytest.raises(SafetyError, match="declared fixed attenuation 0"):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq, "--config", write_cfg(tmp_path, c0)])


def test_unknown_mode_refused(tmp_path, iq, spy, monkeypatch):
    with pytest.raises(SafetyError, match="unknown safety.tx_mode"):
        run_tx(monkeypatch, ["--device", "satellite", "--iq", iq,
                             "--config", write_cfg(tmp_path, sw_cfg(tx_mode="loud"))])
