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

### 2026-12-11 - Milestone 1: real radio link, unsigned 2-FSK test bursts (pib -> SMA cable -> pia)

First over-the-cable test of the mode B PHY (`bench/link_phy.py`) with **unsigned** bursts (no envelope, no HMAC). Goal: 16 known payloads transmitted once, decoded on the station with a valid CRC and compared byte by byte with a truth file.

- Operator: med Ayoub ayadi (present at the bench for every transmission)
- TX mode: `software_limited` (bench/safety.py hard cap -40 dB, not configurable); config - Authorization: the operator edited rule 1 of CLAUDE.md on 2026-12-11 to allow software_limited transmission under conditions (journal entry, written operator confirmation, at most 20 s per transmission). Not yet committed at the time of this entry.
`~/gl_final/out/bench/config_sl.yaml` (copy of `~/gl/out/bench/config_sl.yaml`, sha256 f2a05b27...51df3): `tx_mode: software_limited`, `no_antenna: true`, `declared_attenuation_db: 0`.
- RF: 433.92 MHz, 528 kS/s, RF bandwidth 400 kHz; link IF +132 kHz, 2-FSK 9600 bit/s, deviation +-4800 Hz.
- TX gain: **-60 dB** (pib, device `satellite`), one transmission, not cyclic. RX gain: **30 dB** manual (pia, device `station`).
- Wiring (as is): pib Pluto TX -> **direct SMA cable** -> pia Pluto RX. **No attenuator. Unused ports open (no load). No antenna on any port.** Pis powered from the PC USB ports.
- Plutos: pib (satellite, TX) serial `1044730a1997000910003200b4807bee09`; pia (station, RX) serial `104473b04a0600060a001b00041b8453e9` (`iio_info -s`, 2026-12-11 12:00 UTC).
- `vcgencmd get_throttled`: pia 0x0, pib 0x0 (12:00 UTC).
- Code: `~/gl_final` on both Pis, commit 962ff03 (archive; `bench/*.py`, `bench/config.yaml` identical to the 962ff03 blobs, checked by sha256); interpreter `~/gl/.venv/bin/python` (Python 3.13.5, pyadi-iio 0.0.21).
- Expected RX level: about -54 dBFS wideband, from the 2026-12-09 captures at the same TX / RX gains (`out/bench/rx_g60`: median -53.7 dBFS per 50 ms window, noise floor ~-77 dBFS in `rx_ctrl`); the test file has the same RMS as the mode A files sent then (-14 dBFS digital, amplitude 0.2).
- Known start-up transient: the 2026-12-09 captures at -60 and -70 dB contain one ~50 ms window reaching ADC full scale (int16 2048, -4.8 / -2.8 dBFS over 50 ms) [cause not measured].
- Nominal power at the RX input: about -53 dBm at -60 dB (7 dBm max TX output + gain, 0 dB attenuation); -33 dBm at the -40 dB cap.
- **Worst case if the software cap failed** (TX at 0 dB): **+7 dBm at the RX input, above the +2.5 dBm absolute maximum of the Pluto RX. Protection is software only** (gain set and read back before any buffer, reset to -89.75 dB on exit).
- Duration: signal 8.0 s per transmission (<= 15 s; CLAUDE.md limit 20 s); station capture 30 s started before TX; one control capture of 10 s with no TX.
- Test file: 16 bursts x 64-byte payload (`GLP1` | seq u16 | ~seq u16 | 56 fixed bytes), 72.5 ms per burst, 0.3 s gaps, 1 s idle lead and tail.

Files:
- TX: `out/bench/tx_phy_test.sigmf-data` / `.sigmf-meta`, truth `out/bench/tx_phy_test.truth.json` (made by `python -m bench.phy_test make`).
- RX: `out/bench/rx_phy_ctrl` (control, no TX), `out/bench/rx_phy_test` (with TX), reports `out/bench/rx_phy_ctrl.report.json`, `out/bench/rx_phy_test.report.json`.
- TX session line: `~/gl_final/out/bench/sessions.jsonl` on pib (copied to the PC).

