"""Mission control (demo/mission.py): event parsing, journal, commands, orchestrator, server.

No hardware, no network: ssh / scp are replaced by tests/fake_ssh.py, nothing opens a Pluto or transmits.
"""

from __future__ import annotations

import json
import re

import pytest

from demo import mission as MC


# ------------------------------------------------------------------------------------------- Task 1: parsers, journal
def test_parse_relay_kinds():
    k, d = MC.parse_relay('{"t": 1765.1, "action": "forwarded", "counter": 3}')
    assert k == "link.forwarded" and d["counter"] == 3
    k, d = MC.parse_relay('{"t": 1765.2, "action": "ATTACK replay inside the pass", "counter": 4}')
    assert k == "link.injected" and d["action"] == "ATTACK replay inside the pass" and d["counter"] == 4
    k, d = MC.parse_relay('{"t": 1765.3, "action": "ATTACK modified frame, tag kept", "counter": 8}')
    assert k == "link.injected"
    k, d = MC.parse_relay('{"t": 1765.4, "action": "ATTACK dropped", "counter": 6}')
    assert k == "link.dropped" and d["counter"] == 6
    k, d = MC.parse_relay('{"t": 1765.5, "action": "ATTACK replay of the earlier pass", "counter": 0}')
    assert k == "link.injected"
    k, d = MC.parse_relay('{"t": 1765.6, "action": "end of pass: 16 envelopes from pib", "counter": null}')
    assert k == "raw" and d["action"].startswith("end of pass")
    assert MC.parse_relay("relay none: UDP 5600 -> 10.0.0.2:5601")[0] == "raw"


def test_parse_pia_verdict_and_summary():
    line = ('{"utc": "2026-12-10T16:33:36Z", "rx_s": 0.0, "verdict": "bad_tag", "accepted": false, "counter": 8, '
            '"epoch": 2, "verify_us": 271.3, "from": "172.21.241.193", "mac": "ab"}')
    k, d = MC.parse_pia(line)
    assert k == "link.verdict" and d["verdict"] == "bad_tag" and d["verify_us"] == 271.3 and d["epoch"] == 2
    k, d = MC.parse_pia('{"pass_summary": {"received": 16, "accepted": 16, "missing": 0, "rejected": {}}, '
                        '"complete": true, "source_signature": null, "mac": "cd"}')
    assert k == "link.pass_summary" and d["pass_summary"]["accepted"] == 16 and d["complete"] is True


def test_parse_tx_start_stop():
    k, d = MC.parse_tx("TX start 12:00:01 (20 s in file), gain read back -40 dB")
    assert k == "rf.tx_started" and d["gain_readback_db"] == -40.0 and d["file_s"] == 20
    k, d = MC.parse_tx("TX stop 12:00:21 (interrupted); gain reset, buffer destroyed")
    assert k == "rf.tx_stopped" and d["status"] == "interrupted"
    assert MC.parse_tx("TX start 12:00:01 (3 s in file), gain read back -40.25 dB")[1]["gain_readback_db"] == -40.25


def test_parse_rx_capture_done():
    k, d = MC.parse_rx_capture("out/bench/rx_mc1.sigmf-data: 60 s recorded in 61.2 s")
    assert k == "rf.capture_done" and d["seconds"] == 60.0 and d["wall_s"] == 61.2


@pytest.mark.parametrize("fn", [MC.parse_relay, MC.parse_pia, MC.parse_tx, MC.parse_rx_capture])
@pytest.mark.parametrize("line", ["Traceback (most recent call last):", "", "{not json", '{"x": 1}', "[1, 2]"])
def test_unknown_lines_kept_as_raw(fn, line):
    k, d = fn(line)
    assert k == "raw" and (d.get("line") == line or d == json.loads(line))


def test_journal_seq_and_file(tmp_path):
    p = tmp_path / "j.jsonl"
    j = MC.Journal(p)
    q = j.subscribe()
    a = j.emit("relay", "link.forwarded", {"counter": 0})
    b = j.emit("pia", "link.verdict", {"verdict": "ok"})
    assert (a["seq"], b["seq"]) == (1, 2) and a["t_pc"].endswith("Z") and a["src"] == "relay"
    lines = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
    assert lines == [a, b]
    assert q.get_nowait() == a and q.get_nowait() == b
    j.unsubscribe(q)
    j.emit("server", "raw", {"line": "x"})
    assert q.empty()
    assert [e["seq"] for e in j.since(1)] == [2, 3]


def test_journal_rejects_unknown_kind():
    with pytest.raises(ValueError):
        MC.Journal(None).emit("server", "bogus.kind", {})


# ------------------------------------------------------------------------------------------- Task 2: commands, rules
H = MC.Hosts(pia="pia@a.local", pib="pib@b.local", pia_ip="10.0.0.2", pc_ip="10.0.0.9")
CFG_OK = {"tx_mode": "software_limited", "no_antenna": True, "declared_attenuation_db": 0.0, "tx_gain_db": -40,
          "center_hz": 433920000, "sample_rate": 528000}


def test_tx_command_exact():
    for name in ("atk_tone", "atk_tone.sigmf-meta", "atk_tone.sigmf-data"):
        cmd = MC.tx_command(H, name)
        assert cmd == ("PYTHONUNBUFFERED=1 python3 -m bench.tx_play --device satellite --iq out/bench/atk_tone "
                       "--transmit --no-attenuator-ack")
        assert "gain" not in cmd and "30db" not in cmd and "cyclic" not in cmd and "seconds" not in cmd


def test_ssh_argv_batchmode():
    argv = MC.ssh_argv(["ssh"], "pib@b.local", "~/gl", "true")
    assert argv == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "pib@b.local",
                    "cd ~/gl && true"]


def test_check_tx_config():
    assert MC.check_tx_config(CFG_OK) is None
    assert "tx_mode" in MC.check_tx_config({**CFG_OK, "tx_mode": "attenuated"})
    assert "no_antenna" in MC.check_tx_config({**CFG_OK, "no_antenna": False})
    assert MC.check_tx_config({}) is not None


@pytest.mark.parametrize("name", ["../x", "/etc/passwd", "holdout_p2_x", "notlisted", "a b", "", "x;rm -rf ~",
                                  "..", "C:\\x"])
def test_arm_rejects_bad_names(name):
    with pytest.raises(ValueError):
        MC.safe_name(name, {"atk_tone", "holdout_p2_x", "a b", ".."})


def test_safe_name_accepts_listed():
    assert MC.safe_name("atk_tone", {"atk_tone"}) == "atk_tone"


def test_safe_local_refuses_holdout(tmp_path):
    allowed = (MC.ROOT / "demo" / "sessions", MC.ROOT / "data")
    with pytest.raises(ValueError):
        MC.safe_local(MC.ROOT / "data" / "holdout_p2" / "x.json", allowed)
    with pytest.raises(ValueError):
        MC.safe_local(MC.ROOT / "demo" / "sessions" / ".." / ".." / "config.yaml", allowed)
    p = MC.ROOT / "demo" / "sessions" / "link_net_2026-12-10T154843Z.json"
    assert MC.safe_local(p, allowed) == p.resolve()


def test_attack_files_from_probe_output():
    out = json.dumps([{"name": "atk_tone", "sample_rate": 528000.0, "bytes": 528000 * 4 * 10},
                      {"name": "odd", "sample_rate": 48000.0, "bytes": 48000 * 4}, {"name": "nodata",
                                                                                   "sample_rate": 528000.0,
                                                                                   "bytes": None}])
    files = MC.attack_files(out)
    assert files[0] == {"name": "atk_tone", "sample_rate": 528000.0, "duration_s": 10.0, "rate_ok": True}
    assert files[1]["rate_ok"] is False and files[2]["duration_s"] is None


# ------------------------------------------------------------------------------------------- Task 3: orchestrator
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

