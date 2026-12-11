<div class="cover">
<p class="kicker">TSYP14 Technical Challenge · Track 1 · Phase 2 report</p>
<h1>Ground Truth Under Attack</h1>
<p class="sub">A secure satellite ground link: <b>sign</b> what you can, <b>detect</b> what you can't, <b>log</b> what happened.</p>
<p class="team"><b>Team BOUZWIN</b> · IEEE SUP'COM SB · GRSS/AESS joint chapter · December 2026</p>
</div>

## 1. Summary

Farmers, insurers and disaster teams act on satellite data. If that data is replayed or forged on its way down, the
pipeline keeps running and nobody notices. We built a defence for that link, tested it on real recordings of two
satellites (FUNcube-1 and TechSat-1B), and ran it between two Raspberry Pi, over a network and by radio.

> **Can a stored signal or sequence be authenticated?**<br>
> **If it was signed when it was sent: yes**, as long as the key stays secret. **If not: no.** We can only look for
> evidence of an attack, and we measure how often we find it.

<table class="tiles">
<tr>
<td><span class="big">16/16</span><br>signed frames accepted over a real radio link; 16/16 rejected when replayed</td>
<td><span class="big">183/183</span><br>combined standard attacks raised an alarm</td>
<td><span class="big">92.3 %</span><br>of disguised replays found (28.8 % with our Phase 1 detector)</td>
<td class="weak"><span class="big">19.4 %</span><br>false alarms: our main weakness</td>
</tr>
</table>
<p class="source">Tile 1: bench, 11 December, one pass on a cable. Tiles 2 to 4: held-out test on 106 new observations, detectors
signed beforehand, run once.</p>

**What Phase 2 added to Phase 1**

- A **hardware prototype**: two Raspberry Pi 4, two ADALM-PLUTO radios, and a PC that plays the attacker (section 7).
- A **replay detector that resists disguise**, and an **independent held-out test** with 376 clean or benign recordings,
  against 44 in Phase 1 (section 5).
- An **attack on our own system**: 19 weaknesses found, 12 fixed, 3 reduced, 4 open (section 6).
- **Stronger provenance**: one key per pass, freshness, end-of-pass marker, tamper-evident log (section 3).

### Where each criterion is answered

| Phase 2 criterion | Points | Section | In one line |
|---|---|---|---|
| End-to-end functional prototype | 20 | 7 | signed frames between two Raspberry Pi, by radio and under live attack on a network; one command on a laptop |
| Provenance / security control | 15 | 3 | signed frames, per-pass keys, tamper-evident log, signed models |
| Processing and local detection | 15 | 4 | spectral features and frame checks, calibrated scores, CPU only |
| Held-out standard attack and evasion | 20 | 5, 6 | one locked run on unseen data, then we attacked ourselves |
| Metrics, efficiency and accessibility | 10 | 8 | detection, false alarms, latency, memory, security overhead |
| Documentation and reproducibility | 10 | 11 | pinned dependencies, signed locks, every decision logged |
| Pitch and technical questions | 10 | live | 7-minute script and expected questions in [`PITCH.md`](PITCH.md) |

## 2. Threat model and segment analysis

| Segment | Role | In scope | Trust assumption |
|---|---|---|---|
| Space (satellite) | produces and signs frames | signing step, emulated on a Raspberry Pi | the source and its key are trusted |
| Downlink | radio or network | **yes**: the attacker can listen, record, jam, delay, inject, drop | not trusted |
| Ground station | receives, verifies, detects, logs | **yes**: junk input, edited files, swapped models, stolen key | partly trusted |
| Data user | reads verdicts and provenance | receives the verdict and its reason | not modelled |

<figure>
<img class="arch" src="figures/architecture.svg" alt="The satellite signs each frame; an attacker sits on the downlink; the ground station prevents, detects and records.">
<figcaption><b>Figure 1.</b> Three layers on one link: prevention for signed frames, detection for unsigned recordings,
evidence for both.</figcaption>
</figure>

### Who can attack

| Attacker | Can do | Covered |
|---|---|---|
| Radio only, near the station | jam, replay, forge, record and delay | signed link: yes, except jamming; unsigned: partly |
| Touches files or packets after reception | edit, rename, drop, backdate | signed streams: yes; raw folders: through `run_secure.py` |
| Knows our code and thresholds | tune an attack until it passes | **not tested with an optimising attacker** |
| Contributes data (volunteer stations) | poison the archive or the training data | only because archive and models are frozen |
| Controls a station or holds the key | forge valid frames | only with the optional source signature |

