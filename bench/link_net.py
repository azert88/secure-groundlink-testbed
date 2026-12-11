"""Mode B signed link over a network (UDP), NO RADIO: satellite Pi (pib) -> PC (relay / attacker) -> station Pi (pia).

The trust layer is the one of bench/link_signed.py (per-frame HMAC envelope, per-pass session key, epoch state,
resync gap policy), carried by UDP datagrams instead of the 2-FSK PHY. Nothing here opens a Pluto or transmits RF.
Same logic as the inline procedure B run on 2026-12-10 (docs/BENCH_LOG.md, decision P2-51), with addresses, ports and
key as options.

  pia (start first, keep running):  python -m bench.link_net recv  --port-pia 5601
  PC  (once per scenario):          python -m bench.link_net relay --scenario none --pia-ip <pia> --port-pc 5600 --port-pia 5601
  pib (after the relay):            python -m bench.link_net send  --pc-ip <PC> --port-pc 5600 [--create-key]

Scenarios injected by the relay (16 frames of the sample pass 14932721):
  none     forward unchanged                                    -> 16 accepted
  replay   after frame 9, re-send frames 4, 5, 6                -> replay 3
  modify   before frame 8, one copy with a body byte changed, tag kept -> bad_tag 1, 16 accepted
  drop     frames 6 and 7 not forwarded                         -> 0 rejections, 2 missing (resync)
  oldpass  live pass, then the previous pass (pc_pass_last.bin) -> rollback 16
Key: --key (default keys/private/link_bench.key, git-ignored), exactly 32 bytes, the same file on pib and pia; refused
otherwise. `send --create-key` creates it on pib if missing (never printed); copying it to pia is the operator's act.
Security, on by default: `send` stamps the sealing time and ends each pass with a marker; `recv` rejects envelopes
more than --max-age-s (300) from its clock (keep both Pi clocks synchronised) and refuses to start without its replay
state unless --init-state (first run only). Optional: `send --sign-key` / `recv --source-pub` (source signature),
`recv --allow-from <PC address>`.
Logs (out/bench_link/): pib_send.log (stdout), pc_relay_<scenario>_<local time, ms>.jsonl, pc_pass_last.bin,
pia_rx.jsonl (one line per envelope, plus one {"pass_summary": ...} line per pass).
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from bench.link_signed import (NORAD, SAMPLE_FRAMES_CSV, Receiver, Sender, fmt_row, load_frames,  # noqa: E402
                               parse, summary)
from trust import provlog  # noqa: E402
from trust import pass_end  # noqa: E402
from trust.envelope import HEADER, TAG_LEN, read_stream, write_stream  # noqa: E402
from trust.manifest import read_secret, write_secret  # noqa: E402
from trust.session_keys import EpochState, epoch_of, new_master_key  # noqa: E402

DEFAULT_KEY = Path("keys/private/link_bench.key")
OUT = Path("out/bench_link")
END = b"END"
SCENARIOS = ("none", "replay", "modify", "drop", "oldpass")
# Expected receiver outcome per scenario for one 16-frame pass (docstring above; tests/test_link_net.py).
EXPECTED = {"none": {}, "replay": {"replay": 3}, "modify": {"bad_tag": 1}, "drop": {}, "oldpass": {"rollback": 16}}
EXPECTED_MISSING = {"drop": 2}
# Same attack as the simulated scenario of bench/link_attacks.py (used for titles and texts in the demo UI).
SIM_EQUIVALENT = {"none": "clean", "replay": "b", "modify": "c", "drop": "d", "oldpass": "a"}
MAX_DATAGRAM = 4096
MAX_ROWS = 10_000                      # a pass that never ends is summarised and cleared, so memory stays bounded


def load_key(path: Path, create: bool = False) -> bytes:
    path = Path(path)
    if not path.exists() and create:
        write_secret(path, new_master_key())
    if not path.exists():
        raise SystemExit(f"{path}: key missing (create it on pib with `send --create-key`, then copy it to pia)")
    key = read_secret(path)
    if len(key) != 32:
        raise SystemExit(f"{path}: key must be exactly 32 bytes, found {len(key)}: refusing to start")
    return key


def udp(bind: tuple[str, int] | None = None, timeout: float | None = None) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if bind is not None:
        s.bind(bind)
    s.settimeout(timeout)
    return s


def forge(env: bytes) -> bytes:
    """Change one byte of the frame body, keep header and tag (as bench/link_attacks.forge)."""
    k = HEADER.size + 10
    return env[:k] + bytes([env[k] ^ 0x5A]) + env[k + 1:]


# ------------------------------------------------------------------------------------------- pib
def send(key: bytes, state_dir: Path, frames: list[tuple[int, bytes]], dest: tuple[str, int], period_s: float = 1.0,
         sock: socket.socket | None = None, out=print, close: bool = False, sign_key=None,
         live: bool = False) -> list[bytes]:
    """One new pass (next epoch): seal every frame and send it to the relay, then END."""
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    envs = Sender(key, EpochState(Path(state_dir) / "sender_epoch.json"), NORAD).seal_pass(
        frames, close=close, sign_key=sign_key, live=live)
    sk = sock or udp()
    for e in envs:
        sk.sendto(e, dest)
        h = parse(e)
        out(json.dumps({"utc": time.strftime("%H:%M:%S"), "counter": h[2], "epoch": epoch_of(h[1]), "bytes": len(e)}))
        time.sleep(period_s)
    sk.sendto(END, dest)
    out(f"pass sent: {len(envs)} envelopes")
    return envs


# ------------------------------------------------------------------------------------------- PC
def relay(scenario: str, sock: socket.socket, dest: tuple[str, int], out_dir: Path = OUT, tx: socket.socket | None = None,
          out=print) -> list[dict]:
    """Forward one pass from pib to pia, injecting the scenario; ends after the pass's END. Returns the log records."""
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario is one of {SCENARIOS}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last = out_dir / "pc_pass_last.bin"
    old = read_stream(last) if scenario == "oldpass" and last.exists() else []
    if scenario == "oldpass" and not old:
        raise SystemExit("oldpass needs an earlier pass (pc_pass_last.bin): run another scenario first")
    tx = tx or udp()
    recs = []
    now = time.time()                                    # local time + milliseconds: one file per pass, sortable
    name = f"pc_relay_{scenario}_{time.strftime('%Y%m%dT%H%M%S', time.localtime(now))}{int(now * 1000) % 1000:03d}.jsonl"
    with open(out_dir / name, "w", encoding="utf-8") as log:
        def note(action: str, b: bytes | None = None) -> None:
            ctr = HEADER.unpack(b[:HEADER.size])[2] if b is not None and len(b) >= HEADER.size else None
            rec = {"t": round(time.time(), 3), "action": action, "counter": ctr}
            recs.append(rec)
            log.write(json.dumps(rec) + "\n")
            log.flush()
            out(json.dumps(rec))

        def fwd(b: bytes, action: str) -> None:
            tx.sendto(b, dest)
            note(action, b)

        seen: list[bytes] = []
        while True:
            b, _ = sock.recvfrom(MAX_DATAGRAM)
            if b == END:
                for e in old:
                    fwd(e, "ATTACK replay of the earlier pass")
                tx.sendto(END, dest)
                write_stream(last, seen)
                note(f"end of pass: {len(seen)} envelopes from pib")
                return recs
            if pass_end.is_end(b[HEADER.size:-TAG_LEN]):     # forwarded, but not one of the frames the attacks count
                fwd(b, "forwarded")
                continue
            i = len(seen)
            seen.append(b)
            if scenario == "drop" and i in (6, 7):
                note("ATTACK dropped", b)
                continue
            if scenario == "modify" and i == 8:
                fwd(forge(b), "ATTACK modified frame, tag kept")
            fwd(b, "forwarded")
            if scenario == "replay" and i == 9:
                for j in (4, 5, 6):
                    fwd(seen[j], "ATTACK replay inside the pass")


