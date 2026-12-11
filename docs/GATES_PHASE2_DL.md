# Phase 2 gate addendum: deep interference detector (SRNet)

Written 2026-12-10, BEFORE any SRNet score exists. Not signed: the signing key is not on this machine
(sign with `eval/lock.py` before any test or held-out read). Addendum to `docs/GATES_PHASE2.md`, which is not edited.

## Definition
SRNet (`dl/model.py`): a small convolutional network on three self-referenced views of the recording's own
spectrogram. Trained only on clean / benign audio of the training stations with synthetic tone / noise-band
interference (SNR -10..30 dB, no drift, no intermittent pattern: those stay unseen evasions).

## Population
Train + calib observations only. 5 folds grouped by station: every recording is scored by a model that never
saw its station. Recipes: Phase 1 `clean`, `benign`, `interference` and the dev SNR grid `data/recipes_s3dev/`.
Baseline: the v2 gradient-boosting detector (same features and hyperparameters), retrained in the same folds.
Alert rule for every model: 3 of 5 windows over threshold.

## Gate (all three)
- (a) worst-station window false-alarm rate (clean + benign), at the pooled <= 1 % threshold: **<= 2 %**.
- (b) interference recordings detected, at **5 % recording false alarms**: **>= baseline + 0.10**.
- (c) attacked windows detected at 1 % window false-positive rate: **>= baseline + 0.10**.

Reported, not gated: by SNR, whole pass vs segment, by satellite; a hand-made contrast feature (no training);
an ablation of SRNet fed the plain spectrogram instead of the self-referenced views.

## Independence
Dev numbers are not independent (the self-referenced views were suggested by a probe on dev recording 14932721).
A pass is necessary, not sufficient: the independent test is one locked run on observations never read before.
