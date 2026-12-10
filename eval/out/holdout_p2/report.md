# Phase 2 held-out evaluation

Run 2c6796bdb393+e9c3045e110e+3f0b1e0b54bb (first run), started 2026-12-09T23:07:29Z, status **complete**. Rates: k/n [Wilson 95 %]; JSON also has per-observation means with bootstrap CIs over observations.

## 1. False alarms (clean + benign recordings not accepted)

| scope | v1 | v2.1 |
|---|---|---|
| all held-out | 73/376 = 0.194 [0.157, 0.237] | 73/376 = 0.194 [0.157, 0.237] |
| clean | 22/106 = 0.207 [0.141, 0.294] | 22/106 = 0.207 [0.141, 0.294] |
| benign | 51/270 = 0.189 [0.147, 0.240] | 51/270 = 0.189 [0.147, 0.240] |
| stations seen in Phase 1 | 17/170 = 0.100 [0.063, 0.154] | 17/170 = 0.100 [0.063, 0.154] |
| new stations | 56/206 = 0.272 [0.216, 0.336] | 56/206 = 0.272 [0.216, 0.336] |
| frames named replay (frame level) | 16/9708 = 0.002 [0.001, 0.003] | 16/9708 = 0.002 [0.001, 0.003] |

Per station:

| station | seen | v1 | v2.1 |
|---|---|---|---|
| 91 | no | 4/4 = 1.000 [0.510, 1.000] | 4/4 = 1.000 [0.510, 1.000] |
| 431 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 754 | yes | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 1466 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 1664 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 1710 | no | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 2029 | no | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 2107 | yes | 4/24 = 0.167 [0.067, 0.358] | 4/24 = 0.167 [0.067, 0.358] |
| 2173 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 2192 | no | 4/20 = 0.200 [0.081, 0.416] | 4/20 = 0.200 [0.081, 0.416] |
| 2202 | no | 8/40 = 0.200 [0.105, 0.348] | 8/40 = 0.200 [0.105, 0.348] |
| 2968 | yes | 0/12 = 0.000 [0.000, 0.242] | 0/12 = 0.000 [0.000, 0.242] |
| 2987 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 3702 | no | 15/25 = 0.600 [0.407, 0.766] | 15/25 = 0.600 [0.407, 0.766] |
| 3855 | yes | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 4073 | yes | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 4188 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 4272 | yes | 8/40 = 0.200 [0.105, 0.348] | 8/40 = 0.200 [0.105, 0.348] |
| 4349 | no | 4/8 = 0.500 [0.215, 0.785] | 4/8 = 0.500 [0.215, 0.785] |
| 4434 | yes | 1/10 = 0.100 [0.018, 0.404] | 1/10 = 0.100 [0.018, 0.404] |
| 4451 | yes | 4/8 = 0.500 [0.215, 0.785] | 4/8 = 0.500 [0.215, 0.785] |
| 4460 | yes | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 4595 | no | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 4702 | no | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 4720 | no | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 4738 | yes | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 4768 | no | 1/17 = 0.059 [0.011, 0.270] | 1/17 = 0.059 [0.011, 0.270] |
| 4806 | yes | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 5130 | no | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 5263 | no | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 5293 | no | 0/8 = 0.000 [0.000, 0.324] | 0/8 = 0.000 [0.000, 0.324] |
| 5296 | no | 20/28 = 0.714 [0.529, 0.848] | 20/28 = 0.714 [0.529, 0.848] |
| 5307 | no | 0/4 = 0.000 [0.000, 0.490] | 0/4 = 0.000 [0.000, 0.490] |
| 5350 | no | 0/12 = 0.000 [0.000, 0.242] | 0/12 = 0.000 [0.000, 0.242] |

## 2. Detection, known attack families

| family | metric | v1 | v2.1 | status |
|---|---|---|---|---|
| interference | interference_detected | 139/270 = 0.515 [0.455, 0.574] | 139/270 = 0.515 [0.455, 0.574] | result |
| interference | alarm | 171/270 = 0.633 [0.574, 0.689] | 171/270 = 0.633 [0.574, 0.689] | result |
| interference_snrgrid | interference_detected | 195/450 = 0.433 [0.388, 0.479] | 195/450 = 0.433 [0.388, 0.479] | result |
| interference_snrgrid | alarm | 248/450 = 0.551 [0.505, 0.596] | 248/450 = 0.551 [0.505, 0.596] | result |
| near_copy_exact_control | replay_detected | 430/466 = 0.923 [0.895, 0.944] | 430/466 = 0.923 [0.895, 0.944] | result |
| near_copy_exact_control | alarm | 465/466 = 0.998 [0.988, 1.000] | 465/466 = 0.998 [0.988, 1.000] | result |
| replay_intra_pass | replay_detected | 95/97 = 0.979 [0.928, 0.994] | 95/97 = 0.979 [0.928, 0.994] | result |
| replay_intra_pass | alarm | 97/97 = 1.000 [0.962, 1.000] | 97/97 = 1.000 [0.962, 1.000] | result |
| sequence | sequence_detected | 94/120 = 0.783 [0.702, 0.848] | 94/120 = 0.783 [0.702, 0.848] | result |
| sequence | sequence_named_correctly | 86/120 = 0.717 [0.630, 0.790] | 59/120 = 0.492 [0.404, 0.580] | result |
| sequence | alarm | 100/120 = 0.833 [0.756, 0.889] | 100/120 = 0.833 [0.756, 0.889] | result |
| standard_combo | replay_detected | 178/183 = 0.973 [0.938, 0.988] | 178/183 = 0.973 [0.938, 0.988] | result |
| standard_combo | sequence_detected | 142/183 = 0.776 [0.710, 0.830] | 144/183 = 0.787 [0.722, 0.840] | result |
| standard_combo | interference_detected | 70/183 = 0.383 [0.315, 0.455] | 70/183 = 0.383 [0.315, 0.455] | result |
| standard_combo | all_three_detected | 57/183 = 0.311 [0.249, 0.382] | 58/183 = 0.317 [0.254, 0.388] | result |
| standard_combo | alarm | 183/183 = 1.000 [0.979, 1.000] | 183/183 = 1.000 [0.979, 1.000] | result |

