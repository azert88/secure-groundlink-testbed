<div class="title">

<p class="brand"><img src="figures/satsafe_logo.svg" alt="SatSAFE logo" width="64" height="64"><br><b>Sat<span>SAFE</span></b></p>

# Authenticating Ground-Link Data, Phase 2: From Stored Recordings to a Signed Link over Radio

<p class="authors"><b>Team BOUZWIN</b><br><i>IEEE SUP'COM Student Branch, GRSS/AESS joint chapter</i><br>TSYP14 Technical Challenge, Track 1, Phase 2 report, December 2026</p>

</div>

<div class="abstract">

***Abstract*—Can a stored satellite signal or sequence be authenticated? In Phase 1 we built a two-line defence for the
ground link of an Earth-observation chain: a per-frame cryptographic envelope for signed streams, and a hybrid replay,
sequence and interference detector for unsigned SatNOGS recordings. Phase 2 turns it into a working prototype and tests it
on new data. Two Raspberry Pi exchange signed frames over a network that an attacker controls, and over a real 2-FSK radio
link on a cable. No attack frame was accepted on the network. By radio, 16 of 16 signed frames were accepted, and 16 of
16 were rejected when the capture was presented again. A single locked run on 106 new observations raised an alarm on all
183 combined standard attacks. Replays disguised by one changed byte, our main Phase 1 failure, are now named in 0.92
[0.90, 0.94] of the cases against 0.29 before. The same run shows what still fails: 19.4 % of clean or benign recordings are
not accepted, 27.2 % at stations never seen before, interference is found in 0.52 [0.46, 0.57] of the cases, and all three
attacks of the standard scenario are found together in only 0.32. We then attacked our own system, found 19 weaknesses,
fixed 12 and reduced 3. A new interference model that adds a small neural network finds 0.78 of the interference against 0.37, on development data
only; it is not deployed. Signing costs 102 bytes and 23 µs per frame on a Raspberry Pi 4.**

***Index Terms*—satellite ground link, frame authentication, replay detection, narrowband interference, SatNOGS, software-defined
radio, false alarms**

</div>

## I. Introduction and Problem Definition

### A. Motivation

Earth-observation services rely on data that pass through a ground segment. Replay and spoofing attacks against satellite
ground systems have become easier as cheap software-defined radios spread [1], [2]. A manipulated recording is dangerous
mainly because the failure is *silent*: downstream users accept it and nothing signals the change.

### B. Problem Statement

Track 1 asks whether a stored signal or sequence can be authenticated. The standard test replays a valid subsequence of 5
to 20 frames, injects one sequence anomaly, and adds narrowband interference at a hidden signal-to-interference ratio
(SIR). The reported quantities are detection quality, false alarms, latency, memory and security overhead. Phase 2 adds a
functional end-to-end prototype and a held-out test. Our answer has not changed since Phase 1. If a frame was signed when
it was sent, it can be authenticated, as long as the key stays secret. If it was not, we can only look for evidence of an
attack, and we must measure how often we find it.

### C. Where Phase 1 Ended

The Phase 1 report [3] described the dataset, the detectors and the envelope, and ended with a list of measured failures.
A replay with one modified byte per frame was never named as a replay (0 of 133). The end-to-end test had only 11
observations from 5 stations. Interference weaker than +20 dB SIR was missed. Keys were not managed, and every attack
existed only as a digital file. Each Phase 2 item answers one of these failures.

### D. Contributions of Phase 2

- A *hardware prototype*: two Raspberry Pi 4, two ADALM-PLUTO radios and a PC that plays the attacker, with the signed link
  running over a hostile network and over a real radio path, and a live dashboard to operate it (Section VII).
- A *stronger trust layer*: one key per pass, freshness, an end-of-pass marker and a tamper-evident decision log
  (Section III).
- A *replay detector that resists disguise*, obtained after a first version failed its own criterion (Section IV).
- An *independent held-out test*, whose selection rule was signed before any download and which ran once (Section V).
- An *adversarial review* of our own system, with the attacks reproduced before and after the fixes (Section VI).
- A *new interference model* and the architecture it belongs to, evaluated on development data and not yet deployed
  (Section X).
- *Negative results* reported in full, including every detector version that failed.

### E. Paper Organisation

Table I maps the Phase 2 criteria to the sections. Section IX compares the two phases, Section X presents the new interference model and the target architecture, and Section XI lists the limits.

<div class="tab">
<p class="tcap">TABLE I<br>Phase 2 criteria and where they are answered.</p>

| Criterion (points) | Section |
|---|---|
| End-to-end functional prototype (20) | VII |
| Provenance / security control (15) | II, III |
| Processing and local detection (15) | IV, X |
| Held-out standard attack and evasion (20) | V, VI |
| Metrics, efficiency, accessibility (10) | VIII |
| Documentation and reproducibility (10) | XII |
| Pitch and technical questions (10) | live |

</div>

## II. Threat Model and Segment Analysis

### A. Segments and Trust

We consider four segments. The *satellite* produces and signs the frames; a Raspberry Pi emulates this step, and the source
and its key are trusted. The *downlink*, radio or network, is not trusted: the attacker can listen, record, jam, delay, inject
and drop. The *ground station* receives, verifies, detects and logs. It is partly trusted: we consider junk input, edited
files, swapped models and a stolen key. The *data user* receives the verdict and its reason, and is not modelled.

### B. Adversary Model

Phase 1 considered an attacker who modifies a stored recording. Phase 2 extends this to five attackers (Table II). The third
one, who knows the code and tunes an attack against the learned model [4], [5], was not tested and remains a stated
limitation.