Result: ____ (to be filled after the run: bursts decoded with valid CRC / 16, byte-identical / 16, burst level, floor, CFO).
Attempt 1 (12:24 UTC, pib -> SMA cable -> pia, no antenna, software_limited, -60 dB, one emission): 8 of 16 bursts were emitted (process ran about 5 s); the 8 emitted bursts (seq 0-7) were all decoded with a valid CRC and are byte-identical to the truth file, with no extra frame; seq 8 was cut mid-burst (CRC invalid) and seq 9-15 were never emitted, so this is a partial result, not 16/16. Cause: the 7.96 s file ended with a block shorter than 1 s, which pyadi-iio refused, and the buffer was destroyed with about 3 s still pending. Measured on pia (30 s capture): in-band burst level -54.3 dBFS, CFO +1052 to +1054 Hz (median +1053.2 Hz), wideband median -67.6 dBFS, noise floor -79.0 dBFS in the control capture without transmission; a start-up transient of about 50 ms clipped (2827 complex samples, up to +1.6 dBFS) before the first burst, as on 2026-12-09; the stop rule (-10 dBFS) was not reached by the bursts or the wideband median; gain read back -60 dB, then -89.75 dB after the stop. Attempt 2 (planned): file tx_phy_test_12s (12.000 s, 12 whole 1 s blocks, 16 bursts in the first 7.96 s then silence, sha256 544cdcf0...e837f026ab), same wiring, -60 dB, one emission of 12 s (limit 20 s), pia capture of 30 s started before the emission, operator med ayoub ayadi. Result of attempt 2 (12:49 UTC, one emission, status completed, process 9.9 s): 16 of 16 bursts decoded on pia with a valid CRC, 16 of 16 byte-identical to the truth file, no extra frame. Gain read back -60 dB, then -89.75 dB after the stop. In-band burst level -53.8 dBFS (-53.84 to -53.80), CFO +1161.2 to +1162.2 Hz (median +1161.7 Hz), wideband median -67.3 dBFS, in-band floor outside the bursts -78.7 dBFS. Start-up transient before the first burst: 5380 clipped complex samples between 3.51 and 3.96 s of the capture, up to +1.9 dBFS over 10 ms [cause not measured]. Stop rule (-10 dBFS) not reached by the bursts or the wideband median. Unsigned test bursts only: the signed link over radio is not tested here. Source: out/bench/rx_phy_test_12s.report.json; capture sha256 52b5ae0f...6b0bdb.

### 2026-12-11 - Milestone 2: signed link over the real radio path (pib -> SMA cable -> pia)

First transmission of sealed frames over the cable. Goal: the 16 frames of pass 14932721, each in the per-frame HMAC envelope, sent once by pib, received by pia and accepted by the receiver (tag, counter, hash chain, epoch).

- Operator: med ayoub ayadi (present at the bench)
- TX mode: `software_limited` (hard cap -40 dB), config `~/gl_final/out/bench/config_sl.yaml`: `no_antenna: true`, `declared_attenuation_db: 0`.
- RF: 433.92 MHz, 528 kS/s, link IF +132 kHz, 2-FSK 9600 bit/s. TX gain **-60 dB** (pib), RX gain **30 dB** (pia). One emission, not cyclic, 12 s file (limit 20 s).
- Wiring: pib Pluto TX -> direct SMA cable -> pia Pluto RX. No attenuator, unused ports open, no antenna on any port.
- Plutos: pib `1044730a1997000910003200b4807bee09`, pia `104473b04a0600060a001b00041b8453e9`.
- Worst case if the software cap failed: +7 dBm at the RX input, above the +2.5 dBm absolute maximum. Protection is software only.
- Expected level: about -54 dBFS in the link band (milestone 1 attempt 2: -53.8 dBFS, same gains and amplitude).
- File: `out/bench/tx_signed_1` (sha256 86a8d241...3f0d3), session epoch 13, 16 envelopes, bursts from 1.0 to 7.37 s, then silence up to 12 s (decision P2-65).
- Key: `link_bench.key` (dedicated bench key), read locally on each Pi. Anti-rollback state: `~/gl_final/out/bench_link_radio/state`, last epoch accepted by pia 12.
- Station capture: 30 s, `out/bench/rx_signed_1`, started before the emission.

Result (13:15 UTC, one emission, status completed, process 9.9 s; gain read back -60 dB, then -89.75 dB after the stop):

- Envelopes verified on pia from the radio capture: **16 of 16 accepted** (epoch 13, counters 0 to 15 in order), 0 missing, 0 rejected; PHY CRC 16 of 16; all byte-identical to the envelopes sent by pib. Receiver epoch state 12 -> 13.
- The same capture presented a second time (offline, no second emission): 16 of 16 rejected as `rollback`.
- In-band burst level -54.3 dBFS (-54.31 to -54.27), CFO +1172.2 to +1173.6 Hz (median +1173.0 Hz), in-band floor -79.0 dBFS, wideband median -67.6 dBFS. Start-up transient before the first burst: 3119 clipped complex samples between 3.19 and 3.65 s of the capture [cause not measured]. Stop rule (-10 dBFS) not reached by the bursts or the wideband median.
- Limits: one clean pass, clean cable, no attack sent over the radio; sealing before the emission and verification after the capture (not in real time); envelopes carry the recorded frame times, so the freshness check (`max_age_s`) was not used.
- Files (git-ignored): `out/bench/rx_signed_1` (sha256 5f1e9dd7...cbb28), `rx_signed_1.verify.json`, `rx_signed_1.replay.json`, `rx_signed_1.report.json`.

### 2026-12-11 - Signed link over the network with the Phase 2 protections (pib -> PC -> pia), no radio

Entry written afterwards from the log files, not during the session. No transmission, no Pluto opened.

