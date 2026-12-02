#!/usr/bin/env python3
"""Tables for prediction/results.md from the metrics.csv written by predict_dedup.py.

Writes to the same folder:
  per_pair.csv       seed-averaged metrics per pair x model x test set
  paired_drops.csv   per model: median change from 'all' to each deduplicated test set,
                     over pairs with >= --min-buggy buggy methods in the deduplicated set
  train_filter_summary.csv   (if metrics_train_filter.csv exists, i.e. runs with --train-filter)
                     per model x training filter x test set: median metrics over pairs, median
                     training size, and the median paired change against training on all of N

Usage
  python prediction/summarise_results.py --results prediction/results
"""
import argparse
from pathlib import Path

import pandas as pd

METRICS = ["mcc", "auc", "auprc", "f1_buggy", "far"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--min-buggy", type=int, default=20)
    args = ap.parse_args()
    M = pd.read_csv(args.results / "metrics.csv")
    P = (M.groupby(["pair", "model", "test_set"], sort=False)
          .agg(n=("n", "first"), n_buggy=("n_buggy", "first"), **{m: (m, "mean") for m in METRICS},
               mcc_seed_sd=("mcc", "std"))
          .reset_index())
    P.to_csv(args.results / "per_pair.csv", index=False)
    rows = []
    for mod, g in P.groupby("model", sort=False):
        w = g.pivot_table(index="pair", columns="test_set", values=METRICS + ["n_buggy"], sort=False)
        for ts in ("no_exact", "no_same_tokens"):
            ok = w[("n_buggy", ts)] >= args.min_buggy
            r = dict(model=mod, test_set=ts, n_pairs=int(ok.sum()))
            for m in METRICS:
                r[f"{m}_all_median"] = w.loc[ok, (m, "all")].median()
                r[f"{m}_dedup_median"] = w.loc[ok, (m, ts)].median()
                r[f"{m}_change_median"] = (w.loc[ok, (m, ts)] - w.loc[ok, (m, "all")]).median()
            rows.append(r)
    pd.DataFrame(rows).to_csv(args.results / "paired_drops.csv", index=False)

    tf_path = args.results / "metrics_train_filter.csv"
    if tf_path.exists():
        T = pd.concat([M.assign(train_filter="none"), pd.read_csv(tf_path)], ignore_index=True)
        keys = ["train_filter", "pair", "model", "test_set"]
        A = (T.groupby(keys, sort=False)
              .agg(n_train=("n_train", "mean"), n_train_buggy=("n_train_buggy", "mean"),
                   **{m: (m, "mean") for m in METRICS})
              .reset_index())
        base = A[A.train_filter == "none"].set_index(["pair", "model", "test_set"])
        out = []
        for (tf, mod, ts), g in A.groupby(["train_filter", "model", "test_set"], sort=False):
            r = dict(train_filter=tf, model=mod, test_set=ts, n_pairs=len(g),
                     n_train_median=g.n_train.median(), n_train_buggy_median=g.n_train_buggy.median())
            b = base.loc[[(p, mod, ts) for p in g.pair]]
            for m in METRICS:
                r[f"{m}_median"] = g[m].median()
                r[f"{m}_change_vs_none_median"] = float(pd.Series(g[m].values - b[m].values).median())
            out.append(r)
        pd.DataFrame(out).to_csv(args.results / "train_filter_summary.csv", index=False)


if __name__ == "__main__":
    main()
