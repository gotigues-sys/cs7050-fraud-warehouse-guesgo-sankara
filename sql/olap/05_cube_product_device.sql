-- CUBE: all combinations of product x device type in the train period,
-- including the marginal totals (pivot-style view).
SELECT coalesce(product_code, '(all)') AS product_code,
       coalesce(device_type, '(all)')  AS device_type,
       sum(txn_count) AS transactions,
       round(100.0 * sum(fraud_count) / sum(txn_count), 2) AS fraud_rate_pct
FROM dw.mv_cube_daily
WHERE split = 'train'
GROUP BY CUBE (product_code, device_type)
ORDER BY product_code NULLS LAST, device_type NULLS LAST;
