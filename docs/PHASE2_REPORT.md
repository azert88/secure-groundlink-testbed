<div class="cover">
<p class="kicker">TSYP14 Technical Challenge · Track 1 · Phase 2</p>
<h1>Ground Truth Under Attack</h1>
<p class="sub">A secure satellite ground link: <b>sign</b> what you can, <b>detect</b> what you can't, <b>prove</b> what happened.</p>
<p class="team">Secure Ground-Link Testbed · Team: [team name and members: to fill]</p>
</div>

## 1. Summary

Farmers, insurers and disaster teams act on satellite data. If that data is replayed or forged on its way down, the
pipeline keeps running and nobody notices. We built a defence for that link and tested it on real recordings of two
satellites, FUNcube-1 and TechSat-1B.

> **Can a stored signal be authenticated?**
> **If it was signed when it was sent: yes**, as long as the key stays secret. **If not: no.** We can only look for
> evidence of an attack, and we measure how often we find it.

<table class="tiles">
<tr>
<td><span class="big">97.9 %</span><br>of replays inside a pass detected</td>
<td><span class="big">92.3 %</span><br>of replays disguised by changing one byte detected</td>
<td><span class="big">183/183</span><br>combined standard attacks raised an alarm</td>
<td class="weak"><span class="big">19.4 %</span><br>false alarms: our main weakness</td>
</tr>
</table>
<p class="source">Held-out test: 145 observations set aside before the run, detectors signed beforehand, run once.</p>

<figure>
<img class="arch" src="figures/architecture.svg" alt="The satellite signs each frame; an attacker sits on the downlink; the ground station prevents, detects and proves.">
<figcaption><b>Figure 1.</b> Three layers of defence on one link.</figcaption>
</figure>

<div class="break"></div>

### Where each criterion is answered

| Phase 2 criterion | Points | Section | In one line |
|---|---|---|---|
| End-to-end functional prototype | 20 | 7 | one command on a laptop; signed frames between two Raspberry Pi, over the network and by radio on a cable |
| Provenance / security control | 15 | 3 | signed frames, tamper-evident log, signed models |
| Processing and local detection | 15 | 4 | spectral features and frame checks, CPU only |
| Held-out standard attack and evasion | 20 | 5, 6 | a locked run on unseen data, then we attacked ourselves |
| Metrics, efficiency and accessibility | 10 | 8 | detection, false alarms, latency, memory, overhead |
| Documentation and reproducibility | 10 | 11 | pinned dependencies, signed locks, every decision logged |

## 2. Threat model and segment analysis

| Segment | Role | In scope | Trust assumption |
|---|---|---|---|
| Space (satellite) | produces and signs frames | signing step, emulated on a Raspberry Pi | the source and its key are trusted |
| Downlink | radio or network | **yes**: attacker can listen, record, jam, delay, inject, drop | not trusted |
| Ground station | receives, verifies, detects, logs | **yes**: junk input, edited files, swapped models, stolen key | partly trusted |
| Data user | reads verdicts and provenance | receives the verdict and its reason | not modelled |

### Four attacks, and what happens to each

| Attack | How | On the signed link | On an unsigned recording (held-out) |
|---|---|---|---|
| **Jamming** | noise or a tone over the downlink | cannot be prevented; missing frames are reported | interference detected 51.5 % |
| **Spoofing** | forged frames imitate the satellite | rejected: `bad_tag` | sequence anomaly detected 78.3 % |
| **Meaconing** | record the real signal, send it later | rejected: `rollback` if the pass was seen, `stale` if it was jammed and held back | cross-pass replay raises an alarm 24/25 |
| **Frame replay** | send a valid old frame again | rejected: `replay` | 97.9 % inside a pass |

Replay is modelled on downlink frames; no uplink command channel is modelled. Attacks on the station itself are covered
in section 6. Confidentiality is not a goal: the telemetry is public.

## 3. Architecture and trust anchor

Every frame carries a keyed signature, a counter and a timestamp. The station checks them before anything else looks at
the data.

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

## 4. Signal processing and detection

Our recordings carry no signature, so a second layer looks for evidence in the signal and in the frames.