### Four attacks, and what happens to each

| Attack | How | On the signed link | On an unsigned recording (held-out) |
|---|---|---|---|
| **Jamming** | noise or a tone over the downlink | cannot be prevented; missing frames are reported | interference detected 51.5 % (SNR grid: 43.3 %) |
| **Spoofing** | forged frames imitate the satellite | rejected: `bad_tag` | sequence anomaly detected 78.3 % (6 subtypes; forged frames alone not measured separately) |
| **Meaconing** | record the real signal, send it later | rejected: `rollback` if the pass was seen, `stale` if it was jammed and held back | cross-pass replay raises an alarm 24/25, named as replay 1/25 |
| **Frame replay** | send a valid old frame again | rejected: `replay` | 97.9 % inside a pass |

We model replay on downlink frames; no uplink command channel is modelled. Confidentiality is not a goal: the telemetry
is public. The full analysis is in [`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md).

## 3. Architecture, trust anchor and provenance

Every frame carries an HMAC tag, a counter and a timestamp. The station checks them **before** anything else looks at
the data, and a rejected frame never changes the receiver's state.

| Mechanism | What it guarantees | Since | Code |
|---|---|---|---|
| HMAC-SHA256 envelope, 102 bytes per frame | a forged or modified frame is rejected | Phase 1 | `trust/envelope.py` |
| Counter and hash chain | replayed or spliced frames are rejected | Phase 1 | `trust/envelope.py` |
| Ed25519-signed locks over models, thresholds and code | detectors refuse to run if a locked file changed | Phase 1 | `eval/lock.py`, `trust/manifest.py` |
| One key per pass (HKDF) and epoch number | an earlier pass cannot be replayed | **Phase 2** | `trust/session_keys.py` |
| 300 s freshness window | a jammed, recorded pass cannot be sent more than 300 s later (network link) | **Phase 2** | `bench/link_signed.py` |
| End-of-pass marker, optional Ed25519 source signature | a cut pass shows as incomplete; a stolen station key cannot sign as the source | **Phase 2** | `trust/pass_end.py` |
| Chained decision log | an edited, deleted or reordered line is located | **Phase 2** | `trust/provlog.py` |

**Trust anchor.** Software: keys in owner-only files and a pinned public key. The challenge accepts a software or
emulated anchor. There is no secure element and no key revocation.

**The log, tested on the real one.** The station Pi wrote 155 chained lines during the attack runs of 11 December.
We checked the original, then two damaged copies:

| Log | Verdict of `python -m trust.provlog` |
|---|---|
| original, 155 lines | `intact` |
| line 20 edited | `ALTERED: line 20 does not match the chain (19 lines before it are intact)` |
| line 20 deleted | `ALTERED: line 20 does not match the chain (19 lines before it are intact)` |

**Limits of the log.** Lines cut from the very end are not noticed by the chain alone, and anyone who holds the link key
can rewrite it.

## 4. Signal processing and local detection

The SatNOGS recordings carry no signature, so a second layer looks for evidence in the signal and in the frames. It runs
on one recording at a time, on a CPU, and never reads a label.

### From audio to features

1. One common front end prepares the audio and cuts it into one-second windows every 0.5 s.
2. A Welch spectrum is computed per window.
3. Each window gives features of its **spectral occupancy**: peak-to-median level, peak width, peak persistence,
   flatness, entropy, kurtosis and deviation from the recording median.
4. Each feature is compared with a clean template **of the satellite**, learned on training data only, and with the rest
   of the same recording, so that a gain change cancels out.
5. A separate line screen looks for a narrow line that persists through the pass.

The demodulated frames go through **sequence analysis**: the same bytes seen twice, counters that go back, reception times
that do not match the counter.

| Detector | Method | What the operator reads |
|---|---|---|
| Replay | SHA-256 history of frames; counter against reception time; v2.1 also matches near copies | which frame was copied and the time shift |
| Sequence | counter order and timing learned on normal passes | the counter or the timing that broke |
| Interference | gradient boosting on the window features | the frequency, the width and the feature that stands out |
| Fusion | rules over all evidence | one verdict (accept, flag, quarantine), a confidence and the reasons |

<figure>
<img class="spec" src="kali_test/15080917_standard.spectrogram.png" alt="Spectrogram of a recording before and after an attack: a bright horizontal line near 2.8 kHz and seven outlined replayed segments appear.">
<figcaption><b>Figure 2.</b> A real TechSat-1B recording before and after the standard attack: a tone near 2.8 kHz
(bright line) and seven replayed segments (green, marked from the truth file for this figure). The detector
quarantined it, finding the replay and the tone. It missed the third attack, one forged frame.</figcaption>
</figure>

The station's own words for that recording: *"same bytes as frame … of this pass (+24 s) … 7 frame(s) share this
shift"* and *"narrowband interference: strongest line at 2812 Hz is 26.9 dB above the band median (clean passes: 4.8 dB),
23 Hz wide"*.

### Does the learned model earn its place?

<div class="keep">

Phase 1 test stations, never used for training:

| Interference detector | Window AUC | Windows found at 1 % false positives |
|---|---|---|
| Energy threshold (baseline) | 0.529 | 3.3 % |
| Peak-to-median threshold (baseline) | 0.796 | 16.1 % |
| Gradient boosting, version 1 | 0.844 | 56.4 % |
| **Gradient boosting, version 2 (deployed)** | **0.864** | **58.0 %** |

</div>

The last column is read on the test curve, to compare methods. At its own threshold, version 1 gave 34 to 36 % false
positives on new stations. Version 2 was built after that diagnosis; it gave 0.14 to 0.16 %, with 48.4 % of attacked
windows found.

**Calibrated confidence.** Scores are turned into probabilities with isotonic calibration, chosen over Platt scaling on
cross-validated Brier score. The window calibration error fell from 0.164 (version 1) to 0.056 (version 2) on the Phase 1
test. The confidence of a **whole recording** is less reliable: its error was 0.168 on development data. This remains
open, and we did not measure it on the held-out set.

**Rigour.** Split by observation, never by window. No threshold set on held-out data. Each new Phase 2 version had its
pass criterion written before its evaluation, and versions that failed are reported as failed (section 9).

## 5. Held-out standard attack and evasion

### The protocol

<table class="steps">
<tr>
<td><b>1. Rule first</b><br>Signed on 20 November, before any held-out download: the eligible November 2026 SatNOGS
observations of both satellites.</td>
<td><b>2. Blind split</b><br>197 observations planned. A hash of each id sent <b>145</b> to the held-out set. All were
downloaded and hash-checked.</td>
<td><b>3. Attacks drawn</b><br>2,294 recipes: 1,918 attacks, 376 clean or benign. Fixed seed, no detector run yet.</td>
<td><b>4. Sign, then run</b><br>Script, configuration and recipes locked. <b>One run</b>, 9 December, 23:07 UTC, 0 errors.</td>
</tr>
</table>

**What was really evaluated: 106 of the 145 observations** (66 FUNcube-1, 40 TechSat-1B; 34 station numbers). The others
were left out by the Phase 1 rules, applied unchanged: quality checks, and at most the first 40 good TechSat-1B passes.
Frame attacks need enough decoded frames, so they rest on 60 observations, 57 of them FUNcube-1. The observations are
new, but 170 of the 376 clean and benign recordings come from stations already seen in Phase 1: we report both groups.

The standard scenario is the one of the brief: replay 5 to 20 valid frames, inject one sequence anomaly, add narrowband
interference at a level the detector does not know. By a reduction written before the run, 5 of the 10 recipes per
observation were run for this scenario and for the SNR grid.

### Detection

<figure>
<img src="figures/detection.svg" alt="Detection rates on the held-out set: replay attacks 92 to 100 percent, sequence 78 percent, interference 51 percent, interference evasions 0 to 38 percent.">
<figcaption><b>Figure 3.</b> Share of attacks detected on the held-out set, replay v2.1. Whiskers are 95 % intervals.</figcaption>
</figure>

| Held-out result | Count | Rate [95 % interval] |
|---|---|---|
| **Standard combined attack raises an alarm** | 183/183 | **100 %** [97.9, 100] |
| … its replay found | 178/183 | 97.3 % |
| … its sequence anomaly found | 144/183 | 78.7 % |
| … its interference found | 70/183 | 38.3 % |
| … all three found together | 58/183 | 31.7 % [25.4, 38.8] |
| Replay inside a pass | 95/97 | 97.9 % [92.8, 99.4] |
| Sequence anomaly alone | 94/120 | 78.3 % [70.2, 84.8] |
| Interference alone | 139/270 | 51.5 % [45.5, 57.4] |
| Interference, SNR grid from -10 to 35 dB | 195/450 | 43.3 % [38.8, 47.9] |
| **False alarms** (clean and benign recordings not accepted) | 73/376 | **19.4 %** [15.7, 23.7] |

Every standard attack raises an alarm mainly because its replay is nearly always found. Read that 100 % together with the
19.4 % of false alarms and the 31.7 % of complete identification.

### Evasion: attacks designed to pass

| Evasion | Phase 1 detector | Phase 2 detector |
|---|---|---|
| **Replay disguised by changing one byte** | 134/466 = 28.8 % | **430/466 = 92.3 %** [89.5, 94.4] |
| Replay from another pass, named as replay | 1/25 | 1/25 |
| Replay from another pass, any alarm | 24/25 | 24/25 |
| Interference hidden in the strongest part of the signal | 16/42 = 38 % | same detector |
| Interference, intermittent | 16/46 = 35 % | same detector |
| Interference, drifting in frequency | 13/41 = 32 % | same detector |
| Interference just below threshold | **0/33** | same detector |

The disguised replay was our clearest Phase 1 failure. Version 2.1 fixes it on data it had never seen. The price: it gives
a sequence attack its correct name less often than version 1 (49.2 % against 71.7 %), while detecting it as often.

<figure>
<img src="figures/snr_grid.svg" alt="Interference detection by strength: 74 to 87 percent from minus 10 to 0 dB, 51 to 58 percent from 5 to 15 dB, 16 percent at 20 dB and near zero above.">
<figcaption><b>Figure 4.</b> Interference found on the held-out SNR grid (90 observations, about 45 recordings per point).
The band is the 95 % interval. Above 20 dB, interference is almost never found.</figcaption>
</figure>

### False alarms, our main weakness

<figure>
<img src="figures/false_alarms.svg" alt="False alarms: 10 percent on stations seen before, 27 percent on new stations, 19 percent overall.">
<figcaption><b>Figure 5.</b> Clean and benign recordings that were not accepted.</figcaption>
</figure>

The Phase 1 test gave 0 false alarms in 44 recordings, which could only promise a rate below about 8 %. The larger test
shows the real problem: **stations the system has never heard**. Two new stations alone give 35 of the 73 false alarms.
The rate is 28.2 % for FUNcube-1 and 7.5 % for TechSat-1B, whose held-out recordings rarely carry enough frames to check.
The most frequent false alerts are missing frames and timing shifts: ordinary reception problems that look like an
attack. This analysis was made after the run; no threshold was changed.

## 6. Adversarial validation and response

After the held-out run we reviewed the whole system as an attacker and reproduced what we found.

<table class="tiles">
<tr>
<td><span class="big">19</span><br>weaknesses found</td>
<td><span class="big">12</span><br>fixed</td>
<td><span class="big">3</span><br>reduced</td>
<td class="weak"><span class="big">4</span><br>still open</td>
</tr>
</table>

| Attack we reproduced | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | 16/16 accepted | rejected: `stale` |
| Cut the end off a pass | looked complete | reported incomplete |
| One forged packet with an impossible date | **receiver crashed** | rejected, station keeps running |
| Delete the receiver's replay memory | old passes accepted again | receiver refuses to start |
| Edit the date or satellite id of a recording to hide a replay | `accept` | not accepted |
| Submit an empty recording | `accept` | not accepted |

The last two apply to the hardened entry point `detect/run_secure.py`. The held-out numbers are for the locked detectors
without it. Its three optional content warnings have **no measured false-alarm rate yet**. Still open: interference that
hides inside the signal or stays weak; false alarms on new stations; protection of future updates to the frame archive;
hash-pinned dependencies. Details: [`SECURITY_CHANGES.md`](SECURITY_CHANGES.md).

### Response: what the operator does

| The station says | Meaning | Operator action |
|---|---|---|
| `bad_tag` | forged or damaged packet | keep the log; many in a row means injection |
| `replay`, `rollback`, `stale` | old data sent again | keep the log; if everything is stale, check the clock |
| missing frames, incomplete pass | lost or removed | compare with another station; consider jamming |
| `bad_signature` | end of pass not from the source | distrust the pass; rotate keys |
| `quarantine` | evidence of attack | do not use the data; keep it unchanged |
| `flag` | needs a person | read the reasons |

Data is quarantined, never deleted: deleting automatically would let an attacker erase evidence.

## 7. The end-to-end prototype

<figure>
<img src="figures/bench.svg" alt="The satellite Raspberry Pi seals frames. They reach the station Raspberry Pi by a radio path of two ADALM-PLUTO on a cable, or by a network path through a PC that attacks them.">
<figcaption><b>Figure 6.</b> The bench. The two paths carry the same signed envelopes and were tested separately.</figcaption>
</figure>

| Level | What runs | Result | Evidence |
|---|---|---|---|
| Laptop, no hardware | signed link: a clean pass, 6 attack scenarios, 4 protections | all as expected | `python -m bench.demo_link --sim` |
| Laptop, no hardware | attack a real recording, then detect it | replay and tone found, both clean samples accepted | `python scripts/demo.py` |
| Two Raspberry Pi and a PC attacker, network | 5 scenarios with the Phase 2 protections | section 7.1 | `docs/BENCH_LOG.md` |
| Two Raspberry Pi, two ADALM-PLUTO, cable | 16 signed frames by radio | section 7.2 | `docs/BENCH_LOG.md`, `eval/out/radio_link/` |

### 7.1 Signed link under live attack

On 11 December we ran the link with the protections of section 6 on both Raspberry Pi. The frames are the 16 frames of a
real FUNcube-1 pass; the PC in the middle attacks them while they travel.

| Pass | What the attacker did | Accepted | Rejected or reported |
|---|---|---|---|
| 1 | nothing | 16/16 | complete |
| 2 | sent three frames again | 16/16 | 3 × `replay` |
| 3 | sent a modified copy of one frame | 16/16 | 1 × `bad_tag` |
| 4 | removed two frames | 13 | 3 missing, pass incomplete: **one more than the attack removed** |
| 5 | sent the previous pass again | 15 | 15 × `rollback`, pass incomplete: **one frame lost** |
| 6 | removed two frames (repeat of pass 4) | 14 | 2 missing, pass incomplete |
| 7 | sent the previous pass again (repeat of pass 5) | 16/16 | 16 × `rollback`, complete |

**No attack frame was accepted in any pass.** In passes 4 and 5 one genuine frame was lost without any attack; the cause
is not established. The station reported both passes as incomplete, as it should, and we repeated them. Two earlier
attempts at the clean pass received nothing at the station and are not counted. The `stale` rule was tested on a laptop,
not on the Raspberry Pi. A first campaign on 10 December, before these protections, gave the expected result in all five
scenarios, and a clean pass through a phone hotspot gave 16/16.

<figure>
<img class="shot" src="figures/demo_ui_replay.png" alt="Demo interface: frames 4, 5 and 6 re-sent by the attacker are rejected as replays; 16 genuine frames accepted.">
<figcaption><b>Figure 7.</b> The demo interface, replaying the 10 December session between the two Raspberry Pi (network,
no radio). Frames 4, 5 and 6, sent again by the attacker, are rejected; the 16 genuine ones are accepted.</figcaption>
</figure>

### 7.2 Signed link by radio

On 11 December the satellite Pi sealed the same 16 frames. Its ADALM-PLUTO sent them once, at 433.92 MHz, on our own
2-FSK link at 9,600 bit/s, through an SMA cable with no antenna.

<figure>
<img src="figures/radio_link.svg" alt="Received level against time: transmitter start-up spikes, then sixteen bursts well above the noise floor, numbered 0 to 15.">
<figcaption><b>Figure 8.</b> The station's capture. Each block is one signed frame, decoded and accepted. The spikes
appear when the transmitter starts; we did not measure their cause.</figcaption>
</figure>

| Check | Result |
|---|---|
| Signed frames decoded and accepted | **16/16**, identical byte for byte to what was sent |
| Same capture presented a second time | **16/16 rejected**: `rollback` |
| Received level / noise floor in the link band | -54.3 / -79.0 dBFS |
| Carrier offset between the two radios | 1,173 Hz, corrected by the receiver |
| Transmit gain | -60 dB, under a software limit of -40 dB |

**How we got there.** The first test, with unsigned frames, put only 8 of 16 on air because the file length did not fit
the radio's block size. The station decoded all 8. With the file corrected, 16/16 arrived intact. Both tests are in the
bench log.

**Limits.** One clean pass on a clean cable. The attacks were not sent by radio: the replay was made by presenting the
capture again. Frames were sealed before and verified after the transmission, not in real time, and the freshness check
was not used on this path.

### 7.3 An unsigned recording by radio

On 9 December we also sent 40 s of a TechSat-1B recording, with a 2,800 Hz tone added, through the two radios. The
detector, run later on the **received** signal, quarantined it and placed the line at 2,789 Hz. **Negative result:** the
reference decoder (gr-satellites) recovered **no frame** of the satellite's original signal after the radio path, and we
did not find out why.

**Safety.** Cable only, never an antenna. Each transmission lasts at most 20 s and needs the operator's written
confirmation (rule since 11 December). There is no fixed attenuator: the power limit is enforced in software
(`bench/safety.py`) and the gain is reset after each use.

## 8. Metrics, efficiency and accessibility

The cost of signing, measured on a Raspberry Pi 4:

<table class="tiles">
<tr>
<td><span class="big">22.8 µs</span><br>to sign a frame</td>
<td><span class="big">26.3 µs</span><br>to verify it</td>
<td><span class="big">0.015 %</span><br>of the frame's airtime spent computing</td>
<td class="weak"><span class="big">+102 B</span><br>per frame: +36.6 % airtime (FUNcube-1)</td>
</tr>
</table>

| Required metric | Value | Where measured | Source |
|---|---|---|---|
| Detection quality, false alarms | section 5 | held-out set | `eval/out/holdout_p2/report.md` |
| Detection latency, replay | at the first copied frame | Phase 1 test | `eval/results.md` |
| Detection latency, interference | median 9 s, maximum 226 s; line screen decides at end of pass | Phase 1 test | `eval/results.md` |
| Runtime per recording | 35 to 40 s (replay v1) | Raspberry Pi 4, single runs | `docs/BENCH_LOG.md` |
| Memory, detector | about 590 to 620 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |
| Memory, signed link | about 95 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |
| Receive and check one frame, offline benchmark | 33 µs median | Raspberry Pi 4 | `docs/BENCH_LOG.md` |
| Receive and check one frame, live network run | 252 µs median, 103 frames | Raspberry Pi 4 | `docs/BENCH_LOG.md`, 11 December |
| Security overhead | 102 bytes per frame | by design | `trust/envelope.py` |

The overhead is heavy for very small frames: a 44-byte TechSat-1B frame more than triples in size. The live figure is
about eight times the offline one; we did not measure why. Both are far below the one second between two frames.

**Accessibility and cost.** CPU only, no GPU, open data, open-source dependencies. Everything except the radio bench runs
on a laptop with no purchase, and the detector runs on a Raspberry Pi 4 with 1.8 GiB of memory. Each alert is a sentence
an operator can read.

## 9. From Phase 1 to Phase 2

Phase 1 delivered the detectors, the signed envelope, the dataset and a list of measured weaknesses. Phase 2 worked
through that list.

| Phase 1 weakness | What we did in Phase 2 | Status |
|---|---|---|
| A replay with one byte changed escapes (named 0/133) | replay v2.1 | **solved**: 92.3 % held-out |
| No key management | one key per pass, anti-rollback, freshness | **solved** in software; no revocation |
| Small test: 11 observations, 5 stations | held-out test on 106 observations | **solved** |
| Interference v2 was built after reading the Phase 1 test | independent held-out run | **solved**: 51.5 %, reported as it is |
| Attacks exist only as digital files | Raspberry Pi and radio bench | **partly**: clean pass by radio, attacks by network |
| No attacker who adapts | one-byte evasion, then our own review | **partly**: no optimising attacker |
| Weak or whole-pass interference missed | versions 3, 3.1 and 4, then v5 | **open**: three failures, one candidate |
| Wideband jamming | `jam_v1` on simulated radio samples | **open**: failed one of its two criteria (8 % false alarms) |
| False alarms at some stations | per-station templates (versions 3, 3.1) | **open**: both failed |
| Removed frames, swaps, small time shifts | no new detector passed | **open** on unsigned data; caught on the signed link, except small time shifts |
| Confidence of a recording poorly calibrated | no new work | **open** |

**Phase 1 and Phase 2 side by side.** The two tests use different recordings, so this shows the state of the system at
each stage, not a controlled comparison:

| Standard scenario | Phase 1 test (110 attacks) | Phase 2 held-out (183 attacks) |
|---|---|---|
| Alarm raised | 100 % | 100 % |
| Replay found | 100 % | 97.3 % |
| Sequence anomaly found | 30.9 % | 78.7 % |
| Interference found | 58.2 % | 38.3 % |
| All three found | 13.6 % | 31.7 % |
| False alarms | 0/44 | 73/376 |

### A candidate for the weakest detector

Interference is our weakest point, so after the held-out run we trained a small neural network and averaged its score with
the deployed gradient boosting (version 5).

<figure>
<img src="figures/v5_strength.svg" alt="On development data, adding the network raises detection at every interference strength, most for medium and weak interference.">
<figcaption><b>Figure 9.</b> Interference recordings found at 5 % recording false alarms, by interference strength.
<b>Development data only</b> (765 recordings, 22 stations, whole stations held out).</figcaption>
</figure>

| Development data | Deployed method | With the network |
|---|---|---|
| Interference recordings found, at 5 % recording false alarms | 37.3 % | **78.1 %** |
| Attacked windows found, at 1 % window false positives | 40.9 % | **83.7 %** |
| Worst-station window false alarms | 1.9 % | 1.9 % |
| Evasion just below threshold | 2 % | 43 % |
| Evasion, intermittent | 13 % | 12 % |

It passed a criterion written beforehand, but **this is not an independent result**: the way of combining the two models
was chosen on the same stations. It is unsigned, was not part of the held-out run, is not the default, uses about twice
the memory (1.1 GB) and has not run on the Raspberry Pi. It needs one locked run on new observations.

## 10. What it does not do

1. False alarms are high on stations the system has not seen (27.2 %).
2. Interference detection is partial, and 0 % just below the threshold.
3. Only 3 TechSat-1B held-out observations had enough frames for frame attacks: the frame results are mostly FUNcube-1.
4. Unsigned data cannot be authenticated; a careful forgery can pass.
5. A shared link key: a stolen station can forge frames unless the source signature is used. It was not enabled in the
   bench runs.
6. Radio: the signed link was shown for one clean pass on a cable, with our own modulation; no frame of the satellite's
   original signal was decoded over the radio path.
7. Software trust anchor, no revocation.
8. Two satellites only; results may not transfer to other modulations.

**Next steps, in order:** one locked held-out run of version 5 on new observations; a clean reference per station to cut
false alarms, with a new criterion; attacks sent by radio on the cable; a hardware key store.

## 11. Documentation and reproducibility

```bash
./setup.sh && make demo                          # pinned dependencies, Python 3.11 to 3.14
python -m bench.demo_link --sim                  # the signed link under attack, no hardware
python eval/lock.py check --name replay_v21      # models and code are the ones that were tested
python -m pytest -q                              # the test suite
```

| You want to check | Look at |
|---|---|
| the numbers of this report | `eval/results.md`, `eval/results_p2.md` and the files named next to them |
| that criteria came before results | `docs/GATES_PHASE2*.md`; signing times in `models/gates_p2*/lock.json` |
| every decision, including the failures | [`PROGRESS.md`](PROGRESS.md) |
| what happened on the hardware | [`BENCH_LOG.md`](BENCH_LOG.md) |
| the code, folder by folder | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| how to repeat the Raspberry Pi demo | [`DEMO_DAY_NETWORK.md`](DEMO_DAY_NETWORK.md) |

**Official reference dataset.** All recordings come from the SatNOGS Network (CC BY-SA 4.0): FUNcube-1 (BPSK, 1,200 bit/s)
and TechSat-1B (FSK, 9,600 bit/s). Phase 1 used 77 observations, with training and test stations separated; Phase 2 added
the held-out ones. Raw files are not redistributed: the manifests give each URL and SHA-256, and the tables are rebuilt
with the steps in [`../README.md`](../README.md). Stations appear by number only; see [`../data/DATA.md`](../data/DATA.md).

**Figures.** The result charts are drawn from the result files by `scripts/report_figures.py`.

**Known gap.** Some older locks no longer verify on a fresh Linux checkout: three list a file that was later replaced, and
two were hashed with Windows line endings. The two that cover the tested detectors, `fusion` and `replay_v21`, do verify.
The list is in [`../models/README.md`](../models/README.md).