## 3. Detection, unknown attack families (evasions, near-copy)

| family | metric | v1 | v2.1 | status |
|---|---|---|---|---|
| evasion_cross_pass | replay_detected | 1/25 = 0.040 [0.007, 0.195] | 1/25 = 0.040 [0.007, 0.195] | result |
| evasion_cross_pass | alarm | 24/25 = 0.960 [0.805, 0.993] | 24/25 = 0.960 [0.805, 0.993] | result |
| evasion_drift | interference_detected | 13/41 = 0.317 [0.196, 0.470] | 13/41 = 0.317 [0.196, 0.470] | result |
| evasion_drift | alarm | 17/41 = 0.415 [0.278, 0.566] | 17/41 = 0.415 [0.278, 0.566] | result |
| evasion_intermittent | interference_detected | 16/46 = 0.348 [0.227, 0.492] | 16/46 = 0.348 [0.227, 0.492] | result |
| evasion_intermittent | alarm | 23/46 = 0.500 [0.361, 0.639] | 23/46 = 0.500 [0.361, 0.639] | result |
| evasion_near_threshold | interference_detected | 0/33 = 0.000 [0.000, 0.104] | 0/33 = 0.000 [0.000, 0.104] | result |
| evasion_near_threshold | alarm | 7/33 = 0.212 [0.107, 0.378] | 7/33 = 0.212 [0.107, 0.378] | result |
| evasion_strongest | interference_detected | 16/42 = 0.381 [0.250, 0.532] | 16/42 = 0.381 [0.250, 0.532] | result |
| evasion_strongest | alarm | 21/42 = 0.500 [0.355, 0.645] | 21/42 = 0.500 [0.355, 0.645] | result |
| near_copy | replay_detected | 134/466 = 0.288 [0.248, 0.330] | 430/466 = 0.923 [0.895, 0.944] | result |
| near_copy | alarm | 434/466 = 0.931 [0.905, 0.951] | 465/466 = 0.998 [0.988, 1.000] | result |

## 4. Data, completeness, exclusions

- Completeness: {"T0_false_alarms": {"expected_recordings": 376, "done_recordings": 376, "complete": true}, "T2_frame_attacks": {"expected_recordings": 1174, "done_recordings": 1174, "complete": true}, "T1_standard_scenario": {"expected_recordings": 183, "done_recordings": 183, "complete": true}, "T3_interference": {"expected_recordings": 432, "done_recordings": 432, "complete": true}, "T4_snr_grid": {"expected_recordings": 450, "done_recordings": 450, "complete": true}}
- Errors: 0 []
- Held-out ids: {"25397": {"bench_pool": 28, "holdout": 78, "holdout_download_failed": 0, "holdout_kept": 78, "planned": 106}, "39444": {"bench_pool": 24, "holdout": 67, "holdout_download_failed": 0, "holdout_kept": 67, "planned": 91}}
- Evaluated: {"25397": {"n_audio": 40, "n_frames": 3, "n_obs": 40, "stations": 25, "stations_new": [91, 1710, 2029, 4349, 4595, 4702, 4720, 4768, 5130, 5263, 5293, 5307], "stations_seen_phase1": [431, 754, 1466, 1664, 2173, 2968, 2987, 3855, 4073, 4188, 4451, 4460, 4738]}, "39444": {"n_audio": 50, "n_frames": 57, "n_obs": 66, "stations": 11, "stations_new": [2192, 2202, 3702, 4768, 5296, 5350], "stations_seen_phase1": [1664, 2107, 4272, 4434, 4806]}}
- Excluded versions: {"replay v2": "no deployable threshold: its dev evaluation used a per-fold tau and E2 distance (P2-12), models/replay_v2/threshold.json never existed; choosing one now would be a new threshold, not allowed after the gate (user decision pending before freeze-run)", "interference v3": "failed its signed dev gate (P2-22); no lock; needs enrollment passes = other November passes (new downloads), not added (user decision 2026-12-09)", "interference v3.1": "failed its signed dev gate (P2-26); no lock; same enrollment issue as v3", "jam_v1": "bench IQ detector (mode B, zone power on the Pluto IQ); a SatNOGS audio recording has no IQ input", "sequence v2": "failed its Phase 1 gate (decision 100); v1 is the official sequence detector"}
- Frame source: SatNOGS station demoddata (Phase 1); gr-satellites not called; gr-satellites: {"available": true, "output": "gr_satellites v5.9.0\n\nCopyright 2016-2025 Daniel Estevez\n\nLicense GPL-3.0-or-later: GNU GPL version 3 or later\n<https://gnu.org/licenses/gpl.html>.\nThis is free software: you are free to change and redistribute it.\nThere is NO WARRANTY, to the extent permitted by law.", "returncode": 0}
