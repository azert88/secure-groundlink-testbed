# Security changes, 2026-12-10

Follow-up to [`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md). No locked file, model, threshold or `config.yaml` was
edited: the locks `fusion`, `replay`, `sequence` and `replay_v21` verify after the change, so published results stand.

## 1. Before you run the demo

- **Update both Pis together.** An old sender stamps the recorded frame time, and the new receiver rejects that as `stale`.
- **First run of the receiver needs `--init-state`** (unless `out/bench_link/net_state/receiver_epoch.json` exists).
- **Clocks of pib and pia must agree within 5 minutes** (`--max-age-s 0` turns the check off). In the recorded session
  of 2026-12-10 the PC and pia differed by 0.9 s.
- Library calls without the new options behave as before, so the simulation scenarios are unchanged.

## 2. Status of every finding

| # | Finding | Status | What was done | Test |
|---|---|---|---|---|
| 1 | One junk packet crashes the receiver | **Fixed** | safe time formatting; errors handled per packet | `test_station_survives_junk...` |
| 2 | Jammed pass can be replayed later | **Fixed** on the network link | freshness window, verdict `stale`; sender stamps sealing time | `test_old_pass_is_stale...` |
| 3 | `accept` when nothing was checked | **Fixed** in `run_secure` | input check | `test_default_mode_does_not_accept` |
| 4 | Editing metadata hides a replay | **Fixed** in `run_secure` | start and id checked against file names and archive | same |
| 5 | Fast replay counted as corroboration | **Reduced**: `--strict` only | advisory `copy_of_archived_frames`; false-alarm rate not measured | `test_fast_replay_and_forgery...` |
| 6 | Forged frames accepted | **Reduced**: `--strict` only | advisory `unusual_content`; a forgery that keeps the constant bytes still passes | same |
| 7 | Cut pass looks complete | **Fixed** on the network link | end-of-pass marker with frame count | `test_cut_pass...`, `test_network_log...` |
| 8 | Interference blind spots | **Mostly open** | advisory `isolated_bursts` only, never run on real audio. In-band, wide and whole-pass cases unchanged | `test_isolated_interference_bursts...` |
| 9 | Crafted folder crashes or stalls | **Fixed** in `run_secure` | date, size and count limits; crash gives `quarantine` | `test_unreadable_input...` |
| 10 | Shared key; loose key files | **Partly** | files mode 600; optional Ed25519 source signature. The HMAC key is still shared; no revocation or HSM | `test_source_signature...`, `test_secret_files...` |
| 11 | Deleting replay state reopens old passes | **Fixed** | receiver refuses to start without state; highest epoch also kept in memory; state written with `fsync` | `test_deleted_state_file...`, `test_cli_receiver_refuses...` |
| 12 | Model files can run code | **Fixed** in `run_secure` | no `--model`, `--config` or `--no-verify` | `test_cli_has_no_way...` |
| 13 | Public key can be swapped | **Fixed if you set the fingerprint** | `--pubkey-sha256` / `GROUNDLINK_PUBKEY_SHA256` | `test_wrong_pinned_key...` |
| 14 | High false-alarm rate | **Open** | needs per-station enrollment and a new gated version | - |
| 15 | Poisoning of archive updates | **Open by design** | no code updates the archive today; rule: only add signed or reviewed passes | - |
| 16 | Web pages can drive the demo server | **Fixed** | JSON content type and local `Host` required | `test_demo_server_refuses...` |
| 17 | Dependencies not hash-pinned | **Open** | needs network access; commands in `SECURITY.md` section 7 | - |
| 18 | Receiver memory grows without end | **Fixed** | rows per pass capped at 10 000 | none |
| 19 | *New:* wrong satellite id in metadata hides a replay (old path: `accept`) | **Fixed** in `run_secure` | satellite checked against the frames | `test_hostile_input_is_named` |

"Fixed in `run_secure`" means: `detect/run.py` and the demo UI still behave as before, because they are locked or show
locked results. Use `detect/run_secure.py` for anything you do not trust.

## 3. Files

| File | Change |
|---|---|
| `detect/run_secure.py` | new: hardened entry point |
| `detect/guard.py` | new: input checks |
| `trust/pass_end.py` | new: end-of-pass marker and source signature |
| `trust/manifest.py` | owner-only key files (`write_secret`, `read_secret`) |
| `trust/envelope.py` | CLI creates the session file with mode 600; envelope format unchanged |
| `trust/session_keys.py` | `fsync` of the replay state |
| `bench/link_signed.py` | freshness, end marker, source signature, in-memory epoch, safe time formatting, new verdicts `stale`, `bad_signature` |
| `bench/link_net.py` | new options `--max-age-s`, `--init-state`, `--source-pub`, `--allow-from`, `--sign-key`; per-packet error handling; memory cap |
| `bench/demo_link.py`, `demo/model.py` | texts for the new verdicts |
| `demo/record_link_net.py` | ignores the end marker when counting frames |
| `demo/server.py` | refuses cross-site requests |
| `eval/sec_advisory_fa.py` | new: false-alarm gate script |
| `docs/GATES_PHASE2_SEC.md` | new: gate, written before any run (unsigned: no signing key here) |
| `tests/test_security_link.py`, `tests/test_security_input.py` | new: 50 tests |
| `tests/test_demo_ui.py` | one request now sends the JSON header the page already sends |
| `docs/SECURITY.md`, `docs/ADVERSARIAL_ANALYSIS.md`, `scripts/redteam_probe.py` | documentation and attack reproduction |

## 4. Verification

Python 3.14.7, packages already on this machine (not the pinned set).

- New security tests: 50 passed.
- Whole suite before: 238 passed, 14 failed, 13 files not importable. After: 289 passed, the same 14 and 13. All of
  those need `soundfile` or the dataset tables, which this machine does not have. No new failure.
- Signed link with the real commands (sender, relay, receiver as three processes on localhost): 16 / 16 accepted,
  pass complete, source signature ok; replayed old pass 16 / 16 `rollback`.
- One smoke run of the false-alarm script on one sample recording: nothing flagged. This is not a result.

**Later the same day**, in an environment with `soundfile`: the whole suite passed (388 passed, 4 skipped), and
`run_secure --strict` accepted both clean sample recordings.

**Not verified:** the Pis; radio.

## 5. To do on your PC (PowerShell)

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python eval\sec_advisory_fa.py
.venv\Scripts\python -m detect.run_secure --obs-dir data\sample\14932721 --strict
```

The second command needs `data\raw` with the frame files and is resumable. If a check misses its limit in
`GATES_PHASE2_SEC.md`, report it as failed.

## 6. Older locks that do not verify on this checkout

Unrelated to this change. `holdout_p2_run` and `holdout_p2_recipes` differ only by Windows line endings (and two
tables that are not in git). `interference` and `interference_v2` list an older `detect/run.py`.
