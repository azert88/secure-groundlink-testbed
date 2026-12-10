# Ground Truth Under Attack: Secure Ground-Link Testbed

TSYP14 Technical Challenge, Track 1, Phase 2. Team: **[team name and members: to fill]**

*Can a stored signal or sequence be authenticated?* **If it was signed when it was sent: yes, and the answer is
deterministic. If not: no. We can only look for evidence of an attack, and we measure how often that works.**

## 1. Summary

A verifiable defence for the downlink of an Earth-observation CubeSat, built on real SatNOGS recordings of FUNcube-1
and TechSat-1B. Two lines of defence:

- **Prevention.** Every frame is signed and counted at the source; the station rejects forged, replayed, late or
  altered frames and keeps a tamper-evident log of each decision.
- **Detection.** For unsigned recordings, detectors for replay, sequence anomalies and narrowband interference give
  one verdict per recording (accept, flag or quarantine) with a reason in plain words.

| Held-out result (145 observations, run once, detectors locked beforehand) | Value [95 % interval] |
|---|---|
| Replay inside a pass detected | 95/97 = 97.9 % [92.8, 99.4] |
| Replay with one byte changed (not seen in design of v1) detected by v2.1 | 430/466 = 92.3 % [89.5, 94.4]; v1: 28.8 % |
| Standard combined attack raises an alarm | 183/183 = 100 % [97.9, 100] |
| All three attacks of the standard scenario identified together | 58/183 = 31.7 % [25.4, 38.8] |
| Interference detected | 139/270 = 51.5 % [45.5, 57.4] |
| **False alarms** (clean and benign recordings not accepted) | 73/376 = 19.4 % [15.7, 23.7] |

Source: `eval/out/holdout_p2/report.md`.

## 2. Threat model and segment analysis

| Segment | Role | In scope | Trust assumption |
|---|---|---|---|
| Space (satellite) | produces and signs frames | signing step, emulated on a Raspberry Pi | the source and its key are trusted |
| Downlink | radio or network | **yes**: attacker can listen, record, jam, delay, inject, drop | not trusted |
| Ground station | receives, verifies, detects, logs | **yes**: junk input, edited files, swapped models, stolen key | partly trusted |
| Data user | reads verdicts and provenance | receives the verdict and its reason | not modelled |

| Attack | How | On the signed link | On an unsigned recording (held-out) |
|---|---|---|---|
| **Jamming** | noise or a tone over the downlink | cannot be prevented; missing frames are reported | interference detected 51.5 % |
| **Spoofing** | forged frames imitate the satellite | rejected: `bad_tag` | sequence anomaly detected 78.3 % |
| **Meaconing** | record the real signal, send it later | rejected: `rollback` if the pass was seen, `stale` if it was jammed and held back | cross-pass replay raises an alarm 24/25 |
| **Frame replay** | send a valid old frame again | rejected: `replay` | 97.9 % inside a pass |

Replay is modelled on downlink frames; no uplink command channel is modelled.

Attacks on the station itself are covered in section 6. Confidentiality is not a goal: the telemetry is public.

## 3. Architecture and trust anchor

```text
 satellite (pib)                 channel                      ground station (pia)
 ┌───────────────┐   radio (bench) or UDP    ┌────────────────────────────────────────────┐
 │ frame         │ ───────────────────────▶  │ 1. verify tag, counter, epoch, age, end    │
 │ + counter     │      attacker: replay,    │ 2. chained decision log                    │
 │ + time        │      forge, drop, delay   │ 3. signed locks verified, then detectors   │
 │ + HMAC tag    │                           │ 4. verdict: accept / flag / quarantine     │
 └───────────────┘                           └────────────────────────────────────────────┘
```

| Mechanism | What it guarantees | Code |
|---|---|---|
| HMAC-SHA256 envelope, 102 bytes per frame | a forged or modified frame is rejected | `trust/envelope.py` |
| Counter and hash chain | replayed or spliced frames are rejected | `trust/envelope.py` |
| One key per pass (HKDF) and epoch number | an earlier pass cannot be replayed | `trust/session_keys.py` |
| 300 s freshness window | a jammed, recorded pass cannot be sent later | `bench/link_signed.py` |
| End-of-pass marker, optional Ed25519 source signature | a cut pass shows as incomplete; a stolen station key cannot sign as the source | `trust/pass_end.py` |
| Chained decision log | an edited, deleted or reordered log line is located | `trust/provlog.py` |
| Ed25519-signed locks over models, thresholds and code | detectors refuse to run if anything changed | `eval/lock.py`, `trust/manifest.py` |

**Trust anchor:** software (keys in owner-only files, a pinned public key). The challenge rules accept a software
anchor. There is no secure element and no key revocation.

