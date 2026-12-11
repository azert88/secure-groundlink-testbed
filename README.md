<div align="center">

# Secure Ground-Link Testbed

### Authenticating ground-link data, from stored recordings to a signed link over radio

**TSYP14 Technical Challenge · Track 1 "Ground Truth Under Attack" · Phase 2**<br>
Team BOUZWIN · IEEE SUP'COM Student Branch, GRSS/AESS joint chapter

![Python](https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB?logo=python&logoColor=white)
![CPU only](https://img.shields.io/badge/runs%20on-CPU%20%C2%B7%20Raspberry%20Pi%204-C51A4A?logo=raspberrypi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-399%20passed%20%C2%B7%204%20skipped-2ea44f)
![Locks](https://img.shields.io/badge/models-Ed25519%20signed%20locks-6f42c1)
![Data](https://img.shields.io/badge/data-SatNOGS%20CC%20BY--SA%204.0-orange)

**[Report (PDF)](docs/PHASE2_REPORT.pdf)** · [Report (Markdown)](docs/PHASE2_REPORT.md) · [Code map](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) · [Pitch](docs/PITCH.md) · [Decision log](docs/PROGRESS.md)

<img src="docs/figures/mission_control_oldpass.png" alt="Mission control dashboard at the end of a live pass: a globe with the satellite, the ground station and the attacker; the side panel shows 16 frames accepted and 16 rejected as rollback, log chain verified." width="100%">

<sub><b>Mission control</b> at the end of live pass 14 (network, no radio). The attacker sent the 16 frames of the previous pass again: all 16 were rejected as <code>rollback</code>, and the 16 genuine frames were accepted. The orbit and the globe are illustrations. Earth images: NASA.</sub>

</div>

---

> **Can a stored satellite signal or sequence be authenticated?**
>
> **If it was signed at the source: yes.** Two Raspberry Pi exchanged signed frames through a live attacker and over a
> real radio link, and no replayed, modified or outdated frame was accepted.
> **If it was not signed:** we can only look for evidence of attack. We measured how often we find it on 106
> observations that nobody had seen before.

## At a glance

<table>
<tr>
<td width="50%" valign="top">

**Signed link (prevention)**

| | |
|---|---|
| Attack frames accepted, 14 live network passes | **0** |
| Signed frames over radio, first presentation | **16 / 16 accepted** |
| Same radio capture presented again | **16 / 16 rejected** (`rollback`) |
| Cost per frame on a Raspberry Pi 4 | **102 bytes · 22.8 µs** to seal |

</td>
<td width="50%" valign="top">

**Unsigned recording (detection, held-out run)**

| | |
|---|---|
| Standard attack raises an alarm | **183 / 183** |
| Replay inside a pass detected | **97.9 %** |
| Replay with one changed byte, named | **92.3 %** (v1: 28.8 %) |
| Interference detected | 51.5 % |
| Clean or benign recording not accepted | 19.4 % |

</td>
</tr>
</table>

<sub>Held-out run: 145 observations chosen by a rule signed before any download, 106 evaluated. The detectors were locked first and the run was made once. Intervals and every miss: <a href="eval/out/holdout_p2/report.md"><code>eval/out/holdout_p2/report.md</code></a>.</sub>

## Contents

[Quick start](#quick-start) · [How it works](#how-it-works) · [Signed link on hardware](#the-signed-link-on-real-hardware) ·
[Detection on unsigned recordings](#detection-on-unsigned-recordings) · [Attacking our own system](#attacking-our-own-system) ·
[Next interference model](#next-interference-model-v5-candidate) · [Cost](#cost-of-the-trust-layer) · [Limits](#limits) ·
[Scoring criteria](#where-each-scoring-criterion-is-answered) · [Repository](#repository-map) · [Details](#details)

## Quick start

No hardware is needed for any of these.

```bash
./setup.sh                      # once: creates .venv from the pinned requirements, checks the signed model lock
make link-demo                  # ~15 s  signed link vs. six attack scenarios: forged, replayed, late and cut passes all rejected
make demo                       # 1-2 min  attack two real SatNOGS recordings, then detect
make ui                         # browser interface on http://127.0.0.1:8765/
python -m demo.mission --offline   # mission control, replaying recorded sessions: http://127.0.0.1:8766/
```

<details>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m bench.demo_link --sim
.venv\Scripts\python scripts\demo.py
.venv\Scripts\python -m demo.server
.venv\Scripts\python -m demo.mission --offline
```
</details>

## How it works

### Threat model

```mermaid
flowchart LR
    SAT["<b>Satellite</b><br/>signs every frame<br/><i>trusted</i>"]
    LINK(("<b>Downlink</b><br/>radio or network<br/><i>not trusted</i>"))
    GS["<b>Ground station</b><br/>verifies · detects · logs<br/><i>partly trusted</i>"]
    USER["<b>Data user</b><br/>verdict + reason"]
    ATK["<b>Attacker</b><br/>listen · record · jam<br/>delay · inject · drop"]
    SAT --> LINK --> GS --> USER
    ATK -. attacks .-> LINK
    style ATK fill:#fde2e1,stroke:#d9534f,color:#000
    style LINK fill:#fff4d6,stroke:#e0a800,color:#000
```

| Attack | Signed link | Unsigned recording (held-out) |
|---|---|---|
| **Jamming** | Not prevented; missing frames are reported | Interference detected 51.5 % |
| **Spoofing** | Rejected, `bad_tag` | Sequence anomaly detected 78.3 % |
| **Meaconing** (record, send later) | Rejected, `rollback` or `stale` | Alarm 24/25, named replay 1/25 |
| **Frame replay** | Rejected, `replay` | Detected 97.9 % |

### System architecture

<p align="center"><img src="docs/figures/paper_architecture.svg" alt="System architecture: signed streams on the left go through the envelope verifier, pass checks, end-of-pass check and chained decision log; unsigned recordings on the right go through input checks, frame and audio detectors and fusion. Shaded blocks are new in Phase 2." width="900"></p>

<sub>Left: a signed stream is verified frame by frame, and every decision is logged. Right: an unsigned recording goes through the detectors and the fusion, which return one verdict with its reasons. Shaded blocks are new in Phase 2. Dashed blocks: the input check is an optional entry point, and the signed lock is verified before the detectors run.</sub>

### A signed pass, frame by frame

```mermaid
sequenceDiagram
    autonumber
    participant S as Satellite (Raspberry Pi)
    participant A as Attacker (PC relay)
    participant G as Ground station (Raspberry Pi)
    Note over S,G: Shared 32-byte master key K_m. Each pass gets its own key<br/>K_s = HKDF-SHA256(K_m, session id, info ‖ NORAD)
    S->>A: frame + 102-byte envelope<br/>(session id · counter · timestamp · previous-envelope hash · HMAC-SHA256)
    A->>G: forwarded, modified, replayed, dropped or held back
    G->>G: tag, counter, epoch and age checked
    alt every check passes
        G-->>G: accept, append to the chained log
    else a check fails
        G-->>G: reject with a reason: bad_tag · replay · rollback · stale
    end
    S->>G: end-of-pass marker (frame count, optional Ed25519 signature)
    G-->>G: complete, or incomplete with the missing counters
```

Every decision is one line of a **tamper-evident log**. Each line carries
`m_i = HMAC(K_log, m_{i-1} ‖ line_i)`, so an edited or deleted line is reported at its position.
The detectors refuse to start if a model, threshold or detector file differs from its **Ed25519-signed lock**.

| Outcome | Meaning | What the operator does |
|---|---|---|
| `bad_tag` | Forged or damaged | Keep the log; many in a row suggest injection |
| `replay`, `rollback`, `stale` | Old data sent again | Keep the log; if all frames are stale, check the clock |
| Incomplete pass | Frames lost or removed | Compare with another station; consider jamming |
| `bad_signature` | Not from the source | Distrust the pass; rotate keys |
| Quarantine | Evidence of attack | Do not use; keep unchanged |
| Flag | Uncertain | Read the reasons, then decide |

## The signed link on real hardware

<p align="center"><img src="docs/figures/paper_bench.svg" alt="Hardware bench: the satellite Raspberry Pi reaches the station Raspberry Pi by a radio path of two ADALM-PLUTO on an SMA cable, or by a network path through a PC that attacks in real time." width="900"></p>

<sub>The frames are the 16 frames of a real FUNCUBE-1 pass. The radio and network paths were tested separately, and attacks were made on the network path only. Radio: 433.92 MHz, 2-FSK at 9 600 bit/s, conducted over a cable, no antenna.</sub>

### Network link under live attack (11 December 2026)

| Attacker action | Passes | Station decision |
|---|---|---|
| None | 1, 8 | 16/16 accepted, complete |
| Three frames sent again | 2, 10 | 3 × `replay` |
| One modified copy | 3 | 1 × `bad_tag` |
| Two frames removed | 4, 6, 12 | 2 or 3 missing, pass incomplete |
| Previous pass sent again | 5, 7, 13, 14 | 15 or 16 × `rollback` |

**No attack frame was accepted in any pass.** Not everything went as planned. In passes 4 and 5, one genuine frame was
lost without any attack, and the station correctly reported those passes as incomplete. In pass 9, reception stopped
after one frame. In pass 11, the modified copy never reached the station. We have not established the cause of
these failures. All 14 passes are in [`docs/BENCH_LOG.md`](docs/BENCH_LOG.md) and in Table X of the report.

<table>
<tr>
<td width="50%" valign="top" align="center">
<img src="docs/figures/paper_radio.svg" alt="Received level against time in the station capture: sixteen numbered bursts, each one a signed frame decoded and accepted." width="100%"><br>
<sub><b>Over radio:</b> each numbered burst is one signed frame. All 16 were decoded and accepted, byte for byte. The same capture presented again was rejected 16/16 as <code>rollback</code>.</sub>
</td>
<td width="50%" valign="top" align="center">
<img src="docs/figures/demo_ui_replay.png" alt="Presentation interface: in-pass replay on the network link, frames 4, 5 and 6 re-sent by the attacker are shown in red and rejected as replay; provenance journal per frame." width="100%"><br>
<sub><b>Presentation interface</b> (<code>make ui</code>): a recorded in-pass replay. The attacker re-sends frames 4, 5 and 6, and the station rejects them with the reason "counter already used".</sub>
</td>
</tr>
</table>

> [!CAUTION]
> **RF safety.** Transmission is conducted only, over an SMA cable with no antenna, and the software caps the transmit gain
> ([`bench/safety.py`](bench/safety.py)). Each transmission needs a log entry and a written operator confirmation, and lasts
> at most 20 s. See [`bench/README.md`](bench/README.md).

## Detection on unsigned recordings

When a recording was never signed, the system looks for evidence of attack. It uses three detectors and one fusion step:

- **Replay v2.1** catches exact copies, near-copies (at most 5 bytes changed) and breaks in the line that links each counter to its reception time.
- **Sequence** checks counters and timing against the natural statistics of clean passes.
- **Interference** uses gradient boosting on 12 spectral features per 1 s window, plus a screen for a persistent narrow line.

Every alert is a sentence an operator can read. For example, "same bytes as frame … of this pass (+24 s)", or "strongest line at 2812 Hz is 26.9 dB above the band median (clean passes: 4.8 dB)".

<p align="center"><img src="docs/kali_test/15080917_standard.spectrogram.png" alt="Spectrogram of a TECHSAT 1B pass before and after the standard attack; replayed audio outlined in green and an added tone visible as a bright line." width="780"></p>

<sub>A TECHSAT 1B pass before (top) and after (bottom) the standard attack. Green outlines mark the replayed audio, and the bright line is the added tone. The system found the replay and the tone, and missed the third attack, one forged frame.</sub>

### Held-out results (replay v2.1, 95 % Wilson intervals)

| Metric | Count | Rate |
|---|---|---|
| **Standard scenario: alarm raised** | 183/183 | **1.000** [0.979, 1.000] |
| ├ replay detected | 178/183 | 0.973 |
| ├ sequence anomaly detected | 144/183 | 0.787 |
| ├ interference detected | 70/183 | 0.383 |
| └ all three detected | 58/183 | 0.317 [0.254, 0.388] |
| Replay inside a pass | 95/97 | 0.979 [0.928, 0.994] |
| Sequence anomaly alone | 94/120 | 0.783 [0.702, 0.848] |
| Interference alone | 139/270 | 0.515 [0.455, 0.574] |
| Near-copy replay (one byte), named | 430/466 | 0.923 (v1: 0.288) |
| **Clean or benign recording not accepted** | 73/376 | **0.194** [0.157, 0.237] |

<table>
<tr>
<td width="55%" valign="top" align="center">
<img src="docs/figures/paper_sir.svg" alt="Detection probability against signal-to-interference ratio on the held-out grid, falling from about 0.8 below 0 dB to almost zero above 20 dB." width="100%">
</td>
<td width="45%" valign="top">

**Where it fails, measured.** Interference is found in 0.74 to 0.87 of cases up to 0 dB SIR, and almost never above 20 dB.

False alarms are our main weakness. They occur in **27.2 %** of recordings at stations the system has never seen, against
10.0 % at known stations. Most false alerts are deletions and timing shifts, which are ordinary reception losses that
look like an attack.

</td>
</tr>
</table>

## Attacking our own system

After the held-out run, we attacked the whole system ourselves. We found **19 weaknesses**: **12 are fixed**, 3 are
reduced and 4 remain open. The main ones:

| Attack | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | 16/16 accepted | `stale` |
| Cut the end of a pass | Looked complete | Incomplete |
| One forged packet with an impossible date | Receiver crashed | Rejected, station runs on |
| Delete the station's replay memory | Old passes accepted | Refuses to start |
| Edit the date or satellite of a recording | `accept` | Not accepted |
| Submit an empty recording | `accept` | Not accepted |

Details, with the attacks reproduced before and after each fix: [`docs/ADVERSARIAL_ANALYSIS.md`](docs/ADVERSARIAL_ANALYSIS.md),
[`docs/SECURITY_CHANGES.md`](docs/SECURITY_CHANGES.md).

## Next interference model (v5 candidate)

Version 5 keeps the gradient boosting and adds **SRNet**, a fully convolutional network with 23 937 parameters. SRNet reads the
spectrogram and gives one score per time-frequency cell, so an alert says *when* and *at which frequency* the
interference is.

<p align="center"><img src="docs/figures/paper_v5_arch.svg" alt="Interference version 5: window features feed gradient boosting, a spectrogram feeds SRNet, and the two scores are averaged before fusion. Shaded blocks are new." width="900"></p>

<table>
<tr>
<td width="50%" valign="top" align="center">
<img src="docs/figures/paper_v5.svg" alt="Interference recordings found at 5 % recording false alarms, by SIR band: gradient boosting alone against version 5." width="100%">
</td>
<td width="50%" valign="top">

| Development data, stations left out | Boosting | **v5** |
|---|---|---|
| Recordings found | 0.373 | **0.781** |
| Whole-pass interference | 0.500 | 0.881 |
| Window AUC | 0.811 | 0.966 |
| Worst-station false alarms | 1.9 % | 1.9 % |

</td>
</tr>
</table>

> [!WARNING]
> **Not an independent result, and not deployed.** These figures come from development data only. Version 5 is
> unsigned and has not yet had its locked run.

<details>
<summary><b>SRNet architecture</b></summary>

<p align="center"><img src="docs/figures/paper_srnet.svg" alt="SRNet: stem, five residual blocks with time dilation 1, 2, 4, 8, 1, a 1x1 head and a window score; below, a residual block with a time convolution, a frequency convolution, batch norm, two 1x1 convolutions and GELU." width="900"></p>

Each output cell sees 99 windows (50 s) and 23 frequency bins (about 540 Hz). Training: [`dl/README.md`](dl/README.md) · criterion: [`docs/GATES_PHASE2_V5.md`](docs/GATES_PHASE2_V5.md) · run it: `python detect/run_v5.py --obs-dir <folder>` (needs PyTorch).
</details>

## Cost of the trust layer

| Raspberry Pi 4 (medians) | Cost |
|---|---|
| Seal one frame | 22.8 µs |
| Verify one frame | 26.3 µs |
| Full reception, live network run | 252 µs |
| Derive the pass key, once per pass | 70 µs |
| Envelope | 102 bytes per frame |
| Memory of the process | 95 MiB |

The computing time is negligible: 0.015 % of the airtime of a frame. The size is not. The envelope adds 36.6 % of airtime to
a 256-byte FUNCUBE-1 frame. Detection takes a median of 28.9 s per recording on a PC and 35 to 40 s on a Raspberry Pi 4.
A replay alert fires on the first copied frame.

## Limits

- **Evaluation.** Frame results rest mostly on FUNCUBE-1, because only 3 TECHSAT 1B observations had enough frames.
- **False alarms.** One clean or benign recording in five is not accepted. At a new station, it is more than one in four.
- **Interference.** It is found in about half of the cases, and never just below the threshold.
- **Unsigned data.** An unsigned recording cannot be authenticated, and a careful forgery can pass.
- **Trust anchor.** Keys live in software files and cannot be revoked. The link key is shared, so a stolen station can forge frames unless the source signature is enabled.
- **Radio prototype.** We ran one clean pass on a cable with our own modulation. No attack was sent by radio.

Full list and next steps: section XI of the [report](docs/PHASE2_REPORT.pdf). Phase 1 weaknesses and their status: [`docs/WEAKNESSES.md`](docs/WEAKNESSES.md).

## Where each scoring criterion is answered

| Phase 2 criterion (points) | Run | Read (report section) |
|---|---|---|
| End-to-end functional prototype (20) | `make link-demo`, `make demo`, `make ui` | VII; [`bench/README.md`](bench/README.md) |
| Provenance / security control (15) | `make link-demo`, `make verify` | II, III; [`docs/SECURITY.md`](docs/SECURITY.md) |
| Processing & local detection (15) | `make detect OBS=<folder>` | IV, X |
| Held-out standard attack & evasion (20) | `make attack OBS=<folder>` | V, VI; [`docs/ADVERSARIAL_ANALYSIS.md`](docs/ADVERSARIAL_ANALYSIS.md) |
| Metrics, efficiency & accessibility (10) | `python trust/envelope.py bench` | VIII; [`eval/results_p2.md`](eval/results_p2.md) |
| Documentation & reproducibility (10) | `make test` | XII; [`docs/README.md`](docs/README.md) |
| Pitch & technical questions (10) | | [`docs/PITCH.md`](docs/PITCH.md) |

## Repository map

| Path | Content |
|---|---|
| [`trust/`](docs/SECURITY.md) | frame envelope, per-pass keys, end-of-pass marker, chained decision log, signed manifests |
| [`detect/`](detect/README.md) | detectors, fusion and entry points (`run_p2.py`, `run_secure.py`, `run_v5.py`) |
| [`models/`](models/README.md) | models, thresholds, signed locks, and the status of each version |
| [`bench/`](bench/README.md) | radio and network bench, TX safety guard |
| [`demo/`](docs/DEMO_DAY_TEAM_GUIDE.md) | presentation interface (`demo.server`) and mission control (`demo.mission`) |
| [`eval/`](eval/README.md) | evaluation scripts, reports (`eval/out/`) and results tables |
| [`dl/`](dl/README.md) | SRNet and the v5 candidate |
| `attacks/` | attack and benign generators, `run_attack.py` (CLI) |
| [`data/`](data/DATA.md) | dataset scripts, manifests, recipes, 2 sample recordings (sanitized metadata) |
| `scripts/`, `tests/` | demo and tools; pytest suite |
| [`docs/`](docs/README.md) | report, pitch, security, specifications, gates, bench log, decision log |

How the parts fit together, and which command to use: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

# Details

<details>
<summary><b>1. Install</b> (Linux, Windows, tested on Kali)</summary>

**Supported Python: 3.11, 3.12, 3.13 and 3.14** (64-bit, CPU only). All dependencies are pinned in `requirements.txt` and
install from binary wheels (no compiler, no system libraries: `soundfile` bundles libsndfile).
The test suite gave 399 passed and 4 skipped on 11 December 2026, on Windows. The Phase 1 suite was tested end to end
on 2026-11-02, on Windows with Python 3.14 and on Kali Linux with Python 3.13 (see below).

### Ubuntu / Kali VM

```bash
sudo apt update && sudo apt install -y python3 python3-venv make unzip   # once, if missing
git clone -b final https://github.com/azert88/secure-groundlink-testbed.git
cd secure-groundlink-testbed
./setup.sh              # creates .venv, installs requirements.txt, checks the signed model lock
make demo               # offline demo, about 1-2 minutes
```

`setup.sh` picks the first of `python3.13`, `python3.12`, `python3.11`, `python3.14`, `python3` that is >= 3.11;
force one with `PYTHON=python3.12 ./setup.sh`. Conda alternative: `conda env create -f environment.yml`.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv            # any of 3.11 - 3.14
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\demo.py
```

The signed files are stored byte-exact in the repository (`.gitattributes` disables line-ending conversion for them),
so the lock check passes on Linux and Windows, from a git checkout or from an archive made with `git archive`.
If `./setup.sh` reports "Permission denied" (an archive tool may drop the executable bit), run `bash setup.sh`.

**Known gap:** five older locks do not verify on a fresh Linux checkout. Three of them list a file that was replaced
later, and two were hashed with Windows line endings. The two locks that cover the tested detectors do verify
(`python eval/lock.py check --name fusion`, `--name replay_v21`).

### Tested on Kali Linux (Phase 1 suite, 2026-11-02)

Fresh clone, then `bash setup.sh` and `make demo`, Python 3.13. Demo done in 58 s: both clean recordings accepted, both
attacked recordings quarantined. 151 tests at the time: **150 passed, 1 skipped**. The skipped test needs the dataset
tables in `data/tables/`, which are rebuilt by the reproduction steps (section 5.2) and not stored in the repository.
Evidence: [`docs/kali_test/`](docs/kali_test/) (console output, verdicts, detector reports, before / after spectrograms).
</details>

<details>
<summary><b>2. What the offline demo shows</b> (<code>make demo</code>)</summary>

`make demo` = `python scripts/demo.py`. For each recording in `data/sample/` (one FUNCUBE-1 and one TECHSAT 1B pass,
sanitized metadata) it

1. runs the detectors on the **clean** recording (expected: `accept`, no false alarm);
2. applies the **standard attack** (replay of 5-20 frames + one sequence anomaly + narrowband interference at a random
   snr_db), with `attacks/run_attack.py standard`, writing the truth to a separate file the detector never reads;
3. runs the detectors on the **attacked** recording and prints the verdict, the alerts and their reasons.

Real output (Kali Linux, Python 3.13; reasons cut at 150 characters by the demo):

```text
=== observation 14932721 (FUNCUBE 1, NORAD 39444)
  clean recording: verdict ACCEPT (confidence attacked 0.00), 0 alert(s), 5 s
  attack applied (truth file, not read by the detector): replay of 11 frames (-158 s); sequence counter_jump; interference noise at 9159 Hz, snr_db +1.1
  attacked recording: verdict QUARANTINE (confidence attacked 1.00), 4 alert(s), 5 s
    - replay [quarantine, conf 0.99]: replay: same bytes as frame data_14932721_2026-09-04T06-02-41_g0 of this pass (-158 s; original = the copy on the counter-time line); 11 frame(s) shar
    - counter_jump [flag, conf 0.26]: counter_jump: counter 23153437 breaks the order of its neighbours (+50 s off the counter-time line) (p=0.005); +50 s off the counter-time line (counte
    - duplicate [quarantine, conf 0.95]: duplicate: identical bytes to frame data_14932721_2026-09-04T06-00-58_g0 (+158 s) (p=0.0017)
    - interference [quarantine, conf 0.94]: narrowband interference (line screen): line at 9094-9234 Hz (164 Hz wide at -3 dB), 20.5 dB above its local baseline on average and more than +10 dB i

=== observation 15080917 (TECHSAT 1B, NORAD 25397)
  clean recording: verdict ACCEPT (confidence attacked 0.00), 0 alert(s), 7 s
  attack applied (truth file, not read by the detector): replay of 7 frames (+24 s); sequence forged; interference tone at 2810 Hz, snr_db -2.6
  attacked recording: verdict QUARANTINE (confidence attacked 1.00), 2 alert(s), 8 s
    - replay [quarantine, conf 0.99]: replay: same bytes as frame data_15080917_2026-09-28T17-55-58_g0 of this pass (+24 s; first seen taken as original); 7 frame(s) share this shift; 1 by
    - interference [quarantine, conf 1.00]: narrowband interference: strongest line at 2812 Hz is 26.9 dB above the band median (clean passes: 4.8 dB), 23 Hz wide, same frequency for 742 previou

Demo done in 58 s. Outputs: out/demo/ (detector reports *.detect.md, spectrograms *.spectrogram.png, demo_summary.json)
```

No false alarm on either clean pass, and replay and interference were found on both attacked passes. The sequence
anomaly was found on FUNCUBE-1 (`counter_jump`; the `duplicate` alert is a replayed frame whose block was split by the
anomaly) but **not on TECHSAT 1B**, where the forged frame was missed. The sequence detector cannot alert on TECHSAT 1B
(known limitation, decision 81 in `docs/PROGRESS.md`).
</details>

<details>
<summary><b>3. Run on a new SatNOGS recording</b></summary>

The detectors take one **raw observation folder**, laid out as SatNOGS serves it:

```text
my_obs/
  audio.ogg          the observation audio (SatNOGS "Audio" download, 48 kHz Ogg Vorbis)
  demoddata/         the demodulated frame files (SatNOGS "Data" tab), names data_<id>_<YYYY-MM-DDTHH-MM-SS>[...]
  metadata.json      at least {"id": <observation id>, "norad_cat_id": <NORAD>, "start": "YYYY-MM-DDTHH:MM:SSZ"}
```

`metadata.json` can be the record of `https://network.satnogs.org/api/observations/?id=<id>` (first element of the list);
only `id`, `norad_cat_id` and `start` are read. Missing `demoddata/` -> audio detectors only; missing `audio.ogg` ->
frame detectors only (the report says which detectors were unavailable). Then:

```bash
make detect OBS=path/to/my_obs
# or
.venv/bin/python detect/run_p2.py --replay-version v2.1 --obs-dir path/to/my_obs --out out/my_obs.json --md out/my_obs.md
```

Use **replay v2.1**. `detect/run.py` is the frozen Phase 1 pipeline (v1).
The output gives:

- a verdict (`accept` / `flag` / `quarantine`);
- alerts with names (`replay`, `replay_cross_pass`, `duplicate`, `forged`, `swap`, `deletion`, `timing`, `counter_jump`, `interference`), reasons and calibrated confidences;
- per-frame and per-window decisions;
- runtime and peak memory.

The detectors refuse to run if the signed lock of the models, thresholds and detector code does not verify (`make verify`).
Scope: FUNCUBE-1 (39444) and TECHSAT 1B (25397) only.

For a recording you do **not** trust, use the hardened entry point. It also checks the folder and its metadata:
`python -m detect.run_secure --obs-dir path/to/my_obs --strict`. Design, guarantees and limits: [`docs/SECURITY.md`](docs/SECURITY.md).
</details>

<details>
<summary><b>4. Attack scripts</b></summary>

`attacks/run_attack.py` applies one attack to a raw folder and writes three outputs: an attacked folder, a separate truth file
(`<out>.truth.json`) and a before / after spectrogram (`<out>.spectrogram.png`). The input folder is never modified.

```bash
P=.venv/bin/python; OBS=data/sample/14932721
$P attacks/run_attack.py replay       --obs-dir $OBS --out out/rep  [--length 8] [--seed 1]
$P attacks/run_attack.py sequence     --obs-dir $OBS --out out/seq  --subtype swap   # deletion|swap|duplicate|forged|timing|counter_jump
$P attacks/run_attack.py interference --obs-dir $OBS --out out/int  --shape tone --f0 3000 --snr-db 5 [--bw 100] [--t0 10 --t1 60]
$P attacks/run_attack.py standard     --obs-dir $OBS --out out/std  [--seed 7]
$P detect/run_p2.py --replay-version v2.1 --obs-dir out/std --md out/std.detect.md
```

`snr_db = 10 log10(P_signal / P_interference)`, where P_signal is the in-band power of the pass (low snr_db = strong interferer).
</details>

<details>
<summary><b>5. Reproduce the dataset and the results</b></summary>

Paths are relative to the repository root; every script has `--help`. Windows: replace `.venv/bin/python` by `.venv\Scripts\python`.

### 5.1 Check the reported results from the frozen models (no download)

```bash
make verify                                  # signed lock of models + code
.venv/bin/python eval/lock.py check --name fusion
.venv/bin/python eval/lock.py check --name replay_v21
.venv/bin/python eval/results.py             # rebuilds eval/results.{md,json} from eval/out/*
.venv/bin/python trust/envelope.py bench     # security overhead of the per-frame envelope
.venv/bin/python -m pytest -q                # tests needing data/tables/ (5.2) or PyTorch are skipped
make report                                  # redraw the charts, then docs/PHASE2_REPORT.md -> PDF
```

### 5.2 Rebuild everything from SatNOGS (hours; downloads about 0.7 GB)

The raw recordings are not redistributed (licence: `data/raw/` is git-ignored, only its manifest with URLs and SHA-256 is
kept). The SatNOGS client caches every response and waits 3 s between requests.

```bash
P=.venv/bin/python
# dataset (docs/DATASET_SPEC.md)
$P data/select_satellites.py --focus      # A  satellite selection (cached API pages)
$P data/download_satnogs.py --full        # B  download, resumable, verified against data/raw/manifest.csv
$P data/qc.py                             # C  quality control
$P data/build_tables.py                   # D  clean tables (frames, windows, labels)
$P data/make_splits.py                    # E  station-disjoint splits -> data/splits.json
$P data/downlink_bands.py                 #    per-satellite downlink band (TRAIN only)
$P data/make_recipes.py                   # F  attack / benign recipes (seeded) -> data/recipes/
$P data/build_features.py --workers 4 --resume   # G  apply recipes, features
$P data/validate.py                       # H  dataset validation
# detectors (docs/DETECTOR_SPEC.md); each phase is locked (eval/lock.py) before its single test run
$P eval/replay_eval.py fit; for s in train calib; do $P eval/replay_eval.py score --split $s; done
$P eval/replay_eval.py calibrate; $P eval/replay_eval.py score --split test; $P eval/replay_eval.py report --split test
$P eval/sequence_eval.py fit; for s in train calib; do $P eval/sequence_eval.py score --split $s; done
$P eval/sequence_eval.py calibrate; $P eval/sequence_eval.py score --split test; $P eval/sequence_eval.py report --split test
for s in train calib test; do $P eval/interference_eval.py cache --split $s; done
$P eval/interference_eval.py fit; $P eval/interference_eval.py report --split test
$P eval/interference_v2.py loso; $P eval/interference_v2.py report
for s in train calib; do $P eval/fusion_eval.py lines --split $s --workers 4; done; $P eval/fusion_eval.py dev
$P eval/run_standard_test.py run --workers 4; $P eval/run_standard_test.py report      # official standard scenario
$P eval/evasion_near_copy.py run --workers 4; $P eval/evasion_near_copy.py report       # near-copy replay evasion
$P trust/envelope.py bench --out eval/out/trust/overhead.json
$P eval/results.py
```

Rebuilt models get new hashes, so the test stages refuse to run until you freeze and sign new locks with your own key
(`eval/lock.py freeze`, see `trust/manifest.py`). The shipped locks only verify the shipped models.
A byte-identical rebuild of the dataset is checked by the SHA-256 fingerprints in `data/DATA.md` section 8.
The Phase 2 held-out rule and fetch script: [`docs/HOLDOUT_P2_SPEC.md`](docs/HOLDOUT_P2_SPEC.md).
</details>

<details>
<summary><b>6. Data, traceability and licence of the recordings</b></summary>

All recordings come from the [SatNOGS Network](https://network.satnogs.org) under CC BY-SA 4.0. Raw files are not
redistributed. A manifest gives the address and the SHA-256 of each file, and a datasheet ([`data/DATA.md`](data/DATA.md))
describes the derived tables. Stations appear by number only.

Results are in [`eval/results.md`](eval/results.md) (Phase 1) and [`eval/results_p2.md`](eval/results_p2.md) (Phase 2), next
to each other. The criteria are in `docs/GATES_PHASE2*.md` and were each written before their evaluation. Hardware sessions
are in [`docs/BENCH_LOG.md`](docs/BENCH_LOG.md), and every decision, failures included, is in
[`docs/PROGRESS.md`](docs/PROGRESS.md).
</details>
