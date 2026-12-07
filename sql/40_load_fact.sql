-- Load the fact table by looking up each transaction's dimension members.
-- Missing members map to the Unknown row (key 0); the data-quality report counts them.

TRUNCATE dw.fact_transaction;

INSERT INTO dw.fact_transaction
SELECT
    s.transaction_id,
    d.date_key,
    s.transaction_dt,
    coalesce(c.card_key, 0),
    coalesce(a.address_key, 0),
    coalesce(p.product_key, 0),
    coalesce(pe.email_key, 0),
    coalesce(re.email_key, 0),
    coalesce(dv.device_key, 0),
    s.card_uid,
    s.amt,
    s.dist1,
    s.dist2,
    s.is_fraud
FROM staging.txn_clean s
JOIN      dw.dim_date    d  ON d.day_num      = s.day_num
LEFT JOIN dw.dim_card    c  ON c.natural_key  = s.card_nk
LEFT JOIN dw.dim_address a  ON a.natural_key  = s.addr_nk
LEFT JOIN dw.dim_product p  ON p.product_code = s.product_code
LEFT JOIN dw.dim_email   pe ON pe.domain      = s.p_email
LEFT JOIN dw.dim_email   re ON re.domain      = s.r_email
LEFT JOIN dw.dim_device  dv ON dv.natural_key = s.device_nk;

-- Indexes for the OLAP and mining queries.
CREATE INDEX IF NOT EXISTS fact_txn_date_idx    ON dw.fact_transaction (date_key);
CREATE INDEX IF NOT EXISTS fact_txn_card_idx    ON dw.fact_transaction (card_key);
CREATE INDEX IF NOT EXISTS fact_txn_product_idx ON dw.fact_transaction (product_key);
CREATE INDEX IF NOT EXISTS fact_txn_device_idx  ON dw.fact_transaction (device_key);
CREATE INDEX IF NOT EXISTS fact_txn_pemail_idx  ON dw.fact_transaction (purchaser_email_key);
CREATE INDEX IF NOT EXISTS fact_txn_uid_idx     ON dw.fact_transaction (card_uid);
ANALYZE dw.fact_transaction;
