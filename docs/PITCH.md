# Pitch: 7 minutes, then 3 minutes of questions

Numbers come from [`PHASE2_REPORT.md`](PHASE2_REPORT.md). Say nothing that is not in it.

## Before you go on

- [ ] `python -m bench.demo_link --sim` runs on the presenting laptop (last line of each block says as expected / BLOCKED).
- [ ] `python -m demo.server` is open at http://127.0.0.1:8765/?present=1 in a second tab (backup if anything fails).
- [ ] Terminal font large. Window already in the repository folder.
- [ ] **Do not demo v5** (`detect/run_v5.py`): it flags one of the clean sample recordings.
- [ ] If showing the Pis: follow [`DEMO_DAY_NETWORK.md`](DEMO_DAY_NETWORK.md), **section 0 first**.
      **Rehearse: the new protections have not run on the Pis yet.**

## Slides and script

| # | Time | Slide | Say |
|---|---|---|---|
| 1 | 0:00–0:40 | **A failure you cannot see.** One satellite pass, one forged frame, a normal-looking map. | "Farmers, insurers and rescue teams act on satellite data. If someone replays or forges it, the pipeline keeps running and nobody notices. Can a stored signal be authenticated?" |
| 2 | 0:40–1:30 | **Four attacks:** jamming, spoofing, meaconing, replay. | "An attacker with a cheap radio can drown the signal, imitate the satellite, or record it and send it again." |
| 3 | 1:30–2:30 | **Two lines of defence** (architecture diagram). | "If the satellite signs each frame, we don't guess: we reject. If it doesn't, like the real recordings we use, we detect, explain why, and measure how often we are right." |
| 4 | 2:30–4:30 | **Live: attack it.** Terminal. | See below. |
| 5 | 4:30–5:30 | **Tested once on data we had never seen** (145 observations). | "Replay: 98 %. A replay we changed by one byte to evade us: 92 %. The full standard attack raised an alarm 183 times out of 183." |
| 6 | 5:30–6:20 | **Where it fails.** 19 % false alarms; jamming 52 % (43 % on the SNR grid, 195/450), 0 % just under threshold. | "False alarms are 19 %, mostly on stations we had never seen. Weak jamming gets through. We would rather tell you than have you find it." |
| 7 | 6:20–7:00 | **We attacked ourselves:** 19 weaknesses, 12 fixed, 3 reduced, 4 open. | "Signed data can be verified. Unsigned data can only be questioned. Sign at the source: it costs 102 bytes and 23 microseconds." |

## Live demo (2 minutes)

```bash
python -m bench.demo_link --sim
```

It scrolls; stop on three lines and read them aloud:

1. **(c) forged frame** → `REJECT bad_tag`: "One byte changed. Rejected."
2. **(f) jammed, then replayed an hour later** → `BLOCKED stale`: "This is how car key fobs get stolen. It doesn't work here."
3. **(i) edited log** → `BLOCKED, fails at line 3`: "Editing a line without the key is detected at that line."

Then switch to the browser tab and show one held-out result and the frame-by-frame log.

If the terminal fails, stay in the browser: it replays recorded sessions with no hardware.

## Questions to expect

**Why is the false-alarm rate so high?**
Two stations we had never seen produce 35 of the 73. On stations we had seen it is 10 %. A likely fix is a clean
template per station; our attempt failed its own pass criterion, so we did not ship it.

**Did you try deep learning?**
Yes. A small network averaged with our gradient boosting found 78 % of jamming recordings on development data, against
37 % without it. We don't claim it: we chose how to combine them on that same data, and it has not been tested on new
data. Every held-out number uses the simpler detector.

**Did you tune on the test set?**
No. Rules, script and attack recipes were signed before the run, and it ran once.

**What stops an attacker who has your code?**
On the signed link, the code does not help without the key. On unsigned recordings it does help them, and we have
not tested an attacker who adapts to our thresholds.

**What if the station is stolen?**
It holds the shared key, so the thief can forge frames. With the optional source signature they still cannot sign as
the satellite. A real mission needs key revocation and hardware key storage; we have neither.

**Can a satellite afford the signature?**
102 bytes per frame, about 37 % more airtime for our 256-byte frames. The computation is negligible: 23 µs on a
Raspberry Pi. For tiny beacons the size cost is much higher (232 % on 44 bytes), and that is the real limit.

**Can you prevent jamming?**
No. We notice it: missing counters on the signed link, spectral detection on recordings.

**Did it work over real radio?**
Partly. On 2026-12-09 an unsigned recording went from one Pluto to the other over an SMA cable (433.92 MHz, TX gain
-60 dB, RX gain 30 dB, no antenna, no attenuator: software cap only). Noise floor -77.1 dBFS, received level -55.0 dBFS,
carrier offset about 1 kHz (947 to 1,190 Hz across five captures). **0 frames were decoded through the radio chain**
(cause not identified). Our detector judged the demodulated audio of the tone-attack capture: quarantine, confidence
1.0. The detector places the line at 2,789 Hz (width 47 Hz) for the 2,800 Hz tone (2026-12-11 run of detect/run.py on
the demodulated audio of rx_att). The signed link was tested over the network only, never through the radios.

**Why trust a software anchor?**
The challenge allows it. It protects against changed models and forged data, not against someone who controls the
station's operating system.

**What would you do next?**
Test the new network once on recordings it has never seen, per-station enrollment to cut false alarms, and a secure
element for the keys.

**Is the radio transmission safe?**
Cable only, no antenna, transmit gain limited in software and reset after each use. No fixed attenuator: the
-40 dB cap is in software only.