**Signal processing.** A common front end, then one-second audio windows (0.5 s step) with Welch spectra. Per window:
peak-to-median level, peak width, peak persistence, deviation from the recording median, spectral flatness, entropy,
kurtosis and occupied bandwidth. Each is compared with a clean template **of the satellite**, learned on training data
only, and with the rest of the same recording, so that a gain change cancels out. A line screen looks for a persistent
narrow line. On the radio bench, the receiver first estimates the carrier offset from a pilot tone.

| Detector | Method | Explains itself with |
|---|---|---|
| Replay | SHA-256 history of frames; counter against reception time. v2.1 also matches near copies | which frame was copied and the time shift |
| Sequence | counter order, timing, byte profile learned on normal passes | the counter or field that broke |
| Interference | gradient boosting on the window features, calibrated; threshold for at most 1 % false-alarm windows on development data, station held out | the feature that stands out, frequency and width |
| Fusion | rules over all evidence | one verdict (accept, flag, quarantine), confidence, reasons |

<figure>
<img class="spec" src="kali_test/15080917_standard.spectrogram.png" alt="Spectrogram of a recording before and after an attack: a bright horizontal line near 2.8 kHz and seven outlined replayed segments appear.">
<figcaption><b>Figure 2.</b> A real TechSat-1B recording before and after the standard attack: a tone near 2.8 kHz
(bright line) and seven replayed segments (green, marked from the truth file for this figure). The detector
quarantined it, finding the replay and the tone. It missed the third attack, one forged frame.</figcaption>
</figure>

**Rigour.** Split by observation, with test stations disjoint from training stations; no threshold set on test data;
each Phase 2 version's pass criterion written before its evaluation; versions that failed their criterion are reported
as failed (replay v2, interference v3 and v3.1, sequence v2).

## 5. Results on data we had never seen

The rule was written before the data existed: all eligible November 2026 SatNOGS observations of both satellites. 197
were downloaded and hash-checked; a hash of each observation id sent **145** to the held-out set. 2,294 attacks were
generated with a fixed seed before any detector ran. Script, configuration and recipes were signed, then the run
executed **once** (9 December, 23:07 UTC).

<figure>
<img src="figures/detection.svg" alt="Detection rates on the held-out set: replay attacks 92 to 100 percent, sequence 78 percent, interference 51 percent, interference evasions 0 to 38 percent.">
<figcaption><b>Figure 3.</b> Share of attacks detected, replay v2.1. Whiskers are 95 % intervals.</figcaption>
</figure>

| Held-out result | Count | Rate [95 % interval] |
|---|---|---|
| Replay inside a pass detected | 95/97 | 97.9 % [92.8, 99.4] |
| Replay with one byte changed, v2.1 (v1: 28.8 %) | 430/466 | 92.3 % [89.5, 94.4] |
| Standard combined attack raises an alarm | 183/183 | 100 % [97.9, 100] |
| All three attacks of the standard scenario identified together | 58/183 | 31.7 % [25.4, 38.8] |
| Cross-pass replay raises some alarm (named as replay in only 1) | 24/25 | 96 % [80.5, 99.3] |
| Interference detected | 139/270 | 51.5 % [45.5, 57.4] |
| Interference just below threshold | 0/33 | 0 % [0, 10.4] |
| **False alarms** (clean and benign recordings not accepted) | 73/376 | **19.4 %** [15.7, 23.7] |

Version 2.1 names a sequence attack correctly less often than version 1 (49.2 % against 71.7 %) while detecting it as
often.

### False alarms, our main weakness

<figure>
<img src="figures/false_alarms.svg" alt="False alarms: 10 percent on stations seen before, 27 percent on new stations, 19 percent overall.">
<figcaption><b>Figure 4.</b> Clean and benign recordings that were not accepted.</figcaption>
</figure>

The problem is mostly stations the system has never heard. Two of them give 35 of the 73 false alarms. This was
described after the run; no threshold was changed.

<div class="keep">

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

</div>

| Attack we reproduced | Before | After |
|---|---|---|
| Jam a pass, record it, send it later | accepted | rejected: `stale` |
| Cut the end off a pass | looked complete | `complete: false` |
| One forged packet with an impossible date | **receiver crashed** | rejected, station keeps running |
| Edit the date or satellite id of a recording to hide a replay | `accept` | not accepted |
| Submit an empty recording | `accept` | not accepted |

