# Conducted hardware bench (Phase 2)

Three ADALM-Pluto, two Raspberry Pi, one Kali VM. **Conducted links only, no antenna.** Every session is logged in `docs/BENCH_LOG.md`.

```
 RPi #1 + Pluto #1 "satellite" TX --[30 dB]--+
                                             +--[2-way combiner]--[10 dB]-- RX Pluto #3 + RPi #2 "station"
 Kali VM + Pluto #2 "attacker" TX --[30 dB]--+
 (record-and-replay: for the recording session only, Pluto #1 TX --[40 dB]-- Pluto #2 RX)
```

## Safety (read before wiring)
- Pluto RX absolute maximum input: **+2.5 dBm**. Pluto TX maximum: about **+7 dBm**. With at least 30 dB of fixed attenuation in every TX → RX path, even a TX gain set to maximum by mistake gives about −23 dBm at the RX input.
- `bench/config.yaml` ships with `safety.declared_attenuation_db: 0`. Every TX script refuses to run until you wire the attenuators and declare their total. Default TX gain is −40 dB; above −10 dB a script needs `--i-have-30db-attenuation`.
- Terminate unused SMA ports with 50 Ω. Never connect an antenna. Never leave a TX running unattended.
- Transmissions are started by a person, never by an assistant or a scheduled job.

### TX mode `software_limited` (no attenuators; decision P2-42)
The 30 dB attenuator mode (`safety.tx_mode: attenuated`, shipped default) stays the preferred mode. Without attenuators, the team decided on 2026-12-07, on the advice of the RF professor, to allow a software-limited mode:
- `bench/config.yaml`: `tx_mode: software_limited`, `no_antenna: true`, and `declared_attenuation_db` set to the attenuation actually wired (0 with a bare cable; never declare 30 dB you do not have). Declaring >= 30 dB is refused: use `attenuated` then.
- TX hardware gain hard-capped at **−40 dB** (`SW_LIMITED_GAIN_CAP_DB` in `bench/safety.py`; no config key or option raises it), valid range −89.75 … −40 dB. Expected RX input with a bare cable: about 7 − 40 = −33 dBm [UNVERIFIED: nominal +7 dBm TX maximum, cable loss neglected], below the +2.5 dBm RX maximum. Start the station RX gain low.
- `tx_play` needs both `--transmit` and `--no-attenuator-ack`; `--i-have-30db-attenuation` is refused in this mode.
- Order: TX gain set to −89.75 dB, then rate / LO / bandwidth, then the requested gain, **read back**; abort if it differs by more than 0.5 dB or exceeds −40 dB. No buffer is pushed before. In `finally` (also on errors and Ctrl-C): TX buffer destroyed, gain reset to −89.75 dB.
- One JSON line per session in `out/bench/sessions.jsonl` (UTC start / end, mode, device, frequency, requested / read-back / final gain, declared attenuation, flags, status). Still log the session in `docs/BENCH_LOG.md`.
- Limit: the protection is software only. A gain written by another program (iio_attr, GNU Radio) is not caught; never run another TX tool on the same Pluto in this mode.

```
python -m bench.tx_play --device satellite --iq out/bench/tx_14932721 --transmit --no-attenuator-ack
```

## Frequency plan (baseband, at 528 kS/s = 11 × 48 kHz, centre 433.92 MHz)
| Zone | Frequencies | Why |
| --- | --- | --- |
| LO leakage, DC | within ±22 kHz of 0 | two Plutos at ±25 ppm each |
| CW pilot | +60 kHz, searched ±23 kHz | carrier offset (CFO) per second: corrects the station and is radio evidence |
| Audio (USB) | +120 to +144 kHz | the 48 kHz SatNOGS audio band, 0–24 kHz |

## Install (Raspberry Pi OS 64-bit and Kali) [steps UNVERIFIED until the first install; record the exact versions]
```bash
sudo apt update && sudo apt install -y python3-venv libiio-utils gnuradio gr-satellites
./setup.sh                                   # Phase 1 environment (.venv)
.venv/bin/pip install -r requirements-bench.txt
.venv/bin/python -m bench.probe             # lists the Plutos; copy URIs into bench/config.yaml
gr_satellites --version                      # Phase 1 pin is v5.9.0; record any difference
```
One-command install per machine: `bench/setup/setup_rpi.sh`, `bench/setup/setup_kali.sh` (checklist `bench/setup/CHECKLIST.md`).

