"""Input checks for an unsigned recording folder, run before the detectors (detect/run_secure.py).

The detectors trust the folder: they skip files they cannot parse (so an empty or renamed folder is accepted) and take
the satellite, pass start and observation id from metadata.json (so editing it hides a replay). Fixed rules, nothing
learned. Two levels: reject = do not run the detectors; unverified = run them, but never answer accept.

Limit: file names and metadata are not signed. An attacker who rewrites both consistently passes these checks.
"""

from __future__ import annotations

import re
from pathlib import Path

from detect.frames_io import filename_time, infer_norad, read_metadata
from detect.hash_store import HashStore, qc_view

MAX_FRAMES = 2000                      # a pass has a few hundred; the detectors' causal loop is quadratic
MAX_FRAME_BYTES = 4096                 # real frames: 44 or 256 bytes
MAX_META_BYTES = 64 * 1024
MAX_AUDIO_BYTES = 100 * 2 ** 20
LAG_MIN_S, LAG_MAX_S = -300, 1800      # first frame time minus claimed pass start (batched writes: up to 30 min)
ID_RE = re.compile(r"^data_(\d+)_")


def check_input(obs_dir: Path, cfg: dict, archive: HashStore | None = None) -> list[dict]:
    """[{code, level, detail}] for one recording folder; empty list = nothing wrong."""
    d, found = Path(obs_dir), []

    def add(code, detail, level="unverified"):
        found.append({"code": code, "level": level, "detail": detail})

    demod, audio, mfile = d / "demoddata", d / "audio.ogg", d / "metadata.json"
    if any(p.is_symlink() for p in (d, demod, audio, mfile)):
        add("symlink", "the recording folder holds a symbolic link", "reject")
        return found
    meta = {}
    if mfile.exists():
        try:
            if mfile.stat().st_size > MAX_META_BYTES:
                raise ValueError("too large")
            meta = read_metadata(d)
        except Exception as e:                          # noqa: BLE001 - any parse failure is a rejection
            add("bad_metadata", f"metadata.json cannot be read ({type(e).__name__})", "reject")
    entries = list(demod.iterdir()) if demod.is_dir() else []
    if len(entries) > MAX_FRAMES:
        add("too_many_files", f"{len(entries)} files in demoddata/ (limit {MAX_FRAMES})", "reject")
        return found
    times, ids, datas, skipped = [], set(), [], 0
    for p in entries:
        if p.is_symlink():
            add("symlink", f"{p.name!r} is a symbolic link", "reject")
            continue
        try:
            t = filename_time(p.name) if p.is_file() else None
        except ValueError:
            add("bad_date", f"{p.name!r} holds an impossible date", "reject")
            continue
        if t is None:
            skipped += 1
        elif p.stat().st_size > MAX_FRAME_BYTES:
            add("frame_too_large", f"{p.name!r} is over {MAX_FRAME_BYTES} bytes", "reject")
        else:
            times.append(t)
            datas.append(p.read_bytes())
            m = ID_RE.match(p.name)
            if m:
                ids.add(int(m.group(1)))
    if skipped:
        add("skipped_files", f"{skipped} file(s) in demoddata/ have no timestamp: the detectors would ignore them")
    if audio.exists() and audio.stat().st_size > MAX_AUDIO_BYTES:
        add("audio_too_large", "audio.ogg is over 100 MB", "reject")
    if not times and not audio.exists():
        add("nothing_to_check", "no readable frame and no audio")

    qc = qc_view(cfg)
    supported = (qc["funcube"]["norad"], qc["techsat"]["norad"])
    claimed, seen = meta.get("norad"), infer_norad(datas, qc) if datas else None
    if claimed is not None and claimed not in supported:
        add("unsupported_satellite", f"NORAD {claimed}: the detectors know only {supported}")
    elif claimed is not None and seen is not None and claimed != seen:
        add("satellite_mismatch", f"metadata says NORAD {claimed}, the frames look like {seen}")
    elif claimed is None and seen is None:
        add("unknown_satellite", "the satellite cannot be identified")

    start, obs_id = meta.get("start_utc"), meta.get("obs_id")
    if start and times:
        lag = (min(times) - start).total_seconds()
        if not LAG_MIN_S <= lag <= LAG_MAX_S:
            add("start_mismatch", f"first frame is {lag:+.0f} s from the pass start claimed in metadata.json")
    if obs_id is not None and ids and ids != {obs_id}:
        add("id_mismatch", f"metadata id {obs_id} differs from the id in the file names {sorted(ids)[:3]}")
    if archive is not None and obs_id is not None and start:
        starts = {ps for tab in archive.data.values() for hits in tab.values() for o, ps, _ in hits if o == obs_id}
        claimed_start = start.strftime("%Y-%m-%dT%H:%M:%SZ")
        if starts and claimed_start not in starts:
            add("id_reused", f"observation {obs_id} is already archived with another start time")
    return found