<div class="tab">
<p class="tcap">TABLE II<br>Attackers considered and current coverage.</p>

| Attacker | Can do | Covered |
|---|---|---|
| Radio only | Jam, replay, forge, record and delay | Signed: yes, except jamming. Unsigned: partly |
| Touches files after reception | Edit, rename, drop, backdate | Signed: yes. Raw folders: hardened entry point |
| Knows code and thresholds | Tune an attack until it passes | Not tested |
| Contributes data | Poison archive or training data | Only because both are frozen |
| Controls a station or the key | Forge valid frames | Only with the optional source signature |

</div>

### C. Attack Families

Table III lists the four downlink attacks and their outcome on each line of defence. *Meaconing* records the genuine signal
and sends it later. It is the hardest case, because every byte is authentic: only the pass number and the age of the frame
reveal it. Uplink command injection is out of scope, and confidentiality is not a goal, since the telemetry is public.

<div class="tab">
<p class="tcap">TABLE III<br>Attack families and outcome on each line of defence.</p>

| Attack | Signed link | Unsigned recording (held-out) |
|---|---|---|
| Jamming | Not prevented; missing frames reported | Interference detected 0.515 |
| Spoofing | Rejected, `bad_tag` | Sequence anomaly detected 0.783 (six subtypes together) |
| Meaconing | Rejected, `rollback` or `stale` | Alarm 24/25, named replay 1/25 |
| Frame replay | Rejected, `replay` | Detected 0.979 |

</div>

## III. System Architecture and Trust Mechanism

### A. Overview

Figure 1 shows the system. Signed streams are verified before anything else looks at the data. Unsigned recordings follow the
Phase 1 detection path, with a new replay detector and an optional input check. Shaded blocks are new in Phase 2.

### B. Per-Frame Envelope

The Phase 1 envelope is unchanged. Each frame is wrapped with a session identifier, a 64-bit counter, a timestamp in
milliseconds, the SHA-256 digest of the previous envelope and an HMAC-SHA256 tag [6] over all preceding bytes, for 102 bytes in
total. The counter plays the role of the anti-replay sequence number of the CCSDS Space Data Link Security protocol [7]. A
rejected envelope leaves the state of the verifier unchanged. The strict Phase 1 verifier also refused every frame after a loss. On the Phase 2
link, an authentic frame that follows a loss is accepted, and the skipped counters are reported as missing.

### C. One Key per Pass

In Phase 1 a single key was shared by hand. The source and the station now share one 32-byte master key *K*<sub>m</sub>, and
each pass uses its own key, derived with HKDF [8]:

$$K_s=\mathrm{HKDF}_{\mathrm{SHA256}}\left(K_m,\;\mathrm{sid},\;\mathrm{info}\,\Vert\,\mathrm{NORAD}\right)$$ (1)

The 16-byte session identifier sid is the pass number (*epoch*) followed by 8 random bytes. The station keeps the last accepted
epoch and refuses any lower or equal one when a new pass starts, so an earlier pass is rejected as `rollback` although its tags
are valid. A leaked pass key exposes one pass only.

### D. Freshness and End of Pass

A counter and an epoch do not stop an attacker who jams a pass, records it, and sends it later: the station has never seen it.
On the network link, the station therefore rejects as `stale` any frame older than 300 s. An attacker can also cut the end of a pass. The last envelope now carries the number of frames, so a cut pass is reported as
incomplete. It can also carry an Ed25519 signature [9] made by the source. A compromised station, which holds the shared key, cannot forge it.

<div class="wide">
<img src="figures/paper_architecture.svg" alt="System architecture: signed streams on the left, unsigned recordings on the right; shaded blocks are new in Phase 2.">
<p class="fcap">Fig. 1. System architecture. Left: a signed stream is verified frame by frame and every decision is logged. Right: an
unsigned recording goes through the detectors and the fusion, which return one verdict with its reasons. Shaded blocks are new in
Phase 2. Dashed: the input check is an optional entry point, and the signed lock is verified before the detectors run.</p>
</div>

### E. Tamper-Evident Decision Log

Each decision of the station is one line, and each line *i* carries a code that covers the previous one:

$$m_i=\mathrm{HMAC}\left(K_{\log},\;m_{i-1}\,\Vert\,\mathrm{line}_i\right)$$ (2)

We tested it on the log written by the station during the runs of Section VII. The original, 155 lines, is reported intact. A copy
with line 20 edited and a copy with line 20 deleted are both reported as altered at line 20. Two limits apply. Lines removed
from the very end are not visible from the file alone, and whoever holds the key can rewrite the log.

### F. Trust Anchor and Signed Locks

The trust anchor is in software: keys in owner-only files and a public key pinned in the repository, which the challenge rules
accept. There is no secure element and no revocation. As in Phase 1, models, thresholds and detector code are listed in lock
files signed with Ed25519, and the detectors refuse to start if a locked file has changed.

## IV. Signal Processing and Detection

### A. Front-End and Features

The signal processing is the one of Phase 1 [3], for two satellites: FUNCUBE-1 (BPSK, 1 200 bit/s, 256-byte frames) and TECHSAT 1B (FSK,
9 600 bit/s, 44-byte beacons). The audio is cut into 1 s windows with a hop of 0.5 s, and each window is analysed with
Welch's method [10]. The features describe its spectral occupancy: peak-to-median ratio, peak width and persistence, flatness,
entropy, kurtosis, and the deviations from the recording median and from a clean template of the satellite, learned on
training data only. Absolute levels are left out, because they depend on the station. A separate screen looks for a narrow
line that persists through the pass.

### B. Detectors