The last two apply to the hardened entry point `detect/run_secure.py`; the held-out numbers are for the locked
detectors without it. Its three optional content warnings have **no measured false-alarm rate yet**. Still open:
interference that hides inside the signal band or stays weak; false alarms on new stations; protection of future
updates to the frame archive; hash-pinned dependencies. Details:
[`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md), [`SECURITY_CHANGES.md`](SECURITY_CHANGES.md).

### Response

| The station says | Meaning | Operator action |
|---|---|---|
| `bad_tag` | forged or damaged packet | keep the log; many in a row means injection |
| `replay`, `rollback`, `stale` | old data sent again | keep the log; if everything is stale, check the clock |
| missing frames, incomplete pass | lost or removed | compare with another station; consider jamming |
| `bad_signature` | end of pass not from the source | distrust the pass; rotate keys |
| `quarantine` | evidence of attack | do not use the data; keep it unchanged |
| `flag` | needs a person | read the reasons |

Data is quarantined, never deleted: deleting automatically would let an attacker erase evidence.

## 7. The working prototype

<figure>
<img class="shot" src="figures/demo_ui_replay.png" alt="Demo interface: frames 4, 5 and 6 re-sent by the attacker are rejected as replays; 16 genuine frames accepted.">
<figcaption><b>Figure 5.</b> The demo interface showing the recorded test between two Raspberry Pi (10 December). The
attacker's PC re-sent frames 4, 5 and 6; the station rejected all three and accepted the 16 genuine ones.</figcaption>
</figure>

| Level | What runs | Command or evidence |
|---|---|---|
| Laptop, no hardware | signed link: 7 attack scenarios and 4 protections, about 15 s | `python -m bench.demo_link --sim` |
| Laptop, no hardware | attack a real recording, then detect, 1 to 2 minutes | `python scripts/demo.py` |
| Laptop | the interface above, with recorded sessions | `python -m demo.server` |
| Two Raspberry Pi 4 and a PC attacker, network | clean, replay inside pass, forged frame, dropped frames, old pass: **all 5 as expected**; a clean pass also through a phone hotspot (16/16) | `docs/BENCH_LOG.md`, 2026-12-10 |
| Two Raspberry Pi 4, two ADALM-PLUTO, wired cable | **16 signed frames sent by radio: 16/16 accepted**; the same capture presented again: 16/16 rejected as `rollback` | `docs/BENCH_LOG.md`, 2026-12-11 |
| Two Raspberry Pi 4, two ADALM-PLUTO, wired cable | a recording sent by radio and judged on the received signal | operator-reported, below |

**Signed link by radio** (11 December, `docs/BENCH_LOG.md`, decision P2-66): the satellite Pi sealed the 16 frames of a
real FUNcube-1 pass and its Pluto sent them once on our own 2-FSK link, at 433.92 MHz and -60 dB transmit gain, over an
SMA cable with no antenna. The station Pi decoded all 16, byte for byte, and accepted them: signature, counter, chain and
pass number all valid. Received level -54.3 dBFS against a floor of -79.0 dBFS in the link band; carrier offset 1,173 Hz.
**Limits:** one clean pass on a clean cable; the attacks were not sent by radio; frames were sealed before and verified
after the transmission, not in real time; the freshness window was not exercised. A first test with unsigned frames put
only 8 of 16 on air because of a badly sized file; all 8 were received, and the corrected file gave 16/16.

**Recorded signal by radio** (operator-reported; **not yet entered in `docs/BENCH_LOG.md`**): 433.92 MHz, wired, no antenna;
carrier offset 1,031 Hz; noise floor -77.1 dBFS against a clean in-band median of -55.0 dBFS. The clean recording was
accepted; a 2,800 Hz tone injected at 0 dB SNR was quarantined. **Negative result:** the reference decoder recovers 4
packets from the original audio, 2 after re-encoding and 0 over the radio chain, so no frame of the
satellite's **original** signal was decoded end to end over radio. The transmit level is limited in software only (-40 dB, decision P2-42).

The network test used the link as it was before the protections of section 6; those are tested on a laptop and have
**not yet been re-run on the Raspberry Pi**.

<div class="keep">

## 8. Metrics, efficiency and accessibility

The cost of signing, measured on a Raspberry Pi 4:

<table class="tiles">
<tr>
<td><span class="big">22.8 µs</span><br>to sign a frame</td>
<td><span class="big">26.3 µs</span><br>to verify it</td>
<td><span class="big">0.015 %</span><br>of the frame's airtime spent computing</td>
<td class="weak"><span class="big">+102 B</span><br>per frame: +36.6 % airtime</td>
</tr>
</table>

</div>

| Metric | Value | Where measured | Source |
|---|---|---|---|
| Detection and false alarms | section 5 | held-out set | `eval/out/holdout_p2/report.md` |
| Detection latency, replay | at the first copied frame | Phase 1 test split | `eval/results.md` |
| Detection latency, interference model | median 9 s (max 226 s); line screen decides at end of pass | Phase 1 test split | `eval/results.md` |
| Runtime per recording | 35 to 40 s (replay v1) | Raspberry Pi 4, single runs | `docs/BENCH_LOG.md` |
| Peak memory, detector | about 590 to 620 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |
| Full reception of one frame | 33 µs (median) | Raspberry Pi 4, offline benchmark | `docs/BENCH_LOG.md` |
| Peak memory, link process | about 95 MiB | Raspberry Pi 4 | `docs/BENCH_LOG.md` |

**Accessibility and cost.** CPU only, no GPU, open data, open-source dependencies. Everything except the radio bench
runs on a laptop with no purchase. The detector runs on a Raspberry Pi 4 with 1.8 GiB of memory. Each alert is a
sentence an operator can read.

## 9. In development: a deep interference detector

Interference is our weakest detector, so after the held-out run we trained a small neural network and averaged its
score with the deployed gradient boosting.

<figure>
<img src="figures/v5_strength.svg" alt="On development data, adding the network raises detection at every interference strength, most for medium and weak interference.">
<figcaption><b>Figure 6.</b> Interference recordings found at 5 % recording false alarms, by interference strength.
<b>Development data only</b> (765 recordings, 22 stations, whole stations held out).</figcaption>
</figure>

| Development data | Deployed method | With the network |
|---|---|---|
| Interference recordings found, at 5 % recording false alarms | 37.3 % | **78.1 %** |
| Attacked windows found, at 1 % window false positives | 40.9 % | **83.7 %** |
| Worst-station window false alarms | 1.9 % | 1.9 % |
| Evasion just below threshold | 2 % | 43 % |
| Evasion, intermittent | 13 % | 12 % |

It passed a pass criterion written beforehand, but **this is not an independent result**: the way of combining the two
models was chosen on the same stations. It is unsigned, was not part of the held-out run, is not the default, uses
about twice the memory (1.1 GB), and has not run on the Raspberry Pi. It needs one locked run on new observations.
Source: `eval/out/v5/report.md`.

## 10. What it does not do

1. False alarms are high on stations the system has not seen (27.2 %).
2. Interference detection is partial, and 0 % just below the threshold (section 9 is a candidate fix, not confirmed).
3. Only 3 of 78 TechSat-1B held-out observations had enough frames for frame attacks.
4. Unsigned data cannot be authenticated; a careful forgery can pass.
5. A shared link key: a stolen station can forge frames unless the source signature is used.
6. Radio: the signed link was shown for one clean pass on a cable, with our own modulation; no frame of the satellite's
   original signal was decoded over the radio chain.
7. Software trust anchor, no revocation.
8. Replay v2.1 was designed after seeing development data; the held-out run is its first independent test.

## 11. Reproducibility

```bash
./setup.sh && make demo                          # pinned dependencies, Python 3.11 to 3.14
python -m bench.demo_link --sim                  # the signed link under attack
python eval/lock.py check --name replay_v21      # models and code are the ones that were tested
python -m pytest -q                              # the test suite
```

- Every decision, including the failed ones: [`PROGRESS.md`](PROGRESS.md).
- Data: SatNOGS recordings (CC BY-SA 4.0). Raw files are not redistributed; manifests with URLs and SHA-256 are.
  The dataset tables are rebuilt with the steps in [`../README.md`](../README.md) section 5.2. The link demo does not
  need them: it uses the committed sample frames.
- The charts are drawn from the result files by `scripts/report_figures.py`.
