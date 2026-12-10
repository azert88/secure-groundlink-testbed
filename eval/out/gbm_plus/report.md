# Interference v4 candidate: station-grouped cross-validation on dev

765 recordings, 22 stations. Train + calib only; not independent.

| metric | GBM v2 (current) | + new features | + features + mining (v4) | SRNet (deep) | SRNet, plain input |
|---|---|---|---|---|---|
| window AUC | 0.812 | 0.914 | 0.907 | 0.977 | 0.974 |
| attacked windows found at 1 % window FPR | 0.420 | 0.357 | 0.397 | 0.864 | 0.874 |
| interference recordings found at 5 % recording FA | 0.396 | 0.257 | 0.309 | 0.450 | 0.783 |
| worst-station window FA | 0.019 | 0.019 | 0.019 | 0.012 | 0.068 |
| found, SNR (dB) -10..0 (n=122) | 0.80 | 0.58 | 0.65 | 0.55 | 0.99 |
| found, SNR (dB) 0..10 (n=122) | 0.58 | 0.30 | 0.40 | 0.63 | 0.97 |
| found, SNR (dB) 10..20 (n=106) | 0.32 | 0.19 | 0.26 | 0.46 | 0.85 |
| found, SNR (dB) 20..35 (n=175) | 0.03 | 0.04 | 0.03 | 0.25 | 0.47 |
| found, duration segment (n=299) | 0.31 | 0.13 | 0.19 | 0.40 | 0.68 |
| found, duration whole pass (n=226) | 0.50 | 0.43 | 0.46 | 0.52 | 0.92 |

Evasions (new recordings, found at 5 % recording FA):

| evasion | GBM v2 | + new features | v4 (evasion seen in mining) | v4 (evasion NOT mined) |
|---|---|---|---|---|
| intermittent | 0.15 | 0.07 | 0.08 | 0.07 |
| drift | 0.48 | 0.13 | 0.28 | 0.23 |
| strongest | 0.35 | 0.07 | 0.12 | 0.10 |
| near_threshold | 0.02 | 0.02 | never mined | 0.02 |

Gate: {"a_worst_station_fpr_le_2pct": true, "b_recordings_plus_0.10": false, "c_windows_plus_0.10": false, "d_unseen_evasion_not_worse": false, "pass": false}
