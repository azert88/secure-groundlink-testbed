"""Mission control: live demo-day dashboard of the bench (decision P2-62). PC only, bound to 127.0.0.1.

    python -m demo.mission --pia pia@medayouba.local --pib pib@medayoubb.local --pia-ip <ip> --pc-ip <ip>
    python -m demo.mission --offline                      (no Pis: replays recorded sessions)

then open http://127.0.0.1:8766/ (add ?present=1 on the projector).

It drives the existing bench tools through the system ssh / scp (BatchMode, 5 s connect timeout), parses every line
they print into typed events, journals them to out/mission/<utc>.jsonl and streams them to the page over SSE:
  network signed link (no radio)  pia: bench.link_net recv + tail of out/bench_link/pia_rx.jsonl,
                                  PC: bench.link_net relay --scenario X, pib: bench.link_net send
  RF chain                        pia: bench.rx_capture -> bench.iq_to_satnogs, scp -> PC: detect/run.py
  TX (operator click only)        pib: bench.tx_play --device satellite --iq <file> --transmit --no-attenuator-ack
The page never sends a gain and never passes --i-have-30db-attenuation: the gain is the one of pib's
bench/config.yaml, capped by bench/safety.py, and tx_play reads it back. TX is refused unless pib's config says
tx_mode software_limited with no_antenna true. STOP sends SIGINT to tx_play (gain reset in its finally) then to
rx_capture, then kills local children. demo/server.py (read-only demo, P2-47) stays the plan B.
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
import queue
import secrets
import socket
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------------------------------- events
KINDS = frozenset({
    "link.pass_started", "link.forwarded", "link.injected", "link.dropped", "link.verdict", "link.pass_summary",
    "link.chain_check", "rf.armed", "rf.capture_started", "rf.tx_started", "rf.tx_stopped", "rf.capture_done",
    "rf.stage", "rf.verdict", "host.status", "error", "raw"})
JOURNAL_MEMORY = 5000                    # events kept in memory for SSE clients that reconnect (?since=<seq>)


def utc_iso(t: float | None = None) -> str:
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t * 1000) % 1000:03d}Z"


class Journal:
    """Numbered events: appended to a JSON-lines file (replayable later) and pushed to every subscriber queue."""

    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._seq = 0
        self._mem: list[dict] = []
        self._subs: list[queue.Queue] = []
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, src: str, kind: str, data: dict) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown event kind {kind!r}")
        with self._lock:
            self._seq += 1
            ev = {"seq": self._seq, "t_pc": utc_iso(), "src": src, "kind": kind, "data": data}
            if self.path:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(ev, default=str) + "\n")
            self._mem.append(ev)
            del self._mem[:-JOURNAL_MEMORY]
            for q in self._subs:
                q.put(ev)
        return ev

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def since(self, seq: int) -> list[dict]:
        with self._lock:
            return [e for e in self._mem if e["seq"] > seq]


def _raw(line: str) -> tuple[str, dict]:
    return "raw", {"line": line}


def _json_obj(line: str) -> dict | None:
    try:
        v = json.loads(line)
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def parse_relay(line: str) -> tuple[str, dict]:
    """One stdout line of `bench.link_net relay` ({"t", "action", "counter"} per envelope)."""
    rec = _json_obj(line)
    if rec is None or "action" not in rec:
        return ("raw", rec) if rec is not None else _raw(line)
    a = str(rec["action"])
    if a == "forwarded":
        return "link.forwarded", rec
    if a.startswith("ATTACK dropped"):
        return "link.dropped", rec
    if a.startswith("ATTACK"):
        return "link.injected", rec
    return "raw", rec


def parse_pia(line: str) -> tuple[str, dict]:
    """One line of pia's out/bench_link/pia_rx.jsonl (one per envelope, one {"pass_summary": ...} per pass)."""
    rec = _json_obj(line)
    if rec is None:
        return _raw(line)
    if "pass_summary" in rec:
        return "link.pass_summary", rec
    if "verdict" in rec:
        return "link.verdict", rec
    return "raw", rec


_TX_START = re.compile(r"TX start (\S+) \((\d+) s in file\), gain read back (-?[\d.]+) dB")
_TX_STOP = re.compile(r"TX stop (\S+) \(([^)]*)\)")
_RX_DONE = re.compile(r"(.+): ([\d.]+) s recorded in ([\d.]+) s(.*)")


def parse_tx(line: str) -> tuple[str, dict]:
    """bench.tx_play prints 'TX start ... gain read back X dB' and 'TX stop ... (status)'."""
    m = _TX_START.search(line)
    if m:
        return "rf.tx_started", {"time": m[1], "file_s": int(m[2]), "gain_readback_db": float(m[3]), "line": line}
    m = _TX_STOP.search(line)
    if m:
        return "rf.tx_stopped", {"time": m[1], "status": m[2], "line": line}
    rec = _json_obj(line)
    return ("raw", rec) if rec is not None else _raw(line)


def parse_rx_capture(line: str) -> tuple[str, dict]:
    """bench.rx_capture prints '<data file>: N s recorded in W s[flag]' when it ends."""
    m = _RX_DONE.fullmatch(line.strip())
    if m:
        return "rf.capture_done", {"file": m[1], "seconds": float(m[2]), "wall_s": float(m[3]),
                                   "note": m[4].strip() or None, "line": line}
    rec = _json_obj(line)
    return ("raw", rec) if rec is not None else _raw(line)


# ------------------------------------------------------------------------------------------- commands
SAMPLE_RATE = 528000                     # bench/config.yaml rf.sample_rate; tx_play refuses any other IQ rate
TX_RATE_MESSAGE = "IQ sample rate differs from bench/config.yaml"           # tx_play's own refusal, verbatim
NORADS = {39444: "FUNCUBE-1 (BPSK 1k2)", 25397: "TECHSAT 1B (FSK 9k6)"}
_NAME = re.compile(r"[A-Za-z0-9_.-]+")


@dataclass
class Hosts:
    pia: str
    pib: str
    pia_ip: str
    pc_ip: str
    remote_dir: str = "~/gl"
    py: str = "python3"


