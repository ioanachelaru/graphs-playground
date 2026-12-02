# Cross-version defect prediction with and without duplicates (Django)

RandomForest (500 trees, balanced class weights, 3 seeds) trained on version N, tested on N+1, for each of the 23 consecutive Django pairs and six method representations: CodeBERT, GraphCodeBERT, the three Doc2Vec variants ([`doc2vec/README.md`](../doc2vec/README.md)) and the Joern graph features ([`embedding_analysis/analysis.md`](../embedding_analysis/analysis.md), section 10). Script: [`predict_dedup.py`](predict_dedup.py); tables: [`summarise_results.py`](summarise_results.py) → [`results/`](results/).

Test sets:
- **all:** every method of N+1.
- **no exact dup:** without methods whose source is unchanged from N.
- **no same-tokens dup:** also without methods whose identifiers are unchanged (formatting-only changes).

Every pair keeps ≥ 24 buggy methods after deduplication, so all 23 pairs are used. Seed-to-seed MCC differences are small (median SD 0.004).

## 1. Duplicates in the test set

Training on all of N. Median over 23 pairs ([`results/paired_drops.csv`](results/paired_drops.csv)):

| | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| AUC, all | 0.949 | 0.960 | 0.955 | 0.950 | 0.957 | 0.940 |
| AUC, no exact dup | 0.827 | 0.845 | 0.827 | 0.827 | 0.841 | 0.810 |
| AUC, no same-tokens dup | 0.819 | 0.836 | 0.807 | 0.808 | 0.821 | 0.799 |
| MCC, all | 0.732 | 0.749 | 0.756 | 0.758 | 0.755 | 0.684 |
| MCC, no exact dup | 0.435 | 0.494 | 0.399 | 0.378 | 0.437 | 0.459 |
| MCC, no same-tokens dup | 0.427 | 0.467 | 0.383 | 0.366 | 0.401 | 0.417 |
| AUPRC, all | 0.779 | 0.807 | 0.806 | 0.806 | 0.807 | 0.763 |
| AUPRC, no exact dup | 0.542 | 0.592 | 0.575 | 0.560 | 0.562 | 0.522 |

1. **Duplicates inflate every model a lot.** Removing unchanged methods lowers AUC by 0.10–0.13, MCC by 0.23–0.33 and AUPRC by 0.22–0.27 (median paired change). Most of the score on the full test set comes from methods the model has already seen with the same label.
2. **Leakage hides the ranking.** On the full test set all six are within 0.02 AUC. Without duplicates GraphCodeBERT is best (AUC 0.845, MCC 0.49; best AUC in 12 of 23 pairs), followed by Doc2Vec without fine-tuning (AUC 0.841; best in 7). The graph features have the lowest AUC (0.810) but the second-best MCC (0.46).
3. **Fine-tuning Doc2Vec on Django does not help on new code.** No fine-tuning beats both fine-tuned variants; fine-tuning on train + test is only slightly better than on train only (MCC 0.40 vs 0.38).
4. **Formatting-only duplicates are leakage too.** In 4.0→4.1 (the reformatting release), removing only exact duplicates leaves AUC at 0.90–0.96; removing same-identifier methods as well drops it to 0.75–0.80.
5. **Recent pairs suffer most.** In 5.1→5.2, AUC falls from ≈ 0.95–0.98 to 0.67–0.77 with only 24 buggy methods left.

## 2. Duplicates in the training set

Same runs with `--train-filter`: training methods that also occur in the test version are removed before training. Removing them leaves a median of 802 of 7,569 training methods (203 of 569 buggy). As a control, a random subset with the same number of buggy and clean methods is used. Median over 23 pairs ([`results/train_filter_summary.csv`](results/train_filter_summary.csv)).

AUC on the changed test methods (no exact dup):

| Training set | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| all of N | 0.827 | 0.845 | 0.827 | 0.827 | 0.841 | 0.810 |
| N without methods that reappear in N+1 | 0.849 | 0.868 | 0.832 | 0.829 | 0.838 | 0.825 |
| N without methods whose identifiers reappear in N+1 | 0.832 | 0.841 | 0.809 | 0.810 | 0.824 | 0.802 |
| random subset, same size and buggy/clean counts as 'exact' | 0.772 | 0.782 | 0.740 | 0.742 | 0.761 | 0.753 |

