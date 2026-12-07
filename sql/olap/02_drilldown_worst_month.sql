-- DRILL-DOWN: start at the month x product cell with the highest fraud rate
-- (at least 500 transactions), then drill from month to week to day inside it.
WITH worst AS (
    SELECT month_num, product_code
    FROM dw.mv_cube_daily
    GROUP BY month_num, product_code
    HAVING sum(txn_count) >= 500
    ORDER BY sum(fraud_count)::float8 / sum(txn_count) DESC
    LIMIT 1
)
SELECT 'week' AS level, c.month_num, c.product_code, c.week_num AS period,
       sum(c.txn_count) AS transactions,
       round(100.0 * sum(c.fraud_count) / sum(c.txn_count), 2) AS fraud_rate_pct
FROM dw.mv_cube_daily c JOIN worst w USING (month_num, product_code)
GROUP BY c.month_num, c.product_code, c.week_num
UNION ALL
SELECT 'day', c.month_num, c.product_code, c.day_num,
       sum(c.txn_count), round(100.0 * sum(c.fraud_count) / sum(c.txn_count), 2)
FROM dw.mv_cube_daily c JOIN worst w USING (month_num, product_code)
GROUP BY c.month_num, c.product_code, c.day_num
ORDER BY level DESC, period;
