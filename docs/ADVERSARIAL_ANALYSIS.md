# Adversarial analysis: evasion, attacks and hardening

2026-12-10. Read-only review: no detector, model, threshold or locked file was changed. The held-out raw data was not opened.

**Update, same day:** most findings are now fixed or reduced. Status of each, plus one new finding (19), in
[`SECURITY_CHANGES.md`](SECURITY_CHANGES.md). The text below describes the system as reviewed, before the fixes.

## 1. Bottom line

- The signed link stops what it was built to stop (modified frames, in-pass replay, replay of an already received pass). It has three gaps: a pass the station never received can be replayed later, a cut-off pass looks complete, and one junk packet crashes the receiver.
- The detectors on unsigned recordings can be bypassed **without any signal processing skill**: edit `metadata.json`, rename the files, replay within 60 s, or forge a frame with a plausible counter. All give verdict `accept`.
- No detector can authenticate an unsigned recording. `accept` means "no evidence of attack found", not "authentic". Only a signature made at the source answers the Track 1 question with a yes.

## 2. Who can attack

| ID | Attacker | Can do | Covered today |
|---|---|---|---|
| A1 | Radio only, near the station | jam, replay, transmit forged frames, record and delay | partly (detectors, envelope) |
| A2 | Touches files or packets after reception | edit, rename, drop, backdate | well for signed streams, poorly for raw folders |
| A3 | Knows the code and thresholds | tune an attack until it stays under every threshold | no (never tested, W12) |
| A4 | Contributes data (crowdsourced stations, future archive updates) | poison archive, templates or training data | only because the models are frozen |
| A5 | Controls a station or holds the key | forge valid envelopes | no |

## 3. Reproduced attacks

`python scripts/redteam_probe.py` (frames and trust layer only, sample pass 14932721; run with Python 3.14.7). Controls: the clean pass is accepted, and an honest next-day replay is quarantined.

| ID | Attack | Result |
|---|---|---|
| L1 | Jam a pass, record it, send it later | 16 / 16 accepted, even with timestamps from 1970 |
| L2 | Cut a pass after 5 of 16 frames | 5 accepted, 0 reported missing |
| L3 | One unsigned packet with a huge timestamp | receiver raises `ValueError` and stops |
| D1 | Empty `demoddata/`, no audio | `accept` |
| D2 | Frame files renamed without a timestamp | `accept`, 0 frames examined |
| D4 | Next-day replay, `start` in metadata set to 2000 | `accept` |
| D5 | Next-day replay, `id` in metadata set to the source observation | `accept` |
| D6 | Replay delayed by 45 s | `accept` |
| D7 | 3 forged frames (random payload) placed in natural counter gaps | `accept` |
| D8 | One file with an impossible date in its name | detector crashes |
| D9 | Many frame files | 200: 1.3 s, 400: 4.9 s, 800: 21.5 s (quadratic) |

D-rows give the same result with replay v1 and v2.1 (D9 timed on v1 only).

## 4. Findings

"Locked" means the file is listed in a signed lock: fix it in a new file or a new version with its own gate.

### Must fix

**1. One junk packet stops the station** (L3; `bench/link_signed.py` `fmt_row`; not locked)
- What: the receiver prints every packet, including rejected ones.
- Problem: the timestamp is formatted before anyone trusts it. A huge value raises and ends `link_net.recv`.
- Fix: format the time only if it is in a sane range, and catch errors per packet in the receive loop.
- If skipped: anyone on the network switches the station off with 102 bytes.

**2. A never-received pass can be replayed at any time** (L1; `bench/link_signed.py` `Receiver.receive`; not locked)
- What: anti-replay only rejects session numbers (epochs) that are not newer than the last accepted one.
- Problem: if the attacker jams a pass and records it, its epoch is still new. This is the "RollJam" attack on car keys.
- Fix: on the first frame of a new session, reject if its time is more than N minutes from the station clock. The sender must then stamp the sealing time (today the demo stamps the recorded frame time). Use an authenticated time source.
- If skipped: old telemetry is accepted as live.

**3. "accept" when nothing was checked** (D1, D2; `detect/run.py`, `detect/frames_io.py`; locked)
- What: files without a timestamp in their name are skipped silently.
- Problem: with nothing left to examine there are no alerts, so the verdict is `accept`.
- Fix: a new input-check file in front of the detectors: 0 frames and no audio, or any skipped file, gives `flag: not verified`.
- If skipped: the cheapest evasion is to break the input.

