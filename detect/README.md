# Detectors

## Entry points

| File | What it runs | Status |
|---|---|---|
| `run_p2.py --replay-version v2.1` | replay v2.1, sequence v1, interference v2, line screen, fusion | **recommended** (locked: `replay_v21`) |
| `run.py` | the same with replay v1 | frozen Phase 1 pipeline (locked: `fusion`) |
| `run_secure.py` | `run_p2` v2.1 behind a trust check and input checks; can only raise a verdict | for untrusted input |
| `run_v5.py` | `run.py` with interference v5; falls back to v2 without PyTorch | candidate, unsigned |
| `run_p2_s3.py` | interference version switch | experiment, not adopted |

## Modules

| Role | Files |
|---|---|
| Read audio | `audio_front.py`, `features.py` |
| Read frames | `frames_io.py`, `canonical.py`, `counters.py` |
| Replay | `replay_det.py` (v1), `replay_det_v2.py` + `frame_store_v2.py` (v2, v2.1), `hash_store.py` |
| Sequence | `sequence_det.py` (v1); `sequence_v2.py` failed its gate |
| Interference | `interference_det.py` (v2, deployed), `line_screen.py`; `interference_v5.py` (candidate); `interference_v3.py`, `interference_v31.py`, `contrast_features.py` (v4) failed their gates |
| Wideband jamming | `jam_v1.py`: bench only, failed one of its two gates |
| Combine | `fusion.py`, `naming.py` |
| Input checks | `guard.py` |

Which models each uses and what each version scored: [`../models/README.md`](../models/README.md),
[`../eval/results_p2.md`](../eval/results_p2.md).
