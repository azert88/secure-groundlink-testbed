# Progress log — dataset build (DATASET_SPEC.md)

Last update: 2026-11-02 (Phases O and P done, decisions 102–106).

## Status by phase

| Phase | Status |
|---|---|
| A — Satellite selection | **Approved** (2026-10-30): TECHSAT 1B (9k6) + FUNCUBE-1 (1k2) |
| B — Download | **Complete**: 96/96 observations (60 TECHSAT 1B, 36 FUNCUBE-1); the last 29 FUNCUBE-1 were downloaded by the user outside Claude Code |
| C — QC | **Approved** (2026-10-30) with decisions 48–52; rerun with per-satellite rewrite windows (same counts); positive control run |
| D — Tables | **Approved** (2026-10-30): `data/tables/{observations,frames,windows}.csv`, `data/labels/labels.csv`; 77 obs, 990 frames, 71 114 windows; rebuild byte-identical |
| E — Splits | **Approved** (2026-10-30), with decisions 55–58; audio flag of 2 frame-set observations updated (assignments unchanged) |
| F — Recipes | **Done, at STOP**: `attacks/`, `data/make_recipes.py`, 1017 recipes in `data/recipes/` (regenerated after decision 62); 75 tests pass. Phase G resumable (`--resume`); full run to be launched by the user |
| G — Features | **Done** (run by the user): 77/77 observations in `data/features/` (`runtime.json`, finished 2026-10-30 21:48 UTC) |
| H — Validation | **Done** (run by the user; shortcut check revised and rerun from the cache, 2026-10-31): all 7 checks pass, shortcut test with 5 documented limitations (see Phase H) |
| I — Datasheet | **Done** (2026-10-31): `data/DATA.md` sections 1–8 (Datasheets for Datasets) + provenance appendix; source licence checked (SatNOGS Network and DB: CC BY-SA 4.0). **Dataset frozen for detector training** (SHA-256 fingerprints in DATA.md section 8). 83 tests pass |
| J — Replay detector | **Approved** (2026-11-01): locked, test F1 1.000, FPR 0 |
| K — Sequence detector | **Version 1 is the reported result** (locked, test per-obs recall 0.29, FPR 1.26 %); version 2 (changes a, b of decision 84) is a planned fix, not built (decision 85) |
| L — Interference detector | **Done, at STOP** (2026-11-01): version 1 locked; test AUC 0.84 but FPR 34–36 % at the calibrated threshold (station shift, decision 89); `detect/run.py` prototype runs it on a raw folder; **v2 (post hoc, decision 92)** locked and tested once: FPR clean / benign 0.14 % / 0.16 %, TPR 0.48 |
| N — Fusion and standard test | **Done** (2026-11-02): line screen + fusion, dev on train + calib, sequence v2 gate failed (v1 kept, content off in fusion, decision 100), lock 08:07 UTC, standard test run once: 0 / 44 false alarms, replay 1.00, sequence 0.31, interference 0.58 |
| O — Near-copy evasion, results table | **Done** (2026-11-02): near-copy replay 0 / 133 named replay (exact 133 / 133), 52 % still not accepted via sequence alerts; `eval/results.{md,json}` |
| P — Packaging | **Done** (2026-11-02): `attacks/run_attack.py`, `scripts/demo.py` / `make demo`, `data/sample/` (2 obs), pinned `requirements.txt` (Python 3.11–3.14), `setup.sh`, `environment.yml`, `README.md`, anonymity scan; 151 tests pass |
| M — Trust layer | **Done, at STOP** (2026-11-02): per-frame HMAC envelope (`trust/envelope.py`), 9 deterministic rejection tests, 102 B and ~4.5 µs per frame |

## Phase A — what exists

| File | Purpose |
|---|---|
| `config.yaml` | All parameters (API politeness, selection window and thresholds, mode classes, gr-satellites pin, focus list) |
| `data/satnogs_api.py` | Shared polite SatNOGS client (cache, throttle, backoff, pagination, token from `.env`) |
| `data/select_satellites.py` | Phase A: offline pre-filter (`--prefilter-only`), full ranking (default), focused run (`--focus`) |
| `tests/test_select_satellites.py` | 14 offline tests (mode classes, filename timestamps, burst period, counter regex, client cache/retry/token, pre-filter, early stop, filter guard) |
| `data/selection/prefilter.json` | Output of the offline pre-filter (45 candidates kept) |
| `data/selection/focus.json`, `focus.md` | Output of the focused run (written when the run ends) |
| `.gitignore`, `.env.example` | `.env` (token), `.venv/` and `data/cache/` are never committed |

## Phase A — pipeline as run

1. SatNOGS DB: full satellite and transmitter lists (2 requests, cached).
2. Mode filter: catalogued NORAD (< 90000), satellite status `in orbit`, transmitter alive,
   mode AFSK 1200, BPSK 1200, FSK 9600 or GMSK 9600 → 178 (satellite, class) candidates.
3. Offline gr-satellites filter (no API calls): satellite present in gr-satellites AND a
   gr-satellites transmitter of compatible modulation at the same baud → **45 candidates
   (43 satellites, 53 transmitters)**: 15 narrow_1k2, 30 fsk_9k6.

   | class | mode OK | not in gr-satellites | in gr-satellites, other mode/baud | kept |
   |---|---|---|---|---|
   | narrow_1k2 | 60 | 40 | 5 | 15 |
   | fsk_9k6 | 118 | 86 | 2 | 30 |

4. Focused scan (current plan, replaces the full 45-candidate ranking):
   - 9k6: TECHSAT 1B (NORAD 25397), already fully scanned from cache:
     **290 good observations with demoddata, 24 stations, exact count** (passes 50 / 10).
   - 1k2: FUNCUBE-1 (NORAD 39444) + the 2 best other 1k2 candidates from a one-page probe.
   - 1k2 transmitters stop paging as soon as they reach 50 good observations with demoddata
     from 10 stations (counts are then lower bounds, flagged `stopped_early`).
   - For each: burst period from 3 observations, counter/uptime fields from the
     satnogs-decoders struct, gr-satellites name.

## Phase A — results (focused scan, all counts exact, window 2026-08-30 .. 2026-10-29)

| name | NORAD | class | gr-satellites name | good obs | with demod | stations (with demod) | burst period | regular | frames/burst | counter / uptime |
|---|---|---|---|---|---|---|---|---|---|---|
| TECHSAT 1B | 25397 | FSK 9k6 | GO-32 | 470 | 290 | 24 | 30 s | 93% | 3 | none (AX.25 only) |
| FUNCUBE-1 | 39444 | BPSK 1k2 | AO-73 | 378 | 69 | **7** | 5 s | 100% | 1 | `seqnumber` (24 bit, gr-satellites `funcube` parser) |
| CUAVA-2 | 60527 | BPSK 1k2 | CUAVA-2 | 97 | 57 | **6** | 31 s | 100% | 3 | none (AX.25 only) |
| Waratah Seed-1 | 60469 | BPSK 1k2 | WS-1 | 112 | 54 | **8** | 31 s | 75% | 3 | none (AX.25 only) |

- One-page probe of the other 1k2 candidates (good obs with demoddata on page 1 / stations): CUAVA-2 17/3,
  Waratah Seed-1 12/4, ITASAT 1 10/3, RANDEV 4/4, SATURN 3/2, Eaglet 1 2/2, others 0.
- The SatNOGS DB lists no satnogs-decoders struct for any of the 4 satellites; counter fields were
  checked in the gr-satellites telemetry parsers instead (offline, pinned v5.9.0 source).
- API cost of the focused run: 40 network requests; the rerun after the bug fix used 0 (cache only).

### Problems found
1. **No 1k2 candidate meets the 10-station threshold** (best: Waratah Seed-1 8, FUNCUBE-1 7).
   Passing it needs a decision (see open items).
2. Demoddata filename suffixes vary: none, `_1`, `_0015`, `_g0` / `_g1`. The first parser missed
   `_gN` and crashed the report; fixed and tested.
3. TECHSAT 1B files come in `_g0` / `_g1` pairs with the same timestamp (probably two decoder
   branches). They may be identical frames: natural duplicates the replay detector must
   learn. To check in Phase D by hash.
4. Some FUNCUBE-1 observations have many files with the same second and `_0000`..`_0015`
   suffixes (e.g. 16 files at one timestamp). Their timestamps are probably write times, not
   reception times, so the timing features are unreliable there. To check in Phase C.
5. The 3 TECHSAT 1B observations used for the burst period all come from one station (4188).

## Phase B — pilot results (2026-10-30)

Script `data/download_satnogs.py` (`--plan`, `--pilot`, `--full`); tests `tests/test_download_satnogs.py`.
Plan `data/download/plan.json`; report `data/download/pilot_report.json`; provenance in
`data/raw/manifest.csv` (135 file rows) and `data/DATA.md`.

| obs | satellite | station | scheduled s | audio s | demod files | requests | MB | time s |
|---|---|---|---|---|---|---|---|---|
| 15004025 | TECHSAT 1B | 4451 | 180 | 176.3 | 2 | 4 | 2.88 | 12 |
| 15287655 | TECHSAT 1B | 5049 | 913 | 879.2 | 4 | 6 | 7.77 | 19 |
| 15179622 | TECHSAT 1B | 5065 | 585 | 420.8 | 2 | 4 | 4.58 | 13 |
| 15123656 | FUNCUBE-1 | 4011 | 438 | 433.8 | 82 | 84 | 15.10 | 266 |
| 15242426 | FUNCUBE-1 | 4272 | 296 | 294.6 | 30 | 32 | 4.53 | 102 |

- 1 request per file, no retries; measured 3.18 s per request; all audio 48 kHz mono.
- Projection for the full download (76 observations): 1161 requests, about 1.0 h, about 0.55 GB
  (TECHSAT 1B: 6.5 requests and 5.1 MB per observation; FUNCUBE-1: 25.1 requests and 9.7 MB).
  Under the 4 h limit, so no cuts are needed.
- **Problem**: 2 of 3 TECHSAT 1B audio files are shorter than the scheduled observation
  (-164 s and -34 s). The Phase C rule (|audio - (end - start)| > 10 s → reject) would reject them.
  The audio length is not in the API record, so it is only known after download.

## TECHSAT 1B frame analysis (all 60 downloaded observations, 2026-10-30)

- 327 frame files → 239 canonical frames (`_g0` / `_g1` are byte-identical copies).
- 200 frames are 44-byte beacons containing ASCII `TechSat-V4.2`; bytes 6..9 are a
  little-endian uint32 seconds counter that rises by 30 between consecutive beacons
  (= the 30 s burst period). 39 frames are 1–40 bytes (fragments; content not identified).
- Frames are not AX.25 framed, so the AX.25 plausibility check marks all of them invalid;
  it must be replaced by a beacon check (length 44 + `TechSat` marker).
- Same beacon content can appear at different timestamps (natural repeats).
- **Only 7 of 60 observations have >= 10 canonical frames** (most passes decode 1–3 beacons).
  In the whole Phase A window only 20 TECHSAT 1B observations have >= 20 files (~10 canonical
  frames), from 4 stations (17 from one station). The fallback for short audio does not help:
  the frame count is the binding constraint.

## Phase C — results (2026-10-30)

Run: `.venv/Scripts/python data/qc.py` (exit 0, 28 tests pass). Outputs `data/qc_report.csv`, `.json`, `.md`.

| satellite | obs | audio QC pass | frame QC pass | both | fragments | flagged (review) | selected for audio |
|---|---|---|---|---|---|---|---|
| TECHSAT 1B | 60 | 55 | 7 | 7 | 53 | 0 | 40 (keep-first-40) |
| FUNCUBE-1 | 36 | 32 | 30 | 27 | 0 | 7 | 32 |

- Rejection reasons: TECHSAT 1B audio: duration mismatch 5 (−164.2, −34.3, −33.8, −16.2, +28.5 s);
  frame: < 10 canonical frames 53. FUNCUBE-1 audio: duration mismatch 4 (−17.8 to −30.5 s);
  frame: < 10 canonical frames 6. No sample-rate, channel or unreadable failures.
- timing_reliable (frame-QC passes): TECHSAT 1B 7/7 reliable; FUNCUBE-1 22 reliable, 8 unreliable
  (station 1763: 3 obs with all files in one second, counter-time consistency 0.0; stations 5155, 4434 ×2,
  4272, 2107: 2 frames in one second and consistency 0.75–0.90).
- TECHSAT 1B burst period remeasured on 3 stations (4188, 1664, 5049): 30 s on all three; the seconds
  counter steps by a median of 30 s too. Regularity 0.63 / 1.00 / 0.78 (missed beacons).
- 7 FUNCUBE-1 observations flagged for waterfall review: narrow lines 23–70 Hz wide, all at
  11.06–12.38 kHz, i.e. inside or at the edge of the satellite's own BPSK band. Some also have a wide line there.

### Problems found
6. **TECHSAT 1B narrowband screen is blind inside the data band**: f_edge comes out at about 24 kHz (Nyquist)
   on most observations, so the per-window median falls in the quiet band above 11 kHz and the whole
   117–11320 Hz FSK band counts as one wide "line" (35 obs). A real narrow RFI line inside it would merge
   into that region and not be flagged.
7. **FUNCUBE-1 flags are probably the satellite's own signal**: all 7 narrow lines lie at 11–12.4 kHz,
   where the downlink sits. The 200 Hz rule removes the main BPSK lobe but not narrow peaks inside it.
8. **TECHSAT 1B station 2968 (obs 15305494)** writes a byte-identical, suffix-free copy of each beacon
   4 s after the `_g0` file. The (timestamp, sha256) collapse does not merge them (different seconds), so the
   observation counts 13 canonical frames (about 8 distinct beacons) and its counter-time consistency is 0.18.
   It still passes frame QC by count. These are natural repeats the replay detector must not flag.

## Phase C — rerun with decisions 43–47 (2026-10-30)

| satellite | obs | audio QC pass | frame QC pass | both | fragments | flagged | selected for audio | timing reliable / unreliable (frame QC) |
|---|---|---|---|---|---|---|---|---|
| TECHSAT 1B | 60 | 55 | 6 | 6 | 54 | 0 | 40 | 6 / 0 |
| FUNCUBE-1 | 36 | 32 | 30 | 27 | 0 | 0 | 32 | 22 / 8 |

- Problems 6–8 are resolved by decisions 43–45.
- f_edge: TECHSAT 1B 10102–10336 Hz (median 10148), steepest drop median 11074 Hz;
  FUNCUBE-1 19523–22805 Hz (median 19523), steepest drop median 19535 Hz.
- Local-baseline line screen: no narrow line anywhere (0 flagged, 0 in_signal_band, 0 wide lines on 87
  audio-QC passes). The 7 old FUNCUBE-1 flags came from the global median; reviewed ok in `data/qc_review.yaml`.
  Signal band (decision 47) found on 23 of 32 FUNCUBE-1 audio passes, at about 10.6–12.6 kHz.
- Rewrites (decision 45): TECHSAT 1B only, 49 of 190 canonical frames (25.8%) had a byte-identical later copy,
  at 7 of 24 stations (4188 77.5%, 2968 62.5%, 2173 57.1%, 4460 50%, 5049 35.7%, 4755 16.7%, 1466 14.3%);
  delays 1–4 s. FUNCUBE-1: 0 rewrites on 831 frames.
- TECHSAT 1B frame set is now 6 observations from 3 stations (4188 ×3, 1664 ×2, 5049). 15305494 drops to 8
  frames (accepted, decision 45); 15080917 and 15091860 sit exactly at 10 frames.
- Burst period unchanged: 30 s on stations 1664, 4188, 5049.

## Phase C — positive control (decision 52, 2026-10-30)

| satellite / obs | interferer | −10 dB | 0 dB | +10 dB | +20 dB | +30 dB |
|---|---|---|---|---|---|---|
| TECHSAT 1B 15034285 | tone 4 kHz (inside FSK band) | **flag** | flag | flag | – | – |
| TECHSAT 1B 15034285 | noise 7 kHz, 150 Hz | **missed** (run 281 Hz wide, taken as a signal band) | missed | – | – | – |
| FUNCUBE-1 15123656 | tone 6 kHz | **flag** | flag | flag | flag | – |
| FUNCUBE-1 15123656 | noise 3 kHz, 150 Hz | **missed** (run 352 Hz wide, taken as a signal band) | missed | missed | – | – |
| FUNCUBE-1 15123656 | tone 11.65 kHz (inside downlink) | in_signal_band | in_signal_band | in_signal_band | – | – |

"–" = no line found. Tones ≤ 200 Hz are flagged down to +10 dB (TECHSAT 1B) and +20 dB (FUNCUBE-1).
**Problem 9**: a strong 150 Hz noise band is missed. Its run above +10 dB is wider than 200 Hz (filter
skirts), so the width rule calls it wide, and the signal-band detector then accepts it as a downlink.
The clean QC result cannot change with a fix (no hot run of any width on clean data), but the screen
has a blind spot. Needs a decision.

## Phase D — results (2026-10-30)

- `data/build_tables.py` (shared code: `detect/canonical.py`, `detect/features.py`). 77 observations
  (TECHSAT 1B 42, FUNCUBE-1 35), 990 frames (162 / 828), 71 114 windows (42 / 32 observations with audio).
- Two builds of 3 observations give byte-identical tables (decoded Vorbis is bit-identical).
- Decision 46 checked: 8 timing-unreliable observations have NaN dt_prev_s, dt_burst_s and burst_active;
  FUNCUBE-1 frames ordered by counter. 47 TECHSAT 1B frames carry rewrite copies (n_copies > 0).
- burst_active share of windows: FUNCUBE-1 16 %, TECHSAT 1B 2 % (1–3 beacons per pass). P_signal of
  TECHSAT 1B in Phase F rests on few windows.
- Incident: one large Ogg Vorbis write crashed the interpreter (Windows stack overflow, exit 0xC00000FD);
  fixed by writing in 4096-sample blocks.

## Phase E — results (2026-10-30)

| satellite | train | calib | test | test stations | frame obs in test |
|---|---|---|---|---|---|
| TECHSAT 1B | 26 | 8 | 8 | 1664, 4073, 4188, 5049 | 6 (extra cross-satellite set) |
| FUNCUBE-1 | 22 | 7 | 6 | 1763, 4806 | 5 |

- FUNCUBE-1 test: only 1763 and 4806 meet decision 30, so there was no choice. All 3 observations of
  1763 are timing-unreliable (batched writes), so 3 of the 5 FUNCUBE-1 test frame observations have NaN
  timing features. Calib uses stations 2107 and 4272 only.

## Phase C — positive control rerun (decision 55, 2026-10-30)

| satellite / obs | interferer | −10 dB | 0 dB | +10 dB | +20 dB | +30 dB |
|---|---|---|---|---|---|---|
| TECHSAT 1B 15034285 | tone 4 kHz | flag | flag | flag | – | – |
| TECHSAT 1B 15034285 | noise 7 kHz, 150 Hz | **flag** (−3 dB width 141 Hz, run 258 Hz) | flag | flag | – | – |
| FUNCUBE-1 15123656 | tone 6 kHz | flag | flag | flag | flag | – |
| FUNCUBE-1 15123656 | noise 3 kHz, 150 Hz | **flag** (−3 dB width 164 Hz, run 328 Hz) | flag | flag | – | – |
| FUNCUBE-1 15123656 | tone 11.65 kHz (inside TRAIN downlink) | in_signal_band | in_signal_band | in_signal_band | – | – |

SNR now uses P_ref (decision 56). TRAIN downlink regions (`data/downlink_bands.json`): FUNCUBE-1
10.90–12.40 kHz (15 of 19 TRAIN audio observations), TECHSAT 1B none (its FSK signal fills the band).
QC rerun: still 0 flagged and 0 in_signal_band lines on clean data. Problem 9 is closed.

## Phase F — results (2026-10-30)

- `attacks/` (common, replay, sequence, interference, benign, apply), `detect/counters.py`,
  `data/make_recipes.py` → 1017 recipes (989 before decision 62 added 2 SNR-grid values); `data/recipes/report.json`.

| satellite | split | clean | benign | interference | snrgrid | replay | sequence | combo | evasion |
|---|---|---|---|---|---|---|---|---|---|
| FUNCUBE-1 | train | 22 | 57 | 76 | – | 33 | 40 | 27 | – |
| FUNCUBE-1 | calib | 7 | 21 | 21 | – | 10 | 10 | 10 | – |
| FUNCUBE-1 | test | 6 | 18 | 18 | 60 | 10 | 10 | 50 | 12 |
| TECHSAT 1B | train | 26 | 78 | 104 | – | – | – | – | – |
| TECHSAT 1B | calib | 8 | 24 | 24 | – | – | – | – | – |
| TECHSAT 1B | test | 8 | 24 | 24 | 80 | 12 | 12 | 60 | 15 |

- Skipped by design (not available): frame groups on TECHSAT 1B train/calib (fragments), audio groups
  on the 3 frame-only FUNCUBE-1 observations, frame groups on observations below 10 frames.
- Skipped because no free time holds the copies: 7 replay + 7 combo on FUNCUBE-1 TRAIN (passes with frames
  from start to end), 1 cross_pass evasion on TECHSAT 1B.
- Sequence subtypes (all groups): FUNCUBE-1 deletion 18, swap 31, duplicate 32, forged 29, timing 16,
  counter_jump 21; TECHSAT 1B 15 / 14 / 12 / 12 / 14 / 5. Timing only on timing-reliable observations.
- Replay audio paste on 158 of 213 replays (the others are frame-only: no audio QC or unreliable timing).

## Phase G — dry run on 2 observations (2026-10-30, 1 worker, this machine)

| obs | satellite | audio | variants | total | per variant | peak memory |
|---|---|---|---|---|---|---|
| 15229495 | FUNCUBE-1 (test) | 486 s | 31 | 204 s | 6.5 s | 860 MB |
| 15080837 | TECHSAT 1B (test) | 906 s | 31 | 361 s | 11.5 s | 1474 MB |

- Clean variant of both = Phase D tables, byte-identical (frames and windows).
- Projection (made for 989 recipes; 1017 after decision 62, ≈ 3 % more, ≈ 2.0 h with 1 worker) (time per variant ∝ audio length, 13 ms per audio second): **≈ 1.9 h with
  1 worker** (TECHSAT 1B 67 min, FUNCUBE-1 45 min), ≈ 1 h with 2 workers. Peak ≈ 1.5 GB per worker
  (≈ 1.6 MB per audio second; longest observation 914 s), more for cross_pass (second observation loaded).
  Output ≈ 160 MB of CSV.

