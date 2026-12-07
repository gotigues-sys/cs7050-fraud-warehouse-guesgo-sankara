# Association rules on fraudulent transactions

Items: product_code, card_network, card_type, device_type, os_family, browser_family, email_provider, amount_bucket, has_identity, address_missing. Frequent itemsets are mined in each month's fraud slice (min support 0.05 within fraud, up to 3 items); each becomes a rule X -> fraud scored on all of that month's transactions (kept if lift ≥ 2.0 and the covered fraud comes from at least 5 distinct cards, because IEEE-CIS labels a reported card's later transactions as fraud too). Rules are ranked by `lift_lower`, the lift implied by the 95% Wilson lower bound of the confidence, so small lucky rules do not dominate; a rule is dropped when a shorter rule it contains has almost the same lift.

## Rules per month

| month_num | transactions | frauds | fraud_rate_pct | rules | best_lift |
|---|---|---|---|---|---|
| 1 | 137321 | 3550 | 2.59 | 84 | 6.9 |
| 2 | 92585 | 3705 | 4.0 | 114 | 7.22 |
| 3 | 86021 | 3447 | 4.01 | 106 | 9.34 |
| 4 | 101632 | 4019 | 3.95 | 88 | 6.66 |
| 5 | 83655 | 2828 | 3.38 | 96 | 8.43 |
| 6 | 89326 | 3114 | 3.49 | 114 | 7.01 |

## Top 3 rules per month

| month_num | rule | support | confidence | lift | lift_lower | n_fraud_cards |
|---|---|---|---|---|---|---|
| 1 | product_code=C & card_type=credit & device_type=mobile -> fraud | 0.0025 | 0.178 | 6.9 | 6.27 | 220 |
| 1 | product_code=C & card_type=credit & email_provider=google -> fraud | 0.0032 | 0.175 | 6.77 | 6.21 | 246 |
| 1 | card_type=credit & device_type=mobile & os_family=Unknown -> fraud | 0.0025 | 0.174 | 6.71 | 6.1 | 225 |
| 2 | card_type=credit & device_type=mobile & email_provider=google -> fraud | 0.0042 | 0.289 | 7.22 | 6.63 | 266 |
| 2 | card_type=credit & device_type=mobile & browser_family=Chrome -> fraud | 0.0036 | 0.286 | 7.14 | 6.51 | 184 |
| 2 | card_type=credit & browser_family=Chrome & email_provider=google -> fraud | 0.005 | 0.276 | 6.9 | 6.38 | 277 |
| 3 | card_type=credit & device_type=mobile & browser_family=Chrome -> fraud | 0.0052 | 0.374 | 9.34 | 8.66 | 169 |
| 3 | card_type=credit & device_type=mobile & os_family=Unknown -> fraud | 0.0055 | 0.284 | 7.07 | 6.55 | 203 |
| 3 | product_code=C & card_type=credit & device_type=mobile -> fraud | 0.0055 | 0.283 | 7.07 | 6.54 | 197 |
| 4 | card_type=credit & email_provider=google & address_missing=True -> fraud | 0.0049 | 0.263 | 6.66 | 6.17 | 291 |
| 4 | product_code=C & card_type=credit & email_provider=google -> fraud | 0.005 | 0.256 | 6.48 | 6.0 | 293 |
| 4 | card_type=credit & browser_family=Chrome & email_provider=google -> fraud | 0.0043 | 0.248 | 6.26 | 5.77 | 268 |
| 5 | card_type=credit & email_provider=google & address_missing=True -> fraud | 0.0047 | 0.285 | 8.43 | 7.74 | 229 |
| 5 | product_code=C & card_type=credit & email_provider=google -> fraud | 0.0048 | 0.28 | 8.28 | 7.62 | 238 |
| 5 | product_code=C & device_type=desktop & email_provider=google -> fraud | 0.0051 | 0.253 | 7.49 | 6.89 | 258 |
| 6 | card_type=credit & email_provider=google & address_missing=True -> fraud | 0.0039 | 0.244 | 7.01 | 6.39 | 215 |
| 6 | product_code=C & card_type=credit & email_provider=google -> fraud | 0.0039 | 0.241 | 6.91 | 6.3 | 215 |
| 6 | card_network=visa & card_type=credit & address_missing=True -> fraud | 0.0048 | 0.22 | 6.3 | 5.8 | 221 |

## Turnover of the top 20 rules between consecutive months

Jaccard similarity of the rule sets (1 = identical, 0 = no rule in common).

| from_month | to_month | jaccard_top_k | rules_kept | rules_new |
|---|---|---|---|---|
| 1 | 2 | 0.25 | 8 | 12 |
| 2 | 3 | 0.333 | 10 | 10 |
| 3 | 4 | 0.29 | 9 | 11 |
| 4 | 5 | 0.379 | 11 | 9 |
| 5 | 6 | 0.25 | 8 | 12 |

## Persistence of month 1's top rules

| antecedent | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| card_type=credit & browser_family=Chrome & address_missing=True | 5.53 | 6.0 | 6.1 | 5.59 | 6.61 | 6.18 |
| card_type=credit & device_type=mobile & address_missing=True | 6.67 | 5.28 | 7.06 | 4.77 | 5.11 | 6.12 |
| card_type=credit & device_type=mobile & os_family=Unknown | 6.71 | 5.35 | 7.07 | 4.72 | 5.08 | 6.06 |
| card_type=credit & email_provider=google & address_missing=True | 6.23 | 6.86 | 6.08 | 6.66 | 8.43 | 7.01 |
| card_type=credit & os_family=Unknown & browser_family=Chrome | 5.7 | 5.99 | 6.08 | 5.55 | 6.61 | 6.15 |
| product_code=C & card_type=credit & browser_family=Chrome | 5.9 | 6.01 | 6.11 | 5.57 | 6.61 | 6.18 |
| product_code=C & card_type=credit & device_type=mobile | 6.9 | 5.28 | 7.07 | 4.74 | 5.07 | 6.12 |
| product_code=C & card_type=credit & email_provider=google | 6.77 | 6.87 | 6.12 | 6.48 | 8.28 | 6.91 |

Figure: `figures/assoc_rule_persistence.png`
