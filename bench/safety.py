"""RF safety guard for the conducted bench. Every TX script calls `check_tx` before opening a Pluto.

Rules (docs/BENCH_LOG.md, bench/README.md):
  * conducted only, no antenna;
  * at least `min_fixed_attenuation_db` of fixed attenuation in every TX -> RX path, declared in config;
  * TX hardware gain <= `tx_gain_max_db` unless the operator passes --i-have-30db-attenuation;
  * worst-case power at any RX input (TX at its maximum, declared attenuation) stays below the RX absolute maximum.
The guard cannot see the cables: it checks what the operator declares, and refuses when the declaration is unsafe.

Two TX modes, chosen by `safety.tx_mode` in the bench config (decision P2-42):
  * "attenuated" (default, preferred): the rules above, unchanged.
  * "software_limited" (no attenuators on the bench): the declared attenuation is the truth (normally 0); the TX
    hardware gain is capped at SW_LIMITED_GAIN_CAP_DB = -40 dB, a constant of this module that no config key or
    command-line option raises; TX needs `safety.no_antenna: true`, --transmit and --no-attenuator-ack.
    tx_play sets the gain before any buffer, reads it back (SW_LIMITED_READBACK_TOL_DB), resets it to
    PLUTO_TX_GAIN_MIN_DB in a finally block, and appends one line per session to out/bench/sessions.jsonl.
    Protection is software only: a gain written to the device by another program is not caught.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "bench" / "config.yaml"
DEFAULT_SESSION_LOG = ROOT / "out" / "bench" / "sessions.jsonl"

TX_MODE_ATTENUATED = "attenuated"
TX_MODE_SOFTWARE_LIMITED = "software_limited"
PLUTO_TX_GAIN_MIN_DB = -89.75            # lowest Pluto TX hardware gain; also the "safe" value set on exit
SW_LIMITED_GAIN_CAP_DB = -40.0           # hard cap in software_limited mode; deliberately NOT read from config / CLI
SW_LIMITED_READBACK_TOL_DB = 0.5         # |read-back - requested| above this aborts the session


class SafetyError(RuntimeError):
    pass


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def worst_case_rx_dbm(cfg: dict, tx_gain_db: float | None = None) -> float:
    """Power at the RX input if the TX ran at `tx_gain_db` (default: 0 dB = maximum) through the declared attenuation."""
    s = cfg["safety"]
    gain = 0.0 if tx_gain_db is None else float(tx_gain_db)
    return float(s["tx_max_dbm"]) + gain - float(s["declared_attenuation_db"])


def check_tx(cfg: dict, tx_gain_db: float, confirmed_attenuation: bool = False) -> list[str]:
    """Raise SafetyError if the TX request is unsafe; return the lines of the safety banner otherwise."""
    s = cfg["safety"]
    att = float(s["declared_attenuation_db"])
    if att < float(s["min_fixed_attenuation_db"]):
        raise SafetyError(
            f"declared fixed attenuation {att:g} dB < required {s['min_fixed_attenuation_db']} dB: "
            "wire the attenuators, then set safety.declared_attenuation_db in bench/config.yaml")
    if tx_gain_db > 0:
        raise SafetyError(f"tx gain {tx_gain_db:g} dB > 0 dB is not a valid Pluto TX hardware gain")
    if tx_gain_db > float(s["tx_gain_max_db"]) and not confirmed_attenuation:
        raise SafetyError(
            f"tx gain {tx_gain_db:g} dB above the bench limit {s['tx_gain_max_db']} dB; "
            "pass --i-have-30db-attenuation only after checking every TX -> RX path")
    worst = worst_case_rx_dbm(cfg)            # even with the gain at its maximum by mistake
    if worst >= float(s["rx_abs_max_dbm"]):
        raise SafetyError(f"worst case at RX {worst:.1f} dBm >= RX absolute maximum {s['rx_abs_max_dbm']} dBm")
    expected = worst_case_rx_dbm(cfg, tx_gain_db)
    return [
        "=" * 72,
        "CONDUCTED BENCH - NO ANTENNA. Every TX -> RX path must hold the declared fixed attenuation.",
        f"TX gain {tx_gain_db:g} dB; declared attenuation {att:g} dB; "
        f"expected RX input <= {expected:.1f} dBm (worst case {worst:.1f} dBm, RX abs. max {s['rx_abs_max_dbm']} dBm).",
        f"Centre frequency {cfg['rf']['center_hz'] / 1e6:.3f} MHz, sample rate {cfg['rf']['sample_rate']} S/s.",
        "Log this session in docs/BENCH_LOG.md.",
        "=" * 72,
    ]


def tx_mode(cfg: dict) -> str:
    """The configured TX safety mode; a missing key means the original attenuated mode."""
    mode = cfg["safety"].get("tx_mode", TX_MODE_ATTENUATED)
    if mode not in (TX_MODE_ATTENUATED, TX_MODE_SOFTWARE_LIMITED):
        raise SafetyError(f"unknown safety.tx_mode {mode!r} (expected {TX_MODE_ATTENUATED!r} "
                          f"or {TX_MODE_SOFTWARE_LIMITED!r})")
    return mode


def check_tx_software_limited(cfg: dict, tx_gain_db: float, transmit: bool, no_attenuator_ack: bool,
                              confirmed_attenuation: bool = False) -> list[str]:
    """Guard for tx_mode: software_limited. Raise SafetyError unless every condition holds; return the banner."""
    s = cfg["safety"]
    if s.get("tx_mode") != TX_MODE_SOFTWARE_LIMITED:
        raise SafetyError("safety.tx_mode is not 'software_limited' in the bench config")
    if s.get("no_antenna") is not True:
        raise SafetyError("safety.no_antenna must be true in the bench config (conducted only, no antenna)")
    if not transmit:
        raise SafetyError("software_limited mode needs the explicit --transmit flag")
    if not no_attenuator_ack:
        raise SafetyError("software_limited mode needs the explicit --no-attenuator-ack flag")
    if confirmed_attenuation:
        raise SafetyError("--i-have-30db-attenuation contradicts tx_mode: software_limited; "
                          "with 30 dB attenuators wired, use tx_mode: attenuated")
    att = s.get("declared_attenuation_db")
    if att is None or float(att) < 0:
        raise SafetyError("safety.declared_attenuation_db must state the attenuation actually wired (>= 0 dB)")
    att = float(att)
    if att >= float(s["min_fixed_attenuation_db"]):
        raise SafetyError(f"declared attenuation {att:g} dB >= {s['min_fixed_attenuation_db']} dB: "
                          "use tx_mode: attenuated (the preferred mode)")
    gain = float(tx_gain_db)
    if not (PLUTO_TX_GAIN_MIN_DB <= gain <= SW_LIMITED_GAIN_CAP_DB):
        raise SafetyError(f"tx gain {gain:g} dB outside the software_limited range "
                          f"[{PLUTO_TX_GAIN_MIN_DB}, {SW_LIMITED_GAIN_CAP_DB:g}] dB (hard cap, not configurable)")
    worst = worst_case_rx_dbm(cfg, SW_LIMITED_GAIN_CAP_DB)     # TX at the cap through the declared attenuation
    if worst >= float(s["rx_abs_max_dbm"]):
        raise SafetyError(f"worst case at RX {worst:.1f} dBm (gain at cap) >= RX absolute maximum "
                          f"{s['rx_abs_max_dbm']} dBm")
    expected = worst_case_rx_dbm(cfg, gain)
    return [
        "=" * 72,
        "CONDUCTED BENCH - NO ANTENNA. TX MODE: SOFTWARE_LIMITED (no 30 dB attenuators).",
        f"TX gain {gain:g} dB (hard cap {SW_LIMITED_GAIN_CAP_DB:g} dB); declared attenuation {att:g} dB; "
        f"expected RX input <= {expected:.1f} dBm (RX abs. max {s['rx_abs_max_dbm']} dBm).",
        "Protection is SOFTWARE ONLY: gain read back before TX, reset to "
        f"{PLUTO_TX_GAIN_MIN_DB} dB on exit. Start the station RX gain low.",
        f"Centre frequency {cfg['rf']['center_hz'] / 1e6:.3f} MHz, sample rate {cfg['rf']['sample_rate']} S/s.",
        "Session appended to out/bench/sessions.jsonl; log it in docs/BENCH_LOG.md.",
        "=" * 72,
    ]


def append_session_log(record: dict, path: str | Path = DEFAULT_SESSION_LOG) -> Path:
    """Append one JSON line (one TX session) to the session log."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return path


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def add_tx_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--tx-gain-db", type=float, default=None, help="Pluto TX hardware gain (default: config)")
    ap.add_argument("--i-have-30db-attenuation", action="store_true",
                    help="allow a TX gain above safety.tx_gain_max_db (attenuators checked by hand)")
    ap.add_argument("--transmit", action="store_true",
                    help="software_limited mode only: explicit request to transmit")
    ap.add_argument("--no-attenuator-ack", action="store_true",
                    help="software_limited mode only: acknowledge there is no 30 dB attenuator in the TX -> RX path")
    ap.add_argument("--session-log", default=str(DEFAULT_SESSION_LOG),
                    help="software_limited mode: JSON-lines session log (default out/bench/sessions.jsonl)")


def guard_from_args(args: argparse.Namespace) -> tuple[dict, float]:
    """Load config, apply the guard of the configured TX mode, print the banner; return (config, tx gain)."""
    cfg = load_config(args.config)
    gain = cfg["safety"]["tx_gain_db"] if args.tx_gain_db is None else args.tx_gain_db
    if tx_mode(cfg) == TX_MODE_SOFTWARE_LIMITED:
        banner = check_tx_software_limited(cfg, float(gain), getattr(args, "transmit", False),
                                           getattr(args, "no_attenuator_ack", False),
                                           args.i_have_30db_attenuation)
    else:
        if getattr(args, "no_attenuator_ack", False):
            raise SafetyError("--no-attenuator-ack given but safety.tx_mode is attenuated: fix the config or the flags")
        banner = check_tx(cfg, float(gain), args.i_have_30db_attenuation)
    for line in banner:
        print(line)
    return cfg, float(gain)
