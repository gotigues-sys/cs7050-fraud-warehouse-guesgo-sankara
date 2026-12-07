# Data-quality report

Source: `data/raw_synthetic` (synthetic). Database: `fraud_dw_synthetic`.

**8 checks passed, 0 failed.**

## Reconciliation checks

| Name | Expected | Actual | Status |
|---|---|---|---|
| Row count: source vs fact | 49,720 | 49,720 | PASS |
| Duplicate transaction IDs in source | 0 | 0 | PASS |
| Fraud count: source vs fact | 1,925 | 1,925 | PASS |
| Amount total: source vs fact | 4,188,903.63 | 4,188,903.63 | PASS |
| Identity rows: source vs facts with a device | 12,294 | 12,294 | PASS |
| Feature table rows vs fact rows | 49,720 | 49,720 | PASS |
| Days in range with no transactions | 0 | 0 | PASS |
| Facts with unknown card or product | 0 | 0 | PASS |
| Share of facts using Unknown member: dim_card | informational | 0.0% | INFO |
| Share of facts using Unknown member: dim_address | informational | 9.8% | INFO |
| Share of facts using Unknown member: dim_product | informational | 0.0% | INFO |
| Share of facts using Unknown member: dim_email (purchaser) | informational | 0.0% | INFO |
| Share of facts using Unknown member: dim_email (recipient) | informational | 75.3% | INFO |
| Share of facts using Unknown member: dim_device | informational | 75.3% | INFO |

## Rows per split (from dim_date)

| split | first_date | last_date | transactions | fraud_rate_pct |
|---|---|---|---|---|
| train | 2017-12-01 | 2018-03-01 | 22056 | 4.64 |
| val | 2018-03-02 | 2018-03-31 | 9183 | 5.85 |
| test | 2018-04-01 | 2018-05-17 | 14545 | 2.18 |
| holdout | 2018-05-18 | 2018-05-31 | 3936 | 1.19 |

## Table sizes

| table_name | rows |
|---|---|
| dim_device | 142 |
| dim_email | 9 |
| dim_date | 182 |
| dim_address | 509 |
| dim_product | 6 |
| dim_card | 5868 |
| fact_transaction | 49720 |
| fact_transaction_features | 49720 |

## Missing values in the source columns

| null rate | columns |
|---|---|
| 0% | 28 |
| 0-25% | 7 |
| 25-50% | 3 |
| 50-75% | 2 |
| 75-99.9% | 2 |
| 100% | 0 |

Columns with the most missing values:

| source_table | column | null_rate |
|---|---|---|
| train_transaction | dist2 | 93.1% |
| train_transaction | r_emaildomain | 75.3% |
| train_transaction | dist1 | 59.9% |
| train_transaction | v1 | 50.2% |
| train_transaction | m4 | 40.3% |
| train_transaction | m6 | 30.3% |
| train_transaction | d4 | 29.7% |
| train_transaction | v12 | 20.2% |
| train_transaction | d15 | 20.0% |
| train_transaction | v258 | 15.2% |
| train_transaction | d10 | 11.8% |
| train_transaction | addr2 | 9.8% |
| train_transaction | addr1 | 9.8% |
| train_transaction | card2 | 9.5% |
| train_transaction | card5 | 0.0% |

Full profile: `data_quality_null_profile.csv`.