## 4. Signal processing

Common front end for every recording, then one-second audio windows (0.5 s step) with Welch spectra. Per window: peak-to-median
level, peak width, peak persistence, deviation from the recording median, spectral flatness, spectral entropy,
spectral kurtosis and occupied bandwidth. Each is compared with a clean template **of the satellite**, learned on
training data only, and with the rest of the same recording, so that a gain change cancels out. A line screen looks
for a persistent narrow line. Code: `detect/features.py`, `detect/interference_det.py`, `detect/line_screen.py`.

On the radio bench, the receiver estimates the carrier offset from a pilot tone and rebuilds the audio for the same
detectors (`bench/dsp.py`).

## 5. Detection

| Detector | Method | Explains itself with |
|---|---|---|
| Replay | SHA-256 history of frames; counter against reception time. v2.1 also matches near copies | which frame was copied and the time shift |
| Sequence | counter order, timing, byte profile learned on normal passes | the counter or field that broke |
| Interference | gradient boosting on the window features, calibrated; threshold for at most 1 % false-alarm windows on development data, station held out | the feature that stands out, frequency and width |
| Fusion | rules over all evidence | one verdict, confidence, reasons |

Rigour: split by observation with test stations disjoint from training stations; no threshold set on test data; each
Phase 2 version's pass criterion written before its evaluation; versions that failed their criterion are
reported as failed (replay v2, interference v3 and v3.1, sequence v2).

### 5.1 In development: a deep interference detector

After the held-out run we trained a small convolutional network and averaged its score with the gradient boosting.
Development data only, cross-validation with whole stations held out (765 recordings, 22 stations):

| Metric | Deployed method | With the network |
|---|---|---|
| Interference recordings found, at 5 % recording false alarms | 37.3 % | **78.1 %** |
| Attacked windows found, at 1 % window false positives | 40.9 % | **83.7 %** |
| Worst-station window false alarms | 1.9 % | 1.9 % |
| Evasion just below threshold | 2 % | 43 % |
| Evasion, intermittent | 13 % | 12 % |

It passed a pass criterion written beforehand, but **this is not an independent result**: the way of combining the two
models was chosen on the same stations. It is unsigned, was not part of the held-out run, is not the default, and has
not run on the Raspberry Pi. It needs one locked run on new observations. Source: `eval/out/v5/report.md`.

## 6. Adversarial validation and response

### 6.1 Held-out evaluation

The rule was written before the data existed (all eligible November 2026 SatNOGS observations of NORAD 39444 and
25397). 197 observations were downloaded and hash-checked; a hash of the observation id sent 145 to the held-out set.
2,294 attack recipes were generated with a fixed seed before any detector ran. Script, configuration and recipes were
signed, then the run executed once (9 December 23:07 UTC).

| Evasion, never trained on | Detected |
|---|---|
| Near-copy replay (one byte changed) | 92.3 % (v2.1), 28.8 % (v1) |
| Cross-pass replay | named replay 1/25; some alarm 24/25 |
| Interference, drifting | 31.7 % |
| Interference, intermittent | 34.8 % |
| Interference, in the strongest signal bin | 38.1 % |
| Interference, just below threshold | **0 %** (0/33) |

v2.1 names a sequence attack correctly less often than v1 (49.2 % against 71.7 %) while detecting it as often.

False alarms by station: 10.0 % on stations seen in Phase 1, 27.2 % on new stations. Two new stations give 35 of the
73 false alarms (described after the run; no threshold was changed).

### 6.2 We attacked our own system

