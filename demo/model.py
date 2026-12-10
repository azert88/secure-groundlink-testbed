"""Read-only view model of the demo UI: everything shown comes from files written by detect.run, the link
simulation (bench.link_attacks, as bench.demo_link --sim), out/bench/sessions.jsonl and
eval/out/holdout_p2/report.md. A value that is not in those files is returned as None and shown as "n/a".

Nothing here opens a radio, imports bench.tx_play / bench.pluto, or reads data/holdout_p2/.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSIONS_DIR = ROOT / "demo" / "sessions"         # recorded link simulations (demo/record_link_sim.py)
DETECT_DIR = ROOT / "demo" / "out"                 # detect.run JSON (demo/detect_capture.py or copied by hand)
TX_LOG = ROOT / "out" / "bench" / "sessions.jsonl"
LINK_ATTACKS_SRC = ROOT / "bench" / "link_attacks.py"     # scenario descriptions: its docstring, read as text
HOLDOUT_REPORT = ROOT / "eval" / "out" / "holdout_p2" / "report.md"
CAPTURE_ROOTS = (ROOT / "data" / "sample", ROOT / "out" / "bench")
FORBIDDEN = ("holdout",)                           # never list or open anything under a held-out path

# Envelope check order (trust/envelope.Verifier.verify): format -> HMAC tag -> session -> counter -> chain -> time.
# Receiver (bench/link_signed.Receiver.receive): rollback / strict gap are decided after a tag that verified.
TAG_VALID = {"ok", "ok_after_gap", "wrong_session", "replay", "gap", "chain", "timestamp", "rollback", "stale", "bad_signature"}
TAG_INVALID = {"bad_tag"}                          # malformed / phy_crc: tag never checked -> None (n/a)
WHY = {"replay": "counter already used", "rollback": "session of an older pass", "bad_tag": "HMAC tag does not verify",
       "gap": "counter jump (strict rule)", "chain": "hash chain broken", "malformed": "not an envelope",
       "timestamp": "time goes backwards", "wrong_session": "other session", "phy_crc": "radio CRC error"}


def allowed(path: Path) -> bool:
    p = Path(path).resolve()
    if any(f in part.lower() for part in p.parts for f in FORBIDDEN):
        return False
    return any(p == r.resolve() or r.resolve() in p.parents for r in CAPTURE_ROOTS + (SESSIONS_DIR, DETECT_DIR))


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------------------------------- listings
def list_sessions(d: Path | None = None) -> list[str]:
    d = SESSIONS_DIR if d is None else d
    return sorted(p.name for p in Path(d).glob("*.json")) if Path(d).is_dir() else []


def session_meta(d: Path | None = None) -> list[dict]:
    """Name, recording time and frame source of each recorded session (for the picker and the default)."""
    d = SESSIONS_DIR if d is None else d
    out = []
    for name in list_sessions(d):
        j = _read_json(Path(d) / name) or {}
        out.append({"name": name, "recorded_utc": j.get("recorded_utc"), "substitute_frames": bool(j.get("substitute_frames")),
                    "mode": j.get("mode") or "SIMULATION"})
    return out


def default_session(meta: list[dict]) -> str | None:
    """Most recent simulation session recorded with the real frames (P2-48); else the most recent session with real
    frames (e.g. a network link session); a substitute-frames session only if there is no other."""
    real = ([m for m in meta if not m["substitute_frames"] and m.get("mode", "SIMULATION") == "SIMULATION"]
            or [m for m in meta if not m["substitute_frames"]] or meta)
    real = sorted(real, key=lambda m: (m["recorded_utc"] or "", m["name"]))
    return real[-1]["name"] if real else None


def scenario_texts(src: Path = LINK_ATTACKS_SRC) -> dict:
    """{attack: {"explanation", "expected"}} copied from the docstring of bench/link_attacks.py (text only, the module is
    not imported): lines '  <name>  <description>  -> <expected>'."""
    try:
        doc = ast.get_docstring(ast.parse(Path(src).read_text(encoding="utf-8"))) or ""
    except (OSError, SyntaxError):
        return {}
    out = {}
    for line in doc.splitlines():
        m = re.match(r"^\s{0,4}([a-z_]+)\s{2,}(.+?)\s+->\s+(.+)$", line)
        if m and " " not in m.group(1):
            out[m.group(1)] = {"explanation": m.group(2).strip(), "expected": m.group(3).strip()}
    return out


def list_detect(d: Path | None = None) -> list[str]:
    d = DETECT_DIR if d is None else d
    return sorted(p.name for p in Path(d).glob("*.json")
                  if not p.name.endswith(".spectrum.json")) if Path(d).is_dir() else []


def list_captures(roots=CAPTURE_ROOTS) -> list[dict]:
    """Observation folders already on disk (audio.ogg and/or demoddata/), at most 2 levels below each root."""
    out = []
    for r in roots:
        r = Path(r)
        if not r.is_dir():
            continue
        for p in sorted([*r.glob("*"), *r.glob("*/*")]):
            if p.is_dir() and allowed(p) and ((p / "audio.ogg").exists() or (p / "demoddata").is_dir()):
                out.append({"id": p.relative_to(ROOT).as_posix(), "audio": (p / "audio.ogg").exists(),
                            "frames": (p / "demoddata").is_dir()})
    return out


# ------------------------------------------------------------------------------------------- link sessions
def tag_valid(verdict: str | None):
    if verdict in TAG_VALID:
        return True
    if verdict in TAG_INVALID:
        return False
    return None


def link_card(sc: dict) -> dict:
    """Session verdict from the receiver's per-frame decisions: REJECT if any frame was rejected, else ACCEPT;
    missing counters are reported next to it (resync policy), never hidden."""
    rej = sc.get("rejected") or {}
    miss = sc.get("missing")
    if rej:
        reason = "; ".join(f"{v} frame(s) {k} ({WHY.get(k, '')})" for k, v in rej.items())
        return {"verdict": "REJECT", "reason": reason + (f"; {miss} counter(s) missing" if miss else "")}
    if sc.get("accepted") is None:
        return {"verdict": None, "reason": None}
    reason = f"{sc['accepted']} frame(s) accepted, authentic and in order"
    if miss:
        reason += f"; {miss} counter(s) missing on the link (lost or jammed), reported"
    return {"verdict": "ACCEPT", "reason": reason}


NETWORK_MODE = "NETWORK LINK (no radio)"


def link_view(sess: dict, texts: dict | None = None) -> dict:
    texts = scenario_texts() if texts is None else texts
    mode = sess.get("mode") or "SIMULATION"
    scen = []
    for sc in sess.get("scenarios", []):
        rows = sc.get("rows", [])
        src = sc.get("sources") or []
        src = src if len(src) == len(rows) else [None] * len(rows)
        journal = [{"rx_s": r.get("rx_s"), "counter": r.get("counter"), "epoch": r.get("epoch"),
                    "t_ms": r.get("t_ms"), "verdict": r.get("verdict"), "accepted": r.get("accepted"),
                    "hmac_valid": tag_valid(r.get("verdict")), "missing": r.get("missing", 0), "source": s,
                    "reason": None if r.get("accepted") else WHY.get(r.get("verdict"))}
                   for r, s in zip(rows, src)]
        alerts = [{"name": j["verdict"], "reason": WHY.get(j["verdict"], j["verdict"]), "counter": j["counter"],
                   "rx_s": j["rx_s"]} for j in journal if j["accepted"] is False]
        alerts += [{"name": "missing", "reason": f"{j['missing']} counter(s) skipped before this frame",
                    "counter": j["counter"], "rx_s": j["rx_s"]} for j in journal if j["missing"]]
        t = [j["t_ms"] for j in journal if j["accepted"] and j["t_ms"] is not None]
        rx = [j["rx_s"] for j in journal if j["rx_s"] is not None]
        tx = ({"explanation": sc.get("explanation"), "expected": sc.get("expected_text")} if sc.get("explanation")
              else texts.get(sc.get("attack")) or {})       # network sessions carry their own (bench/link_net.py)
        scen.append({"attack": sc.get("attack"), "net_scenario": sc.get("net_scenario"), "short_name": sc.get("short_name"),
                     "title": sc.get("title"),
                     "explanation": tx.get("explanation"),
                     "expected_text": tx.get("expected"), "expected_rejections": sc.get("expected_rejections"),
                     "sent": sc.get("sent"),
                     "received": sc.get("received"), "accepted": sc.get("accepted"), "missing": sc.get("missing"),
                     "rejected": sc.get("rejected"), "as_expected": sc.get("as_expected"),
                     "card": link_card(sc), "journal": journal, "alerts": alerts,
                     "metrics": {"pass_span_s": round((max(t) - min(t)) / 1000, 1) if len(t) > 1 else None,
                                 "air_s": (max(rx) if rx else None) if mode == "SIMULATION" else None,
                                 "network_s": sc.get("network_s"), "pia_receive_us_median": sc.get("pia_receive_us_median"),
                                 "runtime_s": sc.get("runtime_s"), "peak_mb": sc.get("peak_traced_mb")}})
    return {"kind": "link", "mode": mode, "network": sess.get("network"), "offline_benchmark": sess.get("offline_benchmark"),
            "recorded_utc": sess.get("recorded_utc"), "tool": sess.get("tool"),
            "channel": sess.get("channel"), "frames_source": sess.get("frames_source"),
            "substitute_frames": bool(sess.get("substitute_frames")), "scenarios": scen}


# ------------------------------------------------------------------------------------------- detect.run
DETECT_CARD = {"accept": "ACCEPT", "quarantine": "QUARANTINE", "flag": "FLAG"}


def capture_mode(result_name: str) -> str | None:
    """Banner of a detection result, from where the capture came (demo.detect_capture names results after the path)."""
    if result_name.startswith("out_bench_"):
        return "LIVE (bench capture)"
    if result_name.startswith("data_sample_"):
        return "RECORDING (SatNOGS sample)"
    return None


def detect_view(res: dict, spectrum: dict | None = None, mode: str | None = None) -> dict:
    fus = res.get("fusion") or {}
    alerts = [{"name": a.get("name"), "decision": a.get("decision"), "confidence": a.get("confidence"),
               "reason": a.get("reason")} for a in fus.get("alerts", [])]
    v = res.get("verdict")
    if not alerts:
        reason = "no alert from the detectors that ran" if v == "accept" else None
    else:
        reason = alerts[0]["reason"] if len(alerts) == 1 else f"{len(alerts)} alerts: " + ", ".join(
            sorted({str(a["name"]) for a in alerts}))
    lines = ((res.get("raw") or {}).get("lines") or {}).get("lines")
    return {"kind": "detect", "mode": mode, "obs_dir": res.get("obs_dir"), "norad": res.get("norad"),
            "card": {"verdict": DETECT_CARD.get(v, v.upper() if isinstance(v, str) else None), "reason": reason,
                     "confidence_attacked": fus.get("confidence_attacked")},
            "alerts": alerts, "detectors": sorted((res.get("detectors") or {}).keys()),
            "unavailable": res.get("unavailable") or {},
            "metrics": {"duration_s": (res.get("audio") or {}).get("duration_s"), "runtime_s": res.get("runtime_s"),
                        "peak_mb": res.get("peak_traced_mb")},
            "lines": lines, "spectrum": spectrum}


# ------------------------------------------------------------------------------------------- TX log
def tx_sessions(path: Path = TX_LOG, n: int = 20) -> list[dict]:
    if not Path(path).exists():
        return []
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    keep = ("utc_start", "utc_end", "mode", "device", "center_hz", "tx_gain_db", "tx_gain_readback_db",
            "tx_gain_after_db", "declared_attenuation_db", "status", "error")
    return [{k: r.get(k) for k in keep} for r in out[-n:]]


# ------------------------------------------------------------------------------------------- held-out report
def _table_after(md: str, heading: str) -> list[list[str]]:
    i = md.find(heading)
    if i < 0:
        return []
    rows = []
    for line in md[i:].splitlines()[1:]:
        if line.startswith("## "):
            break
        if line.startswith("|") and not set(line) <= set("|-: "):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows and not line.strip():
            break
    return rows


def holdout_summary(path: Path = HOLDOUT_REPORT) -> dict | None:
    """Numbers copied verbatim from eval/out/holdout_p2/report.md (generated report, not the raw held-out set)."""
    if not Path(path).exists():
        return None
    md = Path(path).read_text(encoding="utf-8")
    m = re.search(r"started (\S+), status \*\*(\w+)\*\*", md)
    run = re.search(r"Run (\S+) \(([^)]+)\)", md)
    fa = _table_after(md, "## 1. False alarms")
    known = _table_after(md, "## 2. Detection, known")
    unknown = _table_after(md, "## 3. Detection, unknown")

    def pick(rows, fam, metric):
        for r in rows[1:]:
            if len(r) >= 4 and r[0] == fam and r[1] == metric:
                return {"metric": f"{fam}: {metric}", "v1": r[2], "v21": r[3]}
        return None
    det = [pick(known, "replay_intra_pass", "replay_detected"), pick(known, "standard_combo", "all_three_detected"),
           pick(unknown, "near_copy", "replay_detected"), pick(unknown, "evasion_cross_pass", "replay_detected")]
    return {"source": "eval/out/holdout_p2/report.md", "run": run.group(1) if run else None,
            "label": run.group(2) if run else None, "started_utc": m.group(1) if m else None,
            "status": m.group(2) if m else None,
            "false_alarms": [{"metric": r[0], "v1": r[1], "v21": r[2]} for r in fa[1:] if len(r) >= 3],
            "detection": [d for d in det if d]}


# ------------------------------------------------------------------------------------------- status bar
def status(tx: list[dict], view: dict | None, lock: tuple[bool, str] | None) -> dict:
    last = tx[-1] if tx else None
    sat = next((r for r in reversed(tx) if r.get("device") == "satellite"), None)
    link = None
    if view and view.get("kind") == "link":
        link = ("simulated (substitute frames)" if view.get("substitute_frames") else "simulated") + " - recorded"
    return {"emitter": {"state": sat.get("status") if sat else None, "utc": sat.get("utc_end") if sat else None,
                        "gain_db": sat.get("tx_gain_readback_db") if sat else None,
                        "note": "from out/bench/sessions.jsonl (operator-run tx_play); this UI never transmits"},
            "link": link, "receiver": {"last_tx_log": last.get("device") if last else None},
            "detector": None if lock is None else {"lock_ok": lock[0], "message": lock[1]}}
