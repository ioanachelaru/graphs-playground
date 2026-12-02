#!/usr/bin/env python3
"""Does it matter that identical methods inside one test version are scored separately?

Reads predictions.csv files of predict_dedup.py (seed-averaged probabilities, training on all of
N) and scores each test set twice:
  per_instance   every method row counts (as in results.md)
  collapsed      methods with identical source in the same test version count once; the group
                 is buggy if any copy is buggy; its probability is the mean of the copies
                 (identical code gets identical features, so the copies' probabilities are equal)
Writes collapsed_test_duplicates.csv (per pair x model x test set) and prints medians.

Usage
  python prediction/collapse_duplicates.py --codebert-repo <path> --predictions a.csv b.csv \
      --out prediction/results/collapsed_test_duplicates.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import matthews_corrcoef, roc_auc_score


def score(y, p):
    two = 0 < y.sum() < len(y)
    return (roc_auc_score(y, p) if two else np.nan, matthews_corrcoef(y, p >= 0.5) if two else np.nan)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--codebert-repo", required=True, type=Path)
    ap.add_argument("--predictions", nargs="+", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    code = {}
    rows = []
    for path in a.predictions:
        P = pd.read_csv(path, dtype={"instance_id": str})
        for (pair, mod), g in P.groupby(["pair", "model"], sort=False):
            v = pair.split("->")[1]
            if v not in code:
                df = pd.read_csv(a.codebert_repo / "data" / "django" / f"django-{v}_with_ids.csv",
                                 usecols=["instance_id", "source_code"], dtype={"instance_id": str})
                code[v] = df.set_index("instance_id").source_code.fillna("")
            g = g.assign(code=code[v].loc[g.instance_id].values)
            sets = {"all": np.ones(len(g), bool), "no_exact": ~g.exact_dup.values,
                    "no_same_tokens": ~(g.exact_dup.values | g.same_tokens_dup.values)}
            for ts, m in sets.items():
                h = g[m]
                c = h.groupby("code").agg(buggy=("buggy", "max"), proba=("proba", "mean"), n=("buggy", "size"))
                auc_i, mcc_i = score(h.buggy.values, h.proba.values)
                auc_c, mcc_c = score(c.buggy.values, c.proba.values)
                rows.append(dict(pair=pair, model=mod, test_set=ts, n_instances=len(h), n_unique=len(c),
                                 n_buggy_instances=int(h.buggy.sum()), n_buggy_unique=int(c.buggy.sum()),
                                 auc_per_instance=auc_i, auc_collapsed=auc_c, mcc_per_instance=mcc_i, mcc_collapsed=mcc_c))
    R = pd.DataFrame(rows)
    R.to_csv(a.out, index=False)
    R["dup_pct"] = 100 * (1 - R.n_unique / R.n_instances)
    print(R.groupby(["model", "test_set"])[["dup_pct", "auc_per_instance", "auc_collapsed", "mcc_per_instance", "mcc_collapsed"]]
          .median().round(3).to_string())


if __name__ == "__main__":
    main()
