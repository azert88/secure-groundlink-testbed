"""Milestone 1 radio test of the mode B PHY (bench/link_phy.py), UNSIGNED bursts: make the TX file, analyse a capture.

    python -m bench.phy_test make                                   # writes out/bench/tx_phy_test_12s.* + truth JSON
    python -m bench.phy_test analyze --iq out/bench/rx_phy_test     # CRC / byte-by-byte check against the truth

No Pluto is opened here. `make` writes a SigMF IQ file (ci16_le, 528 kS/s, bench:full_scale 16384) that
bench/tx_play.py transmits; `analyze` demodulates a station capture (bench/rx_capture.py) with link_phy.demodulate_blocks.

Payload i (64 bytes): b"GLP1" | i (u16 BE) | ~i (u16 BE) | 56 fixed bytes (37 k + 11) mod 256, k = 0..55.
Amplitude 0.2 of full scale (constant envelope, -14 dBFS digital) ~ the RMS of the mode A files sent on 2026-12-09
(-14.3 dBFS), so the received level stays near the one measured then at the same TX gain.

File length: exactly DURATION_S = 12 s = 12 whole blocks of 1 s. bench/tx_play pushes 1 s blocks (sample_rate
samples); attempt 1 (7.96 s file, 2026-12-11) ended with a shorter block that pyadi-iio refused, and the buffer was
destroyed with ~3 s still queued (8 of 16 bursts on air). The 16 bursts end at 7.96 s, then silence up to 12 s,
so data still queued when tx_play destroys the buffer after its last push is only silence.

Levels (dBFS re bench:full_scale of the capture, 2048 for the Pluto RX):
  wideband   = mean |x|^2 over the whole 528 kS/s band (includes LO leakage and DC);
  link band  = mean |y|^2 after link_phy's mix-down by IF_HZ and 34 kHz low-pass (the band the demodulator sees);
  burst      = link-band power over each decoded burst; floor = link-band power far from any burst.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from bench import dsp, iqfile
from bench import link_phy as PHY

N_BURSTS = 16
PAYLOAD_LEN = 64
AMPLITUDE = 0.2
GAP_S = 0.3                 # idle between bursts (>= 20 ms required)
LEAD_S = 1.0                # idle before the first and after the last burst (lets TX start-up transients pass)
DURATION_S = 12             # whole file, an integer number of 1 s tx_play blocks; silence after the bursts
FULL_SCALE = 16384.0
CENTER_HZ = 433920000
DEFAULT_TX = Path("out/bench/tx_phy_test_12s")                  # attempt 1 file (7.96 s) kept as tx_phy_test
DEFAULT_TRUTH = Path("out/bench/tx_phy_test_12s.truth.json")
WINDOW_S = 0.05


def payload(i: int) -> bytes:
    fixed = bytes((37 * k + 11) % 256 for k in range(PAYLOAD_LEN - 8))
    return b"GLP1" + i.to_bytes(2, "big") + ((~i) & 0xFFFF).to_bytes(2, "big") + fixed


def make(out: Path = DEFAULT_TX, truth: Path = DEFAULT_TRUTH, fs: int = PHY.FS, duration_s: int = DURATION_S) -> dict:
    payloads = [payload(i) for i in range(N_BURSTS)]
    iq = PHY.modulate(payloads, fs, amplitude=AMPLITUDE, gap_s=GAP_S, lead_s=LEAD_S)
    bursts_end_s = len(iq) / fs
    n_total = int(duration_s) * fs
    if len(iq) > n_total:
        raise ValueError(f"bursts need {bursts_end_s:.3f} s > file length {duration_s} s")
    iq = np.concatenate([iq, np.zeros(n_total - len(iq), np.complex64)])
    data, _ = iqfile.paths(out)
    data.parent.mkdir(parents=True, exist_ok=True)
    dsp.to_cs16(iq, FULL_SCALE).tofile(data)
    seconds = len(iq) / fs
    burst_s = 8 * (PAYLOAD_LEN + PHY.PHY_OVERHEAD) / PHY.BIT_RATE
    iqfile.write_meta(out, fs, CENTER_HZ, description="milestone 1: unsigned 2-FSK test bursts (bench/phy_test.py)",
                      extra={"full_scale": FULL_SCALE, "link_if_hz": PHY.IF_HZ, "amplitude": AMPLITUDE,
                             "bursts": N_BURSTS, "gap_s": GAP_S, "lead_s": LEAD_S, "duration_s": round(seconds, 4),
                             "bursts_end_s": round(bursts_end_s, 4)})
    doc = {"iq": str(out), "sample_rate": fs, "center_hz": CENTER_HZ, "if_hz": PHY.IF_HZ, "bit_rate": PHY.BIT_RATE,
           "amplitude": AMPLITUDE, "full_scale": FULL_SCALE, "gap_s": GAP_S, "lead_s": LEAD_S,
           "burst_s": round(burst_s, 6), "duration_s": round(seconds, 4), "bursts_end_s": round(bursts_end_s, 4),
           "samples": len(iq),
           "data_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
           "payloads_hex": [p.hex() for p in payloads]}
    truth.parent.mkdir(parents=True, exist_ok=True)
    truth.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return doc


def _db(p: float) -> float:
    return float(10 * np.log10(max(p, 1e-20)))


def analyze(iq_base: Path, truth_path: Path | None) -> dict:
    meta = iqfile.read_meta(iq_base)
    g = meta["global"]
    fs = int(round(float(g["core:sample_rate"])))
    full = float(g.get("bench:full_scale", 2048))
    raw = iqfile.open_cs16(iq_base)
    n = len(raw) // 2
    x = dsp.from_cs16(raw, full).astype(np.complex64)                  # 1 = full scale
    peak_int = int(np.abs(np.asarray(raw, np.int32)).max()) if n else 0
    clipped = int(np.count_nonzero(np.abs(np.asarray(raw, np.int32)) >= full)) if n else 0
    win = int(WINDOW_S * fs)
    pw = np.abs(x[: n // win * win]) ** 2
    wins = pw.reshape(-1, win).mean(1) if len(pw) else np.zeros(1)
    det = PHY.demodulate(x, fs, return_cfo=True)
    y = PHY._baseband(x, fs, PHY.IF_HZ)                                 # link band, decimated by PHY.DECIM
    py = np.abs(y) ** 2
    busy = np.zeros(len(y), bool)
    burst_len = None
    if truth_path:
        truth = json.loads(Path(truth_path).read_text(encoding="utf-8"))
        burst_len = int(round(truth["burst_s"] * fs / PHY.DECIM))
    sent = [bytes.fromhex(h) for h in truth["payloads_hex"]] if truth_path else []
    rows = []
    for idx, pl, ok, cfo in det:
        k = max(0, (idx + 63) // PHY.DECIM - 8 * len(PHY.PREAMBLE) * (PHY.sps(fs) // PHY.DECIM))   # preamble start
        own = 8 * (len(pl) + PHY.PHY_OVERHEAD) * PHY.sps(fs) // PHY.DECIM
        L = own if ok else (burst_len or own)                          # bursts may differ in length (signed frames)
        busy[max(0, k - 200):min(len(y), k + L + 200)] = True
        lvl = _db(float(py[k:k + L].mean())) if L > 0 and k < len(y) else None
        match = None
        if ok and sent:
            match = next((j for j, s in enumerate(sent) if s == pl), None)
        rows.append({"t_s": round(idx / fs, 4), "crc_ok": ok, "len": len(pl), "seq": int.from_bytes(pl[4:6], "big")
                     if len(pl) >= 6 else None, "matches_truth_index": match, "cfo_hz": round(cfo, 1),
                     "level_dbfs": None if lvl is None else round(lvl, 2), "payload_hex": pl.hex()})
    # bytes check: every sent payload must be decoded with a valid CRC and be byte-identical
    identical = sorted({r["matches_truth_index"] for r in rows if r["matches_truth_index"] is not None})
    diffs = []
    for j, s in enumerate(sent):
        if j in identical:
            continue
        cand = [bytes.fromhex(r["payload_hex"]) for r in rows if r["seq"] == j]
        diffs.append({"truth_index": j, "decoded": len(cand),
                      "byte_errors": [sum(a != b for a, b in zip(c, s)) + abs(len(c) - len(s)) for c in cand]})
    idle = py[~busy] if (~busy).any() else py
    out = {"iq": str(iq_base), "samples": n, "seconds": round(n / fs, 3), "full_scale": full,
           "rx_gain_db": g.get("bench:rx_gain_db"), "capture_utc": meta["captures"][0].get("core:datetime"),
           "peak_int16": peak_int, "clipped_samples": clipped,
           "wideband_median_dbfs": round(_db(float(np.median(wins))), 2),
           "wideband_max_50ms_dbfs": round(_db(float(wins.max())), 2),
           "linkband_floor_dbfs": round(_db(float(np.median(idle))), 2),
           "bursts_detected": len(rows), "bursts_crc_ok": sum(r["crc_ok"] for r in rows),
           "bursts": rows}
    if truth_path:
        out.update({"truth": str(truth_path), "sent": len(sent), "identical_to_truth": len(identical),
                    "identical_indices": identical, "missing_or_wrong": diffs,
                    "extra_crc_ok_not_in_truth": sum(1 for r in rows if r["crc_ok"] and r["matches_truth_index"] is None)})
        lv = [r["level_dbfs"] for r in rows if r["crc_ok"] and r["level_dbfs"] is not None]
        cf = [r["cfo_hz"] for r in rows if r["crc_ok"]]
        if lv:
            out["burst_level_dbfs"] = {"min": min(lv), "median": round(float(np.median(lv)), 2), "max": max(lv)}
        if cf:
            out["cfo_hz"] = {"min": min(cf), "median": round(float(np.median(cf)), 1), "max": max(cf)}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--out", type=Path, default=DEFAULT_TX)
    m.add_argument("--truth", type=Path, default=DEFAULT_TRUTH)
    a = sub.add_parser("analyze")
    a.add_argument("--iq", type=Path, required=True)
    a.add_argument("--truth", type=Path, default=None, help="omit for a control (noise-only) capture")
    a.add_argument("--json", type=Path, default=None, help="write the full report here")
    args = ap.parse_args(argv)
    if args.cmd == "make":
        doc = make(args.out, args.truth)
        print(json.dumps({k: v for k, v in doc.items() if k != "payloads_hex"}, indent=1))
        return 0
    rep = analyze(args.iq, args.truth)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "bursts"}, indent=1))
    for r in rep["bursts"]:
        print(f"t={r['t_s']:8.3f}s crc_ok={r['crc_ok']!s:5} seq={r['seq']} truth={r['matches_truth_index']} "
              f"cfo={r['cfo_hz']:8.1f} Hz level={r['level_dbfs']} dBFS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
