-- SLICE: fix one dimension (product_code = 'W', the largest product line)
-- and look at the remaining cube by week.
SELECT week_num, min(split) AS split,
       sum(txn_count) AS transactions,
       round(100.0 * sum(fraud_count) / sum(txn_count), 2) AS fraud_rate_pct,
       round((sum(amount_sum) / sum(txn_count))::numeric, 2) AS avg_amount
FROM dw.mv_cube_daily
WHERE product_code = 'W'
GROUP BY week_num
ORDER BY week_num;