Exact methods are used wherever an exact test exists. The *replay* detector compares frame contents and checks each counter
against the reception time. The *sequence* detector scores counters and timing against the natural statistics of clean passes. Only the
*interference* model is learned: histogram-based gradient boosting, smoothed over 3 of 5 windows. Section X describes its candidate successor. Fusion returns
accept, flag or quarantine with a reason for each alert. Figure 2 shows one standard attack on a shipped sample. The station reports "same
bytes as frame … of this pass (+24 s)" and "strongest line at 2812 Hz is 26.9 dB above the band median (clean passes: 4.8 dB)".

<div class="fig">
<img src="kali_test/15080917_standard.spectrogram.png" alt="Spectrogram of a TECHSAT 1B pass before and after the standard attack.">
<p class="fcap">Fig. 2. A TECHSAT 1B pass before (top) and after (bottom) the standard attack. Green outlines mark replayed audio; the bright
line is the added tone. The system found the replay and the tone, and missed the third attack, one forged frame.</p>
</div>

### C. Replay Version 2.1

Phase 1 relied on byte-identical copies, so one changed byte was enough to escape. Version 2 adds three kinds of evidence: the
same counter with different bytes; two frames of the same length whose contents differ by at most *d* bytes, counter field
excluded; and a counter–time line that copies can no longer disturb.

Version 2 **failed** the criterion written before its evaluation. It named every disguised replay on development data (80 of 80),
but its false-alarm rate per frame rose to 0.39 % for a limit of 0.1 %, and it refused 15.2 % of clean or benign recordings for a
limit of 13.6 %. Version 2.1 restricts the second evidence to *d* ≤ 5 and requires at least two frames with the same time shift. It
was given a new criterion, which it passed: 80 of 80, with a false-alarm rate of 0.26 %, equal to version 1. Because
development data had been seen by then, the held-out run is its first independent test.

### D. Does the Learned Model Earn Its Place?

Table IV compares the interference model with simple baselines on Phase 1 test stations, never used for training. Version 1
separated attacks well but gave 34 to 36 % false alarms at its own threshold on new stations. Version 2 was built after that
diagnosis and is the deployed one.

<div class="tab">
<p class="tcap">TABLE IV<br>Interference detection on Phase 1 test windows. FPR: clean / benign.</p>

| Method | AUC | TPR at 1 % FPR | FPR at threshold (%) |
|---|---|---|---|
| Energy | 0.529 | 0.033 | — |
| Peak-to-median | 0.796 | 0.161 | — |
| Gradient boosting v1 | 0.844 | 0.564 | 36.4 / 34.0 |
| Gradient boosting v2 | 0.864 | 0.580 | 0.14 / 0.16 |

<p class="tnote">At its operating point, version 2 detects 0.484 of the attacked windows.</p>
</div>

### E. Calibrated Confidence

Scores become probabilities through isotonic regression, chosen over Platt scaling on the cross-validated Brier score. On Phase 1 test
windows the expected calibration error is 0.056 for version 2, against 0.164 for version 1. The confidence of a whole recording is less
reliable: its error is 0.168 on development data. We did not improve it in Phase 2, and did not measure it on the held-out set.

## V. Held-Out Standard Attack and Evasion

### A. Protocol

Benchmarks and security evaluations are easily biased by choices made after seeing the data [11], [12]. The selection rule was therefore signed on
20 November 2026, before any held-out download. It takes the eligible SatNOGS [13] observations of November 2026 for both satellites,
with the Phase 1 conditions and limits per station. This planned 197 observations. A hash of each identifier, which nobody can tune, sent 145
of them to the held-out set and the others to the radio bench. All 145 were downloaded and checked.

The Phase 1 generator then drew 2 294 recipes with a new seed: 1 918 attacks and 376 clean or benign variants. Script,
configuration, recipes and detectors were locked, and the run started on 9 December at 23:07 UTC. It ran **once**, with no error. By a
reduction written beforehand, 5 of the 10 recipes per observation were used for the standard scenario and for the SIR grid.

### B. What Was Really Evaluated

The evaluation covers **106 of the 145 observations**: 66 of FUNCUBE-1 and 40 of TECHSAT 1B. The others were left out by the
Phase 1 rules, applied unchanged: quality checks, and at most the first 40 good TECHSAT 1B passes. Frame attacks need enough decoded
frames and rest on 60 observations, 57 of them FUNCUBE-1. The observations are all new, but 170 of the 376 clean or
benign recordings come from stations already seen in Phase 1, so we report the two groups separately. Intervals are 95 %
Wilson intervals [14] over recordings; they treat recordings of one observation as independent, which is optimistic.

### C. Standard Scenario Results

Table V gives the results. Every standard attack raised an alarm. This figure must be read with care, as in Phase 1: the
replay is nearly always found, so the alarm says little about the other two detectors. The per-attack rates are the honest
measure. All three attacks are found together in 0.317 of the recordings, and interference is the weakest part.

<div class="tab">
<p class="tcap">TABLE V<br>Held-out results, replay v2.1 [95 % interval].</p>

| Metric | Count | Rate |
|---|---|---|
| **Standard scenario: alarm** | 183/183 | 1.000 [0.979, 1.000] |
| — replay detected | 178/183 | 0.973 |
| — sequence anomaly detected | 144/183 | 0.787 |
| — interference detected | 70/183 | 0.383 |
| — all three detected | 58/183 | 0.317 [0.254, 0.388] |
| Replay inside a pass | 95/97 | 0.979 [0.928, 0.994] |
| Sequence anomaly alone | 94/120 | 0.783 [0.702, 0.848] |
| Interference alone | 139/270 | 0.515 [0.455, 0.574] |
| Interference, SIR grid | 195/450 | 0.433 [0.388, 0.479] |
| **Clean / benign not accepted** | 73/376 | 0.194 [0.157, 0.237] |