**4. Editing metadata turns off cross-pass replay detection** (D4, D5; `detect/frames_io.read_metadata`; locked)
- What: the archive search only looks at passes before `start`, and ignores the pass named by `id`.
- Problem: both values come from a file the attacker can edit.
- Fix: in the same input check, require `start` close to the first frame time, and flag an `id` already archived with a different start. Long term, take both from a signed station record.
- If skipped: one edited line defeats the replay archive.

**5. A fast replay counts as proof of authenticity** (D6; `detect/replay_det.py`; locked)
- What: the same bytes within 60 s of an archived reception are read as "another station heard it too".
- Problem: a relay or delayed replay falls in that window. When timestamps look batched the window is 1800 s, and an attacker can cause that by breaking the counter-time line (from code, not reproduced).
- Fix: new replay version: corroborate only if the archived copy comes from a different station ID that is trusted.
- If skipped: near-live replay is invisible.

**6. Forged frames with a plausible counter are accepted** (D7; sequence evidence `content` is off in fusion, decision 100)
- What: nothing checks the payload of a frame whose counter and time fit.
- Problem: random bytes pass. The content check was disabled because of false alarms on one station.
- Fix: no detector fixes this reliably. Sign at the source. Meanwhile report such frames as `unauthenticated`.
- If skipped: false telemetry enters the data as normal.

### Should fix

**7. A truncated pass looks complete** (L2; not locked)
- Problem: nothing says how many frames a pass had; the network `END` message is unsigned.
- Fix: a final signed message with the frame count and the hash of the last envelope. Sign it with Ed25519 and finding 10 is solved too, for 64 bytes per pass.