def ssh_argv(ssh: list[str], host: str, remote_dir: str, cmd: str) -> list[str]:
    """Non-interactive ssh (never asks for a password) running cmd in the bench folder on host."""
    return [*ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", host, f"cd {remote_dir} && {cmd}"]


def local_name(host: str) -> str | None:
    """The .local name in user@host, else None. Windows needs about 11 s to resolve one (measured 2026-12-11), on
    every ssh: these are resolved once and reused (Mission.resolve_hosts). Other names are left to ssh."""
    name = host.rsplit("@", 1)[-1]
    return name if name.lower().endswith(".local") else None


def iq_stem(name: str) -> str:
    for ext in (".sigmf-meta", ".sigmf-data"):
        if name.endswith(ext):
            return name[:-len(ext)]
    return name


def rpy(h: Hosts) -> str:
    """Remote python, unbuffered: bench scripts print without flush, and through ssh their stdout is a pipe (block
    buffered), so 'TX start' / 'TX stop' would otherwise reach the PC only when the script exits."""
    return f"PYTHONUNBUFFERED=1 {h.py}"


def tx_command(h: Hosts, name: str) -> str:
    """The only TX command this program builds. No gain option: tx_play takes pib's config gain (capped at -40 dB in
    software_limited mode by bench/safety.py) and reads it back before any buffer."""
    return (f"{rpy(h)} -m bench.tx_play --device satellite --iq out/bench/{iq_stem(name)} "
            "--transmit --no-attenuator-ack")


# pib's own config loader, so the values shown are the ones tx_play will use (no YAML parser needed on the PC)
CONFIG_PROBE = ('-c \'import json; from bench.safety import load_config, tx_mode; c = load_config("bench/config.yaml"); '
                's = c["safety"]; print(json.dumps({"tx_mode": tx_mode(c), "no_antenna": s.get("no_antenna"), '
                '"declared_attenuation_db": s.get("declared_attenuation_db"), "tx_gain_db": s.get("tx_gain_db"), '
                '"center_hz": c["rf"]["center_hz"], "sample_rate": c["rf"]["sample_rate"]}))\'')
ATTACK_LIST_PROBE = ('-c \'import json, glob, os; d = lambda m: m[:-4] + "data"; '
                     'r = lambda m: json.load(open(m)).get("global", {}).get("core:sample_rate"); '
                     'print(json.dumps([{"name": os.path.basename(m)[:-11], "sample_rate": r(m), '
                     '"bytes": os.path.getsize(d(m)) if os.path.exists(d(m)) else None} '
                     'for m in sorted(glob.glob("out/bench/*.sigmf-meta"))]))\'')


def check_tx_config(cfg: dict) -> str | None:
    """None if pib's config is the mode this page drives (software_limited, no antenna), else why TX is refused."""
    if cfg.get("tx_mode") != "software_limited":
        return (f"pib bench/config.yaml safety.tx_mode is {cfg.get('tx_mode')!r}, not 'software_limited': this page "
                "only drives the software-limited mode (P2-42). Run tx_play by hand in the attenuated mode.")
    if cfg.get("no_antenna") is not True:
        return ("pib bench/config.yaml safety.no_antenna is not true: check that no Pluto port has an antenna, "
                "then set it on pib. TX refused.")
    return None


def safe_name(name: str, listed: set[str]) -> str:
    """An attack recording name as listed on pib: plain file name, never a path, never held-out data."""
    if not _NAME.fullmatch(name or "") or name.strip(".") == "" or "holdout" in name.lower() or name not in listed:
        raise ValueError(f"refused file name {name!r}: pick one of the recordings listed from pib's out/bench/")
    return name


def safe_local(path: Path, allowed: tuple[Path, ...]) -> Path:
    p = Path(path).resolve()
    if (ROOT / "data" / "holdout_p2").resolve() in (p, *p.parents):
        raise ValueError("data/holdout_p2 is never read by this program")
    if not any(a.resolve() in (p, *p.parents) for a in allowed):
        raise ValueError(f"{path}: outside the allowed folders")
    return p


def attack_files(probe_stdout: str) -> list[dict]:
    """Output of ATTACK_LIST_PROBE -> name, sample rate, duration (interleaved int16 I/Q: 4 bytes per sample)."""
    out = []
    for f in json.loads(probe_stdout.strip().splitlines()[-1]):
        rate, size = f.get("sample_rate"), f.get("bytes")
        out.append({"name": f["name"], "sample_rate": rate,
                    "duration_s": round(size / 4 / rate, 1) if rate and size is not None else None,
                    "rate_ok": rate is not None and float(rate) == SAMPLE_RATE})
    return out


# ------------------------------------------------------------------------------------------- orchestrator
# Expected outcome of one 16-frame pass per relay scenario: copy of bench.link_net.EXPECTED / EXPECTED_MISSING
# (tests/test_mission.py checks they are equal), kept here so the server does not import the bench code.
EXPECTED = {"none": {}, "replay": {"replay": 3}, "modify": {"bad_tag": 1}, "drop": {}, "oldpass": {"rollback": 16}}
EXPECTED_MISSING = {"drop": 2}
EXPECTED_TEXT = {"none": "16 accepted", "replay": "replay 3", "modify": "bad_tag 1, 16 accepted",
                 "drop": "0 rejections, 2 missing (resync)", "oldpass": "rollback 16"}
SCENARIOS = tuple(EXPECTED)
PORT_PC, PORT_PIA = 5600, 5601
ARM_MAX_AGE_S = 120
PID_WAIT_S = 2.0                         # STOP right after a start: wait this long for the PID file to appear
NEVER_STARTED_S = 5.0                    # no PID file this long after our ssh ended: the process was never launched
PID_CMD_TIMEOUT_S = 20                   # one signal / check on a Pi; above a slow .local lookup (about 12 s)
TX_STOP_WAIT_S = 5.0                     # STOP waits this long for tx_play's "TX stop" line (gain reset done)
PIA_LOG = "out/bench_link/pia_rx.jsonl"
STDERR_TAIL = 20


HIDDEN = {"armed_at", "token"}          # arm fields never sent to the page
END_DATAGRAM = b"END"                   # bench.link_net's end-of-pass datagram


def _udp_send(data: bytes, addr: tuple[str, int]) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, addr)


class Busy(RuntimeError):
    """Another action is running (one action at a time)."""


class Refused(RuntimeError):
    """The request is valid but not allowed now (offline, no arm, expired arm, unsafe config...)."""


class ActionFailed(RuntimeError):
    """A child process failed; the error event carries its stderr tail."""


PROCESS = {"tx": "bench.tx_play", "capture": "bench.rx_capture", "iq": "bench.iq_to_satnogs",
           "send": "bench.link_net send"}
STOP_WHY = {"nofile": "PID unknown (no PID file)", "unknown": "PID unknown (unreadable PID file)",
            "noanswer": "the Pi did not answer", "alive": "unexpected answer"}
PID_DIR = "out/mission/pid"             # on the Pi, under the bench folder: one file per process this page starts


def pid_path(tag: str) -> str:
    return f"{PID_DIR}/{tag}.pid"


def launch(tag: str, cmd: str) -> str:
    """Remote command that records its PID, then becomes `cmd` (exec keeps the PID). MCRUN=<tag> stays readable in
    /proc/PID/environ, so STOP can tell this process from any other that later gets the same PID."""
    return f"mkdir -p {PID_DIR} && echo $$ > {pid_path(tag)} && exec env MCRUN={tag} {cmd}"


def _pid_script(tag: str, action: str) -> str:
    """Read our PID file, check that this PID still carries our tag, then `action`. Prints one word first: nofile,
    unknown (unreadable PID), gone (ended, or the PID now belongs to someone else), or the action's own word."""
    f = pid_path(tag)
    return (f'if [ ! -f {f} ]; then echo nofile; else p=$(cat {f}); case "$p" in ""|*[!0-9]*) echo unknown;; '
            f'*) if cat /proc/"$p"/cmdline /proc/"$p"/environ 2>/dev/null | grep -qaF MCRUN={tag}; '
            f'then {action}; else echo "gone $p"; fi;; esac; fi')


def pid_signal(tag: str) -> str:
    """SIGINT to the one process this page started under `tag`. Never by name: another session may use the radio."""
    return _pid_script(tag, 'kill -INT "$p" && echo "sent $p"')


def pid_status(tag: str) -> str:
    return _pid_script(tag, 'echo "alive $p"')


