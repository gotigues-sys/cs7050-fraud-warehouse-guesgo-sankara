# OLAP operations and drift monitoring

All queries run against `dw.mv_cube_daily`, a materialized cuboid at day grain (day rolls up to week and month).

## Roll-Up

day -> month, with subtotals per month and a grand total (ROLLUP). Fraud rate by month and card network.

Query: `sql/olap/01_rollup_month_network.sql` — 37 rows (first 12 shown; full result in `olap/01_rollup_month_network.csv`).

| month_num | card_network | transactions | fraud_rate_pct | amount_total |
|---|---|---|---|---|
| 1 | (all networks) | 137321 | 2.59 | 17572882 |
| 1 | american express | 4471 | 0.98 | 833960 |
| 1 | discover | 1955 | 2.56 | 400312 |
| 1 | mastercard | 40565 | 2.96 | 5021847 |
| 1 | unknown | 8 | 25.0 | 404 |
| 1 | visa | 90322 | 2.5 | 11316358 |
| 2 | (all networks) | 92585 | 4.0 | 12581696 |
| 2 | american express | 743 | 7.4 | 121990 |
| 2 | discover | 1030 | 5.92 | 288890 |
| 2 | mastercard | 29199 | 4.06 | 3895452 |
| 2 | unknown | 1 | 100.0 | 250 |
| 2 | visa | 61612 | 3.9 | 8275114 |

## Drill-Down

start at the month x product cell with the highest fraud rate (at least 500 transactions), then drill from month to week to day inside it.

Query: `sql/olap/02_drilldown_worst_month.sql` — 36 rows (first 12 shown; full result in `olap/02_drilldown_worst_month.csv`).

| level | month_num | product_code | period | transactions | fraud_rate_pct |
|---|---|---|---|---|---|
| week | 2 | H | 4 | 349 | 7.45 |
| week | 2 | H | 5 | 711 | 12.52 |
| week | 2 | H | 6 | 562 | 17.79 |
| week | 2 | H | 7 | 557 | 17.77 |
| week | 2 | H | 8 | 463 | 15.98 |
| day | 2 | H | 32 | 105 | 0.95 |
| day | 2 | H | 33 | 123 | 11.38 |
| day | 2 | H | 34 | 121 | 9.09 |
| day | 2 | H | 35 | 106 | 11.32 |
| day | 2 | H | 36 | 147 | 14.29 |
| day | 2 | H | 37 | 104 | 4.81 |
| day | 2 | H | 38 | 95 | 10.53 |

## Slice

fix one dimension (product_code = 'W', the largest product line) and look at the remaining cube by week.

Query: `sql/olap/03_slice_product_w.sql` — 27 rows (first 12 shown; full result in `olap/03_slice_product_w.csv`).

| week_num | split | transactions | fraud_rate_pct | avg_amount |
|---|---|---|---|---|
| 0 | train | 17293 | 1.97 | 149.38 |
| 1 | train | 16454 | 1.87 | 151.38 |
| 2 | train | 17179 | 1.82 | 154.04 |
| 3 | train | 15544 | 1.74 | 145.64 |
| 4 | train | 17575 | 1.92 | 152.54 |
| 5 | train | 17311 | 1.73 | 152.48 |
| 6 | train | 17095 | 2.12 | 148.21 |
| 7 | train | 16402 | 2.28 | 147.46 |
| 8 | train | 16196 | 2.4 | 160.48 |
| 9 | train | 19433 | 2.19 | 150.78 |
| 10 | train | 15968 | 2.17 | 153.96 |
| 11 | train | 15693 | 1.83 | 146.54 |

## Dice

restrict several dimensions at once (credit cards on mobile devices, Google or anonymous e-mail) and compare the sub-cube across splits.

Query: `sql/olap/04_dice_mobile_credit.sql` — 8 rows (first 12 shown; full result in `olap/04_dice_mobile_credit.csv`).

| split | email_provider | transactions | fraud_rate_pct |
|---|---|---|---|
| train | anonymous | 1439 | 14.32 |
| train | google | 6349 | 16.33 |
| val | anonymous | 236 | 2.54 |
| val | google | 1185 | 22.62 |
| test | anonymous | 364 | 7.14 |
| test | google | 1794 | 18.06 |
| holdout | anonymous | 94 | 7.45 |
| holdout | google | 572 | 23.95 |

## Cube

all combinations of product x device type in the train period, including the marginal totals (pivot-style view).

Query: `sql/olap/05_cube_product_device.sql` — 27 rows (first 12 shown; full result in `olap/05_cube_product_device.csv`).

| product_code | device_type | transactions | fraud_rate_pct |
|---|---|---|---|
| (all) | (all) | 319934 | 3.4 |
| (all) | desktop | 55727 | 5.28 |
| (all) | mobile | 34475 | 8.96 |
| (all) | none | 227574 | 2.12 |
| (all) | unknown | 2158 | 1.76 |
| C | (all) | 37806 | 10.71 |
| C | desktop | 17741 | 10.26 |
| C | mobile | 15159 | 12.78 |
| C | none | 4317 | 6.07 |
| C | unknown | 589 | 4.92 |
| H | (all) | 25929 | 4.14 |
| H | desktop | 15120 | 4.01 |

## Drift Alarms

weeks after the train period where any attribute's PSI crosses the moderate-shift threshold (0.10).

Query: `sql/olap/06_drift_alarms.sql` — 15 rows (first 12 shown; full result in `olap/06_drift_alarms.csv`).

| week_num | split | attribute | psi | week_rows |
|---|---|---|---|---|
| 13 | val | product_code | 0.203 | 27770 |
| 13 | val | device_type | 0.14 | 27770 |
| 14 | val | product_code | 0.14 | 21901 |
| 15 | val | product_code | 0.13 | 20700 |
| 16 | val | product_code | 0.143 | 21003 |
| 17 | test | product_code | 0.136 | 23824 |
| 18 | test | product_code | 0.121 | 19622 |
| 19 | test | product_code | 0.116 | 18630 |
| 20 | test | product_code | 0.116 | 18460 |
| 21 | test | product_code | 0.123 | 20378 |
| 22 | test | card_type | 0.118 | 20740 |
| 22 | test | product_code | 0.111 | 20740 |

## Drift summary (weeks after the train period)

PSI compares each week's distribution of an attribute with the train period. Alarm threshold: PSI ≥ 0.1. `max_psi_within_train` is the noise level inside the reference period itself.

| attribute | max_psi | mean_psi | weeks_alarmed | first_alarm_week | max_psi_within_train |
|---|---|---|---|---|---|
| product_code | 0.203 | 0.126 | 13 | 13 | 0.403 |
| device_type | 0.14 | 0.062 | 1 | 13 | 0.317 |
| card_type | 0.118 | 0.035 | 1 | 22 | 0.119 |
| card_network | 0.098 | 0.025 | 0 |  | 0.103 |
| amount_bucket | 0.036 | 0.015 | 0 |  | 0.061 |
| email_provider | 0.026 | 0.01 | 0 |  | 0.029 |

## Figures

- `figures/weekly_volume_fraud_rate.png`
- `figures/drift_psi_heatmap.png`
