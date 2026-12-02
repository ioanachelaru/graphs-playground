# Method representations on Django: CodeBERT vs GraphCodeBERT vs Doc2Vec vs Joern graph features

Compares method embeddings on the same 24 Django versions (1.0–5.2, 23 consecutive pairs), same methods, labels and ids:

- **CodeBERT** ([hria-sdp-methodlevel-codebert](https://github.com/anamariabriciu/hria-sdp-methodlevel-codebert), `embeddings/truncated/`)
- **GraphCodeBERT** (`graphcodebert/embeddings/`)
- **Doc2Vec** in three variants ([`doc2vec/README.md`](../doc2vec/README.md)):
  - **fine-tuned on train + test**, i.e. pairwise (`doc2vec/embeddings_finetuned_train_test/`);
  - **fine-tuned on train** only (`doc2vec/embeddings_finetuned_train/`);
  - **no fine-tuning**, base model only (`doc2vec/embeddings_no_finetuning/`).

- **Joern graph features**: 94 counts per method from its CFG, data-flow, AST and control-dependence graphs (`output/django-<v>/features.npy`, built by `src/codegraphs/features.py` and joined to the labelled methods by [`graph_join.py`](graph_join.py); 0.65% of methods have no Joern function and get an all-zero vector).

All tables show the six representations; section 9 sums up the Doc2Vec variants, section 10 the graph features.

Everything here is produced by [`compare_embeddings.py`](compare_embeddings.py); tables are in [`results/`](results/). This supersedes `graphcodebert/analysis.md` (same numbers for CodeBERT/GraphCodeBERT, plus Doc2Vec).

## Definitions

- **Exact duplicate:** test method (version N+1) whose source text occurs unchanged in version N. Same as `across_versions_analysis.py` in hria-sdp-methodlevel-codebert.
- **Same identifiers:** the method's identifier/keyword sequence occurs in version N (ignores formatting, quotes, comments).
- **Flagged:** nearest train method has cosine ≥ threshold. **Precision** = share of flagged that are exact duplicates. **Recall** of exact duplicates is 100% for all embeddings (99.4% for the graph features, because unmatched methods have no vector).
- **Calibrated threshold:** per model and pair, the 99.9th percentile of cosine between random test × train methods, i.e. the same 0.1% false-alarm rate on unrelated methods for every model.

## 1. Embedding spaces

| Random method pairs (median over versions) | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| Mean cosine | 0.95 | 0.86 | 0.25 | 0.22 | 0.24 | 0.92 |
| 99th percentile | 0.989 | 0.949 | 0.69 | 0.67 | 0.62 | 0.989 |
| 99.9th percentile | 0.993 | 0.967 | 0.82 | 0.81 | 0.80 | 0.997 |

The same cosine value means very different things per model. 0.99 is near chance for CodeBERT and the graph features and very strict for every Doc2Vec variant.

## 2. Cross-version near-duplicates at 0.99

Median over 23 pairs (min–max). Exact duplicates: 77.6% (43–93) of test methods; same identifiers: 84.6%.

| | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| Test methods flagged | 98.3% (90–100) | 91.0% (62–97) | 85.1% (49–94) | 85.4% (49–94) | 87.1% (52–94) | 98.5% (93–99) |
| Precision | 79.3% (44–94) | 88.3% (48–96) | 98.6% (48–100) | 98.4% (48–100) | 96.0% (47–99) | 78.5% (43–93) |
| Recall of exact duplicates | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 99.4% |
| Buggy test methods flagged | 98.4% | 86.7% | 66.8% | 67.1% | 71.6% | 97.7% |
| Label conflicts among flagged | 3.2% | 2.1% | 0.9% | 1.0% | 1.3% | 3.6% |

Buggy methods that are exact duplicates: 58.4%.

**Doc2Vec at 0.99 is an identifier-level duplicate detector.** Its tokenizer keeps only identifiers, and inference is seeded by the tokens, so methods with the same identifiers get identical vectors. Its flagged share is within 0.2–2.6 (fine-tuned train + test), 0.2–2.9 (fine-tuned train) and 1.0–8.8 points (no fine-tuning) of the "same identifiers" share in every pair. That is why it flags ≈ 90% in 4.0→4.1 (the reformatting release) where only 43% are exact duplicates; its low precision there (≈ 48%) is formatting, not error. Without fine-tuning it flags somewhat more, because unknown Django-specific names are ignored (section 8).

## 3. Thresholds

Median flagged / precision:

| Threshold | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| 0.95 | 100% / 78% | 99% / 80% | 89% / 93% | 89% / 94% | 91% / 91% | 99% / 78% |
| 0.99 | 98% / 79% | 91% / 88% | 85% / 99% | 85% / 98% | 87% / 96% | 98% / 78% |
| 0.999 | 84% / 93% | 85% / 95% | 85% / 99% | 85% / 99% | 85% / 99% | 90% / 89% |
| Calibrated | 95% / 83% (at 0.993) | 97% / 83% (at 0.967) | 93% / 87% (at 0.827) | 93% / 90% (at 0.829) | 95% / 87% (at 0.819) | 93% / 89% (at 0.997) |

**At the calibrated threshold all six representations behave alike:** 93–97% flagged, 83–90% precision, and flag sets overlap with Jaccard 0.92–0.99 (section 4). The big differences at 0.99 come from the threshold, not from what the models detect.

## 4. Do the models agree?

Median over pairs:

| | Jaccard of flagged sets, 0.99 | Jaccard, calibrated | Top-10 neighbour overlap | Top-10 overlap, changed methods only |
|---|---|---|---|---|
| CodeBERT – GraphCodeBERT | 0.93 | 0.97 | 0.32 | 0.25 |
| CodeBERT – D2V train + test | 0.86 | 0.94 | 0.18 | 0.12 |
| CodeBERT – D2V train | 0.86 | 0.94 | 0.19 | 0.12 |
| CodeBERT – D2V no fine-tuning | 0.88 | 0.96 | 0.23 | 0.16 |
| CodeBERT – Graph features | 0.97 | 0.92 | 0.22 | 0.14 |
| GraphCodeBERT – D2V train + test | 0.90 | 0.95 | 0.21 | 0.16 |
| GraphCodeBERT – D2V train | 0.90 | 0.95 | 0.22 | 0.17 |
| GraphCodeBERT – D2V no fine-tuning | 0.91 | 0.96 | 0.31 | 0.27 |
| GraphCodeBERT – Graph features | 0.91 | 0.94 | 0.22 | 0.16 |
| D2V train + test – D2V train | 1.00 | 0.99 | 0.56 | 0.50 |
| D2V train + test – D2V no fine-tuning | 0.98 | 0.97 | 0.28 | 0.24 |
| D2V train + test – Graph features | 0.85 | 0.95 | 0.16 | 0.10 |
| D2V train – D2V no fine-tuning | 0.98 | 0.97 | 0.31 | 0.27 |
| D2V train – Graph features | 0.85 | 0.95 | 0.16 | 0.11 |
| D2V no fine-tuning – Graph features | 0.87 | 0.94 | 0.18 | 0.12 |

The models agree on *which* methods are near-duplicates (mostly unchanged code), but not on what is *similar* beyond that. For changed methods, only 12–27% of the 10 nearest neighbours are shared across model families. CodeBERT and GraphCodeBERT are closest to each other; the two fine-tuned Doc2Vec variants share half their neighbours; Doc2Vec without fine-tuning is about as close to GraphCodeBERT (0.31) as to the fine-tuned Doc2Vec variants (0.28–0.31). The graph features share the fewest neighbours with anything (0.10–0.16 for changed methods).

## 5. Within-version duplicates

Exact duplicates inside a version: 4.2% (3.4–4.8) of methods. Median over 24 versions, flagged / precision:

| Threshold | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| 0.99 | 88.6% / 5% | 20.4% / 20% | 4.4% / 92% | 4.6% / 91% | 6.3% / 66% | 89.4% / 5% |
| 0.999 | 10.2% / 40% | 6.0% / 68% | 4.4% / 93% | 4.4% / 93% | 4.4% / 93% | 38.0% / 11% |

## 6. Input coverage (CodeBERT vs GraphCodeBERT)

- Methods truncated: CodeBERT 8.4–11.1% (> 512 tokens), GraphCodeBERT 1.5–2.0% (comments/docstrings stripped). Doc2Vec has no length limit.
- GraphCodeBERT truncation hits buggy methods more (4.9–14.8% vs 0.8–1.9% of clean); 4.7–6.2% of methods have no data flow.

## 7. Django-specific observations

- Unchanged methods rise from ~60% (1.0→1.1) to 93% (5.1→5.2) while the buggy share falls from 14.2% to 0.6%.
- 4.0→4.1 is a formatting release (43% exact, 90% same identifiers; consistent with Django adopting `black`). 1.4→1.5 and 1.11→2.0 are real code changes (identifiers also change; consistent with the Python 3 port and dropping Python 2).
- Identical code with different labels (clean→buggy / buggy→clean transitions in hria-sdp-methodlevel-codebert's label-transition analysis) gets identical vectors in every model: unavoidable label noise.

## 8. Doc2Vec on its own

Tables from [`doc2vec_analysis.py`](doc2vec_analysis.py): `results/d2v_*.csv`.

**Input coverage.** Methods have a median of 25–29 tokens; none are empty and < 0.5% have ≤ 3 tokens. Share of a version's token occurrences known to the model used for it: no fine-tuning 90–91%; fine-tuned on train (the previous version) 96–98%; fine-tuned on train + test 98.8–99.5%. Unknown tokens are ignored by inference. Every method has known tokens in all three. (The number of words added by fine-tuning matches the model's own vocabulary count, e.g. 2,075 for 1.0→1.1 and 6,766 for 5.1→5.2.)

**What Doc2Vec cannot see.** The tokenizer keeps only identifiers (lowercased, length > 1), so changes to formatting, operators, numbers, punctuation, letter case or 1-character names give the same input, hence an identical vector (cosine 1.0, checked for all three variants).

| Changed test methods with unchanged tokens (23 pairs) | All | Buggy |
|---|---|---|
| Changed methods | 38,745 | 5,787 |
| … with the same tokens as a train method | 6,035 (16%) | 447 (8%) |
| … of which formatting-only | 4,290 | – |
| … of which other changes (operators, literals, case, …) | 1,745 | 185 |
| … with a different label than the matching train method | 97 | – |

Without 4.0→4.1 (the formatting release) it is 2,002 of 33,831 changed methods (6%), median 3.5% per pair. So the blind spot is mostly formatting, which is harmless or even desirable for leakage; real code changes hidden from Doc2Vec are rare (1,745 methods, 185 buggy, over all pairs).

**Within a version**, different code with identical tokens occurs for 0.4–1.1% of methods, with at most 2 groups per version having conflicting labels.

**Pair stability** (fine-tuned variants). Each version (except 1.0 and 5.2) is embedded by two models: as test in pair (v−1, v) and as train in (v, v+1). Their top-10 within-version neighbours overlap 0.58 on average for both fine-tuned variants (train + test 0.51–0.61; train 0.43–0.63). The pair-specific fine-tuning changes the neighbourhoods noticeably, but less than switching model family (section 4). Their vectors are only comparable within one pair; without fine-tuning there is one model and one space for all versions.

## 9. Doc2Vec variants in short

- **Fine-tuning on the test version as well barely matters.** Fine-tuned on train and fine-tuned on train + test flag the same methods (Jaccard 1.00), with the same precision, buggy share and within-version behaviour. Leaking the test version into the model is not what drives the duplicate numbers.
- **No fine-tuning is noisier.** About 9% of Django's token occurrences are unknown to the base model and ignored, so methods that differ only in Django-specific names get very similar vectors: within-version precision 66% vs 91–92%, and slightly more cross-version flags.
- **Neighbours differ more than flags.** The fine-tuned variants share half their nearest neighbours; without fine-tuning, the neighbourhoods are as different from them as from GraphCodeBERT.

## 10. Joern graph features

- Counts of graph structure (sizes, depth, fan-out, node kinds, operators) are coarse: two different methods of similar shape get almost the same vector. Their cosines are concentrated like CodeBERT's (random-pair mean 0.92), and 0.99 flags 98.5% of test methods with 78.5% precision; within a version they flag 89% of methods at 0.99.
- Calibrated, they behave like the embeddings (93% flagged, 89% precision), but their nearest neighbours overlap least with every other representation: they capture structure, not vocabulary.
- For prediction see [`prediction/results.md`](../prediction/results.md).

## 11. CodeBERT truncation

From [`truncation_analysis.py`](truncation_analysis.py) (`results/truncation_*.csv`). It re-tokenises every method with the CodeBERT tokenizer and reproduces the per-version counts of hria-sdp-methodlevel-codebert exactly, after converting `\r\n` to `\n` (Windows checkouts of the CSVs contain `\r\n`; the embeddings were computed on `\n`).

- **Who is cut:** 10.2% of methods (8.4–11.1%) have more than 510 code tokens, 34% of buggy vs 8% of clean methods.
- **Duplicates created by truncation:** within a version almost none (9 groups over 24 versions). Across versions, 1,296 changed test methods over the 23 pairs (median 63 per pair; 453 buggy) differ from a training method only after token 510, so CodeBERT gets the same input and an identical vector (cosine ≥ 0.9999995). For CodeBERT these are leaked duplicates that text matching does not see; 453 is about 8% of all changed buggy methods.
- **Errors:** on changed test methods (no exact dup), truncated methods are misclassified about twice as often (CodeBERT 24% vs 11%). This also holds for Doc2Vec and the graph features, which do not truncate (20–22% vs 10–12%), so it is mostly a length effect: long methods are more often buggy, and long clean methods are the typical false alarms (truncated methods are 50–70% of false positives but 24% of changed methods). Truncated buggy methods are missed less often than others (17–38% of false negatives vs 49% of changed buggy methods).

## Takeaways

1. Cross-version leakage is large (median 78% unchanged methods) and every model finds all of it.
2. A fixed cosine threshold is not comparable across models. Use a calibrated threshold (e.g. random-pair 99.9th percentile) or, better, define duplicates on the code itself.
3. Calibrated, all six representations flag nearly the same methods. Their differences show up only in how they rank *changed* methods, which is what defect prediction on new code depends on.
4. Doc2Vec (content-seeded, all variants) treats formatting-only changes as duplicates by design; CodeBERT/GraphCodeBERT see them as near-duplicates. Its only real blind spot, non-identifier code changes, affects few methods (≈ 1,700 over 23 pairs, 185 buggy).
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
