#!/usr/bin/env python3
"""Tables for prediction/results.md from the metrics.csv written by predict_dedup.py.

Writes to the same folder:
  per_pair.csv       seed-averaged metrics per pair x model x test set
  paired_drops.csv   per model: median change from 'all' to each deduplicated test set,
                     over pairs with >= --min-buggy buggy methods in the deduplicated set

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


if __name__ == "__main__":
    main()
