# Architecture and code map

## Two paths, one verdict

<p align="center"><img src="figures/paper_architecture.svg" alt="System architecture: signed streams on the left, unsigned recordings on the right; shaded blocks are new in Phase 2." width="900"></p>

```text
SIGNED LINK (prevention)
  frames ─▶ seal (trust/envelope) ─▶ channel (radio or UDP) ─▶ verify (bench/link_signed)
                                                               ├─ accept / reject with a reason
                                                               └─ chained decision log (trust/provlog)

UNSIGNED RECORDING (detection)
  audio.ogg      ─▶ audio_front ─▶ features ─▶ interference_det + line_screen ─┐
  demoddata/     ─▶ frames_io   ─▶ canonical ─▶ replay_det + sequence_det     ─┼─▶ fusion ─▶ accept / flag / quarantine
  metadata.json                                                               ─┘
```

## Which command do I use?

| I want to | Command | Notes |
|---|---|---|
| see the signed link block attacks | `python -m bench.demo_link --sim` | no hardware, about 15 s |
| see an attack detected on a real recording | `python scripts/demo.py` | about 1 minute |
| present with a browser | `python -m demo.server` | read-only, http://127.0.0.1:8765/ |
| show the mission control dashboard | `python -m demo.mission --offline` | replays recorded sessions, http://127.0.0.1:8766/ |
| drive the bench live from the dashboard | [`DEMO_DAY_TEAM_GUIDE.md`](DEMO_DAY_TEAM_GUIDE.md) | needs both Raspberry Pi |
| analyse a recording | `python detect/run_p2.py --replay-version v2.1 --obs-dir <folder>` | recommended |
| analyse a recording I do not trust | `python -m detect.run_secure --obs-dir <folder> --strict` | adds input checks |
| try the deep interference candidate | `python detect/run_v5.py --obs-dir <folder>` | needs PyTorch, unsigned |
| attack a recording | `python attacks/run_attack.py standard --obs-dir <folder> --out <new folder>` | writes a separate truth file |
| run the link on two Raspberry Pi | [`DEMO_DAY_NETWORK.md`](DEMO_DAY_NETWORK.md) | |
| check models and code are unchanged | `python eval/lock.py check --name fusion` | and `--name replay_v21` |
| run the tests | `python -m pytest -q` | |

## Folders

| Folder | Holds | Details |
|---|---|---|
| `trust/` | signing: frame envelope, per-pass keys, end-of-pass marker, decision log, signed manifests | [`SECURITY.md`](SECURITY.md) |
| `detect/` | detectors, fusion, entry points | [`../detect/README.md`](../detect/README.md) |
| `models/` | trained models, thresholds, signed locks | [`../models/README.md`](../models/README.md) |
| `attacks/` | attack and benign-condition generators | |
| `eval/` | evaluation scripts and their reports (`eval/out/`) | [`../eval/README.md`](../eval/README.md) |
| `dl/` | training of the deep interference candidate | [`../dl/README.md`](../dl/README.md) |
| `data/` | dataset scripts, manifests, splits, attack recipes, two sample recordings | [`../data/DATA.md`](../data/DATA.md) |
| `bench/` | radio and network bench, TX safety guard | [`../bench/README.md`](../bench/README.md) |
| `demo/` | presentation interface (`server.py`), mission control dashboard (`mission.py`), recorded sessions | [`DEMO_DAY_TEAM_GUIDE.md`](DEMO_DAY_TEAM_GUIDE.md) |
| `scripts/` | demo, red-team probe, report export | |
| `tests/` | pytest suite | |
| `keys/public/` | the only key in git: it verifies the locks | private keys are never committed |
| `docs/` | report, pitch, security, specifications, decision log | [`README.md`](README.md) |

## Rules that shape the layout

- **Locked files never change.** A lock (`models/*/lock.json`) records the SHA-256 of models, thresholds and code, and
  is signed. That is why new behaviour lives in new files (`run_p2.py`, `run_secure.py`, `run_v5.py`) beside
  `run.py`, and why files are not moved.
- **New versions are reported next to old ones**, never in place of them. Failed versions stay, as evidence.
- **Labels are read only in `eval/`**, never in `detect/`.
