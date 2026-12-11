# Security of the ground-link testbed

How the project is protected, what it promises, what it does not, and how to run it safely.
Related: [`ADVERSARIAL_ANALYSIS.md`](ADVERSARIAL_ANALYSIS.md) (attacks), [`SECURITY_CHANGES.md`](SECURITY_CHANGES.md)
(what was fixed on 2026-12-10).

## 1. The question and the answer

*Can a stored signal or sequence be authenticated?*

- **Signed at the source: yes.** Each frame carries a keyed tag; the receiver's decision is deterministic.
- **Not signed: no.** Detectors can find evidence of an attack. They can never prove there was none.

| Path | Input | Entry point | What a good verdict means |
|---|---|---|---|
| Signed link | envelopes | `bench/link_net.py`, `bench/link_signed.py` | these bytes came from a key holder, in order, on time |
| Unsigned recording | audio + frame files | `detect/run_secure.py` | no evidence of attack found |

## 2. What we protect

| Asset | Property |
|---|---|
| Telemetry frames | not forged, modified, replayed, reordered or silently dropped |
| Verdicts | produced by the models and code that were reviewed |
| Keys | readable only by their owner, never in git |
| Station | keeps receiving when someone sends it garbage |

Confidentiality is **not** a goal: the telemetry is public amateur-radio data and is not encrypted.

## 3. Threat model

| Attacker | Example | Signed link | Unsigned recording |
|---|---|---|---|
| Radio only | replay, forge, jam, record and delay | rejected, except jamming (detected as missing frames); tested on the network link and in simulation only; the radio file mode has no freshness check | detectors; partial |
| Touches packets or files afterwards | edit, rename, drop, backdate | rejected / visible | input checks; a consistent rewrite passes |
| Knows our code and thresholds | tunes an attack to stay under them | no help without the key | **weak**, never tested systematically |
| Poisons data | bad passes in an archive or training set | not applicable | models frozen and signed; no automatic updates |
| Holds the shared key (stolen station) | forges frames | forges frames; **cannot** forge the source signature | not applicable |
| Can edit our files | swaps a model | not applicable | signed locks; pinned key fingerprint |

## 4. Defences

### 4.1 Signed link

Envelope (`trust/envelope.py`): magic, session id, counter, time, hash of the previous envelope, length, frame,
HMAC-SHA256. 102 bytes per frame; about 23 us to seal and 26 us to verify on a Raspberry Pi 4 (P2-50).

| Defence | Stops | Receiver verdict | Where |
|---|---|---|---|
| HMAC tag | forged or modified frame | `bad_tag` | `trust/envelope.py` |
| Counter | replay inside a pass | `replay` | `trust/envelope.py` |
| Hash chain | splicing | `chain` | `trust/envelope.py` |
| Fresh key per pass (HKDF) | one leaked session key exposing others | - | `trust/session_keys.py` |
| Epoch number, stored on disk and in memory | replay of an earlier pass | `rollback` | `session_keys.py`, `link_signed.py` |
| Freshness window (300 s) | a jammed, recorded pass sent more than 300 s later (network link) | `stale` | `link_signed.py` |
| End-of-pass marker | a pass cut short | pass `complete: false` | `trust/pass_end.py` |
| Source signature (Ed25519, optional) | a stolen station key closing a forged pass | `bad_signature` | `trust/pass_end.py` |
| Missing counters reported | silent deletion | `ok_after_gap`, `missing: n` | `link_signed.py` |
| Per-packet error handling, bounded memory | crash or exhaustion by junk packets | packet dropped | `link_net.py` |
| Chained decision log (HMAC over the previous line) | editing, deleting or reordering log lines | `python -m trust.provlog <log> --key <key>` | `trust/provlog.py` |

Signing **at the station** (Phase 1 file mode) only proves what the station received. To prove the satellite sent it,
the sealing must happen at the source, as in the network demo.

### 4.2 Unsigned recordings

`detect/run_secure.py` wraps the locked detectors. It can raise a verdict, never lower it.

1. **Trust check:** signed locks must verify, including `config.yaml`; optional pinned key fingerprint. No option skips it.
2. **Input check** (`detect/guard.py`): refuses links, impossible dates, oversized input, unreadable metadata. Never
   answers `accept` if files were skipped, nothing was examined, or the metadata contradicts the files.
3. **Detectors:** replay v2.1, sequence, interference, line screen, fused. A crash gives `quarantine`.
4. **Advisories:** copy of archived frames at another time, unusual telemetry content, isolated interference bursts.
   Listed in every report; `--strict` turns them into `flag`. Their false-alarm rate is **not yet measured**.

### 4.3 Models and code

- SHA-256 of models, thresholds and detector code, signed with Ed25519 (`models/*/lock.json`). The detectors refuse
  to run if anything changed.
- The interference model is a Python pickle, which can run code when loaded. `run_secure.py` only loads the locked one.
  Never pass `--model` to `detect/run.py` with a file you did not build.
- The v5 candidate (`detect/run_v5.py`) is **not signed** and loads a pickle: only run it with the model files from this
  repository. `run_secure.py` does not use it.
- Rule-based evidence (hashes, counters) sits beside the machine-learned model, so fooling the model alone is not enough.
- No machine-learned part is a trust boundary: authentication is cryptographic.

