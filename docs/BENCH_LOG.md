# Bench log (conducted hardware sessions)

One entry per session, written by the operator **before** the first transmission. No entry = no transmission.
Safety: no antenna; at least 30 dB of fixed attenuation in every TX -> RX path (Pluto RX abs. max +2.5 dBm, TX max about +7 dBm); unused ports terminated with 50 ohm.

## Template

```text
Session:        S-0xx
Date (UTC):     2026-11-__T__:__Z     Operator: ____
Purpose:        loop-back / mode A pass / mode B link / attack <kind> / fingerprint day N / RSSI-loss
Devices:        Pluto #1 (satellite) serial ____ fw ____ on RPi #1 (model ____, RAM ____)
                Pluto #2 (attacker)  serial ____ fw ____ on Kali VM
                Pluto #3 (station)   serial ____ fw ____ on RPi #2 (model ____, RAM ____)
Wiring:         Pluto#1 TX -[__ dB]-+                                    (attenuator values and models)
                Pluto#2 TX -[__ dB]-+-[combiner ____]-[__ dB]- Pluto#3 RX
                unused ports: 50 ohm loads on ____
Declared att.:  __ dB (bench/config.yaml safety.declared_attenuation_db)  -> worst case at RX: __ dBm
Frequency:      433.920 MHz, sample rate 528000 S/s
TX gains:       satellite __ dB, attacker __ dB      RX gain: __ dB
Measured:       pilot SNR __ dB, CFO __ Hz, IQ power __ dBFS (bench_features.csv)
Files:          out/bench/<...>  (IQ base names, obs ids 9xxxxxxxx)
Room temp.:     __ C, warm-up time __ min (fingerprint sessions)
Notes / incidents:
```

## Machines

### Station Raspberry Pi (RPi #2), recorded 2026-12-01

```text
Board:          Raspberry Pi 4 Model B Rev 1.5, 1843 MiB RAM
OS:             Debian 13 (trixie) aarch64, kernel 6.18.60+rpt-rpi-v8
Repo:           phase2 @ cd2e291
Python:         3.13.5
libiio:         0.26 (pylibiio 0.25)
GNU Radio:      3.10.12.0
gr-satellites:  5.5.0
Pluto:          none connected yet
```

- gr-satellites 5.5.0 differs from the Phase 1 pin 5.9.0. Decision: keep 5.5.0 for now; on the first bench pass (mode A, FUNCUBE-1) compare the decoded frames with the source frames; build 5.9.0 from source only if decoding differs.

## Embedded measurements

Station Raspberry Pi (above), 2026-12-01, `/usr/bin/time -v`, one run each; times include Python start-up and model loading.

| Command | Input | Wall time | Max RSS | Result |
|---|---|---|---|---|
| `detect/run.py` | `data/sample/14932721` (FUNCUBE-1) | 35.11 s | 605652 kB | verdict accept (same as PC) |
| `detect/run.py` | `data/sample/15080917` (TECHSAT 1B) | 40.45 s | 631368 kB | verdict accept (same as PC) |
| `bench/demo_link.py --sim` | 7 scenarios | 28.6 s (PC 6.7 s) | – | all 7 as expected |

The demo_link difference comes from the PHY simulation, not from the envelope check.

### 2026-12-10 - Security overhead on Raspberry Pi 4 (pia and pib, Python 3.13.5, no RF)

Values reported by the operator. Per-frame timings for a 256-byte FUNCUBE-1 frame (`data/sample/14932721`), 5000 frames after 200 warm-up frames, median / p95 in microseconds. No transmission, no Pluto opened. Decision P2-50.

| Measure | pia (station) | pib (satellite) |
|---|---|---|
| Seal (HMAC + counter + timestamp + chain) | 22.7 / 28.2 us | 22.85 / 28.63 us |
| Verify (`trust/envelope.Verifier.verify`) | 26.31 / 26.78 us | 26.33 / 26.80 us |
| Full reception (`bench/link_signed.Receiver.receive`) | 33.41 / 34.15 us | 32.96 / 33.56 us |
| HKDF session key (once per pass) | 69.6 us | 70.4 us |
| ru_maxrss (whole process, numpy included) | 96984 kB | 97104 kB |

- Envelope: +102 bytes per frame = +36.6 % airtime on the bench 2-FSK link.
- Share of seal + verify (medians) in the airtime of one frame (0.3175 s): 0.0154 % (pia), 0.0155 % (pib).
- Script: `bench/overhead_pf.py`, copied unchanged from `out/bench/overhead_pf.py` (the inline procedure with tracemalloc removed, because it inflated seal and verify 2-3 times).
- Results (git-ignored): `out/bench/overhead_pf_medayouba.json` (pia), `out/bench/overhead_pf_medayoubb.json` (pib), and the averages-only reference of `trust/envelope.py bench` in `out/bench/envelope_bench_medayouba.json` and `out/bench/envelope_bench_medayoubb.json`.
- pib needed `python3-scipy` installed with apt. `/usr/bin/time` is absent on pib: no `time -v` Max RSS for pib, only ru_maxrss from the script.

