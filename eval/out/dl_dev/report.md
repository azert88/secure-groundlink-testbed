# Deep interference detector: station-grouped cross-validation on dev

768 recordings, 23 stations, 5 folds, 2000 steps. Train + calib only; not independent (see docs/GATES_PHASE2_DL.md).

| metric | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|
| window AUC | 0.793 | 0.525 | 0.975 | 0.973 |
| attacked windows found at 1 % window FPR | 0.405 | 0.042 | 0.825 | 0.856 |
| interference recordings found at 5 % recording FA | 0.280 | 0.206 | 0.429 | 0.779 |
| worst-station window FA | 0.026 | 0.050 | 0.124 | 0.186 |

Recordings found at 5 % recording FA, by SNR (dB):

| SNR (dB) | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| -10..0 | 122 | 0.66 | 0.44 | 0.52 | 0.99 |
| 0..10 | 122 | 0.34 | 0.22 | 0.60 | 0.97 |
| 10..20 | 106 | 0.18 | 0.11 | 0.43 | 0.83 |
| 20..35 | 175 | 0.03 | 0.09 | 0.25 | 0.47 |

Recordings found at 5 % recording FA, by duration:

| duration | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| segment | 299 | 0.16 | 0.34 | 0.38 | 0.68 |
| whole pass | 226 | 0.44 | 0.02 | 0.49 | 0.92 |

Recordings found at 5 % recording FA, by satellite:

| satellite | n | GBM v2 (current) | contrast feature (no training) | **SRNet** | SRNet on plain spectrogram (ablation) |
|---|---|---|---|---|---|
| 25397 | 298 | 0.36 | 0.24 | 0.36 | 0.78 |
| 39444 | 227 | 0.18 | 0.15 | 0.52 | 0.78 |

Gate: {"a_worst_station_fpr_le_2pct": false, "b_recordings_plus_0.10": true, "c_windows_plus_0.10": true, "pass": false}