**8. Interference has blind spots by design** (from code and config, not reproduced; locked)
- Short bursts: the model needs 3 of 5 windows and the line screen needs more than 30 % of windows. Bursts that touch at most 2 windows in any 5 never alert, however strong.
- Inside the satellite's downlink band the line screen never flags, and that is where jamming hurts most.
- Lines wider than 200 Hz are reported but never flag.
- Whole-pass interference is nearly invisible to the v2 model (features are relative to the recording's own median; W6).
- Fix: new version that counts bursts over the whole pass, and let `jam_v1` (power plus frame loss) raise at least `flag`; today it never changes the verdict.

**9. A crafted folder crashes or stalls the detector** (D8, D9; locked)
- Fix: in the input check, reject impossible dates and cap the number of frames (a few thousand).

**10. One shared key for sender and receiver** (`trust/`)
- Problem: a stolen station can forge any frame. Key files are written with default permissions and no encryption.
- Fix now: create `keys/private/*` with mode 600. Later: per-pass Ed25519 signature at the source (finding 7), hardware key storage, a way to revoke a key.

**11. Deleting the anti-replay state reopens every old pass** (`trust/session_keys.py` `EpochState.last`; not locked)
- Fix: if the state file is missing, refuse to start unless the operator passes an explicit init flag.

**12. Model files can run code** (`detect/interference_det.py:136` uses `pickle`; `detect/run.py` options `--model`, `--no-verify`)
- Problem: `--model <file>` loads a pickle that the signed lock does not cover. `config.yaml` is also outside the `fusion` lock.
- Fix: new entry point refuses any model or config whose hash is not in a lock; never load a model received from someone else.

**13. The checking key sits next to the files it checks** (`keys/public/`)
- Problem: whoever can edit a model can also replace the public key and re-sign.
- Fix: keep the key fingerprint on the station, outside the repo, and compare at start-up.

**14. False alarms help the attacker**
- Problem: held-out: 73 / 376 clean or benign recordings not accepted; station 5296: 20 / 28 (`eval/results_p2.md`). Operators learn to ignore alerts.
- Fix: per-station thresholds from enrollment passes that are trusted (see 15).

**15. Poisoning, once the archive or templates update**
- Problem: today they are frozen and signed. A live station must add passes, and an attacker's frames would then mark real ones as replays, or widen a station's "normal".
- Fix: add only signed or manually reviewed passes, keep each update signed and reversible, never enroll during an alert.

### Nice to have

16. The demo server (`demo/server.py`, localhost only) does not check `Origin`, so any web page open in the browser can start a detection run. Require a custom header.
17. `requirements.txt` pins versions, not file hashes. Add a hashed lock file and install with `--require-hashes`.
18. `link_net.recv` keeps every row in memory until `END`. Cap it.

## 5. Evasion of the detectors: what is already measured

| Evasion | Result | Source |
|---|---|---|
| Near-copy replay (1 byte changed) | v1 134 / 466 found, v2.1 430 / 466 | `eval/results_p2.md` (held-out) |
| Cross-pass replay | 1 / 25 found | same |
| Interference just under threshold | 0 / 33 found | same |
| Intermittent / drifting interference | 16 / 46 and 13 / 41 found | same |
| Weak interference (SNR 20-30 dB) | 0.04 detected | `eval/results.md` |
| Frame deletion | 0 / 21 found | `eval/results.md` (Phase 1) |
| Forged frame on TECHSAT 1B | sequence detector cannot alert | decision 81 |

Predicted from code, not measured: v2.1 only matches near-copies that keep the counter, or differ in at most 5 bytes within a run of 2 or more. An attacker who changes 6 or more bytes and writes a plausible new counter is in case D7.

## 6. Adversarial machine learning

| Threat | Here | Defence |
|---|---|---|
| Crafted input that fools the model | The model is gradient boosting (no gradients), but A3 can try waveforms offline without limit until the score is under tau. Over the air the attacker can only add energy and does not control the channel, which makes this harder. | Keep the rule-based checks beside the model; do not publish live thresholds; vary the window offset per pass |
| Gradient attack on SRNet (`dl/`, no results yet) | A neural network is easier to attack than the current model. By construction its three views also remove an interferer that lasts the whole pass and is wider than about 500 Hz, except at its edges. | Add a view against a trusted clean template; run the adaptive test below before it ever decides a verdict |
| Training data poisoning | SatNOGS is crowdsourced. Raw files are checked by SHA-256 against the manifest, which stops later changes, not bad data at collection time. | Station-grouped splits (already done); review new stations before they train anything |
| Model tampering | Signed locks | Findings 12 and 13 |
| Alarm flooding | A cheap attacker can raise alerts at will to hide a real one | Rate and group alerts; never auto-delete data on an alert, quarantine it |

**Missing test (W12, plan item S7):** an adaptive attacker. Search interferer frequency, width, duty cycle and strength against the frozen detector on train and calib data, keep the strongest attack that is not detected, and report it. Write the gate first. This is the one number that says how robust the system is.

## 7. Securing every layer

| Layer | In place | Add |
|---|---|---|
| Radio | interference detectors, `jam_v1` advisory | Jamming cannot be prevented, only detected and survived: error-correcting code, a second station, a directional antenna |
| Source authentication | HMAC envelope in mode B | Per-pass signature (7), freshness (2). Signing at the **station** only proves what the station received, not that the satellite sent it |
| Transport | hash chain, strict or resync gap policy | crash fix (1), size limits (18), firewall the UDP port to the known peer |
| Keys | per-pass HKDF keys, anti-rollback, private keys not in git | file mode 600, revocation, protected state file (10, 11) |
| Detector input | none | input check (3, 4, 9) |
| Detection | replay, sequence, interference, line screen | new versions for 5 and 8, adaptive test |
| Models and code | Ed25519 locks | pinned fingerprint, no outside pickles, hashed dependencies (12, 13, 17) |
| Station computer | not reviewed | SSH keys only, updates, non-root user, authenticated time |
| Operation | verdict with reason | an `unauthenticated` state distinct from `accept`; append logs to a hash chain; written steps for key loss |

## 8. Order of work

1. **Small, unlocked code:** findings 1, 2, 7, 11, key file mode (10). Each has a one-case test already in the probe (L1-L3).
2. **One new file, no score change on good input:** input check for 3, 4, 9, 12.
3. **New versions, gate written first:** 5, 8, adaptive test. Report next to v1 / v2.
4. **Architecture, for the report as future work:** source signatures, hardware keys, revocation, poisoning-safe updates.

For the presentation: state the limit plainly. Signed link: tampering and replay are rejected deterministically (once 1, 2 and 7 are fixed). Unsigned recording: the detectors give evidence, never proof.

## 9. Not checked

- Audio path: nothing in section 4 or 6 about interference was run here.
- The unit test suite was not run (no code under test changed).
- RF behaviour: nothing transmitted. Raspberry Pi and Kali configuration not inspected.
- Not reviewed in depth: `bench/` capture and DSP scripts, `data/` download scripts, `eval/` scripts, demo front-end escaping.
