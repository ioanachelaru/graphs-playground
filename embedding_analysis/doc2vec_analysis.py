#!/usr/bin/env python3
"""Doc2Vec-only analysis of the Django method embeddings fine-tuned on train + test
(pairwise; doc2vec/embeddings_finetuned_train_test/). Vocabulary coverage also covers the
other two strategies (no fine-tuning; fine-tuned on train only).

Writes to --out:

  d2v_tokens.csv          per version: tokens per method, short/empty methods, share of
                          token occurrences known to the model (base vocab; base vocab + words
                          added by pairwise fine-tuning; base vocab + words added by train-only
                          fine-tuning on the previous version), methods with no known token
  d2v_collisions.csv      per version: different source code with identical token sequence
                          (=> identical Doc2Vec vector), and how many of those groups have
                          conflicting labels
  d2v_blind_spots.csv     per consecutive pair: changed test methods whose token sequence
                          already exists in the train version (=> identical vector to a train
                          method), split into formatting-only vs other changes (operators,
                          literals, case, 1-char names), buggy counts and label conflicts;
                          also checks that those vectors are really identical (all three variants)
  d2v_pair_stability.csv  per version that appears in two pairs: top-10 within-version
                          nearest-neighbour overlap between its two fine-tuned models (for the
                          train + test and the train-only variants)

Tokenizer = doc2vec-experiments utils.tokenize_code (identifiers, lowercased, length > 1),
the same one used by doc2vec/embed_pairwise.py. Words added by fine-tuning are those with
count >= min_count (from the base model) in the two versions of a pair, as in gensim's
build_vocab(update=True).

Usage
  python doc2vec_analysis.py --codebert-repo <path> --playground <path> --out <dir>
                             [--base-model <path to .d2v>]   # vocabulary columns need it
Needs numpy, pandas; gensim only with --base-model.
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

# Version lists come from the Joern pipeline's project registry (src/codegraphs/projects.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from codegraphs.projects import PROJECTS  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "doc2vec"))
from tokenizer import tokenize_code  # noqa: E402

VERSIONS = list(PROJECTS["django"].versions)
PAIRS = list(zip(VERSIONS[:-1], VERSIONS[1:]))
WS = re.compile(r"\s+")
VARIANTS = ("d2v", "d2v_train", "d2v_base")  # fine-tuned on train + test / on train / not fine-tuned


def formatting_key(code: str) -> str:
    """Source with all whitespace removed and quotes unified: equal keys = formatting-only change."""
    return WS.sub("", code).replace('"', "'")


def pct(x):
    return 100 * float(np.mean(x)) if len(x) else np.nan


def norm(e):
    return e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-12)


class Data:
    def __init__(self, cb_repo: Path, playground: Path):
        self.csv = cb_repo / "data" / "django"
        root = playground / "doc2vec"
        self.roots = {"d2v": root / "embeddings_finetuned_train_test" / "django",
                      "d2v_train": root / "embeddings_finetuned_train" / "django",
                      "d2v_base": root / "embeddings_no_finetuning" / "django"}
        self._m = {}

    def meta(self, v):
        if v not in self._m:
            df = pd.read_csv(self.csv / f"django-{v}_with_ids.csv", usecols=["source_code", "label", "instance_id"])
            raw = df.source_code.fillna("").astype(str).values
            toks = [tokenize_code(s) for s in raw]
            self._m[v] = dict(ids=df.instance_id.astype(str).tolist(), raw=raw, toks=toks,
                              tokkey=np.array([" ".join(t) for t in toks], dtype=object),
                              fmt=np.array([formatting_key(s) for s in raw], dtype=object),
                              buggy=(df.label == "buggy").values)
        return self._m[v]

    def emb(self, pair, v, model="d2v"):
        """Vectors of version v; d2v / d2v_train: from the model of `pair`; d2v_base: one model."""
        d = self.roots[model] / v if model == "d2v_base" else self.roots[model] / f"{pair[0]}_{pair[1]}" / v
        assert open(d / "ids.txt").read().split() == self.meta(v)["ids"], f"id mismatch {pair} {v}"
        return np.load(d / "embeddings.npy").astype(np.float32)


def tokens_table(D, base_vocab, min_count):
    rows = []
    for v in VERSIONS:
        m = D.meta(v)
        n_tok = np.array([len(t) for t in m["toks"]])
        r = dict(version=v, n=len(n_tok), tokens_median=float(np.median(n_tok)),
                 empty_pct=pct(n_tok == 0), le3_tokens_pct=pct(n_tok <= 3),
                 le3_tokens_buggy_pct=pct((n_tok <= 3)[m["buggy"]]))
        if base_vocab is not None:
            # model used for v as a test version: pair (v-1, v); for 1.0 the pair (1.0, 1.1)
            i = VERSIONS.index(v)
            pa, pb = (VERSIONS[0], VERSIONS[1]) if i == 0 else (VERSIONS[i - 1], v)
            cnt = Counter(t for vv in (pa, pb) for doc in D.meta(vv)["toks"] for t in doc)
            added = {w for w, c in cnt.items() if c >= min_count and w not in base_vocab}
            occ = [t for doc in m["toks"] for t in doc]
            r["occ_in_base_vocab_pct"] = pct([t in base_vocab for t in occ])
            r["occ_in_final_vocab_pct"] = pct([t in base_vocab or t in added for t in occ])
            r["words_added_by_finetune"] = len(added)
            r["methods_no_known_token_pct"] = pct([not any(t in base_vocab or t in added for t in doc)
                                                  for doc in m["toks"]])
            # train-only model for v as test version: fine-tuned on v-1 only (none for 1.0)
            if i > 0:
                cnt_tr = Counter(t for doc in D.meta(VERSIONS[i - 1])["toks"] for t in doc)
                added_tr = {w for w, c in cnt_tr.items() if c >= min_count and w not in base_vocab}
                r["occ_in_train_only_vocab_pct"] = pct([t in base_vocab or t in added_tr for t in occ])
                r["methods_no_known_token_train_only_pct"] = pct(
                    [not any(t in base_vocab or t in added_tr for t in doc) for doc in m["toks"]])
            r["methods_no_known_token_base_pct"] = pct([not any(t in base_vocab for t in doc) for doc in m["toks"]])
        rows.append(r)
    return pd.DataFrame(rows)


def collisions_table(D):
    rows = []
    for v in VERSIONS:
        m = D.meta(v)
        df = pd.DataFrame({"raw": m["raw"], "tok": m["tokkey"], "b": m["buggy"]})
        g = df.groupby("tok").agg(n_raw=("raw", "nunique"), n=("raw", "size"), n_lab=("b", "nunique"))
        coll = g[g.n_raw > 1]
        rows.append(dict(version=v, n=len(df), groups_distinct_code_same_tokens=len(coll),
                         methods_in_such_groups=int(coll.n.sum()), methods_in_such_groups_pct=100 * coll.n.sum() / len(df),
                         groups_with_conflicting_labels=int((coll.n_lab > 1).sum())))
    return pd.DataFrame(rows)


def blind_spots_table(D):
    rows = []
    for a, b in PAIRS:
        A, B = D.meta(a), D.meta(b)
        exact = np.isin(B["raw"], A["raw"])
        same_tok = np.isin(B["tokkey"], A["tokkey"])
        same_fmt = np.isin(B["fmt"], A["fmt"])
        hidden = ~exact & same_tok                      # changed code, identical Doc2Vec input
        fmt_only = hidden & same_fmt
        other = hidden & ~same_fmt
        bug = B["buggy"]
        # label of the train method(s) with the same tokens
        lab = pd.DataFrame({"t": A["tokkey"], "b": A["buggy"]}).groupby("t").b.agg(lambda s: set(s))
        conflict = np.array([h and (bug[k] not in lab[B["tokkey"][k]] or len(lab[B["tokkey"][k]]) > 1)
                             for k, h in enumerate(hidden)])
        # sanity check: these test methods have an identical vector in the train version (all variants)
        idx = np.where(hidden)[0]
        best = {}
        for mod in VARIANTS:
            Ea, Eb = norm(D.emb((a, b), a, mod)), norm(D.emb((a, b), b, mod))
            best[mod] = float(min((Ea @ Eb[k]).max() for k in idx)) if len(idx) else 1.0
        rows.append(dict(pair=f"{a}->{b}", n_test=len(bug), changed=int((~exact).sum()),
                         changed_same_tokens=int(hidden.sum()), changed_same_tokens_pct_of_changed=pct(hidden[~exact]),
                         formatting_only=int(fmt_only.sum()), other_change=int(other.sum()),
                         changed_buggy=int((~exact & bug).sum()), changed_same_tokens_buggy=int((hidden & bug).sum()),
                         other_change_buggy=int((other & bug).sum()), label_conflicts=int(conflict.sum()),
                         min_cosine_to_train=best["d2v"],
                         min_cosine_to_train_d2v_train=best["d2v_train"],
                         min_cosine_to_train_d2v_base=best["d2v_base"]))
    return pd.DataFrame(rows)


def _overlap(E1, E2, k, bs):
    ov = []
    for s in range(0, len(E1), bs):
        tops = []
        for E in (E1, E2):
            S = E[s:s + bs] @ E.T
            S[np.arange(len(S)), np.arange(s, s + len(S))] = -2
            tops.append(np.argpartition(-S, k, axis=1)[:, :k])
        ov += [len(set(p) & set(q)) / k for p, q in zip(*tops)]
    return float(np.mean(ov))


def pair_stability(D, k=10, bs=2048):
    """For the two fine-tuned variants: v is embedded by the model of (v-1, v) and of (v, v+1).
    The variant without fine-tuning has one model, so its overlap is 1 by construction."""
    rows = []
    for i in range(1, len(VERSIONS) - 1):
        v = VERSIONS[i]
        p1, p2 = (VERSIONS[i - 1], v), (v, VERSIONS[i + 1])
        r = dict(version=v, model_as_test=f"{p1[0]}_{p1[1]}", model_as_train=f"{p2[0]}_{p2[1]}")
        r["top10_overlap"] = _overlap(norm(D.emb(p1, v)), norm(D.emb(p2, v)), k, bs)
        r["top10_overlap_d2v_train"] = _overlap(norm(D.emb(p1, v, "d2v_train")), norm(D.emb(p2, v, "d2v_train")), k, bs)
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--codebert-repo", required=True, type=Path)
    ap.add_argument("--playground", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--base-model", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    D = Data(args.codebert_repo, args.playground)
    base_vocab, min_count = None, None
    if args.base_model:
        from gensim.models.doc2vec import Doc2Vec
        model = Doc2Vec.load(str(args.base_model), mmap="r")
        base_vocab, min_count = set(model.wv.key_to_index), model.min_count
        del model
    tokens_table(D, base_vocab, min_count).to_csv(args.out / "d2v_tokens.csv", index=False)
    print("tokens done")
    collisions_table(D).to_csv(args.out / "d2v_collisions.csv", index=False)
    blind_spots_table(D).to_csv(args.out / "d2v_blind_spots.csv", index=False)
    print("collisions / blind spots done")
    pair_stability(D).to_csv(args.out / "d2v_pair_stability.csv", index=False)
    print("pair stability done")


if __name__ == "__main__":
    main()
