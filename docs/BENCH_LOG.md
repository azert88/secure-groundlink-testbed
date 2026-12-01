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

## Sessions

(none yet)