After the held-out run we reviewed the whole system as an attacker and reproduced what we found
([`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md)). Of 19 findings: **12 fixed, 3 reduced, 4 open**
([`SECURITY_CHANGES.md`](SECURITY_CHANGES.md), one test per fix).

| Attack we reproduced | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | accepted | `stale` |
| Cut the end off a pass | looked complete | `complete: false` |
| One forged packet with an impossible date | receiver crashed | rejected, station keeps running |
| Edit the date or satellite id of a recording to hide a replay | `accept` | not accepted |
| Submit an empty recording | `accept` | not accepted |

The last two apply to the hardened entry point `detect/run_secure.py`; the held-out numbers above are for the locked
detectors without it. Its three optional content warnings (`--strict`) have **no measured false-alarm rate yet**.

Still open: interference that hides inside the signal band or stays weak; false alarms on new stations; protection of
future updates to the frame archive; hash-pinned dependencies.

### 6.3 Response

| Verdict | Meaning | Operator action |
|---|---|---|
| `bad_tag` | forged or damaged packet | keep the log; many in a row means injection |
| `replay`, `rollback`, `stale` | old data sent again | keep the log; if everything is stale, check the clock |
| missing frames, incomplete pass | lost or removed | compare with another station; consider jamming |
| `bad_signature` | end of pass not from the source | distrust the pass; rotate keys |
| `quarantine` | evidence of attack | do not use the data; keep it unchanged |
| `flag` | needs a person | read the reasons |

Data is quarantined, never deleted: deleting automatically would let an attacker erase evidence.

## 7. Metrics and efficiency

| Metric | Value | Where measured | Source |
|---|---|---|---|
| Detection and false alarms | section 1 and 6 | held-out set | `eval/out/holdout_p2/report.md` |
| Detection latency, replay | at the first copied frame | Phase 1 test split | `eval/results.md` |
| Detection latency, interference model | median 9 s (max 226 s); line screen decides at end of pass | Phase 1 test split | `eval/results.md` |
| Runtime per recording | 35 to 40 s (replay v1) | Raspberry Pi 4, single runs | `docs/BENCH_LOG.md` |
| Peak memory, detector | about 590 to 620 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |
| Sign one frame / verify one frame | 22.8 µs / 26.3 µs (median) | Raspberry Pi 4, 5000 frames | `docs/BENCH_LOG.md` |
| Full reception of one frame | 33 µs (median) | Raspberry Pi 4, offline benchmark | `docs/BENCH_LOG.md` |
| CPU cost against airtime | 0.015 % | bench link | `docs/BENCH_LOG.md` |
| Size overhead | +102 bytes per frame: +36.6 % airtime on 256-byte frames | bench link | `docs/BENCH_LOG.md` |
| Peak memory, link process | about 95 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |

**Accessibility and cost.** CPU only, no GPU, open data, open-source dependencies. Everything except the radio bench
runs on a laptop with no purchase. The detector runs on a Raspberry Pi 4 with 1.8 GiB of memory. Each alert is a
sentence an operator can read.

## 8. Prototype

| Level | What runs | Command or evidence |
|---|---|---|
| Laptop, no hardware | signed link: 7 attack scenarios and 4 protections, about 15 s | `python -m bench.demo_link --sim` |
| Laptop, no hardware | attack a real recording, then detect, 1 to 2 minutes | `python scripts/demo.py` |
| Laptop | presentation interface with recorded sessions | `python -m demo.server` |
| Two Raspberry Pi 4 and a PC attacker, network | clean, replay inside pass, forged frame, dropped frames, old pass: **all 5 as expected**; a clean pass also through a phone hotspot (16/16) | `docs/BENCH_LOG.md`, 2026-12-10 |
| Two Raspberry Pi 4, two ADALM-PLUTO, wired cable | a recording sent by radio and judged on the received signal | operator-reported, see below |

**Radio bench** (operator-reported; **not yet entered in `docs/BENCH_LOG.md`**): 433.92 MHz, wired, no antenna;
carrier offset 1,031 Hz; noise floor -77.1 dBFS against a clean in-band median of -55.0 dBFS. The clean recording was
accepted; a 2,800 Hz tone injected at 0 dB SNR was quarantined. **Negative result:** the reference decoder recovers 4
packets from the original audio, 2 after re-encoding and 0 over the radio chain, so no frame was decoded end to end
over radio. The transmit level is limited in software only (-40 dB, decision P2-42).

The network test used the link as it was before the protections of section 6.2; those are tested on a laptop and have
**not yet been re-run on the Raspberry Pis**.

## 9. Limits

1. False alarms are high on stations the system has not seen (27.2 %).
2. Interference detection is partial, and 0 % just below the threshold (section 5.1: a candidate improves this on
   development data; not yet confirmed).
3. Only 3 of 78 TechSat-1B held-out observations had enough frames for frame attacks.
4. Unsigned data cannot be authenticated; a careful forgery can pass.
5. A shared link key: a stolen station can forge frames unless the source signature is used.
6. No frame decoded end to end over radio.
7. Software trust anchor, no revocation.
8. Replay v2.1 was designed after seeing development data; the held-out run is its first independent test.

## 10. Reproducibility

- Pinned dependencies (`requirements.txt`, Python 3.11 to 3.14); `./setup.sh && make demo`.
- Signed locks: `python eval/lock.py check --name replay_v21`.
- Tests: `python -m pytest -q`.
- Every decision, including failed ones: [`PROGRESS.md`](PROGRESS.md).
- Data: SatNOGS recordings (CC BY-SA 4.0). Raw files are not redistributed; manifests with URLs and SHA-256 are.
  The dataset tables are rebuilt with the steps in [`../README.md`](../README.md) section 5.2. The link demo does not
  need them: it uses the committed sample frames.
