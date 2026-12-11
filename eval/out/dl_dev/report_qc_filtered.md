# Deep interference detector: station-grouped cross-validation on dev

765 recordings, 22 stations, 5 folds, 2000 steps. Train + calib only; not independent (see docs/GATES_PHASE2_DL.md).

| metric | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|
| window AUC | 0.795 | 0.530 | 0.977 | 0.974 |
| attacked windows found at 1 % window FPR | 0.406 | 0.043 | 0.864 | 0.874 |
| interference recordings found at 5 % recording FA | 0.280 | 0.206 | 0.450 | 0.783 |
| worst-station window FA | 0.019 | 0.019 | 0.012 | 0.068 |

Recordings found at 5 % recording FA, by SNR (dB):

| SNR (dB) | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| -10..0 | 122 | 0.66 | 0.44 | 0.55 | 0.99 |
| 0..10 | 122 | 0.34 | 0.22 | 0.63 | 0.97 |
| 10..20 | 106 | 0.18 | 0.11 | 0.46 | 0.85 |
| 20..35 | 175 | 0.03 | 0.09 | 0.25 | 0.47 |

Recordings found at 5 % recording FA, by duration:

| duration | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| segment | 299 | 0.16 | 0.34 | 0.40 | 0.68 |
| whole pass | 226 | 0.44 | 0.02 | 0.52 | 0.92 |

Recordings found at 5 % recording FA, by satellite:

| satellite | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| 25397 | 298 | 0.36 | 0.24 | 0.38 | 0.78 |
| 39444 | 227 | 0.18 | 0.15 | 0.54 | 0.79 |

Gate: {"a_worst_station_fpr_le_2pct": true, "b_recordings_plus_0.10": true, "c_windows_plus_0.10": true, "pass": true}

POST HOC correction: 3 recordings of 3 observations that fail the Phase 1 audio QC (14971294, 15081287, 15299816) removed from the evaluation; the models are unchanged (those files were still among the training backgrounds). Ablation, not the gated candidate: {"a_worst_station_fpr_le_2pct": false, "b_recordings_plus_0.10": true, "c_windows_plus_0.10": true, "pass": false}
