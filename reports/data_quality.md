# Data-quality report

Source: `data/raw` (kaggle). Database: `fraud_dw`.

**8 checks passed, 0 failed.**

## Reconciliation checks

| Name | Expected | Actual | Status |
|---|---|---|---|
| Row count: source vs fact | 590,540 | 590,540 | PASS |
| Duplicate transaction IDs in source | 0 | 0 | PASS |
| Fraud count: source vs fact | 20,663 | 20,663 | PASS |
| Amount total: source vs fact | 79,738,948.74 | 79,738,948.74 | PASS |
| Identity rows: source vs facts with a device | 144,233 | 144,233 | PASS |
| Feature table rows vs fact rows | 590,540 | 590,540 | PASS |
| Days in range with no transactions | 0 | 0 | PASS |
| Facts with unknown card or product | 0 | 0 | PASS |
| Share of facts using Unknown member: dim_card | informational | 0.0% | INFO |
| Share of facts using Unknown member: dim_address | informational | 11.1% | INFO |
| Share of facts using Unknown member: dim_product | informational | 0.0% | INFO |
| Share of facts using Unknown member: dim_email (purchaser) | informational | 16.0% | INFO |
| Share of facts using Unknown member: dim_email (recipient) | informational | 76.8% | INFO |
| Share of facts using Unknown member: dim_device | informational | 75.6% | INFO |

## Rows per split (from dim_date)

| split | first_date | last_date | transactions | fraud_rate_pct |
|---|---|---|---|---|
| train | 2017-12-01 | 2018-03-01 | 319934 | 3.4 |
| val | 2018-03-02 | 2018-03-31 | 97625 | 3.93 |
| test | 2018-04-01 | 2018-05-17 | 135288 | 3.3 |
| holdout | 2018-05-18 | 2018-05-31 | 37693 | 3.93 |

## Table sizes

| table_name | rows |
|---|---|
| dim_email | 61 |
| dim_address | 438 |
| dim_date | 182 |
| dim_product | 6 |
| dim_device | 6492 |
| dim_card | 14894 |
| fact_transaction | 590540 |
| fact_transaction_features | 590540 |

## Missing values in the source columns

| null rate | columns |
|---|---|
| 0% | 23 |
| 0-25% | 181 |
| 25-50% | 45 |
| 50-75% | 9 |
| 75-99.9% | 177 |
| 100% | 0 |

Columns with the most missing values:

| source_table | column | null_rate |
|---|---|---|
| train_identity | id_24 | 96.7% |
| train_identity | id_25 | 96.4% |
| train_identity | id_07 | 96.4% |
| train_identity | id_08 | 96.4% |
| train_identity | id_21 | 96.4% |
| train_identity | id_26 | 96.4% |
| train_identity | id_27 | 96.4% |
| train_identity | id_22 | 96.4% |
| train_identity | id_23 | 96.4% |
| train_transaction | dist2 | 93.6% |
| train_transaction | d7 | 93.4% |
| train_transaction | d13 | 89.5% |
| train_transaction | d14 | 89.5% |
| train_transaction | d12 | 89.0% |
| train_transaction | d6 | 87.6% |

Full profile: `data_quality_null_profile.csv`.
