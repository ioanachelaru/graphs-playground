# GraphCodeBERT vs CodeBERT method embeddings: analysis

This compares the GraphCodeBERT embeddings in `embeddings/` with the CodeBERT embeddings ([hria-sdp-methodlevel-codebert](https://github.com/anamariabriciu/hria-sdp-methodlevel-codebert)). Both use the same methods, labels and ids, checked identical for all 29 versions: Django 1.0–5.2 and ActiveMQ 5.0.0–5.8.0.

Result tables are in [`analysis/`](analysis/).

## Setup

- **Cross-version near-duplicates:** for each pair of consecutive versions (train = version N, test = N+1), a test method counts as *flagged* when its nearest train method has cosine similarity ≥ 0.99. This is the same threshold as the Doc2Vec HRIA analysis.
- **Ground truth:** a test method is an *exact duplicate* when its source text, with whitespace normalised, also occurs in version N.
- **Precision:** the share of flagged methods that are exact duplicates. Recall of exact duplicates is at least 99.7% in every pair for both models.
- **Label conflict:** the flagged test method and its matched train method have different labels (buggy vs clean).

## 1. GraphCodeBERT on its own

| | Django (24 versions) | ActiveMQ (5 versions) |
|---|---|---|
| Methods per version | 2,404–9,266 | 17,208–31,885 |
| Methods truncated at 509 code tokens | 1.5–2.0% | 1.1–1.8% |
| Truncated, buggy vs clean methods | 4.9–14.8% vs 0.8–1.9% | 5.4–11.2% vs 1.0–1.7% |
| Methods with no data flow | 4.7–6.2% | 28.4–31.7% |

- Long methods are much more often buggy, so truncation affects buggy methods disproportionately.
- About 30% of ActiveMQ methods have no data-flow edges, mostly short getters and setters. For these, GraphCodeBERT reduces to a plain token encoder.

## 2. Against CodeBERT

**Truncation.** The CodeBERT run has 8.4–11.1% (Django) and 5.0–6.8% (ActiveMQ) of methods over 512 tokens. GraphCodeBERT truncates 1.1–2.0%. The difference comes mainly from GraphCodeBERT's standard preprocessing, which strips comments and docstrings; data-flow nodes don't use code-token positions.

**Embedding space.** Average cosine between random method pairs:

| | CodeBERT | GraphCodeBERT |
|---|---|---|
| Mean | 0.94–0.95 | 0.83–0.86 |
| 99th percentile | 0.988–0.989 | 0.944–0.955 |

CodeBERT's vectors are packed into a narrow cone: 1% of *random* pairs already reach 0.988. A 0.99 threshold is therefore barely stricter than chance for CodeBERT, while it is selective for GraphCodeBERT.

**Cross-version near-duplicates** (medians across version pairs, with min–max in brackets):

| | Django: CodeBERT | Django: GraphCodeBERT | ActiveMQ: CodeBERT | ActiveMQ: GraphCodeBERT |
|---|---|---|---|---|
| Exact duplicates in test version | 78.7% (45–93) | same | 86.4% (64–89) | same |
| Test methods flagged | 98.3% (90–99.7) | 91.0% (62–97) | 95.9% (95–98) | 89.7% (74–93) |
| Precision vs exact duplicates | 80.3% (46–94) | 89.0% (50–96) | 89.2% (67–92) | 95.4% (87–98) |
| Buggy test methods flagged | 98.4% (91–100) | 86.7% (53–95) | 99.4% (89–100) | 81.2% (44–92) |
| Label conflicts among flagged | 3.2% (1.3–11.0) | 2.1% (1.0–4.6) | 1.8% (1.5–2.4) | 1.4% (1.3–2.0) |

The two models' sets of flagged methods overlap with a Jaccard index of 0.7–1.0 per pair.

## Takeaways

1. **Most of a test version is carried over from the previous one.** A median of 79% (Django) and 86% (ActiveMQ) of test methods are textually identical to a method in version N. Both models find all of these, so the cross-version leakage is real and doesn't depend on the embedding.
2. **CodeBERT over-flags at 0.99.** It marks 90–99.7% of test methods as near-duplicates, including about 98% of buggy ones. With GraphCodeBERT, more of what it flags is actually unchanged code: precision is higher in every pair, and it has fewer label conflicts. Leakage estimates at a fixed threshold therefore depend on the embedding. Thresholds should be set per model, e.g. relative to the random-pair distribution.
3. **The low-precision pairs are probably not embedding errors.** Precision is lowest for both models on Django 1.4→1.5, 1.11→2.0 and 4.0→4.1, where the exact-duplicate rate falls to about 45%. These are likely releases with project-wide reformatting or refactoring: the code changed textually but kept its structure. In those pairs the "exact duplicate" ground truth understates the true duplicates.
4. **Truncation is a smaller problem for GraphCodeBERT, but still skewed towards buggy methods** (up to 14.8% of buggy methods).

## Limitations

- Exact duplicates are a lower bound on true duplicates: renamed or reformatted methods are missed.
- Only one threshold (0.99) and only consecutive pairs were tested.
- No defect-prediction results are included yet.
- The cause of the low exact-duplicate rate in the three Django pairs above wasn't verified.
