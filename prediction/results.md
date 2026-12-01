# Cross-version defect prediction with and without duplicates (Django)

RandomForest (500 trees, balanced class weights, 3 seeds) trained on all methods of version N, tested on N+1, for each of the 23 consecutive Django pairs and each embedding: CodeBERT, GraphCodeBERT and the three Doc2Vec variants ([`doc2vec/README.md`](../doc2vec/README.md)). Script: [`predict_dedup.py`](predict_dedup.py); tables: [`summarise_results.py`](summarise_results.py) → [`results/`](results/).

Test sets:
- **all:** every method of N+1.
- **no exact dup:** without methods whose source is unchanged from N.
- **no same-tokens dup:** also without methods whose identifiers are unchanged (formatting-only changes).

Every pair keeps ≥ 24 buggy methods after deduplication, so all 23 pairs are used. Seed-to-seed MCC differences are small (median SD 0.004).

## Results

Median over 23 pairs ([`results/paired_drops.csv`](results/paired_drops.csv)):

| | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning |
|---|---|---|---|---|---|
| AUC, all | 0.949 | 0.960 | 0.955 | 0.950 | 0.957 |
| AUC, no exact dup | 0.827 | 0.845 | 0.827 | 0.827 | 0.841 |
| AUC, no same-tokens dup | 0.819 | 0.836 | 0.807 | 0.808 | 0.821 |
| MCC, all | 0.732 | 0.749 | 0.756 | 0.758 | 0.755 |
| MCC, no exact dup | 0.435 | 0.494 | 0.399 | 0.378 | 0.437 |
| MCC, no same-tokens dup | 0.427 | 0.467 | 0.383 | 0.366 | 0.401 |
| AUPRC, all | 0.779 | 0.807 | 0.806 | 0.806 | 0.807 |
| AUPRC, no exact dup | 0.542 | 0.592 | 0.575 | 0.560 | 0.562 |

## Takeaways

1. **Duplicates inflate every model a lot.** Removing unchanged methods lowers AUC by 0.10–0.13, MCC by 0.24–0.33 and AUPRC by 0.22–0.27 (median paired change). Most of the score on the full test set comes from methods the model has already seen with the same label.
2. **Leakage hides the ranking.** On the full test set all five are within 0.01 AUC and the Doc2Vec variants have the best MCC. Without duplicates GraphCodeBERT is best (AUC 0.845, MCC 0.49; best AUC in 12 of 23 pairs), followed by Doc2Vec without fine-tuning (AUC 0.841, MCC 0.44; best in 7). The fine-tuned Doc2Vec variants drop the most (MCC 0.38–0.40).
3. **Fine-tuning Doc2Vec on Django does not help prediction on new code.** No fine-tuning beats both fine-tuned variants once duplicates are removed. Fine-tuning on train + test is slightly better than on train only (MCC 0.40 vs 0.38), so seeing the test version in training gives only a small advantage.
4. **Formatting-only duplicates are leakage too.** In 4.0→4.1 (the reformatting release), removing only exact duplicates leaves AUC at 0.90–0.96; removing same-identifier methods as well drops it to 0.75–0.80. Exact text matching is not enough to deduplicate.
5. **Recent pairs suffer most.** In 5.1→5.2, AUC falls from ≈ 0.95–0.98 to 0.67–0.77 and MCC to ≈ 0.05–0.12, with only 24 buggy methods left.

## Notes

- Training sets are not deduplicated; only the test side is filtered.
- MCC/F1 use the 0.5 probability cut-off; AUC and AUPRC are threshold-free.
- `results/predictions.csv` (seed-averaged probabilities) is written by the script but not committed.
- CodeBERT, GraphCodeBERT and Doc2Vec fine-tuned on train + test were run first; the other two Doc2Vec variants were run separately with `--models d2v_train d2v_base` and their `metrics.csv` rows appended (same settings and seeds).

## Reproduce

```
python prediction/predict_dedup.py --codebert-repo <path to hria-sdp-methodlevel-codebert> \
    --playground <path to graphs-playground> --out prediction/results
python prediction/summarise_results.py --results prediction/results
```
Needs numpy, pandas and scikit-learn (1.9.1 used). About 1.5 hours on a 14-core CPU for all five embeddings (`--workers` sets how many forests train in parallel).