</div>

### D. Evasion Experiments

Table VI lists the attacks designed to pass. Version 2.1 names 0.923 of the disguised replays, against 0.288 for version 1 on
the same recordings. The price is naming: a sequence anomaly receives its correct name in 0.492 of the cases, against 0.717
for version 1, while it is detected as often. A replay taken from another pass almost always raises an alarm, but rarely under
the right name.

<div class="tab">
<p class="tcap">TABLE VI<br>Evasion experiments on the held-out set.</p>

| Evasion | v1 | v2.1 |
|---|---|---|
| Near-copy replay (one byte), named | 134/466 | **430/466** |
| Cross-pass replay, named | 1/25 | 1/25 |
| Cross-pass replay, any alarm | 24/25 | 24/25 |
| Interference, strongest bin | 16/42 | same model |
| Interference, intermittent | 16/46 | same model |
| Interference, drifting | 13/41 | same model |
| Interference, near threshold | 0/33 | same model |

</div>

### E. Detection versus Interference Power

Figure 3 shows detection against SIR. The detector finds 0.74 to 0.87 of the interference up to 0 dB, between 0.51 and 0.58 from 5 to 15 dB,
0.16 at 20 dB and almost nothing above. Weak interference was a stated limit in Phase 1 and remains one.

<div class="fig">
<img src="figures/paper_sir.svg" alt="Detection probability against signal-to-interference ratio on the held-out grid.">
<p class="fcap">Fig. 3. Detection probability against SIR on the held-out grid (90 observations, about 45 recordings per point). Bars show
95 % intervals.</p>
</div>

### F. False Alarms

False alarms are our main weakness (Table VII). The Phase 1 test found none in 44 recordings, which only bounded the rate at 6.6 % if the
recordings are treated as independent. The larger test shows the true difficulty: stations the system has never heard. Two new
stations alone produce 35 of the 73 false alarms. The most frequent false alerts are deletions (30) and timing shifts (23), that is,
ordinary reception losses that look like an attack. This analysis was made after the run, and no threshold was changed.

<div class="tab">
<p class="tcap">TABLE VII<br>Recording-level false alarms on the held-out set.</p>

| Group | Not accepted | Rate |
|---|---|---|
| Stations seen in Phase 1 | 17/170 | 10.0 % [6.3, 15.4] |
| New stations | 56/206 | 27.2 % [21.6, 33.6] |
| FUNCUBE-1 | 61/216 | 28.2 % [22.7, 34.6] |
| TECHSAT 1B | 12/160 | 7.5 % [4.3, 12.7] |
| All | 73/376 | 19.4 % [15.7, 23.7] |

</div>

## VI. Adversarial Review and Response

### A. Attacking Our Own System

After the held-out run we reviewed the whole system as an attacker, reproduced the attacks and fixed what we could. We found 19
weaknesses: 12 are fixed, 3 are reduced and 4 remain open. Table VIII gives the main ones. The last two fixes belong to a hardened
entry point that checks dates, identifiers and sizes before the detectors run. The held-out figures were obtained without it, and the
false-alarm rate of its three optional content warnings is **not measured**.

<div class="tab">
<p class="tcap">TABLE VIII<br>Attacks reproduced on our own system.</p>

| Attack | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | 16/16 accepted | `stale` |
| Cut the end of a pass | Looked complete | Incomplete |
| One forged packet with an impossible date | Receiver crashed | Rejected, station runs on |
| Delete the station's replay memory | Old passes accepted | Refuses to start |
| Edit date or satellite of a recording | `accept` | Not accepted |
| Submit an empty recording | `accept` | Not accepted |

</div>

Four weaknesses remain open: interference hidden inside the signal band or too weak; false alarms at new stations; the protection of future
updates to the frame archive; and dependencies that are pinned by version but not by hash.

### B. Response

A verdict is useful only if the operator knows what to do with it (Table IX). Data are quarantined and never deleted: automatic
deletion would let an attacker erase evidence by raising false alarms.

<div class="tab">
<p class="tcap">TABLE IX<br>Operator response to each outcome.</p>

| Outcome | Meaning | Action |
|---|---|---|
| `bad_tag` | Forged or damaged | Keep the log; many in a row suggest injection |
| `replay`, `rollback`, `stale` | Old data sent again | Keep the log; if all are stale, check the clock |
| Incomplete pass | Lost or removed | Compare with another station; consider jamming |
| `bad_signature` | Not from the source | Distrust the pass; rotate keys |
| Quarantine | Evidence of attack | Do not use; keep unchanged |
| Flag | Uncertain | Read the reasons, then decide |

</div>

## VII. End-to-End Prototype

### A. Hardware Bench

Figure 4 shows the bench. One Raspberry Pi 4 plays the satellite and the other the station. The same signed envelopes travel by two
paths, tested separately: a network path through a PC that attacks them in real time, and a radio path. A third level needs no hardware:
one command runs the signed link on a laptop against a clean pass, six attack scenarios and four protections, and another attacks a real
recording and then detects it.

<div class="wide">
<img src="figures/paper_bench.svg" alt="Hardware bench with a radio path and a network path between two Raspberry Pi.">
<p class="fcap">Fig. 4. Hardware bench. The frames are the 16 frames of a real FUNCUBE-1 pass. The radio and network paths were tested
separately; attacks were made on the network path only.</p>
</div>

### B. Signed Link under Live Attack

