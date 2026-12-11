# Phase 2 gate addendum: interference v5 (gradient boosting + SRNet, averaged)

Written 2026-12-10, BEFORE the retrained models of v5 produced any score. Not signed: the signing key is not on this
machine (sign with `eval/lock.py` before any test or held-out read). Addendum to `docs/GATES_PHASE2.md`, not edited.

## Definition
v5 = mean of two window scores, each rescaled so that 0 is the median and 1 the 99th percentile of its own
out-of-fold scores on clean and benign windows:
  1. the v2 gradient boosting (same features and hyperparameters), and
  2. SRNet fed the plain spectrogram (`dl/model.py`, 2000 steps).
Alert: 3 of 5 windows over the threshold. Flag threshold at 5 %, quarantine threshold at 1 % of clean / benign
recordings (out-of-fold).

## Population and baseline
Train + calib observations that pass the Phase 1 audio QC, 5 station-grouped folds. Baseline: the gradient
boosting alone, trained in the same folds on the same data.

## Gate (all four)
- (a) worst-station window false-alarm rate at the pooled <= 1 % threshold: **<= 2 %**.
- (b) interference recordings detected at 5 % recording false alarms: **>= baseline + 0.10**.
- (c) attacked windows detected at 1 % window false-positive rate: **>= baseline + 0.10**.
- (d) mean detection over the four evasion families (intermittent, drift, strongest, near-threshold; none of the
  first, second or fourth is in SRNet's training attacks) at 5 % recording false alarms: **>= baseline**.

## Independence: NOT independent
The averaging rule was chosen on 2026-12-10 after comparing nine combinations on these same dev stations, and the
plain-input SRNet was picked after it had been run as an ablation. A dev pass is expected and proves little. The
only valid claim comes from one locked run on observations never read before.
