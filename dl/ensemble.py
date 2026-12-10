"""Interference v5: train the gradient boosting and SRNet (plain spectrogram) in station folds, evaluate their
average against the gradient boosting alone, then fit the final models on all dev data.
Gate: docs/GATES_PHASE2_V5.md. Needs data/cache/dl and the evasion recordings of eval/gbm_plus_eval.py.

  python dl/ensemble.py [--smoke]     -> eval/out/v5/report.{json,md}, models/interference_v5/
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from detect.interference_v5 import MODEL_DIR, combine  # noqa: E402
from dl import train_eval as T  # noqa: E402
from eval.interference_eval import hgb, weights66  # noqa: E402
from eval.interference_v2 import V2, features, fit_template_v2  # noqa: E402

EVASIONS = Path("data/cache/gbm_plus/variants")
FAMILIES = ("intermittent", "drift", "strongest", "near_threshold")
OUT = Path("eval/out/v5")
NAMES = {"gbm": "gradient boosting alone", "srnet": "SRNet alone", "v5": "**v5 (average)**"}


def fit_gbm(df, recs: set, params: dict):
    tr = df[df.rec.isin(recs)]
    template = fit_template_v2(tr[tr.kind == "clean"])
    sel = tr[(tr.role != "ignore") & (tr.win_idx % 2 == 0)]
    model = hgb(params, T.SEED).fit(features(sel, template, V2), sel.role == "pos", sample_weight=weights66(sel))
    return model, template


def main() -> int:
    ap = argparse.ArgumentParser(description="Train and evaluate the averaged detector")
    ap.add_argument("--smoke", action="store_true", help="code check: 6 observations, 30 steps, outputs to a temp dir")
    a = ap.parse_args()
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    std = T.load_items()
    ev = [it for it in T.load_items(EVASIONS) if it["group"] == "eval"]
    out_dir, model_dir, steps, n_folds = OUT, MODEL_DIR, 2000, 5
    with open("models/interference/model.pkl", "rb") as fh:
        params = pickle.load(fh)["params"]
    if a.smoke:
        keep = sorted({i["obs_id"] for i in ev})[:6]
        std = [i for i in std if i["obs_id"] in keep]
        ev = [i for i in ev if i["obs_id"] in keep]
        tmp = Path(tempfile.mkdtemp())
        out_dir, model_dir, steps, n_folds = tmp / "out", tmp / "model", 30, 2
        params = {**params, "min_samples_leaf": 20}
    items, n_std = std + ev, len(std)
    station = np.array([it["station"] for it in items])
    df = T.window_table(items)
    rows = {int(r): g.index.to_numpy() for r, g in df.groupby("rec")}
    print(f"{n_std} recordings + {len(ev)} evasion recordings, {len(set(station.tolist()))} stations, {dev}", flush=True)

    s = {"gbm": [None] * len(items), "srnet": [None] * len(items)}
    for fold, (_, te) in enumerate(GroupKFold(n_splits=n_folds).split(std, groups=station[:n_std])):
        t0 = time.time()
        held = set(station[te].tolist())
        train = [i for i in range(n_std) if station[i] not in held]
        test = [i for i in range(len(items)) if station[i] in held]
        model, template = fit_gbm(df, set(train), params)
        te_df = df[df.rec.isin(test)]
        scores = np.full(len(df), np.nan)
        scores[te_df.index] = model.decision_function(features(te_df, template, V2))
        net = T.train_srnet([std[i] for i in train], True, steps, T.SEED + fold, dev)
        for i in test:
            s["gbm"][i] = scores[rows[i]]
            s["srnet"][i] = T.score_srnet(net, items[i], True, dev)
        print(f"fold {fold + 1}/{n_folds}: held-out stations {sorted(held)} ({time.time() - t0:.0f} s)", flush=True)

    neg = [i for i in range(n_std) if std[i]["group"] in T.NEG_GROUPS]
    scale = {}
    for k in s:
        v = np.concatenate([s[k][i] for i in neg])
        scale[k] = [float(np.median(v)), float(np.quantile(v, 0.99))]
    s["v5"] = [combine(g, n, scale) for g, n in zip(s["gbm"], s["srnet"])]

    def tau_at(k, share):
        return T.thr(np.array([T.three_of_five(s[k][i]).max() for i in neg]), share)

    res = {k: T.evaluate(std, s[k][:n_std]) for k in NAMES}
    evasion = {}
    for k in NAMES:
        tau = tau_at(k, 0.05)
        evasion[k] = {}
        for fam in FAMILIES:
            ids = [i for i in range(n_std, len(items)) if items[i]["variant"].split("-")[1] == fam]
            evasion[k][fam] = float(np.mean(
                [T.three_of_five(s[k][i])[items[i]["label"] == 1].max(initial=-np.inf) > tau for i in ids]))
    b, c = res["gbm"], res["v5"]
    gate = {"a_worst_station_fpr_le_2pct": c["worst_station_fpr"] <= 0.02,
            "b_recordings_plus_0.10": c["rec_det_at_5pct_rec_fa"] >= b["rec_det_at_5pct_rec_fa"] + 0.10,
            "c_windows_plus_0.10": c["window_tpr_at_1pct_fpr"] >= b["window_tpr_at_1pct_fpr"] + 0.10,
            "d_evasions_not_worse": np.mean(list(evasion["v5"].values())) >= np.mean(list(evasion["gbm"].values()))}
    gate = {k: bool(v) for k, v in gate.items()}
    gate["pass"] = all(gate.values())

    md = ["# Interference v5 (gradient boosting + SRNet, averaged): station-grouped cross-validation on dev", "",
          f"{n_std} recordings, {len(set(station.tolist()))} stations. Train + calib only. NOT independent: the "
          "combination was chosen on these stations (docs/GATES_PHASE2_V5.md).", "",
          "| metric | " + " | ".join(NAMES.values()) + " |", "|---" * 4 + "|"]
    for label, key in (("interference recordings found at 5 % recording FA", "rec_det_at_5pct_rec_fa"),
                       ("attacked windows found at 1 % window FPR", "window_tpr_at_1pct_fpr"),
                       ("worst-station window FA", "worst_station_fpr"), ("window AUC", "window_auc")):
        md.append(f"| {label} | " + " | ".join(f"{res[k][key]:.3f}" for k in NAMES) + " |")
    for key, (_, n) in b["by"]["snr_bin"].items():
        md.append(f"| found, SNR {key} dB (n={n}) | " + " | ".join(f"{res[k]['by']['snr_bin'][key][0]:.2f}" for k in NAMES) + " |")
    for fam in FAMILIES:
        md.append(f"| evasion: {fam} | " + " | ".join(f"{evasion[k][fam]:.2f}" for k in NAMES) + " |")
    md += ["", f"Gate: {json.dumps(gate)}"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps({"models": res, "evasion": evasion, "gate": gate}, indent=1) + "\n",
                                         encoding="utf-8")
    print("\n".join(md), flush=True)

    # final models on all dev data; scale and thresholds stay those of the out-of-fold scores
    lab = [(s["v5"][i], std[i]["label"]) for i in range(n_std)]
    x = np.concatenate([v[y >= 0] for v, y in lab])
    iso = IsotonicRegression(y_min=0.001, y_max=0.999, out_of_bounds="clip").fit(x, np.concatenate([y[y >= 0] for _, y in lab]))
    model, template = fit_gbm(df, set(range(n_std)), params)
    net = T.train_srnet(std, True, steps, T.SEED, dev)
    model_dir.mkdir(parents=True, exist_ok=True)
    with open(model_dir / "gbm.pkl", "wb") as fh:
        pickle.dump({"model": model, "template": template}, fh)
    torch.save({k: v.cpu() for k, v in net.state_dict().items()}, model_dir / "srnet.pt")
    (model_dir / "params.json").write_text(json.dumps(
        {"features": V2, "scale": scale, "tau_flag": tau_at("v5", 0.05), "tau_quarantine": tau_at("v5", 0.01),
         "calibration": {"x": iso.X_thresholds_.tolist(), "y": iso.y_thresholds_.tolist()}, "steps": steps,
         "seed": T.SEED, "signed": False}, indent=1) + "\n", encoding="utf-8")
    print(f"final models -> {model_dir}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
