"""eval/run_holdout_p2.py on toy data only (dev sample obs 14932721, committed; no held-out file is read)."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data"))
from attacks.common import recipe_seed  # noqa: E402
from eval import run_holdout_p2 as RH  # noqa: E402

SAMPLE = ROOT / "data" / "sample" / "14932721"
OID = 14932721


@pytest.fixture(autouse=True)
def _repo_cwd(monkeypatch):
    monkeypatch.chdir(ROOT)                      # models/, config.yaml, data/splits.json are repo-relative
    monkeypatch.setattr(RH, "grsat_version", lambda env: {"available": False, "reason": "test"})


# ------------------------------------------------------------------------------------------ pure helpers
def test_seed_salted_and_deterministic():
    assert RH.seed_p2(OID, "combo_00", 20261201) == RH.seed_p2(OID, "combo_00", 20261201)
    assert RH.seed_p2(OID, "combo_00", 20261201) != recipe_seed(OID, "combo_00")
    assert RH.seed_p2(OID, "combo_00", 20261201) != RH.seed_p2(OID, "combo_01", 20261201)


def test_assign_matches_fetch_holdout():
    spec = importlib.util.spec_from_file_location("fh", ROOT / "data/holdout_p2/fetch_holdout.py")
    fh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fh)
    for o in range(15300000, 15300200):
        assert RH.assign(o, "tsyp14-p2-holdout/", 0.75) == fh.assign(o, "tsyp14-p2-holdout/", 0.75)


def test_merged_config_writes_only_in_work_dir():
    plan = RH.load_plan()
    cfg = RH.merged_config(plan)
    assert cfg["attacks"]["recipes_dir"].startswith(plan["work_dir"])
    assert cfg["download"]["raw_dir"] == "data/holdout_p2/raw"
    assert cfg["attacks"]["variants"] == yaml.safe_load((ROOT / "config.yaml").read_text())["attacks"]["variants"]
    bad = {**plan, "config_overrides": {**plan["config_overrides"], "attacks": {"recipes_dir": "data/recipes"}}}
    with pytest.raises(RH.Refused, match="outside the work dir"):
        RH.merged_config(bad)


def test_wilson():
    assert RH.wilson(0, 0) == [None, None, None]
    p, lo, hi = RH.wilson(0, 10)
    assert p == 0 and lo == 0 and abs(hi - 0.2775) < 1e-3
    p, lo, hi = RH.wilson(5, 10)
    assert p == 0.5 and abs(lo - 0.2366) < 1e-3 and abs(hi - 0.7634) < 1e-3


def test_holdout_plan_split_and_failures(tmp_path):
    ids = list(range(15400000, 15400040))
    plan = {"39444": [{"obs_id": i, "station": 7, "start": "x", "n_demod": 2} for i in ids]}
    (tmp_path / "download").mkdir()
    (tmp_path / "download" / "plan.json").write_text(json.dumps(plan))
    ov = {"split": {"salt": "tsyp14-p2-holdout/", "holdout_fraction": 0.75}}
    with pytest.raises(RH.Refused, match="split.json missing"):
        RH.holdout_plan(tmp_path, ov)
    split = {"39444": {str(i): {"set": RH.assign(i, "tsyp14-p2-holdout/", 0.75), "station": 7} for i in ids}}
    (tmp_path / "split.json").write_text(json.dumps(split))
    hold = [i for i in ids if split["39444"][str(i)]["set"] == "holdout"]
    (tmp_path / "download" / "failures.json").write_text(json.dumps({str(hold[0]): {"error": "x"}}))
    hp, c = RH.holdout_plan(tmp_path, ov)
    assert [o["obs_id"] for o in hp["39444"]] == hold[1:]
    assert c["39444"]["holdout_download_failed"] == 1 and c["39444"]["holdout"] == len(hold)
    split["39444"][str(hold[1])]["set"] = "bench_pool"                  # tampered split
    (tmp_path / "split.json").write_text(json.dumps(split))
    with pytest.raises(RH.Refused, match="signed rule"):
        RH.holdout_plan(tmp_path, ov)


def test_incomplete_holdout_from_manifest(tmp_path):
    rows = [("1", "metadata.json"), ("1", "audio.ogg"), ("1", "demoddata/a"), ("1", "demoddata/b"),
            ("2", "metadata.json"), ("2", "demoddata/a")]
    pd.DataFrame(rows, columns=["obs_id", "file"]).to_csv(tmp_path / "manifest.csv", index=False)
    hp = {"39444": [{"obs_id": 1, "n_demod": 2}, {"obs_id": 2, "n_demod": 1}, {"obs_id": 3, "n_demod": 0}]}
    assert RH.incomplete_holdout(tmp_path, hp) == [2, 3]


def test_holdout_splits_flags():
    qc = [{"obs_id": 1, "norad": 39444, "station_id": 5, "selected": True, "frame_qc": True, "audio_qc": True,
           "timing_reliable": True},
          {"obs_id": 2, "norad": 25397, "station_id": 6, "selected": False, "frame_qc": True, "audio_qc": True,
           "timing_reliable": False},
          {"obs_id": 3, "norad": 25397, "station_id": 6, "selected": False, "frame_qc": False, "audio_qc": False,
           "timing_reliable": None}]
    s = RH.holdout_splits(qc, 1)["satellites"]
    assert s["39444"]["splits"] == {"test": [1]} and s["25397"]["splits"] == {"test": [2]}
    assert s["25397"]["obs"]["2"] == {"station_id": 6, "audio": True, "frames": True, "timing_reliable": False}


def test_require_locks_refuses_missing(tmp_path):
    with pytest.raises(RH.Refused, match="lock check failed"):
        RH.require_locks("run", str(tmp_path))


def test_recipes_tree_detects_change(tmp_path):
    d = tmp_path / "recipes" / "1"
    d.mkdir(parents=True)
    (d / "clean.json").write_text("{}")
    (tmp_path / "recipes_tree.sha256").write_text(RH.recipes_tree(tmp_path / "recipes"))
    RH.check_recipes_tree(tmp_path, tmp_path / "recipes")
    (d / "clean.json").write_text('{"x": 1}')
    with pytest.raises(RH.Refused, match="locked recipe tree"):
        RH.check_recipes_tree(tmp_path, tmp_path / "recipes")


def test_update_results_md(tmp_path):
    p = tmp_path / "r.md"
    p.write_text("# R\n\n<!-- holdout_p2:first:begin -->\nPending\n<!-- holdout_p2:first:end -->\n\ntail\n")
    RH.update_results_md(p, "NEW", "first")
    t = p.read_text()
    assert "Pending" not in t and "NEW" in t and t.endswith("tail\n")
    RH.update_results_md(p, "PH", "posthoc:a")
    assert "<!-- holdout_p2:posthoc:a:begin -->\nPH" in p.read_text() and "NEW" in p.read_text()


def test_shared_audio_front_computes_once(monkeypatch):
    from detect import line_screen as LS
    from detect import run as R
    calls = {"aw": 0, "ls": 0}
    y = np.zeros(4)

    def aw(path, cfg):
        calls["aw"] += 1
        return pd.DataFrame({"a": [1]}), y, 48000, {"band_hz": [1, 2]}

    def ls(y_, sr, band, qc, dl):
        calls["ls"] += 1
        return {"lines": [1]}

    monkeypatch.setattr(R, "audio_windows", aw)
    monkeypatch.setattr(LS, "screen_audio", ls)
    with RH.shared_audio_front():
        for _ in range(3):
            w, yy, sr, info = R.audio_windows("p", {})
            w["b"] = 2                                       # a caller's change must not leak into the cache
            assert list(R.audio_windows("p", {})[0].columns) == ["a"]
            LS.screen_audio(yy, sr, (1, 2), {}, [])
    assert calls == {"aw": 1, "ls": 1}
    assert R.audio_windows is aw and LS.screen_audio is ls     # restored


def test_plan_recordings_conditions(tmp_path):
    d = tmp_path / "1"
    d.mkdir()
    recs = {"clean": ("clean", []), "combo_00": ("combo", [{"type": "replay"}, {"type": "sequence"}]),
            "evasion_00": ("evasion", [{"type": "replay", "subtype": "cross_pass"}]),
            "evasion_01": ("evasion", [{"type": "interference", "subtype": "drift"}])}
    for v, (g, ops) in recs.items():
        (d / f"{v}.json").write_text(json.dumps({"obs_id": 1, "variant_id": v, "group": g, "operations": ops}))
    plan = RH.load_plan()
    r = RH.plan_recordings(tmp_path, plan["tiers"])
    assert list(r) == ["T0_false_alarms", "T2_frame_attacks", "T1_standard_scenario", "T3_interference", "T4_snr_grid"]
    assert r["T0_false_alarms"][1] == [("clean", "full")]
    assert r["T1_standard_scenario"][1] == [("combo_00", "full")]
    assert sorted(r["T2_frame_attacks"][1]) == sorted([("combo_00", "exact"), ("combo_00", "near_copy"),
                                                       ("evasion_00", "frames_only"), ("evasion_00", "exact"),
                                                       ("evasion_00", "near_copy")])
    assert r["T3_interference"][1] == [("evasion_01", "full")]
    assert RH.family_of({"group": "evasion", "operations": recs["evasion_01"][1]}, "full") == "evasion_drift"


# ----------------------------------------------------------------- toy end to end (frames only, dev sample)
def _toy(tmp_path):
    import make_recipes as MR
    base = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    work = tmp_path / "work"
    plan = {**RH.load_plan(), "work_dir": work.as_posix(), "out_dir": (tmp_path / "out").as_posix(),
            "posthoc_dir": (tmp_path / "ph").as_posix(), "report_json": (tmp_path / "holdout_p2.json").as_posix(),
            "results_md": (tmp_path / "results_p2.md").as_posix(),
            "tiers": [{"name": "T1", "groups": ["clean"], "mode": "full"},
                      {"name": "T2", "groups": ["replay", "sequence", "near_copy"], "mode": "frames_only"}]}
    cfg = RH.deep_merge(base, {"download": {"raw_dir": (ROOT / "data" / "sample").as_posix()},
                               "tables": {"out_dir": (work / "tables").as_posix()},
                               "splits": {"out_json": (work / "splits.json").as_posix()},
                               "attacks": {"recipes_dir": (work / "recipes").as_posix()}})
    (work / "tables").mkdir(parents=True)
    (work / "config_run.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    fr = pd.read_csv(SAMPLE / "frames.csv")
    obs = {"obs_id": OID, "norad": 39444, "station_id": 2107, "start_utc": "2026-09-04T05:59:54Z",
           "duration_s": 286.0, "f_edge_hz": np.nan, "f_drop_hz": np.nan, "feature_band_hi_hz": np.nan}
    pd.DataFrame([obs]).to_csv(work / "tables" / "observations.csv", index=False)
    flags = {"station_id": 2107, "audio": False, "frames": True, "timing_reliable": True}
    RH.write_json(work / "splits.json", {"satellites": {"39444": {"splits": {"test": [OID]}, "obs": {str(OID): flags}}}})
    ob = {"duration_s": 286.0, "feature_band_hi_hz": None, "norad": 39444, "audio": False, "timing_reliable": True}
    rd = work / "recipes" / str(OID)
    rd.mkdir(parents=True)
    for g, vid in [("clean", "clean"), ("replay", "replay_00"), ("sequence", "sequence_00")]:
        for k in range(50):                          # first feasible seed (16 frames leave few gaps)
            seed = RH.seed_p2(OID, f"{vid}:{k}", 20261201)
            try:
                ops, _ = MR.variant_ops(g, 0, np.random.default_rng(seed), ob, fr, {}, cfg)
                break
            except MR.Infeasible:
                continue
        rec = {"obs_id": OID, "variant_id": vid, "group": g, "split": "test", "seed": seed, "norad": 39444,
               "operations": ops}
        (rd / f"{vid}.json").write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
    (work / "recipes_tree.sha256").write_text(RH.recipes_tree(work / "recipes"), encoding="utf-8")
    return plan


def test_toy_run_marker_posthoc_and_report(tmp_path, monkeypatch):
    plan = _toy(tmp_path)
    monkeypatch.setattr(RH, "require_locks", lambda stage, models_dir="models": {"fake": "0" * 64})
    monkeypatch.setattr(RH, "check_paths", lambda cfg, plan: None)    # toy raw_dir is the dev sample
    inproc = lambda units: [RH.run_unit(u) for u in units]           # noqa: E731

    m = RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc)
    assert m["status"] == "complete" and m["errors"] == [] and m["tiers_complete"] == ["T1", "T2"]
    files = sorted(p.name for p in (tmp_path / "out" / "runs" / str(OID)).glob("*.json"))
    assert files == ["clean__full.json", "replay_00__exact.json", "replay_00__frames_only.json",
                     "replay_00__near_copy.json", "sequence_00__frames_only.json"]
    nc = json.loads((tmp_path / "out" / "runs" / str(OID) / "replay_00__near_copy.json").read_text())
    assert nc["family"] == "near_copy" and nc["n_near_copy_bytes"] > 0 and nc["label"] == "first run"
    assert [r["version"] for r in nc["rows"]] == plan["versions"] == ["v1", "v2.1"]
    assert [r["replay_version_run"] for r in nc["rows"]] == ["v1", "v2.1"]

    with pytest.raises(RH.Refused, match="complete"):                 # second run refused
        RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc)
    with pytest.raises(RH.Refused, match="complete"):
        RH.stage_run(plan, "models", True, None, str(tmp_path), runner=inproc)

    rep = RH.build_report(plan)
    assert rep["label"] == "first run" and not rep["post_hoc"]
    assert list(rep["false_alarms"]) == ["v1", "v2.1"]
    fa = rep["false_alarms"]["v2.1"]
    assert fa["all"]["n"] == 1 and fa["new_stations"]["n"] == 0 and fa["per_station"]["2107"]["seen_phase1"]
    assert "near_copy" in rep["detection_unknown"]["v2.1"] and "near_copy" not in rep["detection_known"]["v2.1"]
    assert "replay_intra_pass" in rep["detection_known"]["v1"]
    assert rep["detection_known"]["v1"]["replay_intra_pass"]["status"] == "result"
    md = RH.markdown(rep)
    assert md.index("False alarms") < md.index("Detection, known") < md.index("Detection, unknown")

    m2 = RH.stage_run(plan, "models", False, "ph1", str(tmp_path), runner=inproc)
    assert m2["post_hoc"] and m2["label"] == "POST HOC: ph1"
    ph = json.loads(next((tmp_path / "ph" / "ph1" / "runs").glob("*/*.json")).read_text())
    assert ph["label"] == "POST HOC: ph1"
    Path(plan["results_md"]).write_text("# R\n<!-- holdout_p2:first:begin -->\nPending\n<!-- holdout_p2:first:end -->\n")
    out = RH.stage_report(plan, "models", "ph1")
    assert out["label"] == "POST HOC: ph1"
    t = Path(plan["results_md"]).read_text()
    assert "Pending" in t and "POST HOC: ph1" in t                    # the first-run block is untouched


def test_posthoc_needs_first_run(tmp_path, monkeypatch):
    plan = _toy(tmp_path)
    monkeypatch.setattr(RH, "require_locks", lambda stage, models_dir="models": {})
    monkeypatch.setattr(RH, "check_paths", lambda cfg, plan: None)
    with pytest.raises(RH.Refused, match="no first run"):
        RH.stage_run(plan, "models", False, "x", str(tmp_path), runner=lambda u: [])


def test_interrupted_run_needs_resume_and_same_locks(tmp_path, monkeypatch):
    plan = _toy(tmp_path)
    monkeypatch.setattr(RH, "check_paths", lambda cfg, plan: None)
    monkeypatch.setattr(RH, "require_locks", lambda stage, models_dir="models": {"a": "1"})
    fail = lambda units: [{"error": "boom", "obs_id": u[1], "tier": u[0]["name"]} for u in units]  # noqa: E731
    m = RH.stage_run(plan, "models", False, None, str(tmp_path), runner=fail)
    assert m["status"] == "started" and m["errors"]
    with pytest.raises(RH.Refused, match="--resume"):
        RH.stage_run(plan, "models", False, None, str(tmp_path), runner=fail)
    monkeypatch.setattr(RH, "require_locks", lambda stage, models_dir="models": {"a": "2"})
    with pytest.raises(RH.Refused, match="locks changed"):
        RH.stage_run(plan, "models", True, None, str(tmp_path), runner=fail)


# ---------------------------------------------------------------------------------- parts and reduction
def test_parse_shard():
    assert RH.parse_shard(None) == (1, 1) and RH.parse_shard("3/6") == (3, 6)
    for bad in ("0/6", "7/6", "a/6", "3"):
        with pytest.raises(RH.Refused):
            RH.parse_shard(bad)


def test_shard_ids_deterministic_cover_balanced():
    ids = [str(i) for i in np.random.default_rng(0).choice(np.arange(15300000, 15600000), 145, replace=False)]
    parts = [RH.shard_ids(ids, i, 6) for i in range(1, 7)]
    assert set().union(*parts) == {int(i) for i in ids}
    assert sum(len(p) for p in parts) == 145                          # disjoint
    assert max(map(len, parts)) - min(map(len, parts)) <= 1
    assert RH.shard_ids(list(reversed(ids)), 2, 6) == parts[1]        # order of input does not matter


def test_reduction_rule():
    recs = [{"obs_id": o, "group": g, "variant_id": f"{g}_{k:02d}", "seed": RH.seed_p2(o, f"{g}_{k:02d}", 20261201)}
            for o in (1, 2) for g, n in (("combo", 10), ("snrgrid", 10), ("clean", 1)) for k in range(n)]
    assert RH.reduced_out(recs, {"enabled": False, "keep": {"combo": 5}}) == set()
    drop = RH.reduced_out(recs, {"enabled": True, "keep": {"combo": 5, "snrgrid": 5}})
    assert len(drop) == 20 and not any(v.startswith("clean") for _, v in drop)
    for o in (1, 2):
        kept = sorted((r for r in recs if r["obs_id"] == o and r["group"] == "combo"), key=lambda r: r["seed"])[:5]
        assert not {(o, r["variant_id"]) for r in kept} & drop      # the 5 smallest seeds are kept


def test_toy_parts_merged_by_report(tmp_path, monkeypatch):
    plan = _toy(tmp_path)
    monkeypatch.setattr(RH, "require_locks", lambda stage, models_dir="models": {"fake": "0" * 64})
    monkeypatch.setattr(RH, "check_paths", lambda cfg, plan: None)
    inproc = lambda units: [RH.run_unit(u) for u in units]           # noqa: E731
    m1 = RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc, shard=(1, 2))
    assert m1["obs_ids"] == [OID] and m1["status"] == "complete"     # the only toy observation is in part 1
    rep = RH.build_report(plan)
    assert rep["status"] == "started" and rep["parts"]["missing"] == [2]
    assert all(not c["complete"] for c in rep["completeness"].values())   # a missing part: nothing is a result
    assert rep["detection_known"]["v1"]["replay_intra_pass"]["status"] == "incomplete"
    with pytest.raises(RH.Refused, match="same n"):
        RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc, shard=(1, 3))
    m2 = RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc, shard=(2, 2))
    assert m2["obs_ids"] == [] and m2["status"] == "complete"
    rep = RH.build_report(plan)
    assert rep["status"] == "complete" and rep["parts"]["missing"] == []
    assert all(c["complete"] for c in rep["completeness"].values())
    assert rep["false_alarms"]["v2.1"]["all"]["n"] == 1
    with pytest.raises(RH.Refused, match="complete"):
        RH.stage_run(plan, "models", False, None, str(tmp_path), runner=inproc, shard=(2, 2))


def test_plan_config_reduction_applied_to_full_recordings_only(tmp_path):
    plan = RH.load_plan()
    assert plan["reduction"] == {"enabled": True, "keep": {"combo": 5, "snrgrid": 5}}
    d = tmp_path / "1"
    d.mkdir()
    for g, n in (("clean", 1), ("benign", 3), ("combo", 10), ("snrgrid", 10)):
        for k in range(n):
            v = "clean" if g == "clean" else f"{g}_{k:02d}"
            ops = [{"type": "replay"}, {"type": "sequence"}, {"type": "interference"}] if g == "combo" else []
            (d / f"{v}.json").write_text(json.dumps({"obs_id": 1, "variant_id": v, "group": g, "operations": ops,
                                                     "seed": RH.seed_p2(1, v, plan["recipe_seed"])}))
    r = RH.plan_recordings(tmp_path, plan["tiers"], plan["reduction"])
    assert len(r["T0_false_alarms"][1]) == 4                         # negatives never reduced
    assert len(r["T1_standard_scenario"][1]) == 5 and len(r["T4_snr_grid"][1]) == 5
    assert len(r["T2_frame_attacks"][1]) == 20                       # near copy + exact of all 10 combos kept