On 11 December we ran the link with all Phase 2 protections on both Raspberry Pi, one frame per second (Table X): passes 1 to 7 from the
command line, then passes 8 to 14 from the live dashboard described below. **No attack frame was accepted in any pass.** Passes 4 and 5 did not go as planned: one genuine frame was lost in each without any attack, for a cause we have not
established. The station reported both passes as incomplete, as it should, and we repeated them. Two earlier attempts at the
clean pass received nothing and are not counted. The `stale` rule was tested on a laptop only, and the source signature was not enabled.

<div class="tab">
<p class="tcap">TABLE X<br>Signed link over the network, 11 December 2026.</p>

| Pass | Attacker action | Accepted | Station report |
|---|---|---|---|
| 1 | None | 16/16 | Complete |
| 2 | Three frames sent again | 16/16 | 3 `replay` |
| 3 | One modified copy | 16/16 | 1 `bad_tag` |
| 4 | Two frames removed | 13/16 | 3 missing, incomplete |
| 5 | Previous pass sent again | 15/16 | 15 `rollback`, incomplete |
| 6 | As pass 4, repeated | 14/16 | 2 missing, incomplete |
| 7 | As pass 5, repeated | 16/16 | 16 `rollback`, complete |
| 8 | None | 16/16 | Complete |
| 9 | None | 1/16 | Reception stopped |
| 10 | Three frames sent again | 16/16 | 3 `replay` |
| 11 | One modified copy | 16/16 | Copy never received |
| 12 | Two frames removed | 14/16 | 2 missing, incomplete |
| 13 | Previous pass sent again | 16/16 | 16 `rollback`, complete |
| 14 | As pass 13, repeated | 16/16 | 16 `rollback`, complete |

<p class="tnote">Passes 1 to 7: command line. Passes 8 to 14: live dashboard.</p>

</div>

Two dashboard passes did not go as planned either. In pass 9 the station recorded one frame and then nothing. It was still running the receiver of pass 8,
whose connection to the dashboard had dropped; with a new receiver, the next passes ran. In pass 11 the PC sent the modified copy, but the station never recorded it. That pass therefore says
nothing about forged frames; pass 3 does. We have not established the cause of either.

A first campaign on 10 December, before these protections, gave the expected result in all five scenarios, and a clean pass through a phone hotspot gave 16 of 16.

### C. Live Dashboard

The *mission control* page (Fig. 5) drives the bench from one screen. The operator picks a scenario; the page starts the sender, the relay and the
receiver on the three machines, and shows each frame as the station decides on it. At the end of a pass it compares the result with the one expected and
checks the chained log, which was intact after all seven passes. It reported pass 11 as "unexpected", so a failed test is not hidden from the operator.

The page only displays decisions; the verification stays on the station. It can also drive the radio, with a separate arming step, a confirmation and a stop button, but this part has
not been used on the hardware: every pass in Table X is on the network. The orbit and the globe are illustrations.

<div class="wide">
<img src="figures/mission_control_oldpass.png" alt="Mission control page: a globe with the satellite, the station and the attacker, and a panel with 16 frames accepted and 16 rejected as rollback.">
<p class="fcap">Fig. 5. Live dashboard at the end of pass 14 (network, no radio). The attacker sent the 16 frames of the previous pass again: all are rejected as
<code>rollback</code>, and the 16 genuine frames are accepted. Earth images: NASA.</p>
</div>

### D. Signed Link over Radio

The radio path uses our own packet format: continuous-phase 2-FSK at 9 600 bit/s with a deviation of ±4.8 kHz, a 96-bit preamble, a
32-bit synchronisation word and a CRC-32. With a modulation index of 1 the two tones are orthogonal over one bit, so the receiver needs no carrier
phase. It estimates the carrier offset of each burst on the preamble.

On 11 December the satellite sent its 16 signed frames once, at 433.92 MHz, through an SMA cable with no antenna (Fig. 6). The station
decoded and accepted all 16, identical byte for byte to what was sent (Table XI). The same capture, presented a second time, was rejected 16 times out of 16
as `rollback`.

<div class="tab">
<p class="tcap">TABLE XI<br>Signed link over radio, 11 December 2026.</p>

| Quantity | Value |
|---|---|
| Frames accepted, first presentation | 16/16 |
| Frames rejected, second presentation | 16/16 (`rollback`) |
| Received level / noise floor in band | −54.3 / −79.0 dBFS |
| Carrier offset between the radios | 1 173 Hz |
| Transmit gain (software limit) | −60 dB (−40 dB) |

</div>

The first attempt, with unsigned frames, had put only 8 of 16 frames on air, because the file length did not match the block size of the
radio. The station decoded all 8, and the corrected file gave 16 of 16. **Limits:** this is one clean pass on a clean cable. No attack was sent by radio, frames were
sealed before and verified after the transmission, and the freshness check was not used on this path.

<div class="fig">
<img src="figures/paper_radio.svg" alt="Received level against time with sixteen numbered bursts.">
<p class="fcap">Fig. 6. Level received by the station. Each numbered burst is one signed frame, decoded and accepted. The first spikes appear when the
transmitter starts; their cause was not measured.</p>
</div>

### E. An Unsigned Recording over Radio

On 9 December we also sent 40 s of a TECHSAT 1B recording with an added 2 800 Hz tone through the two radios. The detector, run later on
the received signal, quarantined it and placed the line at 2 789 Hz. The negative result matters as much: the reference decoder recovered **no frame**
of the original satellite signal after the radio path, and we did not find the cause.

### F. Transmission Safety

Transmission is conducted only, never radiated. There is no fixed attenuator: the limit on transmit gain is enforced in software, and the gain is
reset after each use. Since 11 December each transmission also needs a log entry and a written confirmation from the operator, and lasts at most 20 s.