**Decoder version.** The station (RPi #2) must record its `gr_satellites --version` in `docs/BENCH_LOG.md` for every session: the Phase 1 pin is v5.9.0, while distribution packages can differ (Kali offers gr-satellites 5.8.0). Frames decoded with another version are reported with that version, never as v5.9.0.

## Mode A: a real SatNOGS pass through the bench
| Step | Where | Command |
| --- | --- | --- |
| 0. Offline check, no hardware | PC | `python -m bench.sim_loopback --obs-dir data/sample/14932721 --out out/bench_sim/fc` |
| 1. IQ file for the satellite | PC or RPi #1 | `python -m bench.prepare_tx --obs-dir <bench-pool obs> --out out/bench/tx_<id>` |
| 2. Start the station capture | RPi #2 | `python -m bench.rx_capture --device station --seconds 320 --out out/bench/rx_<n>` |
| 3. Transmit (operator) | RPi #1 | `python -m bench.tx_play --device satellite --iq out/bench/tx_<id>` |
| 4. Build the SatNOGS folder | RPi #2 or PC | `python -m bench.iq_to_satnogs --iq out/bench/rx_<n> --norad 39444 --obs-id 9000000<n> --out out/bench/obs_<n>` |
| 5. Detect | RPi #2 or PC | `python detect/run.py --obs-dir out/bench/obs_<n> --out out/bench/obs_<n>.json --md out/bench/obs_<n>.md` |

Source passes for mode A come from the **bench pool** of the Phase 2 held-out download (`docs/HOLDOUT_P2_SPEC.md` section 2). A pass from the Phase 1 dataset is in the replay archive, so retransmitting it is correctly reported as `replay_cross_pass` (checked in simulation).

## Attacks (Kali + Pluto #2, operator only)
```bash
python -m bench.make_attack_iq --kind tone --audio-hz 4000 --out out/bench/atk_tone        # no hardware
python -m bench.tx_play --device attacker --iq out/bench/atk_tone --cyclic --seconds 60     # transmits
python -m bench.make_attack_iq --kind narrow --audio-hz 4000 --width-hz 100 --out out/bench/atk_nb
python -m bench.make_attack_iq --kind wideband --out out/bench/atk_wb
# record-and-replay: capture the legitimate pass with the attacker's RX, then retransmit it later
python -m bench.rx_capture --device attacker --seconds 320 --out out/bench/atk_rec_<n>
python -m bench.tx_play --device attacker --iq out/bench/atk_rec_<n>
```
The received interference level (SIR) is set by the TX gain and the attenuators. It is **measured** from the station capture, never assumed.

## Outputs used as radio evidence
`bench_features.csv`, one row per second: `cfo_hz` (offset between the transmitter and the station), `pilot_snr_db`, `power_dbfs`. `bench_frames.csv` holds the frame times in milliseconds. These feed the fingerprint study (CFO, noise floor) and the power / loss consistency check (S4).

## Demo UI (read-only, never transmits)
One command, no hardware, no network, no new dependency:
```
.venv\Scripts\python -m demo.server
```
then open http://127.0.0.1:8765/. It shows recorded link sessions (`demo/sessions/`), detect.run results (`demo/out/`), `out/bench/sessions.jsonl` and the held-out numbers of `eval/out/holdout_p2/report.md`; missing values are shown as "n/a". Buttons: run detect.run on a capture already on disk (`data/sample/`, `out/bench/`; held-out paths refused) and replay a recorded session. It never imports `bench.tx_play` or `bench.pluto`. New session: `python -m demo.record_link_sim` (the scenarios of `bench.demo_link --sim`; needs `data/tables`, else `--substitute-sample-frames`, labelled in the UI). Decision P2-47.
Projector: add `?present=1` (one screen, no controls). Link sessions show a schematic scene (Three.js vendored in `demo/static/vendor/`, offline; 2D canvas if WebGL is missing) driven by the session journal; 'Hide scene' or `?scene=0` shows the frame tiles instead. Other URL options: `?session=<file>`, `?scen=<attack>`, `?detect=<file>`, `?autoplay=1`. Decision P2-61.

## Mission control (live demo page, decision P2-62)
`python -m demo.mission --pia pia@medayouba.local --pib pib@medayoubb.local --pia-ip <ip> --pc-ip <ip>` then http://127.0.0.1:8766/ (`--offline`: recorded sessions only). Runs the signed network link and the RF chain over ssh and shows every log line in a 3D view and a panel. TX stays an operator click: ARM, then TRANSMIT with a confirmation; the command is `bench.tx_play --device satellite --iq out/bench/<file> --transmit --no-attenuator-ack` with pib's config gain (no gain from the page), refused unless pib's `tx_mode` is `software_limited` with `no_antenna: true`. STOP (or Esc) sends SIGINT to tx_play first, by PID, and only to processes this page started (PID files in `out/mission/pid/` on the Pi); an unknown PID shows STOP NOT CONFIRMED and nothing is killed. Optional textures, fonts and three.js add-ons: `python demo/static/mission/fetch_assets.py`.

## Signed network link: security options (docs/SECURITY.md)

`link_net recv` now rejects envelopes more than 300 s from its clock and refuses to start without its replay state:
add `--init-state` on the first run, keep both Pi clocks synchronised, and update both Pis together.

## Known limits
- The frame decoder in the loop is gr-satellites on the station's audio. `--frames-from` (simulation) copies the source frames instead, and is labelled as such.
- gr-satellites needs `--throttle` (real time) to timestamp the frames of an audio file. On the live bench, the frames get real reception times.
- Mode A reuses the source pass's audio, which already contains that station's noise. The bench adds its own noise on top.
