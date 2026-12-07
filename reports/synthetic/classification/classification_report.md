# Classification: random vs. chronological evaluation

Models: logreg (sklearn LogisticRegression), gbdt (sklearn HistGradientBoosting). Features pulled from the warehouse: 38 columns. Splits come from `dw.dim_date.split`.

## Rows per split

| split | rows | fraud_rate_pct |
|---|---|---|
| train | 22056 | 4.64 |
| val | 9183 | 5.85 |
| test | 14545 | 2.18 |
| holdout | 3936 | 1.19 |

## Results by protocol

`recall_at_fpr` = recall at 1% false-positive rate. Random k-fold CIs are t-intervals over 5 folds; the others are bootstrap intervals (200 resamples).

| model | protocol | auroc | auprc | recall_at_fpr | brier |
|---|---|---|---|---|---|
| gbdt | chronological (train -> val) | 0.9907 (0.9866-0.9941) | 0.9433 (0.9287-0.9565) | 0.8957 (0.8641-0.9195) | 0.0149 (0.0129-0.0169) |
| gbdt | future (dev -> test) | 0.9867 (0.9810-0.9909) | 0.8568 (0.8209-0.8827) | 0.8423 (0.8019-0.8835) | 0.0078 (0.0067-0.0093) |
| gbdt | random k-fold (dev) | 0.9976 (0.9967-0.9986) | 0.9736 (0.9646-0.9826) | 0.9468 (0.9324-0.9613) | 0.0063 (0.0052-0.0073) |
| logreg | chronological (train -> val) | 0.9891 (0.9860-0.9921) | 0.9221 (0.9051-0.9374) | 0.8547 (0.8211-0.8878) | 0.0134 (0.0118-0.0156) |
| logreg | future (dev -> test) | 0.9790 (0.9715-0.9850) | 0.7857 (0.7465-0.8182) | 0.7634 (0.7167-0.8037) | 0.0087 (0.0077-0.0099) |
| logreg | random k-fold (dev) | 0.9923 (0.9895-0.9951) | 0.9384 (0.9248-0.9520) | 0.8949 (0.8767-0.9132) | 0.0094 (0.0086-0.0102) |

## Leakage gap

How far each estimate is from the performance actually obtained on the later test period (positive = the estimate was too optimistic).

| model | metric | random k-fold | chronological | future (truth) | gap: random - truth | gap: chronological - truth |
|---|---|---|---|---|---|---|
| gbdt | auprc | 0.9736 | 0.9433 | 0.8568 | 0.1168 | 0.0865 |
| gbdt | auroc | 0.9976 | 0.9907 | 0.9867 | 0.011 | 0.004 |
| gbdt | recall_at_fpr | 0.9468 | 0.8957 | 0.8423 | 0.1046 | 0.0534 |
| logreg | auprc | 0.9384 | 0.9221 | 0.7857 | 0.1528 | 0.1364 |
| logreg | auroc | 0.9923 | 0.9891 | 0.979 | 0.0133 | 0.0101 |
| logreg | recall_at_fpr | 0.8949 | 0.8547 | 0.7634 | 0.1315 | 0.0913 |

Read AUROC and recall at the fixed false-positive rate first: they do not depend on the share of fraud in the evaluation set. AUPRC does (its no-skill value equals the fraud rate), so part of an AUPRC gap can come from the fraud rate differing between the splits above rather than from the model getting worse.

## Weekly decay vs. drift

Model fitted on the train split only, scored on every later week. Rank correlation between that week's mean PSI and the model's AUPRC (negative = more drift, worse model):

| model | weeks | spearman_rho(psi, auprc) | p_value |
|---|---|---|---|
| gbdt | 12 | -0.455 | 0.1377 |
| logreg | 12 | -0.476 | 0.1182 |

Figure: `figures/weekly_decay_vs_psi.png`; weekly values in `classification/weekly_decay.csv`.