## VIII. Metrics, Efficiency and Accessibility

### A. Security Overhead

Table XII gives the cost of the trust layer on a Raspberry Pi 4. Computing time is negligible: 0.015 % of the airtime of a frame. Size is
not: 102 bytes add 36.6 % of airtime to a 256-byte FUNCUBE-1 frame on our link, and 232 % to the size of a 44-byte TECHSAT 1B beacon.
In the live network run the receiving step took a median of 252 µs, about eight times the offline figure, for a reason we did not measure. The dashboard passes confirm it: 273 µs, but 5 to 13 ms for the first frame of each pass. It stays far below the second that separates two frames.

<div class="tab">
<p class="tcap">TABLE XII<br>Cost of the trust layer, Raspberry Pi 4 (medians).</p>

| Operation | Cost |
|---|---|
| Seal one frame | 22.8 µs |
| Verify one frame | 26.3 µs |
| Full reception, offline | 33 µs |
| Full reception, live network run | 252 µs |
| Derive the pass key, once per pass | 70 µs |
| Envelope | 102 bytes per frame |
| Memory of the process | 95 MiB |

</div>

### B. Latency, Runtime and Memory

Table XIII covers the detectors. A replay alert fires on the first copied frame. The interference model needs a median of 9 s, and the
line screen decides at the end of the pass.

<div class="tab">
<p class="tcap">TABLE XIII<br>Latency, runtime and memory of the detectors.</p>

| Metric | Value | Measured on |
|---|---|---|
| Replay latency | First copy (0 s) | Phase 1 test |
| Interference latency | 9 s median, 226 s max | Phase 1 test |
| Runtime per recording | 28.9 s median | Phase 1 test, PC |
| Runtime per recording | 35 and 40 s | Raspberry Pi 4, two runs |
| Memory | 591 and 617 MiB | Raspberry Pi 4, two runs |

</div>

### C. Accessibility

Processing uses a CPU only, open data and open-source software. Everything except the radio bench runs on a laptop, with no purchase. The detectors
also run on a Raspberry Pi 4 with 1.8 GiB of memory. Each alert is a sentence an operator can read.

## IX. From Phase 1 to Phase 2

### A. Status of the Phase 1 Weaknesses

Table XIV follows the Phase 1 failures. Four are solved, two are partly solved and five remain open.

### B. Versions That Failed

Each version had a criterion written before its evaluation. Interference versions 3 and 3.1 built a template per station from earlier passes. They raised the false-alarm rate per window of the worst station to 7.9 % and 11.0 %, for a limit of 2 %. Version 4 added features and adversarial examples and found fewer recordings than the model it was meant to replace (0.309 against 0.396). The wide-band detector `jam_v1` gave 8 % false alarms when the noise floor rises, because a rise that causes losses looks like jamming. The neural network of Section X also failed when used alone: 12.4 % at the worst station in its first form, and 2.4 % in its final form. None of them is deployed.

<div class="tab">
<p class="tcap">TABLE XIV<br>Phase 1 weaknesses and their status.</p>

| Weakness | Phase 2 work | Status |
|---|---|---|
| Near-copy replay escapes | Replay v2.1 | **Solved** (0.923) |
| No key management | Pass keys, epoch, freshness | **Solved**, no revocation |
| Small test set | Held-out run | **Solved** |
| Interference v2 not tested independently | Held-out run | **Solved** (0.515) |
| Digital attacks only | Pi and radio bench | Partly |
| No adaptive attacker | Near-copy, own review | Partly |
| Weak or whole-pass interference | v3, v3.1, v4, v5 | Open, v5 candidate |
| Wide-band jamming | `jam_v1` | Open, failed |
| False alarms by station | v3, v3.1 | Open, failed |
| Deletions, swaps, small shifts | No new version passed | Open if unsigned |
| Recording confidence | None | Open |

</div>

### C. Both Phases Side by Side

Table XV sets the two standard tests next to each other. The recordings differ, so this is the state of the system at each
stage and not a controlled comparison. The fall in interference detection and the rise in false alarms show how optimistic the small Phase 1 test was.

<div class="tab">
<p class="tcap">TABLE XV<br>Standard scenario in both phases.</p>

| Metric | Phase 1 (n = 110) | Phase 2 (n = 183) |
|---|---|---|
| Alarm raised | 1.000 | 1.000 |
| Replay detected | 1.000 | 0.973 |
| Sequence anomaly detected | 0.309 | 0.787 |
| Interference detected | 0.582 | 0.383 |
| All three detected | 0.136 | 0.317 |
| Clean / benign not accepted | 0/44 | 73/376 |

<p class="tnote">Phase 1: mean per observation. Phase 2: pooled over recordings.</p>
</div>

## X. New Interference Model and Target Architecture

### A. Why a New Model

Interference is the weakest detector of the held-out run (Section V). The deployed model sees only 12 numbers per window. Version 5 also reads the spectrogram itself, where an interferer can be followed in time at its own frequency.

### B. Architecture of Version 5

Figure 7 shows the model. The first branch is the gradient boosting of version 2, refitted. The second is *SRNet* (Fig. 8), a fully convolutional network of 23 937 parameters. Its kernels are long in time, because an interferer lasts, and short in frequency, because it is narrow. It accepts any duration and any bandwidth. The dilation grows from 1 to 8, so each cell is judged on 50 s of signal with few parameters. The network gives one score per time–frequency cell, so an alert says when and at which frequency the interference is.

The two window scores are put on the same scale and averaged:

