#!/usr/bin/env python3
"""Compare CodeBERT, GraphCodeBERT and Doc2Vec method embeddings on Django.

Reproduces every table in embedding_analysis/analysis.md:

  version_stats.csv        GraphCodeBERT input stats per version (truncation, data flow)
  truncation.csv           CodeBERT (>512 tokens) vs GraphCodeBERT truncation per version
  random_pair_cosine.csv   cosine of random method pairs per version and model
  cross_version.csv        per consecutive pair: exact / identifier-level duplicates and,
                           per model at cosine >= 0.99, flagged %, precision, recall,
                           buggy flagged, label conflicts, formatting-only share
  thresholds.csv           per pair, model and threshold (fixed + calibrated): flagged %,
                           precision, recall
  within_version.csv       duplicates inside one version, per model at 0.99 and 0.999
  agreement.csv            per pair and model pair: Jaccard of flagged sets (0.99 and
                           calibrated) and top-10 nearest-neighbour overlap

Definitions
  exact duplicate      test method whose raw source text occurs in the train version
                       (same as hria-sdp-methodlevel-codebert across_versions_analysis.py)
  same identifiers     the method's sequence of identifiers/keywords occurs in the train
                       version (ignores whitespace, punctuation, string quotes, comments)
  flagged              nearest train method has cosine >= threshold
  calibrated threshold 99.9th percentile of cosine between random test x train pairs,
                       per model and pair (a fixed false-positive rate for every model)

Embeddings
  CodeBERT       <codebert-repo>/embeddings/truncated/django/<v>/{embeddings.npy,ids.json}
  GraphCodeBERT  <playground>/graphcodebert/embeddings/django/<v>/{embeddings.npy,ids.json,
                 input_stats.csv,manifest.json}
  Doc2Vec        three strategies (doc2vec/README.md):
    d2v          fine-tuned on train + test (pairwise):
                 <playground>/doc2vec/embeddings_finetuned_train_test/django/<A>_<B>/<v>/
    d2v_train    fine-tuned on train (A) only:
                 <playground>/doc2vec/embeddings_finetuned_train/django/<A>_<B>/<v>/
    d2v_base     base model, no fine-tuning: <playground>/doc2vec/embeddings_no_finetuning/django/<v>/
                 For the per-pair strategies the pair A_B vectors are used for A->B; for
                 single-version statistics the vectors of v from pair (v-1)_v (1.0_1.1 for 1.0).
  graph          Joern graph features: <playground>/output/django-<v>/features.npy (per Joern
                 function, src/codegraphs/features.py), joined to the labelled methods by
                 graph_join.py; log1p of the counts plus a `matched` column (≈1% unmatched rows
                 are all zero). Cosines use the L2-normalised vectors.

Usage
  python compare_embeddings.py --codebert-repo <path> --playground <path> --out <dir>
"""
import argparse
import json
import re
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

# Version lists come from the Joern pipeline's project registry (src/codegraphs/projects.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from codegraphs.projects import PROJECTS  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph_join import graph_matrix  # noqa: E402

VERSIONS = list(PROJECTS["django"].versions)
MODELS = {"cb": "CodeBERT", "gcb": "GraphCodeBERT", "d2v": "Doc2Vec (fine-tuned on train + test)",
          "d2v_train": "Doc2Vec (fine-tuned on train)", "d2v_base": "Doc2Vec (no fine-tuning)",
          "graph": "Joern graph features"}
FIXED_TH = [0.95, 0.98, 0.99, 0.995, 0.999]
TOK = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
SEED = 0


def norm(e):
    e = e.astype(np.float32)
    return e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-12)


