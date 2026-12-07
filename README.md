# A Fraud-Detection Data Warehouse That Enforces Honest Testing and Monitors Drift

CS 7050 Data Warehousing and Data Mining — Guesgo Sankara (section W01)

A PostgreSQL star-schema warehouse for the IEEE-CIS Fraud Detection data. The warehouse
stores the train/validation/test split in its date dimension, so every chronological split is
a database join instead of hand-written code. Weekly OLAP cubes measure drift, and the
same warehouse feeds association-rule mining and fraud classification.

| Proposal milestone | What it does | Code |
|---|---|---|
| M1 Warehouse online | Star schema, ETL from the Kaggle CSVs, data-quality report | `sql/00-40`, `src/frauddw/etl.py`, `quality.py`, `device_rules.py` |
| M2 OLAP and drift | Daily cuboid, roll-up / drill-down / slice / dice / cube queries, weekly PSI drift per attribute | `sql/50-60`, `sql/olap/`, `olap.py` |
| M2 Association rules | Apriori on each month's fraud transactions; rule turnover and persistence | `assoc.py` |
| M3 Classification | Logistic regression and gradient boosting; random 5-fold vs. chronological vs. later test period; weekly decay vs. PSI | `mining.py` |

## Star schema

```
                 dim_date (split flag)          dim_product
                         |                           |
   dim_card ---- fact_transaction (1 row per txn) ---- dim_email (purchaser)
                  |      |       |                   |
        dim_address   dim_device  fact_transaction_features (1:1, C/D/M/V/id columns)
                                                     dim_email (recipient, role-playing)
```

* **Grain:** one row per transaction. Measures: amount, `is_fraud`, `dist1`, `dist2`.
* **Unknown members:** every dimension has a key-0 "Unknown" row, so fact foreign keys are never NULL.
* **`dim_date.split`:** train (~months 1–3), val (~month 4), test (the rest), holdout (last 14 days),
  set from `split:` in the config.
* **`dim_device`:** raw DeviceInfo / OS / browser strings plus conformed manufacturer, model,
  OS family and browser family, filled by the rule-based normaliser in `device_rules.py`.
* **`card_uid`:** a degenerate dimension (card1 + addr1 + card start day) that approximates one card
  across transactions. The association rules use it to count distinct cards.

## Setup

1. **PostgreSQL 14+** with the `psql` client on your PATH. Create a database, or let the ETL create it:
   ```bash
   createdb fraud_dw
   export PGHOST=localhost PGPORT=5432 PGUSER=postgres PGPASSWORD=...   # or edit configs/default.yaml
   ```
   No Python database driver is needed: the code talks to PostgreSQL through `psql`.
2. **Python 3.10+**:
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
   LightGBM is optional. Without it, gradient boosting uses scikit-learn's `HistGradientBoostingClassifier`.
3. **Data:** accept the competition rules at https://www.kaggle.com/c/ieee-fraud-detection, set up the
   Kaggle CLI, then `make data`. You can also download `train_transaction.csv` and `train_identity.csv`
   by hand into `data/raw/`.

## Run

```bash
make synthetic        # check everything works on generated data (about a minute, no download)
make all              # full pipeline on the real data
make test             # unit tests + an end-to-end test in a throwaway database
python scripts/run_all.py --config configs/default.yaml --only olap assoc   # rerun some steps
```

Every setting lives in `configs/default.yaml`: split fractions, drift attributes and threshold,
association-rule thresholds, and model parameters.

## Outputs (`reports/`)

| File | Contents |
|---|---|
| `data_quality.md` | Reconciliation checks (row counts, fraud count, amount total, identity rows, date coverage), rows per split, missing-value profile |
| `olap/olap_report.md` | Results of each OLAP query, plus a drift summary per attribute |
| `assoc/assoc_report.md` | Rules per month, top rules, month-to-month turnover, persistence of month-1 rules |
| `classification/classification_report.md` | Metrics with 95% CIs per protocol, leakage gap, weekly decay vs. PSI correlation |
| `figures/` | Weekly volume and fraud rate, PSI heat-map, rule persistence, weekly decay vs. PSI |

## Design notes

* **No statistic from the future leaks into an earlier period.** Amount buckets come from train-period
  quantiles; PSI compares each week with the train period; encoders, frequencies, medians and scales
  in the classifier are fitted on training rows only.
* **Association rules and card-level labels.** In IEEE-CIS, once a card is reported as fraud its
  later transactions are labelled fraud too, so a single card with many transactions can look like a
  pattern. A rule must cover fraud on at least `min_fraud_cards` distinct cards. Rules are ranked by a
  Wilson lower bound on confidence, and redundant longer rules are pruned.
* **Metric choice.** AUROC and recall at 1% false-positive rate do not depend on the fraud rate. AUPRC
  does, so part of an AUPRC gap can come from the fraud rate changing between splits; the report says so.
* **Memory.** Classification leaves out the 339 anonymised V columns by default
  (`classification.include_v_columns: false`): with them, scikit-learn's gradient boosting on the
  417k-row training set needed more than about 6 GB. Set it to `true` on a machine with more memory
  (LightGBM uses much less). Each fit's result is saved under `reports/classification/_cache/`,
  so an interrupted run resumes where it stopped.

## Synthetic data

`src/frauddw/synthetic.py` writes files with the IEEE-CIS schema. It reproduces card-level labels,
a recoverable card key, covariate drift (product mix, mobile share) and concept drift (rotating fraud
campaigns, a weakening fraud signal). It exists to test the pipeline. **Numbers produced from it are
not findings about real fraud.**