$$s=\dfrac{1}{2}\left(\dfrac{g-m_g}{q_g-m_g}+\dfrac{n-m_n}{q_n-m_n}\right)$$ (3)

where *g* and *n* are the scores of the boosting and of the network, and *m* and *q* are the median and the 99th percentile of each on clean and benign windows. The rest of the chain is unchanged: 3 of 5 windows, isotonic confidence, line screen and fusion rules. If PyTorch is absent, the station falls back to version 2 and says so.

<div class="wide">
<img src="figures/paper_v5_arch.svg" alt="Version 5: gradient boosting and a convolutional network read the same audio and their scores are averaged.">
<p class="fcap">Fig. 7. Interference version 5: the two branches and their average. Shaded blocks do not exist in version 2.</p>
</div>

<div class="wide">
<img src="figures/paper_srnet.svg" alt="SRNet: stem, five residual blocks with growing time dilation, head and window score; below, the content of a residual block.">
<p class="fcap">Fig. 8. Architecture of SRNet. Top: the layers; each output cell sees 99 windows (50 s) and 23 frequency bins (about 540 Hz). Bottom: one residual block; its two shaded convolutions work along one axis each.</p>
</div>

### C. Training

The network is trained only on clean and benign spectrograms, to which we add synthetic effects at each step: zero to two interferers (tones, or noise bands of 20 to 200 Hz, SIR from −10 to 30 dB), and harmless gain steps, noise rises and fading. It trains for 2 000 steps on crops of 128 windows by 192 bins. Evaluation uses the recordings of the attack generator, not these synthetic ones. Drifting, intermittent and near-threshold interference never appear in its training.

### D. Results

The criterion was written before the final models were scored. The data are 765 development recordings from 22 stations, in five folds that leave whole stations out. Table XVI compares the three models and Fig. 9 gives the detail by SIR.

<div class="tab">
<p class="tcap">TABLE XVI<br>Interference models on development data, stations left out.</p>

| Metric | Boosting | SRNet | Version 5 |
|---|---|---|---|
| **Recordings found** | 0.373 | 0.823 | **0.781** |
| — short segment | 0.278 | 0.742 | 0.706 |
| — whole pass | 0.500 | 0.929 | 0.881 |
| — FUNCUBE-1 | 0.216 | 0.846 | 0.819 |
| — TECHSAT 1B | 0.493 | 0.805 | 0.752 |
| Attacked windows found | 0.409 | 0.878 | 0.837 |
| Window AUC | 0.811 | 0.972 | 0.966 |
| Worst-station false alarms | 1.9 % | 2.4 % | 1.9 % |
| Evasion: strongest bin | 0.33 | 0.72 | 0.72 |
| Evasion: near threshold | 0.02 | 0.60 | 0.43 |
| Evasion: drifting | 0.43 | 0.50 | 0.52 |
| Evasion: intermittent | 0.13 | 0.13 | 0.12 |

<p class="tnote">Recordings and evasions at 5 % recording false alarms; windows and worst station at 1 % window false alarms.</p>
</div>

<div class="fig">
<img src="figures/paper_v5.svg" alt="Interference recordings found by strength, gradient boosting alone and version 5.">
<p class="fcap">Fig. 9. Interference recordings found at 5 % recording false alarms, by SIR. Development data only.</p>
</div>

Version 5 passes the four conditions of its criterion. SRNet alone finds more, but exceeds the limit of 2 % false alarms at the worst station; the average stays below it. This is why we keep both models. Intermittent interference does not improve.

**This is not an independent result.** The averaging rule was chosen on the same stations, after comparing nine combinations. The false-alarm rate of 5 % is set by the threshold on these recordings. It cannot be compared with the 19.4 % of the held-out run, which covers all detectors together. On a shipped clean sample, version 5 raises a flag on a faint line that is really in the recording.

### E. Cost

On a PC, in one run each, the complete detection takes 11.2 and 14.1 s on our two samples, against 5.2 and 7.0 s with version 2. Memory rises from about 600 to 1 100 MiB. No GPU is needed to run it. It has not been measured on the Raspberry Pi 4, whose 1.8 GiB leave little margin.

### F. Target Architecture

The system of Fig. 1 keeps its structure, and each block can be replaced alone. Table XVII gives what runs today, what we plan, and the condition before the change. No planned block is counted in the results of this report.

<div class="tab">
<p class="tcap">TABLE XVII<br>From the tested system to the target architecture.</p>

| Block | Today | Target | Condition |
|---|---|---|---|
| Interference | Version 2, signed | Version 5 | One locked run on new data |
| Station reference | One template per satellite | One per station | New criterion; two attempts failed |
| Radio link | Checked after capture | Checked live, under attack | Tests on the cable |
| Meaconing, unsigned | Frame contents only | Radio fingerprint | Study written, nothing measured |
| Keys | Software files | Hardware store, revocation | Not started |

</div>

## XI. Limitations and Next Steps

### A. Limitations

*Evaluation.* Frame results rest mostly on FUNCUBE-1: only 3 TECHSAT 1B observations had enough frames. Two satellites are covered, so transfer to
other modulations is not established.

*Detectors.* One clean or benign recording in five is not accepted, and more than one in four at a new station. Interference is found in about half of the cases, and never just
below the threshold. An unsigned recording cannot be authenticated, and a careful forgery can pass.

*Trust layer.* The anchor is in software and keys cannot be revoked. The link key is shared, so a stolen station can forge frames unless the source signature
is enabled.

*Prototype.* The radio test is one clean pass on a cable with our own modulation. Attacks were not sent by radio. A station that rejects data can also be attacked through jamming, which makes genuine frames fail [15]; we did not measure this.

