-- DICE: restrict several dimensions at once (credit cards on mobile devices,
-- Google or anonymous e-mail) and compare the sub-cube across splits.
SELECT split, email_provider,
       sum(txn_count) AS transactions,
       round(100.0 * sum(fraud_count) / sum(txn_count), 2) AS fraud_rate_pct
FROM dw.mv_cube_daily
WHERE card_type = 'credit'
  AND device_type = 'mobile'
  AND email_provider IN ('google', 'anonymous')
GROUP BY split, email_provider
ORDER BY CASE split WHEN 'train' THEN 1 WHEN 'val' THEN 2 WHEN 'test' THEN 3 ELSE 4 END, email_provider;
