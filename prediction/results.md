# Cross-version defect prediction with and without duplicates (Django)

RandomForest (500 trees, balanced class weights, 3 seeds) trained on all methods of version N, tested on N+1, for each of the 23 consecutive Django pairs and each embedding (Doc2Vec = the variant fine-tuned on train + test, `doc2vec/embeddings_finetuned_train_test/`; the other two Doc2Vec variants are not in this run). Script: [`predict_dedup.py`](predict_dedup.py); tables: [`summarise_results.py`](summarise_results.py) → [`results/`](results/).

Test sets:
- **all:** every method of N+1.
- **no exact dup:** without methods whose source is unchanged from N.
- **no same-tokens dup:** also without methods whose identifiers are unchanged (formatting-only changes).

Every pair keeps ≥ 24 buggy methods after deduplication, so all 23 pairs are used. Seed-to-seed MCC differences are small (median SD 0.005).

## Results

Median over 23 pairs ([`results/paired_drops.csv`](results/paired_drops.csv)):

| | CodeBERT | GraphCodeBERT | Doc2Vec (fine-tuned on train + test) |
|---|---|---|---|
| AUC, all | 0.949 | 0.960 | 0.955 |
| AUC, no exact dup | 0.827 | 0.845 | 0.827 |
| AUC, no same-tokens dup | 0.819 | 0.836 | 0.807 |
| MCC, all | 0.732 | 0.749 | 0.756 |
| MCC, no exact dup | 0.435 | 0.494 | 0.399 |
| MCC, no same-tokens dup | 0.427 | 0.467 | 0.383 |
| AUPRC, all | 0.779 | 0.807 | 0.806 |
| AUPRC, no exact dup | 0.542 | 0.592 | 0.575 |

## Takeaways

1. **Duplicates inflate every model a lot.** Removing unchanged methods lowers AUC by ≈ 0.11, MCC by 0.24–0.33 and AUPRC by 0.22–0.27 (median paired change). Most of the score on the full test set comes from methods the model has already seen with the same label.
2. **Leakage hides the ranking.** On the full test set the three models are within 0.01 AUC and Doc2Vec has the best MCC. Without duplicates GraphCodeBERT is clearly best (best AUC in 18 of 23 pairs; MCC 0.49 vs 0.44 CodeBERT and 0.40 Doc2Vec). Doc2Vec loses the most.
3. **Formatting-only duplicates are leakage too.** In 4.0→4.1 (the reformatting release), removing only exact duplicates leaves AUC at 0.90–0.96; removing same-identifier methods as well drops it to 0.75–0.79. Exact text matching is not enough to deduplicate.
4. **Recent pairs suffer most.** In 5.1→5.2, AUC falls from ≈ 0.95–0.98 to 0.67–0.77 and MCC to ≈ 0.1, with only 24 buggy methods left.

## Notes

- Training sets are not deduplicated; only the test side is filtered.
- MCC/F1 use the 0.5 probability cut-off; AUC and AUPRC are threshold-free.
- `results/predictions.csv` (seed-averaged probabilities, ~29 MB) is written by the script but not committed.

## Reproduce

```
python prediction/predict_dedup.py --codebert-repo <path to hria-sdp-methodlevel-codebert> \
    --playground <path to graphs-playground> --out prediction/results --models cb gcb d2v
python prediction/summarise_results.py --results prediction/results
```
Needs numpy, pandas and scikit-learn (1.9.1 used). About 1 hour on a 14-core CPU (`--workers` sets how many forests train in parallel).
