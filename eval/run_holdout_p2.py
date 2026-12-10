"""Phase 2 held-out evaluation (docs/HOLDOUT_P2_SPEC.md): every version side by side, run once, under signed locks.

Built on eval/run_standard_test.py (Phase N) and eval/evasion_near_copy.py (Phase O); detectors, thresholds, models
and Phase 1 data scripts are imported unchanged. Plan and paths: eval/holdout_p2.yaml.

Stages (run by the user, in this order; only this script opens data/holdout_p2/raw, and only under the locks):
  freeze-run      sign lock holdout_p2_run: this script, eval/holdout_p2.yaml, manifest, split, plan, the Phase 1
                  scripts it calls. Refused if the integrity check or the split rule fails.
  prepare         QC (data/qc.py), held-out splits, tables (data/build_tables.py), recipes (data/make_recipes.py,
                  seed 20261201) into the git-ignored work dir. No detector runs. Refused once recipes are locked.
  freeze-recipes  sign lock holdout_p2_recipes: recipe tree digest, splits, tables, prepare report.
  run             every recording of the plan through detect/run_p2.py for each replay version; resumable.
                  --shard I/N runs part I of N (observations split by id, one process per part); one marker per
                  part (markers/shard_I_of_N.json); a finished part is refused unless --post-hoc TAG (labelled
                  post hoc). report merges the parts (complete only when all N are).
  report          eval/out/holdout_p2.json + report.md, and the held-out section of eval/results_p2.md.
  status          marker and counts only.

Frames: SatNOGS station demoddata/ as in Phase 1 (no gr-satellites decoding, decision P2-44); the conda env grsat is
queried for its version only. Two locks because recipes need the held-out frame tables (decision P2-44).
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import importlib.util
import json
import math
import multiprocessing as mp
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data"))

PLAN_CONFIG = Path("eval/holdout_p2.yaml")
HOLDOUT = Path("data/holdout_p2")
PRE_LOCKS = ("holdout_p2_spec", "replay_v21", "gates_p2", "gates_p2_v21", "holdout_p2_run")
RECIPE_LOCK = "holdout_p2_recipes"
NEGATIVE = ("clean", "benign")
BENIGN_OPS = ("gain", "noise_rise", "fading", "edge_attenuation")
FRAME_OPS = ("replay", "sequence")
POST_HOC = "POST HOC"
# files of the run lock besides the plan files (code this script runs on the held-out)
RUN_LOCK_CODE = ["eval/run_holdout_p2.py", "eval/holdout_p2.yaml", "eval/run_standard_test.py", "eval/metrics.py",
                 "eval/fusion_dev.py", "data/qc.py", "data/build_tables.py", "data/build_features.py",
                 "data/make_recipes.py", "data/holdout_p2/check_integrity.py", "data/holdout_p2/config_overlay.yaml",
                 "attacks/apply.py", "attacks/replay.py", "attacks/sequence.py", "attacks/common.py",
                 "attacks/benign.py", "attacks/interference.py"]
RUN_LOCK_DATA = ["data/holdout_p2/manifest.csv", "data/holdout_p2/split.json", "data/holdout_p2/download/plan.json"]
OPTIONAL_DATA = ["data/holdout_p2/download/failures.json"]


class Refused(RuntimeError):
    """A guard failed: nothing was read from the held-out."""


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, default=_jsonable) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(p)


def _jsonable(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if math.isnan(float(v)) else float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return str(v)


# ------------------------------------------------------------------------------------------------ config
def load_plan(path: Path = PLAN_CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = deep_merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def merged_config(plan: dict, root: Path = ROOT) -> dict:
    """config.yaml + data/holdout_p2/config_overlay.yaml (signed spec) + plan config_overrides (paths only)."""
    base = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    over = yaml.safe_load((root / HOLDOUT / "config_overlay.yaml").read_text(encoding="utf-8"))
    cfg = deep_merge(deep_merge(base, over), plan.get("config_overrides") or {})
    check_paths(cfg, plan)
    return cfg


def check_paths(cfg: dict, plan: dict) -> None:
    """Every file the preparation writes must be inside the work dir (data/recipes/** etc. are frozen; make_recipes
    deletes */*.json under its recipes_dir)."""
    work = Path(plan["work_dir"]).as_posix().rstrip("/") + "/"
    written = {"download.report_dir": cfg["download"]["report_dir"], "qc.report_csv": cfg["qc"]["report_csv"],
               "qc.report_md": cfg["qc"]["report_md"], "qc.report_json": cfg["qc"]["report_json"],
               "splits.out_json": cfg["splits"]["out_json"], "tables.out_dir": cfg["tables"]["out_dir"],
               "tables.labels_csv": cfg["tables"]["labels_csv"], "attacks.recipes_dir": cfg["attacks"]["recipes_dir"],
               "attacks.report_json": cfg["attacks"]["report_json"], "download.data_md": cfg["download"]["data_md"]}
    bad = {k: v for k, v in written.items() if not (Path(v).as_posix().rstrip("/") + "/").startswith(work)}
    if bad:
        raise Refused(f"paths outside the work dir {work}: {bad}")
    if Path(cfg["download"]["raw_dir"]).as_posix() != (HOLDOUT / "raw").as_posix():
        raise Refused(f"download.raw_dir must be {HOLDOUT / 'raw'}")


def seed_p2(obs_id: int, variant_id: str, salt: int) -> int:
    """Held-out recipe seed: first 8 bytes of SHA-256('<salt>:<obs_id>:<variant_id>') (Phase 1 had no salt)."""
    return int.from_bytes(hashlib.sha256(f"{salt}:{obs_id}:{variant_id}".encode()).digest()[:8], "big")


def assign(obs_id: int, salt: str, frac: float) -> str:
    """docs/HOLDOUT_P2_SPEC.md section 2."""
    u = int(hashlib.sha256(f"{salt}{obs_id}".encode()).hexdigest()[:8], 16) / 2 ** 32
    return "holdout" if u < frac else "bench_pool"


# ------------------------------------------------------------------------------------------------- locks
def lock_file(name: str, models_dir: str) -> Path:
    return Path(models_dir) / name / "lock.json"


def require_locks(stage: str, models_dir: str = "models") -> dict:
    """All Phase 1 detector locks (as the Phase 1 standard test), the Phase 2 spec / version / gate locks, the run lock,
    and from `run` on the recipe lock. Returns the SHA-256 of every lock file (recorded in the marker)."""
    from eval.lock import LockError, require_lock
    from eval.run_standard_test import LOCKS as STD, require_locks as std_require
    names = [n for n in PRE_LOCKS if not (stage == "freeze-run" and n == "holdout_p2_run")]
    names += [RECIPE_LOCK] if stage in ("run", "report") else []
    try:
        std_require(models_dir)
        for n in names:
            require_lock(n, models_dir)
    except LockError as e:
        raise Refused(f"lock check failed: {e}") from e
    return {n: sha256_file(lock_file(n, models_dir)) for n in list(STD) + names}


def recipes_tree(recipes_dir: Path) -> str:
    """One line per recipe file: '<sha256>  <obs_id>/<variant>.json', sorted."""
    lines = [f"{sha256_file(p)}  {p.relative_to(recipes_dir).as_posix()}" for p in sorted(Path(recipes_dir).glob("*/*.json"))]
    return "\n".join(lines) + "\n"


def check_recipes_tree(work: Path, recipes_dir: Path) -> None:
    locked = (work / "recipes_tree.sha256").read_text(encoding="utf-8")
    if recipes_tree(recipes_dir) != locked:
        raise Refused("recipes differ from the locked recipe tree (recipes_tree.sha256)")


# ------------------------------------------------------------------------------------- held-out set (ids)
def load_check_integrity():
    spec = importlib.util.spec_from_file_location("check_integrity", ROOT / HOLDOUT / "check_integrity.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def holdout_plan(holdout: Path, overlay: dict) -> tuple[dict, dict]:
    """Held-out entries of plan.json, minus download failures; split.json must equal the signed rule.
    Returns ({norad: [plan entries]}, counts). Reads ids only."""
    plan = json.loads((holdout / "download" / "plan.json").read_text(encoding="utf-8"))
    sp_path = holdout / "split.json"
    if not sp_path.exists():
        raise Refused(f"{sp_path.as_posix()} missing: run data/holdout_p2/fetch_holdout.py --split first")
    split = json.loads(sp_path.read_text(encoding="utf-8"))
    fpath = holdout / "download" / "failures.json"
    failed = {int(k) for k in json.loads(fpath.read_text(encoding="utf-8"))} if fpath.exists() else set()
    salt, frac = overlay["split"]["salt"], overlay["split"]["holdout_fraction"]
    out, counts = {}, {}
    for norad, obs in plan.items():
        got = {int(k): v["set"] for k, v in split.get(str(norad), {}).items()}
        want = {int(o["obs_id"]): assign(int(o["obs_id"]), salt, frac) for o in obs}
        if got != want:
            raise Refused(f"split.json differs from the signed rule for {norad}")
        hold = [o for o in obs if want[int(o["obs_id"])] == "holdout"]
        out[str(norad)] = [o for o in hold if int(o["obs_id"]) not in failed]
        counts[str(norad)] = {"planned": len(obs), "holdout": len(hold), "bench_pool": len(obs) - len(hold),
                              "holdout_download_failed": sum(int(o["obs_id"]) in failed for o in hold),
                              "holdout_kept": len(out[str(norad)])}
    return out, counts


def incomplete_holdout(holdout: Path, hp: dict) -> list[int]:
    """Held-out ids (failures already removed) whose manifest rows lack metadata.json, audio.ogg or the planned number
    of demoddata files. Reads manifest.csv only (hashes are checked by check_integrity.py)."""
    man = pd.read_csv(holdout / "manifest.csv", dtype=str)
    by = man.groupby("obs_id")["file"].apply(set).to_dict()
    bad = []
    for obs in hp.values():
        for o in obs:
            files = by.get(str(o["obs_id"]), set())
            if not {"metadata.json", "audio.ogg"} <= files or sum(f.startswith("demoddata/") for f in files) != int(o["n_demod"]):
                bad.append(int(o["obs_id"]))
    return sorted(bad)


def holdout_splits(qc_obs: list[dict], seed: int) -> dict:
    """data/splits.json format; every held-out observation is 'test'. Flags as data/make_splits.py (audio = Phase C
    selection or audio QC of a frame-QC pass, frames = frame QC)."""
    names = {39444: "FUNCUBE-1", 25397: "TECHSAT 1B"}
    universe = [o for o in qc_obs if o.get("selected") or o.get("frame_qc")]
    sats = {}
    for n in sorted({o["norad"] for o in universe}):
        rows = [o for o in universe if o["norad"] == n]
        sats[str(n)] = {"name": names.get(n, str(n)), "test_stations": sorted({o["station_id"] for o in rows}),
                        "splits": {"test": sorted(o["obs_id"] for o in rows)}, "frame_test_extra": [],
                        "obs": {str(o["obs_id"]): {"station_id": o["station_id"],
                                                   "audio": bool(o.get("selected") or (o.get("frame_qc") and o.get("audio_qc"))),
                                                   "frames": bool(o.get("frame_qc")),
                                                   "timing_reliable": bool(o.get("timing_reliable"))} for o in rows}}
    return {"seed": seed, "source": "held-out QC report", "rules": "Phase 2 held-out: all observations are test",
            "satellites": sats}


def phase1_stations(splits_json: Path = Path("data/splits.json")) -> set[int]:
    sp = json.loads(Path(splits_json).read_text(encoding="utf-8"))
    return {int(f["station_id"]) for s in sp["satellites"].values() for f in s["obs"].values()}


# ------------------------------------------------------------------------------------------- freeze stages
def run_lock_files(holdout: Path = HOLDOUT) -> list[Path]:
    files = [Path(f) for f in RUN_LOCK_CODE + RUN_LOCK_DATA]
    files += [Path(f) for f in OPTIONAL_DATA if Path(f).exists()]
    missing = [f.as_posix() for f in files if not f.exists()]
    if missing:
        raise Refused(f"files missing for the run lock: {missing}")
    return files


def stage_freeze_run(plan: dict, models_dir: str) -> dict:
    from eval.lock import freeze
    if lock_file("holdout_p2_run", models_dir).exists():
        raise Refused("holdout_p2_run is already frozen")
    require_locks("freeze-run", models_dir)
    rc = load_check_integrity().main()
    if rc != 0:
        raise Refused("data/holdout_p2/check_integrity.py reported a problem (see above): download not complete")
    overlay = yaml.safe_load((HOLDOUT / "config_overlay.yaml").read_text(encoding="utf-8"))
    hp, counts = holdout_plan(HOLDOUT, overlay)
    bad = incomplete_holdout(HOLDOUT, hp)
    if bad:
        raise Refused(f"{len(bad)} held-out observations incomplete in the manifest (finish fetch_robust.py, or let it "
                      f"record them in failures.json): {bad[:20]}")
    m = freeze("holdout_p2_run", run_lock_files(), models_dir)
    return {"lock": lock_file("holdout_p2_run", models_dir).as_posix(), "created_utc": m["created_utc"],
            "n_files": len(m["files"]), "holdout": counts}


def stage_freeze_recipes(plan: dict, models_dir: str) -> dict:
    from eval.lock import freeze
    require_locks("prepare", models_dir)
    if lock_file(RECIPE_LOCK, models_dir).exists():
        raise Refused(f"{RECIPE_LOCK} is already frozen")
    cfg = merged_config(plan)
    work = Path(plan["work_dir"])
    check_recipes_tree(work, Path(cfg["attacks"]["recipes_dir"]))
    files = [work / "recipes_tree.sha256", work / "prepare_report.json", Path(cfg["attacks"]["report_json"]),
             Path(cfg["splits"]["out_json"]), Path(cfg["tables"]["out_dir"]) / "observations.csv",
             Path(cfg["tables"]["out_dir"]) / "frames.csv", work / "config_run.yaml"]
    m = freeze(RECIPE_LOCK, files, models_dir)
    return {"lock": lock_file(RECIPE_LOCK, models_dir).as_posix(), "created_utc": m["created_utc"], "files": m["files"]}


# ----------------------------------------------------------------------------------------------- prepare
def stage_prepare(plan: dict, models_dir: str) -> dict:
    locks = require_locks("prepare", models_dir)
    if lock_file(RECIPE_LOCK, models_dir).exists():
        raise Refused(f"{RECIPE_LOCK} exists: the recipes are frozen, prepare is not run again")
    if read_markers(Path(plan["out_dir"])):
        raise Refused("a run marker exists: prepare is not run again")
    if load_check_integrity().main() != 0:
        raise Refused("integrity check failed")
    cfg = merged_config(plan)
    hp, counts = holdout_plan(HOLDOUT, cfg)
    if incomplete_holdout(HOLDOUT, hp):
        raise Refused("held-out observations incomplete in the manifest")
    work = Path(plan["work_dir"])
    work.mkdir(parents=True, exist_ok=True)
    cfg_path = work / "config_run.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8", newline="\n")
    write_json(Path(cfg["download"]["report_dir"]) / "plan.json", hp)
    t0 = time.perf_counter()
    import qc as QC
    QC.main(["--config", str(cfg_path)])                      # Phase 1 QC, unchanged
    qcr = json.loads(Path(cfg["qc"]["report_json"]).read_text(encoding="utf-8"))
    splits = holdout_splits(qcr["observations"], cfg["seed"])
    write_json(Path(cfg["splits"]["out_json"]), splits)
    import build_tables
    build_tables.main(["--config", str(cfg_path)])            # Phase 1 tables, unchanged
    import make_recipes as MR
    salt = int(plan["recipe_seed"])
    MR.recipe_seed = lambda o, v: seed_p2(o, v, salt)        # only the seed changes (spec section 4)
    MR.main(["--config", str(cfg_path)])
    recipes_dir = Path(cfg["attacks"]["recipes_dir"])
    (work / "recipes_tree.sha256").write_text(recipes_tree(recipes_dir), encoding="utf-8", newline="\n")
    seen = phase1_stations()
    rep = {"created_utc": utc(), "locks": locks, "holdout_ids": counts, "qc_summary": qcr["summary"],
           "evaluated": {n: {"n_obs": len(s["splits"]["test"]),
                             "n_audio": sum(f["audio"] for f in s["obs"].values()),
                             "n_frames": sum(f["frames"] for f in s["obs"].values()),
                             "stations": len(s["test_stations"]),
                             "stations_seen_phase1": sorted(set(s["test_stations"]) & seen),
                             "stations_new": sorted(set(s["test_stations"]) - seen)}
                         for n, s in splits["satellites"].items()},
           "audio_qc_pass_not_selected_keep_first": sum(1 for o in qcr["observations"]
                                                        if o.get("audio_qc") and not o.get("selected")),
           "recipes": json.loads(Path(cfg["attacks"]["report_json"]).read_text(encoding="utf-8")),
           "recipe_seed": salt, "recipes_tree_sha256": sha256_file(work / "recipes_tree.sha256"),
           "runtime_s": round(time.perf_counter() - t0, 1)}
    rep["recipes"].pop("skipped", None)
    write_json(work / "prepare_report.json", rep)
    return rep


# ----------------------------------------------------------------------------------------------- run plan
def group_key(rec: dict) -> str:
    if rec["group"] != "evasion":
        return rec["group"]
    return "evasion_cross_pass" if any(o["type"] == "replay" for o in rec["operations"]) else "evasion_audio"


def family_of(rec: dict, condition: str) -> str:
    if condition == "near_copy":
        return "near_copy"
    if condition == "exact":
        return "near_copy_exact_control"
    g = rec["group"]
    if g == "evasion":
        return "evasion_" + str(rec["operations"][-1].get("subtype"))
    return {"replay": "replay_intra_pass", "snrgrid": "interference_snrgrid", "combo": "standard_combo"}.get(g, g)


def reduced_out(recipes: list[dict], reduction: dict | None) -> set[tuple[int, str]]:
    """Pre-registered reduction (eval/holdout_p2.yaml `reduction`, off unless enabled): for each observation and each
    reduced group, keep the first `keep[group]` recipes in increasing order of their seed (SHA-256 with salt 20261201),
    ties by variant id. Same count for every observation, hence for every station; no family is removed. Returns the
    (obs_id, variant_id) pairs whose full recording is dropped (frames-only and near-copy conditions are kept)."""
    if not reduction or not reduction.get("enabled"):
        return set()
    keep, by = reduction["keep"], {}
    for r in recipes:
        if r["group"] in keep:
            by.setdefault((int(r["obs_id"]), r["group"]), []).append(r)
    drop = set()
    for (oid, g), rs in by.items():
        rs = sorted(rs, key=lambda r: (int(r["seed"]), r["variant_id"]))
        drop |= {(oid, r["variant_id"]) for r in rs[int(keep[g]):]}
    return drop


def plan_recordings(recipes_dir: Path, tiers: list[dict], reduction: dict | None = None) -> dict:
    """{tier name: {obs_id: [(variant_id, condition), ...]}} from the recipe files (no raw data)."""
    out = {t["name"]: {} for t in tiers}
    recipes = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(recipes_dir).glob("*/*.json"))]
    drop = reduced_out(recipes, reduction)
    for rec in recipes:
        g, oid = group_key(rec), int(rec["obs_id"])
        has_replay = any(o["type"] == "replay" for o in rec["operations"])
        for t in tiers:
            conds = []
            if g in t["groups"] and not (t["mode"] == "full" and (oid, rec["variant_id"]) in drop):
                conds.append(t["mode"])
            if "near_copy" in t["groups"] and has_replay:
                conds += ["exact", "near_copy"]
            if conds:
                out[t["name"]].setdefault(oid, []).extend((rec["variant_id"], c) for c in conds)
    return out


def result_path(out_dir: Path, oid: int, vid: str, condition: str) -> Path:
    return Path(out_dir) / "runs" / str(oid) / f"{vid}__{condition}.json"


# ------------------------------------------------------------------------------------------- recordings
@contextlib.contextmanager
def shared_audio_front():
    """Within one recording, the audio front end and the line screen (identical for every replay version: same audio,
    same config) are computed once and reused; detect/run.py is not edited (wrapper, as detect/run_p2_s3.py)."""
    from detect import line_screen as LS
    from detect import run as R
    saved_aw, saved_ls = R.audio_windows, LS.screen_audio
    cache: dict = {}

    def audio_windows(path, cfg):
        k = ("aw", str(path))
        if k not in cache:
            cache[k] = saved_aw(path, cfg)
        win, y, sr, info = cache[k]
        return win.copy(), y, sr, copy.deepcopy(info)

    def screen_audio(y, sr, band, qc, downlink):
        k = ("ls", id(y), sr, tuple(band), json.dumps(downlink, sort_keys=True, default=str))
        if k not in cache:
            cache[k] = saved_ls(y, sr, band, qc, downlink)
        return copy.deepcopy(cache[k])

    R.audio_windows, LS.screen_audio = audio_windows, screen_audio
    try:
        yield cache
    finally:
        R.audio_windows, LS.screen_audio = saved_aw, saved_ls
        cache.clear()


def frame_only_recipe(rec: dict) -> dict:
    """Frame operations only, replay without the audio paste (as eval/evasion_near_copy.py, Phase O)."""
    return {**rec, "operations": [{**o, "audio": False} if o["type"] == "replay" else o for o in rec["operations"]
                                  if o["type"] in FRAME_OPS]}


def apply_near_copy(res: dict, norad: int, qc: dict, oid: int, vid: str, salt: int) -> int:
    """One byte changed in every replayed frame (attacks.replay.near_copy), seeded with the held-out salt."""
    from attacks.replay import near_copy
    n = 0
    for k, f in enumerate(res["frames"]):
        if f.get("attack_type") == "replay":
            f["hex"], f["near_copy_byte"] = near_copy(f["hex"], norad, qc, seed_p2(oid, f"{vid}:near_copy:{k}", salt))
            n += 1
    return n


def truth_from_res(res: dict, rec: dict, ref: dict | None = None) -> dict:
    """Recording truth (eval/fusion_dev.truth format) from the applied recipe's frame labels. The 'strongest' evasion
    stores no frequency in its recipe: it is resolved as attacks.interference does (needs the clean ref powers)."""
    from attacks.interference import resolve_f0
    att = {f["filename"]: f"{f.get('attack_type', '')}:{f.get('subtype') or ''}" for f in res["frames"] if f.get("is_attack")}
    ops = [o for o in rec["operations"] if o["type"] == "interference"]
    ops = [{**o, "f0_hz": resolve_f0(o, ref)} if o.get("f0_hz") == "strongest" and ref is not None else o for o in ops]
    return {"attacked_frames": att, "interference": ops,
            "benign": [o["type"] for o in rec["operations"] if o["type"] in BENIGN_OPS]}


def score_versions(rec: dict, outs: dict, t: dict, duration: float) -> list[dict]:
    from eval.run_standard_test import score
    rows = []
    for v, out in outs.items():
        r = score(rec, out, t, duration)
        r.update(version=v, attacked=rec["group"] not in NEGATIVE,
                 n_frames=int(out.get("detectors", {}).get("replay", {}).get("n_frames", 0)),
                 replay_version_run=out.get("replay_version"))
        rows.append(r)
    return rows


def run_unit(args: tuple) -> dict:
    """One tier of one observation: every listed recording, every version. Resumable per recording."""
    tier, oid, items, cfg_path, plan, scratch = args
    try:
        return _run_unit(tier, oid, items, cfg_path, plan, scratch)
    except Exception as e:                                    # reported, never hidden
        return {"tier": tier["name"], "obs_id": oid, "error": f"{type(e).__name__}: {e}"}


def _run_unit(tier, oid, items, cfg_path, plan, scratch) -> dict:
    from attacks.apply import apply_recipe
    from build_features import load_clean
    from detect import run_p2 as P2
    from detect.hash_store import qc_view
    from eval.run_standard_test import write_folder
    cfg = yaml.safe_load(Path(cfg_path).read_text(encoding="utf-8"))
    out_dir, salt = Path(plan["_out"]), int(plan["recipe_seed"])
    todo = [(v, c) for v, c in items if not result_path(out_dir, oid, v, c).exists()]
    if not todo:
        return {"tier": tier["name"], "obs_id": oid, "n": 0}
    obs = pd.read_csv(Path(cfg["tables"]["out_dir"]) / "observations.csv").set_index("obs_id")
    sp = json.loads(Path(cfg["splits"]["out_json"]).read_text(encoding="utf-8"))
    flags = {int(i): f for s in sp["satellites"].values() for i, f in s["obs"].items()}
    full = tier["mode"] == "full"
    clean = load_clean(oid, cfg, obs.loc[oid], flags[oid] if full else {**flags[oid], "audio": False})
    cache = {}

    def load_source(o):
        if o not in cache:
            cache[o] = load_clean(int(o), cfg, obs.loc[int(o)], {**flags[int(o)], "audio": False})
        return cache[o]

    qc = qc_view(cfg)
    dur = float(obs.loc[oid, "duration_s"]) if pd.notna(obs.loc[oid, "duration_s"]) else 0.0
    rdir = Path(cfg["attacks"]["recipes_dir"]) / str(oid)
    seen = phase1_stations()
    for vid, cond in todo:
        rec = json.loads((rdir / f"{vid}.json").read_text(encoding="utf-8"))
        run_rec = rec if cond == "full" else frame_only_recipe(rec)
        res = apply_recipe(run_rec, clean, load_source)
        n_mod = 0
        if cond != "full":
            res["audio"] = None
        if cond == "near_copy":
            n_mod = apply_near_copy(res, clean["norad"], qc, oid, vid, salt)
        t = truth_from_res(res, run_rec, clean.get("ref"))
        d = Path(tempfile.mkdtemp(prefix=f"ho_{oid}_", dir=scratch))
        outs = {}
        try:
            write_folder(d, res, clean)
            with shared_audio_front():
                for v in plan["versions"]:
                    outs[v] = P2.run(d, cfg, v)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        station = int(flags[oid]["station_id"])
        write_json(result_path(out_dir, oid, vid, cond), {
            "label": plan["_label"], "obs_id": oid, "norad": int(obs.loc[oid, "norad"]), "station": station, "seen_station": station in seen,
            "timing_reliable": bool(flags[oid]["timing_reliable"]), "variant_id": vid, "group": rec["group"],
            "family": family_of(rec, cond), "condition": cond, "tier": tier["name"], "n_near_copy_bytes": n_mod,
            "rows": score_versions(run_rec, outs, t, dur)})
    return {"tier": tier["name"], "obs_id": oid, "n": len(todo)}


# ------------------------------------------------------------------------------------------- run / marker
def grsat_version(env: str) -> dict:
    """Provenance only: the frame decoder is not called (decision P2-44)."""
    exe = shutil.which("conda")
    if not exe:
        return {"available": False, "reason": "conda not on PATH"}
    try:
        p = subprocess.run([exe, "run", "-n", env, "gr_satellites", "--version"], capture_output=True, text=True,
                           timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"available": False, "reason": f"{type(e).__name__}: {e}"}
    return {"available": p.returncode == 0, "output": (p.stdout + p.stderr).strip()[:300], "returncode": p.returncode}


def run_dir(plan: dict, post_hoc: str | None) -> Path:
    return Path(plan["posthoc_dir"]) / post_hoc if post_hoc else Path(plan["out_dir"])


def parse_shard(text: str | None) -> tuple[int, int]:
    """'i/n' (1 <= i <= n) -> (i, n); None -> (1, 1)."""
    if not text:
        return 1, 1
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError as e:
        raise Refused(f"--shard must be i/n, got {text!r}") from e
    if not 1 <= i <= n:
        raise Refused(f"--shard {text}: need 1 <= i <= n")
    return i, n


def shard_ids(all_ids, i: int, n: int) -> set[int]:
    """Deterministic split by observation id: the sorted ids of the locked recipe tree, round robin (id k -> part
    k mod n + 1). Parts differ in size by at most one observation."""
    return {o for k, o in enumerate(sorted(set(int(x) for x in all_ids))) if k % n == i - 1}


def marker_path(out: Path, i: int, n: int) -> Path:
    return Path(out) / "markers" / f"shard_{i}_of_{n}.json"


def read_markers(out: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((Path(out) / "markers").glob("shard_*_of_*.json"))]


def open_marker(plan: dict, post_hoc: str | None, resume: bool, locks: dict, provenance: dict,
                shard: tuple[int, int] = (1, 1)) -> dict:
    """One marker per part. A part runs once: an interrupted part continues only with --resume and identical locks; a
    finished part is never run again (--post-hoc TAG writes elsewhere, labelled post hoc). Every part of a run uses
    the same n."""
    i, n = shard
    if post_hoc:
        if not read_markers(Path(plan["out_dir"])):
            raise Refused("no first run yet: a post hoc run comes after the first run")
        if not post_hoc.replace("-", "").replace("_", "").isalnum():
            raise Refused("post hoc tag: letters, digits, - and _ only")
    out = run_dir(plan, post_hoc)
    other_n = {m["shard"][1] for m in read_markers(out)}
    if other_n - {n}:
        raise Refused(f"this run was started with {sorted(other_n)} parts; --shard must use the same n")
    path = marker_path(out, i, n)
    if path.exists():
        m = json.loads(path.read_text(encoding="utf-8"))
        if m["status"] == "complete":
            raise Refused(f"{path.as_posix()}: this part is complete; a new run needs --post-hoc <new tag>"
                          if not post_hoc else f"post hoc run {post_hoc}, part {i}/{n} is complete; use another tag")
        if not resume:
            raise Refused(f"{path.as_posix()}: an interrupted part exists; continue it with --resume")
        if m["locks"] != locks:
            raise Refused("locks changed since this part started: it cannot be resumed")
        m.setdefault("resumed_utc", []).append(utc())
    else:
        m = {"run_id": sha256_bytes(f"{utc()}{post_hoc}{i}/{n}".encode())[:12], "started_utc": utc(),
             "status": "started", "shard": [i, n], "post_hoc": bool(post_hoc),
             "label": f"{POST_HOC}: {post_hoc}" if post_hoc else "first run",
             "locks": locks, "provenance": provenance, "tiers_complete": [], "errors": []}
    write_json(path, m)
    return m


def stage_run(plan: dict, models_dir: str, resume: bool, post_hoc: str | None, scratch: str | None,
              runner=None, shard: tuple[int, int] = (1, 1)) -> dict:
    locks = require_locks("run", models_dir)
    cfg_path = Path(plan["work_dir"]) / "config_run.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    check_paths(cfg, plan)
    check_recipes_tree(Path(plan["work_dir"]), Path(cfg["attacks"]["recipes_dir"]))
    prov = {"frame_decoder": "SatNOGS station demoddata (Phase 1); gr-satellites not called",
            "gr_satellites": grsat_version(plan["grsat_provenance"]["conda_env"]),
            "gr_satellites_expected": plan["grsat_provenance"]["expected"]}
    m = open_marker(plan, post_hoc, resume, locks, prov, shard)
    out = run_dir(plan, post_hoc)
    mpath = marker_path(out, *shard)
    rplan = plan_recordings(Path(cfg["attacks"]["recipes_dir"]), plan["tiers"], plan.get("reduction"))
    mine = shard_ids([p.name for p in Path(cfg["attacks"]["recipes_dir"]).iterdir() if p.is_dir()], *shard)
    m["obs_ids"] = sorted(mine)
    p = {**plan, "_out": str(out), "_label": m["label"]}
    scratch = scratch or tempfile.gettempdir()
    runner = runner or _pool_runner
    for tier in plan["tiers"]:
        if tier["name"] in m["tiers_complete"]:
            continue
        units = [(tier, oid, items, str(cfg_path), p, scratch) for oid, items in sorted(rplan[tier["name"]].items())
                 if oid in mine]
        print(f"[holdout_p2 {m['label']} part {shard[0]}/{shard[1]}] {tier['name']}: {len(units)} observations, "
              f"{sum(len(u[2]) for u in units)} recordings x {len(plan['versions'])} versions", file=sys.stderr, flush=True)
        errs = [r for r in runner(units) if "error" in r]
        m["errors"] += errs
        if not errs:
            m["tiers_complete"].append(tier["name"])
        write_json(mpath, m)
    if len(m["tiers_complete"]) == len(plan["tiers"]):
        m.update(status="complete", finished_utc=utc())
        write_json(mpath, m)
    return m


def merged_marker(out: Path) -> dict:
    """The parts of one run as one marker: complete only if all n parts are; a tier is complete only if it is in every
    part; the parts must share the locks."""
    ms = read_markers(out)
    if not ms:
        raise Refused(f"{(Path(out) / 'markers').as_posix()}: no run marker, nothing to report")
    n = ms[0]["shard"][1]
    if {m["shard"][1] for m in ms} != {n}:
        raise Refused("markers with different part counts in one run")
    if any(m["locks"] != ms[0]["locks"] for m in ms):
        raise Refused("parts of this run ran under different locks")
    present = sorted(m["shard"][0] for m in ms)
    tiers = set(ms[0]["tiers_complete"])
    for m in ms[1:]:
        tiers &= set(m["tiers_complete"])
    allp = present == list(range(1, n + 1))
    return {"run_id": "+".join(m["run_id"] for m in ms), "label": ms[0]["label"], "post_hoc": ms[0]["post_hoc"],
            "started_utc": min(m["started_utc"] for m in ms),
            "finished_utc": max(m["finished_utc"] for m in ms) if allp and all(m.get("finished_utc") for m in ms) else None,
            "status": "complete" if allp and all(m["status"] == "complete" for m in ms) else "started",
            "parts": {"n": n, "present": present, "missing": sorted(set(range(1, n + 1)) - set(present)),
                      "status": {m["shard"][0]: m["status"] for m in ms}},
            "tiers_complete": sorted(tiers) if allp else [], "locks": ms[0]["locks"],
            "provenance": ms[0]["provenance"], "errors": [e for m in ms for e in m["errors"]]}


def _pool_runner(units: list) -> list:
    res, t0 = [], time.perf_counter()
    with mp.get_context("spawn").Pool(1, maxtasksperchild=1) as pool:    # one worker per part (--shard for more)
        for i, r in enumerate(pool.imap_unordered(run_unit, units)):
            res.append(r)
            print(f"  {i + 1}/{len(units)} {r} {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    return res


# ------------------------------------------------------------------------------------------------ report
def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if n == 0:
        return [None, None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(p, 4), round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def rate(d: pd.DataFrame, col: str, boot: dict | None = None) -> dict:
    s = d[col].dropna().astype(float) if col in d else pd.Series(dtype=float)
    k, n = int(s.sum()), int(len(s))
    r = {"k": k, "n": n, "rate_wilson95": wilson(k, n), "n_obs": int(d.loc[s.index, "obs_id"].nunique()) if n else 0}
    if boot and n:
        from eval.metrics import bootstrap_ci
        per_obs = d.loc[s.index].groupby("obs_id")[col].apply(lambda x: x.dropna().astype(float).mean())
        m, lo, hi = bootstrap_ci(per_obs.to_numpy(float), boot["n"], boot["ci"], boot["seed"])
        r["per_obs_mean_boot95"] = [round(m, 4), round(lo, 4), round(hi, 4)]
    return r


FAMILY_METRICS = {"standard_combo": ["replay_detected", "sequence_detected", "interference_detected",
                                     "all_three_detected", "alarm"],
                  "replay_intra_pass": ["replay_detected", "alarm"], "evasion_cross_pass": ["replay_detected", "alarm"],
                  "near_copy": ["replay_detected", "alarm"], "near_copy_exact_control": ["replay_detected", "alarm"],
                  "sequence": ["sequence_detected", "sequence_named_correctly", "alarm"]}
AUDIO_METRICS = ["interference_detected", "alarm"]


def load_rows(out: Path) -> pd.DataFrame:
    rows = []
    for p in sorted((Path(out) / "runs").glob("*/*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        meta = {k: r[k] for k in ("obs_id", "norad", "station", "seen_station", "timing_reliable", "variant_id",
                                  "group", "family", "condition", "tier")}
        for x in r["rows"]:
            rows.append({**meta, **{k: v for k, v in x.items() if k not in ("alerts", "timing_s", "variant_id", "group")}})
    df = pd.DataFrame(rows)
    if len(df):
        df["alarm"] = df["verdict"] != "accept"
    return df


def false_alarms(neg: pd.DataFrame, boot: dict) -> dict:
    r = {"all": rate(neg, "alarm", boot), "clean": rate(neg[neg.group == "clean"], "alarm", boot),
         "benign": rate(neg[neg.group == "benign"], "alarm", boot),
         "seen_stations": rate(neg[neg.seen_station], "alarm", boot),
         "new_stations": rate(neg[~neg.seen_station], "alarm", boot),
         "per_satellite": {str(k): rate(g, "alarm", boot) for k, g in neg.groupby("norad")},
         "per_station": {str(k): {"seen_phase1": bool(g.seen_station.iloc[0]), "norad": sorted(map(int, g.norad.unique())),
                                  **rate(g, "alarm")} for k, g in neg.groupby("station")}}
    fp, nf = int(neg["replay_fp_frames"].sum()), int(neg["n_frames"].sum())
    r["replay_frames_named_replay"] = {"k": fp, "n": nf, "rate_wilson95": wilson(fp, nf)}
    r["alert_names"] = dict(Counter(n for v in neg["alert_names"] for n in v))
    return r


def family_detection(d: pd.DataFrame, fam: str, boot: dict) -> dict:
    mets = FAMILY_METRICS.get(fam, AUDIO_METRICS)
    r = {m: rate(d, m, boot) for m in mets}
    r["per_satellite"] = {str(k): {m: rate(g, m)["rate_wilson95"] for m in mets} for k, g in d.groupby("norad")}
    r["seen_vs_new_station"] = {("seen" if k else "new"): {m: rate(g, m)["rate_wilson95"] for m in mets}
                                for k, g in d.groupby("seen_station")}
    if fam == "sequence" or fam == "standard_combo":
        r["sequence_by_subtype"] = {str(k): rate(g, "sequence_detected")["rate_wilson95"]
                                    for k, g in d.groupby("sequence_subtype")}
    if fam == "interference_snrgrid" and "snr_db" in d:
        r["by_snr_db"] = {str(int(k)): rate(g, "interference_detected")["rate_wilson95"] for k, g in d.groupby("snr_db")}
    return r


def build_report(plan: dict, post_hoc: str | None = None) -> dict:
    out = run_dir(plan, post_hoc)
    m = merged_marker(out)
    base = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    boot = {**base["detectors"]["bootstrap"], "seed": base["seed"]}
    df = load_rows(out)
    work = Path(plan["work_dir"])
    prep = json.loads((work / "prepare_report.json").read_text(encoding="utf-8")) if (work / "prepare_report.json").exists() else {}
    cfg_path = work / "config_run.yaml"
    rplan = {}
    if cfg_path.exists():
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        rplan = plan_recordings(Path(cfg["attacks"]["recipes_dir"]), plan["tiers"], plan.get("reduction"))
    done = Counter(df.drop_duplicates(["obs_id", "variant_id", "condition"])["tier"]) if len(df) else Counter()
    comp = {t["name"]: {"expected_recordings": sum(len(v) for v in rplan.get(t["name"], {}).values()),
                        "done_recordings": int(done.get(t["name"], 0)),
                        "complete": t["name"] in m["tiers_complete"]} for t in plan["tiers"]}
    rep = {"label": m["label"], "post_hoc": m["post_hoc"], "run_id": m["run_id"], "started_utc": m["started_utc"],
           "finished_utc": m.get("finished_utc"), "status": m["status"], "locks": m["locks"],
           "provenance": m["provenance"], "errors": m["errors"], "completeness": comp, "parts": m["parts"],
           "reduction": plan.get("reduction"),
           "stopping_rule": "only tiers complete for every observation are results; others are 'incomplete'",
           "data": {k: prep.get(k) for k in ("holdout_ids", "evaluated", "audio_qc_pass_not_selected_keep_first",
                                             "recipes", "recipe_seed", "recipes_tree_sha256")},
           "versions": plan["versions"], "excluded_versions": plan["excluded_versions"],
           "unknown_families": plan["unknown_families"], "false_alarms": {}, "detection_known": {},
           "detection_unknown": {}, "generated_utc": utc()}
    if not len(df):
        return rep
    tier_ok = {t["name"]: t["name"] in m["tiers_complete"] for t in plan["tiers"]}
    for v, dv in df.groupby("version"):
        neg = dv[dv.group.isin(NEGATIVE) & (dv.condition == "full")]
        rep["false_alarms"][v] = false_alarms(neg, boot) if len(neg) else {}
        att = dv[~dv.group.isin(NEGATIVE)]
        for fam, g in att.groupby("family"):
            block = "detection_unknown" if fam in plan["unknown_families"] else "detection_known"
            r = family_detection(g, fam, boot)
            r["status"] = "result" if all(tier_ok.get(t, False) for t in g["tier"].unique()) else "incomplete"
            rep[block].setdefault(v, {})[fam] = r
    return rep


def fmt(r: dict | None) -> str:
    if not r or not r.get("n"):
        return "–"
    p, lo, hi = r["rate_wilson95"]
    return f"{r['k']}/{r['n']} = {p:.3f} [{lo:.3f}, {hi:.3f}]"


def markdown(rep: dict) -> str:
    vs = rep["versions"]
    tag = f" – **{rep['label']}**" if rep["post_hoc"] else ""
    L = [f"# Phase 2 held-out evaluation{tag}", "",
         f"Run {rep['run_id']} ({rep['label']}), started {rep['started_utc']}, status **{rep['status']}**. "
         "Rates: k/n [Wilson 95 %]; JSON also has per-observation means with bootstrap CIs over observations.", "",
         "## 1. False alarms (clean + benign recordings not accepted)", "",
         "| scope | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
    fa = rep["false_alarms"]
    for key, name in [("all", "all held-out"), ("clean", "clean"), ("benign", "benign"),
                      ("seen_stations", "stations seen in Phase 1"), ("new_stations", "new stations"),
                      ("replay_frames_named_replay", "frames named replay (frame level)")]:
        L.append(f"| {name} | " + " | ".join(fmt(fa.get(v, {}).get(key)) for v in vs) + " |")
    stations = sorted({s for v in vs for s in fa.get(v, {}).get("per_station", {})}, key=int)
    if stations:
        L += ["", "Per station:", "", "| station | seen | " + " | ".join(vs) + " |", "|---|---|" + "---|" * len(vs)]
        for s in stations:
            seen = next(fa[v]["per_station"][s]["seen_phase1"] for v in vs if s in fa.get(v, {}).get("per_station", {}))
            L.append(f"| {s} | {'yes' if seen else 'no'} | " +
                     " | ".join(fmt(fa.get(v, {}).get("per_station", {}).get(s)) for v in vs) + " |")
    for block, title in [("detection_known", "## 2. Detection, known attack families"),
                         ("detection_unknown", "## 3. Detection, unknown attack families (evasions, near-copy)")]:
        fams = sorted({f for v in vs for f in rep[block].get(v, {})})
        L += ["", title, "", "| family | metric | " + " | ".join(vs) + " | status |", "|---|---|" + "---|" * len(vs) + "---|"]
        for f in fams:
            mets = FAMILY_METRICS.get(f, AUDIO_METRICS)
            for mt in mets:
                st = next((rep[block][v][f]["status"] for v in vs if f in rep[block].get(v, {})), "")
                L.append(f"| {f} | {mt} | " + " | ".join(fmt(rep[block].get(v, {}).get(f, {}).get(mt)) for v in vs)
                         + f" | {st} |")
    L += ["", "## 4. Data, completeness, exclusions", "",
          f"- Completeness: {json.dumps(rep['completeness'])}",
          f"- Errors: {len(rep['errors'])} {json.dumps(rep['errors'])[:500]}",
          f"- Held-out ids: {json.dumps((rep['data'] or {}).get('holdout_ids'))}",
          f"- Evaluated: {json.dumps((rep['data'] or {}).get('evaluated'))}",
          f"- Excluded versions: {json.dumps(rep['excluded_versions'])}",
          f"- Frame source: {rep['provenance'].get('frame_decoder')}; gr-satellites: "
          f"{json.dumps(rep['provenance'].get('gr_satellites'))}", ""]
    return "\n".join(L)


def results_section(rep: dict, json_path: str) -> str:
    vs = rep["versions"]
    fa = rep["false_alarms"]
    known, unk = rep["detection_known"], rep["detection_unknown"]
    title = f"## Held-out (Phase 2){' – ' + rep['label'] if rep['post_hoc'] else ''}"
    L = [title, "",
         f"Generated by `eval/run_holdout_p2.py report` ({rep['generated_utc']}), run {rep['run_id']}, "
         f"status {rep['status']}. Source: `{json_path}`. Decisions P2-05, P2-15, P2-16, P2-43, P2-44. "
         "Interference v2, sequence v1 and the locked fusion in every column; excluded versions listed in the JSON.", "",
         "| metric | " + " | ".join(f"replay {v}" for v in vs) + " |", "|---|" + "---|" * len(vs),
         "| **false alarm, all** | " + " | ".join(fmt(fa.get(v, {}).get("all")) for v in vs) + " |",
         "| false alarm, Phase 1 stations | " + " | ".join(fmt(fa.get(v, {}).get("seen_stations")) for v in vs) + " |",
         "| false alarm, new stations | " + " | ".join(fmt(fa.get(v, {}).get("new_stations")) for v in vs) + " |",
         "| frames named replay on negatives | " + " | ".join(fmt(fa.get(v, {}).get("replay_frames_named_replay")) for v in vs) + " |",
         "| standard scenario, all three detected | " + " | ".join(fmt(known.get(v, {}).get("standard_combo", {}).get("all_three_detected")) for v in vs) + " |",
         "| replay (intra pass) detected | " + " | ".join(fmt(known.get(v, {}).get("replay_intra_pass", {}).get("replay_detected")) for v in vs) + " |",
         "| unknown: near-copy replay detected | " + " | ".join(fmt(unk.get(v, {}).get("near_copy", {}).get("replay_detected")) for v in vs) + " |",
         "| unknown: cross-pass replay detected | " + " | ".join(fmt(unk.get(v, {}).get("evasion_cross_pass", {}).get("replay_detected")) for v in vs) + " |",
         ""]
    return "\n".join(L)


def update_results_md(path: Path, section: str, key: str) -> None:
    """Replace the block between <!-- holdout_p2:KEY:begin --> and :end (append it if absent)."""
    b, e = f"<!-- holdout_p2:{key}:begin -->", f"<!-- holdout_p2:{key}:end -->"
    text = Path(path).read_text(encoding="utf-8")
    block = f"{b}\n{section}\n{e}"
    if b in text and e in text:
        text = text[:text.index(b)] + block + text[text.index(e) + len(e):]
    else:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    Path(path).write_text(text, encoding="utf-8", newline="\n")


def stage_report(plan: dict, models_dir: str, post_hoc: str | None) -> dict:
    require_locks("report", models_dir)
    rep = build_report(plan, post_hoc)
    out = run_dir(plan, post_hoc)
    jpath = Path(plan["report_json"]) if not post_hoc else Path(plan["posthoc_dir"]) / f"holdout_p2_{post_hoc}.json"
    write_json(jpath, rep)
    (out / "report.md").write_text(markdown(rep), encoding="utf-8", newline="\n")
    update_results_md(Path(plan["results_md"]), results_section(rep, jpath.as_posix()),
                      "first" if not post_hoc else f"posthoc:{post_hoc}")
    return {"report_json": jpath.as_posix(), "report_md": (out / "report.md").as_posix(), "status": rep["status"],
            "label": rep["label"]}


def stage_status(plan: dict, post_hoc: str | None) -> dict:
    out = run_dir(plan, post_hoc)
    m = read_markers(out)
    n = len(list((out / "runs").glob("*/*.json"))) if (out / "runs").exists() else 0
    return {"markers": m, "recordings_done": n,
            "locks_present": {k: lock_file(k, "models").exists() for k in PRE_LOCKS + (RECIPE_LOCK,)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 2 held-out evaluation (run once, under locks)")
    ap.add_argument("stage", choices=["freeze-run", "prepare", "freeze-recipes", "run", "report", "status"])
    ap.add_argument("--plan", default=str(PLAN_CONFIG))
    ap.add_argument("--models-dir", default="models")
    ap.add_argument("--resume", action="store_true", help="continue an interrupted run (same locks)")
    ap.add_argument("--post-hoc", default=None, metavar="TAG", help="a run after the first one, labelled post hoc")
    ap.add_argument("--scratch", default=None, help="folder for the temporary recording folders")
    ap.add_argument("--shard", default=None, metavar="I/N",
                    help="run part I of N (observations split by id); start all N parts; report merges them")
    a = ap.parse_args(argv)
    plan = load_plan(Path(a.plan))
    try:
        if a.stage == "freeze-run":
            r = stage_freeze_run(plan, a.models_dir)
        elif a.stage == "prepare":
            r = stage_prepare(plan, a.models_dir)
        elif a.stage == "freeze-recipes":
            r = stage_freeze_recipes(plan, a.models_dir)
        elif a.stage == "run":
            r = stage_run(plan, a.models_dir, a.resume, a.post_hoc, a.scratch, shard=parse_shard(a.shard))
        elif a.stage == "report":
            r = stage_report(plan, a.models_dir, a.post_hoc)
        else:
            r = stage_status(plan, a.post_hoc)
    except Refused as e:
        print(json.dumps({"ok": False, "refused": str(e)}, indent=1))
        return 2
    print(json.dumps(r, indent=1, default=_jsonable))
    return 0


if __name__ == "__main__":
    sys.exit(main())
