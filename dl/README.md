# Deep interference detector (candidate v5)

**In one line:** a small neural network on the spectrogram, averaged with the deployed gradient boosting, finds about
twice as many interference recordings on development data. It is not yet proven on new data.

## Result

Station-grouped cross-validation, development data only (765 recordings, 22 stations).
Source: [`../eval/out/v5/report.md`](../eval/out/v5/report.md).

| Metric | Gradient boosting alone | SRNet alone | **v5** |
|---|---|---|---|
| Interference recordings found, at 5 % recording false alarms | 37.3 % | 82.3 % | **78.1 %** |
| Attacked windows found, at 1 % window false positives | 40.9 % | 87.8 % | **83.7 %** |
| Worst-station window false alarms (limit 2 %) | 1.9 % | 2.4 % | **1.9 %** |
| Evasion: just below threshold | 2 % | 60 % | **43 %** |
| Evasion: intermittent | 13 % | 13 % | **12 %** |

SRNet alone scores higher but breaks the false-alarm limit on one station, so the average is the candidate.

**Why it is only a candidate**

1. Not independent: the averaging rule and the network input were chosen after seeing results on these stations.
2. Not signed, and not part of the held-out run.
3. It flags one of the two clean sample recordings (14932721), on a faint real line near 4.2 kHz. **Do not use it in
   the live demo.**

Next step: sign it (`eval/lock.py`), then one run on observations never read before.

## Cost

Sample recordings, 4 cores of a laptop (Intel i7-13650HX), CPU only, one run each (P2-59):

| Recording | Current detector | v5 |
|---|---|---|
| 14932721 (284 s of audio) | 5.2 s, 597 MiB | 11.2 s, 1102 MiB |
| 15080917 (420 s of audio) | 7.0 s, 606 MiB | 14.1 s, 1081 MiB |

The network reads a long recording in overlapping pieces, with the same output as in one pass (tested).
**Not yet run on the Raspberry Pi** (1.8 GiB of memory). To check it there:

```bash
.venv/bin/pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu    # not tried on the Pi
/usr/bin/time -v .venv/bin/python detect/run_v5.py --obs-dir data/sample/14932721 --out out/v5.json
```

The output must say `"interference_version": "v5 ..."` (a `v2 (fallback ...)` means PyTorch did not load); then read
"Maximum resident set size". The demo interface still uses the current detector.

## Run it

```bash
pip install -r requirements.txt -r requirements-dl.txt        # inference runs on CPU
python detect/run_v5.py --obs-dir <folder> --md report.md
```

## Retrain it

From the repository root. Needs an NVIDIA GPU for reasonable speed and the development audio (about 330 MB).
Only train and calibration recordings are ever fetched.

```bash
python dl/fetch.py                       # download, resumable, SHA-256 checked
python dl/prep.py --workers 4            # spectrograms -> data/cache/dl
python dl/train_eval.py                  # SRNet against the baseline -> eval/out/dl_dev
python eval/gbm_plus_eval.py             # evasion recordings, and the v4 candidate -> eval/out/gbm_plus
python dl/ensemble.py                    # v5 -> eval/out/v5, models/interference_v5
```

`bash dl/run_all.sh` does the first three, waiting if SatNOGS is down.

## Files

| File | What |
|---|---|
| `model.py` | SRNet: fully convolutional, long kernels along time, short along frequency |
| `fetch.py`, `prep.py` | data |
| `train_eval.py` | training with synthetic interference, cross-validation |
| `ensemble.py` | v5: both models in the same folds, then final fit |

## History

| Step | Outcome | Decision |
|---|---|---|
| SRNet on three self-referenced views | first run failed on false alarms: 3 observations that quality control had rejected were included | P2-55 |
| v4: more hand-made features for the gradient boosting | **failed** its gate; also showed the SRNet pass above did not hold | P2-56 |
| v5: retrained on filtered data, averaged | passed its development gate | P2-58 |

Gates, written before each result: [`GATES_PHASE2_DL.md`](../docs/GATES_PHASE2_DL.md),
[`GATES_PHASE2_GBM.md`](../docs/GATES_PHASE2_GBM.md), [`GATES_PHASE2_V5.md`](../docs/GATES_PHASE2_V5.md).
