# Phase 2 gate addendum: secure runner (`detect/run_secure.py`)

Written 2026-12-10, BEFORE any run of the new checks on any recording. Not signed: the signing key is not on this
machine. Addendum to `docs/GATES_PHASE2.md`, which is not edited.

## Definition
`detect/run_secure.py` runs the locked detectors unchanged (replay v2.1 by default) and can only raise a verdict.

- Input checks (`detect/guard.py`): fixed rules on file names, sizes and metadata. Always on.
- Advisories, computed always, turned into `flag` only with `--strict`. Thresholds fixed here, not fitted:
  - `copy_of_archived_frames`: >= 3 frames whose archived receptions are all more than 20 s away.
  - `unusual_content`: >= 1 frame over the sequence threshold with `content` evidence (off in fusion, decision 100).
  - `isolated_bursts`: >= 5 windows over the interference threshold while the 3-of-5 rule raises no event.

## Gate, on clean recordings of train + calib
- (a) input checks: recordings with at least one problem **<= 1 %**.
- (b) each advisory: recordings flagged **<= 2 %**. An advisory that fails stays strict-only and is reported as failed.

Command (resumable, frames only): `python eval/sec_advisory_fa.py`. `isolated_bursts` needs audio and is not covered.

## Independence
Not independent: the checks were designed from attacks built on sample pass 14932721. Detection of those attacks is a
regression test (`tests/test_security_input.py`), not a performance number.