def pgrep(name: str) -> str:
    """Read-only check (is a receiver already running?). The [.] keeps the pattern from matching its own shell."""
    return f"pgrep -f '{name.replace('.', '[.]', 1)}'"


def ssh_lost(rc: int | None) -> bool:
    """True if an ssh exit code says nothing about the remote process: 255 = ssh failed, above or negative = ssh itself
    was ended on the PC (Windows gave 4294967295 after Ctrl-C on 2026-12-11), None = not known."""
    return rc is None or not 0 <= rc < 255


# Ctrl-C in the console must reach only this server: its shutdown needs working ssh connections to stop the Pis.
OWN_GROUP = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" \
    else {"start_new_session": True}


def next_step(host: str | None, rc: int | None, tail: list[str]) -> str:
    """What the operator does next, from the exit code and the stderr tail (shown with the verbatim tail)."""
    text = " ".join(tail)
    if rc is not None and ssh_lost(rc) and host:
        return f"{host} unreachable: check the hotspot, then `ssh {host}` from a terminal (ssh keys, no password)."
    if "10048" in text or "Address already in use" in text or "address already in use" in text:
        return f"UDP port {PORT_PC} is in use on the PC: close the other relay (or demo), then retry."
    if "no replay state" in text:
        return ("pia has no replay state: start recv once by hand with --init-state "
                "(docs/DEMO_DAY_NETWORK.md section 0), then retry.")
    if "key missing" in text or "32 bytes" in text:
        return "keys/private/link_bench.key is missing or wrong on that Pi (docs/DEMO_DAY_NETWORK.md section 4)."
    if "SafetyError" in text or "refus" in text.lower():
        return "The bench safety guard refused: read the message above, fix pib's bench/config.yaml by hand if needed."
    return "Read the error above; STOP resets everything. Plan B: python -m demo.server (recorded sessions)."


class Child:
    """A child process whose stdout lines go to on_line and whose stderr lines are kept (and shown as raw)."""

    def __init__(self, argv: list[str], on_line, on_exit=None, on_err=None, cwd: Path | None = None):
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        self.argv = argv
        self.err: deque[str] = deque(maxlen=STDERR_TAIL)
        self.p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=cwd, env=env,
                                  **OWN_GROUP)
        self.done = threading.Event()
        self.stopped = False                     # set by STOP: the exit is expected, its callback is skipped
        self.killed = False                      # we ended the local process: its exit says nothing about the Pi
        self.remote: tuple[str, str] | None = None          # (host, tag) of the process on a Pi
        self.lines = 0
        self.ended_at: float | None = None

        def read_err():
            for line in self.p.stderr:
                line = line.rstrip("\r\n")
                self.err.append(line)
                if on_err:
                    on_err(line)

        def read_out():
            te = threading.Thread(target=read_err, daemon=True)
            te.start()
            for line in self.p.stdout:
                self.lines += 1
                on_line(line.rstrip("\r\n"))
            rc = self.p.wait()
            te.join(timeout=5)
            self.ended_at = time.monotonic()
            self.done.set()
            if on_exit and not self.stopped:
                on_exit(rc, list(self.err))

        threading.Thread(target=read_out, daemon=True).start()

    def alive(self) -> bool:
        return self.p.poll() is None

    def remote_ended(self) -> bool:
        """ssh returned the remote process's own exit code (see ssh_lost; killed = we cut it)."""
        return self.done.is_set() and not self.killed and not ssh_lost(self.p.returncode)

    def kill(self, wait_s: float = 3.0) -> None:
        if self.alive():
            self.killed = True
            self.p.terminate()
            try:
                self.p.wait(timeout=wait_s)
            except subprocess.TimeoutExpired:
                self.p.kill()


