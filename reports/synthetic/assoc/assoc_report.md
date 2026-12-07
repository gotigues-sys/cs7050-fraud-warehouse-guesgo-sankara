# Association rules on fraudulent transactions

Items: product_code, card_network, card_type, device_type, os_family, browser_family, email_provider, amount_bucket, has_identity, address_missing. Frequent itemsets are mined in each month's fraud slice (min support 0.05 within fraud, up to 3 items); each becomes a rule X -> fraud scored on all of that month's transactions (kept if lift ≥ 2.0 and the covered fraud comes from at least 5 distinct cards, because IEEE-CIS labels whole cards as fraud). Rules are ranked by `lift_lower`, the lift implied by the 95% Wilson lower bound of the confidence, so small lucky rules do not dominate; a rule is dropped when a shorter rule it contains has almost the same lift.

## Rules per month

| month_num | transactions | frauds | fraud_rate_pct | rules | best_lift |
|---|---|---|---|---|---|
| 1 | 5176 | 196 | 3.79 | 32 | 10.56 |
| 2 | 8299 | 283 | 3.41 | 55 | 16.39 |
| 3 | 8315 | 529 | 6.36 | 85 | 8.32 |
| 4 | 9449 | 553 | 5.85 | 124 | 13.91 |
| 5 | 8976 | 267 | 2.97 | 78 | 18.83 |
| 6 | 9505 | 97 | 1.02 | 4 | 2.56 |

## Top 3 rules per month

| month_num | rule | support | confidence | lift | lift_lower | n_fraud_cards |
|---|---|---|---|---|---|---|
| 1 | product_code=C & card_type=debit & amount_bucket=q3 -> fraud | 0.0043 | 0.4 | 10.56 | 7.43 | 5 |
| 1 | card_network=visa & amount_bucket=q2 & has_identity=True -> fraud | 0.0037 | 0.388 | 10.24 | 6.98 | 5 |
| 1 | product_code=C & amount_bucket=q3 -> fraud | 0.0044 | 0.348 | 9.2 | 6.46 | 6 |
| 2 | product_code=C & card_type=credit & amount_bucket=q2 -> fraud | 0.0023 | 0.559 | 16.39 | 11.57 | 6 |
| 2 | product_code=C & card_type=credit & amount_bucket=q1 -> fraud | 0.0018 | 0.536 | 15.71 | 10.5 | 5 |
| 2 | product_code=C & card_network=visa & card_type=credit -> fraud | 0.0083 | 0.418 | 12.26 | 10.14 | 6 |
| 3 | product_code=W & has_identity=True & address_missing=True -> fraud | 0.0069 | 0.518 | 8.14 | 6.69 | 5 |
| 3 | product_code=W & device_type=mobile & amount_bucket=q9 -> fraud | 0.0055 | 0.511 | 8.03 | 6.44 | 13 |
| 3 | card_network=visa & device_type=mobile & amount_bucket=q9 -> fraud | 0.0043 | 0.514 | 8.08 | 6.28 | 11 |
| 4 | product_code=W & device_type=mobile & address_missing=True -> fraud | 0.0097 | 0.814 | 13.91 | 12.52 | 6 |
| 4 | device_type=mobile & address_missing=True -> fraud | 0.0097 | 0.672 | 11.47 | 10.07 | 6 |
| 4 | card_network=mastercard & has_identity=True & address_missing=True -> fraud | 0.0104 | 0.632 | 10.8 | 9.47 | 5 |
| 5 | product_code=H & device_type=mobile -> fraud | 0.0069 | 0.463 | 15.55 | 12.79 | 5 |
| 5 | product_code=H & device_type=mobile & amount_bucket=q2 -> fraud | 0.0016 | 0.56 | 18.83 | 12.46 | 5 |
| 5 | product_code=H & has_identity=True -> fraud | 0.0069 | 0.36 | 12.12 | 9.83 | 5 |
| 6 | card_type=debit & amount_bucket=q3 -> fraud | 0.002 | 0.026 | 2.56 | 1.65 | 8 |
| 6 | amount_bucket=q3 -> fraud | 0.0023 | 0.022 | 2.17 | 1.44 | 9 |
| 6 | card_network=visa & amount_bucket=q4 -> fraud | 0.0016 | 0.024 | 2.35 | 1.43 | 8 |

## Turnover of the top 20 rules between consecutive months

Jaccard similarity of the rule sets (1 = identical, 0 = no rule in common).

| from_month | to_month | jaccard_top_k | rules_kept | rules_new |
|---|---|---|---|---|
| 1 | 2 | 0.143 | 5 | 15 |
| 2 | 3 | 0.0 | 0 | 20 |
| 3 | 4 | 0.143 | 5 | 15 |
| 4 | 5 | 0.053 | 2 | 18 |
| 5 | 6 | 0.0 | 0 | 4 |

## Persistence of month 1's top rules

| antecedent | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| amount_bucket=q2 & has_identity=True & address_missing=False | 9.2 | 5.87 | 0.0 | 0.58 | 3.25 | 1.03 |
| card_network=visa & amount_bucket=q2 & has_identity=True | 10.24 | 5.59 | 0.15 | 0.77 | 5.22 | 1.5 |
| card_network=visa & amount_bucket=q3 & has_identity=True | 9.03 | 6.69 | 0.54 | 1.07 | 4.01 | 2.33 |
| card_network=visa & has_identity=True & address_missing=False | 6.62 | 3.37 | 2.15 | 2.18 | 1.93 | 0.6 |
| product_code=C & amount_bucket=q2 | 8.8 | 8.42 | 0.0 | 0.0 | 1.7 | 1.82 |
| product_code=C & amount_bucket=q3 | 9.2 | 7.33 | 0.19 | 0.32 | 1.31 | 1.74 |
| product_code=C & card_type=debit & amount_bucket=q2 | 9.83 | 4.76 | 0.0 | 0.0 | 2.16 | 2.51 |
| product_code=C & card_type=debit & amount_bucket=q3 | 10.56 | 5.24 | 0.3 | 0.45 | 1.64 | 2.4 |

Figure: `figures/assoc_rule_persistence.png`