FAKE = [sys.executable, str(Path(__file__).with_name("fake_ssh.py"))]
PIA_LINES = [
    '{"utc": "2026-12-11T10:00:00Z", "rx_s": 0.0, "verdict": "ok", "accepted": true, "counter": 0, "epoch": 7, '
    '"verify_us": 270.1, "from": "10.0.0.9", "mac": "a1"}',
    '{"utc": "2026-12-11T10:00:01Z", "rx_s": 1.0, "verdict": "replay", "accepted": false, "counter": 0, "epoch": 7, '
    '"verify_us": 130.2, "from": "10.0.0.9", "mac": "a2"}',
    '{"pass_summary": {"received": 2, "accepted": 1, "missing": 0, "rejected": {"replay": 1}}, "complete": true, '
    '"source_signature": null, "mac": "a3"}',
]
RELAY_LINES = ["relay replay: UDP 5600 -> 10.0.0.2:5601",
               '{"t": 1.0, "action": "forwarded", "counter": 0}',
               '{"t": 1.1, "action": "ATTACK replay inside the pass", "counter": 0}',
               '{"t": 1.2, "action": "end of pass: 1 envelopes from pib", "counter": null}']
DETECT_JSON = json.dumps({"verdict": "flag", "fusion": {"confidence_attacked": 0.61}, "timing_s": {"replay": 1.0},
                          "runtime_s": 9.5})


def base_script(**over):
    s = {
        "kill -INT": {"stdout": ["sent 4242"]},                  # STOP by PID file (MC.pid_signal)
        'echo "alive': {"stdout": ["alive 4242"]},                # liveness by PID file (MC.pid_status)
        "pgrep -f 'bench[.]link_net recv'": {"rc": 1},
        "tail -n0 -F": {"sleep_before": 0.3, "stdout": PIA_LINES, "sleep_after": 30},
        "link_net recv": {"stdout": ["pia: listening on UDP 5601"], "sleep_after": 30},
        "link_net relay": {"stdout": RELAY_LINES, "sleep_after": 2},          # waits for pib like the real one
        "link_net send": {"stdout": ['{"utc": "10:00:00", "counter": 0, "epoch": 7, "bytes": 358}']},
        "trust.provlog": {"stdout": ["ok: 3 lines, chain intact"]},
        "glob.glob": {"stdout": [json.dumps([{"name": "atk_tone", "sample_rate": 528000.0, "bytes": 528000 * 16},
                                             {"name": "atk_long", "sample_rate": 528000.0, "bytes": 528000 * 240},
                                             {"name": "atk_48k", "sample_rate": 48000.0, "bytes": 48000 * 40}])]},
        "load_config": {"stdout": [json.dumps(CFG_OK)]},
        "bench.rx_capture --device": {"sleep_before": 1.5,
                                      "stdout": ["out/bench/rx_x.sigmf-data: 5 s recorded in 5.2 s"]},
        "bench.tx_play": {"stdout": ["TX start 10:00:01 (10 s in file), gain read back -40 dB"], "sleep_after": 0.3,
                          "rc": 0},
        "bench.iq_to_satnogs": {"stdout": ["out/bench/obs_x: 5 s audio, 3 frames (gr_satellites)"]},
        "-r": {"mkdir_last": True},
        "detect": {"write_after": "--out", "write": DETECT_JSON},
    }
    s.update(over)
    return s


class Rig:
    def __init__(self, tmp_path, monkeypatch, offline=False, clock=None, **over):
        self.log = tmp_path / "argv.jsonl"
        self.log.write_text("", encoding="utf-8")
        sc = tmp_path / "script.json"
        sc.write_text(json.dumps([[k, v] for k, v in base_script(**over).items()]), encoding="utf-8")
        monkeypatch.setenv("FAKE_SSH_LOG", str(self.log))
        monkeypatch.setenv("FAKE_SSH_SCRIPT", str(sc))
        self.j = MC.Journal(tmp_path / "journal.jsonl")
        self.m = MC.Mission(H, self.j, ssh=FAKE, scp=FAKE, local_py=FAKE, out_dir=tmp_path / "mission",
                            offline=offline, clock=clock or time.monotonic, check_lock=False)

    def argvs(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]

    def remote(self, host):
        return [a[-1] for a in self.argvs() if host in a]

    def launched(self, host, what):
        """Remote commands that start `what`, without the 'cd' and PID-file prefix."""
        return [c.split("exec env ", 1)[1].split(" ", 1)[1] for c in self.remote(host)
                if "exec env MCRUN=" in c and what in c]

    def signals(self):
        return [(a[-2], a[-1]) for a in self.argvs() if "kill -INT" in a[-1]]

    def wait(self, kind, n=1, timeout=10.0, pred=lambda e: True):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            evs = [e for e in self.j.since(0) if e["kind"] == kind and pred(e)]
            if len(evs) >= n:
                return evs
            time.sleep(0.05)
        raise AssertionError(f"no {n} x {kind}; got {[e['kind'] for e in self.j.since(0)]}")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    rigs = []

    def make(**kw):
        r = Rig(tmp_path, monkeypatch, **kw)
        rigs.append(r)
        return r
    yield make
    for r in rigs:
        r.m.shutdown()


def test_expected_matches_link_net():
    from bench import link_net
    assert MC.EXPECTED == link_net.EXPECTED and MC.EXPECTED_MISSING == link_net.EXPECTED_MISSING


def test_link_events_from_canned_lines(rig):
    r = rig()
    r.m.run_link("replay")
    r.wait("link.chain_check")
    kinds = [e["kind"] for e in r.j.since(0)]
    st = r.wait("link.pass_started")[0]["data"]
    assert st["scenario"] == "replay" and st["expected"] == {"replay": 3}
    assert kinds.count("link.verdict") == 2 and "link.pass_summary" in kinds
    assert "link.forwarded" in kinds and "link.injected" in kinds
    assert r.wait("link.chain_check")[0]["data"]["rc"] == 0
    assert r.m.state()["action"] is None
    assert any(e["kind"] == "raw" and e["src"] == "pib" for e in r.j.since(0))       # send output kept


def test_tail_command_uses_n0(rig):
    r = rig()
    r.m.run_link("none")
    r.wait("link.chain_check")
    assert "cd ~/gl && tail -n0 -F out/bench_link/pia_rx.jsonl" in r.remote(H.pia)
    assert r.launched(H.pia, "recv") == ["PYTHONUNBUFFERED=1 python3 -m bench.link_net recv --port-pia 5601"]
    relay = next(a for a in r.argvs() if "relay" in a)
    assert relay[-10:] == ["-m", "bench.link_net", "relay", "--scenario", "none", "--pia-ip", "10.0.0.2",
                           "--port-pc", "5600", "--port-pia", "5601"][-10:]
    assert r.launched(H.pib, "send") == [
        "PYTHONUNBUFFERED=1 python3 -m bench.link_net send --pc-ip 10.0.0.9 --port-pc 5600"]


def test_receiver_not_started_twice(rig):
    r = rig(**{"pgrep -f 'bench[.]link_net recv'": {"stdout": ["777"]}})
    r.m.run_link("none")
    r.wait("link.chain_check")
    assert not any("link_net recv" in c and "pgrep" not in c for c in r.remote(H.pia))


def test_one_action_at_a_time(rig):
    r = rig(**{"link_net relay": {"stdout": RELAY_LINES[:1], "sleep_after": 5}})
    r.m.run_link("none")
    with pytest.raises(MC.Busy):
        r.m.run_link("drop")
    with pytest.raises(MC.Busy):
        r.m.arm("atk_tone", 5, 39444)
    r.m.stop()
    assert r.m.state()["action"] is None