### Problems found
10. **Closed by decision 62.** Near-threshold evasion SNR was inverted in the spec: with snr_db = 10 log10(P_ref / P_interf),
    −35…−25 dB is the STRONGEST interference (25–35 dB above the reference), not a near-threshold one.
    The positive control places the screen's limit around +10…+20 dB. Recipes follow the spec for now
    (`attacks.evasion.near_threshold_snr_db`); 3 FUNCUBE-1 test variants are affected. Fixed: all SNR ranges re-centred for an SIR.
11. 14 FUNCUBE-1 TRAIN replay/combo variants cannot be built (no free time in the pass).

## Phase H — validation (2026-10-31)

First full run (by the user): 6 of 7 checks passed; the pooled shortcut test failed (max AUC 0.7624,
random forest, TECHSAT 1B, 5-fold by observation).

Diagnosis (cached cues only, nothing rerun):
- Duration and n_windows are identical to the variant's own clean in all 1002 audio variants: no
  structure trace from the chain. Their pooled AUC (up to 0.78 for TECHSAT 1B evasion) is a
  **composition confound**: test observations carry 25–27 attacked variants against 3–9 elsewhere,
  and TECHSAT 1B test passes are longer (median 870 s against 518–533 s); Spearman ρ(duration,
  attacked fraction) 0.34 / 0.31.
- Level cues follow physics: interference at snr_db [−10, −5) raises the file RMS by +3.2 dB
  (FUNCUBE-1 +7.8 dB, RMS AUC 0.98); from +15 dB up the AUC is back near 0.5. Pure sequence variants
  have a level delta of exactly 0 dB, pure replay at most +0.02 dB (pasted audio).
- A second confound: 75 % of not-attacked variants carry a benign condition, 14 % of attacked ones;
  benign conditions change the level by design.

Revised test (decisions 63–65), rerun with `python data/validate.py --only shortcut`:
- Structure cues: weighted AUC exactly 0.5 everywhere; classifiers on structure cues 0.5.
- Level cues, benign-matched (both satellites pooled): replay 0.48–0.50, sequence 0.46–0.49,
  power-neutral attacked 0.50–0.51, interference snr_db ≥ +15 0.50–0.51; classifiers on all cues,
  power-neutral variants 0.46–0.54.
- Reported as physical effects: per-SNR level AUCs up to 0.89 (TECHSAT 1B peak, [−10, −5)) and 0.97
  (FUNCUBE-1 RMS, [−10, −5)); classifiers on all cues and all variants up to 0.68.
- **5 documented limitations** (rule failures that vanish without benign conditions, not chain
  traces; not iterated on, decision 65), all TECHSAT 1B, 12 variants on 6 observations:
  replay rms_db AUC 0.357 (pure stratum 0.486; 2 replay variants carry a benign condition) and
  sequence peak / rms / mean power 0.335 / 0.325 / 0.370 (pure stratum 0.500; 5 variants carry one).
  Attacked variants with a benign condition carry exactly 1 such condition, benign variants
  1.48 on average, so the benign stratum is not fully matched on this small sample.
- Amplitude (decision 67): post-chain peak |x| up to 2.09 on clean variants, 18.3 on one benign
  variant; processing is in float, nothing is clipped.

## Decisions (with reason)