class Mission:
    """Orchestrator: one action at a time (a network pass, or an RF arm -> transmit -> analysis), STOP any time."""

    def __init__(self, hosts: Hosts, journal: Journal, ssh=("ssh",), scp=("scp",), local_py=(sys.executable,),
                 out_dir: Path = ROOT / "out" / "mission", offline: bool = False, clock=time.monotonic,
                 check_lock: bool = True):
        self.h, self.j = hosts, journal
        self.ssh, self.scp, self.local_py = list(ssh), list(scp), list(local_py)
        self.out = Path(out_dir)
        self.forced_offline, self.clock = offline, clock
        self._mu = threading.RLock()
        self.action: str | None = None
        self.arm_rec: dict | None = None
        self.children: dict[str, Child] = {}
        self.recv_started = False
        self.tail: Child | None = None
        self.hosts: dict = {hosts.pia: {"role": "pia", "reachable": None, "ssh_ms": None},
                            hosts.pib: {"role": "pib", "reachable": None, "ssh_ms": None}}
        self.lock: list | None = None
        self.files: list[dict] = []
        self.transmitting = False
        self.tx_confirmed_stop = True            # tx_play printed "TX stop" (or never started a TX)
        self.tx_unconfirmed = False              # STOP could not confirm the end of TX: shown until its PID is gone
        self._stopping = False
        self._summary = threading.Event()        # pia's pass_summary arrived for the current pass
        self._gen = 0                            # STOP generation: an action started before a STOP must not go on
        self._token = None
        self._ntok = 0
        self.udp_send = _udp_send
        self._addr: dict[str, list[str]] = {}    # host -> ssh options with its resolved address
        self._lookup = None                      # set by resolve_hosts
        self._run_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + secrets.token_hex(3)
        self._nproc = 0
        if check_lock:
            threading.Thread(target=self._check_lock, daemon=True).start()

    @property
    def offline(self) -> bool:
        """--offline, or both Pis known unreachable (actions disabled, recorded sessions only)."""
        return self.forced_offline or all(v.get("reachable") is False for v in self.hosts.values())

    # ----------------------------------------------------------------------------- helpers
    def _emit(self, src: str, kind: str, data: dict) -> dict:
        return self.j.emit(src, kind, data)

    def resolve_hosts(self, lookup=None) -> None:
        """Resolve the Pis' .local names now, in parallel, and reuse the addresses. ssh still checks the host key under
        the Pi's name (HostKeyAlias). A name that does not resolve is left to ssh."""
        if lookup:
            self._lookup = lookup
        ts = [threading.Thread(target=self._resolve, args=(h,), daemon=True) for h in {self.h.pia, self.h.pib}]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)

    def _resolve(self, host: str) -> None:
        name = local_name(host)
        if name is None or self._lookup is None:
            return
        try:
            ip = self._lookup(name, 22, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        except (OSError, IndexError):
            self._addr.pop(host, None)
            return
        self._addr[host] = ["-o", f"HostName={ip}", "-o", f"HostKeyAlias={name}"]

    def _ssh(self, host: str, cmd: str) -> list[str]:
        return ssh_argv([*self.ssh, *self._addr.get(host, [])], host, self.h.remote_dir, cmd)

    def _run(self, host: str, cmd: str, timeout: float = 20.0) -> subprocess.CompletedProcess:
        """Short remote command, waited for. A timeout is reported as rc None."""
        try:
            return subprocess.run(self._ssh(host, cmd), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout, **OWN_GROUP)
        except subprocess.TimeoutExpired as e:
            return subprocess.CompletedProcess(e.cmd, None, e.stdout or "", f"timeout after {timeout:.0f} s")

    def _spawn(self, key: str, argv: list[str], src: str, parse, on_exit=None, cwd: Path | None = None,
               remote: tuple[str, str] | None = None) -> Child:
        def line(s: str) -> None:
            kind, data = parse(s)
            if kind == "link.pass_summary":
                self._summary.set()
            self._emit(src, kind, data)

        def err(s: str) -> None:
            self._emit(src, "raw", {"stderr": s})

        c = Child(argv, line, on_exit, err, cwd)
        c.remote = remote
        self.children[key] = c
        return c

    def _spawn_remote(self, key: str, host: str, cmd: str, src: str, parse, on_exit=None) -> Child:
        """A bench process on a Pi: its PID file and tag are what STOP uses (launch, pid_signal)."""
        with self._mu:
            self._nproc += 1
            tag = f"{self._run_id}-{self._nproc}-{key}"
        return self._spawn(key, self._ssh(host, launch(tag, cmd)), src, parse, on_exit, remote=(host, tag))

    def _pid_cmd(self, c: Child, script) -> str:
        """First word of a PID script's answer (pid_signal / pid_status), 'noanswer' if the Pi did not answer."""
        host, tag = c.remote
        out = (self._run(host, script(tag), timeout=PID_CMD_TIMEOUT_S).stdout or "").split()
        return out[0] if out and out[0] in ("sent", "alive", "gone", "nofile", "unknown") else "noanswer"

    def _signal(self, c: Child) -> str:
        """SIGINT to that process only. 'ended' = already over; 'sent', 'gone'; anything else = NOT confirmed."""
        end = time.monotonic() + PID_WAIT_S
        while True:
            if c.remote_ended():
                return "ended"
            r = self._pid_cmd(c, pid_signal)
            if r not in ("nofile", "unknown") or not c.alive() or time.monotonic() >= end:
                return r
            time.sleep(0.2)                       # ssh still connecting: the PID file is not there yet

    def _error(self, src: str, what: str, rc, tail: list[str], host: str | None = None) -> None:
        self._emit(src, "error", {"what": what, "rc": rc, "stderr_tail": tail[-STDERR_TAIL:],
                                  "next": next_step(host, rc, tail)})

    def _acquire(self, name: str) -> tuple:
        """Take the action lock; returns a token that only this action can release."""
        if self.offline:
            raise Refused("offline (recorded) mode: actions are disabled")
        with self._mu:
            if self.action is not None:
                raise Busy(f"busy: {self.action} is running (STOP first, or wait)")
            self._ntok += 1
            self.action, self._token = name, (name, self._ntok, self._gen)
            return self._token

    def _release(self, token: tuple) -> None:
        with self._mu:
            if self._token == token:
                self.action, self._token = None, None

    def _still(self, token: tuple) -> bool:
        """True while no STOP happened since the action took its token."""
        return self._token == token and self._gen == token[2]

    def _check_lock(self) -> None:
        try:
            from demo.server import lock_status          # signed-model check of detect.run, in a child process
            v = lock_status()
            self.lock = list(v) if v is not None else None
        except Exception as e:                            # noqa: BLE001 - shown in the System tab
            self.lock = [False, f"lock check failed: {type(e).__name__}"]

    # ----------------------------------------------------------------------------- state
    def state(self) -> dict:
        with self._mu:
            a = self.arm_rec
            txc = self.children.get("tx")
            if self.tx_unconfirmed:
                tx = "UNCONFIRMED"
            elif self.transmitting or (txc and txc.alive() and not self.tx_confirmed_stop):
                tx = "TRANSMITTING"
            else:
                tx = "ARMED" if a and not a.get("transmitted") else "IDLE"
            cap = self.children.get("capture")
            return {"offline": self.offline, "action": self.action, "tx": tx, "hosts": self.hosts, "lock": self.lock,
                    "arm": None if a is None else {k: v for k, v in a.items() if k not in HIDDEN} | {
                        "age_s": round(self.clock() - a["armed_at"], 1)},
                    "capture_running": bool(cap and cap.alive()),
                    "remote_dir": self.h.remote_dir, "pia_ip": self.h.pia_ip, "pc_ip": self.h.pc_ip,
                    "max_arm_age_s": ARM_MAX_AGE_S}

    def probe_hosts(self) -> None:
        """ssh round trip (`ssh host true`, measured on the PC) and what the System tab shows."""
        for host in (self.h.pia, self.h.pib):
            t0 = time.perf_counter()
            p = self._run(host, "true", timeout=15)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            d = {"host": host, "role": self.hosts[host]["role"], "reachable": p.returncode == 0,
                 "ssh_ms": ms if p.returncode == 0 else None}
            if p.returncode != 0:
                tail = (p.stderr or "").splitlines()[-STDERR_TAIL:]
                d.update(stderr_tail=tail, next=next_step(host, 255, tail))
                self._resolve(host)               # the address may have changed (new hotspot): for the next try
            elif host == self.h.pia:
                v = self._run(host, f"{self.h.py} --version; gr_satellites --version")
                d["versions"] = ((v.stdout or "") + (v.stderr or "")).strip()
            else:
                c = self._run(host, f"{self.h.py} {CONFIG_PROBE}")
                d["config"] = _json_obj((c.stdout or "").strip().splitlines()[-1]) if c.returncode == 0 and \
                    c.stdout.strip() else None
                if d["config"] is None:
                    d["config_error"] = (c.stderr or "").splitlines()[-STDERR_TAIL:]
                s = self._run(host, "tail -n1 out/bench/sessions.jsonl")
                d["last_tx_session"] = _json_obj(s.stdout.strip()) if s.returncode == 0 and s.stdout.strip() \
                    else None
            self.hosts[host] = {k: v for k, v in d.items() if k != "host"}
            self.hosts[host]["checked_utc"] = utc_iso()
            self._emit(self.hosts[host]["role"], "host.status", d)
        if self.tx_unconfirmed:
            self.check_tx_gone()

    # ----------------------------------------------------------------------------- network link
    def ensure_receiver(self) -> None:
        """pia: tail -n0 -F of pia_rx.jsonl (only lines written from now on), and recv unless one already runs."""
        if self.tail is None or not self.tail.alive():
            self.tail = self._spawn("tail", self._ssh(self.h.pia, f"tail -n0 -F {PIA_LOG}"), "pia", parse_pia)
        if self.recv_started and self.children.get("recv") and self.children["recv"].alive():
            return
        if self._run(self.h.pia, pgrep("bench.link_net recv")).returncode == 0:
            self._emit("pia", "raw", {"note": "link_net recv already running on pia (started outside this page)"})
            return

        def gone(rc, tail):
            if not self._stopping:
                self._error("pia", "link_net recv stopped on pia", rc, tail, self.h.pia)

        self._spawn_remote("recv", self.h.pia, f"{rpy(self.h)} -m bench.link_net recv --port-pia {PORT_PIA}", "pia",
                           lambda s: ("raw", {"line": s}), gone)
        self.recv_started = True
        time.sleep(0.5)                                   # let recv bind its port before the relay sends

    def run_link(self, scenario: str) -> None:
        """One pass: relay (local) waits for pib, pib sends, pia verifies. Returns once pib is sending."""
        if scenario not in SCENARIOS:
            raise ValueError(f"scenario is one of {SCENARIOS}")
        tok = self._acquire(f"link:{scenario}")
        try:
            self.ensure_receiver()
            self._summary.clear()
            self._emit("server", "link.pass_started", {"scenario": scenario, "expected": EXPECTED[scenario],
                                                        "expected_missing": EXPECTED_MISSING.get(scenario, 0),
                                                        "expected_text": EXPECTED_TEXT[scenario]})
            ready = threading.Event()

            def relay_line(s: str):
                if s.startswith("relay "):
                    ready.set()
                return parse_relay(s)

            def relay_exit(rc, tail):
                ready.set()
                if rc != 0 and not self._stopping:
                    self._error("relay", "relay failed on the PC", rc, tail)
                with self._mu:
                    snd = self.children.get("send") if self._token == tok else None
                if snd:
                    snd.kill()
                if rc == 0:
                    self._chain_check()
                    if not self._summary.is_set() and self._still(tok):
                        self._emit("pia", "error", {
                            "what": "pia gave no pass summary: its receiver stopped during the pass, or END was lost",
                            "rc": None, "stderr_tail": [],
                            "next": "This pass does not count. Run the scenario again (a new receiver is started if "
                                    "none runs)."})
                self._release(tok)

            argv = [*self.local_py, "-m", "bench.link_net", "relay", "--scenario", scenario, "--pia-ip", self.h.pia_ip,
                    "--port-pc", str(PORT_PC), "--port-pia", str(PORT_PIA)]
            relay = self._spawn("relay", argv, "relay", relay_line, relay_exit, cwd=ROOT)
            ready.wait(15)
            relay.done.wait(0.5)                  # link_net prints its banner before it binds the UDP port
            if not relay.alive():
                relay.done.wait(5)
                raise ActionFailed("the relay did not start (or stopped at once): see the error event")

            def send_exit(rc, tail):
                if rc != 0 and not self._stopping:
                    self._error("pib", "send failed on pib", rc, tail, self.h.pib)
                    self.children["relay"].kill()

            with self._mu:                        # relay_exit takes the same lock: no sender after a dead relay
                if not relay.alive() or not self._still(tok):
                    raise ActionFailed("the relay stopped before pib could send")
                self._spawn_remote("send", self.h.pib, f"{rpy(self.h)} -m bench.link_net send --pc-ip "
                                                       f"{self.h.pc_ip} --port-pc {PORT_PC}", "pib",
                                   lambda s: ("raw", {"line": s}), send_exit)
        except BaseException:
            r = self.children.get("relay")
            if not (r and r.alive()):
                self._release(tok)
            raise

    def _chain_check(self) -> None:
        p = self._run(self.h.pia, f"{rpy(self.h)} -m trust.provlog {PIA_LOG} --key keys/private/link_bench.key", 60)
        self._emit("pia", "link.chain_check", {"rc": p.returncode, "ok": p.returncode == 0,
                                                "output": ((p.stdout or "") + (p.stderr or "")).strip()[-2000:]})

    # ----------------------------------------------------------------------------- RF
    def list_attack_files(self) -> list[dict]:
        p = self._run(self.h.pib, f"{self.h.py} {ATTACK_LIST_PROBE}")
        if p.returncode != 0 or not p.stdout.strip():
            tail = (p.stderr or "").splitlines()
            self._error("pib", "cannot list the recordings on pib", p.returncode, tail, self.h.pib)
            raise ActionFailed("cannot list out/bench/*.sigmf-meta on pib")
        self.files = attack_files(p.stdout)
        return self.files

    def arm(self, name: str, seconds: int, norad: int) -> dict:
        if not isinstance(seconds, int) or not 5 <= seconds <= 600:
            raise ValueError("seconds: integer from 5 to 600")
        if norad not in NORADS:
            raise ValueError(f"norad is one of {sorted(NORADS)}")
        tx = self.children.get("tx")
        if tx and tx.alive():
            raise Refused("tx_play is still running on pib: STOP first")
        if self.tx_unconfirmed:
            raise Refused("the last TX stop is not confirmed: click the TX badge to check pib first")
        tok = self._acquire("rf")
        ok = False
        try:
            files = {f["name"]: f for f in self.list_attack_files()}
            f = files[safe_name(name, set(files))]
            if not f["rate_ok"]:
                raise Refused(f"{TX_RATE_MESSAGE} ({name}: {f['sample_rate']} S/s, bench: {SAMPLE_RATE} S/s)")
            if f["duration_s"] is not None and f["duration_s"] > seconds:
                raise Refused(f"{name} ({f['duration_s']:.0f} s) is longer than the capture ({seconds} s): "
                              f"set seconds to at least {int(f['duration_s']) + 1}, or TX would outlive the capture")
            c = self._run(self.h.pib, f"{self.h.py} {CONFIG_PROBE}")
            cfg = _json_obj((c.stdout or "").strip().splitlines()[-1]) if (c.stdout or "").strip() else None
            if c.returncode != 0 or cfg is None:
                tail = (c.stderr or "").splitlines()
                self._error("pib", "cannot read pib's bench/config.yaml", c.returncode, tail, self.h.pib)
                raise ActionFailed("cannot read pib's bench/config.yaml")
            why = check_tx_config(cfg)
            if why:
                raise Refused(why)
            t = time.time()
            arm_id = "mc" + time.strftime("%Y%m%dT%H%M%S", time.gmtime(t))
            rec = {"arm_id": arm_id, "file": name, "seconds": seconds, "norad": norad, "satellite": NORADS[norad],
                   "duration_s": f["duration_s"], "center_hz": cfg.get("center_hz"), "tx_mode": cfg.get("tx_mode"),
                   "tx_gain_db": cfg.get("tx_gain_db"), "declared_attenuation_db": cfg.get("declared_attenuation_db"),
                   "no_antenna": cfg.get("no_antenna"), "obs_id": 900000000 + int(t) % 100000000,
                   "capture": f"out/bench/rx_{arm_id}", "utc": utc_iso(t), "armed_at": self.clock(),
                   "transmitted": False, "token": tok}
            with self._mu:
                if not self._still(tok):
                    raise Refused("STOP was pressed during ARM: nothing started")
                self.arm_rec = rec
                self._emit("server", "rf.armed", {k: v for k, v in rec.items() if k not in HIDDEN})
                self._spawn_remote("capture", self.h.pia, f"{rpy(self.h)} -m bench.rx_capture --device station "
                                   f"--seconds {seconds} --out {rec['capture']}", "pia", parse_rx_capture,
                                   self._capture_exit)
            self._emit("pia", "rf.capture_started", {"arm_id": arm_id, "seconds": seconds, "out": rec["capture"]})
            ok = True
            return {k: v for k, v in rec.items() if k not in HIDDEN}
        finally:
            if not ok:
                self._release(tok)

    def _capture_running(self) -> bool:
        cap = self.children.get("capture")
        return bool(cap and cap.alive() and self._pid_cmd(cap, pid_status) == "alive")

    def transmit(self, arm_id: str) -> None:
        """Operator click only. Refused unless armed < 120 s ago with this id, once, and pia's capture is running."""
        with self._mu:
            a = self.arm_rec
            if a is None or a["arm_id"] != arm_id:
                raise Refused("not armed (or another arm): press ARM first")
            if a["transmitted"]:
                raise Refused("this arm was already transmitted: ARM again")
            if self.clock() - a["armed_at"] >= ARM_MAX_AGE_S:
                raise Refused(f"arm older than {ARM_MAX_AGE_S} s: STOP, then ARM again")
            a["transmitted"] = True               # claimed now: a second click is refused
            gen = self._gen
        if not self._capture_running():
            with self._mu:
                if self.arm_rec is a:
                    a["transmitted"] = False
            raise Refused("pia's capture is not running (bench.rx_capture): STOP, then ARM again")

        def tx_line(s: str):
            kind, data = parse_tx(s)
            if kind == "rf.tx_started":
                self.transmitting = True
                self.tx_confirmed_stop = False
            elif kind == "rf.tx_stopped":
                self.transmitting = False
                self.tx_confirmed_stop = True
            return kind, data

        def tx_exit(rc, tail):
            self.transmitting = False
            if ssh_lost(rc) and not self.tx_confirmed_stop:          # ssh lost: tx_play may still run on pib
                self.tx_unconfirmed = True
            if rc != 0 and not self._stopping:
                self._error("pib", "tx_play ended with an error on pib" + (
                    " (ssh connection lost: TX end not confirmed)" if ssh_lost(rc) else ""), rc, tail, self.h.pib)

        with self._mu:
            if self._gen != gen or self.arm_rec is not a:
                raise Refused("STOP was pressed: nothing transmitted")
            self.tx_confirmed_stop = False
            self._spawn_remote("tx", self.h.pib, tx_command(self.h, a["file"]), "pib", tx_line, tx_exit)

    def check_tx_gone(self) -> bool | None:
        """After an unconfirmed STOP: is the tx_play this page started still there (its PID file)? True = ended (state
        back to IDLE), False = still running, None = cannot tell (state stays UNCONFIRMED)."""
        c = self.children.get("tx")
        if c is None or c.remote is None:
            return None
        r = "gone" if c.remote_ended() else self._pid_cmd(c, pid_status)
        if r == "nofile" and c.done.is_set() and c.lines == 0 and time.monotonic() - c.ended_at >= NEVER_STARTED_S:
            r = "gone"                            # the PID file is written before tx_play starts: it never started
        if r == "gone":
            self.tx_unconfirmed = False
            self._emit("pib", "raw", {"note": "the tx_play started by this page is not running on pib: TX ended"})
            return True
        if r == "alive":
            self._error("pib", "bench.tx_play (started by this page) still runs on pib: press STOP again", 0, [])
            return False
        return None

    def _capture_exit(self, rc, tail) -> None:
        if self._stopping:
            return
        if rc != 0:
            self._error("pia", "rx_capture failed on pia", rc, tail, self.h.pia)
            with self._mu:
                a, self.arm_rec = self.arm_rec, None
            if a:
                self._release(a["token"])
            return
        threading.Thread(target=self._analyse, daemon=True).start()

    def _stage(self, name: str, fn) -> bool:
        self._emit("server", "rf.stage", {"name": name, "phase": "start", "utc": utc_iso()})
        t0 = time.monotonic()
        rc, tail = fn()
        dt = round(time.monotonic() - t0, 2)
        self._emit("server", "rf.stage", {"name": name, "phase": "end", "seconds": dt, "rc": rc})
        if rc != 0 and not self._stopping:
            self._error("server", f"{name} failed", rc, tail)
        return rc == 0

    def _wait_child(self, key: str, argv: list[str], src: str, cwd: Path | None = None):
        return self._wait(self._spawn(key, argv, src, lambda s: ("raw", {"line": s}), cwd=cwd))

    @staticmethod
    def _wait(c: Child):
        c.done.wait()
        return c.p.returncode, list(c.err)

    def _analyse(self) -> None:
        """pia: gr-satellites (bench.iq_to_satnogs) -> scp the SatNOGS folder -> PC: detect/run.py. Timed per host."""
        a = self.arm_rec
        try:
            if a is None:
                return
            t0 = time.monotonic()
            obs = f"out/bench/obs_{a['arm_id']}"
            local = self.out / "obs"
            local.mkdir(parents=True, exist_ok=True)
            res = self.out / f"obs_{a['arm_id']}.json"
            ok = self._stage("gr_satellites", lambda: self._wait(self._spawn_remote(
                "iq", self.h.pia, f"{rpy(self.h)} -m bench.iq_to_satnogs --iq {a['capture']} --norad {a['norad']} "
                                  f"--obs-id {a['obs_id']} --out {obs}", "pia", lambda s: ("raw", {"line": s}))))
            ok = ok and self._stage("copy", lambda: self._wait_child("scp", [
                *self.scp, *self._addr.get(self.h.pia, []), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-r",
                f"{self.h.pia}:{self.h.remote_dir}/{obs}", str(local)], "server"))
            ok = ok and self._stage("detect", lambda: self._wait_child("detect", [
                *self.local_py, str(ROOT / "detect" / "run.py"), "--obs-dir", str(local / f"obs_{a['arm_id']}"),
                "--out", str(res)], "detect", cwd=ROOT))
            if ok and not self._stopping:
                self._emit("detect", "rf.verdict", {"arm_id": a["arm_id"], "file": res.name,
                                                    "result": json.loads(res.read_text(encoding="utf-8")),
                                                    "analysis_s": round(time.monotonic() - t0, 2),
                                                    "capture_s": a["seconds"], "transmitted": a["transmitted"],
                                                    "tx_file": a["file"]})
        except Exception as e:                            # noqa: BLE001 - reported, never silent
            self._error("server", "analysis failed", None, [f"{type(e).__name__}: {e}"])
        finally:
            with self._mu:
                if self.arm_rec is a:
                    self.arm_rec = None
            if a is not None:
                self._release(a["token"])

    # ----------------------------------------------------------------------------- STOP
    def stop(self) -> list[str]:
        """Always allowed, never raises. SIGINT to the processes this page started, by PID, one by one: tx_play on pib
        first (its finally resets the gain), then rx_capture, iq_to_satnogs and the sender; then the local children.
        A process whose PID is unknown is reported as STOP NOT CONFIRMED; nothing is ever killed by name. The pia
        receiver (recv, tail) keeps running."""
        self._stopping = True
        failed = ["STOP itself"]                  # returned: names of what is not confirmed stopped ([] = all)
        with self._mu:
            self._gen += 1                        # anything in flight (ARM, TRANSMIT) sees it and starts nothing
            link = (self.action or "").startswith("link:")
        try:
            sent, unconfirmed = [], []
            for key in ("tx", "capture", "iq", "send"):
                c = self.children.get(key)
                if c is None or self.forced_offline:
                    continue                      # unreachable hosts are still tried: a probe can be wrong
                r = self._signal(c)
                sent.append({"host": c.remote[0], "process": PROCESS[key], "result": r})
                if r not in ("sent", "gone", "ended"):
                    unconfirmed.append((key, c, f"{STOP_WHY[r]}, no signal sent"))
                elif key == "tx" and r != "sent":
                    self.tx_confirmed_stop, self.tx_unconfirmed = True, False
            tx = self.children.get("tx")
            if tx and not any(k == "tx" for k, _, _ in unconfirmed):
                end = time.monotonic() + TX_STOP_WAIT_S   # let tx_play print its "TX stop" line
                while time.monotonic() < end and not self.tx_confirmed_stop and not tx.done.is_set():
                    time.sleep(0.05)
                if self.tx_confirmed_stop or tx.remote_ended():
                    self.tx_unconfirmed = False
                else:
                    unconfirmed.insert(0, ("tx", tx, "SIGINT sent, but tx_play printed no 'TX stop' line"))
            if any(k == "tx" for k, _, _ in unconfirmed):
                self.tx_unconfirmed = True
            for key in ("tx", "capture", "iq", "scp", "detect", "relay", "send"):
                c = self.children.get(key)
                if c:
                    c.stopped = True
                    c.kill()
            with self._mu:
                self.arm_rec = None
                self.transmitting = False
                self.action, self._token = None, None
            self._emit("server", "raw", {"note": "STOP sent", "signals": sent})
            if link and not self.forced_offline:
                try:                              # pia's recv keeps an unfinished pass until END: close it now
                    self.udp_send(END_DATAGRAM, (self.h.pia_ip, PORT_PIA))
                    self._emit("server", "raw", {"note": "pass interrupted by STOP: END sent to pia, so the next "
                                                         "pass starts clean", "interrupted_pass": True})
                except OSError as e:
                    self._error("server", "could not send END to pia", None, [repr(e)])
            failed = [PROCESS[k] for k, _, _ in unconfirmed]
            for key, c, why in unconfirmed:
                host, tag = c.remote
                self._emit("pib" if host == self.h.pib else "pia", "error", {
                    "what": f"STOP NOT CONFIRMED: {PROCESS[key]} on {host}: {why}", "rc": None, "stderr_tail": [],
                    "next": f"Press STOP again. By hand: ssh {host}, read the PID in "
                            f"{self.h.remote_dir}/{pid_path(tag)}, check it with ps -fp PID, then kill -INT PID" +
                            (", or unplug Pluto A's USB." if key == "tx" else ".")})
        except Exception as e:                            # noqa: BLE001
            tx = self.children.get("tx")
            if tx and not tx.remote_ended():
                self.tx_unconfirmed = True
            try:
                self._emit("server", "error", {
                    "what": "STOP NOT CONFIRMED: STOP itself failed", "rc": None, "stderr_tail": [repr(e)],
                    "next": "Press STOP again; if TX may still be on, unplug Pluto A's USB."})
            except Exception:                             # noqa: BLE001
                pass
        finally:
            self._stopping = False
        return failed

    def shutdown(self) -> None:
        """Server exit (Ctrl-C, atexit): STOP, then end the receiver this page started."""
        self.stop()
        recv = self.children.get("recv")
        if recv and not self.forced_offline:
            recv.stopped = True
            r = self._signal(recv)
            if r not in ("sent", "gone", "ended"):
                print(f"link_net recv on {self.h.pia} not confirmed stopped ({STOP_WHY[r]})", file=sys.stderr)
        for c in list(self.children.values()):
            c.kill(1)
        if self.tail:
            self.tail.kill(1)


# ------------------------------------------------------------------------------------------- offline replay
VISUAL_TRAVEL_S = 0.9                    # pulse travel on screen (visual, not propagation delay)


def _session_events(rec: dict) -> list[tuple[float, str, str, dict]]:
    evs: list[tuple[float, str, str, dict]] = []
    mode = rec.get("mode") or "SIMULATION (bench.link_attacks, no network, no radio)"
    base = 0.0
    for sc in rec.get("scenarios", []):
        scen = sc.get("net_scenario") or sc.get("attack")
        evs.append((base, "server", "link.pass_started", {
            "scenario": scen, "title": sc.get("title"), "expected_text": sc.get("expected_text"),
            "expected": sc.get("expected_rejections", EXPECTED.get(scen)), "expected_missing":
                EXPECTED_MISSING.get(scen, 0) if sc.get("net_scenario") else None, "mode": mode, "recorded": True}))
        rows, srcs = sc.get("rows", []), sc.get("sources", [])
        t0 = base + VISUAL_TRAVEL_S + 0.5
        last = t0
        for i, row in enumerate(rows):
            t = t0 + float(row.get("rx_s") or 0)
            for k in range(int(row.get("missing") or 0)):            # counters the relay never delivered
                c = row["counter"] - row["missing"] + k if row.get("counter") is not None else None
                evs.append((max(last, t - VISUAL_TRAVEL_S - 0.6 + 0.2 * k), "relay", "link.dropped",
                            {"counter": c, "epoch": row.get("epoch"), "recorded": True, "derived_from": "missing"}))
            src = srcs[i] if i < len(srcs) else None
            kind = "link.injected" if src == "attacker" else "link.forwarded"
            evs.append((max(base, t - VISUAL_TRAVEL_S), "relay", kind,
                        {"counter": row.get("counter"), "epoch": row.get("epoch"), "recorded": True,
                         "action": "attacker" if src == "attacker" else "forwarded"}))
            evs.append((t, "pia", "link.verdict", {**row, "recorded": True}))
            last = t
        evs.append((last + 0.5, "pia", "link.pass_summary", {
            "pass_summary": {k: sc.get(k) for k in ("received", "accepted", "missing", "rejected")},
            "recorded": True}))
        base = last + 3.0
    evs.sort(key=lambda e: e[0])
    return evs


MAX_REPLAY_GAP_S = 5.0                   # idle time kept between two events of a replayed journal


def has_action(journal: Path) -> bool:
    """True if the journal holds a network pass or an RF event: the others replay as an empty screen."""
    with open(journal, encoding="utf-8") as f:
        return any('"kind": "link.' in line or '"kind": "rf.' in line for line in f)


def offline_events(path: Path) -> list[tuple[float, str, str, dict]]:
    """A recorded file as (seconds from start, src, kind, data), for replay through the same scene and panel:
    demo/sessions/*.json (link sessions), demo/out/*.json (detect.run results), out/mission/*.jsonl (journals)."""
    path = Path(path)
    if path.suffix == ".jsonl":
        evs = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

        def ts(e):
            return time.mktime(time.strptime(e["t_pc"][:19], "%Y-%m-%dT%H:%M:%S")) + float(e["t_pc"][19:-1] or 0)

        out, t, prev = [], 0.0, None
        for e in evs:
            now = ts(e)
            if prev is not None:                  # the hours nothing happened between two actions are not replayed
                t += min(max(now - prev, 0.0), MAX_REPLAY_GAP_S)
            prev = now
            out.append((round(t, 3), e["src"], e["kind"], e["data"]))
        return out
    rec = json.loads(path.read_text(encoding="utf-8"))
    if "scenarios" in rec:
        return _session_events(rec)
    if "verdict" in rec and "fusion" in rec:
        return [(0.0, "detect", "rf.verdict", {"file": path.name, "result": rec, "recorded": True})]
    raise ValueError(f"{path.name}: not a recorded session, detect.run result or mission journal")


# ------------------------------------------------------------------------------------------- HTTP server
STATIC = ROOT / "demo" / "static" / "mission"
THREE = ROOT / "demo" / "static" / "vendor" / "three.module.min.js"          # vendored by P2-61, served as is
ADDONS = THREE.parent / "addons"                                              # optional, from fetch_assets.py
MIME = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
        ".jpg": "image/jpeg", ".png": "image/png", ".woff2": "font/woff2", ".txt": "text/plain",
        ".svg": "image/svg+xml"}
