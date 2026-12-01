# GraphCodeBERT vs CodeBERT method embeddings: analysis (Django)

Compares the GraphCodeBERT embeddings in `embeddings/` with the CodeBERT embeddings in [hria-sdp-methodlevel-codebert](https://github.com/anamariabriciu/hria-sdp-methodlevel-codebert) (`embeddings/truncated/`). Both use the same methods, labels and ids, checked identical for all 24 Django versions (1.0–5.2, 23 consecutive pairs).

Result tables are in [`analysis/`](analysis/).

## Setup

- **Flagged:** for each consecutive pair (train = version N, test = N+1), a test method is flagged when its nearest train method has cosine ≥ 0.99 (as in the Doc2Vec HRIA analysis).
- **Exact duplicate:** the test method's source text occurs unchanged in version N. This is the same definition as `across_versions_analysis.py` in hria-sdp-methodlevel-codebert; the counts match (e.g. 1,718 for 1.0→1.1, 3,503 for 1.11→2.0).
- **Same identifiers:** the method's sequence of identifiers/keywords occurs in version N (ignores whitespace, punctuation, quotes, comments).
- **Precision:** share of flagged methods that are exact duplicates. Both models find 100% of exact duplicates in every pair.
- **Label conflict:** flagged test method and its matched train method have different labels.

## 1. GraphCodeBERT on its own

| | Django (24 versions) |
|---|---|
| Methods per version | 2,404–9,266 |
| Truncated at 509 code tokens | 1.5–2.0% |
| Truncated, buggy vs clean | 4.9–14.8% vs 0.8–1.9% |
| No data flow | 4.7–6.2% |

Long methods are more often buggy, so truncation hits buggy methods more.

## 2. Against CodeBERT

**Truncation.** CodeBERT: 8.4–11.1% of methods over 512 tokens; GraphCodeBERT: 1.5–2.0% (comments/docstrings are stripped in its preprocessing).

**Embedding space** (random method pairs, Django 1.0 and 4.2):

| | CodeBERT | GraphCodeBERT |
|---|---|---|
| Mean cosine | 0.95 | 0.85–0.86 |
| 99th percentile | 0.988–0.989 | 0.947–0.949 |

For CodeBERT, 1% of random pairs already reach 0.988, so 0.99 is barely stricter than chance.

**Cross-version near-duplicates at 0.99** (median over pairs, min–max):

| | CodeBERT | GraphCodeBERT |
|---|---|---|
| Exact duplicates in test version | 77.6% (43–93) | same |
| Test methods flagged | 98.3% (90–100) | 91.0% (62–97) |
| Precision vs exact duplicates | 79.3% (44–94) | 88.3% (48–96) |
| Buggy test methods flagged | 98.4% (91–100) | 86.7% (53–95) |
| Label conflicts among flagged | 3.2% (1–11) | 2.1% (1–5) |

**Other thresholds** (median flagged / precision):

| Threshold | CodeBERT | GraphCodeBERT |
|---|---|---|
| 0.95 | 100% / 78% | 99% / 80% |
| 0.98 | 100% / 78% | 95% / 86% |
| 0.99 | 98% / 79% | 91% / 88% |
| 0.995 | 92% / 88% | 89% / 90% |
| 0.999 | 84% / 93% | 85% / 95% |

CodeBERT needs ≈0.999 to be as selective as GraphCodeBERT at 0.99–0.995.

## 3. Further Django observations

1. **Carry-over grows over time.** Exact duplicates rise from ~60% (1.0→1.1) to 93% (5.1→5.2), while the buggy share falls from 14.2% to 0.6%. Later pairs are almost entirely unchanged, mostly clean code.
2. **Buggy methods change more, but CodeBERT still flags them.** Median 58% of buggy test methods are exact duplicates vs 80% of clean ones. CodeBERT flags 98% of buggy methods anyway; GraphCodeBERT 87%.
3. **The three low pairs have different causes.**
   - 4.0→4.1: only 43% exact duplicates, but 90% have the same identifiers. The change is formatting only, consistent with Django adopting `black` in 4.1. Here 84% (CodeBERT) and 89% (GraphCodeBERT) of flagged non-exact methods are formatting-only changes, so both models are right and the exact-match ground truth is too strict.
   - 1.4→1.5 and 1.11→2.0: identifiers also change (46% and 48%), so these are real code changes (consistent with the Python 3 port in 1.5 and dropping Python 2 in 2.0). Flags beyond exact duplicates are genuine near-duplicates or false positives, not formatting.
   - 1.6→1.7 and 1.9→1.10 show a smaller formatting effect (+8 and +3 points).
4. **Some label conflicts are unavoidable.** Identical code with a different label (clean→buggy / buggy→clean transitions in hria-sdp-methodlevel-codebert's label-transition analysis, e.g. 26 in 1.0→1.1) gets identical embeddings in every model. The extra conflicts from CodeBERT come from non-identical methods it treats as duplicates.

## 4. Within-version duplicates

Same check inside each version: a method is flagged when its nearest *other* method in the same version has cosine ≥ threshold. Ground truth: another method in the same version with identical source (matches the within-version counts in hria-sdp-methodlevel-codebert, e.g. 35 repeated codes in 1.0, 193 in 5.2). Table: [`analysis/within_version_duplicates.csv`](analysis/within_version_duplicates.csv).

| (median over 24 versions) | CodeBERT | GraphCodeBERT |
|---|---|---|
| Exact duplicates in version | 4.2% (3.4–4.8) | same |
| Flagged at 0.99 | 88.6% | 20.4% |
| Precision at 0.99 | 4.6% | 20.3% |
| Flagged at 0.999 | 10.2% | 6.0% |
| Precision at 0.999 | 40.1% | 68.2% |
| Label conflicts among flagged (0.99 / 0.999) | 11.5% / 2.2% | 4.7% / 1.5% |

- Exact duplicates within a version are rare (≈4%), and only 0–6 duplicated codes per version have conflicting labels.
- Both models find all of them (recall 100%), but at 0.99 CodeBERT flags almost every method, so the 0.99 threshold is meaningless for CodeBERT within a version. At 0.999, most of CodeBERT's flags are still not exact duplicates (precision 40%), while for GraphCodeBERT most are (68%).

## Takeaways

1. Most of each Django test version is carried over unchanged (median 78%), and both models find all of it, so the leakage does not depend on the embedding.
2. At 0.99, CodeBERT flags almost everything; GraphCodeBERT is more precise. Thresholds should be set per model (e.g. from the random-pair distribution).
3. The exact-match ground truth underestimates duplicates when releases are reformatted (4.0→4.1). An identifier-level match is a better lower bound.
4. Truncation is smaller for GraphCodeBERT but still skewed towards buggy methods.
5. Within a version, exact duplicates are only ≈4%; embedding thresholds hugely over-count them (CodeBERT 89% at 0.99).

## Limitations

- Only consecutive pairs; no defect-prediction results yet.
- Attributing the low pairs to `black` / Python 3 changes is based on the identifier check and the release history, not on a manual diff review.
