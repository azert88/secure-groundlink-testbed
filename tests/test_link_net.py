"""bench/link_net: signed link over UDP on 127.0.0.1 only (no external network, no radio), the 5 relay scenarios."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from bench import link_net as N
from bench.link_signed import SAMPLE_FRAMES_CSV, load_frames

FRAMES = load_frames(14932721, table=SAMPLE_FRAMES_CSV)          # 16 frames, as on 2026-12-10
quiet = lambda *_: None  # noqa: E731


def run_passes(tmp: Path, scenarios: list[str]) -> list[dict]:
    key = bytes(range(32))
    rx_sock = N.udp(("127.0.0.1", 0), timeout=30)
    pia = ("127.0.0.1", rx_sock.getsockname()[1])
    res: dict = {}
    t = threading.Thread(target=lambda: res.update(s=N.recv(key, tmp / "pia_state", rx_sock, tmp / "pia",
                                                            passes=len(scenarios), out=quiet)))
    t.start()
    for sc in scenarios:
        relay_sock = N.udp(("127.0.0.1", 0), timeout=30)
        pc = ("127.0.0.1", relay_sock.getsockname()[1])
        r = threading.Thread(target=N.relay, args=(sc, relay_sock, pia, tmp / "pc"), kwargs={"out": quiet})
        r.start()
        N.send(key, tmp / "pib_state", FRAMES, pc, period_s=0.005, out=quiet)
        r.join(30)
        relay_sock.close()
    t.join(60)
    rx_sock.close()
    assert not t.is_alive()
    return res["s"]


@pytest.mark.parametrize("scenario, expected", [
    ("none", {"received": 16, "accepted": 16, "missing": 0, "rejected": {}}),
    ("replay", {"received": 19, "accepted": 16, "missing": 0, "rejected": {"replay": 3}}),
    ("modify", {"received": 17, "accepted": 16, "missing": 0, "rejected": {"bad_tag": 1}}),
    ("drop", {"received": 14, "accepted": 14, "missing": 2, "rejected": {}}),
])
def test_scenario(tmp_path, scenario, expected):
    assert run_passes(tmp_path, [scenario]) == [expected]


def test_oldpass_rollback_and_logs(tmp_path):
    s = run_passes(tmp_path, ["none", "oldpass"])
    assert s[1] == {"received": 32, "accepted": 16, "missing": 0, "rejected": {"rollback": 16}}
    rows = [json.loads(l) for l in (tmp_path / "pia" / "pia_rx.jsonl").read_text(encoding="utf-8").splitlines()]
    env = [r for r in rows if "verdict" in r]
    assert [r["epoch"] for r in env if r["verdict"] == "rollback"] == [0] * 16        # earlier pass = epoch 0
    assert {r["epoch"] for r in env if r["accepted"]} == {0, 1}
    assert sum("pass_summary" in r for r in rows) == 2
    assert len(list((tmp_path / "pc").glob("pc_relay_*.jsonl"))) == 2


def test_oldpass_without_earlier_pass_refused(tmp_path):
    with pytest.raises(SystemExit):
        N.relay("oldpass", N.udp(("127.0.0.1", 0), timeout=1), ("127.0.0.1", 9), tmp_path, out=quiet)


def test_key_must_be_32_bytes(tmp_path):
    p = tmp_path / "k.key"
    with pytest.raises(SystemExit):
        N.load_key(p)                                   # missing
    p.write_bytes(b"x" * 31)
    with pytest.raises(SystemExit):
        N.load_key(p)
    q = tmp_path / "new.key"
    assert len(N.load_key(q, create=True)) == 32 and q.stat().st_size == 32
    with pytest.raises(SystemExit):
        N.main(["recv", "--key", str(p), "--port-pia", "0"])


def test_forge_keeps_header_and_tag():
    from trust.envelope import HEADER, Sealer
    e = Sealer(bytes(16), bytes(32)).seal(bytes(256), 0)
    f = N.forge(e)
    assert len(f) == len(e) and f[:HEADER.size] == e[:HEADER.size] and f[-32:] == e[-32:] and f != e


def test_no_pluto_import():
    import subprocess, sys
    code = "import sys, bench.link_net; print([m for m in sys.modules if m in ('bench.pluto','bench.tx_play','adi','iio')])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         cwd=Path(__file__).resolve().parents[1])
    assert out.stdout.strip() == "[]"