class Data:
    def __init__(self, cb_repo: Path, playground: Path):
        self.cb = cb_repo / "embeddings" / "truncated" / "django"
        self.csv = cb_repo / "data" / "django"
        self.lengths = cb_repo / "data_analysis" / "results" / "lengths" / "django-length-summary.csv"
        self.gcb = playground / "graphcodebert" / "embeddings" / "django"
        self.d2v = playground / "doc2vec" / "embeddings_finetuned_train_test" / "django"
        self.d2v_train = playground / "doc2vec" / "embeddings_finetuned_train" / "django"
        self.d2v_base = playground / "doc2vec" / "embeddings_no_finetuning" / "django"
        self.graphs = playground / "output"
        self._meta = {}

    def meta(self, v):
        if v not in self._meta:
            df = pd.read_csv(self.csv / f"django-{v}_with_ids.csv", usecols=["source_code", "label", "instance_id"])
            raw = df.source_code.fillna("").astype(str).values
            self._meta[v] = dict(
                ids=df.instance_id.astype(str).tolist(),
                raw=raw,
                tok=np.array([" ".join(TOK.findall(s)) for s in raw], dtype=object),
                buggy=(df.label == "buggy").values,
            )
        return self._meta[v]

    def emb(self, model, v, pair=None, raw=False):
        """Embeddings of version v, L2-normalised unless raw=True; for the per-pair Doc2Vec
        variants `pair` = (A, B) selects the model. 'graph' = Joern graph features
        (log1p of the counts + a `matched` column, see graph_join.py)."""
        ids = self.meta(v)["ids"]
        if model == "graph":
            csv = pd.read_csv(self.csv / f"django-{v}_with_ids.csv",
                              usecols=["filepath", "method_name", "start_line", "end_line"])
            X = np.log1p(graph_matrix(csv, self.graphs, "django", v))
            return X if raw else norm(X)
        if model == "cb":
            d = self.cb / v
            got = json.load(open(d / "ids.json"))
        elif model == "gcb":
            d = self.gcb / v
            got = json.load(open(d / "ids.json"))
        elif model == "d2v_base":
            d = self.d2v_base / v
            got = open(d / "ids.txt").read().split()
        else:
            if pair is None:
                i = VERSIONS.index(v)
                pair = (VERSIONS[0], VERSIONS[1]) if i == 0 else (VERSIONS[i - 1], v)
            root = self.d2v if model == "d2v" else self.d2v_train
            d = root / f"{pair[0]}_{pair[1]}" / v
            got = open(d / "ids.txt").read().split()
        assert got == ids, f"id mismatch: {model} {v}"
        X = np.load(d / "embeddings.npy")
        return X.astype(np.float32) if raw else norm(X)


def topk(test, train, k=10, bs=2048):
    """Best cosine, argmax and top-k train indices for every test row."""
    best = np.empty(len(test), np.float32)
    arg = np.empty(len(test), np.int64)
    top = np.empty((len(test), k), np.int64)
    for s in range(0, len(test), bs):
        S = test[s:s + bs] @ train.T
        a = S.argmax(1)
        arg[s:s + bs] = a
        best[s:s + bs] = S[np.arange(len(S)), a]
        top[s:s + bs] = np.argpartition(-S, k, axis=1)[:, :k]
    return best, arg, top


def nearest_other(E, bs=2048):
    best = np.empty(len(E), np.float32)
    arg = np.empty(len(E), np.int64)
    for s in range(0, len(E), bs):
        S = E[s:s + bs] @ E.T
        S[np.arange(len(S)), np.arange(s, s + len(S))] = -2
        a = S.argmax(1)
        arg[s:s + bs] = a
        best[s:s + bs] = S[np.arange(len(S)), a]
    return best, arg


def pct(x):
    return 100 * float(np.mean(x)) if len(x) else np.nan


def per_version(D: Data):
    vs, tr, rp = [], [], []
    rng = np.random.default_rng(SEED)
    lengths = pd.read_csv(D.lengths, dtype={"version": str})
    for v in VERSIONS:
        m = D.meta(v)
        b = m["buggy"]
        st = pd.read_csv(D.gcb / v / "input_stats.csv")
        man = json.load(open(D.gcb / v / "manifest.json"))
        vs.append(dict(version=v, n=len(b), buggy_pct=pct(b),
                       gcb_trunc_buggy_pct=pct(st.code_truncated[b]), gcb_trunc_clean_pct=pct(st.code_truncated[~b]),
                       gcb_no_dataflow_pct=pct(st.n_dfg_nodes == 0)))
        row = lengths[lengths.version == v]
        tr.append(dict(version=v, n=len(b), cb_over512=int(row.more_512.iloc[0]),
                       gcb_truncated=man["n_code_truncated"]))
        i = rng.integers(0, len(b), 20000)
        j = rng.integers(0, len(b), 20000)
        keep = i != j
        r = dict(version=v)
        for mod in MODELS:
            E = D.emb(mod, v)
            c = (E[i[keep]] * E[j[keep]]).sum(1)
            r[f"{mod}_mean"] = float(c.mean())
            r[f"{mod}_p99"] = float(np.quantile(c, 0.99))
            r[f"{mod}_p999"] = float(np.quantile(c, 0.999))
        rp.append(r)
    tr = pd.DataFrame(tr)
    tr["cb_pct"] = 100 * tr.cb_over512 / tr.n
    tr["gcb_pct"] = 100 * tr.gcb_truncated / tr.n
    return pd.DataFrame(vs), tr, pd.DataFrame(rp)


