import json, platform, resource, statistics, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, ".")
from bench import link_phy as PHY
from bench.link_signed import NORAD, SAMPLE_FRAMES_CSV, Receiver, load_frames
from trust.envelope import OVERHEAD, Sealer, Verifier
from trust.session_keys import EpochState, derive_session_key, new_master_key
N, WARM = 5000, 200
frames = load_frames(14932721, table=SAMPLE_FRAMES_CSV)
fr = [f for _, f in frames if len(f) == 256]
t0 = frames[0][0]
items = [(fr[i % len(fr)], t0 + 1000 * i) for i in range(N + WARM)]
def st(ns):
    us = [x / 1000 for x in ns[WARM:]]
    q = statistics.quantiles(us, n=100)
    return {"n": len(us), "median_us": round(statistics.median(us), 2), "p95_us": round(q[94], 2),
            "max_us": round(max(us), 2), "mean_us": round(statistics.fmean(us), 2)}
master = new_master_key()
with tempfile.TemporaryDirectory() as d:
    sid, key = EpochState(Path(d) / "s.json").next_session(master, NORAD)
    s, seal_ns, envs = Sealer(sid, key), [], []
    for f, t in items:
        a = time.perf_counter_ns(); e = s.seal(f, t); seal_ns.append(time.perf_counter_ns() - a); envs.append(e)
    v, ver_ns = Verifier(sid, key), []
    for e in envs:
        a = time.perf_counter_ns(); ok, why, _ = v.verify(e); ver_ns.append(time.perf_counter_ns() - a)
        assert ok, why
    rx, rx_ns, verdicts = Receiver(master, EpochState(Path(d) / "r.json"), NORAD, "resync"), [], {}
    for e in envs:
        a = time.perf_counter_ns(); r = rx.receive(e); rx_ns.append(time.perf_counter_ns() - a)
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    hk = []
    for _ in range(1000 + WARM):
        a = time.perf_counter_ns(); derive_session_key(master, sid, NORAD); hk.append(time.perf_counter_ns() - a)
seal, ver, rcv = st(seal_ns), st(ver_ns), st(rx_ns)
air = 8 * (256 + OVERHEAD + PHY.PHY_OVERHEAD) / PHY.BIT_RATE
air_plain = 8 * (256 + PHY.PHY_OVERHEAD) / PHY.BIT_RATE
spacing = statistics.median(b[0] - a[0] for a, b in zip(frames, frames[1:])) / 1000
share = lambda us, ref: round(100 * us / 1e6 / ref, 5)
print(json.dumps({"host": platform.node(), "machine": platform.machine(), "python": sys.version.split()[0],
  "frame_bytes": 256, "envelope_overhead_bytes": OVERHEAD, "seal": seal, "verify": ver, "receiver_receive": rcv,
  "receiver_verdicts": verdicts, "hkdf_session_key": st(hk),
  "ru_maxrss_kb_process_incl_numpy": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
  "bench_2fsk_airtime_s_per_frame": round(air, 4), "airtime_increase_from_envelope_pct": round(100 * (air - air_plain) / air_plain, 1),
  "funcube_timestamp_spacing_median_s": spacing,
  "share_pct": {"seal_plus_verify_median_over_airtime": share(seal["median_us"] + ver["median_us"], air),
                "seal_plus_verify_p95_over_airtime": share(seal["p95_us"] + ver["p95_us"], air),
                "seal_plus_verify_median_over_spacing": share(seal["median_us"] + ver["median_us"], spacing)}}, indent=1))
