# Method embeddings on Django: CodeBERT vs GraphCodeBERT vs Doc2Vec

Compares method embeddings on the same 24 Django versions (1.0–5.2, 23 consecutive pairs), same methods, labels and ids:

- **CodeBERT** ([hria-sdp-methodlevel-codebert](https://github.com/anamariabriciu/hria-sdp-methodlevel-codebert), `embeddings/truncated/`)
- **GraphCodeBERT** (`graphcodebert/embeddings/`)
- **Doc2Vec** in three variants ([`doc2vec/README.md`](../doc2vec/README.md)):
  - fine-tuned on train + test, i.e. pairwise (`doc2vec/embeddings_finetuned_train_test/`): the default "Doc2Vec" in sections 1–8;
  - fine-tuned on train only (`doc2vec/embeddings_finetuned_train/`);
  - no fine-tuning, base model only (`doc2vec/embeddings_no_finetuning/`).

The two extra variants are compared in section 9.

Everything here is produced by [`compare_embeddings.py`](compare_embeddings.py); tables are in [`results/`](results/). This supersedes `graphcodebert/analysis.md` (same numbers for CodeBERT/GraphCodeBERT, plus Doc2Vec).

## Definitions

- **Exact duplicate:** test method (version N+1) whose source text occurs unchanged in version N. Same as `across_versions_analysis.py` in hria-sdp-methodlevel-codebert.
- **Same identifiers:** the method's identifier/keyword sequence occurs in version N (ignores formatting, quotes, comments).
- **Flagged:** nearest train method has cosine ≥ threshold. **Precision** = share of flagged that are exact duplicates. **Recall** of exact duplicates is 100% for all models.
- **Calibrated threshold:** per model and pair, the 99.9th percentile of cosine between random test × train methods, i.e. the same 0.1% false-alarm rate on unrelated methods for every model.

## 1. Embedding spaces

| Random method pairs (median over versions) | CodeBERT | GraphCodeBERT | Doc2Vec |
|---|---|---|---|
| Mean cosine | 0.95 | 0.86 | 0.25 |
| 99th percentile | 0.989 | 0.949 | 0.69 |
| 99.9th percentile (calibrated threshold) | 0.993 | 0.967 | 0.82 |

The same cosine value means very different things per model. 0.99 is near chance for CodeBERT and very strict for Doc2Vec.

## 2. Cross-version near-duplicates at 0.99

Median over 23 pairs (min–max). Exact duplicates: 77.6% (43–93) of test methods; same identifiers: 84.6%.

| | CodeBERT | GraphCodeBERT | Doc2Vec |
|---|---|---|---|
| Test methods flagged | 98.3% (90–100) | 91.0% (62–97) | 85.1% (49–94) |
| Precision | 79.3% (44–94) | 88.3% (48–96) | 98.6% (48–100) |
| Buggy test methods flagged | 98.4% | 86.7% | 66.8% |
| Label conflicts among flagged | 3.2% | 2.1% | 0.9% |

Buggy methods that are exact duplicates: 58.4%.

**Doc2Vec at 0.99 is an identifier-level duplicate detector.** Its tokenizer keeps only identifiers, and inference is seeded by the tokens, so methods with the same identifiers get identical vectors. Its flagged share is within 0.2–2.6 points of the "same identifiers" share in every pair. That is why it flags 90% in 4.0→4.1 (the reformatting release) where only 43% are exact duplicates; its low precision there (48%) is formatting, not error.

## 3. Thresholds

Median flagged / precision:

| Threshold | CodeBERT | GraphCodeBERT | Doc2Vec |
|---|---|---|---|
| 0.95 | 100% / 78% | 99% / 80% | 89% / 93% |
| 0.99 | 98% / 79% | 91% / 88% | 85% / 99% |
| 0.999 | 84% / 93% | 85% / 95% | 85% / 99% |
| Calibrated (0.993 / 0.967 / 0.82) | 95% / 83% | 97% / 83% | 93% / 87% |

**At the calibrated threshold the three models behave alike:** 93–97% flagged, 83–87% precision, and flag sets overlap with Jaccard 0.94–0.97. The big differences at 0.99 come from the threshold, not from what the models detect.

## 4. Do the models agree?

Median over pairs:

| | Jaccard of flagged sets, 0.99 | Jaccard, calibrated | Top-10 neighbour overlap | Top-10 overlap, changed methods only |
|---|---|---|---|---|
| CodeBERT – GraphCodeBERT | 0.93 | 0.97 | 0.32 | 0.25 |
| CodeBERT – Doc2Vec | 0.86 | 0.94 | 0.18 | 0.12 |
| GraphCodeBERT – Doc2Vec | 0.90 | 0.95 | 0.21 | 0.16 |

The models agree on *which* methods are near-duplicates (mostly unchanged code), but not on what is *similar* beyond that. For changed methods, only 12–25% of the 10 nearest neighbours are shared. The two transformers are closest to each other; Doc2Vec is the most different.

## 5. Within-version duplicates

Exact duplicates inside a version: 4.2% (3.4–4.8) of methods. Median over 24 versions, flagged / precision:

| Threshold | CodeBERT | GraphCodeBERT | Doc2Vec |
|---|---|---|---|
| 0.99 | 89% / 5% | 20% / 20% | 4.4% / 92% |
| 0.999 | 10% / 40% | 6% / 68% | 4.4% / 93% |

## 6. Input coverage (CodeBERT vs GraphCodeBERT)

- Methods truncated: CodeBERT 8.4–11.1% (> 512 tokens), GraphCodeBERT 1.5–2.0% (comments/docstrings stripped). Doc2Vec has no length limit.
- GraphCodeBERT truncation hits buggy methods more (4.9–14.8% vs 0.8–1.9% of clean); 4.7–6.2% of methods have no data flow.

## 7. Django-specific observations

- Unchanged methods rise from ~60% (1.0→1.1) to 93% (5.1→5.2) while the buggy share falls from 14.2% to 0.6%.
- 4.0→4.1 is a formatting release (43% exact, 90% same identifiers; consistent with Django adopting `black`). 1.4→1.5 and 1.11→2.0 are real code changes (identifiers also change; consistent with the Python 3 port and dropping Python 2).
- Identical code with different labels (clean→buggy / buggy→clean transitions in hria-sdp-methodlevel-codebert's label-transition analysis) gets identical vectors in every model: unavoidable label noise.

## 8. Doc2Vec on its own

Tables from [`doc2vec_analysis.py`](doc2vec_analysis.py): `results/d2v_*.csv`.

**Input coverage is good.** Methods have a median of 25–29 tokens; none are empty and < 0.5% have ≤ 3 tokens. The base model (100 Python repos, no Django) knows 90–91% of Django token occurrences; after fine-tuning on the pair, 98.8–99.5%. Every method has known tokens. (The number of words added by fine-tuning matches the model's own vocabulary count, e.g. 2,075 for 1.0→1.1 and 6,766 for 5.1→5.2.)

**What Doc2Vec cannot see.** The tokenizer keeps only identifiers (lowercased, length > 1), so changes to formatting, operators, numbers, punctuation, letter case or 1-character names give the same input, hence an identical vector (cosine 1.0, checked).

| Changed test methods with unchanged tokens (23 pairs) | All | Buggy |
|---|---|---|
| Changed methods | 38,745 | 5,787 |
| … with the same tokens as a train method | 6,035 (16%) | 447 (8%) |
| … of which formatting-only | 4,290 | – |
| … of which other changes (operators, literals, case, …) | 1,745 | 185 |
| … with a different label than the matching train method | 97 | – |

Without 4.0→4.1 (the formatting release) it is 2,002 of 33,831 changed methods (6%), median 3.5% per pair. So the blind spot is mostly formatting, which is harmless or even desirable for leakage; real code changes hidden from Doc2Vec are rare (1,745 methods, 185 buggy, over all pairs).

**Within a version**, different code with identical tokens occurs for 0.4–1.1% of methods, with at most 2 groups per version having conflicting labels.

**Pair stability.** Each version (except 1.0 and 5.2) is embedded by two models: as test in pair (v−1, v) and as train in (v, v+1). Their top-10 within-version neighbours overlap 0.58 on average (0.51–0.61). The pair-specific fine-tuning changes the neighbourhoods noticeably, but much less than switching model family (0.12–0.32, section 4). Vectors are only comparable within one pair.

## 9. Doc2Vec: what the model is fine-tuned on

Same analyses for the three Doc2Vec variants (column keys in `results/`: `d2v` = train + test, `d2v_train` = train only, `d2v_base` = no fine-tuning). Medians over 23 pairs (cross-version) or 24 versions (within-version):

| | Fine-tuned on train + test | Fine-tuned on train only | No fine-tuning |
|---|---|---|---|
| Random-pair mean cosine | 0.25 | 0.22 | 0.24 |
| Calibrated threshold (random p99.9) | 0.83 | 0.83 | 0.82 |
| Test methods flagged at 0.99 | 85.1% (49–94) | 85.4% (49–94) | 87.1% (52–94) |
| Precision at 0.99 | 98.6% | 98.4% | 96.0% |
| Buggy test methods flagged at 0.99 | 66.8% | 67.1% | 71.6% |
| Label conflicts among flagged | 0.9% | 1.0% | 1.3% |
| Within version, 0.99: flagged / precision | 4.4% / 92% | 4.6% / 91% | 6.3% / 66% |
| Test-version tokens known to the model | 98.8–99.5% | 96–98% | 90–91% |

Agreement between the variants (`results/agreement.csv`): train + test vs train only: Jaccard of flagged sets 1.00, top-10 neighbour overlap 0.56 (0.50 for changed methods). Either of them vs no fine-tuning: Jaccard 0.98, neighbour overlap 0.28–0.31.

- **Fine-tuning on the test version as well barely matters.** Train-only and train + test flag the same methods and behave the same on every measure. The test version leaking into the model is not what drives the duplicate numbers.
- **No fine-tuning is noisier.** About 9% of Django's token occurrences are unknown to the base model and ignored, so methods that differ only in Django-specific names get very similar vectors. That is visible within a version (precision 66% vs 92%) and as slightly more cross-version flags.
- **Neighbours change more than flags.** The two fine-tuned variants share half their nearest neighbours, but the base model is about as far from them (top-10 overlap 0.28–0.31) as it is from GraphCodeBERT (0.31); the fine-tuned variants are further from CodeBERT and GraphCodeBERT (0.18–0.22).

## Takeaways

1. Cross-version leakage is large (median 78% unchanged methods) and every model finds all of it.
2. A fixed cosine threshold is not comparable across models. Use a calibrated threshold (e.g. random-pair 99.9th percentile) or, better, define duplicates on the code itself.
3. Calibrated, the three models flag nearly the same methods. Their differences show up only in how they rank *changed* methods, which is what defect prediction on new code depends on.
4. Doc2Vec (pairwise, content-seeded) treats formatting-only changes as duplicates by design; CodeBERT/GraphCodeBERT see them as near-duplicates. Its only real blind spot, non-identifier code changes, affects few methods (≈ 1,700 over 23 pairs, 185 buggy).
5. For Doc2Vec, fine-tuning on train only gives the same duplicate behaviour as fine-tuning on train + test; skipping fine-tuning makes vectors noisier.

## Reproduce

```
python embedding_analysis/compare_embeddings.py \
    --codebert-repo <path to hria-sdp-methodlevel-codebert> \
    --playground <path to graphs-playground> \
    --out embedding_analysis/results
```
Install [`requirements.txt`](requirements.txt) (numpy, pandas; gensim for `doc2vec_analysis.py`). About 10 minutes on CPU. Random samples use seed 0.

Doc2Vec-only tables (gensim is needed for the vocabulary columns; about 3 minutes):
```
python embedding_analysis/doc2vec_analysis.py \
    --codebert-repo <path to hria-sdp-methodlevel-codebert> \
    --playground <path to graphs-playground> \
    --base-model doc2vec/base_model/base-model-python-100repos/base_model_python_100repos.d2v \
    --out embedding_analysis/results
```
