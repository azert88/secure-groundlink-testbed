# Phase 2 gate addendum: interference v4 candidate (gradient boosting + narrowband features + adversarial mining)

Written 2026-12-10, BEFORE any v4 score exists. Not signed: the signing key is not on this machine (sign with
`eval/lock.py` before any test or held-out read). Addendum to `docs/GATES_PHASE2.md`, which is not edited.

## Definition
v4 = the v2 gradient boosting (same hyperparameters) plus the self-referenced narrowband features of
`detect/contrast_features.py`, then 2 rounds of adversarial hard-example mining: from a pool of evasive attacks
on the TRAINING stations (intermittent, drift, on the strongest signal; SNR -10..20 dB), add the third the current
model scores lowest, refit.

## Population and baseline
As `docs/GATES_PHASE2_DL.md`: train + calib, 5 station-grouped folds, same recordings, same metrics, v2 retrained
in the same folds. Evasion evaluation: one new recording per observation and family (intermittent, drift,
strongest, near-threshold 20..30 dB), different seeds from the mining pool.

## Gate (all four)
- (a) worst-station window false-alarm rate (clean + benign) at the pooled <= 1 % threshold: **<= 2 %**.
- (b) interference recordings detected at 5 % recording false alarms: **>= v2 + 0.10**.
- (c) attacked windows detected at 1 % window false-positive rate: **>= v2 + 0.10**.
- (d) UNSEEN evasion (each of intermittent / drift / strongest scored by a v4 mined WITHOUT that family), mean
  detection at 5 % recording false alarms: **>= v2's mean on the same recordings**.

Reported, not gated: v4 without mining (the new features alone), each evasion family, near-threshold (never mined).
If mining adds less than 0.02 on (b) and on the unseen mean, the simpler model without mining is preferred.

## Independence
Dev numbers are not independent (the features were suggested by a probe on dev recording 14932721). A pass is
necessary, not sufficient: the independent test is one locked run on observations never read before.
