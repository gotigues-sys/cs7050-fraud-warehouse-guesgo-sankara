-- ROLL-UP: day -> month, with subtotals per month and a grand total (ROLLUP).
-- Fraud rate by month and card network.
SELECT coalesce(month_num::text, '(all months)') AS month_num,
       coalesce(card_network, '(all networks)')         AS card_network,
       sum(txn_count)                                    AS transactions,
       round(100.0 * sum(fraud_count) / sum(txn_count), 2) AS fraud_rate_pct,
       round(sum(amount_sum)::numeric, 0)                AS amount_total
FROM dw.mv_cube_daily
GROUP BY ROLLUP (month_num, card_network)
ORDER BY GROUPING(month_num), min(month_num), card_network NULLS FIRST;
