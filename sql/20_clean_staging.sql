-- Transform: cast and clean the raw text staging tables into one typed table,
-- and compute the natural keys used to look up dimension members.
-- Raw staging column names are the CSV headers in lower case.

DROP TABLE IF EXISTS staging.txn_clean;

CREATE TABLE staging.txn_clean AS
WITH typed AS (
    SELECT
        t.transactionid::bigint                         AS transaction_id,
        t.transactiondt::bigint                         AS transaction_dt,
        (t.transactiondt::bigint / 86400)::int          AS day_num,
        t.transactionamt::numeric(14, 4)                AS amt,
        t.isfraud::smallint                             AS is_fraud,
        nullif(trim(t.productcd), '')                   AS product_code,
        t.card1::numeric::int                           AS card1,
        t.card2::numeric::int                           AS card2,
        t.card3::numeric::int                           AS card3,
        lower(nullif(trim(t.card4), ''))                AS card_network,
        t.card5::numeric::int                           AS card5,
        lower(nullif(trim(t.card6), ''))                AS card_type,
        t.addr1::numeric::int                           AS addr1,
        t.addr2::numeric::int                           AS addr2,
        t.dist1::real                                   AS dist1,
        t.dist2::real                                   AS dist2,
        lower(nullif(trim(t.p_emaildomain), ''))        AS p_email,
        lower(nullif(trim(t.r_emaildomain), ''))        AS r_email,
        t.d1::numeric                                   AS d1,
        nullif(trim(i.devicetype), '')                  AS device_type,
        nullif(trim(i.deviceinfo), '')                  AS device_info,
        nullif(trim(i.id_30), '')                       AS os_raw,
        nullif(trim(i.id_31), '')                       AS browser_raw,
        (i.transactionid IS NOT NULL)                   AS has_identity
    FROM staging.train_transaction t
    LEFT JOIN staging.train_identity i ON i.transactionid = t.transactionid
)
SELECT
    typed.*,
    concat_ws('|', coalesce(card1::text, '~'), coalesce(card2::text, '~'), coalesce(card3::text, '~'),
                   coalesce(card_network, '~'), coalesce(card5::text, '~'), coalesce(card_type, '~'))
        AS card_nk,
    CASE WHEN addr1 IS NULL AND addr2 IS NULL THEN NULL
         ELSE concat_ws('|', coalesce(addr1::text, '~'), coalesce(addr2::text, '~')) END
        AS addr_nk,
    CASE WHEN NOT has_identity THEN NULL
         ELSE concat_ws('|', coalesce(device_type, '~'), coalesce(device_info, '~'),
                             coalesce(os_raw, '~'), coalesce(browser_raw, '~')) END
        AS device_nk,
    card1::text || '_' || coalesce(addr1::text, 'NA') || '_'
        || coalesce((day_num - floor(d1))::int::text, 'NA')
        AS card_uid
FROM typed;

CREATE INDEX ON staging.txn_clean (transaction_id);
ANALYZE staging.txn_clean;
