#!/usr/bin/env python3
"""Cross-version defect prediction on Django with and without duplicated test methods.

For every consecutive version pair (train = A, test = B) and every embedding
(CodeBERT, GraphCodeBERT, Doc2Vec) a RandomForest is trained on all methods of A
and evaluated on three test sets drawn from B:

  all              every method of B
  no_exact         without methods whose source text occurs unchanged in A
  no_same_tokens   also without methods whose identifier sequence occurs in A
                   (i.e. formatting-only changes are treated as duplicates too)

--train-filter removes training methods that also occur in the test version: by exact
source (exact), by identifier sequence (same_tokens), or the same number chosen at random
(random: same number of buggy and clean methods as 'exact', a control for the smaller
training set). Default none = train on all of A.

Classifier settings follow doc2vec-experiments/src/predict_with_leakage.py:
RandomForest, 500 trees, class_weight="balanced", one fit per seed. Forests are trained in
parallel threads (--workers); --n-jobs sets each forest's own n_jobs (results do not depend on either).
Embeddings are L2-normalised (as in the duplicate analysis); the Joern graph features\n(model "graph") are used as log1p counts without normalisation.

Outputs (in --out):
  metrics.csv       one row per pair x model x seed x test set: size, buggy count,
                    MCC, AUC, AUPRC, F1/precision/recall (buggy), false-alarm rate
  predictions.csv   one row per pair x model x test method: instance_id, label,
                    predicted probability (mean over seeds), and the duplicate flags
  summary.csv       median / min / max over pairs per model x test set (seed-averaged),
                    using only pairs where the test set has >= --min-buggy buggy methods

Usage
  python prediction/predict_dedup.py --codebert-repo <path> --playground <path> \\
      --out prediction/results [--seeds 0 1 2] [--pairs 1.0:1.1 ...] [--models cb gcb d2v]
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, f1_score, matthews_corrcoef,
                             precision_score, recall_score, roc_auc_score)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "embedding_analysis"))
from compare_embeddings import MODELS, VERSIONS, Data  # noqa: E402

TEST_SETS = ("all", "no_exact", "no_same_tokens")


def metrics(y, proba, pred):
    r = dict(n=len(y), n_buggy=int(y.sum()))
    two = 0 < y.sum() < len(y)
    r["mcc"] = matthews_corrcoef(y, pred) if two else np.nan
    r["auc"] = roc_auc_score(y, proba) if two else np.nan
    r["auprc"] = average_precision_score(y, proba) if two else np.nan
    r["f1_buggy"] = f1_score(y, pred, zero_division=0) if two else np.nan
    r["precision_buggy"] = precision_score(y, pred, zero_division=0) if two else np.nan
    r["recall_buggy"] = recall_score(y, pred, zero_division=0) if two else np.nan
    clean = y == 0
    r["far"] = float(pred[clean].mean()) if clean.any() else np.nan
    return r


def fit_one(X_tr, y_tr, X_te, seed, n_jobs):
    t0 = time.time()
    clf = RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=seed, n_jobs=n_jobs)
    clf.fit(X_tr, y_tr)
    return clf.predict_proba(X_te)[:, 1], time.time() - t0


def train_mask(kind, tr_exact, tr_tok, seed, y):
    """Which training methods to keep.
    none: all; exact: drop methods whose source occurs in the test version; same_tokens: also
    drop methods whose identifier sequence occurs there; random: keep as many buggy and as many
    clean methods as 'exact' keeps, chosen at random (seeded), as a control for the smaller
    training set."""
    if kind == "none":
        return np.ones(len(tr_exact), bool)
    if kind == "exact":
        return ~tr_exact
    if kind == "same_tokens":
        return ~tr_tok
    keep = np.zeros(len(tr_exact), bool)
    rng = np.random.RandomState(1000 + seed)
    for cls in (0, 1):
        idx = np.where(y == cls)[0]
        keep[rng.choice(idx, int((~tr_exact & (y == cls)).sum()), replace=False)] = True
    return keep


def run(args):
    D = Data(args.codebert_repo, args.playground)
    pairs = [tuple(p.split(":")) for p in args.pairs] if args.pairs else list(zip(VERSIONS[:-1], VERSIONS[1:]))
    rows, preds = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for a, b in pairs:
            A, B = D.meta(a), D.meta(b)
            exact = np.isin(B["raw"], A["raw"])
            same_tok = np.isin(B["tok"], A["tok"])
            masks = {"all": np.ones(len(exact), bool), "no_exact": ~exact, "no_same_tokens": ~(exact | same_tok)}
            y_all, y_te = A["buggy"].astype(int), B["buggy"].astype(int)
            # training methods that also occur in the test version (exact source / same identifiers)
            tr_exact = np.isin(A["raw"], B["raw"])
            tr_tok = tr_exact | np.isin(A["tok"], B["tok"])
            keep = {seed: train_mask(args.train_filter, tr_exact, tr_tok, seed, y_all) for seed in args.seeds}
            jobs = {}
            for mod in args.models:
                X_all = D.emb(mod, a, pair=(a, b), raw=(mod == "graph"))
                X_te = D.emb(mod, b, pair=(a, b), raw=(mod == "graph"))
                for seed in args.seeds:
                    k = keep[seed]
                    jobs[(mod, seed)] = pool.submit(fit_one, X_all[k], y_all[k], X_te, seed, args.n_jobs)
            for (mod, seed), fut in jobs.items():
                proba, secs = fut.result()
                pred = (proba >= 0.5).astype(int)
                for name in TEST_SETS:
                    m = masks[name]
                    y_tr = y_all[keep[seed]]
                    extra = {} if args.train_filter == "none" else {"train_filter": args.train_filter}
                    rows.append(dict(pair=f"{a}->{b}", model=mod, seed=seed, test_set=name, **extra,
                                     n_train=len(y_tr), n_train_buggy=int(y_tr.sum()),
                                     **metrics(y_te[m], proba[m], pred[m]), seconds=secs))
                preds.append(pd.DataFrame(dict(pair=f"{a}->{b}", model=mod, seed=seed,
                                               instance_id=B["ids"], buggy=y_te, proba=proba,
                                               exact_dup=exact, same_tokens_dup=same_tok)))
                print(f"{a}->{b} {mod} seed {seed}: {secs:.0f}s  "
                      + "  ".join(f"{r['test_set']} mcc={r['mcc']:.3f}" for r in rows[-3:]), flush=True)
    return pd.DataFrame(rows), pd.concat(preds, ignore_index=True)


def summarise(M, min_buggy):
    keys = ["pair", "model", "test_set"]
    avg = M.groupby(keys, sort=False).agg(n=("n", "first"), n_buggy=("n_buggy", "first"),
                                          mcc=("mcc", "mean"), auc=("auc", "mean"), auprc=("auprc", "mean"),
                                          f1_buggy=("f1_buggy", "mean"), far=("far", "mean")).reset_index()
    ok = avg[avg.n_buggy >= min_buggy]
    out = []
    for (mod, ts), g in ok.groupby(["model", "test_set"], sort=False):
        r = dict(model=mod, test_set=ts, n_pairs=len(g))
        for c in ("mcc", "auc", "auprc", "f1_buggy", "far"):
            r[f"{c}_median"], r[f"{c}_min"], r[f"{c}_max"] = g[c].median(), g[c].min(), g[c].max()
        out.append(r)
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--codebert-repo", required=True, type=Path)
    ap.add_argument("--playground", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--pairs", nargs="+", help="A:B pairs; default = all 23 consecutive pairs")
    ap.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    ap.add_argument("--min-buggy", type=int, default=20)
    ap.add_argument("--train-filter", default="none", choices=["none", "exact", "same_tokens", "random"],
                    help="remove training methods that also occur in the test version (see train_mask)")
    ap.add_argument("--workers", type=int, default=9, help="forests trained in parallel (threads)")
    ap.add_argument("--n-jobs", type=int, default=1, help="RandomForest n_jobs per forest (results do not depend on it)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    M, P = run(args)
    M.to_csv(args.out / "metrics.csv", index=False)
    keys = ["pair", "model", "instance_id", "buggy", "exact_dup", "same_tokens_dup"]
    P.groupby(keys, sort=False).proba.mean().reset_index().to_csv(args.out / "predictions.csv", index=False)
    summarise(M, args.min_buggy).to_csv(args.out / "summary.csv", index=False)
    print("done")


if __name__ == "__main__":
    main()
