"""Offline confirmation of the evasions in docs/ADVERSARIAL_ANALYSIS.md (IDs L1-L3, D0-D9).
Frames + trust layer only. No radio, no network, no held-out data.
It calls the OLD entry points (detect/run.py, Receiver without security options) on purpose: L1, L2 and D1-D9 still
succeed there. The protected paths are tested in tests/test_security_*.py. L3 is fixed in the shared code.
Run from the repo root:  python scripts/redteam_probe.py
"""
import json, os, random, shutil, sys, tempfile, time, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
sys.modules.setdefault("soundfile", types.ModuleType("soundfile"))   # audio path is never taken here
import yaml

T = Path(tempfile.mkdtemp())


def attempt(name, fn):
    try:
        print(f"{name}: {fn()}", flush=True)
    except Exception as e:
        print(f"{name}: EXCEPTION {type(e).__name__}: {e}", flush=True)


# ------------------------------------------------------------------ trust layer
from bench.link_signed import Receiver, Sender, fmt_row, summary
from trust.envelope import HEADER, MAGIC
from trust.session_keys import EpochState

key = os.urandom(32)
frames = [(1000 * i, bytes([i]) * 64) for i in range(16)]          # t_ms in January 1970 = maximally stale
tx = Sender(key, EpochState(T / "tx.json"))
p0, p1, p2 = tx.seal_pass(frames), tx.seal_pass(frames), tx.seal_pass(frames)
rx = Receiver(key, EpochState(T / "rx.json"))
attempt("L1 pass0 delivered", lambda: summary([rx.receive(e) for e in p0]))
attempt("L1 pass1 jammed+recorded, replayed later (stale timestamps)", lambda: summary([rx.receive(e) for e in p1]))
attempt("L2 pass2 cut after 5 of 16", lambda: summary([rx.receive(e) for e in p2[:5]]))


def junk():
    pkt = HEADER.pack(MAGIC, os.urandom(16), 0, 2**63, bytes(32), 0) + os.urandom(32)
    r = rx.receive(pkt)
    return fmt_row({"rx_s": 0.0, **r})


attempt("L3 one unauthenticated packet, huge timestamp", junk)

# ------------------------------------------------------------------ detectors (frames only)
from detect import run as R, run_p2 as P
from detect.counters import funcube_counter, funcube_set_counter
from detect.frames_io import filename_time, stream_from_dir
from detect.hash_store import HashStore, qc_view

cfg = yaml.safe_load(Path("config.yaml").read_text())
qc = qc_view(cfg)
SRC = Path("data/sample/14932721")
meta = json.loads((SRC / "metadata.json").read_text())
src = sorted((SRC / "demoddata").iterdir())
FMT = "%Y-%m-%dT%H-%M-%S"


def folder(name, files, md):
    d = T / name
    (d / "demoddata").mkdir(parents=True)
    for fn, data in files:
        (d / "demoddata" / fn).write_bytes(data)
    if md is not None:
        (d / "metadata.json").write_text(json.dumps(md))
    return d


def verdict(d, version="v1"):
    o = P.run(d, cfg, version)
    return f"{version} {o['verdict']} {o['fusion']['alert_names']} frames={o['detectors'].get('replay', {}).get('n_frames')}"


def both(label, d):
    for v in ("v1", "v2.1"):
        attempt(label, lambda: verdict(d, v))


clean = [(p.name, p.read_bytes()) for p in src]
both("D0 control: clean sample pass", folder("clean", clean, meta))
both("D1 empty demoddata, no audio", folder("empty", [], meta))
both("D2 same frames, filenames without timestamp", folder("renamed", [(f"x{i}", d) for i, (_, d) in enumerate(clean)], meta))


def shifted(delta):
    return [(f"data_99999999_{(filename_time(n) + delta).strftime(FMT)}_g0", d) for n, d in clean]


def md(delta, **over):
    start = datetime.strptime(meta["start"], "%Y-%m-%dT%H:%M:%SZ") + delta
    return {"id": 99999999, "norad_cat_id": 39444, "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), **over}


day = timedelta(days=1)
store = HashStore.load(Path(cfg["detectors"]["replay"]["store"]))
n_arch = sum(any(h[0] == meta["id"] for h in store.data["39444"].get(__import__("hashlib").sha256(d).hexdigest(), [])) for _, d in clean)
print(f"D3 setup: {n_arch}/{len(clean)} sample frames are in the archive")
both("D3 control: whole pass replayed next day, honest metadata", folder("rep", shifted(day), md(day)))
both("D4 same replay, metadata start backdated to 2000", folder("rep_old", shifted(day), md(day, start="2000-01-01T00:00:00Z")))
both("D5 same replay, metadata id = source observation", folder("rep_id", shifted(day), md(day, id=meta["id"])))
both("D6 replay delayed 45 s (inside 60 s 'other station' window)",
     folder("relay", shifted(timedelta(seconds=45)), md(timedelta(seconds=45))))

# forged frame in a natural counter gap, random payload
stream, _ = stream_from_dir(SRC / "demoddata", qc, 39444)
fc = qc["funcube"]
with_c = [f for f in stream if f["counter"] is not None]
have = {f["counter"] for f in with_c}
rnd = random.Random(0)
forged = []
for a, b in zip(with_c, with_c[1:]):
    c = a["counter"] + 1
    if c in have or b["counter"] <= c:
        continue
    body = bytearray(a["data"])
    body[8:] = bytes(rnd.getrandbits(8) for _ in range(len(body) - 8))
    t = a["t_utc"] + timedelta(seconds=5)
    forged.append((f"data_14932721_{t.strftime(FMT)}_g0", funcube_set_counter(bytes(body), c, fc)))
print(f"D7 setup: {len(forged)} forged frames fill natural counter gaps")
both("D7 forged frames with random payload in gaps", folder("forged", clean + forged, meta))

attempt("D8 one file with an impossible date", lambda: verdict(folder("baddate", clean + [("data_1_2026-13-99T99-99-99", b"x")], meta)))

# cost of the causal loop as the number of files grows
base = clean[0][1]
t0 = datetime(2026, 9, 4, 6, 0, 0)
for n in (200, 400, 800):
    fs = [(f"data_1_{(t0 + timedelta(seconds=5 * i)).strftime(FMT)}_g0", funcube_set_counter(base, 1000 + i, fc)) for i in range(n)]
    d = folder(f"n{n}", fs, meta)
    s = time.perf_counter()
    R.run(d, cfg)
    print(f"D9 {n} frame files: {time.perf_counter() - s:.1f} s", flush=True)

shutil.rmtree(T)
