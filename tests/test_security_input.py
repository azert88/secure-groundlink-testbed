"""Security regressions of the unsigned-recording path (docs/ADVERSARIAL_ANALYSIS.md findings 3-6, 9, 12, 13, 19).
Each case is an input that detect/run.py accepts or crashes on; detect/run_secure.py must not accept it."""

from __future__ import annotations

import json
import random
import sys
import types
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from detect import guard as G
from detect.counters import funcube_set_counter
from detect.frames_io import filename_time, stream_from_dir
from detect.hash_store import HashStore, qc_view

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "sample" / "14932721"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
META = json.loads((SRC / "metadata.json").read_text(encoding="utf-8"))
CLEAN = [(p.name, p.read_bytes()) for p in sorted((SRC / "demoddata").iterdir())]
FMT = "%Y-%m-%dT%H-%M-%S"


def folder(tmp, files=CLEAN, meta=META):
    d = tmp / "obs"
    (d / "demoddata").mkdir(parents=True)
    for name, data in files:
        (d / "demoddata" / name).write_bytes(data)
    if meta is not None:
        (d / "metadata.json").write_text(meta if isinstance(meta, str) else json.dumps(meta), encoding="utf-8")
    return d


def shifted(delta, obs=99999999):
    return [(f"data_{obs}_{(filename_time(n) + delta).strftime(FMT)}_g0", b) for n, b in CLEAN]


