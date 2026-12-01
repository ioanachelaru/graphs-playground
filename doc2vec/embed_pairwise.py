"""Pairwise Doc2Vec method embeddings for consecutive versions.

Method-level port of the 'pairwise' strategy in doc2vec-experiments
(src/pairwise_pipeline.py). For each consecutive pair (A, B):
  1. load a fresh copy of the base model,
  2. fine-tune it on the methods of A and B (vocabulary updated, 10 epochs),
  3. embed every method of A and B with infer_vector(epochs=200).

Input: the method CSVs of hria-sdp-methodlevel-codebert
(data/<project>/<project>-<version>_with_ids.csv), so methods and instance ids
match the CodeBERT and GraphCodeBERT embeddings. Every row is embedded, including
methods with few tokens (the file-level pipeline drops documents with <= 5 tokens).

Tokenizer: identical to doc2vec-experiments utils.tokenize_code
(identifiers [A-Za-z_][A-Za-z_0-9]*, lower-cased, length > 1).

Output: <out>/<project>/<A>_<B>/<version>/{embeddings.npy, ids.json} plus
<out>/<project>/<A>_<B>/manifest.json. A version gets a different vector in each
pair it belongs to, so outputs are stored per pair.

Reproducibility: infer_vector is seeded from each method's token sequence, so a
given fine-tuned model always gives the same vectors, and methods with identical
tokens get identical vectors. Fine-tuning itself is only
bit-reproducible with --workers 1 (gensim multi-threaded training is not).

Usage:
  python doc2vec/embed_pairwise.py --base-model doc2vec/base_model/base_model_python_100repos.d2v \
      --data-dir ../hria-sdp-methodlevel-codebert/data --project django --pairs 4.2:5.0
"""
import argparse
import json
import re
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from gensim.models.doc2vec import Doc2Vec, TaggedDocument

VERSIONS = {
    "django": [f"1.{i}" for i in range(12)] + [f"{a}.{b}" for a in (2, 3, 4, 5) for b in range(3)],
    "activemq": ["5.0.0", "5.1.0", "5.2.0", "5.3.0", "5.8.0"],
}
TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def tokenize_code(code: str) -> list[str]:
    """Same as doc2vec-experiments utils.tokenize_code."""
    return [sys.intern(t.lower()) for t in TOKEN_RE.findall(code) if len(t) > 1]


def load_version(data_dir, project, version):
    df = pd.read_csv(Path(data_dir) / project / f"{project}-{version}_with_ids.csv",
                     usecols=["instance_id", "source_code"])
    ids = df["instance_id"].astype(str).tolist()
    docs = [TaggedDocument(tokenize_code(c), [i])
            for c, i in zip(df["source_code"].fillna("").astype(str), ids)]
    return ids, docs


def infer_all(model, docs, epochs, seed):
    out = np.zeros((len(docs), model.vector_size), dtype=np.float32)
    for k, d in enumerate(docs):
        # seed from the token sequence: identical methods get identical vectors
        # (gensim expects the RandomState API)
        model.random = np.random.RandomState((seed + zlib.crc32(" ".join(d.words).encode())) % 2**32)
        out[k] = model.infer_vector(d.words, epochs=epochs)
    return out


def run_pair(a, b, args):
    out = Path(args.out_dir) / args.project / f"{a}_{b}"
    if (out / "manifest.json").exists() and not args.overwrite:
        print(f"skip {a}_{b} (exists)", flush=True)
        return
    t0 = time.time()
    ids_a, docs_a = load_version(args.data_dir, args.project, a)
    ids_b, docs_b = load_version(args.data_dir, args.project, b)
    model = Doc2Vec.load(args.base_model)  # fresh copy for every pair
    if args.workers:
        model.workers = args.workers
    base_vocab = len(model.wv)
    corpus = docs_a + docs_b
    model.build_vocab(corpus, update=True)
    # gensim 4: build_vocab(update=True) replaces the doc tags but keeps the old
    # dv.vectors array. If it is smaller than the new tag set, training writes past
    # it (segfault); if larger, the new tags silently reuse the base model's doc
    # vectors. Give the new tags fresh, seeded vectors instead.
    resized = model.dv.vectors.shape[0] != len(model.dv)
    if resized:
        model.dv.vectors = model.dv.vectors[:0]
        model.dv.resize_vectors(seed=model.seed)
    model.train(corpus, total_examples=len(corpus), epochs=args.finetune_epochs)
    t_ft = time.time() - t0
    for v, ids, docs in ((a, ids_a, docs_a), (b, ids_b, docs_b)):
        vecs = infer_all(model, docs, args.infer_epochs, args.seed)
        d = out / v
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / "embeddings.npy", vecs)
        (d / "ids.json").write_text(json.dumps(ids), encoding="utf-8")
    manifest = {
        "project": args.project, "version_a": a, "version_b": b,
        "n_a": len(ids_a), "n_b": len(ids_b),
        "n_empty_docs_a": sum(not d.words for d in docs_a),
        "n_empty_docs_b": sum(not d.words for d in docs_b),
        "base_model": Path(args.base_model).name, "vector_size": model.vector_size,
        "base_vocab": base_vocab, "vocab_after_finetune": len(model.wv),
        "finetune_epochs": args.finetune_epochs, "infer_epochs": args.infer_epochs,
        "seed": args.seed, "workers": model.workers, "dv_resized": resized,
        "seconds_finetune": round(t_ft, 1), "seconds_total": round(time.time() - t0, 1),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-model", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent / "embeddings"))
    ap.add_argument("--project", default="django", choices=sorted(VERSIONS))
    ap.add_argument("--pairs", nargs="*", help="A:B pairs; default = all consecutive pairs")
    ap.add_argument("--finetune-epochs", type=int, default=10)
    ap.add_argument("--infer-epochs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=0, help="0 = keep the base model's setting")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    vs = VERSIONS[args.project]
    pairs = [tuple(p.split(":")) for p in args.pairs] if args.pairs else list(zip(vs, vs[1:]))
    for a, b in pairs:
        run_pair(a, b, args)


if __name__ == "__main__":
    main()