RECORDED = {"session": (ROOT / "demo" / "sessions", "*.json"), "detect": (ROOT / "demo" / "out", "*.json"),
            "mission": (ROOT / "out" / "mission", "*.jsonl")}
SSE_PING_S = 15.0


def static_files() -> dict[str, Path]:
    """URL path -> file: every file under demo/static/mission/ with a known type, plus three.js. Nothing else."""
    files = {"/vendor/three.module.min.js": THREE}
    if STATIC.is_dir():
        for p in STATIC.rglob("*"):
            if p.is_file() and p.suffix in MIME and p.suffix != ".py":
                files["/" + p.relative_to(STATIC).as_posix()] = p
    if ADDONS.is_dir():
        for p in ADDONS.rglob("*.js"):
            files["/vendor/addons/" + p.relative_to(ADDONS).as_posix()] = p
    files["/"] = STATIC / "index.html"
    return files


def recorded_files() -> dict[str, Path]:
    out = {}
    for kind, (folder, pat) in RECORDED.items():
        if folder.is_dir():
            for p in sorted(folder.glob(pat)):
                if not p.name.endswith(".spectrum.json") and (p.suffix != ".jsonl" or has_action(p)):
                    out[f"{kind}/{p.name}"] = safe_local(p, (folder,))
    return out


