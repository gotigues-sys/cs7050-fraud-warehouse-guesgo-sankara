-- OLAP layer: an enriched view over the star schema and a materialized daily cube.

-- Amount buckets: deciles of TransactionAmt fitted on the TRAIN period only,
-- so later periods are bucketed with boundaries that never saw them.
DROP TABLE IF EXISTS dw.ref_amount_edges CASCADE;
CREATE TABLE dw.ref_amount_edges AS
SELECT percentile_cont(
           ARRAY(SELECT generate_series(1, :n_buckets - 1)::float8 / :n_buckets)
       ) WITHIN GROUP (ORDER BY f.transaction_amt::float8) AS edges
FROM dw.fact_transaction f JOIN dw.dim_date d USING (date_key)
WHERE d.split = 'train';

-- One row per transaction with the dimension attributes analysts filter on.
CREATE OR REPLACE VIEW dw.v_txn AS
SELECT
    f.transaction_id,
    d.date_key, d.day_num, d.week_num, d.month_num, d.full_date, d.split, d.is_holiday_season,
    p.product_code,
    c.card1, coalesce(c.card_network, 'unknown')              AS card_network,
    coalesce(c.card_type, 'unknown')                          AS card_type,
    a.addr1, a.addr2,
    (f.address_key = 0)                                       AS address_missing,
    pe.domain                                                 AS p_email_domain,
    pe.provider                                               AS email_provider,
    re.provider                                               AS r_email_provider,
    CASE WHEN f.device_key = 0 THEN 'none' ELSE coalesce(dv.device_type, 'unknown') END AS device_type,
    dv.manufacturer, dv.os_family, dv.browser_family,
    (f.device_key <> 0)                                       AS has_identity,
    f.transaction_amt::float8                                 AS amount,
    width_bucket(f.transaction_amt::float8, (SELECT edges FROM dw.ref_amount_edges)) + 1 AS amount_bucket,
    f.card_uid,
    f.is_fraud
FROM dw.fact_transaction f
JOIN dw.dim_date    d  USING (date_key)
JOIN dw.dim_product p  USING (product_key)
JOIN dw.dim_card    c  USING (card_key)
JOIN dw.dim_address a  USING (address_key)
JOIN dw.dim_email   pe ON pe.email_key = f.purchaser_email_key
JOIN dw.dim_email   re ON re.email_key = f.recipient_email_key
JOIN dw.dim_device  dv USING (device_key);

-- Base cuboid at day grain. Day rolls up to both week and month, so every
-- time roll-up in the project can be answered from this view.
DROP MATERIALIZED VIEW IF EXISTS dw.mv_cube_daily CASCADE;
CREATE MATERIALIZED VIEW dw.mv_cube_daily AS
SELECT day_num, week_num, month_num, split,
       product_code, card_network, card_type, device_type, email_provider,
       count(*)            AS txn_count,
       sum(is_fraud)       AS fraud_count,
       sum(amount)         AS amount_sum
FROM dw.v_txn
GROUP BY day_num, week_num, month_num, split,
         product_code, card_network, card_type, device_type, email_provider;

CREATE INDEX ON dw.mv_cube_daily (week_num);
CREATE INDEX ON dw.mv_cube_daily (month_num);
CREATE INDEX ON dw.mv_cube_daily (product_code);