def test_relay_failure_releases_lock(rig):
    r = rig(**{"link_net relay": {"stderr": ["OSError: [WinError 10048] address already in use"], "rc": 1}})
    with pytest.raises(MC.ActionFailed):
        r.m.run_link("none")
    err = r.wait("error")[0]["data"]
    assert "10048" in " ".join(err["stderr_tail"]) and "5600" in err["next"]
    assert r.m.state()["action"] is None


def test_unknown_scenario_refused(rig):
    with pytest.raises(ValueError):
        rig().m.run_link("jam")


def test_offline_actions_refused_in_mission(rig):
    r = rig(offline=True)
    with pytest.raises(MC.Refused):
        r.m.run_link("none")
    with pytest.raises(MC.Refused):
        r.m.arm("atk_tone", 5, 39444)


def test_transmit_without_arm_refused(rig):
    with pytest.raises(MC.Refused):
        rig().m.transmit("mc20261211T100000")


def test_transmit_expired_arm_refused(rig):
    now = [1000.0]
    r = rig(clock=lambda: now[0], **{"bench.rx_capture --device": {"sleep_after": 30}})
    a = r.m.arm("atk_tone", 5, 39444)
    now[0] += 121
    with pytest.raises(MC.Refused, match="120 s"):
        r.m.transmit(a["arm_id"])
    assert not any("tx_play" in c for c in r.remote(H.pib))


def test_transmit_wrong_arm_id_refused(rig):
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30}})
    r.m.arm("atk_tone", 5, 39444)
    with pytest.raises(MC.Refused):
        r.m.transmit("other")


def test_transmit_requires_capture_running(rig):
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30}, 'echo "alive': {"stdout": ["gone 4242"]}})
    a = r.m.arm("atk_tone", 5, 39444)
    with pytest.raises(MC.Refused, match="capture"):
        r.m.transmit(a["arm_id"])


def test_arm_refuses_attenuated_mode(rig):
    r = rig(**{"load_config": {"stdout": [json.dumps({**CFG_OK, "tx_mode": "attenuated"})]}})
    with pytest.raises(MC.Refused, match="tx_mode"):
        r.m.arm("atk_tone", 5, 39444)
    assert r.m.state()["action"] is None and not any("rx_capture --device" in c for c in r.remote(H.pia))


def test_arm_refuses_wrong_rate(rig):
    r = rig()
    with pytest.raises(MC.Refused, match="IQ sample rate differs from bench/config.yaml"):
        r.m.arm("atk_48k", 5, 39444)


@pytest.mark.parametrize("seconds,norad", [(0, 39444), (601, 39444), (10, 12345)])
def test_arm_refuses_bad_parameters(rig, seconds, norad):
    with pytest.raises(ValueError):
        rig().m.arm("atk_tone", seconds, norad)


def test_arm_rejects_unlisted_name(rig):
    with pytest.raises(ValueError):
        rig().m.arm("../../etc/passwd", 5, 39444)


def test_tx_argv_on_pib(rig):
    r = rig()
    a = r.m.arm("atk_tone", 5, 39444)
    armed = r.wait("rf.armed")[0]["data"]
    assert armed["tx_mode"] == "software_limited" and armed["tx_gain_db"] == -40 and armed["center_hz"] == 433920000
    r.m.transmit(a["arm_id"])
    r.wait("rf.tx_started")
    assert r.launched(H.pib, "tx_play") == [
        "PYTHONUNBUFFERED=1 python3 -m bench.tx_play --device satellite --iq out/bench/atk_tone "
        "--transmit --no-attenuator-ack"]
    flat = " ".join(" ".join(x) for x in r.argvs())
    assert "--tx-gain-db" not in flat and "i-have-30db" not in flat
    assert "python3 -m bench.rx_capture --device station --seconds 5 --out out/bench/rx_" + a["arm_id"] in \
        " ".join(r.remote(H.pia))


def test_transmit_once_per_arm(rig):
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    with pytest.raises(MC.Refused):
        r.m.transmit(a["arm_id"])


def test_rf_pipeline_emits_stages_and_verdict(rig):
    r = rig()
    a = r.m.arm("atk_tone", 5, 25397)
    r.m.transmit(a["arm_id"])
    v = r.wait("rf.verdict", timeout=15)[0]["data"]
    assert v["result"]["verdict"] == "flag" and v["result"]["fusion"]["confidence_attacked"] == 0.61
    names = [(e["data"]["name"], e["data"]["phase"]) for e in r.j.since(0) if e["kind"] == "rf.stage"]
    assert names == [("gr_satellites", "start"), ("gr_satellites", "end"), ("copy", "start"), ("copy", "end"),
                     ("detect", "start"), ("detect", "end")]
    pia = " ".join(r.remote(H.pia))
    assert "bench.iq_to_satnogs --iq out/bench/rx_" + a["arm_id"] + " --norad 25397 --obs-id 9" in pia
    assert r.wait("rf.capture_done")[0]["data"]["seconds"] == 5.0
    assert r.m.state()["action"] is None and r.m.state()["tx"] == "IDLE"


def test_stop_signals_only_own_pids(rig):
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30},
               "bench.tx_play": {"stdout": ["TX start 10:00:01 (4 s in file), gain read back -40 dB"],
                                 "sleep_after": 30}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.wait("rf.tx_started")
    r.m.stop()
    sig = r.signals()
    assert [h for h, _ in sig] == [H.pib, H.pia]                     # TX first, then the capture; nothing else
    for (h, cmd), what in zip(sig, ("tx_play", "rx_capture")):
        launch = next(c for c in r.remote(h) if "exec env MCRUN=" in c and what in c)
        tag = re.search(r"MCRUN=(\S+)", launch).group(1)
        pidfile = re.search(r"echo \$\$ > (\S+)", launch).group(1)
        assert tag in pidfile and launch.index("echo $$") < launch.index("exec env")
        assert pidfile in cmd and f"MCRUN={tag}" in cmd
    st = r.m.state()
    assert st["action"] is None and st["arm"] is None and st["capture_running"] is False
    assert "pkill" not in " ".join(c for _, c in sig) and not any("pkill" in " ".join(x) for x in r.argvs())


def test_no_kill_by_name_in_source():
    src = "".join((MC.ROOT / p).read_text(encoding="utf-8") for p in
                  ("demo/mission.py", "demo/static/mission/app.js", "demo/static/mission/panel.js"))
    assert "pkill" not in src and "killall" not in src


