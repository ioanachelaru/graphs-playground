# Doc2Vec method embeddings (Django, pairwise)

Method-level port of the `pairwise` strategy from doc2vec-experiments, produced by [`embed_pairwise.py`](embed_pairwise.py).

- **Data:** CSVs (`data/django/django-<version>_with_ids.csv`, hria-sdp-methodlevel-codebert); all rows kept, same ids and order as CodeBERT/GraphCodeBERT.
- **Base model:** `base_model_python_100repos.d2v` (doc2vec-experiments CI run [46468514713](https://github.com/ioanachelaru/doc2vec-experiments/actions/runs/46468514713); 200 dims, 100 Python repos, no Django). Not committed (`doc2vec/base_model/` is gitignored).
- **Per consecutive pair (A, B):** load a fresh base model, extend the vocabulary with the methods of A and B, fine-tune 10 epochs, then `infer_vector(epochs=200)` for every method. The inference seed is derived from the method's tokens, so identical methods get identical vectors.
- **Tokenizer:** [`tokenizer.py`](tokenizer.py), same as doc2vec-experiments `utils.tokenize_code` (identifiers, lowercased, length > 1); shared with `embedding_analysis/doc2vec_analysis.py`.
- **Versions:** taken from `src/codegraphs/projects.py`.
- **gensim 4 fix:** `build_vocab(update=True)` keeps the old doc-vector array; the script resizes it (`dv_resized` in the manifest).

## Output

`embeddings/django/<A>_<B>/<version>/embeddings.npy` (float32, n × 200) and `ids.txt` (one `instance_id` per line, same row order), plus `<A>_<B>/manifest.csv` (settings and timings). The script writes `ids.json`/`manifest.json`; the committed copies were converted to `.txt`/`.csv`. Each version appears in two pairs (as test in one, as train in the next) with different vectors, because each pair has its own fine-tuned model.

23 pairs (1.0→1.1 … 5.1→5.2), 327,818 vectors. Checked: ids match the CSVs, no NaNs, identical methods within a pair have identical vectors. About 25–30 min per large pair on CPU.

Install [`requirements.txt`](requirements.txt), then run: `python doc2vec/embed_pairwise.py --base-model <path to .d2v> --data-dir <codebert repo>/data --out-dir <out>` (see `--help`).
