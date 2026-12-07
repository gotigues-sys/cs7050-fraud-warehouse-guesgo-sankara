# OLAP operations and drift monitoring

All queries run against `dw.mv_cube_daily`, a materialized cuboid at day grain (day rolls up to week and month).

## Roll-Up

day -> month, with subtotals per month and a grand total (ROLLUP). Fraud rate by month and card network.

Query: `sql/olap/01_rollup_month_network.sql` — 31 rows (first 12 shown; full result in `olap/01_rollup_month_network.csv`).

| month_num | card_network | transactions | fraud_rate_pct | amount_total |
|---|---|---|---|---|
| 1 | (all networks) | 5176 | 3.79 | 464738 |
| 1 | american express | 97 | 0.0 | 6994 |
| 1 | discover | 85 | 14.12 | 6987 |
| 1 | mastercard | 1668 | 3.54 | 150611 |
| 1 | visa | 3326 | 3.76 | 300147 |
| 2 | (all networks) | 8299 | 3.41 | 734496 |
| 2 | american express | 204 | 5.88 | 18686 |
| 2 | discover | 157 | 0.0 | 13289 |
| 2 | mastercard | 2609 | 2.3 | 237116 |
| 2 | visa | 5329 | 3.96 | 465405 |
| 3 | (all networks) | 8315 | 6.36 | 700629 |
| 3 | american express | 169 | 14.2 | 14404 |

## Drill-Down

start at the month x product cell with the highest fraud rate (at least 500 transactions), then drill from month to week to day inside it.

Query: `sql/olap/02_drilldown_worst_month.sql` — 35 rows (first 12 shown; full result in `olap/02_drilldown_worst_month.csv`).

| level | month_num | product_code | period | transactions | fraud_rate_pct |
|---|---|---|---|---|---|
| week | 1 | C | 0 | 30 | 6.67 |
| week | 1 | C | 1 | 81 | 9.88 |
| week | 1 | C | 2 | 151 | 15.23 |
| week | 1 | C | 3 | 207 | 24.64 |
| week | 1 | C | 4 | 92 | 7.61 |
| day | 1 | C | 2 | 4 | 0.0 |
| day | 1 | C | 3 | 5 | 0.0 |
| day | 1 | C | 4 | 4 | 0.0 |
| day | 1 | C | 5 | 5 | 0.0 |
| day | 1 | C | 6 | 12 | 16.67 |
| day | 1 | C | 7 | 7 | 0.0 |
| day | 1 | C | 8 | 6 | 0.0 |

## Slice

fix one dimension (product_code = 'W', the largest product line) and look at the remaining cube by week.

Query: `sql/olap/03_slice_product_w.sql` — 27 rows (first 12 shown; full result in `olap/03_slice_product_w.csv`).

| week_num | split | transactions | fraud_rate_pct | avg_amount |
|---|---|---|---|---|
| 0 | train | 237 | 0.84 | 76.15 |
| 1 | train | 715 | 1.12 | 75.26 |
| 2 | train | 889 | 4.27 | 74.78 |
| 3 | train | 1100 | 1.09 | 105.06 |
| 4 | train | 1224 | 1.55 | 103.7 |
| 5 | train | 1277 | 1.41 | 107.58 |
| 6 | train | 1298 | 0.54 | 81.98 |
| 7 | train | 1495 | 3.75 | 79.93 |
| 8 | train | 1459 | 1.3 | 84.11 |
| 9 | train | 1579 | 8.61 | 85.22 |
| 10 | train | 1608 | 6.84 | 85.5 |
| 11 | train | 1482 | 6.75 | 87.1 |

## Dice

restrict several dimensions at once (credit cards on mobile devices, Google or anonymous e-mail) and compare the sub-cube across splits.

Query: `sql/olap/04_dice_mobile_credit.sql` — 8 rows (first 12 shown; full result in `olap/04_dice_mobile_credit.csv`).

| split | email_provider | transactions | fraud_rate_pct |
|---|---|---|---|
| train | anonymous | 53 | 60.38 |
| train | google | 210 | 25.71 |
| val | anonymous | 22 | 0.0 |
| val | google | 109 | 44.95 |
| test | anonymous | 31 | 0.0 |
| test | google | 224 | 17.86 |
| holdout | anonymous | 8 | 0.0 |
| holdout | google | 86 | 0.0 |

## Cube

all combinations of product x device type in the train period, including the marginal totals (pivot-style view).

Query: `sql/olap/05_cube_product_device.sql` — 24 rows (first 12 shown; full result in `olap/05_cube_product_device.csv`).

| product_code | device_type | transactions | fraud_rate_pct |
|---|---|---|---|
| (all) | (all) | 22056 | 4.64 |
| (all) | desktop | 2333 | 8.66 |
| (all) | mobile | 1785 | 20.39 |
| (all) | none | 17938 | 2.55 |
| C | (all) | 2345 | 11.94 |
| C | desktop | 358 | 25.14 |
| C | mobile | 175 | 21.71 |
| C | none | 1812 | 8.39 |
| H | (all) | 1333 | 2.63 |
| H | desktop | 142 | 0.0 |
| H | mobile | 94 | 0.0 |
| H | none | 1097 | 3.19 |

## Drift Alarms

weeks after the train period where any attribute's PSI crosses the moderate-shift threshold (0.10).

Query: `sql/olap/06_drift_alarms.sql` — 11 rows (first 12 shown; full result in `olap/06_drift_alarms.csv`).

| week_num | split | attribute | psi | week_rows |
|---|---|---|---|---|
| 18 | test | product_code | 0.109 | 2326 |
| 19 | test | product_code | 0.144 | 1954 |
| 21 | test | product_code | 0.208 | 2093 |
| 22 | test | product_code | 0.172 | 2373 |
| 22 | test | device_type | 0.109 | 2373 |
| 23 | test | product_code | 0.191 | 2287 |
| 24 | holdout | product_code | 0.175 | 2141 |
| 24 | holdout | device_type | 0.115 | 2141 |
| 25 | holdout | product_code | 0.261 | 1870 |
| 26 | holdout | product_code | 0.179 | 221 |
| 26 | holdout | device_type | 0.131 | 221 |

## Drift summary (weeks after the train period)

PSI compares each week's distribution of an attribute with the train period. Alarm threshold: PSI ≥ 0.1. `max_psi_within_train` is the noise level inside the reference period itself.

| attribute | max_psi | mean_psi | weeks_alarmed | first_alarm_week | max_psi_within_train |
|---|---|---|---|---|---|
| product_code | 0.261 | 0.114 | 8 | 18 | 0.086 |
| device_type | 0.131 | 0.077 | 3 | 22 | 0.09 |
| email_provider | 0.067 | 0.029 | 0 |  | 0.203 |
| amount_bucket | 0.029 | 0.012 | 0 |  | 0.051 |
| card_network | 0.028 | 0.006 | 0 |  | 0.035 |
| card_type | 0.006 | 0.002 | 0 |  | 0.004 |

## Figures

- `figures/weekly_volume_fraud_rate.png`
- `figures/drift_psi_heatmap.png`
