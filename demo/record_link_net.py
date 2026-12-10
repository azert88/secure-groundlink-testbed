"""Convert the logs of a signed link run over the network (bench.link_net or the inline procedure B of 2026-12-10)
into one demo session (demo/sessions/ format), one scenario per relay pass. NO RADIO was involved: banner
"NETWORK LINK (no radio)".

    python -m demo.record_link_net --log-dir out/bench_link [--out demo/sessions/link_net_<date>.json]

Inputs (read only): <log-dir>/pia_rx.jsonl (one line per envelope received by pia; per-pass summaries either in the
same file, as written by bench.link_net, or in pia_rx.log, as written by the inline procedure),
<log-dir>/pc_relay_<scenario>_<local time>.jsonl (one file per pass, in time order), <log-dir>/pib_send.log (frame
source, if present). Passes are paired in order and checked: forwarded datagrams = envelopes received by pia, same
counters in the same order. Any mismatch stops the conversion: nothing is guessed. Nothing is transmitted.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from calendar import timegm
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from bench import link_net as N  # noqa: E402  (constants only; no socket is opened)
from bench.link_signed import summary  # noqa: E402

MODE = "NETWORK LINK (no radio)"
# Readable names, the same words as the simulated scenarios' buttons (equivalent attack, bench.link_net.SIM_EQUIVALENT).
NET_NAMES = {"none": "clean pass", "replay": "in-pass replay", "modify": "forged frame", "drop": "frames dropped",
             "oldpass": "earlier pass replay"}
# Offline per-frame benchmark of the same Receiver.receive call on pia (hostname medayouba, docs/BENCH_LOG.md 2026-12-10).
OFFLINE_BENCH = Path("out/bench/overhead_pf_medayouba.json")
RELAY_RE = re.compile(r"^pc_relay_([a-z]+)_(\d{8}T\d{6}\d{0,3})\.jsonl$")   # inline: seconds; bench.link_net: + ms


def _jsonl(path: Path) -> list[dict]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("{"):
            out.append(json.loads(line))
    return out


def pia_passes(log_dir: Path) -> list[tuple[list[dict], dict]]:
    """[(envelope rows, pass summary)] in order."""
    lines = _jsonl(log_dir / "pia_rx.jsonl")
    rows = [r for r in lines if "verdict" in r]
    if any("pass_summary" in r for r in lines):                      # bench.link_net format
        out, cur = [], []
        for r in lines:
            if "pass_summary" in r:
                out.append((cur, r["pass_summary"]))
                cur = []
            elif "verdict" in r:
                cur.append(r)
        return out
    sums = [r["pass_summary"] for r in _jsonl(log_dir / "pia_rx.log") if "pass_summary" in r]   # inline procedure
    if sum(s["received"] for s in sums) != len(rows):
        raise SystemExit(f"pia_rx.log summaries count {sum(s['received'] for s in sums)} envelopes, pia_rx.jsonl {len(rows)}")
    out, i = [], 0
    for s in sums:
        out.append((rows[i:i + s["received"]], s))
        i += s["received"]
    return out


def relay_passes(log_dir: Path) -> list[tuple[str, str, list[dict]]]:
    files = sorted((m.group(2), m.group(1), p) for p in log_dir.glob("pc_relay_*.jsonl") if (m := RELAY_RE.match(p.name)))
    return [(sc, ts, _jsonl(p)) for ts, sc, p in files]


def _net_texts() -> dict:
    """Scenario lines of the bench/link_net.py docstring (what the relay does, expected outcome), read as text."""
    from demo.model import scenario_texts
    return scenario_texts(ROOT / "bench" / "link_net.py")


NET_TEXTS = _net_texts()


def scenario(sc: str, rows: list[dict], pia_sum: dict, recs: list[dict]) -> dict:
    sent = [r for r in recs if r["action"] == "forwarded" or (r["action"].startswith("ATTACK") and r["action"] != "ATTACK dropped")]
    if len(sent) != len(rows) or [r["counter"] for r in sent] != [r["counter"] for r in rows]:
        raise SystemExit(f"{sc}: relay forwarded {len(sent)} datagrams, pia logged {len(rows)} (or counters differ)")
    keep_i = [i for i, r in enumerate(rows) if r["verdict"] != "end"]      # the end-of-pass marker is not a frame
    rows, sent = [rows[i] for i in keep_i], [sent[i] for i in keep_i]
    s = summary(rows)
    if s != pia_sum:
        raise SystemExit(f"{sc}: summary recomputed from pia_rx.jsonl {s} differs from pia's {pia_sum}")
    t0 = rows[0]["rx_s"]
    keep = ("verdict", "accepted", "counter", "t_ms", "epoch", "missing", "verify_us")
    out_rows = [{"rx_s": round(r["rx_s"] - t0, 3), **{k: r[k] for k in keep if k in r}} for r in rows]
    exp, miss = N.EXPECTED[sc], N.EXPECTED_MISSING.get(sc, 0)
    attack = N.SIM_EQUIVALENT[sc]
    tx = NET_TEXTS.get(sc, {})
    return {"attack": attack, "net_scenario": sc,
            "title": f"Network relay: {NET_NAMES[sc]}", "short_name": NET_NAMES[sc],
            "explanation": tx.get("explanation"), "expected_text": tx.get("expected"), "sent": len(sent),
            "dropped_by_relay": sum(r["action"] == "ATTACK dropped" for r in recs),
            "sources": ["satellite" if r["action"] == "forwarded" else "attacker" for r in sent],
            "setup": None, "rows": out_rows, **s, "expected_rejections": exp,
            "as_expected": s["rejected"] == exp and s["received"] == len(sent) and s["missing"] == miss,
            "network_s": round(rows[-1]["rx_s"] - t0, 3),
            "pia_receive_us_median": round(statistics.median(r["verify_us"] for r in rows), 1) if all("verify_us" in r for r in rows) else None,
            "epochs": sorted({r["epoch"] for r in rows if r.get("epoch") is not None}),
            "pia_utc_first": rows[0].get("utc"), "relay_log_local_time": None}


def offline_benchmark(path: Path = OFFLINE_BENCH) -> dict | None:
    """Median of Receiver.receive in the offline Pi benchmark (bench/overhead_pf.py output), if the file is present."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return {"pia_receive_median_us": d["receiver_receive"]["median_us"], "host": d.get("host"),
                "source_json": Path(path).as_posix(), "documented_in": "docs/BENCH_LOG.md (2026-12-10)"}
    except (OSError, ValueError, KeyError):
        return None


