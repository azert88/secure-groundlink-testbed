"""Transmit an IQ file from a Pluto, CONDUCTED ONLY. The operator runs this; never an assistant or a scheduler.

    python -m bench.tx_play --device satellite --iq out/bench/tx_14932721
    python -m bench.tx_play --device attacker  --iq out/bench/attack_tone --cyclic --seconds 60

Refuses to start unless bench.safety accepts the TX gain and the declared attenuation (bench/config.yaml).

tx_mode: software_limited (no attenuators, decision P2-42) also needs --transmit and --no-attenuator-ack:
    python -m bench.tx_play --device satellite --iq out/bench/tx_14932721 --transmit --no-attenuator-ack
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from bench import iqfile
from bench.pluto import TX_FULL_SCALE, configure_tx, configure_tx_software_limited, open_pluto, tx_off
from bench.safety import (TX_MODE_SOFTWARE_LIMITED, add_tx_arguments, append_session_log, guard_from_args, tx_mode,
                          utc_now)


def _push(sdr, args, raw, block: int, scale: float) -> None:
    if args.cyclic:
        sdr.tx_cyclic_buffer = True
        x = raw[:block].astype(np.float64)
        sdr.tx((x[0::2] + 1j * x[1::2]) * scale)
        time.sleep(args.seconds or 10)
    else:
        sdr.tx_cyclic_buffer = False
        for i in range(0, len(raw), block):
            x = raw[i:i + block].astype(np.float64)
            sdr.tx((x[0::2] + 1j * x[1::2]) * scale)


def run_software_limited(args, cfg: dict, gain: float, raw, block: int, scale: float) -> None:
    """Gain set and read back before any buffer; gain reset and buffer destroyed in finally; one log line."""
    rec = {"utc_start": utc_now(), "mode": TX_MODE_SOFTWARE_LIMITED, "device": args.device,
           "uri": cfg["devices"][args.device], "center_hz": int(cfg["rf"]["center_hz"]),
           "sample_rate": int(cfg["rf"]["sample_rate"]), "tx_gain_db": gain, "tx_gain_readback_db": None,
           "declared_attenuation_db": float(cfg["safety"]["declared_attenuation_db"]),
           "no_antenna": cfg["safety"].get("no_antenna"), "iq": str(args.iq),
           "flags": {"transmit": bool(args.transmit), "no_attenuator_ack": bool(args.no_attenuator_ack),
                     "i_have_30db_attenuation": bool(args.i_have_30db_attenuation), "cyclic": bool(args.cyclic),
                     "seconds": args.seconds},
           "status": "started", "error": None}
    sdr = None
    try:
        sdr = open_pluto(rec["uri"])
        rec["tx_gain_readback_db"] = configure_tx_software_limited(sdr, cfg, gain)
        print(f"TX start {time.strftime('%H:%M:%S')} ({len(raw) // 2 / cfg['rf']['sample_rate']:.0f} s in file), "
              f"gain read back {rec['tx_gain_readback_db']:g} dB")
        _push(sdr, args, raw, block, scale)
        rec["status"] = "completed"
    except KeyboardInterrupt:
        rec["status"], rec["error"] = "interrupted", "KeyboardInterrupt"
        raise
    except BaseException as e:
        rec["status"], rec["error"] = "aborted", f"{type(e).__name__}: {e}"
        raise
    finally:
        try:
            if sdr is not None:
                rec["tx_gain_after_db"] = tx_off(sdr)
        except BaseException as e:
            rec["reset_error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            rec["utc_end"] = utc_now()
            append_session_log(rec, args.session_log)
            print(f"TX stop {time.strftime('%H:%M:%S')} ({rec['status']}); gain reset, buffer destroyed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--device", required=True, choices=["satellite", "attacker"])
    ap.add_argument("--iq", required=True, help="IQ base path (no extension)")
    ap.add_argument("--cyclic", action="store_true", help="repeat the first buffer (short signals: tone, noise)")
    ap.add_argument("--seconds", type=float, default=None, help="with --cyclic: how long to transmit")
    add_tx_arguments(ap)
    args = ap.parse_args()
    cfg, gain = guard_from_args(args)                          # raises SafetyError on an unsafe request
    meta = iqfile.read_meta(args.iq)
    if float(meta["global"]["core:sample_rate"]) != float(cfg["rf"]["sample_rate"]):
        raise SystemExit("IQ sample rate differs from bench/config.yaml")
    file_scale = float(meta["global"].get("bench:full_scale", cfg["rf"]["pluto_full_scale"]))
    raw = iqfile.open_cs16(args.iq)
    if tx_mode(cfg) == TX_MODE_SOFTWARE_LIMITED:
        run_software_limited(args, cfg, gain, raw, int(cfg["rf"]["sample_rate"]) * 2, TX_FULL_SCALE / file_scale)
        return
    sdr = open_pluto(cfg["devices"][args.device])
    configure_tx(sdr, cfg, gain)
    block = int(cfg["rf"]["sample_rate"]) * 2                  # 1 s of interleaved int16
    print(f"TX start {time.strftime('%H:%M:%S')} ({len(raw) // 2 / cfg['rf']['sample_rate']:.0f} s in file)")
    try:
        if args.cyclic:
            sdr.tx_cyclic_buffer = True
            x = raw[:block].astype(np.float64)
            sdr.tx((x[0::2] + 1j * x[1::2]) * (TX_FULL_SCALE / file_scale))
            time.sleep(args.seconds or 10)
        else:
            sdr.tx_cyclic_buffer = False
            for i in range(0, len(raw), block):
                x = raw[i:i + block].astype(np.float64)
                sdr.tx((x[0::2] + 1j * x[1::2]) * (TX_FULL_SCALE / file_scale))
    finally:
        sdr.tx_destroy_buffer()
        print(f"TX stop {time.strftime('%H:%M:%S')}")


if __name__ == "__main__":
    main()
