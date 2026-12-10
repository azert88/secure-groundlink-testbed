# Interference v5 (gradient boosting + SRNet, averaged): station-grouped cross-validation on dev

765 recordings, 22 stations. Train + calib only. NOT independent: the combination was chosen on these stations (docs/GATES_PHASE2_V5.md).

| metric | gradient boosting alone | SRNet alone | **v5 (average)** |
|---|---|---|---|
| interference recordings found at 5 % recording FA | 0.373 | 0.823 | 0.781 |
| attacked windows found at 1 % window FPR | 0.409 | 0.878 | 0.837 |
| worst-station window FA | 0.019 | 0.024 | 0.019 |
| window AUC | 0.811 | 0.972 | 0.966 |
| found, SNR -10..0 dB (n=122) | 0.80 | 0.98 | 0.99 |
| found, SNR 0..10 dB (n=122) | 0.52 | 0.97 | 0.99 |
| found, SNR 10..20 dB (n=106) | 0.30 | 0.93 | 0.93 |
| found, SNR 20..35 dB (n=175) | 0.02 | 0.54 | 0.39 |
| evasion: intermittent | 0.13 | 0.13 | 0.12 |
| evasion: drift | 0.43 | 0.50 | 0.52 |
| evasion: strongest | 0.33 | 0.72 | 0.72 |
| evasion: near_threshold | 0.02 | 0.60 | 0.43 |

Gate: {"a_worst_station_fpr_le_2pct": true, "b_recordings_plus_0.10": true, "c_windows_plus_0.10": true, "d_evasions_not_worse": true, "pass": true}
