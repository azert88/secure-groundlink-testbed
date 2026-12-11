# Models, thresholds and locks

A **lock** is a signed list of file hashes. `python eval/lock.py check --name <folder>` verifies it.

## In use

| Folder | What | Lock verifies |
|---|---|---|
| `fusion/` | fusion rules; this lock covers the whole default pipeline, including the models below | yes |
| `interference_v2/` | gradient boosting on audio windows (default interference detector) | covered by `fusion` and `replay_v21`; its own older lock does not (see below) |
| `replay/` | replay v1: frame archive, parameters, threshold | yes |
| `sequence/` | sequence v1 | yes |
| `replay_v21/` | replay v2.1, **recommended**, tested on the held-out set | yes |

## Candidate

| Folder | What | State |
|---|---|---|
| `interference_v5/` | gradient boosting + SRNet, scores averaged (`gbm.pkl`, `srnet.pt`, `params.json`) | passed its development gate; **not independent, not signed, not the default** ([`../dl/README.md`](../dl/README.md)) |

## Not adopted (kept as evidence)

| Folder | What | Why |
|---|---|---|
| `replay_v2/` | replay v2 | failed its gate (P2-12) |
| `interference_v3/`, `interference_v31/` | per-station templates | failed their gates (P2-22, P2-26) |
| `jam_v1/` | wideband jamming on radio samples | failed gate (a), passed gate (b) (P2-35, P2-36) |
| `interference/` | interference v1 | superseded by v2 |
| `fusion_v1_superseded/` | first fusion | superseded |

## Locks of documents and test runs

| Folder | Signs |
|---|---|
| `gates_p2*/` | pass criteria and plans, written before the evaluations they judge |
| `holdout_p2_spec/` | the held-out rule |
| `holdout_p2_run/`, `holdout_p2_recipes/` | scripts, data manifest and attack recipes of the held-out run |

## Locks that do not verify on a fresh Linux checkout

- `interference`, `interference_v2`, `fusion_v1_superseded`: they list an older `detect/run.py` (and, for the last,
  older fusion files). The current files are covered by `fusion` and `replay_v21`.
- `holdout_p2_run`, `holdout_p2_recipes`: the listed files were hashed on Windows with CRLF line endings, and some of
  them are not stored in git.

`interference_dl/` (first SRNet weights, superseded) is git-ignored.
