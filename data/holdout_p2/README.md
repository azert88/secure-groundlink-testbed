# data/holdout_p2 – Phase 2 held-out set

Spec: `docs/HOLDOUT_P2_SPEC.md` (lock `holdout_p2_spec`). Raw files are git-ignored; only hashes are tracked.
Nothing here may be opened for diagnosis, plots or debugging (CLAUDE.md rule 4).

## Download (run by the user, from the repository root)

```powershell
.venv\Scripts\python data\holdout_p2\fetch_holdout.py --plan    # selection only -> download/plan.json
.venv\Scripts\python data\holdout_p2\fetch_robust.py            # resumable download with retry / skip (P2-41)
.venv\Scripts\python data\holdout_p2\fetch_holdout.py --split   # ids -> split.json
```

`fetch_robust.py` does the same as `fetch_holdout.py --full`. In addition, a failing file is retried 3 times
(5 s, 15 s, 45 s). If it still fails, the observation is skipped: its files are deleted and it is recorded as
`download_failed` in `download/failures.json` (URL, error, UTC time). Reporting rule: an observation that cannot
be downloaded is excluded from the held-out set and reported, with counts per satellite. The signed selection
rule is not changed.

## Integrity check (hashes, sizes, paths only)

```powershell
.venv\Scripts\python data\holdout_p2\check_integrity.py
```

The script checks every file in `manifest.csv`: that it exists, is not empty, and that its size and SHA-256
match. It lists files on disk that are not in the manifest and gives per-satellite counts
(complete / incomplete / not started / download_failed). It reads bytes only to hash them and prints no
content. Exit code 1 means a problem was found.
