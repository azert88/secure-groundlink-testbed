"""Station-grouped cross-validation on dev (train + calib): SRNet vs the v2 gradient boosting, a hand-made contrast
feature and an ablation. Gate: docs/GATES_PHASE2_DL.md. Needs dl/prep.py first.

  python dl/train_eval.py [--steps 2000] [--folds 5] [--smoke]

SRNet trains on clean / benign spectrograms of the training stations, with interference (and half of the benign
effects) synthesised on the fly in the power-spectrum domain; it is evaluated on the repo's recipes, which add
interference to the raw audio. -> eval/out/dl_dev/report.{json,md}
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from detect.features import FEATURES  # noqa: E402
from dl.model import SRNet, views, window_score  # noqa: E402
from dl.prep import CACHE, dev_observations  # noqa: E402
from eval.interference_eval import hgb, weights66  # noqa: E402
from eval.interference_v2 import V2, features, fit_template_v2  # noqa: E402

SEED = 20261103
DF_HZ = 48000 / 2048          # PSD bin width
HOP_S = 0.5
CROP_T, CROP_F, BATCH, BUFFER = 128, 192, 24, 24
OUT = Path("eval/out/dl_dev")
NEG_GROUPS, POS_GROUPS = ("clean", "benign"), ("interference", "s3dev_snrgrid")
MODELS = ("gbm_v2", "contrast", "srnet", "srnet_raw")


def load_items(cache: Path = CACHE) -> list[dict]:
    obs = {o["obs_id"]: o for o in dev_observations()}
    items = []
    for p in sorted(cache.glob("*.npz")):
        if p.name.endswith(".tmp.npz"):
            continue
        oid, variant = p.stem.split("__", 1)
        z = np.load(p)
        if int(oid) not in obs:                    # cached before the audio QC filter
            continue
        recipe = json.loads(Path(str(z["recipe"])).read_text(encoding="utf-8"))
        items.append({**obs[int(oid)], "variant": variant, "group": recipe["group"], "ops": recipe["operations"],
                      "spec": z["spec"], "label": z["label"], "feat": {k: z[k] for k in ["t_start_s"] + FEATURES}})
    return items


def to_db(item, dev):
    return torch.from_numpy(item["spec"].astype(np.float32)).to(dev)


# ------------------------------------------------------------------------------------------- synthetic training data
def synth(L: torch.Tensor, rng: np.random.Generator):
    """Add benign effects and 0-2 interferers to a clean spectrogram (dB). Returns (dB, cell mask, row label)."""
    dev = L.device
    T, nf = L.shape
    P = 10 ** (L / 10)
    p_ref = P.sum(1).median() * DF_HZ                          # in-band power, as the dataset's SNR definition
    t = torch.arange(T, device=dev) * HOP_S
    dur = T * HOP_S

    def segment(lo, hi):
        d = min(float(rng.uniform(lo, hi)), dur)
        a = float(rng.uniform(0, dur - d))
        return a, a + d

    def overlap(a, b):
        return (torch.clamp(t + 1.0, max=b) - torch.clamp(t, min=a)).clamp(0, 1)

    if rng.random() < 0.3:
        kind = rng.integers(3)
        if kind == 0:                                          # gain step
            ov = overlap(*segment(10, 120))
            P = P * (1 + ov * (float(rng.uniform(0.3, 3.0)) ** 2 - 1))[:, None]
        elif kind == 1:                                        # broadband noise rise
            floor = torch.quantile(P.flatten()[::11], 0.2)
            add = floor * (10 ** (float(rng.uniform(1, 6)) / 10) - 1)
            P = P + overlap(*segment(10, 120))[:, None] * add * (1 + 0.15 * torch.randn_like(P)).clamp(min=0.3)
        else:                                                  # fading
            depth, rate, ph = rng.uniform(0.5, 6), rng.uniform(0.05, 0.5), rng.uniform(0, 6.28)
            P = P * 10 ** (-float(depth) * 0.5 * (1 - torch.cos(2 * np.pi * float(rate) * t + float(ph))) / 10)[:, None]

    mask = torch.zeros((T, nf), dtype=torch.bool, device=dev)
    row = torch.zeros(T, dtype=torch.int8, device=dev)
    k = torch.arange(nf, device=dev, dtype=torch.float32)
    for _ in range(rng.choice(3, p=[0.2, 0.65, 0.15])):
        p_int = p_ref / 10 ** (float(rng.uniform(-10, 30)) / 10)
        a, b = (0.0, dur) if rng.random() < 0.4 else segment(5, 60)
        c = float(rng.uniform(4, nf - 5))
        if rng.random() < 0.5:                                 # tone: Hann-window spectral shape
            d = k - c
            den = 1 - d * d
            amp = torch.where(den.abs() < 1e-3, torch.full_like(d, 0.5), torch.sinc(d) / den)
            prof, jitter = p_int * amp ** 2 / (1.5 * DF_HZ), 0.05
        else:                                                  # noise band 20-200 Hz
            bw = float(rng.uniform(20, 200))
            half = bw / 2 / DF_HZ
            cover = (torch.clamp(k + 0.5, max=c + half) - torch.clamp(k - 0.5, min=c - half)).clamp(0, 1)
            kernel = torch.tensor([[[0.25, 1.0, 0.25]]], device=dev) / 1.5
            prof, jitter = F.conv1d((p_int / bw * cover)[None, None], kernel, padding=1)[0, 0], 0.15
        ov = overlap(a, b)
        P = P + ov[:, None] * prof[None, :] * (1 + jitter * torch.randn_like(P)).clamp(min=0.3)
        pos = ov >= 0.5
        mask[pos] |= prof >= 0.25 * prof.max()
        row[(ov > 0) & ~pos & (row != 1)] = -1
        row[pos] = 1
    return 10 * torch.log10(P + 1e-30), mask, row


def train_srnet(items, raw: bool, steps: int, seed: int, dev) -> SRNet:
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    base = [i for i in items if i["group"] in NEG_GROUPS]
    net = SRNet(1 if raw else 3).to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=steps)
    pos_weight = torch.tensor(10.0, device=dev)

    def make():
        L, mask, row = synth(to_db(base[rng.integers(len(base))], dev), rng)
        pad_t, pad_f = max(0, CROP_T - L.shape[0]), max(0, CROP_F - L.shape[1])
        x = F.pad(views(L, raw), (0, pad_f, 0, pad_t))
        mask = F.pad(mask, (0, pad_f, 0, pad_t))
        row = F.pad(row, (0, pad_t), value=-1)
        return x, mask, row, mask.nonzero().cpu().numpy()

    buf = [make() for _ in range(BUFFER)]
    net.train()
    for _ in range(steps):
        buf[rng.integers(BUFFER)] = make()                     # one fresh augmented recording per step
        xs, ms, rs = [], [], []
        for _ in range(BATCH):
            x, mask, row, pos = buf[rng.integers(BUFFER)]
            T, nf = mask.shape
            if len(pos) and rng.random() < 0.5:                # half the crops contain interference
                pt, pf = pos[rng.integers(len(pos))]
                t0, f0 = pt - rng.integers(CROP_T), pf - rng.integers(CROP_F)
            else:
                t0, f0 = rng.integers(T - CROP_T + 1), rng.integers(nf - CROP_F + 1)
            t0, f0 = int(np.clip(t0, 0, T - CROP_T)), int(np.clip(f0, 0, nf - CROP_F))
            xs.append(x[:, t0:t0 + CROP_T, f0:f0 + CROP_F])
            ms.append(mask[t0:t0 + CROP_T, f0:f0 + CROP_F])
            rs.append(row[t0:t0 + CROP_T])
        x, mask, row = torch.stack(xs), torch.stack(ms), torch.stack(rs)
        logits = net(x)
        valid = (row != -1).float()
        cell = F.binary_cross_entropy_with_logits(logits, mask.float(), weight=valid[..., None], pos_weight=pos_weight)
        win = F.binary_cross_entropy_with_logits(window_score(logits), mask.any(-1).float(), weight=valid)
        opt.zero_grad(set_to_none=True)
        (cell + win).backward()
        opt.step()
        sched.step()
    return net.eval()


@torch.no_grad()
def score_srnet(net, item, raw: bool, dev) -> np.ndarray:
    return window_score(net(views(to_db(item, dev), raw)[None]))[0].float().cpu().numpy()


@torch.no_grad()
def score_contrast(item, dev) -> np.ndarray:
    """No training: the burst view integrated over a few widths and durations, strongest frequency."""
    e = views(to_db(item, dev))[2][None, None] * 4
    best = None
    for w in (1, 3, 7):
        ew = F.avg_pool2d(e, (1, w), 1, (0, w // 2), count_include_pad=False)
        for n in (3, 9, 21):
            s = F.avg_pool2d(ew, (n, 1), 1, (n // 2, 0), count_include_pad=False)[0, 0].amax(1) * (w * n) ** 0.5
            best = s if best is None else torch.maximum(best, s)
    return best.cpu().numpy()


# ------------------------------------------------------------------------------------------- baseline
def window_table(items) -> pd.DataFrame:
    parts = []
    for i, it in enumerate(items):
        n = len(it["label"])
        parts.append(pd.DataFrame({**it["feat"], "win_idx": np.arange(n), "rec": i, "obs_id": it["obs_id"],
                                   "variant_id": it["variant"], "norad": it["norad"], "station": it["station"],
                                   "kind": it["group"],
                                   "role": np.select([it["label"] == 1, it["label"] == 0], ["pos", "neg"], "ignore")}))
    return pd.concat(parts, ignore_index=True)


def run_gbm(df: pd.DataFrame, train_idx: set, test_idx: set, params: dict) -> dict[int, np.ndarray]:
    tr, te = df[df.rec.isin(train_idx)], df[df.rec.isin(test_idx)]
    template = fit_template_v2(tr[tr.kind == "clean"])
    sel = tr[(tr.role != "ignore") & (tr.win_idx % 2 == 0)]
    model = hgb(params, SEED).fit(features(sel, template, V2), sel.role == "pos", sample_weight=weights66(sel))
    s = pd.Series(model.decision_function(features(te, template, V2)), index=te.index)
    return {int(r): s[g.index].to_numpy() for r, g in te.groupby("rec")}


# ------------------------------------------------------------------------------------------- metrics
def three_of_five(s: np.ndarray) -> np.ndarray:
    """m_i = 3rd largest of the last 5 scores: the 3-of-5 rule alerts at window i for threshold tau iff m_i >= tau."""
    w = sliding_window_view(np.concatenate([np.full(4, -np.inf), s]), 5)
    return np.sort(w, axis=1)[:, -3]


def thr(neg: np.ndarray, alpha: float, groups: np.ndarray | None = None) -> float:
    """Threshold with share(neg > tau) <= alpha, pooled and in every group."""
    sets = [neg] + ([neg[groups == g] for g in np.unique(groups)] if groups is not None else [])
    return float(max(np.quantile(v, 1 - alpha, method="higher") for v in sets))


def evaluate(items, scores: list[np.ndarray]) -> dict:
    neg = [i for i, it in enumerate(items) if it["group"] in NEG_GROUPS]
    pos = [i for i, it in enumerate(items) if it["group"] in POS_GROUPS]
    s_neg = np.concatenate([scores[i][items[i]["label"] == 0] for i in neg])
    s_pos = np.concatenate([scores[i][items[i]["label"] == 1] for i in pos])
    y = np.r_[np.zeros(len(s_neg)), np.ones(len(s_pos))]
    m = [three_of_five(s) for s in scores]
    m_neg = np.concatenate([m[i] for i in neg])
    sat = np.concatenate([np.full(len(m[i]), items[i]["norad"]) for i in neg])
    station = np.concatenate([np.full(len(m[i]), items[i]["station"]) for i in neg])
    tau = thr(m_neg, 0.01, sat)
    per_station = {int(g): float((m_neg[station == g] > tau).mean()) for g in np.unique(station)}
    rec_neg = np.array([m[i].max() for i in neg])
    # a detection must fire while the interferer is on
    hit = np.array([m[i][items[i]["label"] == 1].max(initial=-np.inf) for i in pos])
    tau5 = thr(rec_neg, 0.05)
    det = pd.DataFrame([{"snr_db": next(o["snr_db"] for o in items[i]["ops"] if o["type"] == "interference"),
                         "duration": "whole pass" if (items[i]["label"] == 1).mean() > 0.9 else "segment",
                         "norad": items[i]["norad"], "found": h > tau5} for i, h in zip(pos, hit)])
    det["snr_bin"] = pd.cut(det.snr_db, [-11, 0, 10, 20, 36], labels=["-10..0", "0..10", "10..20", "20..35"])
    by = {c: {str(k): [round(float(v.mean()), 3), int(len(v))] for k, v in det.groupby(c, observed=True).found}
          for c in ("snr_bin", "duration", "norad")}
    return {"window_auc": float(roc_auc_score(y, np.r_[s_neg, s_pos])),
            "window_tpr_at_1pct_fpr": float((s_pos > thr(s_neg, 0.01)).mean()),
            "worst_station_fpr": max(per_station.values()), "worst_station": max(per_station, key=per_station.get),
            "rec_det_at_5pct_rec_fa": float((hit > tau5).mean()), "rec_fa_at_that_point": float((rec_neg > tau5).mean()),
            "rec_det_at_1pct_window_fa": float((hit > tau).mean()), "rec_fa_at_1pct_window_fa": float((rec_neg > tau).mean()),
            "by": by, "n_neg_recordings": len(neg), "n_pos_recordings": len(pos)}


def markdown(rep: dict) -> str:
    r = rep["models"]
    names = {"gbm_v2": "GBM v2 (current)", "contrast": "contrast feature (no training)", "srnet": "**SRNet**",
             "srnet_raw": "SRNet on plain spectrogram (ablation)"}
    rows = [("window AUC", "window_auc"), ("attacked windows found at 1 % window FPR", "window_tpr_at_1pct_fpr"),
            ("interference recordings found at 5 % recording FA", "rec_det_at_5pct_rec_fa"),
            ("worst-station window FA", "worst_station_fpr")]
    out = ["# Deep interference detector: station-grouped cross-validation on dev", "",
           f"{rep['n_recordings']} recordings, {rep['n_stations']} stations, {rep['folds']} folds, {rep['steps']} steps. "
           "Train + calib only; not independent (see docs/GATES_PHASE2_DL.md).", "",
           "| metric | " + " | ".join(names[k] for k in r) + " |", "|---" * (len(r) + 1) + "|"]
    out += [f"| {label} | " + " | ".join(f"{r[k][key]:.3f}" for k in r) + " |" for label, key in rows]
    for c, title in (("snr_bin", "SNR (dB)"), ("duration", "duration"), ("norad", "satellite")):
        out += ["", f"Recordings found at 5 % recording FA, by {title}:", "",
                "| " + title + " | n | " + " | ".join(names[k] for k in r) + " |", "|---" * (len(r) + 2) + "|"]
        for key, (_, n) in r["gbm_v2"]["by"][c].items():
            out.append(f"| {key} | {n} | " + " | ".join(f"{r[k]['by'][c][key][0]:.2f}" for k in r) + " |")
    out += ["", f"Gate: {json.dumps(rep['gate'])}"]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Cross-validate SRNet against the current interference detector")
    ap.add_argument("--steps", type=int, default=2000)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--smoke", action="store_true", help="code check only: train and score on the same data, 30 steps")
    a = ap.parse_args()
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    items = load_items()
    with open("models/interference/model.pkl", "rb") as fh:
        params = pickle.load(fh)["params"]
    groups = np.array([i["station"] for i in items])
    if a.smoke:
        a.steps, splits = 30, [(np.arange(len(items)), np.arange(len(items)))]
        params = {**params, "min_samples_leaf": 20}
    else:
        splits = list(GroupKFold(n_splits=a.folds).split(items, groups=groups))
    print(f"{len(items)} recordings, {len(set(groups))} stations, device {dev}", flush=True)
    df = window_table(items)
    scores = {k: [None] * len(items) for k in MODELS}
    for fold, (tr, te) in enumerate(splits):
        t0 = time.time()
        train_items = [items[i] for i in tr]
        for r, s in run_gbm(df, set(tr.tolist()), set(te.tolist()), params).items():
            scores["gbm_v2"][r] = s
        for name, raw in (("srnet", False), ("srnet_raw", True)):
            net = train_srnet(train_items, raw, a.steps, SEED + fold, dev)
            for i in te:
                scores[name][i] = score_srnet(net, items[i], raw, dev)
        for i in te:
            scores["contrast"][i] = score_contrast(items[i], dev)
        print(f"fold {fold + 1}/{len(splits)}: held-out stations {sorted(set(groups[te].tolist()))} "
              f"({time.time() - t0:.0f} s)", flush=True)
    res = {k: evaluate(items, scores[k]) for k in MODELS}
    b, s = res["gbm_v2"], res["srnet"]
    gate = {"a_worst_station_fpr_le_2pct": s["worst_station_fpr"] <= 0.02,
            "b_recordings_plus_0.10": s["rec_det_at_5pct_rec_fa"] >= b["rec_det_at_5pct_rec_fa"] + 0.10,
            "c_windows_plus_0.10": s["window_tpr_at_1pct_fpr"] >= b["window_tpr_at_1pct_fpr"] + 0.10}
    gate["pass"] = all(gate.values())
    rep = {"folds": len(splits), "steps": a.steps, "n_recordings": len(items), "n_stations": len(set(groups.tolist())),
           "models": res, "gate": gate}
    if a.smoke:
        print("SMOKE TEST ONLY (trained and scored on the same data):", json.dumps(res["srnet"])[:300])
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    (OUT / "report.md").write_text(markdown(rep), encoding="utf-8")
    np.savez_compressed(CACHE.parent / "dl_scores.npz", **{f"{k}__{i}": v for k in MODELS for i, v in enumerate(scores[k])})
    print(markdown(rep))
    final = train_srnet(items, False, a.steps, SEED, dev)
    Path("models/interference_dl").mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": final.state_dict(), "steps": a.steps, "seed": SEED}, "models/interference_dl/model.pt")
    print("final model (all dev) -> models/interference_dl/model.pt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
