"""Thin pyadi-iio wrapper (the only module that opens a Pluto). Requires requirements-bench.txt.

Scaling [UNVERIFIED for the installed firmware, check on the first loop-back]: pyadi-iio TX takes complex samples
up to 2^14; RX returns 12-bit values sign-extended (about +-2^11). The values are recorded in each IQ file's meta.
"""

from __future__ import annotations

import numpy as np

TX_FULL_SCALE = 2 ** 14
RX_FULL_SCALE = 2 ** 11


def open_pluto(uri: str):
    if str(uri).startswith("fake:"):                # rehearsal stand-in, no hardware (bench/fake_pluto.py)
        from bench.fake_pluto import FakePluto
        return FakePluto(uri)
    import adi                                     # pyadi-iio; imported here so the rest of bench/ runs without it
    return adi.Pluto(uri)


def configure_rx(sdr, cfg: dict, gain_db: float) -> None:
    rf = cfg["rf"]
    sdr.sample_rate = int(rf["sample_rate"])
    sdr.rx_lo = int(rf["center_hz"])
    sdr.rx_rf_bandwidth = int(rf["rf_bandwidth"])
    sdr.gain_control_mode_chan0 = "manual"
    sdr.rx_hardwaregain_chan0 = float(gain_db)
    sdr.rx_buffer_size = int(cfg["rx"]["buffer_samples"])


def configure_tx(sdr, cfg: dict, gain_db: float) -> None:
    """Call only after bench.safety.check_tx accepted gain_db."""
    rf = cfg["rf"]
    sdr.sample_rate = int(rf["sample_rate"])
    sdr.tx_lo = int(rf["center_hz"])
    sdr.tx_rf_bandwidth = int(rf["rf_bandwidth"])
    sdr.tx_hardwaregain_chan0 = float(gain_db)


def configure_tx_software_limited(sdr, cfg: dict, gain_db: float) -> float:
    """tx_mode software_limited: gain to the minimum first, then RF settings, then the requested gain, read back.

    Call only after bench.safety.check_tx_software_limited accepted gain_db, and before any tx() call.
    Returns the read-back gain; raises SafetyError if it differs from gain_db by more than the tolerance or
    exceeds the hard cap. The caller resets the gain in a finally block (tx_off).
    """
    from bench.safety import (PLUTO_TX_GAIN_MIN_DB, SW_LIMITED_GAIN_CAP_DB, SW_LIMITED_READBACK_TOL_DB,
                              SafetyError)
    if float(gain_db) > SW_LIMITED_GAIN_CAP_DB:
        raise SafetyError(f"tx gain {gain_db} dB above the software_limited cap {SW_LIMITED_GAIN_CAP_DB} dB")
    sdr.tx_hardwaregain_chan0 = PLUTO_TX_GAIN_MIN_DB         # lowest gain before the LO / rate are touched
    rf = cfg["rf"]
    sdr.sample_rate = int(rf["sample_rate"])
    sdr.tx_lo = int(rf["center_hz"])
    sdr.tx_rf_bandwidth = int(rf["rf_bandwidth"])
    sdr.tx_hardwaregain_chan0 = float(gain_db)
    readback = float(sdr.tx_hardwaregain_chan0)
    if abs(readback - float(gain_db)) > SW_LIMITED_READBACK_TOL_DB or readback > SW_LIMITED_GAIN_CAP_DB:
        raise SafetyError(f"tx gain read back {readback:g} dB, requested {gain_db:g} dB "
                          f"(tolerance {SW_LIMITED_READBACK_TOL_DB} dB, cap {SW_LIMITED_GAIN_CAP_DB:g} dB): abort")
    return readback


def tx_off(sdr) -> float | None:
    """Destroy the TX buffer and set the TX gain to its minimum; both are attempted even if one fails.

    Returns the gain read back afterwards (None if it cannot be read). Re-raises the first failure."""
    from bench.safety import PLUTO_TX_GAIN_MIN_DB
    try:
        sdr.tx_destroy_buffer()
    finally:
        sdr.tx_hardwaregain_chan0 = PLUTO_TX_GAIN_MIN_DB
    try:
        return float(sdr.tx_hardwaregain_chan0)
    except Exception:
        return None


def describe(sdr) -> dict:
    out = {}
    for k in ("sample_rate", "rx_lo", "tx_lo", "rx_hardwaregain_chan0", "tx_hardwaregain_chan0"):
        try:
            out[k] = getattr(sdr, k)
        except Exception as e:                     # attribute names differ across pyadi-iio versions
            out[k] = f"n/a ({type(e).__name__})"
    return out


def complex_from_int16(raw: np.ndarray, full_scale: float) -> np.ndarray:
    return (raw[0::2].astype(np.float64) + 1j * raw[1::2].astype(np.float64)) / full_scale
