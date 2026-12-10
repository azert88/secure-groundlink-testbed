# Evaluation

Results: [`results_p2.md`](results_p2.md) (Phase 2, hand-maintained), [`results.md`](results.md) (Phase 1, built by
`results.py`). Reports are in `out/<name>/`. Labels are read only here.

**Do not re-run a test or held-out evaluation.** Each ran once, under a signed lock; a second run is post hoc.

## Scripts

| Script | Evaluates | Data | Report |
|---|---|---|---|
| `run_holdout_p2.py` | **final held-out test** | held-out (once) | `out/holdout_p2/` |
| `run_standard_test.py` | standard scenario, Phase 1 | test (once) | `out/standard_test/` |
| `replay_eval.py`, `sequence_eval.py`, `interference_eval.py` | each Phase 1 detector | train, calib, test | `out/replay/`, `out/sequence/`, `out/interference/` |
| `interference_v2.py`, `sequence_v2.py` | second versions | dev (interference v2 also test) | `out/interference_v2/`, `out/sequence_v2/` |
| `fusion_eval.py`, `fusion_dev.py` | fusion rules | dev | `out/fusion/` |
| `evasion_near_copy.py` | replay with one byte changed | test (once) | `out/evasion_near_copy/` |
| `s1_dev_eval.py`, `s1_dev_diag.py`, `s1_natural_rates.py` | replay v2 and v2.1 | dev | `../out/` (local) |
| `s3_dev_eval.py`, `s3_enroll_fetch.py` | interference v3 | dev | `../out/s3_dev*/` |
| `s4_dev_eval.py`, `s4_satnogs_fa.py` | wideband jamming | simulation, dev | `../out/` (local) |
| `gbm_plus_eval.py` | interference v4 candidate | dev | `out/gbm_plus/` |
| `../dl/train_eval.py`, `../dl/ensemble.py` | SRNet, v5 candidate | dev | `out/dl_dev/`, `out/v5/` |
| `sec_advisory_fa.py` | false alarms of the secure runner's optional warnings | dev | **not run yet** |
| `w16_noise_check.py` | sensitivity of the band edge to noise | sample | |

## Shared

`lock.py` (freeze and check signed locks), `metrics.py`, `holdout_p2.yaml` (held-out configuration).
