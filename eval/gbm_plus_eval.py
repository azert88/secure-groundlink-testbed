"""Interference v4 candidate on dev: the v2 gradient boosting + narrowband features (detect/contrast_features.py),
then adversarial hard-example mining. Same recordings, station folds and metrics as dl/train_eval.py.
Gate: docs/GATES_PHASE2_GBM.md. Needs data/cache/dl (dl/prep.py) and the dev audio. Resumable.

  python eval/gbm_plus_eval.py [--workers 4] [--smoke]      -> eval/out/gbm_plus/report.{json,md}
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data"))
from detect.contrast_features import NAMES, contrast_features  # noqa: E402
from detect.interference_det import derive_many  # noqa: E402
from dl import train_eval as T  # noqa: E402
from dl.prep import CACHE, dev_observations, do_obs  # noqa: E402
from eval.interference_eval import hgb, weights66  # noqa: E402
from eval.interference_v2 import V2, fit_template_v2  # noqa: E402
from make_recipes import plan_interference  # noqa: E402

WORK = Path("data/cache/gbm_plus")
VARIANTS, RECIPES, FEATS = WORK / "variants", WORK / "recipes", WORK / "feat"
OUT = Path("eval/out/gbm_plus")
MINED = ("intermittent", "drift", "strongest")           # near_threshold is never mined
FAMILIES = MINED + ("near_threshold",)
PER_FAMILY, ROUNDS = 3, 2
POOL_SNR_DB = (-10.0, 20.0)                              # weaker than this is undetectable: mining it teaches noise


def plan_obs(o: dict, cfg: dict) -> list[Path]:
    """Evasion recipes of one observation: 'pool-*' for mining, 'eval-*' for evaluation (independent seeds)."""
    clean = np.load(CACHE / f"{o['obs_id']}__clean.npz")
    duration = float(clean["t_start_s"][-1]) + 1.0
    f_top = 100.0 + clean["spec"].shape[1] * T.DF_HZ
    jobs = [("pool", f, k) for f in MINED for k in range(PER_FAMILY)] + [("eval", f, 0) for f in FAMILIES]
    paths = []
    for role, fam, k in jobs:
        seed = [T.SEED, o["obs_id"], role == "eval", FAMILIES.index(fam), k]
        rng = np.random.default_rng(seed)
        snr = float(rng.uniform(*POOL_SNR_DB)) if role == "pool" else None
        op = plan_interference(rng, duration, f_top, cfg["attacks"], snr_db=snr, subtype=fam)
        p = RECIPES / str(o["obs_id"]) / f"{role}-{fam}-{k}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"group": role, "obs_id": o["obs_id"], "operations": [op],
                                 "seed": int(rng.integers(2 ** 62))}, indent=1), encoding="utf-8")
        paths.append(p)
    return paths


def render(job) -> str:
    return do_obs(job[0], job[1], VARIANTS)


def featurize(path: str) -> None:
    out = FEATS / Path(path).name
    if not out.exists():
        tmp = out.with_suffix(".tmp.npz")
        np.savez(tmp, **contrast_features(np.load(path)["spec"]))
        tmp.replace(out)


def table(items: list[dict]) -> pd.DataFrame:
    df = T.window_table(items)
    extra = [np.load(FEATS / f"{it['obs_id']}__{it['variant']}.npz") for it in items]
    for name in NAMES:
        df[name] = np.concatenate([e[name] for e in extra]).astype(np.float32)
    return df


def main() -> int:
    ap = argparse.ArgumentParser(description="Cross-validate the v4 gradient boosting candidate")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--smoke", action="store_true", help="code check on the first observation, train = test")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    obs = [o for o in dev_observations() if (CACHE / f"{o['obs_id']}__clean.npz").exists()]
    if a.smoke:
        obs = obs[:1]
    for d in (VARIANTS, FEATS):
        d.mkdir(parents=True, exist_ok=True)
    jobs = [(o["obs_id"], plan_obs(o, cfg)) for o in obs]
    with Pool(a.workers, maxtasksperchild=2) as pool:
        for i, msg in enumerate(pool.imap_unordered(render, jobs), 1):
            print(f"attacks {i}/{len(jobs)} {msg}", flush=True)
    ids = {o["obs_id"] for o in obs}
    std = [it for it in T.load_items() if it["obs_id"] in ids]
    adv = [it for it in T.load_items(VARIANTS) if it["obs_id"] in ids]
    items = std + adv
    for it in items:
        del it["spec"]                                    # features are computed from the files; save the RAM
    paths =[str(CACHE / f"{it['obs_id']}__{it['variant']}.npz") for it in std] + \
            [str(VARIANTS / f"{it['obs_id']}__{it['variant']}.npz") for it in adv]
    with Pool(a.workers, maxtasksperchild=50) as pool:
        for i, _ in enumerate(pool.imap(featurize, paths, chunksize=4), 1):
            if i % 200 == 0:
                print(f"features {i}/{len(paths)}", flush=True)
    df = table(items)
    y = (df.role == "pos").to_numpy()
    rec = df.rec.to_numpy()
    rows_of = {int(r): g.index.to_numpy() for r, g in df.groupby("rec")}
    n_std = len(std)
    station = np.array([it["station"] for it in items])
    family = [it["variant"].split("-")[1] if i >= n_std else None for i, it in enumerate(items)]
    role = [it["group"] for it in items]
    with open("models/interference/model.pkl", "rb") as fh:
        params = pickle.load(fh)["params"]
    if a.smoke:
        params = {**params, "min_samples_leaf": 20}
        folds = [set(station.tolist())]
    else:
        folds = [set(station[te].tolist()) for _, te in GroupKFold(n_splits=5).split(std, groups=station[:n_std])]
    # scores per model: recording index -> window scores
    scores = {k: {} for k in ("v2", "features", "v4", *(f"without_{f}" for f in MINED))}

    for fold, held in enumerate(folds):
        train_st = set(station.tolist()) if a.smoke else set(station.tolist()) - held
        tr = [i for i in range(len(items)) if station[i] in train_st]
        te = [i for i in range(len(items)) if station[i] in held]
        base = [i for i in tr if i < n_std]
        template = fit_template_v2(df[df.rec.isin(base) & (df.kind == "clean")])
        derived = derive_many(df, template)[V2].to_numpy(np.float32)
        x_old, x_new = derived, np.hstack([derived, df[NAMES].to_numpy(np.float32)])

        def fit(recs, x):
            m = df.rec.isin(recs).to_numpy() & (df.role != "ignore").to_numpy() & (df.win_idx % 2 == 0).to_numpy()
            return hgb(params, T.SEED).fit(x[m], y[m], sample_weight=weights66(df[m]))

        def score(model, x, recs):
            idx = np.concatenate([rows_of[i] for i in recs])
            s = model.decision_function(x[idx])
            cut = np.cumsum([len(rows_of[i]) for i in recs])[:-1]
            return dict(zip(recs, np.split(s, cut)))

        def mine(start, families):
            pool_ids = [i for i in tr if role[i] == "pool" and family[i] in families]
            model, chosen = start, []
            for _ in range(ROUNDS):
                left = [i for i in pool_ids if i not in chosen]
                s = score(model, x_new, left)
                # how loudly the model fires while the attack is on: lowest = the attack that gets through
                loud = {i: T.three_of_five(s[i])[items[i]["label"] == 1].max(initial=-np.inf) for i in left}
                chosen += sorted(left, key=loud.get)[:max(1, len(pool_ids) // 3)]
                model = fit(base + chosen, x_new)
            return model

        wanted = [i for i in te if role[i] != "pool"]
        old, new = fit(base, x_old), fit(base, x_new)
        scores["v2"].update(score(old, x_old, wanted))
        scores["features"].update(score(new, x_new, wanted))
        scores["v4"].update(score(mine(new, MINED), x_new, wanted))
        for f in MINED:
            scores[f"without_{f}"].update(score(mine(new, tuple(m for m in MINED if m != f)), x_new, wanted))
        print(f"fold {fold + 1}/{len(folds)}: held-out stations {sorted(held)}", flush=True)

    def tau5(s):
        return T.thr(np.array([T.three_of_five(s[i]).max() for i in range(n_std) if role[i] in T.NEG_GROUPS]), 0.05)

    def found(s, fam):
        tau = tau5(s)
        ids_f = [i for i in range(n_std, len(items)) if role[i] == "eval" and family[i] == fam]
        return float(np.mean([T.three_of_five(s[i])[items[i]["label"] == 1].max(initial=-np.inf) > tau for i in ids_f]))

    res = {k: T.evaluate(std, [scores[k][i] for i in range(n_std)]) for k in ("v2", "features", "v4")}
    ev = {k: {f: found(scores[k], f) for f in FAMILIES} for k in ("v2", "features", "v4")}
    unseen = {f: found(scores[f"without_{f}"], f) for f in MINED}
    b, c = res["v2"], res["v4"]
    gate = {"a_worst_station_fpr_le_2pct": c["worst_station_fpr"] <= 0.02,
            "b_recordings_plus_0.10": c["rec_det_at_5pct_rec_fa"] >= b["rec_det_at_5pct_rec_fa"] + 0.10,
            "c_windows_plus_0.10": c["window_tpr_at_1pct_fpr"] >= b["window_tpr_at_1pct_fpr"] + 0.10,
            "d_unseen_evasion_not_worse": float(np.mean(list(unseen.values()))) >= float(np.mean([ev["v2"][f] for f in MINED]))}
    gate["pass"] = all(gate.values())
    rep = {"models": res, "evasion": ev, "evasion_unseen": unseen, "gate": gate, "n_recordings": n_std,
           "n_stations": len(set(station.tolist()))}
    if a.smoke:
        print("SMOKE TEST ONLY (train = test):", json.dumps({"gate": gate, "unseen": unseen})[:400])
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    (OUT / "report.md").write_text(markdown(rep), encoding="utf-8")
    print(markdown(rep))
    return 0


def markdown(rep: dict) -> str:
    cols = {"v2": rep["models"]["v2"], "features": rep["models"]["features"], "v4": rep["models"]["v4"]}
    names = {"v2": "GBM v2 (current)", "features": "+ new features", "v4": "+ features + mining (v4)"}
    dl = Path("eval/out/dl_dev/report_qc_filtered.json")
    if dl.exists():                                           # same recordings and folds, so directly comparable
        deep = json.loads(dl.read_text(encoding="utf-8"))["models"]
        cols.update(srnet=deep["srnet"], srnet_raw=deep["srnet_raw"])
        names.update(srnet="SRNet (deep)", srnet_raw="SRNet, plain input")
    out = ["# Interference v4 candidate: station-grouped cross-validation on dev", "",
           f"{rep['n_recordings']} recordings, {rep['n_stations']} stations. Train + calib only; not independent.", "",
           "| metric | " + " | ".join(names.values()) + " |", "|---" * (len(cols) + 1) + "|"]
    for label, key in (("window AUC", "window_auc"), ("attacked windows found at 1 % window FPR", "window_tpr_at_1pct_fpr"),
                       ("interference recordings found at 5 % recording FA", "rec_det_at_5pct_rec_fa"),
                       ("worst-station window FA", "worst_station_fpr")):
        out.append(f"| {label} | " + " | ".join(f"{cols[k][key]:.3f}" for k in cols) + " |")
    for c, title in (("snr_bin", "SNR (dB)"), ("duration", "duration")):
        for key, (_, n) in cols["v2"]["by"][c].items():
            out.append(f"| found, {title} {key} (n={n}) | " + " | ".join(f"{cols[k]['by'][c][key][0]:.2f}" for k in cols) + " |")
    out += ["", "Evasions (new recordings, found at 5 % recording FA):", "",
            "| evasion | GBM v2 | + new features | v4 (evasion seen in mining) | v4 (evasion NOT mined) |", "|---|---|---|---|---|"]
    for f in FAMILIES:
        unseen = rep["evasion_unseen"].get(f, rep["evasion"]["v4"][f])
        seen = f"{rep['evasion']['v4'][f]:.2f}" if f in MINED else "never mined"
        out.append(f"| {f} | {rep['evasion']['v2'][f]:.2f} | {rep['evasion']['features'][f]:.2f} | {seen} | {unseen:.2f} |")
    out += ["", f"Gate: {json.dumps(rep['gate'])}"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.exit(main())