| # | Decision | Reason |
|---|---|---|
| 1 | Redo the ranking from the API; do not reuse the earlier draft in `data/explore/` | Its counts were estimates (`exact: false`) and the Network API filter it may rely on is unreliable (see 2) |
| 2 | Network API: filter by `norad_cat_id`, never `satellite__norad_cat_id`; the script fails if any returned observation does not match the requested satellite, transmitter and status | `satellite__norad_cat_id` is silently ignored (a test query returned 15 different satellites) |
| 3 | Use `status=good` for the spec's `vetted_status=good` | Current API field name; same meaning (vetting outcome) |
| 4 | DB satellite status filter is `in orbit` | The DB has no `alive` status value (values: in orbit / re-entered / future) |
| 5 | Rate limit: 1 request every 3 s, exponential backoff on 429/5xx/connection errors (honours `Retry-After`), every response cached on disk | Spec Phase B (stricter than CLAUDE.md's 2 s); reruns cost no API calls |
| 6 | Client practices follow a public satnogs-id client (cache, throttle, backoff, Link-header pagination, token in gitignored `.env`); our code is written independently | Requested; avoids tripping SatNOGS rate limits |
| 7 | Selection window fixed: 2026-08-30 .. 2026-10-29 UTC (60 days) | Reproducible results (spec principle 6) |
| 8 | Allowed modes: AFSK 1k2, BPSK 1k2, FSK 9k6, GMSK 9k6. GFSK and MSK excluded. Prefix match for 9k6 (`FSK AX.25 G3RUH`, `FSK AX.100 Mode 5`, `GMSK USP` count), exact match for 1k2 | Requested mode list |
| 9 | gr-satellites support required; list from the public satyaml files of release v5.9.0 (tarball SHA-256 pinned in config), or an installed gr-satellites if present | gr-satellites is not installed on the dev machine; pinning keeps the list reproducible |
| 10 | DB GMSK 9600 is matched to gr-satellites FSK 9600; DB BPSK 1200 to gr-satellites BPSK or DBPSK 1200 | gr-satellites has no separate GMSK modulation (its FSK demodulator decodes GMSK) |
| 11 | Counts capped at 20 pages (500 obs) per transmitter; capped counts reported as lower bounds | Bound the API load; thresholds are ">=", so a lower bound is enough |
| 12 | Stop the full 45-candidate ranking; focus on TECHSAT 1B (9k6) + FUNCUBE-1 + 2 best other 1k2 | Save time before the deadline |
| 13 | "Best other 1k2" = highest count of good observations with demoddata (then stations) on the first page (25 most recent good obs) of each transmitter | `prefilter.json` carries no quality numbers; one request per transmitter is the cheapest data-based choice |
| 14 | TECHSAT 1B keeps its exact full count (early stop only for 1k2) | Its pages were already cached: 0 extra requests |
| 15 | Burst period from demoddata filename timestamps (1 s resolution), new burst when gap > 2 s, period = median burst-start interval; "regular" = share of intervals within 1.5 s of a multiple of the period; the 3 observations with the most frames | No audio download needed; missed bursts give multiples of the period, which are still regular |
| 16 | Counter fields: field ids in the satnogs-decoders `.ksy` struct(s) listed by the DB for the satellite, matched by name (counter, cnt, uptime, seq, frame no.) | Spec asks only whether a decoder exposes one; values are not checked until Phase D |
| 17 | `.h5` artifacts: optional, need a SatNOGS DB token (`SATNOGS_DB_TOKEN` in gitignored `.env`); audio stays the primary data | The DB artifacts endpoint returns HTTP 401 without a token |
| 18 | Local runs use a project `.venv` (Python 3.14) on Windows | No WSL on the dev machine; the jury setup (`setup.sh`, Ubuntu) is unchanged |
| 19 | 9k6 satellite: TECHSAT 1B (NORAD 25397) | Passes all thresholds (290 obs with demod, 24 stations), regular 30 s rhythm |
| 20 | Filename timestamp parser accepts any `_<letters><digits>` suffix | Real suffixes seen: `_1`, `_0015`, `_g0` |
| 21 | Counter fields also looked up in gr-satellites telemetry parsers | The DB lists no satnogs-decoders struct for the 4 satellites; gr-satellites is the decoder we will use anyway |
| 22 | **1k2 satellite: FUNCUBE-1 (NORAD 39444), station threshold lowered from 10 to 7 for the 1k2 class** (`selection.min_stations_by_class`) | No 1k2 candidate reaches 10 stations (best 8). FUNCUBE-1 has the only real frame counter (`seqnumber`) and the most regular rhythm |
| 23 | **2 FUNCUBE-1 stations reserved for test only** (`download.test_only_stations`; which 2 is chosen in Phase E) | Keeps the test split station-disjoint with only 7 stations |
| 24 | Download caps: FUNCUBE-1 all eligible observations, at most 12 per station (36 obs, 7 stations); TECHSAT 1B 40 observations, at most 6 per station (24 stations) | Approved choice; FUNCUBE-1 has few stations, so a higher cap is needed |
| 25 | Download selection: per-station shuffle with seed (`seed + NORAD`), cap, then round-robin over a shuffled station order | Deterministic, spreads observations over stations, no bias toward strong passes |
| 26 | Observation records for `metadata.json` come from the cached Phase A list pages (same record as the detail endpoint) | Saves one API request per observation |

| 27 | TECHSAT 1B download raised to 60 observations; Phase C keeps the first 40 that pass (plan order). The 10 s duration rule is unchanged | Approved option 1: buffer against short audio |
| 28 | Fallback (only if fewer than 30 TECHSAT 1B observations pass, and only after telling the user): accept short audio when burst times match the FM-quieting noise dips within 1 s; report the alignment offset per observation | Approved fallback; not applied automatically |
| 29 | **Metadata policy**: `data/raw/` is kept exactly as received and never distributed. Derived tables, docs and reports use station ids only, never usernames or coordinates. `data/sample/` gets a sanitized `metadata.json` (no usernames, no coordinates) and DATA.md states what was removed | Approved; anonymity rule + provenance |
| 30 | Phase E: the 2 FUNCUBE-1 test-only stations must not be 2107 or 4272; pick two stations with 3 to 6 observations each | Approved |
| 31 | **FUNCUBE-1 counter**: `seqnumber` = 24-bit big-endian at frame bytes 50..52, steps by 1 when the frame type (low 6 bits of byte 0) wraps 23 → 0. Per-frame counter = seqnumber × 24 + frame type | Found by search on pilot frames (81/81 steps consistent); the gr-satellites layout is shifted by 1 byte in SatNOGS files. The naive offset (byte 49) gave a constant value |
| 32 | QC "fewer than 10 frames" counts **canonical** frames (identical timestamp + SHA-256 counted once) | `_g0` / `_g1` files are byte-identical copies, not separate frames |
| 33 | f_edge: fixed-point iteration (reference median over [100 Hz, f_edge], recomputed until f_edge stops changing) | The spec's "in-band median" depends on the edge; a single pass over the full band overestimates the edge (14 kHz for noise low-passed at 6 kHz) |
| 34 | `timing_reliable`: at most 5% of occupied seconds hold more frames than the satellite can send (FUNCUBE-1: 1 per second, as a frame lasts 4.3 s), and for FUNCUBE-1 at least 90% of counter steps agree with timestamps (±1.5 s) | A strict "no overfull second" rule rejected a pilot pass with one late write while its counter was perfect |
| 35 | Narrowband-line screening runs only on observations that pass the hard checks; flagged lines are reported with frequency range and width | Saves time; width lets the reviewer tell a satellite signal from a narrow RFI line |
| 36 | **Option C, extended**: FUNCUBE-1 is the primary satellite for all three attacks (replay, sequence, interference), frames and audio. No search for another 9k6 satellite | TECHSAT 1B cannot supply 30 observations with ≥ 10 canonical frames: only 7/60 downloaded qualify, and only 20 in the whole window (17 from one station) |
| 37 | **QC split by task**. *Audio QC* (readable, 48 kHz mono, duration rule) decides use for audio tasks: interference, benign variants, audio features. *Frame QC* (≥ 10 canonical frames) decides use for frame tasks: replay and sequence. Each observation gets both flags | Lets the wideband TECHSAT 1B audio be used even though its passes decode few frames |
| 38 | **TECHSAT 1B roles**: observations that pass audio QC are a second, wideband 9k6 audio domain for interference and benign variants (24 stations, enough for station-disjoint testing). The 7 observations with ≥ 10 canonical frames form a small extra cross-satellite test set for replay and sequence. Observations with fewer frames are kept but flagged as fragments | Uses all usable data without lowering the frame rule |
| 39 | **TECHSAT 1B frame validity**: beacon check (length 44 bytes + ASCII marker `TechSat`) replaces the AX.25 check. Counter = uint32 little-endian seconds counter at bytes 6..9 (+30 s per beacon) | TECHSAT 1B frames are not AX.25 framed; analysis of 239 canonical frames (200 valid beacons) |
| 40 | **Narrowband-line QC flag**: flag only lines at most 200 Hz wide (−3 dB / contiguous-bin width as reported). Wider lines are reported but do not flag | FUNCUBE-1's own BPSK signal (~1.3 kHz wide, fixed audio frequency ~11–12 kHz) is not RFI; both pilot passes were wrongly flagged |
| 41 | **Phases D and G, interference features**: must not fire on the satellite's own signal. Add a peak-width feature (−3 dB width of the strongest line), and compute spectral deviations against a per-satellite clean spectral template built from TRAIN observations only, not only against the observation's own median | Avoids false alarms on the downlink signal; train-only template prevents leakage |
| 42 | Phase C implementation: TECHSAT 1B counter-time consistency is reported, not used in timing_reliable (decision 34 applies the counter rule to FUNCUBE-1 only); the burst remeasure picks the 3 observations with the most valid beacons from 3 stations, without requiring frame QC | Follows decision 34; most TECHSAT 1B passes fail frame QC |
| 43 | **Narrowband-line screen, local baseline** (both satellites): each bin is normalized per window by the median PSD over ±500 Hz around it, excluding ±50 Hz; then the same +10 dB, 30 % of windows and ≤ 200 Hz width rules. **f_edge**: the spec's 20 dB rule, searched only below the steepest drop of the median PSD (median-filtered over 1 kHz); f_edge and f_drop are reported per satellite | The global band median hid lines inside the TECHSAT 1B FSK band; near-zero codec bins above ~12 kHz pulled TECHSAT 1B f_edge to Nyquist |
| 44 | **in_signal_band**: a narrow line inside the observation's own signal band (±200 Hz) is tagged in_signal_band, listed, not flagged. The 7 FUNCUBE-1 flags of the first run are reviewed ok (`data/qc_review.yaml`) | User checked the waterfalls of 14934136 and 15192857: the lines are part of the satellite signal |
| 45 | **Rewrite merge** (`detect/canonical.py`, `canonical.max_rewrite_delay_s: 10`): byte-identical frames at most 10 s after the first copy are one canonical frame, with `n_copies` and `copy_delays_s`. Same function in QC, Phase D and the detectors (applied to every input recording before replay detection). Frame QC is recounted with it; 15305494 (8 frames) is accepted as failing frame QC | Some stations write a second copy 1–4 s later; it is not a separate frame |
| 46 | **timing_reliable = False** observations stay in the frame set; their timing features (dt_prev_s, dt_burst_s) are NaN, and FUNCUBE-1 frames are ordered by counter (implemented in Phase D) | Batched writes make timestamps meaningless, the counter is still valid |
| 47 | Implementation of 43/44: f_edge keeps the spec's 20 dB rule below f_drop (TECHSAT 1B: ~10.15 kHz, not the 11.07 kHz drop itself). Signal band = runs wider than 200 Hz that exceed the per-window in-band median by +10 dB in more than 5 % of windows (`qc.signal_band_min_frac`) | Spec definition kept; 2 % picked spurious bands, 10 % missed weak passes (probe on 7 FUNCUBE-1 obs) |
| 48 | **Bands**: f_edge (TECHSAT 1B ~10.15 kHz) stays the signal-band limit for SNR (P_signal over [f_low, f_edge]). Window features and injected interference frequencies use the full non-silent band [f_low, f_drop - 200 Hz] (`tables.feature_band_top_margin_hz`), so no audible part is blind | Phase C approval, point 1 |
| 49 | Signal-band threshold 5 % of windows (decision 47) accepted | Phase C approval, point 2 |
| 50 | **Rewrite merge window per satellite** (`canonical.max_rewrite_delay_s`): FUNCUBE-1 0 s (same-second branches only, no rewrites observed), TECHSAT 1B 5 s (observed delays 1–4 s). Merged copies are kept as `n_copies` / `copy_delays_s`; the replay detector treats them as "probable rewrite" events with a low but non-zero replay score | Phase C approval, point 3; closes the 10 s evasion gap for FUNCUBE-1 and narrows it for TECHSAT 1B |
| 51 | `data/qc_review.yaml` comment: "Superseded by the local-baseline line screen (decision 43); these observations are no longer flagged." The earlier claim of a manual check of 14934136 / 15192857 was removed because it could not be confirmed in the session | Phase C approval, point 5 |
| 52 | **Line-screen positive control on real audio** (`data/qc_positive_control.py`, `data/qc_positive_control.json`): tones and 150 Hz noise bands injected at SNR −10…+30 dB into one real observation per satellite (TECHSAT 1B 15034285, FUNCUBE-1 15123656) | Phase C approval, point 4. Result in "Phase C — positive control" |
| 53 | **Phase D implementation**: the clean variant goes through the common chain (×0.5, Ogg Vorbis compression level 0.4, decode; decoded audio is bit-identical between runs) so Phase G reproduces it. Table universe = Phase C `selected` ∪ frame-QC passes; windows only for audio-QC passes. dt_burst_s = start of the frame's burst − start of the previous burst. When timing_reliable is False, burst_active is NaN as well as dt_prev_s / dt_burst_s. Features in `detect/features.py` (shared with the detectors); the TRAIN-only clean template of decision 41 is built in Phase G, after the splits | Spec 6.1 (same chain for every variant); decision 46 extended to burst_active because batched timestamps make it meaningless |
| 54 | **Phase E implementation**: universe as in 53. FUNCUBE-1 test = all observations of the 2 stations not in {2107, 4272} with 3–6 universe observations: exactly 1763 and 4806 qualify (5155 has 2). TECHSAT 1B: the 6 frame-QC observations are test only, so their stations (1664, 4188, 5049) are test stations; one more station is added if that brings test closer to 20 %. Rest: seeded shuffle, calib = round(0.2 × universe). Seed = config seed + NORAD | Decisions 23, 30, 38; station-disjoint test |
| 55 | **Line screen**: line width measured at −3 dB from the line peak of the time-averaged locally normalized profile, not at the threshold. Signal (downlink) band per satellite learned from TRAIN observations only (`data/downlink_bands.py` → `data/downlink_bands.json`: bins inside an observed signal band in ≥ 25 % of TRAIN audio observations); per-observation detection is reported only | A per-observation band let an attacker's noise band pass as downlink; the threshold width of a 150 Hz band was 258–352 Hz |
| 56 | **SNR reference (both satellites)** (snr_db is an SIR, see decision 62): P_ref = median in-band power over ALL windows of the clean observation in [f_low, f_edge]; snr_db = 10 log10(P_ref / P_interf); inr_db kept, P_noise = mean in-band power over non-burst windows (all windows when timing is unreliable). DATASET_SPEC 6.4 updated | Only 2 % of TECHSAT 1B windows are burst_active, and FM-demodulated audio power drops during bursts |
| 57 | 15034285 (and, by the same rule, 15042383) count for audio tasks in test: frame-set observations that pass audio QC get audio = true in `data/splits.json`. Split assignments unchanged | Keep-first-40 only limited volume; their stations are test-only |
| 58 | **Evaluation**: FUNCUBE-1 test set accepted (1763 + 4806). The timing sequence subtype is reported only on timing-reliable test observations, with its count. Standard-combo variants per test observation raised to 10. Confidence intervals by bootstrap at observation level | Small test set; 1763 timestamps are batched |
| 59 | Replay audio segment = [t − airtime − margin, t + airtime + margin] around every copied frame (airtime FUNCUBE-1 4.33 s, TECHSAT 1B 0.1 s; margin 0.5 s); copies at least 10 s from the source (> any rewrite-merge window); copy filenames follow the target observation and new time (no naming cue) | Spec's ±0.5 s would cut a 4.3 s FUNCUBE-1 frame; it is unknown whether timestamps mark the start or the end of a frame |
| 60 | **Replay placement**: copies keep their spacing and are shifted by one integer delta so that every copied frame lands in time free of the target's frames (interleaving for sparse beacons); the audio is replaced only around each copy. Later placements preferred, earlier as fallback. In combos, L ≤ n − 3 so the sequence anomaly has free frames; sequence ops never touch replayed source frames; if a subtype has no position the next one (seeded order) is used | TECHSAT 1B beacons every 30 s leave no gap long enough for 5–20 beacons (59 test variants were impossible) |
| 61 | Phase G per observation in its own process (spawn); peak memory = peak working set (Windows) / ru_maxrss (Linux). Vorbis encoding in 4096-sample blocks | Measured dry run; Windows stack overflow on one large Vorbis write |
| 62 | **SNR ranges re-centred for an SIR**: snr_db = 10 log10(P_ref / P_interf) is a signal-to-interference ratio (SIR), so low snr_db = strong interference; column names unchanged, inr_db kept. Random interference snr_db ~ U[−10, +30] dB; Pd-vs-SNR grid −10…+35 dB in 5 dB steps (10 values, test snrgrid 8 → 10 per observation); near-threshold evasion U[+20, +30] dB. Config, DATASET_SPEC 6.4/6.6 updated, recipes regenerated (1017). Phase G gets `--resume` (per-observation `done.json` with the recipes' SHA-256; progress in `data/features/runtime.json`) | The spec ranges [−25, +10] and [−35, −25] were written for an interference-to-signal sense: under an SIR they put most variants far above the signal and the “near-threshold” evasion was the strongest case; the positive control places the screen's limit around +10…+20 dB |
| 63 | **Shortcut test within observation** (`data/diag_shortcut.py`, used by `data/validate.py`; `--only shortcut` reruns it from the cue cache): every observation carries the same weight, half on attacked and half on not-attacked variants; weighted fit and weighted ROC AUC; paired deltas against the own clean variant; composition table (attack density, duration per split) in the report | The pooled test (max AUC 0.7624) learned which observations carry many attacks (composition confound), not a processing trace: duration and n_windows equal the own clean in 1002/1002 variants |
| 64 | **Rule \|AUC − 0.5\| < 0.1** (`validation.shortcut_auc_dev_max`). Structure cues (duration, n_windows): every comparison and SNR bin. Level cues (peak, RMS, mean power_db): replay, sequence, power-neutral attacks, interference with snr_db ≥ +15 dB (`validation.shortcut_level_min_snr_db`). Level cues of interference below +15 dB (per-SNR table) and of benign vs clean are reported as expected physical effects. Symmetric rule (not AUC < 0.6) | The spec called level cues “non-physical”, but strong interference raises the file level and benign conditions change it by design; a one-sided rule would hide AUCs far below 0.5 |
| 65 | **Benign-matched strata** (observation × has-a-benign-condition), and **stop rule**: pass = no processing-chain trace (structure cues equal to the own clean everywhere, and every rule failure disappears on the stratum without benign conditions). Failures that disappear there (composition, small samples) are documented limitations with their numbers and are not iterated on; only a real chain trace justifies changing the dataset | 75 % of not-attacked vs 14 % of attacked variants carry a benign condition; matched on it, pure sequence = 0.500 exactly. Approved stop rule (avoid iterating the test until it passes) |
| 66 | **Detector phase (binding)**: per-observation sample weights balancing attacked and not-attacked samples inside each observation; metrics per observation, then averaged (pooled values for reference); no duration, n_windows or observation-level metadata (station, split, satellite-level counts, observation id) as features; after training, report feature importances and check that absolute-level features (noise_floor_db, power_db) do not dominate. DATASET_SPEC section 8 | The dataset has the composition confounds of decisions 63 and 65; a detector must not learn them |
| 67 | **Amplitude**: processing is in float and nothing is clipped; decoded SatNOGS audio is not bounded to ±1 (post-chain clean peak up to 2.09, one benign variant 18.3). Documented as a known property; the report's “no clipping” wording replaced | Detection features are mostly scale-invariant dB ratios; absolute-level features are covered by decision 66 |

## Notes for later phases (approved)

1. **Phase D, TECHSAT 1B `_g0` / `_g1` pairs**: build a canonical frame stream. Identical
   (timestamp, sha256) pairs collapse into one frame with a `decoder_branches` column;
   non-identical frames are both kept. Measure the natural duplicate rate. Attacks are generated
   on the canonical stream.
2. **Phase C, FUNCUBE-1 batched files** (many files in the same second): add a `timing_reliable`
   flag per observation. For FUNCUBE-1, order frames by `seqnumber` when it can be decoded.
3. **Phase C**: remeasure the TECHSAT 1B burst period on 3 observations from 3 different stations.
4. **Phases D and G**: peak-width feature and per-satellite TRAIN-only clean spectral template
   for interference features (decision 41).
5. **Phase C changes to implement before the run**: audio-QC and frame-QC flags per observation
   (decision 37), TechSat beacon check and counter (39), 200 Hz line-width limit (40), fragment
   flag for TECHSAT 1B observations below 10 canonical frames (38). The keep-first-40 rule for
   TECHSAT 1B applies to audio QC.
6. **Detector phase**: decision 66 (per-observation weights and metrics, no structure or
   observation-level features, feature-importance check on absolute-level features).

## Incidents

- First full ranking (206 candidates, before the pre-filter): stopped by request after 18 candidates.
- Second full ranking (45 candidates): stopped by the host because the machine was low on
  memory (not a script error) after 1 candidate. Cached responses were kept, and the plan
  then changed to the focused scan.
- Full download: stopped by the host (low memory) after 67 of 96 observations. No partial
  files left; the manifest makes the rerun skip completed files. The user finished the
  remaining 29 outside Claude Code; the manifest covers all 96 observations.

## Open items / needs a decision

- `.h5` check skipped (no DB token); audio is the primary data.
- Phase G evasion risk of decision 45: a replay of a frame within 10 s of its original is merged away
  before detection. To test in Phase G (the replay attack spec uses older frames).

---------------------------------------------------------------------------------------------

# Detector phases (docs/DETECTOR_SPEC.md)

## Phase J — Replay detector: test lock (rule 10)

Frozen and signed on 2026-11-01 (10:54 UTC) BEFORE any evaluation on test. Lock file `models/replay/lock.json`
(Ed25519, pinned public key `keys/public/ed25519_public.pem`; private key in gitignored `keys/private/`),
SHA-256 of lock.json `01ecc240475872bab3979eba933431b0810ce747c16cde276b62cedfebcd5b99`.
Test results are produced only by `eval/replay_eval.py`, which refuses to run on test unless the lock verifies.

| file | SHA-256 |
|---|---|
| `models/replay/params.json` | `9d36f6e3f72210300054436a5eb92113c905c9b43c8ffd47a9a8aef4162e2abd` |
| `models/replay/threshold.json` | `8b5e2a74641d303ed73370990a6bf70cbea6519dce28d1866beb304d641bf998` |
| `models/replay/hash_store.json` | `4877fbabfa88d594fa52cc87a11780b6a173fc287589e18e0bf147161acb1a60` |
| `detect/replay_det.py` | `ba6d220b003b31456881f637d041aa9617234e024fb755d560734cbcb3f9fdf9` |
| `detect/frames_io.py` | `dbb4785535dbdfe7b0c27254be6dbc3c696ad129e9817ea299bdef0b18c95da3` |
| `detect/hash_store.py` | `3eeb1474ca6cf91c47c58cfface3cafcdeed1a20c024f8cc56042470d6ae45b0` |
| `detect/canonical.py` | `96523031243787dded35e5f214e4cd6f4f154f4b5d4a447621592aea8c2a9667` |
| `detect/counters.py` | `5a569f16b24817e38c3f9a0b6b7aae73f4300d0b4787af6f6c7c327e1f00e1dd` |

## Phase J — Replay detector: results (2026-11-01)

Files: `detect/frames_io.py` (raw demoddata or canonical rows -> canonical stream, no labels),
`detect/hash_store.py` (archive of clean frames, earlier passes only), `detect/replay_det.py` (CLI on a raw
recording folder), `trust/manifest.py` (Ed25519 manifests), `eval/lock.py` (test lock), `eval/metrics.py`,
`eval/replay_eval.py` (fit / score / calibrate / report). Tests: `tests/test_replay_det.py`,
`tests/test_trust_lock_metrics.py` (21 tests; full suite 104 pass). Reports: `eval/out/replay/report_{train,calib,test}.{json,md}`.

TRAIN statistics (`models/replay/params.json`): natural intra-pass repeat rate 0 (both satellites); natural
rewrite rate TECHSAT 1B 16.7 %, FUNCUBE-1 0; 33 clean cross-pass collisions, all the same pass heard by two
stations (|dt| <= 6 s); 0.33 % of FUNCUBE-1 clean frames off the counter-time line (2 frames, -224 s and -380 s).

Threshold: tau = 0.35 (alert if score >= tau; calib alone gave > 0.15, the train guard raised it, decision 72);
strict point (0.1 %) tau > 0.35. Calib FPR 0; train FPR 0.34 % (the 2 natural off-line frames, once per variant).

| split | obs | replay frames | not attacked | per-obs F1 [95 % CI] | pooled FPR | EER | events detected | median delay |
|---|---|---|---|---|---|---|---|---|
| train (dev) | 48 | 681 | 7586 | 0.982 [0.957, 1.000] | 0.0034 | 0.000 | 60 / 60 | 0 s (max 228 s) |
| calib | 15 | 228 | 1648 | 1.000 | 0.0000 | 0.000 | 20 / 20 | 0 s |
| **test** | 14 | 1424 | 5793 | **1.000 [1.000, 1.000]** | **0.0000** (clean 0, benign 0) | **0.000** | **133 / 133** | 0 s (alert on the 1st copy) |

Test per satellite: TECHSAT 1B 618 / 618 replay frames, 0 / 2963 false alarms; FUNCUBE-1 806 / 806, 0 / 2830.
Subtypes: intra_pass 132 / 132 events, cross_pass (evasion) 1 / 1. Online (ever alerted) FPR on test 0.
Fires on other attacks (test): sequence duplicate 100 % (a duplicate IS a one-frame repeat; fusion must name
it), forged 21 % (counter equal to its source and off the line), swap / deletion / timing / counter_jump 0 %.

Baselines and ablations on test (thresholds from calib + train guard, same target FPR):
- energy: recall 0.005, EER 0.70 (replayed audio has the same level: replay is invisible to energy).
- n_earlier_same_bytes: at the 1 % rule tau > 1 -> detects nothing (concurrent receptions and copies placed
  before their originals give > 1 % false alarms on train); at its natural tau = 1 it is also perfect on test.
  **Honest reading: on this test set the exact-hash repeat does almost all the work**; attribution, the
  concurrency rule and runs are what keep the false-alarm rule satisfied on train-like cases.
- counter_le_max: tau > 1 -> nothing; at tau = 1 recall 0.929, FPR 1.47 % (counter-jump aftermath).
- ablations: without intra-pass repeats recall 0.472 (counter regression alone); without the store 0.989;
  without attribution / runs / regression / rewrite: unchanged on test.
- No absolute-level features (rule 1 check not applicable: the detector uses bytes, counters and times only).

Limitations: test frames are exact byte copies, so hash evidence is decisive; a replay with re-encoded or
modified bytes falls to counter evidence (recall 0.47 in the ablation) or to the sequence detector. TECHSAT 1B
replays exist only in test (no TECHSAT 1B replay was seen before the lock; logic covered by synthetic tests).
Only 1 cross-pass replay event in test. Copies placed BEFORE their originals are blamed on the originals
transiently while the pass arrives (train online FPR 1.3 %, 6 variants); final scores are correct.
Development note: the CLI smoke test was run once on the raw clean folder of a test observation (no labels,
no metrics, all scores 0).

## Detector decisions (with reason)

| # | Decision | Reason |
|---|---|---|
| 68 | Cross-pass evidence only if the archived reception is more than `concurrent_tol_s` away (60 s when the counter-time line fits, 1800 s with batched timestamps); closer = same pass heard by another station, reported as corroboration | 33 natural clean collisions in the archive, all concurrent receptions (|dt| <= 6 s); batched writes can move file times by up to a pass length; another pass is >= one orbit away |
| 69 | Copy vs original: the member off the counter-time line is the copy; else first seen; an unresolved pair follows the shift of its line-attributed block. Line = mode of counter * s_per_count - t (singletons weigh 2) | Some replays are placed before their originals (5 of 80 train+calib); a mostly replayed pass (10 of 12 frames) left too few singletons for a median; undecodable counters exist |
| 70 | A run = copies sharing one time shift (+-2 s), not adjacent frames | TECHSAT 1B copies interleave with the pass's own beacons (decision 60) |
| 71 | Counter regression against the running max of line-consistent frames, only when the line fits | One forward counter jump otherwise makes every later clean frame a regression (baseline counter_le_max: 1.1-1.5 % FPR) |
| 72 | Threshold = max(tau on CALIB not-attacked frames, tau on TRAIN not-attacked frames), each pooled and per satellite; strict 0.1 % point reported | Calib has no TECHSAT 1B replays and few rewrites; train shows the natural rewrite rate (16.7 %) |
| 73 | `line_tol_s` = 5.5 s | Train clean residuals are 0, 1 or 5 s; must stay below half the 10 s minimum copy shift for the mode window |
| 74 | Causal scoring (prefix of the stream) for detection delay and online FPR; final per-frame score with the full pass | Delay must be measured as a station would see it |
| 75 | Minimal Ed25519 manifest (`trust/manifest.py`) and test lock (`eval/lock.py`) built in Phase J; Phase M extends `trust/`. `cryptography` installed in `.venv` (allowed dependency) | Rule 10 requires signing before the first test evaluation |
| 76 | `DETECTOR_SPEC.md` moved from the repository root to `docs/DETECTOR_SPEC.md` (2026-11-01, after Phase J); the frozen Phase J files cite it by name only and were not edited | Housekeeping; editing locked files would break the lock |
| 77 | **Phase J approved. Operating threshold tau = 0.35** (the rule fixed before the lock). The strict point (tau > 0.35) is reported only as an alternative and is not adopted | Choosing it after seeing test results would be post-hoc tuning |
| 78 | **CLI smoke test on test data recorded**: before the lock, `detect/replay_det.py --obs-dir` was run once on the raw clean folder of test observation 15229495, without labels and without metrics (all scores 0). Nothing was tuned on it | Transparency (rule 10) |
| 79 | **Note for Phase O (frozen detector unchanged)**: evaluate a near-copy replay evasion (1 byte of each replayed frame changed outside the counter field, so the hash no longer matches). Any detector change it motivates is a new version with a new lock; both versions are reported | Phase J test frames are exact copies, so the hash evidence was decisive |

## Phase K — Sequence detector: test lock (rule 10)

Frozen and signed on 2026-11-01 (20:06 UTC) BEFORE any evaluation on test. Lock file `models/sequence/lock.json`
(same pinned Ed25519 key), SHA-256 of lock.json `43ee3dc01b835bf1b92ec384952de263cb7c6773ed02aeb9ac6359e7a2b924fa`.
Operating threshold tau = 2.3054 (score = -log10 p >= tau; calib 2.3054, train guard 2.2893, decision 72 rule);
strict point 2.7825 reported as an alternative only. The naming rule for fusion (`detect/naming.py`) is locked with it.

| file | SHA-256 |
|---|---|
| `models/sequence/profile.json` | `bfd568b29ad55e1516d94a46705b533763023d79ca854db7d684f5f4b830051f` |
| `models/sequence/threshold.json` | `98af1c1168bbb02265633385025f558019b7ebc5b2303afcf468207d339480c3` |
| `detect/sequence_det.py` | `36b270eaf7266ccd784a9784d768654bd0528054b9effa71eea0ca0fec1a4f83` |
| `detect/naming.py` | `f64f9ccf57bcb3bb3347806720ecef4eb3c8259941dd56ef39fa2f5c32b5e74e` |
| shared, unchanged since the Phase J lock | `detect/replay_det.py`, `frames_io.py`, `hash_store.py`, `canonical.py`, `counters.py` (hashes as in Phase J) |

## Phase K — Sequence detector: results (2026-11-01), version 1 (official)

Files: `detect/sequence_det.py`, `detect/naming.py`, `eval/sequence_eval.py`, `tests/test_sequence_det.py`
(11 tests; full suite 115 pass). Reports `eval/out/sequence/report_{train,calib,test}.{json,md}`.
TRAIN natural statistics (FUNCUBE-1, 605 frames): counter-time deviation 0 s 83 %, 1 s 15 %, exactly one count
(5 s) 1.7 %, 3 s 1 frame, beyond 10 s 2 frames; 1-3 missing frames on 7 % of steps; 2 inversions, 0 swap
patterns, 0 duplicates, 0 same-counter clashes. TECHSAT 1B: 36 train frames only.

| split | seq. frames | per-obs recall [95 % CI] | per-obs F1 | pooled FPR (clean / benign) | events |
|---|---|---|---|---|---|
| train (dev) | 80 | 0.862 [0.772, 0.938] | 0.770 | 0.0078 (0.0075 / 0.0049) | 57 / 67 |
| calib | 22 | 0.820 [0.660, 0.960] | 0.844 | 0.0012 (0 / 0) | 16 / 20 |
| **test** | 162 | **0.291 [0.102, 0.499]** | **0.267** | **0.0126** (0.0109 / 0.0109) | **41 / 132** |

Test recall per subtype (timing on timing-reliable observations only), FUNCUBE-1 / TECHSAT 1B:
deletion 0/6, 0/15; swap 0.44 (n=32), 0 (n=28); duplicate 1.00 (10), 0 (12); forged 0.82 (17), 0 (12);
timing 0.75 (4), 0 (14); counter_jump 1.00 (7), 0 (5). Median detection delay 0 s (max 45 s).
Baselines on test: energy recall 0 (AUC 0.46); counter_step 0.037; abs_time_dev 0.235 at FPR 0 (per-obs F1 0.344,
above the detector's 0.267). Ablations: without content FPR 0.0016 and per-obs F1 0.328; every other group
lowers recall.

Why test is far below calib (diagnosed after the test run; nothing retuned):
1. **TECHSAT 1B can never alert (design error, decision 81).** p = max(own, pooled) lets the Laplace prior
   of its 36 train frames dominate: any never-seen event gets p >= 1/37, score <= 1.57 < tau 2.31. The unit
   test only checked that pooling was active, not that a rare event could still reach tau.
2. **Content evidence does not transfer across stations.** 70 of 73 test false alarms are content, all on
   2 observations of test station 1763; positions constant in TRAIN passes vary there. The
   leave-one-OBSERVATION-out estimate hid the station shift. Test FPR 1.26 % is above the 1 % target.
3. **Swap in batched passes** (timing not usable, 1763): recall 0.25 against 1.00 when timing is usable;
   the file order within a batched second does not follow the counters.
4. Deletion 0 / 21: indistinguishable from natural losses, as expected.

Fusion view (frozen detectors, either one alerting, test): duplicates 22 / 22 (TECHSAT 1B duplicates are
caught by the replay detector's single-repeat evidence), forged FUNCUBE-1 0.82 / TECHSAT 1B 0.33; FPR 1.26 %.

Naming (`detect/naming.py`, locked; test): name accuracy 0.994 on alerted attacked frames. 803 frames
flagged by both detectors: 790 replay -> "replay", 10 duplicates -> "duplicate", 2 forged -> "forged",
1 cross-pass -> "replay_cross_pass". Rule: a block of copies sharing one shift (or an earlier pass) is a
replay; ONE repeated frame is a sequence duplicate; intra-pass evidence takes precedence over a match with
another station's recording of the same pass.

## Detector decisions, continued

| # | Decision | Reason |
|---|---|---|
| 80 | Sequence score = -log10(min p) over 6 evidence groups, p = Laplace-smoothed natural probability from TRAIN clean frames; time deviation scored by its exact 1 s bin; swap-pattern rate separate from generic inversions; order analysis without frames already explained as copies; same threshold rule as decision 72 | Natural deviations are 0, 1 or one count; tail probabilities would make every timing shift look natural; one jumped counter must not flag its neighbours |
| 81 | **Error, recorded**: small-satellite pooling p = max(own, pooled) caps TECHSAT 1B at score 1.57 < tau, so version 1 cannot alert on TECHSAT 1B | Found on test; version 1 stays the official result |
| 82 | Naming for fusion (`detect/naming.py`) frozen with Phase K; timing vs counter_jump from the phase on the pass rhythm and whether the deviation is a whole number of >= 2 counts | Train naming accuracy 0.992 |
| 83 | Phase K CLI smoke test on a TRAIN folder (15123656), not test | Lesson from decision 78 |
| 84 | **Version 2 proposed, not built** (needs approval): (a) pooled p, raised to the satellite's own p only for values it actually shows (count > 0); (b) content profile checked leave-one-STATION-out on train, positions kept only if constant across stations; (c) nothing else. Any v2 is post hoc: new lock, reported next to version 1, version 1 stays the official result | Test results motivated these changes |
| 85 | **Sequence detector: version 1 is the reported result; version 2 is a planned fix, not built for Phase 1.** Diagnosis (Phase K results): (1) small-satellite pooling p = max(own, pooled) caps TECHSAT 1B at score 1.57 < tau 2.31, so TECHSAT 1B can never alert (decision 81); (2) content positions constant in TRAIN vary at test station 1763 (70 of 73 test false alarms; leave-one-observation-out hid the station shift), test FPR 1.26 % > 1 % target; (3) swap in batched passes is weak without timing; (4) deletion is indistinguishable from natural loss. Planned v2 = (a) pooled p, raised to the satellite's own p only for values it actually shows (count > 0), fixing (1); (b) content profile checked leave-one-STATION-out on train, keeping only positions constant across stations, fixing (2). If ever built: new lock, reported next to v1, v1 stays official | Organizers' email (2026-11-01): Phase 1 deliverables are an anonymous technical report with preliminary validation, the GitHub repository, a working proof-of-concept prototype and documentation; time goes to Phase L and the prototype. The report states the v1 numbers and this diagnosis |
| 86 | Prototype entry point `detect/run.py`: runs the detectors on ONE raw recording folder (audio.ogg, demoddata/, metadata.json), no labels; Phase L wires the interference detector into it, later phases add the others | Deliverables now include a working proof-of-concept prototype (decision 85) |
| 87 | Phase L design: features in feature space (template = per-satellite TRAIN clean median / MAD of window features, peak-frequency rarity, within-recording deviations); level features only in the `with_level` ablation; grid on every 4th TRAIN window, learning rate fixed at 0.1, 8 combinations, max_iter 200 (first run with 16 combinations on every 2nd window: ~8 min per combination, stopped); threshold from CALIB only (no train guard: in-sample train scores of a learned model are meaningless, out-of-fold scores come from other models), OOF train FPR at tau reported (2.7 %); smoothing chosen on calib by TPR among (1,1) (2,2) (2,3) (3,4) (3,5) at <= 1 % smoothed FPR | Frozen dataset stores features, not spectra; CPU budget before the deadline |
| 88 | Main model keeps no level features although `with_level` has higher calib AUC (0.902 vs 0.862): power_db and noise_floor_db rank 2nd and 3rd in its importances (they would dominate), and gain changes are benign | Rule 1 / benign robustness |
| 89 | **Phase L version 1 is the reported result; its threshold does not transfer to new stations (diagnosed after the test run; nothing retuned).** 6 of 14 test observations carry almost all false alarms (FPR 0.09–0.99 each; the other 8 <= 0.5 %): stations 4188 / 4073 (TECHSAT 1B) and 1763 (FUNCUBE-1) record a wider audio band, so occupied_bw_hz is 9.42 kHz vs 9.23 kHz in TRAIN (tz 5.4) and 19.6 kHz vs 17.2 kHz (tz 14), and tz_occupied_bw_hz is the top feature; one 4806 pass has a persistent line (tz persistence 10). The template scale (MAD of a quantized feature) is too small. Grouped CV by observation hid the station shift (as in decision 84). Evidence: ablation without the shape group: test FPR 4.4 %, per-obs F1 0.746 | Same lesson as Phase K |
| 90 | **Version 2 proposed, not built** (needs approval): (a) drop occupied_bw_hz / tz_occupied_bw_hz (band-edge dependent, a receiver property); (b) floor the template scale at one frequency bin / a fixed fraction of the TRAIN spread; (c) grid and threshold checked leave-one-STATION-out on train+calib; nothing else. Post hoc: new lock, reported next to version 1 | Test results motivated these changes |
| 91 | Phase L smoke test of `detect/run.py` on TRAIN raw folder 14915678: 1041 windows, 0 alerts, 11.4 s, 489 MB peak traced memory. The Phase L lock includes `detect/run.py`; Phase N will extend run.py as a new version (the Phase L test report is already produced) | Prototype deliverable (decision 86) |

## Phase L — Interference detector: test lock (rule 10)

Frozen and signed on 2026-11-01 (20:36 UTC) BEFORE any evaluation on test. Lock `models/interference/lock.json`
(pinned Ed25519 key), SHA-256 `1d1ee6f984cc17cb30f08bd51da5904a63dd4dfc56222d7aec3592cdb6e36bc9`.
tau = 0.6650 (raw score; strict 0.9864); smoothing 3 of 5 at tau 0.6085; calibration isotonic (CV Brier 0.0738 vs Platt 0.0753).

| file | SHA-256 |
|---|---|
| `models/interference/model.pkl` | `e96f2ce9b3d513c3325c0dd63225fd1963d3f50322633457ff823881ae9871e5` |
| `models/interference/extras.pkl` | `014fbc4fb38090833c213d9b5c7078757c8be23d588d3545678f4298c8244aad` |
| `models/interference/threshold.json` | `51ea074451ee822bc94ca9f262987edeb5bc468a0659799ea80ee12ab996142c` |
| `models/interference/template.json` | `717106d176a35ebe314d8bcb80dcc0cc351ff89fb094570c127ccec1d0ec926c` |
| `detect/interference_det.py` | `95d2fa3f02ede9f35c960490eee1bbae75b3a16853133fd6cf12dfb85ce61b2f` |
| `detect/audio_front.py` | `80cdcfc44d0a7c096e7ec553e6b41fcba611e68d14cc02037a2bcbb0ac80758d` |
| `detect/run.py` | `466eeb319841d4cbe148ab89e9966e8d961a83cd85ce87af4dae0fb26ab5191d` |
| `detect/features.py` | `3fa455a14c7edffa72a9e4b0bf7405e25a301367c53241e612d7bc3b321a6e1a` |
| `detect/frames_io.py` | unchanged since Phase J |

## Phase L — Interference detector: results (2026-11-01), version 1 (official)

Files: `detect/interference_det.py`, `detect/audio_front.py` (raw audio -> windows, reproduces the frozen features to
5e-5), `detect/run.py` (prototype), `eval/interference_eval.py`, `tests/test_interference_det.py` (5 tests; suite 120 pass).
Reports `eval/out/interference/report_{calib,test}.{json,md}`, `fit_report.json`, `reliability_{calib,test}.png`.
Grid best: 15 leaves, min_samples_leaf 400, l2 0 (CV pAUC@1 % 0.840; one fold 0.72).

| split | AUC | TPR@1 % FPR (curve) | TPR at tau | FPR clean / benign | per-obs F1 | events | ECE |
|---|---|---|---|---|---|---|---|
| calib | 0.862 | 0.644 | 0.633 | 0.0052 / 0.0050 | 0.731 [0.576, 0.857] | 44 / 55 | (in-sample) |
| **test** | **0.844** | **0.564** | 0.774 | **0.364 / 0.340** | 0.629 [0.533, 0.734] | 269 / 292 | 0.164 |
| test, strict tau | | | 0.632 | 0.045 / 0.046 | 0.710 [0.613, 0.799] | 196 / 292 | |

Test smoothed (3 of 5): TPR 0.786, FPR clean 0.384, median delay 1 s. Per shape TPR noise 0.80, tone 0.76; per satellite
TECHSAT 1B 0.87, FUNCUBE-1 0.60. Pd vs snr_db (test, raw tau): <= 0 dB 1.00, 5 dB 0.93, 10 dB 0.88, 20 dB 0.73,
30 dB 0.32; min detectable snr_db 5 dB (inflated by the FPR). Evasion TPR (smoothed) 0.84 / 0.83.
Baselines and others on test (AUC; TPR@1 % FPR on the curve): energy 0.529 / 0.033; peak_to_median_db 0.796 / 0.161;
model B IsolationForest 0.853 / 0.345 (FPR 0 at its tau, TPR 0.04); leave-one-shape-out: noise held out TPR 0.60, tone
held out 0.73; ablations: with_level 0.848, no_peak 0.800, no_shape 0.843 (FPR 4.4 %, best F1 0.746), no_deviation
0.841, no_template 0.832, no_obs_relative 0.845. Calib importances (permutation): tz_occupied_bw_hz, spectral_entropy,
tz_peak_persistence, peak_rarity.
Honest reading: ranking power transfers (AUC 0.84, above both baselines), the operating threshold does not (decision 89).
| 92 | **Interference v2 built (post hoc, after the v1 diagnosis; rules fixed before any v2 test look).** (a) no occupied-bandwidth features; features whose per-recording clean median follows the receiver band edge (\|Spearman\| >= 0.75 on train + calib: peak_width, flatness, entropy, kurtosis) only as within-recording deviations d_<f>; (b) template scale >= max(window MAD, between-station SD of clean medians, 1 dB / 1 window / 1 bin); (c) station-grouped CV on train + calib (GroupKFold by station, 6 folds instead of 22 single-station folds, for CPU; 22 stations), every window scored by a model that never saw its station; these out-of-fold scores give calibration (isotonic, Brier 0.124 vs Platt 0.184), the 1 % threshold (tau 0.99985) and smoothing (3 of 5); v1 hyperparameters, models on every 2nd window. Gate fixed in advance (lower worst-station FPR, fewer stations > 2 %, TPR@1 % within 0.05 of v1), on the station-out-of-fold scores: v1 AUC 0.847, TPR@1 % 0.502, worst station 12.2 % (4011), 1 station > 2 %; v2 AUC 0.827, TPR@1 % 0.514, worst 1.85 %, 0 stations > 2 % -> **passed**; lock signed, test run once | User decision after the Phase L STOP |
| 93 | **Main finding: cross-station generalization is the main difficulty** (sequence content profile, decision 85; interference threshold, decisions 89 and 92). Observation-grouped validation hides it; station-grouped validation exposes it. v2 trades recall for false alarms: on test it removes the station false alarms but misses full-pass interference (d_ features cancel when the interferer lasts the whole recording; Pd at -10 dB 0.77, noise TPR 0.35). **Phase 2 fix: a per-station template built from the station's own earlier clean passes** (as the replay hash archive, decision 68), so absolute shape features can be compared with the same receiver's normal spectrum and full-pass interference becomes visible again | Recorded for the report |
| 94 | Report-code fix after the test runs: snrgrid variants are named `snrgrid_+20` etc., the filter `kind == "snrgrid"` matched none, so the v1 Pd-vs-SNR curve had used all positives in 5 dB bins. Fixed to `startswith("snrgrid")` in both eval scripts and both test reports regenerated (no model, threshold or locked file changed) | Transparency |

## Phase L — Interference detector v2: test lock (rule 10)

Frozen and signed on 2026-11-01 (21:19 UTC) BEFORE its test run. Lock `models/interference_v2/lock.json`, SHA-256
`02cdfcb8c423031ac085877b73ca0922510448581db577017697a3c1fcb01da4`. Prototype: `detect/run.py --model models/interference_v2/model.pkl`.

| file | SHA-256 |
|---|---|
| `models/interference_v2/model.pkl` | `2412d06aaf39af367304d9ada291d6c14f2fea87b5e2a1ac366364a642c89696` |
| `models/interference_v2/threshold.json` | `c8ae4698d7c21e9b1a92ef9459794cf651bb9162d0817831e2ba38a949fdc67d` |
| `models/interference_v2/template.json` | `2e4e6b39474fe9b70a498627988af495c7d4c014d51188b3d2d1229e746ab329` |
| detect/interference_det.py, audio_front.py, features.py, run.py | unchanged since the v1 lock |

## Phase L — v1 (official) vs v2 (post hoc, after diagnosis) on test

Files: `eval/interference_v2.py`, `tests/test_interference_v2.py` (2 tests; suite 122 pass), `eval/out/interference_v2/{loso_report,report_test}.{json,md}`.

| version | AUC | TPR@1 % FPR (curve) | TPR at tau | FPR clean / benign | per-obs F1 | events | ECE | evasion TPR | min detectable snr_db |
|---|---|---|---|---|---|---|---|---|---|
| v1 | 0.844 | 0.564 | 0.774 | 0.364 / 0.340 | 0.629 [0.533, 0.734] | 269 / 292 | 0.164 | 0.84 | 10 |
| v2 | 0.864 | 0.580 | 0.484 | **0.0014 / 0.0016** | 0.582 [0.457, 0.694] | 154 / 292 | 0.056 | 0.44 | none (Pd -10 dB 0.77) |

Per-station test FPR (raw tau), v1 -> v2: 1664 0.27 % -> 0; 1763 14.4 % -> 0; 4073 92.7 % -> 0; 4188 87.4 % -> 0;
4806 24.5 % -> 0.66 %; 5049 0.12 % -> 0. TPR by shape v1 noise 0.80 / tone 0.76; v2 noise 0.35 / tone 0.59.
Pd vs snr_db (snrgrid), v1: -10..0 dB 1.00, 5 dB 0.97, 10 dB 0.93, 20 dB 0.82, 30 dB 0.20; v2: -10 dB 0.77, 0 dB 0.90,
10 dB 0.84, 20 dB 0.25, >= 25 dB ~0. v2 meets the false-alarm target on every test station; v1 has the higher recall
only because its threshold sits inside the false-alarm cloud of new stations. Sequence v2 not built (usage).

## Phase N — Fusion, line screen and standard test: test lock (rule 10)

Final lock signed on 2026-11-02 (08:07:04 UTC) after the sequence v2 check (decision 100) and BEFORE the reported test
run. Lock `models/fusion/lock.json` (pinned Ed25519 key), SHA-256
`535df513cb4d6da87ff9fd1cd32afb6a2124399b2e1b5b1a8bbc6e012f2b708c`. It covers `models/fusion/fusion.json`
(`9ea7831dd6b190837177fe8db5ab9e10e97cbded867f011db51b8559d2b766fd`, sequence content evidence disabled), `detect/{fusion,line_screen,run,naming,interference_det,audio_front,features,replay_det,sequence_det,
frames_io,hash_store,canonical,counters}.py`, the interference v2, replay and sequence model / threshold files (hashes
unchanged since their locks), `eval/{run_standard_test,fusion_dev,fusion_eval}.py`. `config.yaml` is not in the lock
(packaging may edit it); SHA-256 at lock time `75365476b1900b44fc94c59279933d4814a603dfd07f3b26ba7f76bb87abab3d`.
`detect/run.py` (prototype) now verifies this lock before running (`--no-verify` for development).

## Phase N — development evaluation on train + calib (2026-11-02)

Files: `detect/line_screen.py`, `detect/fusion.py`, `detect/run.py` (new version), `eval/fusion_eval.py` (line screen on
every train + calib audio variant, cached in `eval/out/fusion/lines/`), `eval/fusion_dev.py`, `eval/run_standard_test.py`;
tests `tests/test_line_screen.py`, `tests/test_fusion.py` (+ updated `test_interference_det.py`). Report
`eval/out/fusion/report_dev.{json,md}`; 598 recordings (243 not attacked), interference v2 on station-out-of-fold scores.

| line-screen cap | false-line rate, recordings without interference | worst station | line recall | full pass |
|---|---|---|---|---|
| none (feature band) | 0.118 | 1.000 | 0.317 | 0.701 |
| **f_edge − 100 Hz (chosen; Phase C band)** | **0.000** | **0.000** | 0.267 | 0.590 |
| feature band − 500 Hz | 0.118 | 1.000 | 0.305 | 0.675 |

| interference | n | any tier | quarantine tier | window model | line screen |
|---|---|---|---|---|---|
| segment (5–60 s) | 145 | 0.393 | 0.214 | 0.393 | 0.007 |
| full pass | 117 | 0.786 | 0.726 | 0.701 | 0.590 |

(Table numbers above are with the content evidence on; with it off (final, decision 100) the line-screen and
interference rows are unchanged, sequence recall 0.851, quarantine tier 0.690.)
Not-attacked recordings: not accepted 13.6 % (flag tier: interference model at station 4272, 75 recordings, and sequence
scores just above tau at 4272 / 5155 / 4434); **quarantined 1.2 %** (only 4272, 6.3 %); all other 20 stations 0.
Replay recall 1.00 (quarantine), sequence 0.86 (quarantine tier 0.75). Recording ECE 0.168. Sequence false alerts on
train are in-sample (profile fitted on train), so the train part of this estimate is optimistic.

| # | Decision | Reason |
|---|---|---|
| 95 | **Fusion design (Phase N)**: frames named by the locked naming rule; interference = v2 events + line screen, merged when the line holds the event's peak (±100 Hz); per-alert confidence = isotonic map (train + calib, alert correct vs not; v2 on OOF scores), line = dev precision (Laplace, 15/15 correct); recording confidence = 1 − Π(1 − p) | User decisions 1–3 |
| 96 | **Line screen band = Phase C band [f_low, f_edge − 100 Hz]**, chosen on dev by the fixed rule (highest line recall among caps with false-line rate ≤ 1 % and worst station ≤ 2 %): only f_edge qualified. Limit: TECHSAT 1B interference between f_edge (~10.15 kHz) and the feature-band top (10.9–18.5 kHz) is invisible to the screen | Band-edge roll-off makes a persistent "line" on every recording of some stations |
| 97 | **Two-tier verdict**: quarantine = replay, line screen, or a sequence / interference-model alert whose evidence ≥ a recording-level point chosen on dev for ≤ 1 % of recordings with a false alert of that family (sequence score ≥ 2.4893, v2 max probability ≥ 0.9906); flag = other alerts (review); accept = none. Replaces a fixed 0.9-confidence rule written before the dev numbers | A 1 % per-window / per-frame FPR gives 16 % (interference) and 5 % (sequence) of recordings with a false alert; a single-tier recording threshold would cost interference recall 0.50 → 0.32 |
| 98 | Standard test = the 10 frozen `combo_*` recipes per test observation (drawn before any detector, own seed each) + the clean and benign test variants as negatives, materialized as raw folders (audio.ogg in 4096-sample Vorbis blocks, demoddata with branch / rewrite copies, metadata with satellite, start, id) and run through `detect/run.py`. End-to-end check on a TRAIN combo: same v2 decision as on the frozen features (window score correlation 0.97: the written audio.ogg adds one Vorbis pass) | User decision 4, DETECTOR_SPEC 5 |
| 99 | **Incident, recorded**: the first standard-test launch stopped at its lock check, before reading any test data: the interference v2 lock lists the Phase L `detect/run.py`, replaced in Phase N (decision 91). Fix: for that lock only `detect/run.py` may differ (current run.py and all v2 model files are in the fusion lock); `eval/run_standard_test.py` changed, so the fusion lock was deleted and re-signed (07:39:06 → 07:39:42 UTC, no test result in between) | Transparency (rule 10) |
| 100 | **Sequence v2 (changes (a) and (b) only, user request 2026-11-02) failed its gate; v1 kept, content evidence disabled in the fusion.** `detect/sequence_v2.py`: (a) small satellite: pooled timestamp statistics, raised to its own p only for values it shows; (b) constant byte positions only for frame types seen at >= 2 stations, violation tail leave-one-station-out. `eval/sequence_v2.py loso` (train + calib, 23 station folds, each version's own OOF 1 % threshold): v1 worst station 2.65 %, FUNCUBE-1 recall 0.765; v2 14.35 % (5155), 0.726 -> gate (worst station lower AND FUNCUBE-1 recall not lower, fixed in advance) **failed**. (b) leaves no content position (no type constant at >= 2 train stations), so v2 = v1 without content plus (a). Fallback check under the same folds: own OOF tau 14.35 % / 0.726 (fails both criteria); at v1's frozen tau 2.3054: pooled FPR 1.87 % -> 1.19 %, stations > 2 % 3 -> 2, worst station 14.35 % unchanged (5155: gap / swap / timing evidence), FUNCUBE-1 recall 0.814 -> 0.765 (`eval/out/sequence_v2/loso_report.md`, `loso_at_v1_tau.json`). As instructed for a failed gate, the fusion uses v1 with the content evidence off (`sequence_disabled_evidence` in fusion.json, passed by `detect/run.py`); its check did not meet the worst-station criterion either, recorded here. v2 not locked, not tested | User decision; TECHSAT 1B still cannot reach tau with v1 (decision 81) |
| 101 | **Incident, recorded**: the user's sequence v2 request arrived after the first fusion lock (07:39:42 UTC) and during its standard-test run. The run was stopped after 4 of 11 test observations had been written; those files were moved UNREAD to `eval/out/unread_fusion_v1_partial/` and the superseded config / lock to `models/fusion_v1_superseded/`. Nothing was read from them; the reported test is the fresh run with the 08:07:04 lock | Transparency (rule 10) |

## Phase N — standard test on TEST (run once, 2026-11-02, lock 08:07:04 UTC)

`eval/run_standard_test.py run` then `report` -> `eval/out/standard_test/report.{json,md}`, `recordings.csv`. 11 test observations
with frames and audio x 10 frozen standard-scenario seeds = 110 attacked recordings (replay 5-20 frames + one sequence anomaly
+ narrowband interference at a hidden snr_db ~ U[-10, +30] dB), plus their 11 clean and 33 benign variants as negatives,
each written as a raw folder and run through `detect/run.py`. Per-observation mean [95 % bootstrap CI over observations]:

| metric | value |
|---|---|
| **false alarm: clean / benign recording not accepted** | **0 / 44** (0.000 [0.000, 0.000]); every station 0 |
| attacked recording quarantined | 110 / 110 |
| replay detected | 1.000 [1.000, 1.000]; frames P / R / F1 0.999 / 1.000 / 1.000; delay 0 s |
| sequence anomaly detected / named correctly | 0.309 [0.182, 0.446] / 0.273 [0.145, 0.400] |
| interference detected | 0.582 [0.464, 0.709] (segment 0.515, full pass 0.690) |
| all three detected | 0.136 [0.064, 0.209] |
| recording ECE | 0.001 (every attacked recording carries a replay alert, so confidence is near 0 or 1) |

- Full-pass interference: window model 0.571, line screen 0.548, either 0.690; segments: model only (line screen 0).
  By snr_db: [-10, 0) 0.89, [0, 10) 0.69, [10, 20) 0.66, [20, 30] 0.04. Tone 0.59, noise 0.57. Per satellite: TECHSAT 1B 0.72, FUNCUBE-1 0.42.
- Sequence by subtype (detected): duplicate 0.58, forged 0.54, counter_jump 0.44, swap 0.16, timing 0.13, deletion 0.
  TECHSAT 1B 0.17 (v1 cannot alert on its own evidence, decision 81; duplicates come from the replay detector), FUNCUBE-1 0.48.
- False alerts inside attacked recordings: 0.027 frame alerts and 0 interference alerts per recording.
- Latency: replay alert on the first copy (0 s); interference window model median 9 s (max 226 s); line screen decides at the end
  of the pass. Runtime per recording median 28.9 s (audio front 20.5 s, line screen 7.7 s, frame detectors < 0.2 s), max 85 s
  (4 workers in parallel); peak traced memory max 563 MB.
- Limits: only 11 test observations from 5 stations; the 0 / 44 false alarms bound the recording false-alarm rate at about
  6.6 % (95 % one-sided, rule of three), not at 1 %. Interference above +20 dB SIR is not detected.

## Phase M — trust layer: per-frame envelope (2026-11-02)

`trust/envelope.py` (seal / verify / stream file / bench CLI), `tests/test_envelope.py` (9 tests). Envelope = magic, 16 B session
id, u64 session counter, u64 timestamp (ms), SHA-256 of the previous envelope (chain), u16 length, frame, HMAC-SHA256 tag
over everything before it. Strict in-order verifier; a rejected envelope leaves the state unchanged. Deterministic results:
replay -> `replay`; reorder -> `gap` for the early frame, the stream resumes when it is re-sent in order; deletion -> `gap` for
every later frame; one flipped payload or header bit -> `bad_tag`; forgery without the key -> `bad_tag`; other session ->
`wrong_session`; valid tag but wrong chain -> `chain`.
Overhead (`eval/out/trust/overhead.json`, 20 000 frames, Python 3.14, idle machine): **102 bytes per frame** (70 header + 32 tag;
232 % of a 44-byte TECHSAT 1B beacon, 40 % of a 256-byte FUNCUBE-1 frame); seal 4.2 µs, verify 4.4–4.7 µs per frame;
Ed25519 manifest sign 50 µs, verify 99 µs (64-byte signature). `detect/run.py` refuses to run when the signed fusion lock does
not verify (`--no-verify` for development). Losses before the station are the detectors' job; after the envelope the
transport must be lossless, so a gap is rejected.

## Phase O — near-copy replay evasion and results table (2026-11-02)

`eval/evasion_near_copy.py` (run once on TEST, locked fusion, nothing retuned), `attacks.replay.near_copy`, `tests/test_evasion_near_copy.py`.
The 133 TEST recipes containing a replay (110 combos, 22 replay, 1 cross-pass evasion) applied twice: exact copies (control) and
near-copies (one seeded byte changed per replayed frame outside the counter field: FUNCUBE-1 byte 0 and seqnumber kept, TECHSAT 1B
counter and ASCII marker kept). Frames-only raw folders through `detect/run.py`. Report `eval/out/evasion_near_copy/report.md`.

| mode | replay detected (named) | any alert on a replayed frame | recording not accepted |
|---|---|---|---|
| exact | 1.000 (133 / 133) | 1.000 | 1.000 |
| near-copy | **0.000 (0 / 133)** | 0.455 [0.182, 0.727] | 0.523 [0.265, 0.780] (FUNCUBE-1 1.00, TECHSAT 1B 0.12) |

| # | Decision | Reason |
|---|---|---|
| 102 | **Near-copy finding (diagnosed after the run, nothing retuned)**: without hash matches the copies enter the counter-time line fit; when they are a large share of the pass the line fails (`line_ok` False, e.g. 56 % on line), which disables counter-regression evidence. Phase 2 fix: robust line (dominant line + lower-counter off-line cluster = copies); new version, new lock | Decision 79 |
| 103 | `eval/results.{md,json}`: one table of every challenge metric from the existing reports; count CIs Clopper-Pearson 95 %, others per-observation bootstrap; 0 / 44 bound = rule of three 6.8 %, exact 6.6 % | Phase O request |

## Phase P — packaging (2026-11-02)

Files: `attacks/run_attack.py` (replay / sequence --subtype / interference --shape --f0 --snr-db / standard on a raw folder ->
attacked folder, separate `<out>.truth.json`, before / after spectrogram PNG), `scripts/demo.py` (= `make demo`), `data/make_sample.py`
-> `data/sample/{14932721 (FUNCUBE-1, train), 15080917 (TECHSAT 1B, test)}`, `requirements.txt`, `environment.yml`, `setup.sh`,
`Makefile`, `README.md`, `eval/results.py`, `.gitattributes`; tests `tests/test_packaging.py`, `tests/test_results.py` (suite 151 pass).
Demo (fresh venv from requirements.txt, Python 3.14, Windows): both clean passes accept, both attacked passes quarantined, 111 s.

| # | Decision | Reason |
|---|---|---|
| 104 | **Pins for Python 3.11–3.14**: numpy 2.4.6, scipy 1.17.1, contourpy 1.3.3 instead of the dev venv's numpy 2.5.4, scipy 1.18.1, contourpy 1.4.0 (those need Python >= 3.12); scikit-learn stays 1.9.1 (the model pickles). Checked: `pip download --only-binary` resolves 35 manylinux wheels for each of 3.11, 3.12, 3.13, 3.14; a fresh 3.14 venv with these exact pins runs the demo and the tests, model.pkl loads without a version warning. Not executed on a Linux machine (none available here) | The jury's Kali / Ubuntu Python may be 3.11–3.13 |
| 105 | **`.gitattributes`: every file listed in a `models/*/lock.json`, the locks, `data/splits.json`, `data/raw/manifest.csv` and `data/recipes/**` are `-text`** (stored and checked out byte-exact) | With `core.autocrlf=true` the working tree had CRLF files while git stored LF: on a Linux clone 13 of the 24 fusion-lock files would fail their SHA-256 and `detect/run.py` / `make demo` would refuse to run. No file content or lock changed; staged blobs now match the active locks (fusion, replay, sequence) and the DATA.md fingerprints. The 5 remaining mismatches are the known ones (superseded fusion v1 lock; Phase L `detect/run.py` in the interference locks, decisions 91 and 99) |
| 106 | **Sample**: smallest audio + frame observation per satellite; TECHSAT 1B has frame-QC observations only in test (decision 54), so its sample is test observation 15080917 (demo only, no metric uses it). Sanitized metadata = allowlist (ids, times, transmitter, numeric station id, TLE); removed field names listed in the file | Decision 29 |

**Anonymity scan (2026-11-02)**, all tracked + new files and the full git history (`git log --all -p`), for: usernames, emails,
absolute paths (`C:\Users`, `/home/`), the local machine name, and all 106 observer / station names and coordinates found in
`data/raw/*/metadata.json`. Files: no finding (only the rule text in CLAUDE.md and metadata field NAMES in the sanitizer, its test
and the sample's `removed_fields` list). History content and commit messages: no finding. **Finding: every commit's author and
committer is a GitHub username with its users.noreply.github.com email** (4 commits). Not rewritten, as instructed; future
commits can use an anonymous identity (`git config user.name` / `user.email`), and the anonymous submission should be an export
without history (e.g. `git archive`) or a fresh repository.

**Kali Linux test (2026-11-02).** Fresh clone on a Kali Linux VM, `bash setup.sh`, `make demo`, Python 3.13 (`.venv`
3.13.12, chosen by `setup.sh` over the system python3 3.14.8). Lock check passed (the `.gitattributes` fix, decision 105,
holds on a real Linux clone). Demo done in 58 s: both clean recordings `accept` (0 alerts), both attacked recordings
`quarantine` (FUNCUBE-1: replay, counter_jump, duplicate, interference; TECHSAT 1B: replay, interference). Same attacks,
verdicts and alerts as the Windows run; only timings differ. Unit tests: 150 passed, 1 skipped in about 30 s; the skip is
`tests/test_replay_det.py:207`, which needs `data/tables/` (git-ignored, rebuilt by the reproduction steps); all 151 pass on
the development machine where the tables exist. Evidence: `docs/kali_test/` (demo_kali.txt, demo_summary.json, four
`.detect.md`, two spectrogram PNGs; checked: not git-ignored, no usernames or absolute paths). README.md, "Tested on Kali Linux".


## Phase 2 – start (2026-11-20)

Branch `phase2`. Plan: `PLAN_PHASE2.md` (project docs). Bench code `bench/`, held-out rule `docs/HOLDOUT_P2_SPEC.md`, draft gates `docs/GATES_PHASE2.md`, session keys `trust/session_keys.py`. Nothing transmitted yet. All bench numbers below come from the **offline simulation** (`bench/sim_loopback.py`) on the two public samples; frames copied, not decoded.

| # | Decision | Reason |
| --- | --- | --- |
| P2-01 | **Mode A bench = retransmit the real SatNOGS audio as USB** (analytic up-conversion, CW pilot), station = USB demodulation to 48 kHz audio + gr-satellites. Frequency plan at 528 kS/s: LO leakage within +-22 kHz, pilot +60 kHz (searched +-23 kHz), audio +120..+144 kHz. Centre 433.92 MHz | Real waveforms without writing an AO-40 FEC encoder; same decoder and folder format as SatNOGS, so detect/run.py runs unchanged. The first plan (pilot 25 kHz, IF 60 kHz) failed a unit test: at -11.2 kHz offset the audio entered the pilot search band |
| P2-02 | **New weakness W16 (interference v2)**: the feature band is the steepest spectral drop of each recording. On the public TECHSAT 1B sample (accepted clean), white noise at in-band SNR 40 dB or 30 dB moves the band edge from 11.0 kHz to 20.9-23.8 kHz and the verdict becomes `flag` in 6 / 6 runs (3 seeds x 2 SNRs; 94 and 33 alert windows for seed 1). Measured with a local ffmpeg-based audio reader, not the pinned libsndfile; to be re-measured on the pinned environment | Found while checking bench false alarms; affects any station whose audio band is narrower than 24 kHz. Fix candidate: fixed feature band per station (S3), with a robustness gate |
| P2-03 | **Bench station audio low-pass per satellite** (`rx.audio_lowpass_hz`), value to be fixed from TRAIN median f_drop before any locked bench evaluation. Simulation, TECHSAT 1B sample, CFO -11.2 kHz, in-band SNR 30 dB: 8 interference alert windows without low-pass, 0 with 11.5 kHz; FUNCUBE-1 sample: 0 without | A real SatNOGS flowgraph also limits its audio band; the bench must look like a station, not like a 24 kHz white-noise source (P2-02) |
| P2-04 | **Bench passes come from the bench pool** of the November download (25 % by hash of the observation id), never from the Phase 1 dataset | Phase 1 passes are in the replay archive: the simulated retransmission of both samples was (correctly) quarantined as `replay_cross_pass` |
| P2-05 | **Held-out S5 = all eligible November 2026 observations of both satellites**, Phase 1 rules unchanged, 75 % held-out / 25 % bench pool by SHA-256 of the observation id; rule written 2026-11-20, download 2026-12-01, single locked evaluation 2026-12-04 | W9 / W15: independent numbers; the rule is fixed before the data exist |
| P2-06 | **Session keys (S8)**: per-pass key = HKDF-SHA256(master, salt = session id, info = label + NORAD); session id = 8-byte epoch + 8 random bytes; station refuses an epoch not above the last accepted one (persistent state, atomic write) | W14: key rotation per pass and rejection of a replayed whole pass, which the per-session counter alone cannot see |
| P2-07 | Correction of P2-02 and P2-03: their detector numbers were measured with an ffmpeg-based substitute for soundfile; the detector's own Vorbis re-encoding then differed. Re-measured with the pinned environment (eval/w16_noise_check.py): 7/7 accept, 0 interference alert windows; the band upper edge still moves (11.0 -> 19.1-19.3 kHz) but v2 does not alert. W16 is NOT confirmed and is withdrawn. Bench detector numbers are re-measured in the pinned environment (task 2). Still valid: CFO estimates, audio coherence 0.955, replay_cross_pass on Phase 1 passes (no audio involved). | Measurements must use the pinned environment |
| P2-08 | Bench simulation re-measured in the pinned environment (out/bench_sim): CFO estimated 7371.0 Hz (sim 7300 + drift) and -11095.3 Hz (sim -11200 + drift); 0 interference alert windows for FUNCUBE-1, TECHSAT 1B without and with 11.5 kHz low-pass; all three quarantined only for replay_cross_pass (correct: Phase 1 passes are in the archive). The station audio low-pass is not needed and stays null | Pinned-environment measurement |
| P2-09 | **Pre-registration signed** before any S1 evaluation: `models/gates_p2/lock.json` (docs/GATES_PHASE2.md + docs/S1_PLAN.md) frozen 2026-11-20T16:14:41Z; `models/holdout_p2_spec/lock.json` (docs/HOLDOUT_P2_SPEC.md + data/holdout_p2/config_overlay.yaml) frozen 2026-11-20T16:14:42Z (UTC, Ed25519) | The gate and the held-out rule are fixed and verifiable before results exist |
| P2-10 | **S1 natural rates, TRAIN only** (`eval/s1_natural_rates.py` -> `models/replay_v2/near_dup_rates.json`; counter field, FUNCUBE-1 byte 0 and TECHSAT 1B marker masked; same length only). Frames with a natural neighbour at masked Hamming distance <= d (within pass / across passes / either): FUNCUBE-1 (615 frames, 22 obs) d 0-8: 0 / 0 / 0, d 16: 53 / 0 / 53, d 32: 184 / 210 / 218; TECHSAT 1B (54 frames, 26 obs) d 0: 0 / 0 / 0, d 1: 24 / 36 / 36, d 2-4: 27 / 36 / 36, d 8: 27 / 41 / 41, d 16-32: 27 / 43 / 43. Same counter with different bytes: 0 within / 0 across on both. d = largest distance with <= 0.1 % of TRAIN frames having a natural neighbour: **FUNCUBE-1 10, TECHSAT 1B 0** -> E2 (Hamming) on for FUNCUBE-1 with d = 10, **off for TECHSAT 1B** (negative result: 36 / 54 beacons have a natural neighbour at 1 byte); E1 (same counter, different bytes) on for both; E3 (robust line) both. 60 FUNCUBE-1 cross-station exact copies (same pass heard by two stations, \|dt\| <= 60 s, 1800 s for unreliable timestamps) are excluded as v1 does (counted separately); the `frames` QC flag is not used to select TRAIN observations (as v1 train_stats) | Thresholds from TRAIN natural rates only, before any dev evaluation |
| P2-11 | **Replay v2 implementation choices** (code only, no evaluation read): (1) `detect/run.py` is in the `fusion` / `interference*` locks, so the v1 / v2 switch is a new `detect/run_p2.py` (config `detectors.replay_version`, default **v1**) that runs `run.run` with replay v2 swapped into its namespace; (2) v2 emits only v1 evidence names, so `naming_v2.py` is not needed; (3) the v2 archive (`detect/frame_store_v2.py`) is built from the clean canonical frame table, not from `data/raw`, because the local raw folders are incomplete (e.g. 15123656: 68 of 82 files; 18 observations without `demoddata/`); it reproduces v1's hash store exactly (162 + 828 entries, same obs / sha256 / time); (4) dev LOSO re-measures the FUNCUBE-1 E2 distance per fold on the other stations' TRAIN frames (P2-10 rule): 10 in 22 folds, 11 when station 2107 is held out | Locked files untouched; same archive as v1; no in-fold leakage of d |
| P2-12 | **S1 dev result (LOSO, train + calib; `eval/s1_dev_eval.py`, `out/s1_dev/report.json` 2026-11-20T16:37:48Z, 1078 recordings): replay v2 FAILS its pre-registered gate (b, c); v2 stays off (v1 default); reported next to v1.** (a) near-copy (1 byte) named replay 1.00 (80 / 80) PASS (v1 on the same recordings 0.10); (b) replay frame false alarms on clean + benign 0.39 % (12 / 3050; stations 2107 4 / 1088, 4272 4 / 1260, 5155 4 / 64) FAIL (<= 0.1 %); (c) clean + benign recordings not accepted 15.2 % (37 / 243) FAIL (<= 13.6 %; v1 reproduced 13.6 %); the only station newly not accepted vs v1 is 2107 (0.0833, 4 / 48) | Pre-registered gate (models/gates_p2/lock.json) applied as written; no retuning |
| P2-13 | **Diagnosis of P2-12** (`eval/s1_dev_diag.py`, `out/s1_dev/diag.json`): 3 unique frames behind the 12 frame alarms. One is a v2 error (E2: two genuine consecutive FUNCUBE-1 frames 11 bytes apart, obs 15275276, station 2107; d = 10 had no margin; it also explains the whole gap in gate c, 37 vs 33). Two are v1 behaviour at tau = 0.35 (regress_single, identical in v1). v1 itself gives 0.26 % frame FA on the same dev frames, so gate (b) <= 0.1 % was mis-specified when written (it should have been 'no increase over v1', as in the Phase 2 plan); this is recorded, and v2 remains FAILED as pre-registered. v2.1 = v2 with E2 restricted (d <= 5 bytes, i.e. half the nearest natural pair 11; E2 counts only when >= 2 frames share one time shift). tau unchanged (v1 value). Dev data already seen: v2.1 dev numbers are not independent; the independent test is the Phase 2 held-out set. The v2.1 gate is in a new file `docs/GATES_PHASE2_S1_V21.md` (`docs/GATES_PHASE2.md` is signed in `models/gates_p2/lock.json` and is not edited), signed as `models/gates_p2_v21/lock.json` at 2026-11-20T16:42:01Z (UTC, Ed25519) | Pre-registered failure kept; correction is a new version with a new signed gate |
| P2-14 | **Replay v2.1 implementation** (code only, no dev evaluation read): parameter set of `detect/replay_det_v2.py` in `models/replay_v21/` (`params.json`: v1 params + E1 on, E2 d = 5 FUNCUBE-1 / off TECHSAT 1B, `e2_min_run` = 2, E3 on; `threshold.json`: tau 0.35 = v1). New key `e2_min_run` (default 1 = v2 behaviour): an E2-only twin, within the pass or in the archive, counts only when >= 2 frames share one time shift (shift_group_tol_s); E1 and exact twins unaffected; the filter uses the whole stream, so in the causal trajectory an E2 twin can appear one frame early. Selectable as `v2.1` in `detect/run_p2.py` (default still v1) and `eval/s1_dev_eval.py --version v2.1` (out/s1_dev_v21/; fixed d and tau in every fold; gate b compared with v1 on the same frames from the Phase J caches). v1 / v2 unchanged: reference outputs on both sample recordings written before the change (`tests/data/replay_golden_v1_v2.json`) | Implements P2-13 as registered in models/gates_p2_v21/lock.json |
| P2-15 | **S1 replay v2.1 dev result: PASS** of its signed gate (`docs/GATES_PHASE2_S1_V21.md`, `models/gates_p2_v21/lock.json`; `eval/s1_dev_eval.py --version v2.1`, `out/s1_dev_v21/report.json` 2026-11-20T16:48:43Z, 1078 recordings, LOSO train + calib): (a) near-copy (1 byte) named replay 1.00 (80 / 80, all stations; v1 0.10); (b) replay frame false alarms on clean + benign 0.26 % (8 / 3050) = v1 on the same frames 0.26 %, worst station 5155 6.25 % (4 / 64) in both; (c) clean + benign recordings not accepted 13.58 % (33 / 243) = v1. Stress (named replay, v2.1 / v1): 1, 2, 4, 8, 16 bytes 1.00 / 0.10; 1 byte + counter rewritten 0.94 / 0.00. **Not independent**: v2.1 was designed after seeing the dev data (P2-13). All 80 dev replay recordings are FUNCUBE-1 (no TECHSAT 1B replay variants exist in train / calib), so TECHSAT 1B replay detection is not measured on dev. Independent test: Phase 2 held-out set on 2026-12-04, v1 / v2 / v2.1 side by side. Lock `replay_v21` (25 files: the 17 detect modules run_p2 v2.1 imports, config.yaml, models/fusion/fusion.json, models/interference_v2/model.pkl, models/replay_v2/frame_store.json, models/replay_v21/{params,threshold}.json, models/sequence/{profile,threshold}.json; traced by running run_p2 v2.1 on a sample) frozen 2026-11-20T16:50:39Z (UTC, Ed25519) | Gate applied as signed; limits stated |
| P2-16 | **Held-out recipes (2026-12-01) must include TECHSAT 1B replay and near-copy variants** | Dev had none (P2-15) |
| P2-17 | **S3 decisions (user, 2026-11-21), written before any v3 code runs**: enrollment = the up to 3 most recent earlier passes (start strictly before the scored pass) of the same station and satellite passing Phase 1 audio QC, chosen chronologically; local data first, else fetched from SatNOGS (1 request / 3 s, same client, `data/raw_enroll/` + own SHA-256 manifest, start < 2026-11-01, never scored); k target 3, minimum 1, results by k (1, 2, 3), k = 0 -> v2 fallback reported separately; gate (b) = v3 ALONE >= 0.55 on whole-pass random-SIR interference variants, line screen alone reported next to it; gate (c) on a new dev SIR grid (seed tag `s3-dev`, SIR 0 / 10 / 20 / 25 / 30 dB, Phase 1 recipe code, `data/recipes_s3dev/`), gated at 20-30 dB, v2 scored on the same recordings. Written in `docs/GATES_PHASE2_S3.md` (addendum; the signed S3 row of `docs/GATES_PHASE2.md` is unchanged) and `docs/S3_PLAN.md`; W1-W15 listed in `docs/WEAKNESSES.md` | Dev has only 2 stations with > 2 passes (S3_PLAN section 3); fetching earlier public passes gives every dev pass a template without spending dev passes on enrollment |
| P2-18 | **S3 pre-registration signed** before any v3 code runs on dev data: `models/gates_p2_s3/lock.json` (docs/GATES_PHASE2_S3.md + docs/S3_PLAN.md, byte-exact) frozen 2026-11-21T11:53:02Z (UTC, Ed25519) | The S3 gate computation and enrollment protocol are fixed and verifiable before results exist |
| P2-19 | **S3 enrollment plan** (`eval/s3_enroll_fetch.py --plan`, `data/raw_enroll/plan.json` 2026-11-21T11:56:48Z; listing only, 27 API requests, no file downloaded): 60 dev passes, 22 stations; 125 enrollment passes, 28 local, 97 to fetch (TECHSAT 1B 68, FUNCUBE-1 29), ~308 MB, ~5.6 min of file requests. Scored passes by k (if every fetched candidate passes QC): k 3 51, k 2 2, k 1 4, k 0 3 (4171, 5155, first pass of 4738). Choices: Phase 1 window pages read from the cache (exact, newest first); history before 2026-08-30 listed per station with the ground_station filter, lookback 90 days, 1 page (25) per transmitter, listed when fewer than K + 2 candidates exist in the window (2 spare for QC failures) | Plan before any download; the enrollment set is defined chronologically (P2-17) |
| P2-20 | **S3 enrollment download checked** (`eval/s3_enroll_fetch.py --full`, run by the user 2026-11-21T13:21:15Z - 13:26:40Z UTC; `data/raw_enroll/{manifest,qc}.csv`, `enrollment.json` 13:26:41Z): 97 / 97 planned passes fetched (metadata + audio, 194 manifest rows, no duplicates, no .part file, 472.0 MB audio vs 308 MB estimated), 0 download failures; audio QC 95 pass / 2 fail (both duration: 14818280 station 6 audio 303.6 s vs 314 s scheduled; 14672059 station 4394 868.4 s vs 887 s), no further candidate within the 90-day lookback, so no walk-back pass was added. Enrollment: 123 passes (28 local, 95 fetched), latest enrollment start 2026-10-27 (< 2026-11-01). **Final k: k 3 49, k 2 3, k 1 4, k 0 4** (4171, 5155, first pass of 4738, first pass of 4394 after its QC failure); the 4 k = 0 passes fall back to v2 and are reported separately; lookback stays 90 days (signed rule) | Download verified before any v3 code runs on dev data |
| P2-21 | **Interference v3 implementation** (code only; no dev result read beyond a 3-recording smoke test of pass 14934136): `detect/interference_v3.py` (template, score, enrollment, v2 OR template), `models/interference_v3/params.json` (k_max 3, k_min 1, sigma_min 1 dB, 3-bin smoothing, band margin 200 Hz, 3 of 5, target FPR 1 %), `eval/s3_dev_eval.py` (stages recipes / score / report), `data/recipes_s3dev/` (300 SIR-grid recipes, seed tag s3-dev). Choices: (1) `detect/run_p2.py` is in the `replay_v21` lock, so the switch is a new wrapper `detect/run_p2_s3.py --interference-version v3` (default v2 = run_p2 unchanged); an edit of run_p2.py was made and reverted at once, the lock verifies; (2) template-only alert runs enter fusion as interference-model events carrying v2's max probability (flag tier unless v2 is confident); (3) v3 reads the station id (metadata.json ground_station or --station), which the Phase 1 detectors never did; (4) dev audio regenerated from the recipes with the clean frames taken from `data/tables/frames.csv` (local demoddata incomplete, P2-11) and the audio of 14911770 from `data/raw_enroll` (same SHA-256 as data/raw/manifest.csv); smoke check: Phase 1 window features reproduced to CSV rounding (max 0.05 Hz); (5) v2 scores = the decision-92 6-fold station-out-of-fold models, retrained (fold 1 reproduces the stored OOF scores to 2e-16) so the SIR grid can be scored; v2 alert = 3 of 5 at the locked tau_smoothed; (6) recording detected = >= 1 v3 alert window anywhere (signed wording), alert on an attacked window reported next to it; line screen = run.py settings (own f_edge / f_drop, frozen fusion cap) on whole-pass recordings; (7) tau_T per LOSO fold with an O(n log n) equivalent of eval/metrics.threshold_for_fpr | Implements docs/S3_PLAN.md / docs/GATES_PHASE2_S3.md as signed; locked files untouched |
| P2-22 | **Interference v3 FAILS its pre-registered gate (a); v3 stays off (v2 default); reported next to v2.** Dev LOSO (`eval/s3_dev_eval.py`, run by the user; `out/s3_dev/report.{md,json}` 2026-11-21T16:21:38Z; 883 recordings, 827 with k >= 1 on 56 passes, 56 fallback k = 0 on 4 passes; enrollment_mismatch 0). Gate `docs/GATES_PHASE2_S3.md` (signed): (a) worst-station window FA v3 0.0787 (station 6) > 0.02 **FAIL** (v2 0.0154, station 4272; pooled v3 0.0120 / v2 0.0032; 196,628 windows); top-5 v3 stations: 6 (3,788 windows, k 1-2) 0.0787, 431 (8,436, k 3) 0.0779, 2173 (8,372, k 3) 0.0557, 4151 (8,388, k 1-2) 0.0377, 4272 (40,360, k 3) 0.0154 (all from v2); the first four have v2 FA 0, all their v3 alarms are template-only. (b) whole-pass `interference_*` v3 0.739 (68/92) [0.637, 0.825] >= 0.55 **PASS**; v2 0.717 (66/92), line screen 0.630 (58/92), template alone 0.141 (13/92). (c) SIR grid 20-30 dB v3 0.286 (48/168) [0.219, 0.360] > 0.04 **PASS**; v2 0.191 (32/168). Curve (pooled k >= 1, 56 per point) v3 / v2: 0 dB 45 / 44, 10 dB 32 / 32, 20 dB 22 / 18, 25 dB 14 / 7, 30 dB 12 / 7. By k: k1 (n = 54) worst-station FA 0.0883 (station 6), (c) 5/12 vs v2 2/12; k2 (n = 38) worst-station FA 0.0745 (4151), (c) 1/9 vs 0/9; k3 (n = 735) worst-station FA 0.0779 (431), (c) 42/147 vs 30/147; fallback k0 (n = 56) = v2: FA 0, (c) 1/12. Final tau_T 59.34 (LOSO 58.04-59.81). Overall **FAIL**: v3 is not locked, not selectable by default; `--interference-version` stays v2. `models/interference_v3/threshold.json` left uncommitted (failed version). |
| P2-23 | **S3 v3 diagnosis and v3.1 decision** (dev only, cached spectra, no code change, no retuning): all extra window FA of v3 come from the template part, only on TECHSAT 1B, on passes whose template band (edge from the raw-audio f_drop, ~18.6 kHz) extends into bins with no signal in the re-encoded audio the detector scores (live to ~11.2 kHz, numerical floor ~-190 dB above; sigma floored at 1 dB -> T ~ 130 on numerical blips; FA peaks 15.0-18.0 kHz). 9 such passes (150-308 empty bins in band), 8 with template FA; passes without empty bins have 0 template FA. Not W7 band mismatch (station 2173 alarms with three matching 18.6 kHz enrollment passes), not k, not enrollment age (0-15 days). tau_T 59.3 is driven by these windows and by benign `noise_rise` lifting low bins near the receiver edge. Decision: v3.1 = v3 + (1) band edge from the re-encoded spectra + (2) bins with template level < -60 dB ignored (fixed, not tuned); gate `docs/GATES_PHASE2_S3_V31.md` with the same three criteria, ablations ungated | The two fixes remove the measured cause; dev is not independent after this diagnosis, the held-out set (2026-12-04) is the test |
| P2-24 | **S3 v3.1 pre-registration signed** before any v3.1 code runs on dev data: `models/gates_p2_s3_v31/lock.json` (docs/GATES_PHASE2_S3_V31.md, byte-exact, SHA-256 4ec4d60c...) frozen 2026-11-21T16:28:04Z (UTC, Ed25519) | v3.1 definition, -60 dB value and gate fixed and verifiable before results exist |
| P2-25 | **Interference v3.1 implementation** (code only; dev result not read beyond a 3-recording smoke test): `detect/interference_v31.py` (v3 module unchanged and imported; `f_drop_chained` = steepest_drop of the median chained window PSD; empty-bin mask m(f) < -60 dB; smoothing group valid only if all 3 bins kept; no bin left -> T = 0), `models/interference_v31/params.json` (v3 values + band_edge chained, min_level_db -60); ablations fix1_only / fix2_only are parameter overrides of the same code, not separate versions; `detect/run_p2_s3.py --interference-version v3.1` (default v2; v3 unchanged; refuses without models/interference_v31/lock.json unless --no-verify); `eval/s3_dev_eval.py --version v3.1`: no audio processing, template score recomputed from the cached float16 spectra for every v3 record, v2 scores / labels / line screen reused from out/s3_dev/rec; report stage refactored with v3 defaults (v3 report recomputed identical). Known difference: v3's own T was computed mostly from float32 spectra, v3.1 from the float16 cache; per-record check `v3_recompute_max_abs_diff` (smoke: 0.055 on a pass without empty bins, 0.77-0.84 on empty-bin passes, where float16 steps are coarse at -190 dB) | Reuses the signed population exactly and makes the run minutes instead of hours; the float16 effect is measured, not assumed |
| P2-26 | **Interference v3.1 FAILS its pre-registered gate (a) (`docs/GATES_PHASE2_S3_V31.md`, signed); S3 is reported as a PARTIAL result.** Dev LOSO (`eval/s3_dev_eval.py --version v3.1`, run by the user; `out/s3_dev_v31/report.{md,json}` 2026-11-21T16:37:44Z; 883 records rescored from the cached spectra; gate computed on the v3.1 template scores, the 'v3' keys of the report are reused names). (a) worst-station window FA 0.1100 (station 4011, FUNCUBE-1, k 1, 3,464 windows) > 0.02 **FAIL**; next 2107 (FUNCUBE-1, k 3, 31,060) 0.0250, 4272 (FUNCUBE-1, k 3, 40,360) 0.0209; pooled 0.0102; v2 alone worst 0.0154 (4272), pooled 0.0032. (b) 0.717 (66/92) **PASS** = v2 0.717 (66/92); line screen 0.630 (58/92); template alone 2/92. (c) 0.191 (32/168) **PASS** = v2 0.191 (32/168). Curve v3.1 = v2: 0 dB 44/56, 10 dB 32/56, 20 dB 18/56, 25 dB 7/56, 30 dB 7/56. tau_T 47.49 (v3 59.34). Not gated: fix 1 only = v3.1 (worst 0.1100 at 4011); fix 2 only worst 0.1143 (4011), (b) 66/92, (c) 32/168; v3 recomputed from the same float16 cache worst 0.0803 (station 6), (b) 68/92, (c) 48/168, tau_T 59.28 (stored-v3 vs cache max |dT| 1.26). Diagnosis (dev, no change): the empty-bin false alarms of v3 are gone (TECHSAT 1B stations 0 FA); all remaining template FA at 4011 / 2107 / 4272 are on FUNCUBE-1 benign variants inside `noise_rise` operations (clean variants: 0), peak 234-281 Hz, bins 48-52 dB below the band median (kept by the -60 dB rule, sigma ~1 dB) that the added white noise lifts; concentrated in 1 pass at 4011 (381 windows), 6 of 12 passes at 2107 and 4272; v2 FA at 4272 (1.54 %) unchanged. The v3 weak-SIR gain (16 extra detections at 20-30 dB) is all on TECHSAT 1B stations with empty bins and disappears with them; whether it was interferer-caused is [UNVERIFIED]. **Decision (taken before this result): v3.1 is the LAST dev iteration of S3; S3 is reported as partial, v2 stays the default; v3.1 is still scored on the Phase 2 held-out set on 2026-12-04 next to v2, not used in the verdict.** `models/interference_v31/threshold.json` left uncommitted | Pre-registered gate respected; no further dev iteration after reading the result |
| P2-27 | **Bench mode B: signed link** (new files only, simulation; nothing transmitted): `bench/link_phy.py` 2-FSK CPFSK 9600 bit/s, h = 1 (+-4800 Hz), non-coherent tone correlators (chosen over GFSK: orthogonal tones, optimum non-coherent detection, no carrier phase needed; bandwidth not a constraint on a conducted bench), carrier at +132 kHz (bench audio zone, clear of DC leakage and pilot zone), burst = 12 B preamble + 0x1ACFFC1D sync + u16 length + payload + CRC-32 + tail (23 B PHY overhead), CFO per burst on the preamble (lag-2 then lag-22 autocorrelation); `bench/link_signed.py` sender (EpochState per-pass HKDF key, Sealer) / receiver (Verifier per session; foreign session id: tag first, then epoch -> rollback; strict gap policy by default, optional resync), --sim / --write-tx-iq / --read-rx-iq (SigMF cs16 via bench/iqfile, chunked read); `bench/link_attacks.py` (simulation only). Frames: real FUNCUBE-1 frames from data/tables/frames.csv (obs 14932721 16 frames, 14934136 15 frames; SHA-256 checked) because data/sample/14932721 has no demoddata. Master key keys/private/master.key created locally (git-ignored). Results (sim, +15 kHz sat / -18 kHz attacker, 15 dB): clean 0 rejections; (a) earlier pass replayed after the live session -> rollback 16/16 (replayed while still in the earlier session -> replay); (b) replay 3/3; (c) bad_tag 1/1; (d) 2 dropped -> strict: gap for all 7 later frames, resync: ok_after_gap (missing 2); (e) random key -> bad_tag 3/3. Envelope overhead 102 B/frame = 39.8 % of a 256 B frame, 42.4 % over the pass (1632 / 3846 B). PHY (sim): 120/120-frame tests pass at +-20 kHz, 12 dB; 60/60 at +-20 kHz, 10 dB; 51-58/60 at 8 dB; CFO error < 20 Hz; offsets to +-27 kHz decoded (design limit +-26.4 kHz) | Signed provenance on the bench radio link; strict gap semantics kept from Phase 1, so one lost RF frame rejects the rest of a pass unless resync is chosen (open question) |
| P2-28 | **Radio link default gap policy = resync** (`bench/link_signed.py`, `bench/link_attacks.py`, new `bench/demo_link.py`): on the radio link an authentic envelope with a forward counter jump is accepted (ok_after_gap), the skipped counters are reported as missing (never silently; also when a new session starts after counter 0), the chain restarts from its header; replay / rollback / bad_tag rules unchanged; `--gap-policy strict` kept. The strict Phase 1 rule stays the default for files: `trust/envelope.py` unchanged. Sim (+15 / -18 kHz, 15 dB): 2 dropped frames -> 13/13 accepted, 2 missing (strict: 6 accepted, gap 7); old frame replayed after a gap still rejected (replay, unit test) | Under the strict rule one frame lost or jammed on the radio rejects the rest of the pass: a denial of service by a single short burst of jamming |

Simulation check (offline, both samples): CFO estimated within 0.1 Hz of the simulated value (7300 Hz + drift; -11200 Hz + drift); phase-insensitive coherence of the bench audio with the source 0.955, against 0.952 for a plain Vorbis re-encode of the source (the radio chain is transparent at in-band SNR 30 dB); detector runtime 7-11 s per pass.
| P2-29 | **Bench install scripts** (new files only, not run on target machines): `bench/setup/setup_rpi.sh` (Raspberry Pi OS 64-bit Bookworm, refuses non-aarch64), `bench/setup/setup_kali.sh` (+ USB pass-through note, VirtualBox / VMware), shared `bench/setup/_common.sh`; each apt package installed only if apt has a candidate, else warning (python3-libiio, gr-satellites names [UNVERIFIED]); requirements.txt as binary wheels only; if `import iio` fails in the venv, the apt binding is linked in; udev rule for 0456:b673/b674; tests: attack scenarios deselected when `data/tables/frames.csv` (git-ignored) is absent; version block printed for docs/BENCH_LOG.md. `bench/setup/CHECKLIST.md` (receive-only first day), `bench/setup/SHOPPING.md` | One command per machine; no step transmits; missing packages reported, never silently skipped |
| P2-30 | **Bench setup fixes**: (1) apt availability check rewritten: `apt-cache policy` output captured, then the `Candidate:` line parsed (LC_ALL=C); the old `apt-cache policy | grep -q` under `set -o pipefail` failed on SIGPIPE, so every package (e.g. Kali libiio-utils 0.26-2+b2, gnuradio 3.10.12.0-6+b5, gr-satellites 5.8.0-2.1+b1) was reported unavailable (reproduced with a fake apt-cache); (2) system libiio 0.x -> venv gets `pylibiio<1` (pylibiio 1.0 needs libiio 1.x); system libiio and pylibiio versions printed; (3) Kali: gnuradio / gr-satellites off by default (attacker role, 2.8 GB RAM VM), `--with-gnuradio` to install; (4) bench/README.md: the station records its gr-satellites version per session (Kali 5.8.0 vs Phase 1 pin 5.9.0) | Reported by the user from the Kali VM; packages were present but skipped |
| P2-31 | **S4 decisions and gate addendum written** (`docs/S4_PLAN.md`, `docs/GATES_PHASE2_S4.md`, before any S4 code): Q1 detection on mode B simulation / bench only, SatNOGS for FA only (optimistic for noise_rise: no re-decoding); Q2 no re-decoding before 2026-12-11; Q3 separate field `jamming_suspected`, fusion untouched. Primary statistic without pilot: in-band power P_w ([98, 166] kHz, referred to the RX input) vs loss L_w per 10-frame window, candidate L_w >= 0.3 and P_w >= P0, alert on >= 2 consecutive candidates; P0 = 99th percentile of lossy benign calib windows (LOSO on SatNOGS, refit on benign bench calib sessions). Sim: 7 benign conditions, jammers continuous / 50 % duty / full-band (covers the pilot zone), SIR -10..20 dB, seed tag s4-dev. Gate: worst-condition FA <= 1 % (sim, SatNOGS clean / benign, bench), CP one-sided 95 % bound and per-pass FA reported; detection with Wilson 95 %, no threshold | User decisions on the S4 plan; a real satellite has no pilot and a real jammer is co-channel |
| P2-32 | **S4 pre-registration signed** before any S4 code runs on dev data: `models/gates_p2_s4/lock.json` (docs/GATES_PHASE2_S4.md SHA-256 b4bd5c22..., docs/S4_PLAN.md 2f8cdffd..., byte-exact) frozen 2026-11-22T14:13:00Z (UTC, Ed25519) | jam_v1 definition, thresholds procedure and gate fixed and verifiable before results exist |
| P2-33 | **S4 jam_v1 implementation** (code only; no dev run beyond the smoke test): `bench/zone_power.py` (zone power per 50 ms block by FFT/Parseval, zones inband [98, 166] kHz, pilot [37, 83] kHz, floor [-250, -180] kHz; SigMF CLI, chunked, RX gain from the meta), `detect/jam_v1.py` (gate A: 10-frame windows, L / P with gain removed, L0 0.3, P0 = 99th percentile of lossy benign threshold windows, >= 2 consecutive candidates; per-frame lost-burst power kept for the ablation), `models/jam_v1/params.json`, `bench/link_jam_sim.py` (gate B: 60-frame passes through the real PHY, generated and demodulated one window at a time; payloads sealed by link_signed.Sender; per-block RX gain recorded), `eval/s4_dev_eval.py` (refuses without a verified `gates_p2_s4` lock; resumable sim stage, report stage with gate (a), detection with Wilson 95 %, CP one-sided bound, per-pass rates, ablations; `--smoke` on separate 'smoke' seeds). Smoke (smoke seeds, timing / sanity only, not a dev result): 4.8-6.7 s per 60-frame pass on this PC; full dev grid = 850 runs | Gate signed first (P2-32); full run left to the user (rule 2) |
| P2-34 | **S4 gate (b) script + alert wording** (code only; smoke on 3 passes, no gate result read). (1) `eval/s4_satnogs_fa.py`: FUNCUBE-1 train + calib, clean + Phase 1 benign recordings; in-band audio power per Phase 1 window PSD on [f_low = 100 Hz, f_edge] (gate A), relative to the median of 10 s block means; spectra from the **S3 cache `data/cache/s3_spectra/rec`, float16 = reduced precision (as in S3, P2-25)**, missing ones regenerated from the recipe with the S3 pipeline into `data/cache/s4_spectra/rec` (float32); expected frames from the clean counters (first to last decoded), spans from the interpolated counter-time line; LOSO P0 per held-out station; FA clean / benign, CP one-sided 95 %, per-recording FA, worst station, benign by operation type; per-source recording counts written to out/s4_satnogs/power_log.json and the report. Coverage before the run: 29 passes, 5 stations, 107 recordings, **104 in the S3 cache, 3 to regenerate** (fail -> reported). Cache precision (smoke, 12 recordings of 3 passes): feature-band power from the float16 cache vs Phase 1 `power_db` max abs diff 0.006 dB. Exclusion rule implemented as signed (counters non-increasing in time); time ties allowed because frame timestamps have 1 s resolution (obs 14934136 has counters 23162978 / 23162979 both at t = 57 s), first draft wrongly excluded ties. (2) jam_v1 alert text "jamming or strong interference suspected" + equivalent field `jamming_or_strong_interference_suspected`; the field `jamming_suspected` kept because the signed gate names it. **Known limit, not a defect:** benign noise / interference strong enough to cause loss on a strong link is physically indistinguishable from jamming by power and loss; stated here and in `detect/jam_v1.py` because `docs/S4_PLAN.md` is signed (gates_p2_s4 lock) and is not edited (it already lists this as a known limit, section 2) | User decisions; the plan file is locked |
| P2-35 | **jam_v1 FAILS its pre-registered gate (a)** (mode B simulation, `out/s4_dev/report.json`; the user's text said gate (b), but `worst_condition noise_rise, worst_fa 0.08, pass false` is the gate (a) output of `eval/s4_dev_eval.py`; gate (b) `eval/s4_satnogs_fa.py` has not been run, `out/s4_satnogs/` does not exist): FA 8 % on noise_rise (24/300 windows, CP 95 % upper 0.111, 12/50 passes; all other benign conditions 0/300, upper 0.0099), P0 = -33.72 dB from calib (496 lossy benign windows; the top 1 % are calib noise_rise windows). Benign noise rise raises in-band power; any loss then looks like jamming, the physical limit stated in the plan. Diagnosis (no retuning): every FA window is in the rise span (frames 20-39, 2 windows, L = 10/10), rise 4.9-5.8 dB (runs with rise <= 4.8 dB: no alert), P 0.05-0.68 dB above P0 (nominal P median -36.15 dB); the loss is caused by the rise itself, not by natural gaps. Detection (Wilson 95 %, 120 windows each): continuous and 50 % duty 1.000 [0.969, 1] at SIR -10..+5 dB, 0.000 [0, 0.031] at +10/+20; full-band 1.000 at -10..+10, 0.000 at +20. jam_v1 stays informational only (separate field, not in the verdict); no further S4 iteration before 2026-12-11; detection is reported from the simulation and later from the bench, with its false-alarm limit stated next to it. | Pre-registered gate failed; reported as is, no retuning after reading the result |
| P2-36 | **jam_v1 gate (b) PASS** (`eval/s4_satnogs_fa.py --stage all`, `out/s4_satnogs/report.json`, run by the user): worst condition clean, worst FA 0.0 over 92 recordings (23 FUNCUBE-1 train + calib passes x clean + 3 benign), all 92 from the S3 cache (float16, reduced precision), 0 regenerated. Excluded by the signed rule: 14966979, 15297741 (non-increasing counter-time line), 14987124 (no decoded counter). Failed: 14971294, 15081287, 15299816 (not a selected-audio dev pass): Phase 1 audio QC rejected them (`qc_status` rejected, `audio_qc` 0, `selected_audio` 0, no `f_edge_hz`, so the gate band [100 Hz, f_edge] is undefined). Optimistic, as stated in the plan: benign variants keep the clean frame list (no re-decoding, same loss counts). **Overall S4 status:** gate (a) FAIL (P2-35, sim noise_rise FA 8 %), gate (b) PASS; jam_v1 stays informational only (separate field, not in the verdict); detection to be measured on the bench (gate c / d). | Pre-registered results reported as is; no retuning |
| P2-37 | **Bench rehearsal without hardware**: `bench/fake_pluto.py` (adi.Pluto stand-in, selected only by a `fake:` URI in the bench config devices; shipped config stays `usb:`; in-memory cable: TX gain, 30 dB path loss, fixed 7 kHz carrier offset, RX gain, noise, 12-bit RX values; 4 s idle lead = "start the station capture, then transmit"), `tests/test_bench_dry_run.py` (real scripts end to end: probe, safety refusal at 0 dB and above -10 dB gain, acceptance at 30 dB, make_attack_iq tone, prepare_tx on a 60 s cut of data/sample/14932721, tx_play -> rx_capture, iq_to_satnogs --frames-from, detect/run.py; mode B link_signed write -> tx_play -> rx_capture -> read). Result: 3 passed (mode A: CFO and pilot SNR recovered, verdict quarantine / replay_cross_pass as expected for a Phase 1 pass; mode B: 16/16 frames accepted). Fixes: `bench/pluto.py` routes `fake:`; `bench/probe.py` lists configured fake devices (`--config`); `bench/iqfile.py` hashes the data file in chunks (it read the whole file, ~0.7 GB for a 320 s capture, on a Pi). Levels are a rehearsal model [UNVERIFIED as Pluto behaviour]; nothing is transmitted. | Catch script bugs before the Plutos arrive |
| P2-38 | **Fingerprint study pre-registration** (plan only, no capture): `docs/FINGERPRINT_PLAN.md` (features F1-F6 from the station IQ: pilot / carrier CFO, IQ image rejection, floor-zone noise, SNR, pilot phase noise, CFO stability; hypotheses H1 same-device relay cancels its own CFO, H2 double noise / quantisation / IQ imbalance / phase noise remain, H3 non-relay attacker keeps its CFO; protocol >= 2 days x 2 sessions x modes A and B x classes L / R1 relay / R2 file playback x 3 captures, cold + >= 20 min warm-up, temperature logged, two TX gains, attacker power matched within ±1 dB, interleaved order) and `docs/GATES_PHASE2_FP.md` (exploratory, no pass threshold; day 1 train -> day 2 test, no random split (Arp et al. 2022); capture-level AUC with 2000-resample bootstrap 95 % interval; B0 CFO threshold, B1 single features, B2 logistic regression before any learned model; `fp_v1` lock before day 2; negative result reported). Motivation: TECHSAT 1B content evidence is weak (Hamming off, P2-10; 16.7 % natural rewrites, decision 72) Lock `models/gates_p2_fp/lock.json` frozen 2026-11-22T16:35:32Z (UTC, Ed25519) | Exploratory study fixed before data; informational only |
| P2-39 | **Station Raspberry Pi recorded + embedded measurements** (`docs/BENCH_LOG.md` Machines / Embedded measurements, `eval/results_p2.md`): RPi 4 Model B Rev 1.5, 1843 MiB, Debian 13 aarch64, Python 3.13.5, libiio 0.26 / pylibiio 0.25, GNU Radio 3.10.12.0, gr-satellites 5.5.0 (Phase 1 pin 5.9.0). Keep 5.5.0 for now; compare decoded frames with the source frames on the first bench pass (mode A, FUNCUBE-1); build 5.9.0 from source only if decoding differs. On the Pi (one run each, with start-up): detect/run.py 35.11 s / 605652 kB (FUNCUBE-1 sample), 40.45 s / 631368 kB (TECHSAT 1B sample), both accept as on the PC; demo_link --sim 28.6 s (PC 6.7 s), 7/7 as expected | Avoid a source build unless decoding shows a difference; the station Pi runs the detectors within its RAM |
| P2-40 | **Committed sample frames + loader fallback** (`data/sample/14932721/frames.csv`, 16 clean FUNCUBE-1 frames, same columns as `data/tables/frames.csv`, CC BY-SA 4.0 attribution in `data/sample/14932721/FRAMES_SOURCE.md`): `bench/link_signed.load_frames` falls back to it when the default `data/tables/frames.csv` is missing and prints the source used (stderr). Tested with `data/tables` hidden: obs 14932721 loads (16 frames), but **`bench/demo_link.py --sim` still fails on a fresh clone**: `bench/link_attacks.py` also loads the live pass obs 14934136, which the sample does not contain; tests/test_link_signed.py 7 failed / 5 passed without tables, 12 passed with them. Adding 14934136 to the sample is left to the user's decision | Sample limited to the requested observation; remaining gap reported, not widened without approval |
| P2-41 | **Held-out download: retry / skip wrapper** (`data/holdout_p2/fetch_robust.py`, new; `data/satnogs_api.py`, `data/download_satnogs.py`, `fetch_holdout.py` unchanged): `fetch_holdout.py --full` stopped 3 times at obs 15514012 (FUNCUBE-1, 122/197) with ChunkedEncodingError "IncompleteRead(0 bytes read, 256 more expected)". Last failing URL (0-byte `.part`, 2026-12-01 21:40 local): `https://s3.eu-central-1.wasabisys.com/satnogs-network/data_obs/2026/11/23/6/15514012/data_15514012_2026-11-23T06-02-33_g0` (demod file 65/68). The earlier interrupted file (`..._06-07-13_g0`) downloaded on the next run, so the failure is not proven to be one permanently broken file [UNVERIFIED]. `.part` deleted; the complete files of that observation are kept (written via .part + rename, recorded on resume). Wrapper: each file retried 3 times (5 / 15 / 45 s); if it still fails, the observation's folder is deleted, it is recorded as `download_failed` (URL, error, UTC) in `data/holdout_p2/download/failures.json`, and the download continues. **Reporting rule** (not a change of the signed selection rule): an observation that cannot be downloaded is excluded from the held-out set and reported with counts per satellite (`full_report.json` `per_satellite`, `check_integrity.py`). Failed observations are retried on each rerun. `data/holdout_p2/check_integrity.py` (hashes / sizes / paths only) + README. Tests: `tests/test_holdout_fetch_robust.py` 5 passed (fake client) | A server-side read failure must not block the remaining 75 observations; exclusions are reported, never hidden |
| P2-42 | **TX safety mode `software_limited`** (bench/ only; team decision 2026-12-07 on the RF professor's advice, no 30 dB attenuators available). `bench/config.yaml` gains `safety.tx_mode` (`attenuated`, shipped default, unchanged behaviour; `software_limited`) and `safety.no_antenna` (shipped `false`). software_limited: declared attenuation stays the truth (0 with a bare cable; >= 30 dB refused, use attenuated); **cap: TX hardware gain <= -40 dB, module constant `SW_LIMITED_GAIN_CAP_DB`**, range -89.75..-40, not raisable from config or CLI; refused unless `no_antenna: true`, `--transmit` and `--no-attenuator-ack` (and `--i-have-30db-attenuation` absent). **Procedure** (`bench/pluto.configure_tx_software_limited`, `tx_play.run_software_limited`): gain -89.75 first, then rate / LO / bandwidth, then requested gain, read back, abort if off by > 0.5 dB or above the cap, before any buffer; `finally`: destroy TX buffer, gain -89.75 (also on exceptions / Ctrl-C); one JSON line per session in `out/bench/sessions.jsonl`. Nominal worst case at the RX input with 0 dB: 7 - 40 = -33 dBm < +2.5 dBm [UNVERIFIED: nominal TX max]. Tests: `tests/test_tx_software_limited.py` (FakePluto only). Limit: software-only protection; root CLAUDE.md rule 1 still states the 30 dB minimum (not edited here) | Bench work without attenuators; the attenuator mode stays preferred |
| P2-43 | **Calendar slip of the held-out evaluation: planned 2026-12-04 (P2-05, `docs/HOLDOUT_P2_SPEC.md` section 5), rescheduled to 2026-12-10**, because the held-out download failed (P2-41: `fetch_holdout.py --full` stopped 3 times at obs 15514012 on 2026-12-01; download resumed with `fetch_robust.py`, manifest rows dated 2026-12-09). State on 2026-12-09 (counts only): 187 of 197 planned observation folders in `data/holdout_p2/raw`, `split.json` and `failures.json` not yet written. The evaluation script `eval/run_holdout_p2.py` did not exist before 2026-12-09 and is written after the spec, before any held-out file is opened. The slip is reported as is; the selection rule, the window and the single-run rule are unchanged | Deviation from the signed timeline stated, not hidden |
| P2-44 | **Held-out evaluation design** (`eval/run_holdout_p2.py`, `eval/holdout_p2.yaml`, `tests/test_run_holdout_p2.py`; user decisions 2026-12-09). (1) **No frame decoder**: frames = SatNOGS station `demoddata/`, as in Phase 1 (decision 9; `detect/run.py` never calls gr-satellites); `conda run -n grsat gr_satellites --version` is recorded in the run marker for provenance only. (2) **Two locks**: the recipes need the held-out frame tables, so `holdout_p2_run` (script, plan config, manifest, split, plan, failures, the Phase 1 QC / tables / recipe / attack code) is frozen first; `prepare` (QC, tables, recipes, no detector) runs under it; then `holdout_p2_recipes` (recipe tree digest, splits, tables, prepare report) is frozen; `run` requires both plus the Phase 1 detector locks, `replay_v21`, `holdout_p2_spec`, `gates_p2`, `gates_p2_v21`. (3) **Versions**: replay v1 and v2.1, each with interference v2, sequence v1 and the locked fusion. **Replay v2 is not run: it has no deployable threshold** (its dev evaluation used a per-fold tau and E2 distance, P2-12; `models/replay_v2/threshold.json` never existed); choosing one now would be a new threshold. **User decision pending before `freeze-run`.** Excluded with reasons: interference v3 / v3.1 (failed gates, no lock, enrollment would need new November downloads), jam_v1 (bench IQ only), sequence v2 (decision 100). (4) **Recipes**: `data/make_recipes.py` unchanged, Phase 1 test mix, seed = SHA-256("20261201:obs:variant") (wrapper replaces `recipe_seed`); all held-out observations are `test`; QC unchanged (incl. `keep_first` 40 for TECHSAT 1B audio, no manual review: flagged = kept). (5) **Recordings**: clean / benign / combo / interference / snrgrid / audio evasions end to end (audio + demoddata, Phase N); replay / sequence / cross-pass frames only, and every replay-holding recipe as exact + 1-byte near copy (Phase O). The audio front end and line screen are computed once per recording and shared by both versions (wrapper, `detect/run.py` unchanged). (6) **Unknown families**: Phase 1 evasions + near-copy. (7) **Single run**: `RUN_MARKER.json`; an interrupted run continues only with `--resume` and identical locks; any later run needs `--post-hoc TAG`, goes to `eval/out/holdout_p2_posthoc/` and is labelled "POST HOC" in every output. (8) **Report**: false alarms first (clean + benign recordings not accepted; all / clean / benign / Phase 1 stations (any satellite) / new stations / per satellite / per station; k/n with Wilson 95 % and per-observation bootstrap), frames named replay on negatives, then detection by family, unknown families apart. (9) **Run order and stopping rule** (pre-registered): T2 frame attacks, T1 negatives + standard scenario, T3 interference + audio evasions, T4 SNR grid; only tiers finished for every observation are results. **Runtime estimate [UNVERIFIED]**: 28.9 s per audio recording (Phase 1 median, `eval/out/standard_test/report.json`), at most about 107 audio observations (67 FUNCUBE-1 + 40 TECHSAT 1B cap) -> T1 about 12 h, T3 about 4 h, T4 about 9 h; prepare (QC + tables) about 1-2 h. The full plan does not fit before 2026-12-11 with one worker: **user decision pending** (keep and stop by the rule, or reduce the counts in `eval/holdout_p2.yaml` before `freeze-run`). Tests: 15 passed (toy data: dev sample 14932721, frames only) | Run once, locked, with every change of plan stated before the held-out is opened |
| P2-45 | **Held-out run in 3 parallel parts, false alarms first, pre-registered reduction applied** (user decisions 2026-12-09, before `freeze-run`; replaces the run order and the "one worker" of P2-44). (1) Replay v2 exclusion confirmed by the user (P2-44 (3)). (2) `run --shard I/3`: observations of the locked recipe tree, sorted by id, round robin (id k -> part k mod 3 + 1), one process per part (parent + 1 pool worker), one marker per part (`markers/shard_I_of_3.json`); every part of a run must use the same N; `report` merges the parts: complete only when all parts are, a tier is a result only if complete in every part. **3 parts, not 6, and exception to CLAUDE.md rule 2 ("one worker for heavy work") for this evaluation only**: the PC has 7.7 GB RAM; 6 parts would need about 6.6-8.4 GB (memory risk), 3 parts about 3-4 GB. (3) Tier order: **T0 false alarms (clean + benign, full)** first, then T2 frames only, T1 standard scenario (combo), T3 interference + audio evasions, T4 SNR grid. (4) **Reduction, applied** (`eval/holdout_p2.yaml` `reduction: enabled: true`, keep combo 5, snrgrid 5 of 10 each): rule written before the data are opened (apply only if the estimate exceeds 8 h; remove the minimum); per observation, the first 5 full recordings of combo and of snrgrid in seed order (salt 20261201). Every family, station, TECHSAT 1B variant, negative, frames-only and near-copy recording kept (near-copy / exact from all 10 combos). 5 + 5 is the minimum: central estimate 7.9 h, 6 + 5 gives 8.2 h. (5) **Measurement** (dev sample 14932721, 284 s audio, one process, one-off probe script not kept in the repo, Windows peak working set, not held-out): load_clean 2.5 s, apply + write 2.0 s, run v1 12.9 s, v2.1 0.2 s (shared audio front); peak working set 726 MB (143 MB at start), peak commit 1675 MB. **Estimate [UNVERIFIED]** (<= 107 audio observations = 67 FUNCUBE-1 + 40 TECHSAT 1B cap; 24-32 s per full recording, from this measurement scaled to the Phase 1 median durations 394 / 535 s and from the Phase 1 median run time 28.9 s; load_clean ~0.5 h and T2 <= 145 x 31 frames-only recordings x ~1 s ~1.25 h, single-process equivalents; 1.1x slowdown assumed for 3 parallel processes; prepare 1-2 h, single process): without reduction (29 full recordings per audio observation) one process 22-29 h, **3 parts 9.2-12.7 h**; **with reduction (19 per observation) 3 parts 6.6-9.3 h, central 7.9 h**. If the run overruns, the stopping rule applies (T4 last). **Memory [UNVERIFIED, extrapolated at ~2 MB per audio second]**: about 1.0-1.4 GB per part at median durations, up to ~2.3 GB for the longest Phase 1 pass (943 s); 0.7 GB free on the PC at the time of the measurement: close other applications before the run. Tests: `tests/test_run_holdout_p2.py` 20 passed | Fits before 2026-12-11 without changing what is measured; reduction fixed before the data are opened; memory risk avoided |
| P2-46 | **Held-out evaluation run (first run, status complete)** (`eval/out/holdout_p2/report.md`, `eval/out/holdout_p2.json`, markers `eval/out/holdout_p2/markers/`). Started 2026-12-09T23:07:29Z (parts 2 and 3 at 23:07:39Z and 23:07:53Z); 3 parts (P2-45), pre-registered reduction enabled (combo 5, snrgrid 5); parts finished 2026-12-10T01:56:54Z-02:10:12Z (02:56-03:10 local, UTC+1). Run 2c6796bdb393+e9c3045e110e+3f0b1e0b54bb. All tiers complete (T0 376, T2 1174, T1 183, T3 432, T4 450 recordings), 0 errors. **False alarms (clean + benign recordings not accepted), v1 = v2.1**: all 73/376 = 0.194 [0.157, 0.237]; clean 22/106 = 0.207 [0.141, 0.294]; benign 51/270 = 0.189 [0.147, 0.240]; Phase 1 stations 17/170 = 0.100 [0.063, 0.154]; new stations 56/206 = 0.272 [0.216, 0.336]; frames named replay 16/9708 = 0.002 [0.001, 0.003]. **Detection**: near-copy named replay v1 134/466 = 0.288 [0.248, 0.330], v2.1 430/466 = 0.923 [0.895, 0.944]; replay intra pass 95/97 = 0.979 [0.928, 0.994] both; cross-pass replay 1/25 = 0.040 [0.007, 0.195] both (alarm 24/25); sequence named correctly v1 86/120 = 0.717 [0.630, 0.790], v2.1 59/120 = 0.492 [0.404, 0.580]; standard scenario all three detected v1 57/183 = 0.311 [0.249, 0.382], v2.1 58/183 = 0.317 [0.254, 0.388]; evasion near threshold interference detected 0/33 = 0.000 [0.000, 0.104] both. **Excluded**: replay v2 (no deployable threshold, P2-12 / P2-44), interference v3 (failed gate P2-22, no lock), interference v3.1 (failed gate P2-26, no lock), jam_v1 (bench IQ only, no IQ in SatNOGS audio), sequence v2 (failed Phase 1 gate, decision 100). Two Windows restarts at 04:58 and 05:01 local on 2026-12-10 (reported by the user), after all parts had finished: no effect on the results (markers complete before them). `report` written 2026-12-10T09:52:10Z. No run or report executed after this entry; no locked file or threshold changed. Post hoc descriptive analysis (per station, from report.md only) in `eval/results_p2.md` | Single held-out run reported as measured, false alarms first; v2.1 does not lower false alarms versus v1 on the held-out set |
| P2-47 | **Local read-only demo UI** (`demo/`: `server.py` stdlib http.server on 127.0.0.1, `model.py`, `static/index.html` single page with canvas plot, no CDN, `record_link_sim.py`, `detect_capture.py`; `tests/test_demo_ui.py`; no change to detect/, trust/, models/, eval/, attacks/ or locked files). Sources only: detect.run JSON, link-simulation JSON, `out/bench/sessions.jsonl`, `eval/out/holdout_p2/report.md` (copied verbatim); absent values shown as n/a. **Choices**: (1) `bench.demo_link` prints text only, so `demo/record_link_sim.py` calls `bench.link_attacks.run` for the same scenarios and writes JSON (+ run time, tracemalloc peak). (2) `demo_link --sim` fails here: `data/tables` is missing, obs 14934136 not in the sample (P2-40); option `--substitute-sample-frames` uses obs 14932721 for every pass and is labelled in the file and the UI; recorded session `demo/sessions/link_sim_sample_2026-12-10T102131Z.json`: 6 of 7 scenarios as expected, **d_strict UNEXPECTED** (gap 8, expected 7, because the sample pass has 16 frames), shown as such. (3) Verdict card: detect.run fusion verdict as is (ACCEPT / FLAG / QUARANTINE, FLAG kept rather than mapped); link session REJECT if the receiver rejected any frame, else ACCEPT, missing counters stated. (4) HMAC valid/invalid derived from the receiver verdict (tag checked first in `trust/envelope.Verifier.verify`): bad_tag = invalid, malformed / phy_crc = n/a. (5) Spectrum = the line screen's own statistic (mean baseline-normalised PSD) and its per-window threshold (+10 dB, flag if > 30 % of windows), computed by `demo/detect_capture.py` with detect/ functions; link sessions have no spectrum (n/a). (6) detect.run started in a child process, signed models verified, one job at a time; held-out paths refused. Checks: sample 14932721 -> ACCEPT, 284.2 s, detect.run 13.4 s, tracemalloc peak 469.6 MB (`demo/out/data_sample_14932721.json`). Tests: 10 passed | Demo from recorded files only, no RF path, nothing invented |
| P2-48 | **Demo UI polish for a 1920x1080 projector** (`demo/static/index.html`, `demo/model.py`, `demo/server.py`, `tests/test_demo_ui.py`; still read-only, no TX import, no data/holdout_p2 access, no new dependency). (1) Secondary lines, pills, alerts, metrics and journal at 18 px; body text and layout unchanged. (2) Link session: the spectrum panel becomes a frame strip (one square per received frame, teal accepted, red rejected with the receiver verdict, dashed orange missing counter, 'attacker' marker from the recorded source); the spectrum stays for detection results. (3) Scenario headline = the title recorded in the session (`bench.demo_link.TITLES`); explanation and expected result = the scenario lines of the `bench/link_attacks.py` docstring, read as text (not imported); absent -> hidden. (4) Banner: SIMULATION for link sessions; for detection results LIVE (bench capture) if the capture came from out/bench, RECORDING (SatNOGS sample) for data/sample (a SatNOGS recording is neither simulation nor bench, so a third label rather than a wrong one); status pills without data hidden. (5) Held-out tables moved to a 'Results' tab (26 px), numbers still copied verbatim from `eval/out/holdout_p2/report.md`. (6) Journal: rejected rows red, reason in words (receiver verdict -> text table of `bench.demo_link.WHY`), missing rows orange, auto-scroll to the first anomaly (follows the last row while replaying). (7) `?present=1` hides the controls, the TX log and technical notes; scenario buttons, Replay, arrow keys and space remain. (8) Default session at start-up: most recent session with real frames (`substitute_frames` false), here `demo/sessions/link_sim_2026-12-10T102612Z.json` (7 of 7 scenarios as expected). Visual check: headless Edge screenshot 1920x1080, clean scenario, presentation mode. Tests: `tests/test_demo_ui.py` 15 passed | Readable on a projector without changing any number or adding any value |
| P2-49 | **Demo UI: 3 projector corrections** (`demo/static/index.html` only; `tests/test_demo_ui.py`). (1) Frame tiles: 76 px wide, height grows with the content (min 64 px); number, receiver verdict and source ('attacker') are lines in the tile, no overlay, so nothing is clipped. (2) Scenario buttons: letter + short English name (clean pass, earlier pass replay, in-pass replay, forged frame, frames dropped, strict rule drop, key guess); each name is shown only if all its keywords occur in the title recorded in the session (`bench.demo_link.TITLES`), else the letter alone; the page imports nothing from bench (test checks the keywords against the titles). Wording 'forged frame' kept from the title rather than 'modified frame'. (3) `?present=1`: page = viewport height, no page scroll; header, scenario bar, explanation, verdict, frame strip + alerts, then journal + metrics in the remaining height (grid row minmax(0, 1fr)); the journal scrolls in its own frame with a sticky header, alerts list capped at 190 px. Added `?scen=<attack>` to open one scenario (used for the screenshot). Check: headless Edge 1920x1080, `?present=1&scen=a`, session `link_sim_2026-12-10T102612Z.json`: all panels visible, no page scroll. Tests: 18 passed | Projector readability; no value or source changed |
| P2-50 | **Security overhead measured on both Raspberry Pi 4** (`docs/BENCH_LOG.md`, entry 2026-12-10; operator-run, no RF). 256-byte frame, 5000 frames after 200 warm-up, median / p95: seal 22.7 / 28.2 us (pia), 22.85 / 28.63 us (pib); verify 26.31 / 26.78 and 26.33 / 26.80 us; full reception 33.41 / 34.15 and 32.96 / 33.56 us; HKDF 69.6 and 70.4 us; ru_maxrss 96984 and 97104 kB (numpy included); +102 bytes = +36.6 % airtime; seal + verify (medians) = 0.0154 % (pia) and 0.0155 % (pib) of one frame's airtime. tracemalloc removed from the timed loops (it inflated seal / verify 2-3x); script `bench/overhead_pf.py`, copied unchanged from `out/bench/overhead_pf.py`; results (git-ignored) `out/bench/overhead_pf_medayouba.json` (pia), `out/bench/overhead_pf_medayoubb.json` (pib), `out/bench/envelope_bench_medayouba.json`, `out/bench/envelope_bench_medayoubb.json`. pib: python3-scipy installed with apt; /usr/bin/time absent | The envelope's cost on the embedded station is negligible against the airtime; the real cost is the +36.6 % airtime from the 102 extra bytes |
| P2-51 | **Signed link over the network, no radio (pib -> PC relay -> pia), 2026-12-10** (`docs/BENCH_LOG.md` Sessions). 5 relay scenarios, all as expected: none 16/16 accepted (epoch 0); replay 3 rejected as replay (epoch 1); modify 1 bad_tag, 16 accepted (epoch 2); drop 14 accepted, 2 missing (epoch 3); oldpass 16 rollback (live epoch 4, replayed epoch 3). Dedicated key `keys/private/link_bench.key` (copied pib -> pia by the operator). **Code**: `bench/link_net.py` (subcommands send / relay / recv, same logic as the inline procedure; --pia-ip, --pc-ip, --port-pc, --port-pia, --key, refuses a key that is not 32 bytes; `send --create-key`; relay log names now carry milliseconds; pia_rx.jsonl also gets one pass_summary line per pass), `tests/test_link_net.py` (127.0.0.1 only, 5 scenarios + oldpass logs, key checks, no Pluto import). **Demo**: `demo/record_link_net.py` converts pia_rx.jsonl + pc_relay_*.jsonl (+ pia_rx.log summaries for the inline format) into one session, one scenario per pass; passes paired in order and checked (forwarded = received, same counters, summary recomputed = pia's), any mismatch stops the conversion; banner NETWORK LINK (no radio); titles / explanations from the `bench/link_net.py` docstring (the simulation titles say 'jammed', which the relay did not do); `?session=<file>` opens a session; the default stays the latest simulation session. Session `demo/sessions/link_net_2026-12-10T154843Z.json`. Tests: test_link_net 9, test_demo_ui 23 passed. Status chips fix (demo/server.py, demo/static/index.html): 'pia · receiver' reads reception metadata only (rx_*.sigmf-meta, never tx_* or other files; it showed out/bench/tx_wav.sigmf-meta before); in NETWORK LINK mode neither radio chip ('pib · emitter', 'pia · receiver') is shown; tests in test_demo_ui. Hotspot rehearsal 2026-12-10 (BENCH_LOG): clean pass through a phone's Wi-Fi hotspot with bench/link_net.py, verified on pia_rx.jsonl: 16 envelopes, 16 accepted, 0 missing, 0 rejected, epoch 5, counters 0-15; relay forwarded 16 (PC log); logs `out/bench_link_hotspot/` (git-ignored, no pib log: send writes none there); procedure `docs/DEMO_DAY_NETWORK.md`. Limit: trust layer only, no radio | Network demo of the trust layer for the pitch, distinct from simulation and from radio |
| P2-52 | **Deep interference detector SRNet, experimental** (`dl/`, `requirements-dl.txt`, `tests/test_dl.py`; user request 2026-12-10; no locked file touched, v2 stays the default). Small fully convolutional net on three self-referenced views of each recording's spectrogram, trained on synthetic interference over clean / benign audio, evaluated by 5 station-grouped folds on train + calib against the v2 gradient boosting retrained in the same folds. Gate written before any score: `docs/GATES_PHASE2_DL.md` (unsigned: signing key not on this machine). No result yet: the training audio is still being downloaded (SatNOGS unreachable on 2026-12-10). Deep learning not applied to replay / sequence: dev frame AUC of the rules is already 0.999 and four learned frame classifiers did not beat them (exploratory, not committed) | The measured weak point is interference (dev: segment interference 39 % found) |
| P2-53 | **Adversarial review, 2026-12-10** (`docs/ADVERSARIAL_ANALYSIS.md`, probe `scripts/redteam_probe.py`; offline, frames and trust layer only; no locked file touched, no held-out raw read). Reproduced: signed link accepts a never-delivered pass replayed later, does not see truncation, and one unsigned packet crashes the receiver; on raw folders, empty or renamed input, edited metadata (start or id), a 45 s delayed replay and forged frames in counter gaps all give accept. Findings reported only, nothing fixed yet | The adaptive adversary (W12) was untested |
| P2-54 | **Security hardening, 2026-12-10** (`docs/SECURITY.md`, `docs/SECURITY_CHANGES.md`; user request). No locked file edited. Signed link: freshness window (`stale`), end-of-pass marker with optional Ed25519 source signature (`trust/pass_end.py`), replay-state protection, owner-only key files, junk-packet crash fixed; protections on by default in the `link_net` commands. Unsigned recordings: new entry point `detect/run_secure.py` + input checks `detect/guard.py` around the locked detectors (can only raise a verdict); three advisories flag only with `--strict`, gate `docs/GATES_PHASE2_SEC.md` written before any run, false alarms NOT yet measured. Demo server refuses cross-site POST. Still open: interference blind spots, false-alarm rate, adaptive adversary (W12), hashed dependencies. Tests: 50 new passed; suite 289 passed, no new failure (14 failures and 13 import errors pre-existing: no soundfile / data tables on this machine) | Findings of P2-53; the locked results must stay valid |
| P2-55 | **SRNet dev result** (`eval/out/dl_dev/report.md`, run 2026-12-10, 5 station folds). First report: gate FAILED on (a) only (worst station 4434, 12.4 %). Cause: `dl/prep.py` had not applied the Phase 1 audio QC, so 3 rejected observations (14971294, 15081287, 15299816; strong Doppler-swept lines in the 'clean' audio) were evaluated. POST HOC correction, same models and scores (`report_qc_filtered.md`, 765 recordings, 22 stations): SRNet vs v2: recordings found at 5 % recording FA 0.450 vs 0.280, windows at 1 % FPR 0.864 vs 0.406, worst-station window FA 0.012 vs 0.019: gate passes. Ablation (plain spectrogram, no self-referenced views) finds more recordings (0.783) but fails (a) (6.8 %, station 5155): the self-referenced views did NOT improve detection, they lowered worst-station false alarms. Filter fixed in `dl/prep.py`, test added; models not retrained. Not independent, nothing locked, v2 stays the default | Report the failed first run and the correction side by side; an independent test on new observations is still required |
| P2-56 | **Interference v4 candidate (GBM + narrowband features + adversarial mining) FAILS its gate** (`eval/out/gbm_plus/report.md`, 765 QC-passed recordings, 22 stations; `docs/GATES_PHASE2_GBM.md`). v2 / features / v4: recordings found at 5 % recording FA 0.396 / 0.257 / 0.309; windows at 1 % FPR 0.420 / 0.357 / 0.397; window AUC 0.812 / 0.914 / 0.907; worst-station FA 0.019 all. Evasions v2 vs v4: intermittent 0.15 / 0.08, drift 0.48 / 0.28, strongest 0.35 / 0.12; unseen-family mean also below v2. v4 not adopted. **Correction to the SRNet gate reading:** here v2 is also TRAINED without the 3 QC-rejected observations and scores 0.396 recordings (0.280 in `dl_dev/report_qc_filtered.md`, where only the evaluation was filtered). Against 0.396, SRNet's 0.450 does not reach the +0.10 of gate (b). SRNet itself was still trained with those files: it must be retrained before any pass / fail claim | Negative result reported; the SRNet 'pass' of the previous row is withdrawn until retrained |
| P2-57 | **Final-submission work on branch `security-hardening`, 2026-12-10** (user request; scoring sheet = official challenge PDF). No locked file, model or threshold changed, no evaluation run. (a) `bench.demo_link --sim` crashed on a fresh clone (needed `data/tables` for obs 14934136): it now falls back to the committed sample pass, expected counts unchanged. (b) The demo also shows late replay, cut pass, forged crash packet and edited log. (c) Receiver decision log chained with HMAC (`trust/provlog.py`). (d) `make detect` and README use replay v2.1. (e) Report `docs/PHASE2_REPORT.md`, pitch `docs/PITCH.md`, docs index, README front page mapped to the criteria; two statements of the earlier report draft dropped as not true of the code (isolation forest in the detector; per-station template) | A judge runs the repository first and reads it second; claims must match the code |
| P2-58 | **Interference v5 (gradient boosting + SRNet plain input, scores averaged) PASSES its dev gate** (`docs/GATES_PHASE2_V5.md` written first; `eval/out/v5/report.md`; retrained on QC-passed data only, 765 recordings, 22 stations, 5 station folds). Gradient boosting alone / SRNet alone / v5: recordings found at 5 % recording FA 0.373 / 0.823 / 0.781; windows at 1 % FPR 0.409 / 0.878 / 0.837; worst-station window FA 0.019 / 0.024 / 0.019 (SRNet alone would fail (a)); mean of 4 evasion families 0.229 / 0.487 / 0.446 (intermittent stays weak: 0.13 / 0.13 / 0.12). **NOT independent**: combination and plain input chosen after seeing dev results. Code: `detect/interference_v5.py`, `detect/run_v5.py` (falls back to v2 without PyTorch), `dl/ensemble.py`, `models/interference_v5/` (unsigned). `detect/run.py` and v2 unchanged. Smoke on sample 14932721 (a training recording): added 6 kHz tone at 15 dB missed by v2, flagged by v5 at 5983 Hz; v5 also FLAGS the clean sample on a real faint line near 4.25 kHz that is in the recording | Next: sign, then one run on observations never read before |
| P2-59 | **Repository clean-up and documentation, 2026-12-10** (user request). Interference v5 and its experiments committed. New: `docs/ARCHITECTURE.md`, README files in `detect/`, `models/`, `eval/`, `dl/`; `scripts/export_report.py` (report to PDF); v5 added to the report, pitch and `eval/results_p2.md` as a development result. No file moved: locks record paths. v5 now reads long recordings in overlapping pieces (`detect/interference_v5.network_scores`, equal output tested). Measured on 4 cores of an i7-13650HX, one run each: current / v5: 14932721 5.2 s 597 MiB / 11.2 s 1102 MiB; 15080917 7.0 s 606 MiB / 14.1 s 1081 MiB; not measured on the Pi. Full suite with `soundfile` and PyTorch: all pass | The trained model must be findable, reproducible and honestly labelled |
| P2-60 | **Report redesigned, 2026-12-10** (user request): cover, headline figures, architecture diagram, three charts drawn from `eval/out/holdout_p2.json` and `eval/out/v5/report.json` (`scripts/report_figures.py`), spectrogram and demo UI screenshot (the recorded network session), criteria map; sections renumbered. No result changed or added | Easier to read for the jury |
| P2-61 | **Demo UI: schematic scene of the link sessions (3D, 2D fallback), 2026-12-10.** `demo/static/scene.js` + `scene-model.js`: satellite (pib), PC relay or simulated attacker, envelope check, ground station (pia), driven only by the journal rows of the loaded session (`rows` verdict / accepted / counter / epoch / missing, `sources`, `mode`): one packet per row, launched when the row appears during ▶ Replay; accepted = green packet stored in the station log; bad_tag = red packet stopped at the check, pile labelled with the verdict and its reason; replay / rollback (and other rejections, e.g. gap) = grey-red packet stopped, labelled; missing counter = empty dashed slot, no packet. Counter line recomputed from the journal rows on screen (checked equal to the stored summary of every session; a mismatch would be shown, journal kept). RF chain drawn apart in grey ('RF chain: tested separately, see Results', opens Results), never on the frame path; tag 'schematic, not to scale'. Three.js **0.170.0 vendored** (`demo/static/vendor/three.module.min.js`, from the npm tarball, integrity checked by npm, SHA-256 08fd7545…39e7, self-contained, MIT licence copied), served by `demo/server.py` from a fixed allow-list (3 paths); no CDN, works with the network off. No WebGL (or `?scene2d=1`) -> same layout on a 2D canvas; empty journal -> message. 'Hide scene' button (or `?scene=0`) restores the frame tiles. Present mode: header on one line (long chips truncated, full text as tooltip), headings / card reason / spectrum axis text 18 px. Test aids: `?autoplay=1`, `?detect=<file>`, `?audit=1` (layout checks written into a hidden element). Checked with headless Edge at 1366x768 and 1920x1080, present mode, both sessions: no page scroll, no visible text under 18 px, no overlapping labels, banner per session type, scene counter = journal rows at every replay step (14 replays), GPU geometries stable over 40 scenario switches. Tests: `tests/test_demo_scene.py` (5), test_demo_ui 26, test_link_net 9: 40 passed | Make the attacks readable on the projector without adding any value that is not in the recorded session |
| P2-62 | **Mission control: live demo-day page, 2026-12-11** (user request; new files only, `demo/server.py` unchanged as plan B). `python -m demo.mission --pia <user@host> --pib <user@host> --pia-ip <ip> --pc-ip <ip>` (stdlib server, 127.0.0.1:8766 only) drives the bench over the system ssh / scp (BatchMode, 5 s connect timeout): network signed link (pia `link_net recv` + `tail -n0 -F pia_rx.jsonl`, PC relay, pib send, then `trust.provlog` chain check) and RF chain (pia `rx_capture` -> `iq_to_satnogs`, scp, PC `detect/run.py`). Every printed line becomes a typed event (SSE + `out/mission/<utc>.jsonl`, replayable); unparsed lines kept in a raw log. **TX is operator-only**: ARM (file listed from pib's `out/bench/`, 528 kS/s, pib config read with pib's own `bench.safety.load_config`, refused unless `tx_mode software_limited` and `no_antenna true`) starts pia's capture; TRANSMIT is accepted only for that arm, once, < 120 s old, capture running, after a confirm dialog, and runs exactly (after the PID-file prefix) `python3 -m bench.tx_play --device satellite --iq out/bench/<name> --transmit --no-attenuator-ack` (no gain option, never `--i-have-30db-attenuation`). STOP (button, Esc, server exit) = SIGINT, **by PID only, to the processes this page started** (user decision 2026-12-11: a kill by name could hit another session's radio): `tx_play` on pib first (its finally resets the gain), then `rx_capture` / `iq_to_satnogs` on pia and the sender on pib, then local children. Each remote process writes `out/mission/pid/<run>-<n>-<name>.pid` on its Pi before `exec` and carries a unique `MCRUN` tag in its environment; STOP signals the PID only if it still carries the tag (no hit on a reused PID). PID unknown or Pi not answering = 'STOP NOT CONFIRMED', no signal sent; a 'STOP NOT CONFIRMED' TX state (ARM refused) if tx_play prints no 'TX stop' within 5 s, until that PID is gone. Remote python runs with PYTHONUNBUFFERED=1 (tx_play prints without flush; through ssh its stdout is a pipe). A STOP generation counter and per-action tokens stop an ARM or TRANSMIT in flight from starting anything after STOP; ARM is refused when the file is longer than the capture or tx_play still runs; STOP during a network pass sends END to pia so the next pass starts clean. Page (`demo/static/mission/`): Three.js 0.170.0 already vendored (P2-61), Earth (grid fallback; NASA textures if fetched), station pia at Tunis with shield, CubeSat pib on an illustrative 97.6 deg orbit held above the station during a pass, attacker/relay node ~770 km south (29.9 N 10.1 E, outside the shield), one pulse per real relay line, verdict on arrival (ok absorbed, rejection shattered with the reason), missing counters as grey ticks, RF listening ring / TX cone with the gain read back / analysis glow / verdict halo; panel Live / Pass (expected vs observed, 'UNEXPECTED' shown) / RF analysis / System; offline mode replays `demo/sessions`, `demo/out`, `out/mission` journals at x1 / x4 (journals without any pass or RF event are not listed; their pauses over 5 s are shortened, said on screen). Optional assets: `demo/static/mission/fetch_assets.py` (run by the operator; NASA public domain + OFL fonts only, URL and SHA-256 in `assets/SOURCES.txt`; NASA images from `assets.science.nasa.gov`, user decision: the former server `eoimages.gsfc.nasa.gov` did not answer on 2026-12-11; all downloaded; three.js add-ons (OrbitControls, bloom passes and their imports, MIT) from npm three@0.170.0 only, to `demo/static/vendor/addons/` with `SHA256SUMS.txt` and `LICENSE.txt`, after checking the registry sha512 and that the package's core file is the vendored one). It stops at the first failed URL, wrong file type or SHA-256 mismatch, with no other source tried; the NASA / font hashes are not known in advance, so the first download records them and later runs must match. Fetched by the user on 2026-12-11: 11 add-on files, 3 textures, 2 fonts and their licences, SHA-256 verified. Without them: grid Earth, system fonts, own orbit control, no bloom. `.gitattributes`: rule `demo/static/vendor/** -text` added (announced by 962ff03 but missing; the checkout had CRLF). Checked with headless Edge (offline replays; live mode against `tests/fake_ssh.py`: replay pass, ARM, TRANSMIT, Esc STOP, presenter, reduced motion). **First live network pass on the Pis (no radio), 2026-12-11 14:13 UTC, run by the user**: scenario `none`, 16 received, 16 accepted, 0 missing, log chain intact (18 lines), verification median 268 us, first envelope 13065 us (journal `out/mission/20261211T141115Z.jsonl`, git-ignored). Each ssh took about 12 s: Windows needs 11.3 s to resolve a `.local` name, so the page now resolves both once at start and reuses the addresses (`HostName` + `HostKeyAlias`, host key check kept), and STOP waits 20 s per signal instead of 10. The four attack scenarios and the RF chain are **not yet run from the page**. Tests: `tests/test_mission.py` (TX command exact, no gain flag, arm expiry / id / once / capture running, STOP order and idempotence, one action at a time, path and holdout refusals, every event kind, offline replay = recorded rows, SSE, asset script, STOP races found by the final review, STOP by PID incl. unknown PID and the PID scripts in a real shell, journals worth replaying, dropped or cut downloads, one-time name resolution), 135 passed | Run the five network scenarios and the RF path from one screen, with every value taken from a real log line and the transmit decision left to the operator |
| P2-63 | **Milestone 1 radio test file, 2026-12-11** (`bench/phy_test.py`, `tests/test_phy_test.py` 2 passed): 16 unsigned 2-FSK bursts (link_phy, 9600 bit/s, IF 132 kHz), 64-byte payloads `GLP1`|seq|~seq|56 fixed bytes, truth in JSON; amplitude 0.2 of full scale (same RMS, -14 dBFS digital, as the mode A files sent on 2026-12-09, so the RX level stays near the -54 dBFS measured then at TX -60 dB / RX 30 dB); 0.3 s gaps, 1 s idle lead and tail (2026-12-09 captures show a ~50 ms full-scale transient at TX start); 8.0 s total. `analyze` reports CRC, byte-by-byte comparison, link-band burst level, floor, CFO per burst | Known payloads and the measured level of the previous sessions; no new RF value |
| P2-64 | **Milestone 1 test file padded to 12 s, 2026-12-11** (`bench/phy_test.py`, `tests/test_phy_test.py` 3 passed): attempt 1 (7.96 s file) put only 8 of 16 bursts on air, because bench/tx_play pushes 1 s blocks and pyadi-iio refused the shorter last block, then the buffer was destroyed with ~3 s queued. New file `out/bench/tx_phy_test_12s` (sha256 544cdcf0…e837f026ab): exactly 12 s = 12 whole blocks; first 7.96 s byte-identical to attempt 1 (same 16 bursts, amplitude 0.2), then silence, so anything still queued at buffer destruction is silence. tx_play and safety.py unchanged | Fix the file, not the TX path; stay under the 15 s per emission budget |
| P2-65 | **Milestone 2 tooling: signed link over the radio path, 2026-12-11** (`bench/link_signed_tx.py`, `tests/test_link_signed_tx.py` 4 passed; `bench/link_signed.py` unchanged). `seal` on pib, `verify` on pia, key `link_bench.key` read locally, never printed. IQ shaped as in P2-63/P2-64: 1 s idle first, amplitude 0.2, exactly 12 s, at least 4 s of final silence; gaps 0.1 s. New state folder `~/gl_final/out/bench_link_radio/state` on both Pis, seeded at epoch 12 from the network link state. Rehearsal on pia, NO radio: sealed file (epoch 13) 16/16 accepted, same file again 16/16 rollback, milestone 1 capture (unsigned) 16/16 malformed. Not yet transmitted | The existing `--write-tx-iq` file has no whole-second padding (cause of the attempt 1 failure), 0.02 s of lead and amplitude 0.5 |
| P2-66 | **Milestone 2 done: signed link over the real radio path, 2026-12-11 13:15 UTC** (one emission, TX -60 dB, RX 30 dB, SMA cable, no antenna; `docs/BENCH_LOG.md`). 16/16 envelopes accepted on pia (epoch 13), 0 missing, 0 rejected, byte-identical to those sent; same capture presented again offline: 16/16 `rollback`. Burst level -54.3 dBFS, median CFO +1173.0 Hz (`out/bench/rx_signed_1.verify.json`, `.replay.json`, `.report.json`). `bench/phy_test.py analyze` now averages each burst level over its own length: the last frame is shorter (108-byte envelope against 358) and was read 4.6 dB too low; milestone 1 values unchanged | First end-to-end evidence over RF. Limits: one clean pass, no radio attack, not real time, freshness check not used |
| P2-67 | **Phase 2 report rewritten against the marking grid** (`docs/PHASE2_REPORT.{md,pdf}`, under 20 pages): audit corrections of branch `docs-corrections` merged by hand; radio link, protected network run and Dec 9 recording added, with the missing `docs/BENCH_LOG.md` entries written from the log files; new charts (SNR grid, radio capture) drawn from `eval/out/`. **Correction: 106 of the 145 held-out observations were evaluated** (Phase 1 quality rules and the 40-pass TECHSAT 1B cap); earlier texts said only 145. No model, threshold, lock or result file changed | Each criterion has its section and evidence; the number of evaluated observations must be visible |
| P2-68 | **Phase 2 report restyled as the Phase 1 report** (user request): IEEE two-column paper (Letter, Times 10 pt, Roman section numbers, plain tables, numbered references), same numbers and limits as P2-67. `scripts/export_report.py` reproduces the layout with Chromium, no LaTeX needed; new figures `docs/figures/paper_*.svg`, the previous report charts removed | One visual identity for both phases |
| P2-69 | **Report: interference v5 and the target architecture get their own Section X** (user request): network layers and training from `dl/model.py` and `dl/train_eval.py`, results from `eval/out/v5/report.json` (Table XVI), cost from P2-59, and a today / target / condition table. New figure `docs/figures/paper_v5_arch.svg`. No new computation; v5 stays labelled development-only, unsigned and not deployed | The report gave v5 two paragraphs and no architecture |
| P2-70 | **Report: live dashboard (mission control, P2-62 on branch `mission-control`) and its seven network passes of 2026-12-11** (user request, user screenshots): new Section VII-C, Fig. 5 replaced, Table X extended to 14 passes. Numbers from the page journals, summarised in `eval/out/radio_link/mission_control_2026-12-11.json`. Two passes not as expected are reported: `none` at 14:20 UTC (1 frame logged) and `modify` at 14:25 UTC (modified copy sent by the relay, never logged by pia, so no `bad_tag` evidence from that pass). Radio controls of the page: not used on hardware | A dashboard pass marked UNEXPECTED must be explained, not cropped out |
| P2-71 | **Report: detailed SRNet architecture figure** (`docs/figures/paper_srnet.svg`, new Fig. 8; user request), layers, parameters and context computed from `dl/model.py` (320 + 5 x 4 704 + 97 = 23 937); Fig. 7 keeps the overview only, the SIR chart becomes Fig. 9 | The network was shown too small to read |
| P2-72 | **README rewritten around the final report** (user request): mission control screenshot first, headline numbers, Mermaid threat model and signed-pass sequence, report figures (architecture, bench, radio, SIR, v5, SRNet), install and reproduction kept in collapsible sections. Every number is copied from `docs/PHASE2_REPORT.pdf`; none is new. A white background was added to the four hand-written diagram SVGs so they stay readable in GitHub dark mode (the PDF is unchanged: it was already white). `docs/README.md` gained a figure index; `docs/ARCHITECTURE.md` gained the figure and the mission control commands | The README predated the dashboard, the radio link and v5 |
| P2-73 | **README organised around the Phase 2 scoring grid** (user request, challenge brief): a scorecard with the seven criteria and their points, each linked to its evidence and a command; a section badge for each criterion; the required metrics and the six deliverables in one place; the tie-break items (held-out score, false-alarm rate) pointed to explicitly. New `docs/figures/readme_banner.svg` and `readme_stats.svg` (self-contained dark background, readable in both GitHub themes). The `make ui` screenshot `demo_ui_replay.png` was removed as stale. Every number is copied from `docs/PHASE2_REPORT.pdf`; weak numbers (interference 51.5 %, false alarms 19.4 %) are shown in the results card, not left out | Make the jury's checks one click away without overstating any result |
| P2-74 | **README: a dedicated architecture section and SRNet section, matched to the report** (user request): Fig. 1 with a Mermaid code view (each block named with its module), three core-component tables (signed path §III, unsigned path §IV, operation) with links to the code, the target architecture (Table XVII). SRNet / v5 moved from a collapsed block to a full section mirroring §X: Fig. 7–9, equation (3), a layer table (parameters 320 + 5 x 4 704 + 97 = 23 937, checked against `dl/model.py`), training, all of Table XVI, cost and the not-independent warning. The learned-model baselines (Table IV) were added to the detection section. Mermaid diagrams were rendered locally with Mermaid in headless Chromium: no syntax error | The README described the system by criterion but not by component, and hid the new model |
| P2-75 | **README: photo of the physical prototype** (user photo) in the prototype section, next to a table of the hardware and its role, taken from Report §VII. Stored as `docs/figures/bench_photo.jpg`, resized to 900 px and stripped of all metadata (2250x4000 px, 510 kB -> 900x1600 px, 273 kB). The roles of the two Pi and the radio gains come from Report Fig. 4; the photo itself is not used to say which Pi is which | The jury scores the end-to-end prototype; the README showed only diagrams of it |
