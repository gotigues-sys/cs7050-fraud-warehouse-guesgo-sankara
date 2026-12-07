-- Drift monitoring as a cube comparison.
-- For each attribute, compare its distribution in every week with its distribution
-- in the TRAIN period using the population stability index (PSI):
--     PSI = sum over levels of (actual - expected) * ln(actual / expected)
-- psql variables:
--   :attribute_values  VALUES rows like ('card_network', t.card_network), ... (built from the config)
--   :eps               floor for empty levels

DROP MATERIALIZED VIEW IF EXISTS dw.mv_attr_weekly CASCADE;
CREATE MATERIALIZED VIEW dw.mv_attr_weekly AS
SELECT t.week_num, t.split, a.attribute, coalesce(a.level, '(missing)') AS level,
       count(*) AS n, sum(t.is_fraud) AS fraud_count
FROM dw.v_txn t
CROSS JOIN LATERAL (VALUES :attribute_values) AS a(attribute, level)
GROUP BY t.week_num, t.split, a.attribute, coalesce(a.level, '(missing)');

DROP MATERIALIZED VIEW IF EXISTS dw.mv_drift_psi CASCADE;
CREATE MATERIALIZED VIEW dw.mv_drift_psi AS
WITH base AS (               -- expected distribution: train period
    SELECT attribute, level, sum(n)::float8 / sum(sum(n)) OVER (PARTITION BY attribute) AS e
    FROM dw.mv_attr_weekly WHERE split = 'train'
    GROUP BY attribute, level
),
wk AS (                      -- actual distribution: each week (all splits)
    SELECT week_num, attribute, level, sum(n)::float8 AS n
    FROM dw.mv_attr_weekly GROUP BY week_num, attribute, level
),
wk_share AS (
    SELECT week_num, attribute, level, n / sum(n) OVER (PARTITION BY week_num, attribute) AS a,
           sum(n) OVER (PARTITION BY week_num, attribute) AS week_rows
    FROM wk
),
grid AS (                    -- every level of an attribute, for every week
    SELECT w.week_num, l.attribute, l.level
    FROM (SELECT DISTINCT week_num FROM wk) w
    CROSS JOIN (SELECT attribute, level FROM base UNION SELECT attribute, level FROM wk) l
),
week_split AS (              -- label each week with the split of most of its rows
    SELECT DISTINCT ON (week_num) week_num, split
    FROM dw.mv_attr_weekly WHERE attribute = (SELECT min(attribute) FROM dw.mv_attr_weekly)
    GROUP BY week_num, split ORDER BY week_num, sum(n) DESC
)
SELECT g.week_num, ws.split, g.attribute,
       sum(  (greatest(coalesce(s.a, 0), :eps) - greatest(coalesce(b.e, 0), :eps))
           * ln(greatest(coalesce(s.a, 0), :eps) / greatest(coalesce(b.e, 0), :eps)))  AS psi,
       max(s.week_rows)                                                               AS week_rows
FROM grid g
LEFT JOIN base b     ON b.attribute = g.attribute AND b.level = g.level
LEFT JOIN wk_share s ON s.week_num = g.week_num AND s.attribute = g.attribute AND s.level = g.level
JOIN week_split ws   ON ws.week_num = g.week_num
GROUP BY g.week_num, ws.split, g.attribute;
