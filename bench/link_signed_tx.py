"""Milestone 2: the signed link over the real radio path. Seal one pass into a TX file, verify a station capture.

    python -m bench.link_signed_tx seal   --key <32-byte key> --state-dir <dir> --out out/bench/tx_signed     # pib
    python -m bench.link_signed_tx verify --key <same key>    --state-dir <dir> --iq  out/bench/rx_signed     # pia

No Pluto is opened here: bench/tx_play.py transmits (operator's conditions, CLAUDE.md rule 1), bench/rx_capture.py
records. Trust layer = bench/link_signed.py unchanged (per-frame HMAC envelope, per-pass key, anti-rollback epoch).
What differs from `link_signed --write-tx-iq` is only the IQ file, shaped as measured in milestone 1 (P2-63, P2-64):
  - 1 s of idle before the first burst;
  - amplitude 0.2 of full scale (received at about -54 dBFS with TX -60 dB / RX 30 dB);
  - a whole number of 1 s tx_play blocks, with at least MIN_TAIL_S of silence after the last burst, because tx_play
    destroys the TX buffer while about 3 s are still queued.
The key is read locally, never created, printed or written to any output. Sealing uses up one epoch: a file can be
accepted once only, so every new transmission needs a new `seal`. Both sides refuse to start without an epoch state
(--init-state: first run with a new key only).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from bench import dsp, iqfile
from bench import link_phy as PHY
from bench.link_net import load_key
from bench.link_signed import DEFAULT_OBS, NORAD, Receiver, Sender, fmt_row, load_frames, parse, receive_iq, summary
from bench.phy_test import AMPLITUDE, CENTER_HZ, FULL_SCALE, LEAD_S
from trust.session_keys import EpochState, epoch_of

GAP_S = 0.1
DURATION_S = 12
MIN_TAIL_S = 4.0


def state_file(state_dir: Path, side: str, init: bool) -> EpochState:
    p = Path(state_dir) / f"{side}_epoch.json"
    if not p.exists() and not init:
        raise SystemExit(f"{p}: no epoch state. --init-state is for the first run with a new key only")
    p.parent.mkdir(parents=True, exist_ok=True)
    return EpochState(p)


def build_iq(envs: list[bytes], fs: int = PHY.FS, duration_s: int = DURATION_S) -> tuple[np.ndarray, float]:
    """(IQ of exactly duration_s, end of the last burst in s)."""
    end_s = LEAD_S + sum(8 * (len(e) + PHY.PHY_OVERHEAD) / PHY.BIT_RATE + GAP_S for e in envs) - GAP_S
    if end_s + MIN_TAIL_S > duration_s:
        raise ValueError(f"bursts end at {end_s:.2f} s: less than {MIN_TAIL_S} s of silence in a {duration_s} s file")
    iq = PHY.modulate(envs, fs, amplitude=AMPLITUDE, gap_s=GAP_S, lead_s=LEAD_S)
    return np.concatenate([iq, np.zeros(max(0, duration_s * fs - len(iq)), np.complex64)])[:duration_s * fs], end_s


def seal(key: bytes, state: EpochState, frames: list[tuple[int, bytes]], out: Path, obs: int = DEFAULT_OBS) -> dict:
    data, _ = iqfile.paths(out)
    if data.exists():
        raise SystemExit(f"{data} exists: choose a new name")
    build_iq([bytes(len(f) + 102) for _, f in frames])                 # length check before an epoch is used up
    envs = Sender(key, state, NORAD).seal_pass(frames)
    iq, end_s = build_iq(envs)
    data.parent.mkdir(parents=True, exist_ok=True)
    dsp.to_cs16(iq, FULL_SCALE).tofile(data)
    epoch = epoch_of(parse(envs[0])[1])
    doc = {"iq": str(out), "obs_id": obs, "epoch": epoch, "frames": len(envs), "samples": len(iq),
           "duration_s": len(iq) / PHY.FS, "bursts_end_s": round(end_s, 4), "amplitude": AMPLITUDE, "gap_s": GAP_S,
           "burst_s": 8 * (len(envs[0]) + PHY.PHY_OVERHEAD) / PHY.BIT_RATE,
           "data_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
           "payloads_hex": [e.hex() for e in envs]}                    # envelopes as sent on the link, no key
    iqfile.write_meta(out, PHY.FS, CENTER_HZ, description="milestone 2: signed link, sealed frames (2-FSK)",
                      extra={"full_scale": FULL_SCALE, "link_if_hz": PHY.IF_HZ, "obs_id": obs, "session_epoch": epoch,
                             "duration_s": doc["duration_s"], "amplitude": AMPLITUDE})
    Path(f"{out}.truth.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return doc


def verify(key: bytes, state: EpochState, iq_base: Path, truth: Path | None = None) -> dict:
    g = iqfile.read_meta(iq_base)["global"]
    if float(g["core:sample_rate"]) != PHY.FS:
        raise SystemExit("unexpected sample rate")
    raw, full = iqfile.open_cs16(iq_base), float(g.get("bench:full_scale", 2048))
    det = PHY.demodulate_blocks(lambda a, b: dsp.from_cs16(raw[2 * a:2 * b], full).astype(np.complex64), len(raw) // 2)
    rows = receive_iq(Receiver(key, state, NORAD), det)
    out = {"iq": str(iq_base), "bursts": len(det), "crc_ok": sum(bool(d[2]) for d in det), **summary(rows), "rows": rows}
    if truth:
        sent = [bytes.fromhex(h) for h in json.loads(Path(truth).read_text(encoding="utf-8"))["payloads_hex"]]
        got = [d[1] for d in det if d[2]]
        out |= {"sent": len(sent), "identical_to_sent": sum(s in got for s in sent), "same_order": got == sent}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s, v = sub.add_parser("seal"), sub.add_parser("verify")
    for p in (s, v):
        p.add_argument("--key", type=Path, required=True)
        p.add_argument("--state-dir", type=Path, required=True)
        p.add_argument("--init-state", action="store_true", help="first run with a new key only")
    s.add_argument("--out", type=Path, required=True)
    v.add_argument("--iq", type=Path, required=True)
    v.add_argument("--truth", type=Path, default=None)
    v.add_argument("--json", type=Path, default=None)
    a = ap.parse_args(argv)
    key = load_key(a.key)
    if a.cmd == "seal":
        doc = seal(key, state_file(a.state_dir, "sender", a.init_state), load_frames(), a.out)
        print(json.dumps({k: x for k, x in doc.items() if k != "payloads_hex"}, indent=1))
        return 0
    rep = verify(key, state_file(a.state_dir, "receiver", a.init_state), a.iq, a.truth)
    for r in rep["rows"]:
        print(fmt_row(r))
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: x for k, x in rep.items() if k != "rows"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
