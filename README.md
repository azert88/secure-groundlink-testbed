<div align="center">

<img src="docs/figures/readme_banner.svg" alt="Secure Ground-Link Testbed. TSYP14 Track 1, Phase 2, Ground Truth Under Attack. Signed at the source: proven. Not signed: evidence of attack. Team BOUZWIN." width="100%">

<br>

![Python](https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB?logo=python&logoColor=white)
![CPU only](https://img.shields.io/badge/runs%20on-laptop%20%C2%B7%20Raspberry%20Pi%204-C51A4A?logo=raspberrypi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-399%20passed%20%C2%B7%204%20skipped-2ea44f)
![Locks](https://img.shields.io/badge/models-Ed25519%20signed%20locks-6f42c1)
![Held-out](https://img.shields.io/badge/held--out-run%20once%2C%20locked%20first-0e8a16)
![Data](https://img.shields.io/badge/data-SatNOGS%20CC%20BY--SA%204.0-orange)

### [📄 Report (PDF)](docs/PHASE2_REPORT.pdf) · [🏆 Scorecard](#scorecard) · [⚡ Quick start](#quick-start) · [🏗️ Architecture](#architecture) · [🧠 SRNet](#v5) · [🎤 Pitch](docs/PITCH.md) · [🗺️ Code map](docs/ARCHITECTURE.md)

</div>

> [!NOTE]
> **Backup slides:** [Canva presentation](https://www.canva.com/design/DAHdc-rfI2g/Gn4AsgQdaCS-TPxNkj8aAw/edit). Use it only in the extreme case where the PowerPoint file had issues while being sent.

<br>

<img src="docs/figures/mission_control_oldpass.png" alt="Mission control dashboard at the end of a live pass: a globe with the satellite, the ground station and the attacker; the side panel shows 16 frames accepted and 16 rejected as rollback, log chain verified." width="100%">

<p align="center"><sub><b>Mission control, live pass 14</b> (two Raspberry Pi, attacker PC on the network). The attacker sent the 16 frames of the previous pass again. All 16 were rejected as <code>rollback</code>, the 16 genuine frames were accepted, and the log chain was verified. The orbit and the globe are illustrations; Earth images: NASA.</sub></p>

> [!IMPORTANT]
> **Can a stored satellite signal or sequence be authenticated?**
>
> **If it was signed at the source: yes, and we showed it on hardware.** Two Raspberry Pi exchanged signed frames through
> a live attacker and over a real radio link, and no replayed, modified or outdated frame was accepted.<br>
> **If it was not signed:** nothing can prove it is genuine, so we look for evidence of attack. We measured how often we
> find it on 106 observations that nobody had seen before.

<img src="docs/figures/readme_stats.svg" alt="Results at a glance. Signed link: 0 attack frames accepted in 14 live passes; 16 of 16 signed frames accepted over radio; 16 of 16 rejected when the capture was replayed; 22.8 microseconds to seal a frame on a Raspberry Pi 4. Held-out detection: 183 of 183 standard attacks raise an alarm; replay in a pass detected 97.9 %; one-byte replay named 92.3 %; interference detected 51.5 %; 19.4 % of clean or benign recordings not accepted." width="100%">

<a id="scorecard"></a>

## 🏆 Phase 2 scorecard: every criterion, and where to check it

| Criterion | Pts | What we deliver | ▶ Run it | 📖 Read it |
|---|:-:|---|---|---|
| [**End-to-end functional prototype**](#prototype) | **20** | Two Raspberry Pi and two ADALM-PLUTO. The signed link ran over a live attacker (14 passes) and over a real radio link (16/16). A mission-control dashboard drives the whole bench. | `make link-demo`<br>`python -m demo.mission --offline` | Report VII · [`bench/`](bench/README.md) · [`BENCH_LOG`](docs/BENCH_LOG.md) |
| [**Provenance / security control**](#provenance) | **15** | HMAC-SHA256 envelope on every frame, a key for each pass (HKDF), anti-rollback epochs, a 300 s freshness limit, an end-of-pass marker, a tamper-evident decision log and Ed25519-signed model locks. | `make link-demo`<br>`make verify` | Report II–III · [`SECURITY.md`](docs/SECURITY.md) |
| [**Processing & local detection**](#detection) | **15** | Replay v2.1, sequence and interference detectors on real SatNOGS audio and frames, with one fused verdict and a reason a human can read. | `make demo`<br>`make detect OBS=<folder>` | Report IV, X · [`detect/`](detect/README.md) |
| [**Held-out standard attack & evasion**](#heldout) | **20** | The selection rule was signed before any download. Detectors were locked, then the run was made once: 183/183 alarms, 92.3 % of near-copy replays named. We then attacked our own system: 19 weaknesses, 12 fixed. | `make attack OBS=<folder>` | Report V–VI · [`holdout report`](eval/out/holdout_p2/report.md) · [`ADVERSARIAL_ANALYSIS`](docs/ADVERSARIAL_ANALYSIS.md) |
| [**Metrics, efficiency & accessibility**](#metrics) | **10** | Detection quality, false alarms, latency, memory and security overhead, all measured and given with intervals. Runs on CPU only, on a laptop or a Raspberry Pi 4, with no purchase. | `python trust/envelope.py bench` | Report VIII · [`results_p2.md`](eval/results_p2.md) |
| [**Documentation & reproducibility**](#reproducibility) | **10** | Pinned dependencies (Python 3.11–3.14), 399 passing tests and signed locks. Every criterion was written before its evaluation, and every decision is logged, failures included. | `./setup.sh && make test` | Report XII · [`docs/`](docs/README.md) · [`PROGRESS.md`](docs/PROGRESS.md) |
| **Pitch & technical questions** | **10** | A 7-minute script and a live or replayable demo, with answers prepared for likely questions. | `python -m demo.mission --offline` | [`PITCH.md`](docs/PITCH.md) · [`DEMO_DAY_TEAM_GUIDE`](docs/DEMO_DAY_TEAM_GUIDE.md) |

> [!NOTE]
> **Tie-break criteria are reported in full.** For the *held-out attack/evasion score*, see the [held-out tables](#heldout).
> For the *false-alarm rate*, see [where it fails](#false-alarms). Our false-alarm rate is 19.4 % [15.7, 23.7]: our main
> weakness, measured per station and not hidden.

<details>
<summary><b>The challenge's required metrics, in one table</b> (detection quality, false alarms, latency, memory, security overhead)</summary>

| Required metric | Our value | Source |
|---|---|---|
| Detection quality, standard scenario | alarm 183/183 · replay 0.973 · sequence 0.787 · interference 0.383 | Report Table V |
| Detection quality, each attack alone | replay 0.979 · sequence 0.783 · interference 0.515 | Report Table V |
| False alarms | 19.4 % of clean or benign recordings not accepted (10.0 % at known stations, 27.2 % at new ones) | Report Table VII |
| Latency | replay alert on the first copied frame · interference median 9 s | Report Table XIII |
| Runtime per recording | 28.9 s median on a PC · 35–40 s on a Raspberry Pi 4 | Report Table XIII |
| Memory | 591–617 MiB for detection on a Pi 4 · 95 MiB for the trust layer | Report Tables XII, XIII |
| Security overhead | 102 bytes per frame · 22.8 µs to seal · 26.3 µs to verify (Pi 4) | Report Table XII |

</details>

<details>
<summary><b>The six required deliverables, and where each one is</b></summary>

| Deliverable | Where |
|---|---|
| Threat model & segment analysis | [Threat model](#provenance) · Report II |
| Platform / architecture / trust anchor | [Architecture](#architecture) · Report III · [`SECURITY.md`](docs/SECURITY.md) |
| Signal / image processing | [Detection](#detection) · Report IV-A |
| AI or statistical detection | [Detection](#detection) · [v5 candidate](#v5) · Report IV, X |
| Adversarial validation & response | [Held-out run](#heldout) · [Attacking our own system](#redteam) · Report V, VI |
| Documentation using the official reference datasets | [Reproducibility](#reproducibility) · [`data/DATA.md`](data/DATA.md) (SatNOGS FUNCUBE-1, TECHSAT 1B) |

</details>

<a id="quick-start"></a>

## ⚡ Quick start: no hardware needed

```bash
./setup.sh                          # once: creates .venv from the pinned requirements, checks the signed model lock
make link-demo                      # ~15 s   signed link vs. six attack scenarios: all rejected or reported
make demo                           # 1-2 min attack two real SatNOGS recordings, then detect
python -m demo.mission --offline    # mission control replaying recorded sessions → http://127.0.0.1:8766/
make ui                             # presentation interface                     → http://127.0.0.1:8765/
```

<details>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m bench.demo_link --sim
.venv\Scripts\python scripts\demo.py
.venv\Scripts\python -m demo.mission --offline
.venv\Scripts\python -m demo.server
```
</details>

---

<a id="architecture"></a>

## 🏗️ System architecture

<sub>Report §III (architecture & trust mechanism), §IV (signal processing & detection), §X-F (target architecture)</sub>

There are two paths to **one verdict with a reason**. A **signed** stream is *proven*: it is checked frame by frame and
every decision is logged. An **unsigned** recording is *examined*: detectors look for evidence of attack and a fusion
step names it.

<p align="center"><img src="docs/figures/paper_architecture.svg" alt="System architecture: signed streams on the left go through the envelope verifier, pass checks, end-of-pass check and chained decision log; unsigned recordings on the right go through input checks, frame and audio detectors and fusion. Shaded blocks are new in Phase 2." width="900"></p>

<p align="center"><sub><b>Fig. 1 of the report.</b> Left: a signed stream is verified frame by frame, and every decision is logged. Right: an unsigned recording goes through the detectors and the fusion, which return one verdict with its reasons. Shaded blocks are new in Phase 2. Dashed: the input check is an optional entry point, and the signed lock is verified before the detectors run.</sub></p>

### The same system, as code

```mermaid
flowchart LR
    subgraph SIGNED["🔐 Signed path: prevention"]
        direction TB
        SRC["Satellite Pi → radio (2-FSK) or UDP<br/>bench/link_phy.py · bench/link_net.py"]
        ENV["Per-frame envelope<br/>HMAC-SHA256 · 102 bytes<br/>envelope.py"]
        KEY["One key per pass + epoch<br/>HKDF · anti-rollback<br/>session_keys.py"]
        VER["Verifier · 300 s freshness<br/>bad_tag · replay · rollback · stale<br/>bench/link_signed.py"]
        PE["End-of-pass marker<br/>frame count · optional Ed25519<br/>pass_end.py"]
        LOG["Chained decision log<br/>HMAC over previous line<br/>provlog.py"]
        SRC --> ENV --> KEY --> VER --> PE --> LOG
    end
    subgraph UNSIGNED["🔎 Unsigned path: detection"]
        direction TB
        LK["✍️ Ed25519 signed lock verified<br/>eval/lock.py"]
        G["Input checks (optional)<br/>guard.py · run_secure.py"]
        FR["Canonical frame stream<br/>canonical.py"]
        AU["Audio front-end · Welch PSD<br/>audio_front.py · features.py"]
        RP["Replay v2.1<br/>replay_det_v2.py"]
        SQ["Sequence<br/>sequence_det.py"]
        IF["Interference v2 · GBM<br/>interference_det.py"]
        LS["Line screen<br/>line_screen.py"]
        V5["🧠 v5 candidate · GBM + SRNet<br/>interference_v5.py · dl/model.py"]
        FU["Fusion → accept / flag / quarantine<br/>fusion.py · naming.py"]
        LK -.-> G --> FR & AU
        FR --> RP & SQ
        AU --> IF & LS
        AU -.-> V5
        RP & SQ & IF & LS --> FU
        V5 -.-> FU
    end
    style V5 stroke-dasharray: 5 5
    style LK stroke-dasharray: 5 5
```

<sub>Dashed: the v5 candidate replaces interference v2 only in <code>detect/run_v5.py</code>. It is unsigned and not deployed.</sub>

<a id="components"></a>

### Core components

**🔐 Signed path: prevention** (Report §III)

| Component | What it does | Code |
|---|---|---|
| **Per-frame envelope** | Wraps each frame with a station id, a 64-bit counter, a ms timestamp, the SHA-256 of the previous envelope and an HMAC-SHA256 tag: **102 bytes** in all. A rejected envelope leaves the verifier's state unchanged. | [`trust/envelope.py`](trust/envelope.py) |
| **One key per pass** | `K_s = HKDF-SHA256(K_m, sid, info ‖ NORAD)`. The 16-byte session id is the pass number (*epoch*) plus 8 random bytes. A leaked pass key exposes one pass only. | [`trust/session_keys.py`](trust/session_keys.py) |
| **Anti-rollback & freshness** | The station keeps the last accepted epoch and rejects any lower or equal one (`rollback`). On the network it also rejects frames older than 300 s (`stale`). | [`bench/link_signed.py`](bench/link_signed.py) |
| **End-of-pass marker** | The last envelope carries the frame count, so a cut pass is reported as incomplete. An optional Ed25519 signature made by the source means a compromised station cannot forge frames. | [`trust/pass_end.py`](trust/pass_end.py) |
| **Tamper-evident decision log** | `m_i = HMAC(K_log, m_{i-1} ‖ line_i)`. An edited or deleted line is reported at its position. | [`trust/provlog.py`](trust/provlog.py) |
| **Trust anchor & signed locks** | Keys live in owner-only files, and a public key is pinned in the repo. Models, thresholds and detector code are listed in Ed25519-signed locks, and the detectors refuse to start if any of those files has changed. | [`eval/lock.py`](eval/lock.py), [`trust/manifest.py`](trust/manifest.py), [`keys/public/`](keys/public/) |
| **Transports** | UDP through an attacker relay, or our own 2-FSK radio packet: 9 600 bit/s, ±4.8 kHz deviation, 96-bit preamble, 32-bit sync word, CRC-32. | [`bench/link_net.py`](bench/link_net.py), [`bench/link_phy.py`](bench/link_phy.py) |

**🔎 Unsigned path: detection** (Report §IV)

| Component | What it does | Code |
|---|---|---|
| **Input checks** | Optional hardened entry point. It checks dates, identifiers and sizes before the detectors run, and can only *raise* a verdict. | [`detect/guard.py`](detect/guard.py), [`detect/run_secure.py`](detect/run_secure.py) |
| **Canonical frame stream** | Merges rewrites and decodes counters. The same pre-processing is used for quality control, the tables and the detectors. | [`detect/canonical.py`](detect/canonical.py), [`detect/frames_io.py`](detect/frames_io.py) |
| **Audio front-end** | Cuts the audio into 1 s windows (hop 0.5 s) and computes a Welch PSD for each. The features describe spectral occupancy: peak-to-median ratio, peak width and persistence, flatness, entropy, kurtosis, and the deviation from the recording median and from a clean satellite template. Absolute levels are left out, because they depend on the station. | [`detect/audio_front.py`](detect/audio_front.py), [`detect/features.py`](detect/features.py) |
| **Replay v2.1** | Exact test. It looks for the same counter with different bytes, near-copies (≤ 5 bytes changed, with at least 2 frames at the same time shift), breaks in the counter–time line, and copies of earlier passes in the station's archive. | [`detect/replay_det_v2.py`](detect/replay_det_v2.py), [`detect/frame_store_v2.py`](detect/frame_store_v2.py) |
| **Sequence** | Scores counters and timing against the natural statistics of clean passes. It finds forged frames, swaps, deletions, duplicates, timing faults and counter jumps. | [`detect/sequence_det.py`](detect/sequence_det.py) |
| **Interference v2** *(deployed, signed)* | The only learned detector: histogram-based gradient boosting on 12 numbers per window, smoothed over 3 of 5 windows, with isotonic calibration. | [`detect/interference_det.py`](detect/interference_det.py) |
| **Line screen** | Finds a narrow line that persists through the pass. It is the second evidence of interference. | [`detect/line_screen.py`](detect/line_screen.py) |
| **Fusion** | Names each alert, gives it a calibrated confidence, and applies a two-tier rule to reach **accept / flag / quarantine**, with a sentence for each alert. | [`detect/fusion.py`](detect/fusion.py), [`detect/naming.py`](detect/naming.py) |

**🛰️ Operation**

| Component | What it does | Code |
|---|---|---|
| **Mission control** | Drives the bench from one screen. It starts the sender, relay and receiver on the three machines, shows each frame as it is decided, and checks the log chain after every pass. | [`demo/mission.py`](demo/mission.py) |
| **Signed-link simulation** | Runs the jury demo with no hardware: a clean pass, six attack scenarios and four protections. | [`bench/demo_link.py`](bench/demo_link.py) |
| **RF safety guard** | Every TX path calls it. It caps the gain in software, and transmission is conducted only. | [`bench/safety.py`](bench/safety.py) |
| **Entry points** | `run_p2.py` (recommended, replay v2.1) · `run_secure.py` (untrusted input) · `run_v5.py` (SRNet candidate) · `run.py` (Phase 1, frozen) | [`detect/`](detect/README.md) |

<details>
<summary><b>Target architecture: what runs today, what comes next, and the condition for each change</b> (Report Table XVII)</summary>

The system of Fig. 1 keeps its structure, and each block can be replaced on its own. No planned block is counted in any
result above.

| Block | Today | Target | Condition |
|---|---|---|---|
| Interference | Version 2, signed | **Version 5 (GBM + SRNet)** | One locked run on new data |
| Station reference | One template per satellite | One per station | New criterion; two attempts failed |
| Radio link | Checked after capture | Checked live, under attack | Tests on the cable |
| Meaconing, unsigned | Frame contents only | Radio fingerprint | Study written, nothing measured |
| Keys | Software files | Hardware store, revocation | Not started |

</details>

---

<a id="provenance"></a>

## 🔐 Provenance & security control

![criterion](https://img.shields.io/badge/criterion-Provenance%20%2F%20security%20control%20%C2%B7%2015%20pts-1f6feb?style=for-the-badge)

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

| Attack | 🔏 Signed link | 🔎 Unsigned recording (held-out) |
|---|---|---|
| **Jamming** | Not prevented; the missing frames are reported | Interference detected 51.5 % |
| **Spoofing** | ✅ Rejected, `bad_tag` | Sequence anomaly detected 78.3 % |
| **Meaconing** (record, send later) | ✅ Rejected, `rollback` or `stale` | Alarm 24/25, named replay 1/25 |
| **Frame replay** | ✅ Rejected, `replay` | Detected 97.9 % |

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

| Layer | What it stops |
|---|---|
| 🔑 **One key per pass** (HKDF, RFC 5869) | A leaked pass key exposes one pass only |
| 🔢 **Epoch + counter** | Replay inside a pass (`replay`) and of an earlier pass (`rollback`) |
| ⏱️ **300 s freshness** | Jam, record and send later (`stale`) |
| 🏁 **End-of-pass marker** | A cut pass is reported as incomplete; an optional Ed25519 signature stops a compromised station from forging |
| 🧾 **Chained decision log** `m_i = HMAC(K_log, m_{i-1} ‖ line_i)` | An edited or deleted line is reported at its position |
| ✍️ **Ed25519-signed locks** | The detectors refuse to start if a model, threshold or code file has changed |

<details>
<summary><b>What the operator does with each outcome</b></summary>

| Outcome | Meaning | Action |
|---|---|---|
| `bad_tag` | Forged or damaged | Keep the log; many in a row suggest injection |
| `replay`, `rollback`, `stale` | Old data sent again | Keep the log; if all frames are stale, check the clock |
| Incomplete pass | Frames lost or removed | Compare with another station; consider jamming |
| `bad_signature` | Not from the source | Distrust the pass; rotate keys |
| Quarantine | Evidence of attack | Do not use; keep unchanged (never auto-deleted) |
| Flag | Uncertain | Read the reasons, then decide |

</details>

---

<a id="prototype"></a>

## 🛰️ End-to-end prototype on real hardware

![criterion](https://img.shields.io/badge/criterion-End--to--end%20functional%20prototype%20%C2%B7%2020%20pts-1f6feb?style=for-the-badge)

<p align="center"><img src="docs/figures/paper_bench.svg" alt="Hardware bench: the satellite Raspberry Pi reaches the station Raspberry Pi by a radio path of two ADALM-PLUTO on an SMA cable, or by a network path through a PC that attacks in real time." width="900"></p>

<p align="center"><sub>The 16 frames of a real FUNCUBE-1 pass. The radio and network paths were tested separately, and attacks were made on the network path. Radio: 433.92 MHz, 2-FSK at 9 600 bit/s, conducted over a cable, no antenna.</sub></p>

<p align="center"><img src="docs/figures/bench_photo.jpg" alt="The physical prototype on a desk: two Raspberry Pi 4 boards, each connected by USB to an ADALM-PLUTO software-defined radio; a thin coaxial SMA cable joins the TX port of one PLUTO to the RX port of the other; no antenna." width="560"></p>

<p align="center"><sub><b>The physical prototype.</b></sub></p>

**What is on the desk**

| | Hardware | Role |
|:-:|---|---|
| 🍓 | **2 × Raspberry Pi 4** | `pib` plays the satellite: it seals each frame with a new key and epoch for each pass. `pia` is the ground station: it verifies every frame, keeps the last epoch and writes the chained log. |
| 📻 | **2 × ADALM-PLUTO** | One per Pi, over USB: transmit gain −60 dB on one side, receive gain 30 dB on the other. |
| 🔌 | **SMA coaxial cable** | Joins TX to RX. The link is **conducted only, with no antenna**. |
| 💻 | **PC** *(not in the photo)* | Network relay and attacker, and the host of the mission-control dashboard. |

The station decoded the 16 signed frames sent over this cable, byte for byte, and rejected the same capture when it was
presented again ([results below](#radio)).

There are three levels, and the first needs no hardware:

1. **Laptop:** `make link-demo` runs the signed link against a clean pass, six attack scenarios and four protections.
2. **Network:** two Raspberry Pi, with a PC relay that attacks in real time, driven from the mission-control dashboard.
3. **Radio:** two ADALM-PLUTO on an SMA cable, using our own 2-FSK packet format (96-bit preamble, sync word, CRC-32).

### 🔴 Live attack on the network, 11 December 2026

| Attacker action | Passes | Station decision | |
|---|---|---|:-:|
| None | 1, 8 | 16/16 accepted, complete | ✅ |
| Three frames sent again | 2, 10 | 3 × `replay` | ✅ |
| One modified copy | 3 | 1 × `bad_tag` | ✅ |
| Two frames removed | 4, 6, 12 | 2 or 3 missing, pass incomplete | ✅ |
| Previous pass sent again | 5, 7, 13, 14 | 15 or 16 × `rollback` | ✅ |

**No attack frame was accepted in any pass.** Not everything went as planned. In passes 4 and 5, one genuine frame was
lost without any attack, and the station correctly reported those passes as incomplete. In pass 9, reception stopped
after one frame. In pass 11, the modified copy never reached the station. We have not established the cause of these
failures. All 14 passes are in [`docs/BENCH_LOG.md`](docs/BENCH_LOG.md) and in Table X of the report.

<a id="radio"></a>

### 📻 The signed link over radio

<table>
<tr>
<td width="58%" align="center"><img src="docs/figures/paper_radio.svg" alt="Received level against time in the station capture: sixteen numbered bursts, each one a signed frame decoded and accepted." width="100%"></td>
<td width="42%" valign="top">

| Quantity | Value |
|---|---|
| Frames accepted, first presentation | **16/16** |
| Same capture presented again | **16/16 rejected** (`rollback`) |
| Received level / noise floor | −54.3 / −79.0 dBFS |
| Carrier offset between radios | 1 173 Hz |
| Transmit gain | −60 dB (software cap −40 dB) |

</td>
</tr>
</table>

> [!CAUTION]
> **RF safety.** Transmission is conducted only, over an SMA cable with no antenna, and the software caps the transmit gain
> ([`bench/safety.py`](bench/safety.py)). Each transmission needs a log entry and a written operator confirmation, and lasts
> at most 20 s. See [`bench/README.md`](bench/README.md).

---

<a id="detection"></a>

## 📡 Processing & local detection

![criterion](https://img.shields.io/badge/criterion-Processing%20%26%20local%20detection%20%C2%B7%2015%20pts-1f6feb?style=for-the-badge)

When a recording was never signed, the system looks for evidence of attack. It works on real SatNOGS observations of
**FUNCUBE-1** (BPSK, 1 200 bit/s) and **TECHSAT 1B** (FSK, 9 600 bit/s). The audio is cut into 1 s windows, and each
window is analysed with Welch's method.

| Detector | Method | What it catches |
|---|---|---|
| 🔁 **Replay v2.1** | Exact test: frame contents + counter–time line | exact copies, near-copies (≤ 5 bytes changed), copies off the counter line |
| 🔢 **Sequence** | Natural statistics of clean passes | forged frames, swaps, deletions, duplicates, timing and counter jumps |
| 📶 **Interference** | Gradient boosting on 12 spectral features per window, calibrated + a narrow-line screen | narrowband tones and noise bands |
| ⚖️ **Fusion** | Two-tier rules, calibrated confidence | one verdict: **accept / flag / quarantine**, with reasons |

Every alert is a sentence an operator can read. For example, *"same bytes as frame … of this pass (+24 s)"*, or
*"strongest line at 2812 Hz is 26.9 dB above the band median (clean passes: 4.8 dB)"*.

<p align="center"><img src="docs/kali_test/15080917_standard.spectrogram.png" alt="Spectrogram of a TECHSAT 1B pass before and after the standard attack; replayed audio outlined in green and an added tone visible as a bright line." width="780"></p>

<p align="center"><sub>A TECHSAT 1B pass before (top) and after (bottom) the standard attack. Green outlines mark the replayed audio, and the bright line is the added tone. The system found the replay and the tone, and missed the third attack, one forged frame.</sub></p>

**Does the learned model earn its place?** We compared it with simple baselines on Phase 1 test stations, which were never used for training (Report Table IV):

| Interference method | AUC | TPR at 1 % FPR | FPR at threshold (clean / benign) |
|---|--:|--:|--:|
| Energy | 0.529 | 0.033 | — |
| Peak-to-median | 0.796 | 0.161 | — |
| Gradient boosting v1 | 0.844 | 0.564 | 36.4 % / 34.0 % |
| **Gradient boosting v2** *(deployed)* | **0.864** | **0.580** | **0.14 % / 0.16 %** |

Scores become probabilities through isotonic regression, chosen over Platt scaling on the cross-validated Brier score. The
expected calibration error is 0.056 for v2, against 0.164 for v1. Its successor is [SRNet / v5 ↓](#v5).

---

<a id="v5"></a>

## 🧠 The new AI model: SRNet and interference v5

<sub>Report §X · candidate, development data only, unsigned, not deployed</sub>

**Why.** Interference is the weakest detector in the held-out run (51.5 %). The deployed model sees only 12 numbers per window.
Version 5 also reads the **spectrogram itself**, where an interferer can be followed in time at its own frequency.

**How.** Two branches score every window, and their scores are averaged:

<p align="center"><img src="docs/figures/paper_v5_arch.svg" alt="Interference version 5: window features feed gradient boosting, a spectrogram feeds SRNet, and the two scores are averaged before fusion. Shaded blocks do not exist in version 2." width="900"></p>

<p align="center"><sub><b>Fig. 7.</b> Interference v5: the two branches and their average. Shaded blocks do not exist in version 2.</sub></p>

```math
s=\frac{1}{2}\left(\frac{g-m_g}{q_g-m_g}+\frac{n-m_n}{q_n-m_n}\right)
```

<sub><i>g</i>, <i>n</i>: boosting and network scores; <i>m</i>, <i>q</i>: their median and 99th percentile on clean and benign windows. The rest of the chain is unchanged: 3 of 5 windows, isotonic confidence, line screen and fusion rules. If PyTorch is absent, the station falls back to v2 and says so.</sub>

### SRNet, layer by layer

**SRNet** is a fully convolutional network with **23 937 parameters**. Its kernels are **long in time**, because an
interferer lasts, and **short in frequency**, because an interferer is narrow. Dilation grows 1 → 2 → 4 → 8, so each
output cell is judged on **99 windows (50 s) × 23 bins (≈ 540 Hz)**. It accepts any duration and any bandwidth, and gives
**one score per time-frequency cell**, so an alert says *when* and *at which frequency* the interference is.

<p align="center"><img src="docs/figures/paper_srnet.svg" alt="SRNet: input, 3x3 stem, five residual blocks with time dilation 1, 2, 4, 8, 1, a 1x1 head and a window score; below, a residual block with a 7x1 dilated time convolution, a 1x5 frequency convolution, batch norm, a 1x1 convolution 32 to 64, GELU and a 1x1 convolution 64 to 32 with a skip connection." width="900"></p>

<p align="center"><sub><b>Fig. 8.</b> Top: the layers. Bottom: one residual block. Its two shaded convolutions each work along one axis.</sub></p>

| Layer | Operation | Parameters | Context (T × F cells) |
|---|---|--:|--:|
| Input | 1 channel: level in dB minus the recording median | — | — |
| Stem | conv 3 × 3, 32 channels | 320 | 3 × 3 |
| Block 1–4 | residual, time dilation 1, 2, 4, 8 | 4 × 4 704 | up to 93 × 19 |
| Block 5 | residual, dilation 1 | 4 704 | 99 × 23 |
| Head | conv 1 × 1 → one logit per cell | 97 | 99 × 23 |
| Window score | mean of the 3 highest cells | — | — |
| **Total** | | **23 937** | |

<sub>A residual block applies, in order: a depthwise 7 × 1 time conv (dilation <i>d</i>), a depthwise 1 × 5 frequency conv, batch norm, a 1 × 1 conv (32 → 64), GELU and a 1 × 1 conv (64 → 32), then adds the skip connection. Code: <a href="dl/model.py"><code>dl/model.py</code></a>.</sub>

**Training.** The network is trained only on clean and benign spectrograms. At each step we add synthetic effects: zero
to two interferers (tones, or noise bands of 20–200 Hz, with SIR from −10 to 30 dB), and harmless gain steps, noise
rises and fading. Training runs for 2 000 steps on crops of 128 windows × 192 bins. Evaluation uses the recordings of the
attack generator, not these synthetic ones. Drifting, intermittent and near-threshold interference never appear in
training.

### Results: 765 development recordings, 22 stations, five folds that leave whole stations out

<table>
<tr>
<td width="46%" align="center"><img src="docs/figures/paper_v5.svg" alt="Interference recordings found at 5 % recording false alarms, by SIR band: gradient boosting alone against version 5." width="100%"><br><sub><b>Fig. 9.</b> Recordings found at 5 % recording false alarms, by SIR.</sub></td>
<td width="54%" valign="top">

| Metric | Boosting | SRNet | **v5** |
|---|--:|--:|--:|
| **Recordings found** | 0.373 | 0.823 | **0.781** |
| ├ short segment | 0.278 | 0.742 | 0.706 |
| ├ whole pass | 0.500 | 0.929 | 0.881 |
| ├ FUNCUBE-1 | 0.216 | 0.846 | 0.819 |
| └ TECHSAT 1B | 0.493 | 0.805 | 0.752 |
| Attacked windows found | 0.409 | 0.878 | 0.837 |
| Window AUC | 0.811 | 0.972 | 0.966 |
| Worst-station false alarms | 1.9 % | ⚠️ 2.4 % | **1.9 %** |
| Evasion: strongest bin | 0.33 | 0.72 | 0.72 |
| Evasion: near threshold | 0.02 | 0.60 | 0.43 |
| Evasion: drifting | 0.43 | 0.50 | 0.52 |
| Evasion: intermittent | 0.13 | 0.13 | 0.12 |

</td>
</tr>
</table>

<sub>Recordings and evasions are counted at 5 % recording false alarms; windows and the worst station at 1 % window false alarms.</sub>

**Why both models are kept.** SRNet alone finds more, but at the worst station its false alarms exceed the 2 % limit.
The average stays below the limit, and v5 passes all four conditions of its [criterion](docs/GATES_PHASE2_V5.md).
Intermittent interference does not improve.

**Cost.** On a PC, full detection takes 11.2 s and 14.1 s on the two samples, against 5.2 s and 7.0 s with v2. Memory
rises from about 600 MiB to 1 100 MiB. No GPU is needed. It has not been measured on the Raspberry Pi 4, whose 1.8 GiB
leave little margin.

> [!WARNING]
> **This is not an independent result.** The averaging rule was chosen on the same stations, after comparing nine
> combinations. The 5 % false-alarm rate is set by the threshold on these recordings, so it cannot be compared with the
> 19.4 % of the held-out run. On a shipped clean sample, v5 flags a faint line that is really in the recording.
> **Next step:** sign it with `eval/lock.py`, then make one locked run on observations never read before.
>
> Try it: `python detect/run_v5.py --obs-dir <folder>` (needs `requirements-dl.txt`). Training and folds: [`dl/README.md`](dl/README.md).

---

<a id="heldout"></a>

## 🎯 Held-out standard attack & evasion

![criterion](https://img.shields.io/badge/criterion-Held--out%20standard%20attack%20%26%20evasion%20%C2%B7%2020%20pts-1f6feb?style=for-the-badge)

```mermaid
flowchart LR
    A["<b>20 Nov</b><br/>selection rule<br/>signed"] --> B["197 SatNOGS<br/>observations<br/>planned"]
    B --> C["<b>145</b> to the<br/>held-out set<br/>(hash-assigned)"]
    C --> D["detectors and<br/>recipes <b>locked</b>"]
    D --> E["<b>9 Dec 23:07 UTC</b><br/>run <b>once</b><br/>no error"]
    E --> F["<b>106</b> evaluated<br/>66 FUNCUBE-1<br/>40 TECHSAT 1B"]
    style D fill:#e6f4ea,stroke:#2ea44f,color:#000
    style E fill:#e6f4ea,stroke:#2ea44f,color:#000
```

The generator drew **2 294 recipes**: 1 918 attacks and 376 clean or benign variants. Intervals are 95 % Wilson intervals.

<table>
<tr>
<td width="52%" valign="top">

**Standard scenario and single attacks (replay v2.1)**

| Metric | Count | Rate |
|---|--:|---|
| **Alarm raised** | 183/183 | **1.000** [0.979, 1.000] |
| ├ replay detected | 178/183 | 0.973 |
| ├ sequence anomaly | 144/183 | 0.787 |
| ├ interference | 70/183 | 0.383 |
| └ all three | 58/183 | 0.317 [0.254, 0.388] |
| Replay inside a pass | 95/97 | 0.979 [0.928, 0.994] |
| Sequence anomaly alone | 94/120 | 0.783 [0.702, 0.848] |
| Interference alone | 139/270 | 0.515 [0.455, 0.574] |
| Interference, SIR grid | 195/450 | 0.433 [0.388, 0.479] |
| **Clean / benign not accepted** | 73/376 | **0.194** [0.157, 0.237] |

</td>
<td width="48%" valign="top">

**Evasion: attacks designed to pass**

| Evasion | v1 | **v2.1** |
|---|--:|--:|
| Near-copy replay (1 byte), named | 134/466 | **430/466** |
| Cross-pass replay, named | 1/25 | 1/25 |
| Cross-pass replay, any alarm | 24/25 | 24/25 |
| Interference, strongest bin | 16/42 | same model |
| Interference, intermittent | 16/46 | same model |
| Interference, drifting | 13/41 | same model |
| Interference, near threshold | 0/33 | same model |

The cost of v2.1 is naming. A sequence anomaly gets its correct name in 0.492 of cases, against 0.717 for v1, but it is detected just as often.

</td>
</tr>
</table>

<a id="false-alarms"></a>

### Where it fails, measured

<table>
<tr>
<td width="55%" align="center"><img src="docs/figures/paper_sir.svg" alt="Detection probability against signal-to-interference ratio on the held-out grid, falling from about 0.8 below 0 dB to almost zero above 20 dB." width="100%"><br><sub>Interference detection by SIR (90 observations, about 45 recordings per point).</sub></td>
<td width="45%" valign="top">

**False alarms by group**

| Group | Not accepted |
|---|---|
| Stations seen in Phase 1 | 17/170 · 10.0 % |
| **New stations** | 56/206 · **27.2 %** |
| FUNCUBE-1 | 61/216 · 28.2 % |
| TECHSAT 1B | 12/160 · 7.5 % |
| **All** | 73/376 · **19.4 %** |

Most false alerts are deletions (30) and timing shifts (23). These are ordinary reception losses that look like an
attack. The analysis was made after the run, and no threshold was changed.

</td>
</tr>
</table>

<a id="redteam"></a>

### 🛡️ Attacking our own system

After the held-out run, we attacked the whole system ourselves and reproduced each attack before and after the fix.
We found **19 weaknesses: 12 are fixed, 3 are reduced and 4 remain open.**

| Attack | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | ❌ 16/16 accepted | ✅ `stale` |
| Cut the end of a pass | ❌ Looked complete | ✅ Incomplete |
| One forged packet with an impossible date | ❌ Receiver crashed | ✅ Rejected, station runs on |
| Delete the station's replay memory | ❌ Old passes accepted | ✅ Refuses to start |
| Edit the date or satellite of a recording | ❌ `accept` | ✅ Not accepted |
| Submit an empty recording | ❌ `accept` | ✅ Not accepted |

The four that remain open are:

- interference hidden inside the signal band, or too weak;
- false alarms at new stations;
- the protection of future updates to the frame archive;
- dependencies that are pinned by version but not by hash.

Details: [`docs/ADVERSARIAL_ANALYSIS.md`](docs/ADVERSARIAL_ANALYSIS.md) · [`docs/SECURITY_CHANGES.md`](docs/SECURITY_CHANGES.md).

<details>
<summary><b>Phase 1 → Phase 2, side by side</b></summary>

| Standard scenario | Phase 1 (n = 110) | Phase 2 (n = 183) |
|---|--:|--:|
| Alarm raised | 1.000 | 1.000 |
| Replay detected | 1.000 | 0.973 |
| Sequence anomaly detected | 0.309 | **0.787** |
| Interference detected | 0.582 | 0.383 |
| All three detected | 0.136 | **0.317** |
| Clean / benign not accepted | 0/44 | 73/376 |

The recordings differ, so this shows the state of the system at each stage and is not a controlled comparison.
Interference detection fell and false alarms rose. That shows how optimistic the small Phase 1 test was.
Of the Phase 1 weaknesses, 4 are solved, 2 are partly solved and 5 remain open (Report Table XIV).

</details>

---

<a id="metrics"></a>

## 📏 Metrics, efficiency & accessibility

![criterion](https://img.shields.io/badge/criterion-Metrics%2C%20efficiency%20%26%20accessibility%20%C2%B7%2010%20pts-1f6feb?style=for-the-badge)

<table>
<tr>
<td width="50%" valign="top">

**Cost of the trust layer, Raspberry Pi 4 (medians)**

| Operation | Cost |
|---|---|
| Seal one frame | 22.8 µs |
| Verify one frame | 26.3 µs |
| Full reception, offline | 33 µs |
| Full reception, live network | 252 µs |
| Derive the pass key | 70 µs, once per pass |
| Envelope | 102 bytes per frame |
| Process memory | 95 MiB |

</td>
<td width="50%" valign="top">

**Detectors**

| Metric | Value |
|---|---|
| Replay latency | first copied frame (0 s) |
| Interference latency | 9 s median, 226 s max |
| Runtime per recording | 28.9 s median (PC) |
| Runtime per recording | 35 and 40 s (Pi 4) |
| Memory | 591 and 617 MiB (Pi 4) |

</td>
</tr>
</table>

The computing time is negligible: 0.015 % of the airtime of a frame. The size is not. The envelope adds 36.6 % of airtime to a
256-byte FUNCUBE-1 frame, and 232 % to a 44-byte TECHSAT 1B beacon.

**Accessibility.** The system runs on CPU only, with open data and open-source software. Everything except the radio bench runs
on a laptop with no purchase, and the detectors also run on a Raspberry Pi 4 with 1.8 GiB of memory. Each alert is a
sentence an operator can read.

---

<a id="reproducibility"></a>

## 📚 Documentation & reproducibility

![criterion](https://img.shields.io/badge/criterion-Documentation%20%26%20reproducibility%20%C2%B7%2010%20pts-1f6feb?style=for-the-badge)

```bash
./setup.sh && make demo                          # offline demonstration
python -m bench.demo_link --sim                  # signed link under attack
python eval/lock.py check --name replay_v21      # models and code are the ones that were tested
python -m pytest -q                              # 399 passed, 4 skipped (11 Dec 2026, Windows)
```

| | |
|---|---|
| 🧪 **Rigour** | Split by observation, with test stations disjoint. Each version's criterion was written in `docs/GATES_PHASE2*.md` *before* its evaluation, then the version was locked and tested once. |
| 🧾 **Traceability** | Every decision, failures included, is in [`docs/PROGRESS.md`](docs/PROGRESS.md). Hardware sessions are in [`docs/BENCH_LOG.md`](docs/BENCH_LOG.md). Charts are redrawn from the result files by a script (`make report`). |
| ❌ **Negative results** | Interference v3, v3.1 and v4, the `jam_v1` detector and replay v2 all failed their criteria, and each failure is reported. |
| 🗂️ **Data** | SatNOGS Network, CC BY-SA 4.0. Raw files are not redistributed: a manifest gives each URL and SHA-256, and a datasheet is in [`data/DATA.md`](data/DATA.md). |
| ⚠️ **Known gap** | Five older locks do not verify on a fresh Linux checkout. The two that cover the tested detectors do verify. |

### Repository map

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

## ⚠️ Limits

- **Evaluation.** Frame results rest mostly on FUNCUBE-1, because only 3 TECHSAT 1B observations had enough frames.
- **False alarms.** One clean or benign recording in five is not accepted. At a new station, it is more than one in four.
- **Interference.** It is found in about half of the cases, and never just below the threshold.
- **Unsigned data.** An unsigned recording cannot be authenticated, and a careful forgery can pass.
- **Trust anchor.** Keys live in software files and cannot be revoked. The link key is shared, so a stolen station can forge frames unless the source signature is enabled.
- **Radio prototype.** We ran one clean pass on a cable with our own modulation. No attack was sent by radio.

**Next steps:** sign v5 and give it one locked run on new data, add a clean reference for each station, send attacks over the
cable with real-time verification, and move the keys to a hardware key store with revocation (Report XI).

<div align="center">

**The practical lesson: sign at the source.**<br>
It costs 102 bytes and 23 µs per frame, and it turns a doubt into a proof.

</div>

---


# 🔧 Details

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