def meta_at(delta, **over):
    start = datetime.strptime(META["start"], "%Y-%m-%dT%H:%M:%SZ") + delta
    return {"id": 99999999, "norad_cat_id": 39444, "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), **over}


def forged():
    """The clean pass plus frames with random payloads placed in its natural counter gaps."""
    qc = qc_view(CFG)
    stream, _ = stream_from_dir(SRC / "demoddata", qc, 39444)
    have = [f for f in stream if f["counter"] is not None]
    used, rnd, extra = {f["counter"] for f in have}, random.Random(0), []
    for a, b in zip(have, have[1:]):
        c = a["counter"] + 1
        if c in used or b["counter"] <= c:
            continue
        body = a["data"][:8] + rnd.randbytes(len(a["data"]) - 8)
        t = (a["t_utc"] + timedelta(seconds=5)).strftime(FMT)
        extra.append((f"data_14932721_{t}_g0", funcube_set_counter(body, c, qc["funcube"])))
    assert extra
    return CLEAN + extra


def codes(d):
    store = HashStore.load(ROOT / CFG["detectors"]["replay"]["store"])
    return {p["code"] for p in G.check_input(d, CFG, store)}


DAY = timedelta(days=1)


# ------------------------------------------------------------------ input checks (no detector needed)
@pytest.mark.parametrize("sample", ["14932721", "15080917"])
def test_real_sample_passes_have_no_input_problem(sample):
    assert codes(ROOT / "data" / "sample" / sample) == set()


@pytest.mark.parametrize("files, meta, code", [
    ([], META, "nothing_to_check"),
    ([(f"x{i}", b) for i, (_, b) in enumerate(CLEAN)], META, "skipped_files"),
    (shifted(DAY), meta_at(DAY, start="2000-01-01T00:00:00Z"), "start_mismatch"),
    (shifted(DAY), meta_at(DAY, id=META["id"]), "id_mismatch"),
    (shifted(DAY, obs=META["id"]), meta_at(DAY, id=META["id"]), "id_reused"),
    (CLEAN, {**META, "norad_cat_id": 25397}, "satellite_mismatch"),
    (CLEAN, {**META, "norad_cat_id": 11111}, "unsupported_satellite"),
    (CLEAN + [("data_14932721_2026-13-99T99-99-99", b"x")], META, "bad_date"),
    (CLEAN + [("data_14932721_2026-09-04T06-01-12_g0", b"x" * 100_000)], META, "frame_too_large"),
    (CLEAN, "{not json", "bad_metadata"),
    (CLEAN, '{"start": 12}', "bad_metadata"),
    (CLEAN, "[1]", "bad_metadata"),
])
def test_hostile_input_is_named(tmp_path, files, meta, code):
    assert code in codes(folder(tmp_path, files, meta))


def test_too_many_files(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "MAX_FRAMES", 10)
    assert codes(folder(tmp_path)) == {"too_many_files"}


def test_symlink_is_refused(tmp_path):
    d = folder(tmp_path)
    try:
        (d / "demoddata" / "data_14932721_2026-09-04T06-01-12_g0").symlink_to("/etc/hostname")
    except OSError:
        pytest.skip("no symlinks here")
    assert "symlink" in codes(d)


# ------------------------------------------------------------------ the secure runner, end to end
@pytest.fixture
def secure(monkeypatch):
    """detect.run_secure. Frames-only folders never touch the audio library, so a stub is enough where it is absent."""
    monkeypatch.chdir(ROOT)
    before = set(sys.modules)
    try:
        import soundfile  # noqa: F401
    except ImportError:
        sys.modules["soundfile"] = types.ModuleType("soundfile")
    import detect.run_secure as RS
    yield RS
    for name in set(sys.modules) - before:
        if name == "soundfile" or name.startswith("detect."):
            del sys.modules[name]
            parent, _, child = name.rpartition(".")
            if parent in sys.modules and hasattr(sys.modules[parent], child):
                delattr(sys.modules[parent], child)


def test_clean_pass_is_accepted_in_both_modes(secure, tmp_path):
    d = folder(tmp_path)
    for strict in (False, True):
        r = secure.assess(d, strict=strict)
        assert r["verdict"] == "accept", r
        assert r["authentication"] == "none" and r["input_problems"] == [] and r["advisories"] == []


@pytest.mark.parametrize("files, meta", [
    ([], META),                                                          # D1 nothing to check
    ([(f"x{i}", b) for i, (_, b) in enumerate(CLEAN)], META),            # D2 renamed
    (shifted(DAY), meta_at(DAY, start="2000-01-01T00:00:00Z")),          # D4 backdated start
    (shifted(DAY), meta_at(DAY, id=META["id"])),                         # D5 reused id
    (CLEAN, {**META, "norad_cat_id": 11111}),                            # 19 unsupported satellite
])
def test_default_mode_does_not_accept(secure, tmp_path, files, meta):
    assert secure.assess(folder(tmp_path, files, meta))["verdict"] != "accept"


@pytest.mark.parametrize("files, meta", [([("data_1_2026-13-99T99-99-99", b"x")], META), (CLEAN, "{")])
def test_unreadable_input_is_quarantined_not_crashed(secure, tmp_path, files, meta):
    assert secure.assess(folder(tmp_path, files, meta))["verdict"] == "quarantine"


def test_a_detector_crash_fails_closed(secure, tmp_path, monkeypatch):
    monkeypatch.setattr(secure.P, "run", lambda *a, **k: 1 / 0)
    r = secure.assess(folder(tmp_path))
    assert r["verdict"] == "quarantine" and r["input_problems"][-1]["code"] == "detector_error"


@pytest.mark.parametrize("files, meta, advisory", [
    (shifted(timedelta(seconds=45)), meta_at(timedelta(seconds=45)), "copy_of_archived_frames"),   # D6 fast replay
    (forged(), META, "unusual_content"),                                                           # D7 forged
])
def test_fast_replay_and_forgery_are_reported_and_flagged_in_strict_mode(secure, tmp_path, files, meta, advisory):
    d = folder(tmp_path, files, meta)
    loose, strict = secure.assess(d), secure.assess(d, strict=True)
    assert advisory in {a["code"] for a in loose["advisories"]}
    assert loose["verdict"] == "accept" and strict["verdict"] == "flag"


def test_isolated_interference_bursts_are_reported(secure):
    assert secure.burst_advisory({"n_raw_alert_windows": 7, "n_alert_windows": 0})["code"] == "isolated_bursts"
    assert secure.burst_advisory({"n_raw_alert_windows": 1, "n_alert_windows": 0}) is None
    assert secure.burst_advisory({"n_raw_alert_windows": 7, "n_alert_windows": 3}) is None     # already an alert
    assert secure.burst_advisory(None) is None


def test_wrong_pinned_key_fingerprint_refuses(secure):
    ok, msg = secure.verify_trust("0" * 64)
    assert not ok and "fingerprint" in msg


def test_locks_verify_with_the_right_fingerprint(secure):
    import hashlib
    fp = hashlib.sha256((ROOT / "keys/public/ed25519_public.pem").read_bytes()).hexdigest()
    assert secure.verify_trust(fp) == (True, "ok")


def test_cli_has_no_way_to_skip_verification_or_load_another_model(secure):
    for flag in ("--no-verify", "--model=x.pkl", "--config=x.yaml"):
        with pytest.raises(SystemExit):
            secure.main(["--obs-dir", "x", flag])