def test_stop_unknown_pid_not_confirmed_and_kills_nothing_else(rig, monkeypatch):
    monkeypatch.setattr(MC, "PID_WAIT_S", 0.5)
    r = rig(**SILENT_TX, **{"kill -INT": {"stdout": ["nofile"]}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    errs = [e["data"]["what"] for e in r.wait("error", n=2)]
    assert all(w.startswith("STOP NOT CONFIRMED") for w in errs)
    assert any("bench.tx_play" in w for w in errs) and any("bench.rx_capture" in w for w in errs)
    assert r.m.state()["tx"] == "UNCONFIRMED"
    allowed = ("kill -INT \"$p\"",)                                  # only ever the PID read from our own file
    assert all(allowed[0] in c and "MCRUN=" in c for _, c in r.signals())
    assert not any("pkill" in " ".join(x) or "killall" in " ".join(x) for x in r.argvs())


def test_stop_host_unreachable_not_confirmed(rig, monkeypatch):
    monkeypatch.setattr(MC, "PID_WAIT_S", 0.2)
    r = rig(**SILENT_TX, **{"kill -INT": {"stderr": ["ssh: connect timed out"], "rc": 255}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    assert r.m.state()["tx"] == "UNCONFIRMED"


def test_second_stop_confirms_when_pid_gone(rig, monkeypatch):
    monkeypatch.setattr(MC, "TX_STOP_WAIT_S", 0.3)
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    assert r.m.state()["tx"] == "UNCONFIRMED"                        # our ssh was killed: its exit proves nothing
    r.m._pid_cmd = lambda c, script: "gone"
    r.m.stop()
    assert r.m.state()["tx"] == "IDLE"


def test_check_tx_no_pid_file(rig, monkeypatch):
    monkeypatch.setattr(MC, "PID_WAIT_S", 0.2)
    r = rig(**SILENT_TX, **{"kill -INT": {"stdout": ["nofile"]}, 'echo "alive': {"stdout": ["alive 4242"]}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    r.m._pid_cmd = lambda c, script: "nofile"
    tx = r.m.children["tx"]
    assert tx.done.wait(5)
    assert r.m.check_tx_gone() is None                               # too early: the remote shell may still start
    tx.ended_at -= 60
    tx.lines = 1                                                     # it printed something: it did start
    assert r.m.check_tx_gone() is None and r.m.state()["tx"] == "UNCONFIRMED"
    tx.lines = 0                                                     # no PID file, no output: never launched
    assert r.m.check_tx_gone() is True and r.m.state()["tx"] == "IDLE"


def test_stop_network_pass_signals_send_by_pid(rig):
    r = rig(**{"link_net relay": {"stdout": RELAY_LINES[:1], "sleep_after": 30},
               "link_net send": {"sleep_after": 30}})
    r.m.udp_send = lambda *a: None
    r.m.run_link("none")
    r.m.stop()
    assert [h for h, _ in r.signals()] == [H.pib] and "-send.pid" in r.signals()[0][1]


def _sh():
    import shutil
    sh = shutil.which("bash", path=r"C:\Program Files\Git\bin") or (shutil.which("sh") if sys.platform != "win32" else None)
    if not sh:
        pytest.skip("no POSIX shell")
    return sh


def test_pid_scripts_in_a_real_shell(tmp_path):
    """The exact remote scripts, run locally: only the process with our tag is signalled."""
    import subprocess
    sh = _sh()

    def run(cmd):
        return subprocess.run([sh, "-c", cmd], cwd=tmp_path, capture_output=True, text=True, timeout=20).stdout.split()
    if run("echo X=1; X=1 sh -c 'cat /proc/self/environ' | grep -qaF X=1 && echo ok")[-1:] != ["ok"]:
        pytest.skip("no /proc/PID/environ here")
    pf = MC.pid_path("t1")
    assert run(MC.pid_signal("t1")) == ["nofile"] and run(MC.pid_status("t1")) == ["nofile"]
    p = subprocess.Popen([sh, "-c", MC.launch("t1", "sleep 30")], cwd=tmp_path)
    try:
        end = time.monotonic() + 10
        while not ((tmp_path / pf).exists() and (tmp_path / pf).read_text().strip()) and time.monotonic() < end:
            time.sleep(0.05)
        assert run(MC.pid_status("t1"))[0] == "alive"
        (tmp_path / MC.pid_path("t2")).write_text((tmp_path / pf).read_text())      # PID reused by someone else
        assert run(MC.pid_signal("t2"))[0] == "gone" and p.poll() is None
        assert run(MC.pid_signal("t1"))[0] == "sent"
        p.wait(10)
        assert run(MC.pid_status("t1"))[0] == "gone"
        (tmp_path / pf).write_text("12; echo bad")
        assert run(MC.pid_signal("t1")) == ["unknown"]
    finally:
        p.kill()


class SlowExit(MC.Child):
    """Exit callbacks run 1 s late, as they can when the reader thread is scheduled after STOP returns."""

    def __init__(self, argv, on_line, on_exit=None, on_err=None, cwd=None):
        late = (lambda rc, tail: (time.sleep(1), on_exit(rc, tail))) if on_exit else None
        super().__init__(argv, on_line, late, on_err, cwd)


def test_stop_during_pass_no_spurious_error(rig, monkeypatch):
    monkeypatch.setattr(MC, "Child", SlowExit)
    r = rig(**{"link_net relay": {"stdout": RELAY_LINES[:1], "sleep_after": 30}})
    r.m.run_link("none")
    r.m.stop()
    time.sleep(1.5)
    assert [e for e in r.j.since(0) if e["kind"] == "error"] == []
    assert r.m.state()["action"] is None


def test_stop_without_tx_stop_line_warns(rig, monkeypatch):
    monkeypatch.setattr(MC, "TX_STOP_WAIT_S", 0.5)
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30},
               "bench.tx_play": {"stdout": ["TX start 10:00:01 (10 s in file), gain read back -40 dB"],
                                 "sleep_after": 30}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.wait("rf.tx_started")
    r.m.stop()
    err = r.wait("error")[0]["data"]
    assert err["what"].startswith("STOP NOT CONFIRMED") and "/pid/" in err["next"] and "pkill" not in err["next"]


def test_stop_with_tx_stop_line_no_warning(rig):
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30},
               "bench.tx_play": {"stdout": ["TX start 10:00:01 (10 s in file), gain read back -40 dB",
                                            "TX stop 10:00:02 (interrupted); gain reset, buffer destroyed"],
                                 "line_delay": 0.3}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.wait("rf.tx_started")
    r.m.stop()
    assert [e for e in r.j.since(0) if e["kind"] == "error"] == []


def test_stop_with_nothing_launched_sends_no_signal(rig):
    r = rig()
    r.m.stop()
    r.m.stop()
    assert r.argvs() == [] and r.m.state()["tx"] == "IDLE"


def test_shutdown_stops_the_receiver_it_started_by_pid(rig):
    r = rig()
    r.m.run_link("none")
    r.wait("link.chain_check")
    r.m.shutdown()
    assert [h for h, _ in r.signals()] == [H.pia] and "-recv.pid" in r.signals()[0][1]


def test_probe_hosts(rig):
    r = rig(**{"true": {}, "--version": {"stdout": ["Python 3.13.5", "gr_satellites v5.5.0"]},
               "sessions.jsonl": {"stdout": ['{"status": "completed"}']}})
    r.m.probe_hosts()
    st = {e["data"]["host"]: e["data"] for e in r.wait("host.status", n=2)}
    assert st[H.pia]["reachable"] is True and st[H.pia]["ssh_ms"] is not None
    assert "gr_satellites v5.5.0" in st[H.pia]["versions"]
    assert st[H.pib]["config"]["tx_mode"] == "software_limited"
    assert st[H.pib]["last_tx_session"] == {"status": "completed"}


def test_probe_unreachable(rig):
    r = rig(**{"true": {"rc": 255, "stderr": ["ssh: Could not resolve hostname"]}})
    r.m.probe_hosts()
    d = r.wait("host.status", n=2)[0]["data"]
    assert d["reachable"] is False and "hotspot" in d["next"]


# ------------------------------------------------------------------------------------------- offline replay
SESSION = MC.ROOT / "demo" / "sessions" / "link_net_2026-12-10T154843Z.json"


def test_offline_replay_matches_recorded():
    rec = json.loads(SESSION.read_text(encoding="utf-8"))
    evs = MC.offline_events(SESSION)
    ts = [e[0] for e in evs]
    assert ts == sorted(ts)
    verdicts = [e[3]["verdict"] for e in evs if e[2] == "link.verdict"]
    assert verdicts == [row["verdict"] for sc in rec["scenarios"] for row in sc["rows"]]
    starts = [e[3] for e in evs if e[2] == "link.pass_started"]
    assert [s["scenario"] for s in starts] == [sc["net_scenario"] for sc in rec["scenarios"]]
    sums = [e[3]["pass_summary"] for e in evs if e[2] == "link.pass_summary"]
    assert [s["accepted"] for s in sums] == [sc["accepted"] for sc in rec["scenarios"]]
    pulses = [e for e in evs if e[2] in ("link.forwarded", "link.injected")]
    assert len(pulses) == len(verdicts)
    drops = [e[3]["counter"] for e in evs if e[2] == "link.dropped"]
    assert drops == [6, 7]


def test_offline_replay_detect_json():
    evs = MC.offline_events(MC.ROOT / "demo" / "out" / "data_sample_14932721.json")
    assert [e[2] for e in evs] == ["rf.verdict"] and evs[0][3]["result"]["verdict"] == "accept"


def test_offline_replay_of_mission_journal(tmp_path):
    j = MC.Journal(tmp_path / "out" / "mission" / "20261211T100000Z.jsonl")
    j.emit("relay", "link.forwarded", {"counter": 0})
    j.emit("pia", "link.verdict", {"verdict": "ok", "counter": 0})
    evs = MC.offline_events(j.path)
    assert [(e[1], e[2], e[3]) for e in evs] == [(x["src"], x["kind"], x["data"]) for x in j.since(0)]


# ------------------------------------------------------------------------------------------- Task 4: HTTP server
import socket  # noqa: E402
import threading  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402


@pytest.fixture
def srv(tmp_path, monkeypatch):
    made = []

    def make(**kw):
        r = Rig(tmp_path, monkeypatch, **kw)
        s = MC.make_server(r.m, port=0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        r.url = f"http://127.0.0.1:{s.server_address[1]}"
        r.server = s
        made.append((r, s))
        return r
    yield make
    for r, s in made:
        s.shutdown()
        s.server_close()
        r.m.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def post(url, body, ctype="application/json", host=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": ctype, **({"Host": host} if host else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_binds_localhost_only(srv):
    r = srv(offline=True)
    assert r.server.server_address[0] == "127.0.0.1"


def test_static_allow_list(srv):
    r = srv(offline=True)
    assert get(r.url + "/vendor/three.module.min.js")[0] == 200
    for bad in ("/mission.py", "/../config.yaml", "/%2e%2e/config.yaml", "/static/mission/../../mission.py",
                "/data/holdout_p2/x"):
        assert get(r.url + bad)[0] == 404, bad


def test_state_endpoint(srv):
    r = srv(offline=True)
    code, body, _ = get(r.url + "/api/state")
    st = json.loads(body)
    assert code == 200 and st["offline"] is True and st["tx"] == "IDLE" and st["action"] is None


def test_post_requires_json_and_host(srv):
    r = srv()
    assert post(r.url + "/api/stop", {}, ctype="text/plain")[0] == 403
    assert post(r.url + "/api/stop", {}, host="evil.example:8766")[0] == 403
    assert post(r.url + "/api/stop", {})[0] == 200


def test_offline_actions_refused(srv):
    r = srv(offline=True)
    assert post(r.url + "/api/link/run", {"scenario": "none"})[0] == 409
    assert post(r.url + "/api/rf/arm", {"file": "atk_tone", "seconds": 10, "norad": 39444})[0] == 409
    assert post(r.url + "/api/rf/transmit", {"arm_id": "x"})[0] == 409
    assert get(r.url + "/api/attack-files")[0] == 409
    assert post(r.url + "/api/stop", {})[0] == 200


def test_bad_inputs_400(srv):
    r = srv()
    assert post(r.url + "/api/link/run", {"scenario": "jam"})[0] == 400
    assert post(r.url + "/api/rf/arm", {"file": "atk_tone", "seconds": "ten", "norad": 39444})[0] == 400
    assert post(r.url + "/api/rf/arm", {"file": "../x", "seconds": 10, "norad": 39444})[0] == 400


def test_transmit_refused_409(srv):
    r = srv()
    code, body = post(r.url + "/api/rf/transmit", {"arm_id": "x"})
    assert code == 409 and "ARM" in body["error"]


def test_attack_files_endpoint(srv):
    r = srv()
    code, body, _ = get(r.url + "/api/attack-files")
    assert code == 200 and [f["name"] for f in json.loads(body)["files"]] == ["atk_tone", "atk_long", "atk_48k"]


def test_recorded_list_and_fetch(srv):
    r = srv(offline=True)
    names = json.loads(get(r.url + "/api/recorded")[1])["recorded"]
    assert "session/link_net_2026-12-10T154843Z.json" in names and "detect/data_sample_14932721.json" in names
    assert not any(n.endswith(".spectrum.json") for n in names)
    code, body, _ = get(r.url + "/api/recorded/session/link_net_2026-12-10T154843Z.json")
    evs = json.loads(body)["events"]
    assert code == 200 and evs[0]["kind"] == "link.pass_started" and {"t", "src", "kind", "data"} <= set(evs[0])


@pytest.mark.parametrize("bad", ["session/..%2F..%2Fconfig.yaml", "session/../../config.yaml", "detect/x.json",
                                 "holdout/x", "session/"])
def test_recorded_refuses_traversal(srv, bad):
    assert get(srv(offline=True).url + "/api/recorded/" + bad)[0] == 404


def test_sse_streams_events(srv):
    r = srv(offline=True)
    r.j.emit("server", "raw", {"line": "before"})
    with urllib.request.urlopen(r.url + "/events?since=0", timeout=10) as resp:
        assert resp.headers.get_content_type() == "text/event-stream"
        first = json.loads(resp.readline().decode().removeprefix("data: "))
        assert first["data"] == {"line": "before"}
        resp.readline()
        r.j.emit("pia", "link.verdict", {"verdict": "ok"})
        second = json.loads(resp.readline().decode().removeprefix("data: "))
        assert second["kind"] == "link.verdict" and second["seq"] == 2


def test_sse_client_disconnect(srv):
    r = srv(offline=True)
    port = r.server.server_address[1]
    s = socket.create_connection(("127.0.0.1", port))
    s.sendall(b"GET /events HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
    assert b"text/event-stream" in s.recv(4096)
    end = time.monotonic() + 5
    while not r.j._subs and time.monotonic() < end:
        time.sleep(0.05)
    assert len(r.j._subs) == 1
    s.close()
    while r.j._subs and time.monotonic() < end + 5:
        r.j.emit("server", "raw", {"line": "tick"})
        time.sleep(0.1)
    assert r.j._subs == []
    assert get(r.url + "/api/state")[0] == 200                   # server still serves


# ------------------------------------------------------------------------------------------- Task 7: asset fetch script
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import urllib.error  # noqa: E402
import zipfile  # noqa: E402
from urllib.parse import urlparse as _urlparse  # noqa: E402


def _fa():
    spec = importlib.util.spec_from_file_location("fetch_assets", MC.ROOT / "demo" / "static" / "mission" / "fetch_assets.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m                       # dataclasses look the module up by name
    spec.loader.exec_module(m)
    return m


def _zip(members: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in members.items():
            z.writestr(k, v)
    return b.getvalue()


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _opener(payloads, calls):
    def op(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        calls.append(url)
        return _Resp(payloads[url])
    return op


def test_fetch_assets_sources_only_nasa_and_ofl():
    fa = _fa()
    for a in fa.ASSETS:
        host = _urlparse(a.url).netloc
        assert host in ("assets.science.nasa.gov", "github.com"), a.url
        assert ("NASA" in a.licence and "public domain" in a.licence) or "OFL" in a.licence
    assert {a.name for a in fa.ASSETS} >= {"textures/earth_day.jpg", "textures/earth_night.jpg", "fonts/Inter.woff2",
                                          "fonts/JetBrainsMono.woff2"}
    assert not any("three" in a.url or "npmjs" in a.url for a in fa.ASSETS)


JPEG, WOFF2 = b"\xff\xd8\xff\xe0 jpeg", b"wOF2 font"
OFL_TEXT = b"Copyright x\nThis Font Software is licensed under the SIL Open Font License, Version 1.1.\n"


def _payloads(fa, tag=b""):
    p = {}
    for a in fa.ASSETS:
        if a.member:
            p[a.url] = _zip({"pkg/web/InterVariable.woff2": WOFF2 + b"inter" + tag, "pkg/LICENSE.txt": OFL_TEXT,
                             "fonts/webfonts/JetBrainsMono-Regular.woff2": WOFF2 + b"jbm" + tag, "OFL.txt": OFL_TEXT,
                             "../evil.txt": b"x"})
        else:
            p[a.url] = JPEG + a.name.encode() + tag
    return p


def _quiet(*a):
    pass


def test_fetch_assets_one_url_per_asset_no_fallback():
    fa = _fa()
    assert set(fa.Asset.__dataclass_fields__) == {"name", "url", "licence", "member", "sha256"}
    assert all(isinstance(a.url, str) and a.url.startswith("https://") for a in fa.ASSETS)


def test_fetch_assets_writes_sources_with_sha256(tmp_path):
    fa = _fa()
    calls = []
    res = fa.fetch(tmp_path, opener=_opener(_payloads(fa), calls), log=_quiet)
    assert all(r["status"] == "downloaded" for r in res), res
    src = (tmp_path / "SOURCES.txt").read_text(encoding="utf-8")
    for a in fa.ASSETS:
        data = (tmp_path / a.name).read_bytes()
        assert hashlib.sha256(data).hexdigest() in src and a.url in src
    assert not (tmp_path.parent / "evil.txt").exists() and not list(tmp_path.rglob("evil.txt"))


def test_fetch_assets_resumable(tmp_path):
    fa = _fa()
    calls = []
    op = _opener(_payloads(fa), calls)
    fa.fetch(tmp_path, opener=op, log=_quiet)
    n = len(calls)
    res = fa.fetch(tmp_path, opener=op, log=_quiet)
    assert len(calls) == n and all(r["status"] == "present" for r in res)


def test_fetch_assets_failed_url_stops(tmp_path):
    fa = _fa()
    calls = []

    def op(req, timeout=None):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", None, None)
    with pytest.raises(fa.FetchError) as e:
        fa.fetch(tmp_path, opener=op, log=_quiet)
    assert len(calls) == 1                                   # stops at the first failure, tries nothing else
    assert fa.ASSETS[0].url in str(e.value) and "404" in str(e.value)
    assert fa.main_exit_code(e.value) == 2


def test_fetch_assets_retries_same_url_when_connection_drops(tmp_path, monkeypatch):
    fa = _fa()
    monkeypatch.setattr(fa, "RETRY_WAIT_S", 0)
    a = fa.ASSETS[0]
    calls = []

    def op(req, timeout=None):
        calls.append(req.full_url)
        if len(calls) < 3:
            raise ConnectionResetError("closed by the remote host")
        return _Resp(JPEG)
    assert fa.fetch(tmp_path, [a], opener=op, log=_quiet)[0]["status"] == "downloaded"
    assert calls == [a.url] * 3


def test_fetch_assets_stops_after_last_retry(tmp_path, monkeypatch):
    fa = _fa()
    monkeypatch.setattr(fa, "RETRY_WAIT_S", 0)
    calls = []

    def op(req, timeout=None):
        calls.append(req.full_url)
        raise ConnectionResetError("closed by the remote host")
    with pytest.raises(fa.FetchError, match="tries"):
        fa.fetch(tmp_path, [fa.ASSETS[0]], opener=op, log=_quiet)
    assert calls == [fa.ASSETS[0].url] * fa.TRIES and not (tmp_path / "SOURCES.txt").exists()


def test_fetch_assets_truncated_download_is_never_recorded(tmp_path, monkeypatch):
    fa = _fa()
    monkeypatch.setattr(fa, "RETRY_WAIT_S", 0)

    def op(req, timeout=None):
        r = _Resp(JPEG)
        r.headers = {"Content-Length": str(len(JPEG) + 500)}
        return r
    with pytest.raises(fa.FetchError, match="incomplete"):
        fa.fetch(tmp_path, [fa.ASSETS[0]], opener=op, log=_quiet)
    assert not (tmp_path / "SOURCES.txt").exists() and not list(tmp_path.rglob("*.jpg"))


def test_fetch_assets_html_instead_of_jpeg_stops(tmp_path):
    fa = _fa()
    p = _payloads(fa)
    p[fa.ASSETS[0].url] = b"<!DOCTYPE html><html>moved</html>"
    with pytest.raises(fa.FetchError, match="not a JPEG"):
        fa.fetch(tmp_path, opener=_opener(p, []), log=_quiet)
    assert not (tmp_path / fa.ASSETS[0].name).exists()


def test_fetch_assets_sha256_differs_from_recorded_stops(tmp_path):
    fa = _fa()
    fa.fetch(tmp_path, opener=_opener(_payloads(fa), []), log=_quiet)
    first = fa.ASSETS[0]
    (tmp_path / first.name).unlink()
    with pytest.raises(fa.FetchError, match="SHA-256"):
        fa.fetch(tmp_path, opener=_opener(_payloads(fa, b"changed"), []), log=_quiet)
    assert not (tmp_path / first.name).exists()


def test_fetch_assets_pinned_sha256_mismatch_stops(tmp_path):
    fa = _fa()
    a = fa.Asset("textures/earth_day.jpg", "https://assets.science.nasa.gov/x.jpg", "NASA public domain", None, "0" * 64)
    with pytest.raises(fa.FetchError, match="SHA-256"):
        fa.fetch(tmp_path, [a], opener=_opener({a.url: JPEG}, []), log=_quiet)


# three.js add-ons from the npm package three@0.170.0 (P2-62, user decision 2026-12-11)
import base64  # noqa: E402
import tarfile  # noqa: E402

CORE = b"const t=\"170\";"
JSM = {
    "controls/OrbitControls.js": b"import {\n\tVector3\n} from 'three';\nexport class OrbitControls {}\n",
    "postprocessing/EffectComposer.js": b"import { Clock } from 'three';\nimport { CopyShader } from '../shaders/CopyShader.js';\n"
                                        b"import { ShaderPass } from './ShaderPass.js';\n",
    "postprocessing/ShaderPass.js": b"import { Pass } from './Pass.js';\n",
    "postprocessing/Pass.js": b"import { Mesh } from 'three';\n",
    "postprocessing/RenderPass.js": b"import { Pass } from './Pass.js';\n",
    "postprocessing/UnrealBloomPass.js": b"import { Pass } from './Pass.js';\n"
                                         b"import { LuminosityHighPassShader } from '../shaders/LuminosityHighPassShader.js';\n",
    "postprocessing/OutputPass.js": b"import { OutputShader } from '../shaders/OutputShader.js';\n",
    "shaders/CopyShader.js": b"export const CopyShader = {};\n",
    "shaders/LuminosityHighPassShader.js": b"export const L = {};\n",
    "shaders/OutputShader.js": b"export const O = {};\n",
    "loaders/GLTFLoader.js": b"// not needed by the page\n",
}


def _tgz(files: dict) -> bytes:
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for k, v in files.items():
            ti = tarfile.TarInfo(k)
            ti.size = len(v)
            t.addfile(ti, io.BytesIO(v))
    return b.getvalue()


def _npm(fa, core=CORE, tamper=False, tarball=None):
    files = {"package/build/three.module.min.js": core, "package/LICENSE": b"The MIT License\n\nCopyright three.js authors\n"}
    files |= {f"package/examples/jsm/{k}": v for k, v in JSM.items()}
    tgz = _tgz(files)
    integ = "sha512-" + base64.b64encode(hashlib.sha512(tgz).digest()).decode()
    meta = {"name": "three", "version": "0.170.0", "license": "MIT",
            "dist": {"tarball": tarball or fa.THREE_TARBALL, "integrity": integ}}
    return {fa.THREE_META: json.dumps(meta).encode(), fa.THREE_TARBALL: tgz + (b"x" if tamper else b"")}


def test_three_addons_vendored_with_sha256_and_licence(tmp_path):
    fa = _fa()
    calls = []
    res = fa.fetch_three(tmp_path, opener=_opener(_npm(fa), calls), log=_quiet,
                         core_sha256=hashlib.sha256(CORE).hexdigest())
    add = tmp_path / "addons"
    want = set(JSM) - {"loaders/GLTFLoader.js"}                       # entry points and what they import, only
    assert {p.relative_to(add).as_posix() for p in add.rglob("*.js")} == want and res["files"] == len(want)
    sums = (add / "SHA256SUMS.txt").read_text(encoding="utf-8")
    for k in want:
        assert f"{hashlib.sha256(JSM[k]).hexdigest()}  {k}" in sums
        assert (add / k).read_bytes() == JSM[k]                        # byte-exact, no newline conversion
    assert fa.THREE_TARBALL in sums and "sha512-" in sums
    assert (add / "LICENSE.txt").read_text(encoding="utf-8").startswith("The MIT License")
    assert fa.THREE_TARBALL.startswith("https://registry.npmjs.org/three/-/three-0.170.0.tgz")
    assert fa.THREE_CORE_SHA256 == "08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7"
    calls.clear()
    assert fa.fetch_three(tmp_path, opener=_opener(_npm(fa), calls), log=_quiet,
                          core_sha256=hashlib.sha256(CORE).hexdigest())["status"] == "present" and not calls


def test_three_tarball_integrity_mismatch_stops(tmp_path):
    fa = _fa()
    with pytest.raises(fa.FetchError, match="integrity"):
        fa.fetch_three(tmp_path, opener=_opener(_npm(fa, tamper=True), []), log=_quiet,
                       core_sha256=hashlib.sha256(CORE).hexdigest())
    assert not (tmp_path / "addons").exists()


def test_three_core_differs_from_vendored_stops(tmp_path):
    fa = _fa()
    with pytest.raises(fa.FetchError, match="three.module.min.js"):
        fa.fetch_three(tmp_path, opener=_opener(_npm(fa, core=b"other build"), []), log=_quiet,
                       core_sha256=hashlib.sha256(CORE).hexdigest())
    assert not (tmp_path / "addons").exists()


def test_three_other_tarball_url_refused(tmp_path):
    fa = _fa()
    p = _npm(fa, tarball="https://mirror.example/three-0.170.0.tgz")
    with pytest.raises(fa.FetchError, match="tarball"):
        fa.fetch_three(tmp_path, opener=_opener(p, []), log=_quiet, core_sha256=hashlib.sha256(CORE).hexdigest())


def test_static_serves_vendored_addons(tmp_path, monkeypatch):
    (tmp_path / "postprocessing").mkdir()
    (tmp_path / "postprocessing" / "Pass.js").write_text("x")
    (tmp_path / "LICENSE.txt").write_text("x")
    monkeypatch.setattr(MC, "ADDONS", tmp_path)
    files = MC.static_files()
    assert files["/vendor/addons/postprocessing/Pass.js"] == tmp_path / "postprocessing" / "Pass.js"
    assert "/vendor/addons/LICENSE.txt" not in files


# ------------------------------------------------------------------------------------------- final review fixes
SILENT_TX = {"bench.rx_capture --device": {"sleep_after": 30}, "bench.tx_play": {"sleep_after": 30}}


def test_every_remote_python_is_unbuffered(rig):
    r = rig()
    r.m.run_link("none")
    r.wait("link.chain_check")
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.wait("rf.verdict", timeout=15)
    cmds = [c for c in r.remote(H.pia) + r.remote(H.pib) if " -m bench." in c or " -m trust." in c]
    assert cmds and all("PYTHONUNBUFFERED=1 python3 -m " in c for c in cmds), cmds


def test_tx_state_transmitting_before_start_line(rig):
    r = rig(**SILENT_TX)                      # tx_play output still in its buffer: no "TX start" yet
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    assert r.m.state()["tx"] == "TRANSMITTING"


def test_stop_with_silent_tx_warns_and_stays_unconfirmed(rig, monkeypatch):
    monkeypatch.setattr(MC, "TX_STOP_WAIT_S", 0.5)
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    assert "STOP NOT CONFIRMED" in r.wait("error")[0]["data"]["what"]
    assert r.m.state()["tx"] == "UNCONFIRMED"


def test_unconfirmed_cleared_when_pid_gone(rig, monkeypatch):
    monkeypatch.setattr(MC, "TX_STOP_WAIT_S", 0.5)
    r = rig(**SILENT_TX, **{'echo "alive': {"stdout": ["gone 4242"]}})
    r.m._capture_running = lambda: True
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    r.m.stop()
    assert r.m.state()["tx"] == "UNCONFIRMED"
    assert r.m.check_tx_gone() is True
    assert r.m.state()["tx"] == "IDLE"


def test_stop_during_transmit_check_blocks_tx(rig):
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m._capture_running = lambda: (r.m.stop(), True)[1]          # STOP lands during the pgrep
    with pytest.raises(MC.Refused):
        r.m.transmit(a["arm_id"])
    assert not any("tx_play --device" in c for c in r.remote(H.pib))


def test_double_transmit_spawns_once(rig):
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m._capture_running = lambda: (time.sleep(0.5), True)[1]
    out = []

    def go():
        try:
            r.m.transmit(a["arm_id"])
            out.append("ok")
        except MC.Refused:
            out.append("refused")
    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(out) == ["ok", "refused"]
    time.sleep(0.5)
    assert sum("tx_play --device" in c for c in r.remote(H.pib)) == 1


def test_stop_when_hosts_look_unreachable_still_signals(rig, monkeypatch):
    monkeypatch.setattr(MC, "TX_STOP_WAIT_S", 0.3)
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    for v in r.m.hosts.values():
        v["reachable"] = False
    assert r.m.offline is True
    r.m.stop()
    assert r.signals()[0][0] == H.pib and "-tx.pid" in r.signals()[0][1]


def test_stop_during_arm_starts_no_capture(rig):
    r = rig()
    run = r.m._run

    def run_and_stop(host, cmd, timeout=20.0):
        p = run(host, cmd, timeout)
        if "load_config" in cmd:
            r.m.stop()
        return p
    r.m._run = run_and_stop
    with pytest.raises(MC.Refused):
        r.m.arm("atk_tone", 5, 39444)
    assert not any("rx_capture --device" in c for c in r.remote(H.pia))
    assert r.m.state()["action"] is None and r.m.state()["arm"] is None


def test_release_by_token(rig):
    m = rig().m
    t1 = m._acquire("rf")
    m.stop()
    m._acquire("link:none")
    m._release(t1)                                                  # a late thread of the stopped action
    assert m.state()["action"] == "link:none"


def test_arm_refused_while_tx_play_runs(rig):
    r = rig(**SILENT_TX)
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    with r.m._mu:                                                    # analysis ended, TX still on
        r.m.action, r.m.arm_rec = None, None
    with pytest.raises(MC.Refused, match="tx_play"):
        r.m.arm("atk_tone", 5, 39444)


def test_arm_refused_when_file_longer_than_capture(rig):
    with pytest.raises(MC.Refused, match="longer"):
        rig().m.arm("atk_long", 30, 39444)


def test_relay_dies_after_banner_no_send(rig):
    r = rig(**{"link_net relay": {"stdout": ["relay none: UDP 5600 -> 10.0.0.2:5601"],
                                  "stderr": ["OSError: [WinError 10048] address already in use"], "rc": 1}})
    with pytest.raises(MC.ActionFailed):
        r.m.run_link("none")
    time.sleep(0.3)
    assert not any("link_net send" in c for c in r.remote(H.pib))
    assert r.m.state()["action"] is None


def test_stop_mid_pass_sends_end_to_pia(rig):
    r = rig(**{"link_net relay": {"stdout": RELAY_LINES[:1], "sleep_after": 30}})
    sent = []
    r.m.udp_send = lambda data, addr: sent.append((data, addr))
    r.m.run_link("none")
    r.m.stop()
    assert sent == [(b"END", ("10.0.0.2", 5601))]
    assert any(e["kind"] == "raw" and e["data"].get("interrupted_pass") for e in r.j.since(0))


def test_verdict_says_whether_tx_happened(rig):
    r = rig()
    r.m.arm("atk_tone", 5, 39444)                                  # armed, never transmitted
    assert r.wait("rf.verdict", timeout=15)[0]["data"]["transmitted"] is False


def test_tx_check_endpoint(srv):
    r = srv()
    r.m.tx_unconfirmed = True
    r.m.check_tx_gone = lambda: (setattr(r.m, "tx_unconfirmed", False), True)[1]
    code, body = post(r.url + "/api/tx/check", {})
    assert code == 200 and body["gone"] is True and r.m.state()["tx"] == "IDLE"


def test_arm_refused_while_tx_unconfirmed(rig):
    r = rig()
    r.m.tx_unconfirmed = True
    with pytest.raises(MC.Refused, match="not confirmed"):
        r.m.arm("atk_tone", 5, 39444)


# ------------------------------------------------------------------------------------------- journals worth replaying
def _journal(p, rows):
    p.write_text("".join(json.dumps({"seq": i, "t_pc": t, "src": "server", "kind": k, "data": {}}) + "\n"
                         for i, (t, k) in enumerate(rows, 1)), encoding="utf-8")


def test_recorded_hides_journals_without_any_pass_or_rf_event(tmp_path, monkeypatch):
    _journal(tmp_path / "empty.jsonl", [("2026-12-11T13:22:17.843Z", "raw"), ("2026-12-11T13:30:27.094Z", "raw")])
    _journal(tmp_path / "pass.jsonl", [("2026-12-11T13:22:17.843Z", "link.pass_started")])
    _journal(tmp_path / "rf.jsonl", [("2026-12-11T13:22:17.843Z", "rf.armed")])
    monkeypatch.setitem(MC.RECORDED, "mission", (tmp_path, MC.RECORDED["mission"][1]))
    names = [n for n in MC.recorded_files() if n.startswith("mission/")]
    assert names == ["mission/pass.jsonl", "mission/rf.jsonl"]


def test_journal_replay_shortens_idle_gaps(tmp_path):
    p = tmp_path / "j.jsonl"
    _journal(p, [("2026-12-11T13:00:00.000Z", "raw"), ("2026-12-11T13:00:01.500Z", "link.pass_started"),
                 ("2026-12-11T13:20:00.000Z", "link.pass_started"), ("2026-12-11T13:20:00.250Z", "raw")])
    assert [e[0] for e in MC.offline_events(p)] == [0.0, 1.5, 1.5 + MC.MAX_REPLAY_GAP_S, 1.75 + MC.MAX_REPLAY_GAP_S]


# ------------------------------------------------------------------------------------------- slow .local names (Windows)
def _dns(table, calls):
    def f(name, port, family=0, type=0):
        calls.append(name)
        if name not in table:
            raise OSError("unknown host")
        return [(family, type, 6, "", (table[name], port))]
    return f


def test_local_names_resolved_once_then_reused(rig):
    r = rig()
    calls = []
    r.m.resolve_hosts(_dns({"a.local": "10.0.0.2", "b.local": "10.0.0.3"}, calls))
    assert sorted(calls) == ["a.local", "b.local"]
    r.m._run(H.pib, "true")
    argv = r.argvs()[-1]
    assert "HostName=10.0.0.3" in argv and "HostKeyAlias=b.local" in argv      # host key still checked under its name
    assert argv[-2:] == [H.pib, "cd ~/gl && true"] and len(calls) == 2
    assert not any("StrictHostKeyChecking" in x for x in argv)


def test_unresolved_or_plain_hosts_left_to_ssh(rig):
    r = rig()
    r.m.resolve_hosts(_dns({}, []))
    r.m._run(H.pia, "true")
    assert not any("HostName=" in x for x in r.argvs()[-1])
    assert MC.local_name("pi@10.0.0.2") is None and MC.local_name("bench-pi") is None
    assert MC.local_name("pia@a.local") == "a.local"


def test_copy_uses_the_resolved_address(rig):
    r = rig()
    r.m.resolve_hosts(_dns({"a.local": "10.0.0.2", "b.local": "10.0.0.3"}, []))
    r.m.arm("atk_tone", 5, 39444)
    r.wait("rf.verdict", timeout=15)
    scp = next(a for a in r.argvs() if "-r" in a and any(x.startswith(H.pia + ":") for x in a))
    assert "HostName=10.0.0.2" in scp and "HostKeyAlias=a.local" in scp


def test_unreachable_host_is_resolved_again(rig):
    r = rig(**{"true": {"rc": 255, "stderr": ["timed out"]}})
    calls = []
    r.m.resolve_hosts(_dns({"a.local": "10.0.0.2", "b.local": "10.0.0.3"}, calls))
    r.m.probe_hosts()                                                 # the phone may have given new addresses
    assert calls.count("a.local") == 2 and calls.count("b.local") == 2


def test_stop_waits_longer_than_a_slow_name_lookup():
    assert MC.PID_CMD_TIMEOUT_S >= 20                                 # 12 s per ssh measured on 2026-12-11


# ------------------------------------------------------------------------------------------- Ctrl-C (2026-12-11 14:16 UTC)
def test_ssh_cut_locally_is_not_a_remote_end(rig):
    """Ctrl-C killed ssh with exit code 4294967295 (-1): the Pi process was still there and must get its signal."""
    r = rig(**{"bench.rx_capture --device": {"sleep_after": 30}, "bench.tx_play": {"rc": -1}})
    a = r.m.arm("atk_tone", 5, 39444)
    r.m.transmit(a["arm_id"])
    tx = r.m.children["tx"]
    assert tx.done.wait(10)
    assert tx.remote_ended() is False
    r.wait("error")
    assert r.m.state()["tx"] == "UNCONFIRMED"
    r.m.stop()
    assert any(h == H.pib and "-tx.pid" in c for h, c in r.signals())


@pytest.mark.parametrize("rc,lost", [(0, False), (1, False), (130, False), (255, True), (4294967295, True),
                                     (3221225786, True), (-15, True), (None, True)])
def test_exit_codes_that_prove_nothing_about_the_pi(rc, lost):
    assert MC.ssh_lost(rc) is lost


def test_shutdown_signals_the_receiver_after_its_ssh_was_cut(rig):
    r = rig(**{"link_net recv": {"stdout": ["pia: listening on UDP 5601"], "sleep_after": 1, "rc": -1}})
    r.m.ensure_receiver()
    assert r.m.children["recv"].done.wait(10)
    r.m.shutdown()
    assert any(h == H.pia and "-recv.pid" in c for h, c in r.signals())


def test_children_do_not_get_the_console_ctrl_c(monkeypatch):
    import subprocess
    seen = {}
    real = subprocess.Popen

    def popen(*a, **k):
        seen.update(k)
        return real(*a, **k)
    monkeypatch.setattr(MC.subprocess, "Popen", popen)
    MC.Child([sys.executable, "-c", "pass"], lambda s: None).done.wait(10)
    if sys.platform == "win32":
        assert seen["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert seen["start_new_session"] is True


def test_pass_without_summary_is_an_error(rig):
    """14:20 UTC: a receiver left by an earlier page died at the first frame, and the page only kept waiting."""
    r = rig(**{"tail -n0 -F": {"stdout": [], "sleep_after": 30}})
    r.m.run_link("none")
    e = r.wait("error", timeout=20)
    e = e[-1] if isinstance(e, list) else e
    assert "no pass summary" in json.dumps(e)
