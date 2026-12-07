# Classification: random vs. chronological evaluation

Models: logreg (sklearn LogisticRegression), gbdt (sklearn HistGradientBoosting). Features pulled from the warehouse: 92 columns. Splits come from `dw.dim_date.split`.

## Rows per split

| split | rows | fraud_rate_pct |
|---|---|---|
| train | 319934 | 3.4 |
| val | 97625 | 3.93 |
| test | 135288 | 3.3 |
| holdout | 37693 | 3.93 |

## Results by protocol

`recall_at_fpr` = recall at 1% false-positive rate. Random k-fold CIs are t-intervals over 5 folds; the others are bootstrap intervals (300 resamples).

| model | protocol | auroc | auprc | recall_at_fpr | brier |
|---|---|---|---|---|---|
| gbdt | chronological (train -> val) | 0.9096 (0.9049-0.9157) | 0.5762 (0.5596-0.5926) | 0.4868 (0.4727-0.5041) | 0.0238 (0.0229-0.0245) |
| gbdt | future (dev -> test) | 0.9129 (0.9083-0.9176) | 0.5444 (0.5292-0.5601) | 0.4601 (0.4451-0.4751) | 0.0208 (0.0201-0.0215) |
| gbdt | random k-fold (dev) | 0.9534 (0.9498-0.9569) | 0.7716 (0.7615-0.7817) | 0.7044 (0.6931-0.7158) | 0.0146 (0.0142-0.0149) |
| logreg | chronological (train -> val) | 0.8625 (0.8566-0.8705) | 0.4566 (0.4401-0.4757) | 0.3670 (0.3511-0.3842) | 0.0274 (0.0266-0.0283) |
| logreg | future (dev -> test) | 0.8602 (0.8542-0.8661) | 0.4193 (0.4049-0.4355) | 0.3431 (0.3296-0.3576) | 0.0240 (0.0233-0.0247) |
| logreg | random k-fold (dev) | 0.8701 (0.8639-0.8764) | 0.4554 (0.4398-0.4710) | 0.3733 (0.3606-0.3860) | 0.0246 (0.0243-0.0250) |

## Leakage gap

How far each estimate is from the performance actually obtained on the later test period (positive = the estimate was too optimistic).

| model | metric | random k-fold | chronological | future (truth) | gap: random - truth | gap: chronological - truth |
|---|---|---|---|---|---|---|
| gbdt | auprc | 0.7716 | 0.5762 | 0.5444 | 0.2272 | 0.0318 |
| gbdt | auroc | 0.9534 | 0.9096 | 0.9129 | 0.0405 | -0.0033 |
| gbdt | recall_at_fpr | 0.7044 | 0.4868 | 0.4601 | 0.2443 | 0.0267 |
| logreg | auprc | 0.4554 | 0.4566 | 0.4193 | 0.0361 | 0.0373 |
| logreg | auroc | 0.8701 | 0.8625 | 0.8602 | 0.0099 | 0.0023 |
| logreg | recall_at_fpr | 0.3733 | 0.367 | 0.3431 | 0.0302 | 0.0239 |

Read AUROC and recall at the fixed false-positive rate first: they do not depend on the share of fraud in the evaluation set. AUPRC does (its no-skill value equals the fraud rate), so part of an AUPRC gap can come from the fraud rate differing between the splits above rather than from the model getting worse.

## Weekly decay vs. drift

Model fitted on the train split only, scored on every later week. Rank correlation between that week's mean PSI and the model's AUPRC (negative = more drift, worse model):

| model | weeks | spearman_rho(psi, auprc) | p_value |
|---|---|---|---|
| gbdt | 12 | 0.168 | 0.6021 |
| logreg | 12 | -0.336 | 0.2861 |

Figure: `figures/weekly_decay_vs_psi.png`; weekly values in `classification/weekly_decay.csv`.