## Sessions

### 2026-12-10 - Signed link over the network (pib -> PC -> pia), no radio

Trust-layer test only: the mode B envelope (per-frame HMAC, counter, hash chain, timestamp, per-pass HKDF key, epoch anti-rollback, resync gap policy) carried by UDP datagrams instead of the 2-FSK radio PHY. **No transmission, no Pluto opened**: this does not test the radio link (CFO, noise, PHY CRC, jamming). Decision P2-51.

- Path: pib (satellite, sender) -> PC 192.168.32.41 (relay and attacker, UDP 5600) -> pia (station, receiver, UDP 5601).
- Code: inline procedure B (written 2026-12-10, run by the operator), now `bench/link_net.py` (same logic, addresses / ports / key as options).
- Key: dedicated HMAC master key `keys/private/link_bench.key` (32 bytes, git-ignored), created on pib and copied to pia by the operator; not the repository's signing key.
- Frames: 16 frames of the sample pass 14932721 (`data/sample/14932721/frames.csv` on pib), one per second.
- Epochs: one new pass per pib run, epochs 0 to 4; pia's epoch state persistent across the 5 passes.

| Pass (relay log, local time) | Relay scenario | Epoch(s) seen by pia | Received / accepted | Missing | Rejected | Expected |
|---|---|---|---|---|---|---|
| 16:48:21 | none | 0 | 16 / 16 | 0 | - | yes |
| 16:50:32 | replay (frames 4, 5, 6 re-sent after frame 9) | 1 | 19 / 16 | 0 | replay 3 | yes |
| 16:51:28 | modify (one copy of frame 8 with a body byte changed, tag kept) | 2 | 17 / 16 | 0 | bad_tag 1 | yes |
| 16:52:13 | drop (frames 6 and 7 not forwarded) | 3 | 14 / 14 | 2 | - | yes |
| 16:53:06 | oldpass (live pass, then the previous pass replayed) | 4 live, 3 replayed | 32 / 16 | 0 | rollback 16 | yes |

- pia `Receiver.receive` time per envelope in this loop, median per pass: 268.4-272.8 us (oldpass 1014.7 us: each replayed envelope of the older session goes through key derivation and the epoch check). The offline benchmark of the same call gave 33.41 us (entry above); the difference is not explained by these measurements [cause not measured].
- Clocks: pia minus PC, median -0.9 s (pia timestamps at 1 s resolution).
- Logs (git-ignored): `out/bench_link/pia_rx.jsonl`, `pia_rx.log`, `pib_send.log`, `pc_relay_<scenario>_<local time>.jsonl`, `pc_pass_last.bin`. Demo session converted from them: `demo/sessions/link_net_2026-12-10T154843Z.json` (`python -m demo.record_link_net --log-dir out/bench_link`).
- Limit: trust level only. UDP on a LAN replaces the radio; losses, CFO and jamming of the real link are not exercised.

### 2026-12-10 - Clean pass through a phone's Wi-Fi hotspot (pib -> PC -> pia), no radio

Rehearsal of the demo-day network (`docs/DEMO_DAY_NETWORK.md`): the same signed link, now with `bench/link_net.py` (send on pib, relay `--scenario none` on the PC, recv on pia), all three machines on the phone's hotspot instead of the bench LAN. No transmission, no Pluto opened. Decision P2-51.

- Result on pia, verified on `pia_rx.jsonl`: 16 envelopes, 16 accepted (all `ok`), 0 missing, 0 rejected, epoch 5, counters 0 to 15 in order, received 16:33:36Z-16:33:51Z from the relay at 172.21.241.193 (hotspot address); pass summary {received 16, accepted 16, missing 0, rejected {}}.
- Checked from the PC logs: the relay received 16 envelopes from pib and forwarded all 16 (`pc_relay_none_20261210T173328257.jsonl`, 17:33 local); `pc_pass_last.bin` holds 16 envelopes, counters 0 to 15, all of **epoch 5** (the pass after epochs 0 to 4 of the LAN test above, state kept on both Pis).
- Logs (git-ignored): `out/bench_link_hotspot/` (`pia_rx.jsonl` copied from pia, `pc_relay_none_20261210T173328257.jsonl`, `pc_pass_last.bin`). The send command writes no log in this folder, so there is no pib log.
- Limit: one clean pass only (no attack scenario through the hotspot); trust layer only, no radio.
