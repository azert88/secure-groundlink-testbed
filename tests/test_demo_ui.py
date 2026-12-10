"""Demo UI (demo/): view model, held-out summary, server endpoints, no TX path. Link sessions are real runs of the
link simulation (bench.link_attacks, as bench.demo_link --sim) with the committed sample frames."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from demo import model as M
from demo import record_link_sim as RL
from demo import server as S

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sim():
    return RL.record(substitute=True, attacks=("clean", "b", "c"))


def test_recorded_sim_view(sim):
    v = M.link_view(sim)
    by = {s["attack"]: s for s in v["scenarios"]}
    assert v["substitute_frames"] is True and "14932721" in v["frames_source"]
    assert by["clean"]["card"]["verdict"] == "ACCEPT" and by["clean"]["alerts"] == []
    assert by["b"]["card"]["verdict"] == "REJECT" and "3 frame(s) replay" in by["b"]["card"]["reason"]
    assert by["c"]["card"]["verdict"] == "REJECT" and "bad_tag" in by["c"]["card"]["reason"]
    bad = [j for j in by["c"]["journal"] if j["verdict"] == "bad_tag"]
    assert len(bad) == 1 and bad[0]["hmac_valid"] is False and bad[0]["source"] == "attacker"
    assert all(j["hmac_valid"] is True for j in by["clean"]["journal"])
    assert by["clean"]["metrics"]["runtime_s"] is not None and by["clean"]["metrics"]["peak_mb"] is not None
    json.dumps(v)                                                  # serialisable as served


def test_tag_valid_follows_check_order():
    assert M.tag_valid("replay") is True and M.tag_valid("rollback") is True
    assert M.tag_valid("bad_tag") is False
    assert M.tag_valid("phy_crc") is None and M.tag_valid("malformed") is None


def test_link_card_missing_reported():
    c = M.link_card({"accepted": 13, "missing": 2, "rejected": {}})
    assert c["verdict"] == "ACCEPT" and "2 counter(s) missing" in c["reason"]
    assert M.link_card({})["verdict"] is None


def test_detect_view_na_when_missing():
    v = M.detect_view({"obs_dir": "x"})
    assert v["card"]["verdict"] is None and v["metrics"] == {"duration_s": None, "runtime_s": None, "peak_mb": None}
    v = M.detect_view({"verdict": "quarantine", "fusion": {"alerts": [{"name": "interference", "reason": "line",
                                                                         "decision": "quarantine"}]}})
    assert v["card"] == {"verdict": "QUARANTINE", "reason": "line", "confidence_attacked": None}


@pytest.mark.skipif(not M.HOLDOUT_REPORT.exists(), reason="held-out report not generated")
def test_holdout_summary_copied_verbatim():
    h = M.holdout_summary()
    assert h["status"] == "complete" and h["false_alarms"][0]["metric"] == "all held-out"
    assert h["false_alarms"][0]["v1"] == "73/376 = 0.194 [0.157, 0.237]"
    nc = [d for d in h["detection"] if d["metric"] == "near_copy: replay_detected"][0]
    assert nc["v21"] == "430/466 = 0.923 [0.895, 0.944]"


def test_holdout_summary_missing(tmp_path):
    assert M.holdout_summary(tmp_path / "none.md") is None


def test_tx_sessions(tmp_path):
    p = tmp_path / "s.jsonl"
    p.write_text('{"utc_start": "a", "status": "completed", "device": "satellite"}\nnot json\n', encoding="utf-8")
    t = M.tx_sessions(p)
    assert len(t) == 1 and t[0]["status"] == "completed" and t[0]["tx_gain_db"] is None
    assert M.tx_sessions(tmp_path / "none.jsonl") == []


def test_holdout_paths_refused():
    assert not M.allowed(ROOT / "data" / "holdout_p2" / "raw" / "1")
    assert not M.allowed(ROOT / "eval")
    assert M.allowed(ROOT / "data" / "sample" / "14932721")
    assert all("holdout" not in c["id"] for c in M.list_captures())


def test_server_endpoints(sim, tmp_path, monkeypatch):
    sd, dd = tmp_path / "sessions", tmp_path / "out"
    sd.mkdir(), dd.mkdir()
    (sd / "s1.json").write_text(json.dumps(sim), encoding="utf-8")
    monkeypatch.setattr(M, "SESSIONS_DIR", sd)
    monkeypatch.setattr(M, "DETECT_DIR", dd)
    srv = S.make_server(0, check_lock=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        html = urllib.request.urlopen(base + "/").read().decode("utf-8")
        assert "never transmits" in html and "http://" not in html   # no CDN
        idx = json.loads(urllib.request.urlopen(base + "/api/index").read())
        assert idx["sessions"] == ["s1.json"] and idx["status"]["detector"] is None
        assert idx["default_session"] == "s1.json"
        v = json.loads(urllib.request.urlopen(base + "/api/session?name=s1.json").read())
        assert [s["attack"] for s in v["scenarios"]] == ["clean", "b", "c"]
        for url, data in ((base + "/api/session?name=../x.json", None),
                          (base + "/api/run-detect", json.dumps({"capture": "data/holdout_p2/raw/1"}).encode())):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(url, data=data))
            assert e.value.code in (400, 404)
    finally:
        srv.shutdown()
        srv.server_close()


def test_no_tx_module_imported():
    code = ("import sys; import demo.server, demo.model, demo.detect_capture; "
            "print([m for m in sys.modules if m in ('bench.tx_play', 'bench.pluto', 'adi', 'iio')])")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
    for f in (ROOT / "demo").rglob("*"):
        if f.suffix in (".py", ".html"):
            src = f.read_text(encoding="utf-8")
            assert "import tx_play" not in src and "bench.tx_play import" not in src and "pyadi" not in src


# ------------------------------------------------------------------------------------------- P2-48 polish
def test_scenario_texts_from_link_attacks_docstring():
    from bench import link_attacks as A
    t = M.scenario_texts()
    assert set(t) == set(A.ATTACKS)
    assert t["b"] == {"explanation": "3 frames of the live pass replayed inside the pass", "expected": "replay"}
    assert t["d"]["expected"] == "0 rejections, 2 missing"
    assert all(v["explanation"] in A.__doc__ and v["expected"] in A.__doc__ for v in t.values())   # copied, not written


def test_link_view_texts_reason_mode(sim):
    v = M.link_view(sim)
    assert v["mode"] == "SIMULATION"
    c = {s["attack"]: s for s in v["scenarios"]}["c"]
    assert c["explanation"].startswith("one forged frame") and c["expected_text"] == "bad_tag"
    rej = [j for j in c["journal"] if not j["accepted"]]
    assert rej and rej[0]["reason"] == "HMAC tag does not verify"
    assert all(j["reason"] is None for j in c["journal"] if j["accepted"])
    assert M.link_view(sim, texts={})["scenarios"][0]["explanation"] is None     # absent -> hidden, not invented


def test_default_session_prefers_real_frames(tmp_path):
    for name, utc, sub in (("link_sim_A.json", "2026-12-10T10:26:12Z", False),
                           ("link_sim_sample_B.json", "2026-12-10T11:00:00Z", True)):
        (tmp_path / name).write_text(json.dumps({"recorded_utc": utc, "substitute_frames": sub}), encoding="utf-8")
    meta = M.session_meta(tmp_path)
    assert M.default_session(meta) == "link_sim_A.json"
    assert M.default_session([m for m in meta if m["substitute_frames"]]) == "link_sim_sample_B.json"
    assert M.default_session([]) is None


def test_capture_mode_banner():
    assert M.capture_mode("out_bench_rx1.json") == "LIVE (bench capture)"
    assert M.capture_mode("data_sample_14932721.json") == "RECORDING (SatNOGS sample)"
    assert M.capture_mode("other.json") is None


def test_page_presentation_features():
    html = (ROOT / "demo" / "static" / "index.html").read_text(encoding="utf-8")
    for needle in ('get("present") === "1"', 'body.present .controls', 'id="page-results"', 'id="strip"',
                   'id="banner"', "scrollJournal", 'class="pill" id="st-emitter" hidden', 'class="pill" id="st-receiver" hidden'):
        assert needle in html, needle
    assert "https://" not in html and "<script src" not in html


# ------------------------------------------------------------------------------------------- P2-49 polish
def _html() -> str:
    return (ROOT / "demo" / "static" / "index.html").read_text(encoding="utf-8")


def test_short_names_come_from_recorded_titles():
    import re
    from bench import demo_link as D
    short = dict(re.findall(r'(\w+): \["[^"]+", \[([^\]]+)\]\]', _html()))
    assert set(short) == set(D.TITLES)
    for attack, words in short.items():
        for w in re.findall(r'"([^"]+)"', words):
            assert w in D.TITLES[attack].lower(), (attack, w)       # every keyword is in the session title


def test_strip_tiles_show_number_reason_source():
    html = _html()
    assert ".sq.atk::after" not in html and 'class="src">attacker</small>' in html
    assert "min-height:64px" in html and "overflow-wrap:anywhere" in html


def test_present_mode_single_screen_layout():
    html = _html()
    for needle in ("body.present { height:100vh; overflow:hidden;", "minmax(0, 1fr)",
                   "body.present #journal-box { flex:1; min-height:0; max-height:none; }",
                   "#journal thead th { position:sticky;", 'QS.get("scen")'):
        assert needle in html, needle