- Code: `~/gl_final` (commit 962ff03) on both Pis: freshness window 300 s, end-of-pass marker, in-memory epoch. No source signature (`unsigned`).
- Frames: 16 frames of pass 14932721, one per second. Passes listed in the order of `pia_rx.jsonl`; relay logs 12:43 to 12:51 local.

| Epoch | Relay scenario | Received / accepted | Missing | Rejected | Pass complete | Expected |
|---|---|---|---|---|---|---|
| 1 | none (third attempt) | 16 / 16 | 0 | - | yes | yes |
| 2 | replay | 19 / 16 | 0 | replay 3 | yes | yes |
| 3 | modify | 17 / 16 | 0 | bad_tag 1 | yes | yes |
| 4 | drop (counters 6 and 7) | 13 / 13 | 3 | - | no | **no: one frame more than the attack removed** |
| 5 | oldpass | 30 / 15 | 0 | rollback 15 | no | **no: one live frame lost, reported by the end marker only** |
| 6 | drop, repeated | 14 / 14 | 2 | - | no | yes |
| 7 | oldpass, repeated | 32 / 16 | 0 | rollback 16 | yes | yes |

- First two attempts of `none`: nothing received on pia [cause not established].
- Epoch 4: the relay received 15 envelopes from pib instead of 16, so that frame was lost before the relay [cause not established].
- Receive time per accepted envelope: median 251.7 us over 103 frames.
- Decision log checked on pia the same day: 155 lines, `intact`; a copy with line 20 edited and a copy with line 20 deleted are both reported `ALTERED` at line 20.
- Not tested on the Pis: `stale` (jammed pass sent later), source signature.
- Logs (git-ignored): `out/bench_link_hardening/`. Committed summary: `eval/out/radio_link/network_protected_2026-12-11.json`.

### 2026-12-11 - Signed link over the network, driven from the mission control page (pib -> PC -> pia), no radio

Entry written afterwards from the journals of the page, not during the session. No transmission, no Pluto opened.

- Page: `demo/mission.py` (P2-62) on the PC; `~/gl_net` (network-only copy, no TX program) on both Pis. Freshness window 300 s, no source signature (`unsigned`).
- Frames: 16 frames of pass 14932721, one per second.

| Start (UTC) | Epoch | Scenario | Received / accepted | Missing | Rejected | Pass complete | Expected |
|---|---|---|---|---|---|---|---|
| 14:13 | 13 | none | 16 / 16 | 0 | - | yes | yes |
| 14:20 | 14 | none | 1 / 1 | - | - | no summary | **no: one frame logged, then nothing** |
| 14:24 | 15 | replay | 19 / 16 | 0 | replay 3 | yes | yes |
| 14:25 | 16 | modify | 16 / 16 | 0 | - | yes | **no: the modified copy never reached the station log** |
| 14:26 | 17 | drop (counters 6 and 7) | 14 / 14 | 2 | - | no | yes |
| 14:27 | 18 | oldpass | 32 / 16 | 0 | rollback 16 | yes | yes |
| 14:28 | 19 | oldpass | 32 / 16 | 0 | rollback 16 | yes | yes |

- Epoch 14: pia still ran the receiver of the 14:13 pass, whose ssh connection had dropped at 14:16 [cause of the stop not established].
- Epoch 16: the relay logged the modified copy of counter 8 as sent; pia has no line for it [cause not established]. This pass gives no evidence about forged frames. To repeat.
- Receive time per accepted frame: median 273.1 us over 95 frames; first frame of each pass 5.3 to 13.1 ms.
- Log chain checked after each pass: intact (142 lines at the end).
- Not used: the radio controls of the page (ARM, TRANSMIT).
- Journals (git-ignored): `out/mission/20261211T141115Z.jsonl`, `20261211T141919Z.jsonl`, `20261211T142232Z.jsonl`. Committed summary: `eval/out/radio_link/mission_control_2026-12-11.json`.

### 2026-12-09 - Unsigned recording by radio (pib -> SMA cable -> pia)

Entry written on 2026-12-11 from `out/bench/sessions.jsonl` and the capture files, not during the session.

- 433.92 MHz, TX gain -60 dB for the recordings used (control runs at -89.75 and -70 dB), RX gain 30 dB, SMA cable, no antenna, no fixed attenuator (software cap, P2-42).
- Source of the attack run: 40 s of TECHSAT 1B observation 15080917 with a 2800 Hz tone added (`tx_att`, sent 15:20 UTC).
- Receiver noise floor -77.1 dBFS; received in-band median -55.0 dBFS; carrier offset 947 to 1190 Hz over five captures.
- Detector on the received signal (`detect/run.py`, run on the PC on 2026-12-11): quarantine, confidence 1.0, line at 2789 Hz, 47 Hz wide.
- **Negative result:** gr-satellites decoded 0 frames after the radio path [cause not identified].
