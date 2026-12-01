"""Two more Doc2Vec method-embedding strategies, next to embed_pairwise.py (which fine-tunes on
both versions of a pair; output doc2vec/embeddings_finetuned_train_test/).

  base        infer every version directly with the base model (100 Python repos, no
              fine-tuning). One vector per method; all versions share one space.
              Output: <out>/<project>/<version>/{embeddings.npy, ids.txt} + manifest.csv
  train_only  for each consecutive pair (A, B): fresh base model, vocabulary update and
              fine-tuning on the methods of A only (10 epochs), then infer A and B. The
              test version B is never seen during training.
              Output: <out>/<project>/<A>_<B>/<version>/{embeddings.npy, ids.txt} + manifest.csv

Tokenizer, inference settings (epochs=200) and content-seeded inference are the same as
embed_pairwise.py. Because inference is seeded by the token sequence and does not change the
model, each distinct token sequence is inferred once and reused (identical results to
inferring every row, much faster).

Usage:
  python doc2vec/embed_variants.py --strategy base --base-model <.d2v> \
      --data-dir ../hria-sdp-methodlevel-codebert/data --out-dir doc2vec/embeddings_no_finetuning
  python doc2vec/embed_variants.py --strategy train_only --base-model <.d2v> \
      --data-dir ../hria-sdp-methodlevel-codebert/data --out-dir doc2vec/embeddings_finetuned_train \
      [--pairs 1.0:1.1 ...]
"""
import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np
from gensim.models.doc2vec import Doc2Vec

sys.path.insert(0, str(Path(__file__).resolve().parent))
from embed_pairwise import VERSIONS, infer_all, load_version  # noqa: E402


def infer_unique(model, docs, epochs, seed, cache):
    """infer_all, but each distinct token sequence is inferred once (cache: key -> vector)."""
    keys = [" ".join(d.words) for d in docs]
    todo = {}
    for k, d in zip(keys, docs):
        if k not in cache and k not in todo:
            todo[k] = d
    if todo:
        vecs = infer_all(model, list(todo.values()), epochs, seed)
        cache.update(zip(todo.keys(), vecs))
    return np.stack([cache[k] for k in keys]).astype(np.float32), len(todo)


def write(out, ids, vecs):
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "embeddings.npy", vecs)
    (out / "ids.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")


def write_manifest(path, manifest):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "value"])
        w.writerows(manifest.items())
    print(manifest, flush=True)


def run_base(args):
    model = Doc2Vec.load(args.base_model)
    cache = {}
    for v in args.versions or VERSIONS[args.project]:
        out = Path(args.out_dir) / args.project / v
        if (out / "manifest.csv").exists() and not args.overwrite:
            print(f"skip {v} (exists)", flush=True)
            continue
        t0 = time.time()
        ids, docs = load_version(args.data_dir, args.project, v)
        vecs, n_new = infer_unique(model, docs, args.infer_epochs, args.seed, cache)
        write(out, ids, vecs)
        write_manifest(out / "manifest.csv", {
            "strategy": "base", "project": args.project, "version": v, "n": len(ids),
            "n_inferred_new": n_new, "base_model": Path(args.base_model).name,
            "vector_size": model.vector_size, "vocab": len(model.wv), "infer_epochs": args.infer_epochs,
            "seed": args.seed, "seconds": round(time.time() - t0, 1)})


def run_train_only(args):
    vs = VERSIONS[args.project]
    pairs = [tuple(p.split(":")) for p in args.pairs] if args.pairs else list(zip(vs, vs[1:]))
    for a, b in pairs:
        out = Path(args.out_dir) / args.project / f"{a}_{b}"
        if (out / "manifest.csv").exists() and not args.overwrite:
            print(f"skip {a}_{b} (exists)", flush=True)
            continue
        t0 = time.time()
        ids_a, docs_a = load_version(args.data_dir, args.project, a)
        ids_b, docs_b = load_version(args.data_dir, args.project, b)
        model = Doc2Vec.load(args.base_model)
        if args.workers:
            model.workers = args.workers
        base_vocab = len(model.wv)
        model.build_vocab(docs_a, update=True)
        # same gensim 4 doc-vector fix as embed_pairwise.py
        resized = model.dv.vectors.shape[0] != len(model.dv)
        if resized:
            model.dv.vectors = model.dv.vectors[:0]
            model.dv.resize_vectors(seed=model.seed)
        model.train(docs_a, total_examples=len(docs_a), epochs=args.finetune_epochs)
        t_ft = time.time() - t0
        cache = {}
        n_new = 0
        for v, ids, docs in ((a, ids_a, docs_a), (b, ids_b, docs_b)):
            vecs, k = infer_unique(model, docs, args.infer_epochs, args.seed, cache)
            n_new += k
            write(out / v, ids, vecs)
        write_manifest(out / "manifest.csv", {
            "strategy": "train_only", "project": args.project, "version_a": a, "version_b": b,
            "n_a": len(ids_a), "n_b": len(ids_b), "n_inferred": n_new,
            "base_model": Path(args.base_model).name, "vector_size": model.vector_size,
            "base_vocab": base_vocab, "vocab_after_finetune": len(model.wv),
            "finetune_epochs": args.finetune_epochs, "infer_epochs": args.infer_epochs,
            "seed": args.seed, "workers": model.workers, "dv_resized": resized,
            "seconds_finetune": round(t_ft, 1), "seconds_total": round(time.time() - t0, 1)})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", required=True, choices=["base", "train_only"])
    ap.add_argument("--base-model", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--project", default="django", choices=sorted(VERSIONS))
    ap.add_argument("--versions", nargs="*", help="base: versions to embed (default all)")
    ap.add_argument("--pairs", nargs="*", help="train_only: A:B pairs (default all consecutive)")
    ap.add_argument("--finetune-epochs", type=int, default=10)
    ap.add_argument("--infer-epochs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=0, help="0 = keep the base model's setting")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    (run_base if args.strategy == "base" else run_train_only)(args)


if __name__ == "__main__":
    main()
