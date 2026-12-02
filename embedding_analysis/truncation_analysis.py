#!/usr/bin/env python3
"""CodeBERT truncation on Django: which methods are cut, whether cutting creates duplicates,
and whether truncated methods are misclassified more often.

The CodeBERT embeddings (hria-sdp-methodlevel-codebert) encode the raw source with
truncation=True, max_length=512, i.e. at most 510 code tokens. This script re-tokenises every
method with the same RoBERTa BPE tokenizer and writes to --out:

  truncation_tokens.csv     per version: methods, truncated methods (> 510 code tokens), check
                            against the repo's own length summary (more_512)
  truncation_duplicates.csv per version / pair: methods whose truncated input equals another
                            method's although the full source differs (identical CodeBERT input,
                            hence identical embedding), within a version and against the
                            previous version; with label conflicts and an embedding check
  truncation_errors.csv     per model and test set: share of truncated methods among all test
                            methods, among false negatives and false positives, and the error
                            rate of truncated vs not truncated methods (from predictions.csv of
                            prediction/predict_dedup.py, probability >= 0.5 = buggy)

Usage (needs transformers for the tokenizer):
  python embedding_analysis/truncation_analysis.py --codebert-repo <path> --playground <path> \
      --tokenizer microsoft/codebert-base-mlm --predictions run1/predictions.csv ... --out <dir>
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from transformers import AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from codegraphs.projects import PROJECTS  # noqa: E402

VERSIONS = list(PROJECTS["django"].versions)
MAX_CODE = 510


def tokens(tok, codes):
    # Windows checkouts of the method CSVs have "\r\n" inside the code; the CodeBERT embeddings were
    # computed on "\n" (this reproduces the repo's more_512 counts exactly), so normalise first.
    codes = [c.replace("\r\n", "\n") for c in codes]
    ids = tok(codes, add_special_tokens=False, truncation=False)["input_ids"]
    n = np.array([len(x) for x in ids])
    key = np.array([hashlib.sha1(np.array(x[:MAX_CODE], dtype=np.int32).tobytes()).hexdigest() for x in ids], dtype=object)
    return n, key


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--codebert-repo", required=True, type=Path)
    ap.add_argument("--playground", required=True, type=Path)
    ap.add_argument("--tokenizer", default="microsoft/codebert-base-mlm")
    ap.add_argument("--predictions", nargs="*", default=[], type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(a.tokenizer)
    lengths = pd.read_csv(a.codebert_repo / "data_analysis" / "results" / "lengths" / "django-length-summary.csv",
                          dtype={"version": str}).set_index("version")
    info, rows = {}, []
    for v in VERSIONS:
        df = pd.read_csv(a.codebert_repo / "data" / "django" / f"django-{v}_with_ids.csv",
                         usecols=["source_code", "label", "instance_id"])
        raw = df.source_code.fillna("").astype(str).values
        n, key = tokens(tok, raw)
        info[v] = dict(ids=df.instance_id.astype(str).values, raw=raw, n=n, key=key, buggy=(df.label == "buggy").values)
        b = info[v]["buggy"]
        rows.append(dict(version=v, n=len(n), truncated=int((n > MAX_CODE).sum()), truncated_pct=100 * (n > MAX_CODE).mean(),
                         truncated_buggy_pct=100 * (n > MAX_CODE)[b].mean() if b.any() else np.nan,
                         truncated_clean_pct=100 * (n > MAX_CODE)[~b].mean(),
                         repo_more_512=int(lengths.loc[v, "more_512"]) if v in lengths.index else np.nan))
        print(v, rows[-1]["truncated"], rows[-1]["repo_more_512"], flush=True)
    pd.DataFrame(rows).to_csv(a.out / "truncation_tokens.csv", index=False)

    # duplicates created by truncation
    dup = []
    cb = a.codebert_repo / "embeddings" / "truncated" / "django"
    norm = lambda e: e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-12)
    for i, v in enumerate(VERSIONS):
        m = info[v]
        d = pd.DataFrame({"raw": m["raw"], "key": m["key"], "b": m["buggy"], "trunc": m["n"] > MAX_CODE})
        g = d[d.trunc].groupby("key").agg(n_raw=("raw", "nunique"), n=("raw", "size"), n_lab=("b", "nunique"))
        g = g[g.n_raw > 1]
        r = dict(version=v, within_groups=len(g), within_methods=int(g.n.sum()), within_conflicting_groups=int((g.n_lab > 1).sum()))
        if i > 0:
            p = info[VERSIONS[i - 1]]
            exact = np.isin(m["raw"], p["raw"])
            same_input = ~exact & (m["n"] > MAX_CODE) & np.isin(m["key"], p["key"][p["n"] > MAX_CODE])
            r.update(pair=f"{VERSIONS[i - 1]}->{v}", cross_new_duplicates=int(same_input.sum()),
                     cross_new_duplicates_buggy=int((same_input & m["buggy"]).sum()))
            if same_input.any():
                E, Ep = norm(np.load(cb / v / "embeddings.npy")), norm(np.load(cb / VERSIONS[i - 1] / "embeddings.npy"))
                assert json.load(open(cb / v / "ids.json")) == list(m["ids"])
                r["cross_min_cosine"] = float(min((Ep @ E[k]).max() for k in np.where(same_input)[0]))
        dup.append(r)
    pd.DataFrame(dup).to_csv(a.out / "truncation_duplicates.csv", index=False)

    # truncation vs errors
    err = []
    for path in a.predictions:
        P = pd.read_csv(path, dtype={"instance_id": str})
        for (pair, mod), g in P.groupby(["pair", "model"], sort=False):
            v = pair.split("->")[1]
            n = pd.Series(info[v]["n"], index=info[v]["ids"])
            g = g.assign(trunc=(n.loc[g.instance_id].values > MAX_CODE), pred=g.proba >= 0.5)
            for ts, mask in (("all", np.ones(len(g), bool)), ("no_exact", ~g.exact_dup.values)):
                h = g[mask]
                fn, fp = h[h.buggy.astype(bool) & ~h.pred], h[~h.buggy.astype(bool) & h.pred]
                wrong = h.buggy.astype(bool) != h.pred
                err.append(dict(pair=pair, model=mod, test_set=ts, n=len(h), trunc_pct=100 * h.trunc.mean(),
                                trunc_pct_buggy=100 * h.trunc[h.buggy.astype(bool)].mean(),
                                trunc_pct_fn=100 * fn.trunc.mean() if len(fn) else np.nan,
                                trunc_pct_fp=100 * fp.trunc.mean() if len(fp) else np.nan,
                                err_rate_trunc=100 * wrong[h.trunc].mean() if h.trunc.any() else np.nan,
                                err_rate_not_trunc=100 * wrong[~h.trunc].mean()))
    if err:
        pd.DataFrame(err).to_csv(a.out / "truncation_errors.csv", index=False)


if __name__ == "__main__":
    main()