def convert(log_dir: Path, bench: Path | None = OFFLINE_BENCH) -> dict:
    log_dir = Path(log_dir)
    pia, relay = pia_passes(log_dir), relay_passes(log_dir)
    if len(pia) != len(relay):
        raise SystemExit(f"{len(relay)} relay logs but {len(pia)} passes received by pia")
    scen, offsets = [], []
    for (rows, s), (sc, ts, recs) in zip(pia, relay):
        x = scenario(sc, rows, s, recs)
        x["relay_log_local_time"] = ts
        scen.append(x)
        sent = [r for r in recs if r["action"] == "forwarded" or (r["action"].startswith("ATTACK") and r["action"] != "ATTACK dropped")]
        offsets += [timegm(_utc(r["utc"])) - t["t"] for r, t in zip(rows, sent) if r.get("utc")]
    src = None
    p = log_dir / "pib_send.log"
    if p.exists():
        m = re.search(r"load_frames: obs (\d+) from (\S+)", p.read_text(encoding="utf-8"))
        src = f"obs {m.group(1)} from {m.group(2)} (on pib)" if m else None
    froms = sorted({r.get("from") for rows, _ in pia for r in rows if r.get("from")})
    return {"recorded_utc": scen[0]["pia_utc_first"] if scen else None, "mode": MODE,
            "tool": "bench signed link over UDP, pib -> PC relay -> pia, no radio; converted by demo/record_link_net.py",
            "network": {"transport": "UDP", "relay_source_ips_seen_by_pia": froms,
                        "pia_clock_minus_pc_clock_s_median": round(statistics.median(offsets), 1) if offsets else None},
            "offline_benchmark": offline_benchmark(bench) if bench else None,
            "channel": None, "substitute_frames": False, "frames_source": src, "log_dir": log_dir.as_posix(),
            "scenarios": scen}


def _utc(s: str):
    import time
    return time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--log-dir", default="out/bench_link")
    ap.add_argument("--offline-bench", default=str(OFFLINE_BENCH), help="bench/overhead_pf.py JSON of pia ('' to omit)")
    ap.add_argument("--out", default=None, help="default demo/sessions/link_net_<first pia UTC>.json")
    a = ap.parse_args(argv)
    s = convert(Path(a.log_dir), Path(a.offline_bench) if a.offline_bench else None)
    out = Path(a.out) if a.out else ROOT / "demo" / "sessions" / f"link_net_{(s['recorded_utc'] or 'unknown').replace(':', '')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, indent=1) + "\n", encoding="utf-8")
    for x in s["scenarios"]:
        print(f"{x['net_scenario']:<8} epochs {x['epochs']} sent {x['sent']:>3} received {x['received']:>3} accepted "
              f"{x['accepted']:>3} missing {x['missing']} rejected {x['rejected']} as_expected {x['as_expected']}")
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