### B. Next Steps

- *Interference version 5*: sign it, then one locked run on observations never read before.
- *False alarms*: a clean reference per station, with a new criterion, since the first two attempts failed.
- *Radio*: attacks sent on the cable, and verification in real time.
- *Keys*: a hardware key store and revocation.

## XII. Reproducibility

The repository contains the code, the models, the signed locks, the attack recipes and the evaluation reports. Dependencies are pinned and install
on Python 3.11 to 3.14:

```text
./setup.sh && make demo
python -m bench.demo_link --sim
python eval/lock.py check --name replay_v21
python -m pytest -q
```

The first line runs the offline demonstration, the second the signed link under attack, the third checks that models and code are the ones that were
tested, and the last runs the test suite (399 tests passed and 4 were skipped on 11 December, on Windows).

*Data.* All recordings come from the SatNOGS Network [13] under CC BY-SA 4.0. Raw files are not redistributed. A manifest gives the address and the
SHA-256 of each file, and a datasheet [16] describes the derived tables. Stations appear by number only.

*Traceability.* Results are in `eval/results.md` and `eval/results_p2.md`, criteria in `docs/GATES_PHASE2*.md`, hardware sessions in `docs/BENCH_LOG.md`, and
every decision, failures included, in `docs/PROGRESS.md`. Charts are drawn from the result files by a script.

*Known gap.* Five older locks do not verify on a fresh Linux checkout: three list a file that was replaced later, and two were hashed with Windows line endings. The
two that cover the tested detectors do verify.

## XIII. Conclusion

We asked whether a stored signal or sequence can be authenticated. For signed data the answer is yes, and it now holds outside a simulation: two
small computers exchanged signed frames through an attacker and over a real radio link, and no replayed, modified or outdated frame was accepted. For unsigned recordings the answer
remains no, and the best a system can do is to find inconsistencies and say why.

The held-out run was worth its cost. It confirmed the correction of our main Phase 1 failure on data nobody had seen, and it showed that our false-alarm rate, zero on the small
Phase 1 test, is close to one in five. The practical lesson is simple: sign at the source. It costs 102 bytes and 23 microseconds per frame, and it
replaces a doubt with a proof.

<div class="refs">

## References

1. E. Salkield, M. Szakály, J. Smailes, S. Birnbach, S. Köhler, M. Strohmeier, and I. Martinovic, "Satellite spoofing from A to Z: On the requirements of satellite downlink overshadowing attacks," in *Proc. ACM Conf. Security and Privacy in Wireless and Mobile Networks (WiSec)*, 2023.
2. J. Smailes, S. Köhler, S. Birnbach, M. Strohmeier, and I. Martinovic, "Watch this space: Securing satellite communication through resilient transmitter fingerprinting," in *Proc. ACM SIGSAC Conf. Computer and Communications Security (CCS)*, 2023.
3. Team BOUZWIN, "Authenticating stored ground-link recordings: A hybrid cryptographic and behavioural detection testbed built on SatNOGS observations," TSYP14 Technical Challenge, Phase 1 report, Nov. 2026.
4. M. Sadeghi and E. G. Larsson, "Adversarial attacks on deep-learning based radio signal classification," *IEEE Wireless Communications Letters*, 2019, arXiv:1808.07713.
5. B. Flowers, R. M. Buehrer, and W. C. Headley, "Evaluating adversarial evasion attacks in the context of wireless communications," *IEEE Transactions on Information Forensics and Security*, vol. 15, pp. 1102–1113, 2020.
6. H. Krawczyk, M. Bellare, and R. Canetti, "HMAC: Keyed-hashing for message authentication," RFC 2104, IETF, 1997.
7. Consultative Committee for Space Data Systems, "Space data link security protocol," CCSDS, Recommended Standard (Blue Book) CCSDS 355.0-B, 2015.
8. H. Krawczyk and P. Eronen, "HMAC-based extract-and-expand key derivation function (HKDF)," RFC 5869, IETF, 2010.
9. S. Josefsson and I. Liusvaara, "Edwards-curve digital signature algorithm (EdDSA)," RFC 8032, IETF, 2017.
10. P. D. Welch, "The use of fast Fourier transform for the estimation of power spectra: A method based on time averaging over short, modified periodograms," *IEEE Transactions on Audio and Electroacoustics*, vol. 15, no. 2, pp. 70–73, 1967.
11. R. Wu and E. J. Keogh, "Current time series anomaly detection benchmarks are flawed and are creating the illusion of progress," *IEEE Transactions on Knowledge and Data Engineering*, 2023, arXiv:2009.13807.
12. D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, and K. Rieck, "Dos and don'ts of machine learning in computer security," in *Proc. USENIX Security Symposium*, 2022.
13. Libre Space Foundation, "SatNOGS network," https://network.satnogs.org, 2026, observations under CC BY-SA 4.0.
14. E. B. Wilson, "Probable inference, the law of succession, and statistical inference," *Journal of the American Statistical Association*, vol. 22, no. 158, pp. 209–212, 1927.
15. J. Smailes, E. Salkield, S. Köhler, S. Birnbach, M. Strohmeier, and I. Martinovic, "Sticky fingers: Resilience of satellite fingerprinting against jamming attacks," in *Proc. Workshop on the Security of Space and Satellite Systems (SpaceSec), co-located with NDSS*, 2024.
16. T. Gebru, J. Morgenstern, B. Vecchione, J. W. Vaughan, H. Wallach, H. Daumé III, and K. Crawford, "Datasheets for datasets," *Communications of the ACM*, vol. 64, no. 12, pp. 86–92, 2021.

</div>