# ------------------------------------------------------------------------------------------- pia
def recv(key: bytes, state_dir: Path, sock: socket.socket, out_dir: Path = OUT, passes: int = 0,
         gap_policy: str = "resync", out=print, max_age_s: float | None = None, source_pub=None,
         allow_from: str | None = None) -> list[dict]:
    """Verify every envelope; one log line per envelope and one summary per pass. passes=0: run until stopped."""
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    rx = Receiver(key, EpochState(Path(state_dir) / "receiver_epoch.json"), NORAD, gap_policy,
                  max_age_s=max_age_s, source_pub=source_pub)
    rows, done, t0 = [], [], time.time()
    path = Path(out_dir) / "pia_rx.jsonl"
    head = provlog.head(path)
    with open(path, "a", encoding="utf-8") as log:
        def record(rec: dict) -> None:                 # every line is chained: python -m trust.provlog
            nonlocal head
            rec = provlog.chain(key, head, rec)
            head = rec["mac"]
            log.write(json.dumps(rec) + "\n")
            log.flush()

        out(f"pia: listening on UDP {sock.getsockname()[1]}")
        while not passes or len(done) < passes:
            b, src = sock.recvfrom(MAX_DATAGRAM)
            if allow_from and src[0] != allow_from:
                continue
            if b == END or len(rows) >= MAX_ROWS:
                s = summary(rows)
                end = next((x for x in rows if x["verdict"] == "end"), None)
                line = {"pass_summary": s, "complete": bool(end and end["complete"]),
                        "source_signature": end["source_signature"] if end else None}
                record(line)
                out(json.dumps(line))
                done.append(s)
                rows = []
                if b == END:
                    continue
            a = time.perf_counter_ns()
            try:
                r = rx.receive(b)
            except Exception as e:                     # noqa: BLE001 - one bad packet must not stop the station
                out(f"pia: packet from {src[0]} dropped ({type(e).__name__})")
                continue
            us = (time.perf_counter_ns() - a) / 1000
            r = {"rx_s": round(time.time() - t0, 3), **r, "verify_us": round(us, 1), "from": src[0]}
            rows.append(r)
            record({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **r})
            out(fmt_row(r))
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Signed link over UDP, no radio: send (pib), relay (PC), recv (pia)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send", help="pib: seal one pass and send it to the PC relay")
    s.add_argument("--pc-ip", required=True)
    s.add_argument("--port-pc", type=int, default=5600)
    s.add_argument("--period", type=float, default=1.0, help="seconds between frames")
    s.add_argument("--obs", type=int, default=14932721)
    s.add_argument("--frames-table", default=str(SAMPLE_FRAMES_CSV))
    s.add_argument("--create-key", action="store_true", help="create the 32-byte key if missing (pib only)")
    s.add_argument("--sign-key", default=None, help="Ed25519 private key (PEM) to sign the end of each pass")
    r = sub.add_parser("relay", help="PC: forward pib -> pia and inject one scenario")
    r.add_argument("--scenario", choices=SCENARIOS, required=True)
    r.add_argument("--pia-ip", required=True)
    r.add_argument("--port-pc", type=int, default=5600, help="UDP port the relay listens on")
    r.add_argument("--port-pia", type=int, default=5601)
    r.add_argument("--bind", default="0.0.0.0")
    v = sub.add_parser("recv", help="pia: verify the envelopes")
    v.add_argument("--port-pia", type=int, default=5601)
    v.add_argument("--bind", default="0.0.0.0")
    v.add_argument("--passes", type=int, default=0, help="stop after N passes (0: run until Ctrl-C)")
    v.add_argument("--max-age-s", type=float, default=300.0, help="reject envelopes older / newer than this (0: off)")
    v.add_argument("--init-state", action="store_true", help="first run only: start with an empty replay state")
    v.add_argument("--source-pub", default=None, help="Ed25519 public key (PEM): require signed ends of pass")
    v.add_argument("--allow-from", default=None, help="only read datagrams from this IP (the relay)")
    for p in (s, v):
        p.add_argument("--key", default=str(DEFAULT_KEY))
        p.add_argument("--state-dir", default=str(OUT / "net_state"))
    for p in (s, r, v):
        p.add_argument("--out-dir", default=str(OUT))
    a = ap.parse_args(argv)
    say = lambda m: print(m, flush=True)  # noqa: E731
    try:
        if a.cmd == "send":
            key = load_key(Path(a.key), a.create_key)
            send(key, Path(a.state_dir), load_frames(a.obs, table=Path(a.frames_table)), (a.pc_ip, a.port_pc), a.period,
                 out=say, close=True, live=True,
                 sign_key=pass_end.load_private(a.sign_key) if a.sign_key else None)
        elif a.cmd == "relay":
            say(f"relay {a.scenario}: UDP {a.port_pc} -> {a.pia_ip}:{a.port_pia}")
            relay(a.scenario, udp((a.bind, a.port_pc)), (a.pia_ip, a.port_pia), Path(a.out_dir), out=say)
        else:
            key = load_key(Path(a.key))
            state = Path(a.state_dir) / "receiver_epoch.json"
            if not state.exists() and not a.init_state:
                raise SystemExit(f"{state}: no replay state. First run: add --init-state. Otherwise it was deleted: "
                                 "old passes would be accepted again, so change the key first")
            recv(key, Path(a.state_dir), udp((a.bind, a.port_pia)), Path(a.out_dir), a.passes, out=say,
                 max_age_s=a.max_age_s or None, allow_from=a.allow_from,
                 source_pub=pass_end.load_public(a.source_pub) if a.source_pub else None)
    except KeyboardInterrupt:
        say("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
