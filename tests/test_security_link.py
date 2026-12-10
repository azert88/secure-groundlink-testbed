"""Security regressions of the signed link (docs/ADVERSARIAL_ANALYSIS.md findings 1, 2, 7, 10, 11, 16, 18).
Simulation and 127.0.0.1 only: no radio, no external network."""

from __future__ import annotations

import json
import os
import stat
import threading
import urllib.error
import urllib.request

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bench import demo_link
from trust import provlog
from bench import link_net as N
from bench import link_signed as LS
from trust.envelope import HEADER, MAGIC, Sealer
from trust.session_keys import EpochState
from trust import manifest as tm

KEY = bytes(range(32))
FRAMES = [(1_000_000 + 1000 * i, bytes([i]) * 40) for i in range(8)]
quiet = lambda *_: None  # noqa: E731


def make(tmp_path, **kw):
    return (LS.Sender(KEY, EpochState(tmp_path / "s.json")), LS.Receiver(KEY, EpochState(tmp_path / "r.json"), **kw))


def junk_packet() -> bytes:
    return HEADER.pack(MAGIC, os.urandom(16), 0, 2 ** 63, bytes(32), 0) + os.urandom(32)


# ------------------------------------------------------------------ 1: one junk packet must not stop the station
def test_huge_unauthenticated_timestamp_can_be_printed(tmp_path):
    _, rx = make(tmp_path)
    r = rx.receive(junk_packet())
    assert r["verdict"] == "bad_tag"
    assert "bad_tag" in LS.fmt_row({"rx_s": 0.0, **r})
    assert demo_link.t_utc(r["t_ms"])


def udp_station(tmp_path, packets, **kw):
    rx_sock = N.udp(("127.0.0.1", 0), timeout=10)
    res = {}
    t = threading.Thread(target=lambda: res.update(s=N.recv(KEY, tmp_path / "st", rx_sock, tmp_path / "pia",
                                                            passes=1, out=quiet, **kw)))
    t.start()
    tx = N.udp()
    for p in packets:
        tx.sendto(p, ("127.0.0.1", rx_sock.getsockname()[1]))
    t.join(20)
    rx_sock.close()
    assert not t.is_alive()
    log = [json.loads(l) for l in (tmp_path / "pia" / "pia_rx.jsonl").read_text().splitlines()]
    return res["s"][0], log


def test_station_survives_junk_then_receives_the_pass(tmp_path):
    envs = LS.Sender(KEY, EpochState(tmp_path / "s.json")).seal_pass(FRAMES)
    s, log = udp_station(tmp_path, [junk_packet(), *envs, N.END])
    assert s["accepted"] == 8 and s["rejected"] == {"bad_tag": 1}
    assert provlog.verify(tmp_path / "pia" / "pia_rx.jsonl", KEY)[:2] == (len(log), None)    # the log is chained


# ------------------------------------------------------------------ 2: a recorded, never-delivered pass goes stale
def test_old_pass_is_stale_and_does_not_advance_state(tmp_path):
    tx, rx = make(tmp_path, max_age_s=300, clock=lambda: 1_000_000 + 3600)
    old = tx.seal_pass(FRAMES)
    assert {rx.receive(e)["verdict"] for e in old} == {"stale"}
    assert rx.state.last() == -1


def test_fresh_pass_is_accepted_and_late_frames_of_it_are_not(tmp_path):
    now = [1000.0]
    tx, rx = make(tmp_path, max_age_s=300, clock=lambda: now[0])
    envs = tx.seal_pass(FRAMES)
    assert [rx.receive(e)["verdict"] for e in envs[:4]] == ["ok"] * 4
    now[0] += 3600                                        # frames 4.. were jammed, recorded, sent an hour later
    assert {rx.receive(e)["verdict"] for e in envs[4:]} == {"stale"}


def test_forged_old_packet_is_reported_as_bad_tag_not_stale(tmp_path):
    tx, rx = make(tmp_path, max_age_s=300, clock=lambda: 10 ** 9)
    assert rx.receive(junk_packet())["verdict"] == "bad_tag"


def test_live_sender_stamps_the_sealing_time(tmp_path):
    tx, rx = make(tmp_path, max_age_s=60)                 # real clock; FRAMES times are from 1970
    assert [rx.receive(e)["verdict"] for e in tx.seal_pass(FRAMES, live=True)] == ["ok"] * 8


# ------------------------------------------------------------------ 11: deleting the state file
def test_deleted_state_file_does_not_reopen_an_old_pass_while_running(tmp_path):
    tx, rx = make(tmp_path)
    old, new = tx.seal_pass(FRAMES), tx.seal_pass(FRAMES)
    for e in old + new:
        rx.receive(e)
    (tmp_path / "r.json").unlink()
    assert rx.receive(old[0])["verdict"] == "rollback"


def test_cli_receiver_refuses_to_start_without_state(tmp_path):
    key = tmp_path / "k.key"
    key.write_bytes(KEY)
    with pytest.raises(SystemExit, match="init-state"):
        N.main(["recv", "--key", str(key), "--state-dir", str(tmp_path / "none"), "--port-pia", "0"])


# ------------------------------------------------------------------ 7: truncation, and source signature
def run(rx, envs):
    rows = [{"rx_s": 0.0, **rx.receive(e)} for e in envs]
    return rows, LS.summary(rows), [r for r in rows if r["verdict"] == "end"]