class Handler(BaseHTTPRequestHandler):
    mission: Mission
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, body, ctype: str = "application/json") -> None:
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if not ctype.startswith(("image", "font"))
                                                  else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        m = self.mission
        if u.path == "/events":
            return self._sse(parse_qs(u.query).get("since", [None])[0])
        if u.path == "/api/state":
            return self._send(200, {**m.state(), "journal": m.j.path.name if m.j.path else None})
        if u.path == "/api/attack-files":
            return self._call(lambda: {"files": m.list_attack_files()}, need_live=True)
        if u.path == "/api/recorded":
            return self._send(200, {"recorded": list(recorded_files())})
        if u.path.startswith("/api/recorded/"):
            p = recorded_files().get(u.path[len("/api/recorded/"):])
            if p is None:
                return self._send(404, {"error": "not found"})
            try:
                evs = offline_events(p)
            except (ValueError, KeyError) as e:
                return self._send(422, {"error": str(e)})
            return self._send(200, {"name": p.name, "events": [{"t": t, "src": s, "kind": k, "data": d}
                                                               for t, s, k, d in evs]})
        f = static_files().get(u.path)
        if f is None or not f.is_file():
            return self._send(404, {"error": "not found"})
        return self._send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))

    def _sse(self, since: str | None) -> None:
        m = self.mission
        q = m.j.subscribe()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            if since is not None and since.isdigit():
                for ev in m.j.since(int(since)):
                    self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
            self.wfile.flush()
            while True:
                try:
                    ev = q.get(timeout=SSE_PING_S)
                    self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionError, OSError):
            pass
        finally:
            m.j.unsubscribe(q)

    def _call(self, fn, need_live: bool = False):
        if need_live and self.mission.offline:
            return self._send(409, {"error": "offline (recorded) mode: actions are disabled"})
        try:
            return self._send(200, fn() or {"ok": True})
        except (ValueError, KeyError, TypeError) as e:
            return self._send(400, {"error": str(e)})
        except (Busy, Refused) as e:
            return self._send(409, {"error": str(e)})
        except ActionFailed as e:
            return self._send(502, {"error": str(e)})

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        # another web page can POST to 127.0.0.1: JSON forces a preflight we never answer, Host stops DNS rebinding
        if (self.headers.get_content_type() != "application/json"
                or self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost")):
            return self._send(403, {"error": "request refused"})
        try:
            n = int(self.headers.get("Content-Length", 0) or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n <= 10000 else None
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self._send(400, {"error": "bad JSON"})
        m = self.mission
        if path == "/api/stop":
            unconfirmed = m.stop()
            return self._send(200, {"ok": not unconfirmed, "unconfirmed": unconfirmed, "state": m.state()})
        if path == "/api/tx/check":                    # after an unconfirmed STOP: is tx_play gone on pib?
            return self._call(lambda: {"gone": m.check_tx_gone(), "state": m.state()})
        if path == "/api/link/run":
            return self._call(lambda: m.run_link(str(body.get("scenario", ""))), need_live=True)
        if path == "/api/rf/arm":
            def arm():
                sec, norad = body.get("seconds"), body.get("norad")
                if not (isinstance(sec, int) or (isinstance(sec, str) and sec.isdigit())):
                    raise ValueError("seconds: integer from 5 to 600")
                if not (isinstance(norad, int) or (isinstance(norad, str) and norad.isdigit())):
                    raise ValueError("norad: integer")
                return m.arm(str(body.get("file", "")), int(sec), int(norad))
            return self._call(arm, need_live=True)
        if path == "/api/rf/transmit":
            return self._call(lambda: m.transmit(str(body.get("arm_id", ""))), need_live=True)
        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):  # quieter console
        if not str(args[0] if args else "").startswith(("GET /api/state", "GET /events")):
            sys.stderr.write("mission: " + fmt % args + "\n")


def make_server(mission: Mission, port: int = 8766) -> ThreadingHTTPServer:
    handler = type("MissionHandler", (Handler,), {"mission": mission})
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    srv.daemon_threads = True
    return srv


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mission control: live demo-day dashboard (127.0.0.1 only)")
    ap.add_argument("--pia", default="pia@medayouba.local", help="station Pi (ssh user@host)")
    ap.add_argument("--pib", default="pib@medayoubb.local", help="satellite Pi (ssh user@host)")
    ap.add_argument("--pia-ip", default=None, help="pia's address on the hotspot (relay destination)")
    ap.add_argument("--pc-ip", default=None, help="this PC's address on the hotspot (pib sends here)")
    ap.add_argument("--remote-dir", default="~/gl")
    ap.add_argument("--remote-python", default="python3")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--offline", action="store_true", help="no Pis: recorded sessions only, actions disabled")
    a = ap.parse_args(argv)
    if not a.offline and not (a.pia_ip and a.pc_ip):
        ap.error("--pia-ip and --pc-ip are required unless --offline (hostname -I on pia, ipconfig on the PC)")
    hosts = Hosts(a.pia, a.pib, a.pia_ip or "", a.pc_ip or "", a.remote_dir, a.remote_python)
    journal = Journal(ROOT / "out" / "mission" / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + ".jsonl"))
    m = Mission(hosts, journal, offline=a.offline)
    once = threading.Lock()

    def bye() -> None:
        if once.acquire(blocking=False):
            m.shutdown()

    atexit.register(bye)
    if not a.offline:
        print("looking up the Pis' addresses (about 12 s on Windows)...", flush=True)
        m.resolve_hosts(socket.getaddrinfo)

        def probe_loop() -> None:
            while True:
                m.probe_hosts()
                time.sleep(30)
        threading.Thread(target=probe_loop, daemon=True).start()
    srv = make_server(m, a.port)
    print(f"mission control: http://127.0.0.1:{a.port}/  ({'RECORDED' if a.offline else 'LIVE'}; "
          f"journal {journal.path}; Ctrl-C stops everything)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        bye()
    return 0


if __name__ == "__main__":
    sys.exit(main())
