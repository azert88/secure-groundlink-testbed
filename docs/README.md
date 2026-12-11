# Documentation index

## Start here

| File | What it is |
|---|---|
| [`PHASE2_REPORT.md`](PHASE2_REPORT.md) ([PDF](PHASE2_REPORT.pdf)) | the report: threat model, architecture, processing, detection, adversarial validation, metrics, limits |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | code map: which folder does what, which command to use |
| [`PITCH.md`](PITCH.md) | 7-minute script, live demo, likely questions |
| [`DEMO_DAY_NETWORK.md`](DEMO_DAY_NETWORK.md) | running the live link on two Raspberry Pi over a phone hotspot |
| [`DEMO_DAY_TEAM_GUIDE.md`](DEMO_DAY_TEAM_GUIDE.md) | demo day step by step: laptop setup, mission control, what not to touch |

## Figures

All in [`figures/`](figures/). The diagrams are hand-written SVG. The charts are redrawn from the result files by
`scripts/report_figures.py` (`make report`).

| File | Shows | Report |
|---|---|---|
| [`paper_architecture.svg`](figures/paper_architecture.svg) | system architecture, signed and unsigned paths | Fig. 1 |
| [`paper_sir.svg`](figures/paper_sir.svg) | held-out detection against SIR | Fig. 3 |
| [`paper_bench.svg`](figures/paper_bench.svg) | hardware bench, radio and network paths | Fig. 4 |
| [`bench_photo.jpg`](figures/bench_photo.jpg) | the physical prototype: two Raspberry Pi 4, two ADALM-PLUTO, SMA cable | README |
| [`mission_control_oldpass.png`](figures/mission_control_oldpass.png) | mission control dashboard, live pass 14 | Fig. 5 |
| [`paper_radio.svg`](figures/paper_radio.svg) | 16 signed frames received over radio | Fig. 6 |
| [`paper_v5_arch.svg`](figures/paper_v5_arch.svg), [`paper_srnet.svg`](figures/paper_srnet.svg) | interference v5 and SRNet | Fig. 7, 8 |
| [`paper_v5.svg`](figures/paper_v5.svg) | v5 against gradient boosting, by SIR | Fig. 9 |
| [`readme_banner.svg`](figures/readme_banner.svg), [`readme_stats.svg`](figures/readme_stats.svg) | README banner and results card (numbers copied from the report) | README |

## Security

| File | What it is |
|---|---|
| [`SECURITY.md`](SECURITY.md) | design, how to run it, keys, what is still possible |
| [`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md) | attacks we reproduced against our own system |
| [`SECURITY_CHANGES.md`](SECURITY_CHANGES.md) | what was fixed, finding by finding, with tests |

## Method and evidence

| File | What it is |
|---|---|
| [`PROGRESS.md`](PROGRESS.md) | every decision and its reason, including failures |
| [`DATASET_SPEC.md`](DATASET_SPEC.md), [`DETECTOR_SPEC.md`](DETECTOR_SPEC.md), [`../data/DATA.md`](../data/DATA.md) | dataset and detectors |
| [`HOLDOUT_P2_SPEC.md`](HOLDOUT_P2_SPEC.md) | held-out rule, written before the data existed |
| `GATES_PHASE2*.md` | pass criteria written before each evaluation |
| [`WEAKNESSES.md`](WEAKNESSES.md) | weaknesses measured in Phase 1 |
| [`BENCH_LOG.md`](BENCH_LOG.md) | hardware sessions |
| `S1_PLAN.md`, `S3_PLAN.md`, `S4_PLAN.md`, `FINGERPRINT_PLAN.md` | plans |
| [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) | design reasons from Phase 1 |

Results tables: [`../eval/results_p2.md`](../eval/results_p2.md) (Phase 2), [`../eval/results.md`](../eval/results.md) (Phase 1).
