# Doc2Vec method embeddings (Django)

Three Doc2Vec strategies, all starting from the same base model and using the same tokenizer and inference settings. They differ only in what the model is fine-tuned on:

| Folder | Fine-tuned on | Script | Vectors |
|---|---|---|---|
| [`embeddings_finetuned_train_test/`](embeddings_finetuned_train_test/) | both versions of each pair (train A + test B); the `pairwise` strategy of doc2vec-experiments | [`embed_pairwise.py`](embed_pairwise.py) | per pair: `django/<A>_<B>/<version>/` |
| [`embeddings_finetuned_train/`](embeddings_finetuned_train/) | the train version A only; the test version is never seen in training | [`embed_variants.py`](embed_variants.py) `--strategy train_only` | per pair: `django/<A>_<B>/<version>/` |
| [`embeddings_no_finetuning/`](embeddings_no_finetuning/) | nothing (base model as is) | [`embed_variants.py`](embed_variants.py) `--strategy base` | per version: `django/<version>/` |

## Common settings

- **Data:** CSVs (`data/django/django-<version>_with_ids.csv`, hria-sdp-methodlevel-codebert); all rows kept, same ids and order as CodeBERT/GraphCodeBERT.
- **Base model:** `base_model_python_100repos.d2v` (doc2vec-experiments CI run [46468514713](https://github.com/ioanachelaru/doc2vec-experiments/actions/runs/46468514713); 200 dims, 100 Python repos, no Django). Not committed (`doc2vec/base_model/` is gitignored).
- **Fine-tuning** (first two strategies): fresh base model per pair, vocabulary extended with the training methods, 10 epochs.
- **Inference:** `infer_vector(epochs=200)` for every method. The seed is derived from the method's tokens, so identical methods get identical vectors within one model.
- **Tokenizer:** [`tokenizer.py`](tokenizer.py), same as doc2vec-experiments `utils.tokenize_code` (identifiers, lowercased, length > 1); shared with `embedding_analysis/doc2vec_analysis.py`.
- **Versions:** taken from `src/codegraphs/projects.py`.
- **gensim 4 fix:** `build_vocab(update=True)` keeps the old doc-vector array; the scripts resize it (`dv_resized` in the manifest).

## Output

Each version folder has `embeddings.npy` (float32, n × 200) and `ids.txt` (one `instance_id` per line, same row order); each pair (or version, for no fine-tuning) has a `manifest.csv` with settings and timings. `embed_pairwise.py` writes `ids.json`/`manifest.json`; the committed copies were converted to `.txt`/`.csv`.

In the two fine-tuned strategies each version appears in two pairs (as test in one, as train in the next) with different vectors, because each pair has its own model. Vectors are comparable only within one pair. Without fine-tuning there is one vector per method and all versions share one space.

All three: 23 pairs (1.0→1.1 … 5.1→5.2) or 24 versions. Checked: ids match the CSVs, no NaNs, identical methods get identical vectors.

## Run

Install [`requirements.txt`](requirements.txt), then:

```
python doc2vec/embed_pairwise.py --base-model <.d2v> --data-dir <codebert repo>/data
python doc2vec/embed_variants.py --strategy train_only --base-model <.d2v> --data-dir <codebert repo>/data --out-dir doc2vec/embeddings_finetuned_train
python doc2vec/embed_variants.py --strategy base --base-model <.d2v> --data-dir <codebert repo>/data --out-dir doc2vec/embeddings_no_finetuning
```

`embed_variants.py` infers each distinct token sequence once and reuses it (identical results, much faster). On a 14-core CPU, fine-tuning on train + test took about 25–30 min per large pair; the other two strategies took about 2 h in total (two processes in parallel).

Results: [`embedding_analysis/analysis.md`](../embedding_analysis/analysis.md).