MCC on the changed test methods (no exact dup):

| Training set | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| all of N | 0.435 | 0.494 | 0.399 | 0.378 | 0.437 | 0.459 |
| N without methods that reappear in N+1 | 0.493 | 0.508 | 0.479 | 0.466 | 0.496 | 0.455 |
| N without methods whose identifiers reappear in N+1 | 0.454 | 0.486 | 0.469 | 0.458 | 0.471 | 0.380 |
| random subset, same size and buggy/clean counts as 'exact' | 0.330 | 0.355 | 0.308 | 0.304 | 0.337 | 0.287 |

AUC on the full test set:

| Training set | CodeBERT | GraphCodeBERT | Doc2Vec, fine-tuned train + test | Doc2Vec, fine-tuned train | Doc2Vec, no fine-tuning | Joern graph features |
|---|---|---|---|---|---|---|
| all of N | 0.949 | 0.960 | 0.955 | 0.950 | 0.957 | 0.940 |
| N without methods that reappear in N+1 | 0.767 | 0.773 | 0.722 | 0.731 | 0.748 | 0.728 |
| N without methods whose identifiers reappear in N+1 | 0.758 | 0.762 | 0.718 | 0.725 | 0.734 | 0.716 |
| random subset, same size and buggy/clean counts as 'exact' | 0.857 | 0.864 | 0.815 | 0.823 | 0.836 | 0.829 |

1. **The unchanged 90% of the training set does not help on changed code.** Training only on the ≈ 800 methods that do not reappear in N+1 gives about the same or better scores on changed test methods than training on all ≈ 7,600 (e.g. GraphCodeBERT AUC 0.868 vs 0.845, MCC 0.51 vs 0.49; CodeBERT MCC 0.49 vs 0.44; Doc2Vec MCC +0.06 to +0.09; Doc2Vec without fine-tuning and the graph features stay level).
2. **Which methods matter, not how many.** A random training set of the same size and class mix is much worse (AUC 0.74–0.78). The methods that change between versions are the informative ones for predicting defects in changed code.
3. **On the full test set the leakage disappears with the duplicates.** Without the shared methods in training, AUC on all of N+1 falls from 0.94–0.96 to 0.72–0.77: the high scores came from memorised labels of unchanged methods.

## 3. Identical methods inside a test version

Each method row is scored separately. Collapsing identical source code inside a test version into one instance (buggy if any copy is buggy; [`collapse_duplicates.py`](collapse_duplicates.py), `results/collapsed_test_duplicates.csv`) changes median AUC and MCC by at most 0.005 for every representation: only ≈ 2% of all test rows and ≈ 1% of changed test rows are extra copies.

## Notes

- MCC/F1 use the 0.5 probability cut-off; AUC and AUPRC are threshold-free.
- `results/predictions.csv` (seed-averaged probabilities) is written by the script but not committed.
- Runs were made in parts with `--models` and `--train-filter` and their `metrics.csv` rows concatenated (same settings and seeds): `results/metrics.csv` (training on all of N) and `results/metrics_train_filter.csv` (filters exact, same_tokens, random).

## Reproduce

```
python prediction/predict_dedup.py --codebert-repo <path to hria-sdp-methodlevel-codebert> \
    --playground <path to graphs-playground> --out prediction/results
for f in exact same_tokens random; do
  python prediction/predict_dedup.py --codebert-repo <...> --playground <...> --out runs/$f --train-filter $f
done   # then concatenate runs/*/metrics.csv into prediction/results/metrics_train_filter.csv
python prediction/summarise_results.py --results prediction/results
```
Needs numpy, pandas and scikit-learn (1.9.1 used). Training on all of N takes about 1.5–2 hours on a 14-core CPU for all six; the filtered runs are faster (smaller training sets). The graph features need `output/django-<v>/features.npy` (`PYTHONPATH=src python -m codegraphs.features --project django`).