def test_closed_pass_is_complete_and_marker_is_not_counted_as_a_frame(tmp_path):
    tx, rx = make(tmp_path)
    _, s, end = run(rx, tx.seal_pass(FRAMES, close=True))
    assert s == {"received": 8, "accepted": 8, "missing": 0, "rejected": {}}
    assert end[0]["complete"] and end[0]["frames"] == 8 and end[0]["source_signature"] == "unsigned"


def test_cut_pass_has_no_end_marker(tmp_path):
    tx, rx = make(tmp_path)
    _, s, end = run(rx, tx.seal_pass(FRAMES, close=True)[:5])
    assert s["accepted"] == 5 and end == []


def test_dropped_frame_makes_the_closed_pass_incomplete(tmp_path):
    tx, rx = make(tmp_path)
    envs = tx.seal_pass(FRAMES, close=True)
    _, _, end = run(rx, envs[:3] + envs[4:])
    assert end[0]["complete"] is False and end[0]["frames"] == 8


def test_source_signature_verifies(tmp_path):
    k = Ed25519PrivateKey.generate()
    tx, rx = make(tmp_path, source_pub=k.public_key())
    _, _, end = run(rx, tx.seal_pass(FRAMES, sign_key=k))
    assert end[0]["source_signature"] == "ok" and end[0]["signed_from"] == 0 and end[0]["complete"]


@pytest.mark.parametrize("sign_key", [None, Ed25519PrivateKey.generate()])
def test_missing_or_wrong_source_signature_is_rejected(tmp_path, sign_key):
    """The HMAC key alone (a compromised station) cannot close a pass that passes source verification."""
    tx, rx = make(tmp_path, source_pub=Ed25519PrivateKey.generate().public_key())
    rows, s, end = run(rx, tx.seal_pass(FRAMES, close=True, sign_key=sign_key))
    assert end == [] and rows[-1]["verdict"] == "bad_signature" and not rows[-1]["accepted"]


def test_network_log_says_whether_the_pass_was_complete(tmp_path):
    tx = LS.Sender(KEY, EpochState(tmp_path / "s.json"))
    envs = tx.seal_pass(FRAMES, close=True, live=True)
    _, log = udp_station(tmp_path / "a", [*envs, N.END], max_age_s=300)
    assert log[-1]["complete"] is True
    envs = tx.seal_pass(FRAMES, close=True, live=True)
    _, log = udp_station(tmp_path / "b", [*envs[:5], N.END], max_age_s=300)
    assert log[-1]["complete"] is False


def test_relay_scenarios_still_hold_with_end_marker_and_freshness(tmp_path):
    """The demo flow with every protection on: same rejections as before, and the recorder still converts it."""
    from demo import record_link_net as RN
    frames = LS.load_frames(14932721, table=LS.SAMPLE_FRAMES_CSV)
    rx_sock = N.udp(("127.0.0.1", 0), timeout=30)
    pia = ("127.0.0.1", rx_sock.getsockname()[1])
    res = {}
    t = threading.Thread(target=lambda: res.update(s=N.recv(KEY, tmp_path / "st", rx_sock, tmp_path / "log",
                                                            passes=2, out=quiet, max_age_s=300)))
    t.start()
    for sc in ("none", "oldpass"):
        relay_sock = N.udp(("127.0.0.1", 0), timeout=30)
        r = threading.Thread(target=N.relay, args=(sc, relay_sock, pia, tmp_path / "log"), kwargs={"out": quiet})
        r.start()
        N.send(KEY, tmp_path / "tx", frames, ("127.0.0.1", relay_sock.getsockname()[1]), period_s=0.005, out=quiet,
               close=True, live=True)
        r.join(30)
        relay_sock.close()
    t.join(60)
    rx_sock.close()
    assert res["s"][1]["rejected"] == {"rollback": 16}
    assert all(x["as_expected"] for x in RN.convert(tmp_path / "log")["scenarios"])


# ------------------------------------------------------------------ 10: key files readable by the owner only
@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_secret_files_are_owner_only(tmp_path):
    mode = lambda p: stat.S_IMODE(p.stat().st_mode)  # noqa: E731
    N.load_key(tmp_path / "net.key", create=True)
    LS.load_or_create_master(tmp_path / "master.key")
    tm.keygen(tmp_path / "priv.pem", tmp_path / "pub.pem")
    assert [mode(tmp_path / n) for n in ("net.key", "master.key", "priv.pem")] == [0o600] * 3
    loose = tmp_path / "copied.key"
    loose.write_bytes(KEY)
    loose.chmod(0o644)                                     # e.g. copied to the station with scp
    N.load_key(loose)
    assert mode(loose) == 0o600


# ------------------------------------------------------------------ 16: another web page cannot drive the demo server
@pytest.mark.parametrize("headers", [{"Content-Type": "text/plain"},
                                     {"Content-Type": "application/json", "Host": "evil.example"}])
def test_demo_server_refuses_cross_site_post(headers):
    from demo import server as S
    srv = S.make_server(0, check_lock=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/run-detect",
                                     data=b'{"capture": "x"}', headers=headers)
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_jury_demo_shows_every_network_protection(capsys):
    assert demo_link.protections(demo_link.C(False)) == {"late": True, "cut": True, "junk": True, "log": True}
    out = capsys.readouterr().out
    for word in ("stale", "INCOMPLETE", "bad_tag", "line 3"):
        assert word in out, word