### 4.4 Interfaces

- Demo web server: listens on 127.0.0.1 only, never transmits, refuses cross-site requests.
- Radio transmit: every path goes through `bench/safety.py`; conducted only.

## 5. How to run it securely

```bash
# check the code and models
python eval/lock.py check --name fusion
python eval/lock.py check --name replay_v21

# analyse a recording you do not trust
export GROUNDLINK_PUBKEY_SHA256=<fingerprint you stored outside the repository>
python -m detect.run_secure --obs-dir <folder> --strict --out report.json
```

Fingerprint of the current public key (copy it to the station once, from a checkout you trust):
`df62cb7eefed68491b9bc06cbabc7f028ca27027ad81754f328f72e8b17bc484`
(SHA-256 of the file as committed, LF line endings; `.gitattributes` keeps `keys/public/*.pem` byte-exact. A checkout
made before that rule may hold CRLF and give another hash: check it out again.)

Signed network link (the first run of a new receiver needs `--init-state`):

```bash
# once, on pib: source signing key; copy only the .pub file to pia
python trust/manifest.py keygen --priv keys/private/source_ed25519.pem --pub keys/private/source_ed25519.pub
# pia
python -m bench.link_net recv --init-state --allow-from <PC ip> --source-pub keys/private/source_ed25519.pub
# pib
python -m bench.link_net send --pc-ip <PC ip> --sign-key keys/private/source_ed25519.pem
```

## 6. Keys

| Key | File | Who holds it | If leaked |
|---|---|---|---|
| Link key (shared) | `keys/private/link_bench.key`, `master.key` | source and station | attacker can forge frames |
| Source signing key | `keys/private/source_ed25519.pem` | source only | attacker can sign passes |
| Lock signing key | `keys/private/ed25519_private.pem` | developer only, not on stations | attacker can sign models |

- Key files are created with mode 600; a looser file is tightened when read (Linux).
- `keys/private/` is git-ignored. Copy keys with `scp`, never by chat or mail.
- **Rotate** (leak, lost Pi, deleted replay state): stop both ends, delete the key on both, `send --create-key`, copy
  it to the station, delete the state folders, start the receiver with `--init-state`.
- There is no revocation list and no hardware key storage. A real mission needs both (CCSDS SDLS is the reference
  design [mapping UNVERIFIED]).

## 7. Station hardening checklist

Not applied or checked by this project; do it on each Pi.

- [ ] SSH with keys only, no password login, no default user password.
- [ ] Firewall: allow UDP 5601 from the relay only, SSH from your network only.
- [ ] Run the receiver as a normal user, not root.
- [ ] Synchronised clock (`timedatectl` shows synchronised). The freshness window depends on it.
- [ ] System updates applied.
- [ ] Dependencies installed from a hashed lock file:
      `uv pip compile requirements.txt --generate-hashes -o requirements.lock`, then
      `pip install --require-hashes -r requirements.lock`.

## 8. When something is flagged

| You see | Meaning | Do |
|---|---|---|
| `bad_tag` | forged or damaged packet, or wrong key | keep the log; many in a row = someone is injecting |
| `replay`, `rollback`, `stale` | old data sent again | keep the log; check the clock if **everything** is stale |
| `missing` or `complete: false` | frames lost or removed | compare with another station; consider jamming |
| `bad_signature` | pass end not from the source | treat the whole pass as untrusted; rotate keys |
| `quarantine` | evidence of attack or unreadable input | do not use the data; keep the folder unchanged |
| `flag` | needs a human | read `input_problems`, `advisories`, `alerts` |
| lock check fails | code or model changed | do not run; restore from git and find out why |

Quarantine, never delete: the data is the evidence, and automatic deletion would give an attacker a way to erase.

## 9. What is still possible

Read this before claiming anything.

1. **Jamming** cannot be prevented, only noticed.
2. A pass recorded and replayed **within 300 s**, if the station never received the original, is accepted.
3. The radio file mode (`link_signed --read-rx-iq`) has no freshness check: captures are decoded later.
4. A **forged unsigned frame** that keeps the usually-constant bytes and has a plausible counter is not detected.
5. A replay whose file names **and** metadata are rewritten to the original times looks like the original.
6. **Interference** can hide: inside the satellite's own band, in lines wider than 200 Hz, weakly, or for a whole pass
   (measured limits in `eval/results_p2.md`).
7. The shared link key means a **stolen station** can forge frames; only the source signature exposes it.
8. An attacker who **adapts** to our thresholds has not been tested (weakness W12).
9. False alarms are high on some stations (19 % of clean or benign held-out recordings), which trains operators to
   ignore alerts.
10. The decision log does not show lines removed from its **end** unless the head value was noted elsewhere, and
    anyone holding the link key can rewrite it.

## 10. How this is verified

- `tests/test_security_link.py`, `tests/test_security_input.py`: one regression test per attack that was fixed.
- `scripts/redteam_probe.py`: the attacks against the **old** entry points, to show why the new ones exist.
- `eval/sec_advisory_fa.py`: false-alarm gate for the new checks (`GATES_PHASE2_SEC.md`), still to be run.
- No external review or penetration test has been done.