def cross_version(D: Data):
    rows, thr, agr = [], [], []
    rng = np.random.default_rng(SEED)
    for a, b in zip(VERSIONS[:-1], VERSIONS[1:]):
        A, B = D.meta(a), D.meta(b)
        exact = np.isin(B["raw"], A["raw"])
        same_tok = np.isin(B["tok"], A["tok"])
        bug = B["buggy"]
        pair = f"{a}->{b}"
        r = dict(pair=pair, n_test=len(bug), n_test_buggy=int(bug.sum()), exact=int(exact.sum()),
                 exact_pct=pct(exact), same_identifiers_pct=pct(same_tok),
                 exact_buggy_pct=pct(exact[bug]), exact_clean_pct=pct(exact[~bug]),
                 nonexact_buggy=int((~exact & bug).sum()))
        flags, flags_cal, tops = {}, {}, {}
        i = rng.integers(0, len(bug), 50000)
        j = rng.integers(0, len(A["buggy"]), 50000)
        for mod in MODELS:
            Etr = D.emb(mod, a, pair=(a, b))
            Ete = D.emb(mod, b, pair=(a, b))
            best, arg, top = topk(Ete, Etr)
            tops[mod] = top
            cal = float(np.quantile((Ete[i] * Etr[j]).sum(1), 0.999))
            for th, kind in [(t, "fixed") for t in FIXED_TH] + [(cal, "calibrated_p999")]:
                f = best >= th
                tp = int((f & exact).sum())
                thr.append(dict(pair=pair, model=mod, kind=kind, threshold=th, flagged_pct=pct(f),
                                precision=100 * tp / max(f.sum(), 1), recall=100 * tp / max(exact.sum(), 1),
                                precision_same_identifiers=100 * (f & same_tok).sum() / max(f.sum(), 1)))
            f = best >= 0.99
            flags[mod] = f
            flags_cal[mod] = best >= cal
            fn = f & ~exact
            tp = int((f & exact).sum())
            r.update({f"{mod}_flagged_pct": pct(f), f"{mod}_precision": 100 * tp / max(f.sum(), 1),
                      f"{mod}_recall": 100 * tp / max(exact.sum(), 1), f"{mod}_buggy_flagged_pct": pct(f[bug]),
                      f"{mod}_label_conflict_pct": pct((A["buggy"][arg] != bug)[f]),
                      f"{mod}_flagged_nonexact": int(fn.sum()),
                      f"{mod}_nonexact_same_identifiers_pct": pct(same_tok[fn]),
                      f"{mod}_calibrated_threshold": cal})
        rows.append(r)
        for m1, m2 in combinations(MODELS, 2):
            jac = lambda F: (F[m1] & F[m2]).sum() / max((F[m1] | F[m2]).sum(), 1)
            ov = np.mean([len(set(p) & set(q)) / 10 for p, q in zip(tops[m1], tops[m2])])
            nonex = ~exact
            ov_nonex = np.mean([len(set(p) & set(q)) / 10 for p, q in zip(tops[m1][nonex], tops[m2][nonex])])
            agr.append(dict(pair=pair, models=f"{m1}-{m2}", jaccard_099=jac(flags), jaccard_calibrated=jac(flags_cal),
                            top10_overlap=ov, top10_overlap_nonexact=ov_nonex))
    return pd.DataFrame(rows), pd.DataFrame(thr), pd.DataFrame(agr)


def within_version(D: Data):
    rows = []
    for v in VERSIONS:
        m = D.meta(v)
        raw = pd.Series(m["raw"])
        b = m["buggy"]
        exact = (raw.map(raw.value_counts()) > 1).values
        g = pd.DataFrame({"s": raw, "b": b}).groupby("s").b.nunique()
        r = dict(version=v, n=len(b), distinct=int(raw.nunique()), codes_repeated=int((raw.value_counts() > 1).sum()),
                 exact_dup_rows=int(exact.sum()), exact_dup_pct=pct(exact), codes_conflicting_labels=int((g > 1).sum()))
        for mod in MODELS:
            best, arg = nearest_other(D.emb(mod, v))
            for th in (0.99, 0.999):
                f = best >= th
                t = f"{mod}_{str(th)[2:]}"
                r[f"{t}_flagged_pct"] = pct(f)
                r[f"{t}_precision"] = 100 * (f & exact).sum() / max(f.sum(), 1)
                r[f"{t}_recall"] = 100 * (f & exact).sum() / max(exact.sum(), 1)
                r[f"{t}_label_conflict_pct"] = pct((b[arg] != b)[f])
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--codebert-repo", required=True, type=Path)
    ap.add_argument("--playground", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    D = Data(args.codebert_repo, args.playground)
    vs, tr, rp = per_version(D)
    vs.to_csv(args.out / "version_stats.csv", index=False)
    tr.to_csv(args.out / "truncation.csv", index=False)
    rp.to_csv(args.out / "random_pair_cosine.csv", index=False)
    print("per-version done")
    cv, th, ag = cross_version(D)
    cv.to_csv(args.out / "cross_version.csv", index=False)
    th.to_csv(args.out / "thresholds.csv", index=False)
    ag.to_csv(args.out / "agreement.csv", index=False)
    print("cross-version done")
    within_version(D).to_csv(args.out / "within_version.csv", index=False)
    print("within-version done")


if __name__ == "__main__":
    main()
