-- Load the dimensions from the cleaned staging table.
-- psql variables (set by the ETL script):
--   :'start_date'    reference date for TransactionDT, e.g. 2017-11-30
--   :train_end       first day_num of the validation period
--   :val_end         first day_num of the test period
--   :holdout_start   first day_num of the holdout period
-- dim_device is loaded separately from the device normaliser's CSV.

-- ---------- dim_date: one row per calendar day in the data range ----------
INSERT INTO dw.dim_date
SELECT
    to_char(d.full_date, 'YYYYMMDD')::int                    AS date_key,
    d.day_num,
    d.full_date,
    extract(year FROM d.full_date)::smallint,
    extract(month FROM d.full_date)::smallint,
    trim(to_char(d.full_date, 'Month')),
    extract(week FROM d.full_date)::smallint,
    d.day_num / 7                                            AS week_num,
    dense_rank() OVER (ORDER BY date_trunc('month', d.full_date))::int AS month_num,
    extract(isodow FROM d.full_date)::smallint,
    extract(isodow FROM d.full_date) IN (6, 7),
    (extract(month FROM d.full_date) = 12 AND extract(day FROM d.full_date) >= 15)
        OR (extract(month FROM d.full_date) = 1 AND extract(day FROM d.full_date) <= 5),
    CASE WHEN d.day_num < :train_end THEN 'train'
         WHEN d.day_num < :val_end THEN 'val'
         WHEN d.day_num < :holdout_start THEN 'test'
         ELSE 'holdout' END
FROM (
    SELECT g AS day_num, (:'start_date'::date + g) AS full_date
    FROM generate_series((SELECT min(day_num) FROM staging.txn_clean),
                         (SELECT max(day_num) FROM staging.txn_clean)) AS g
) d;

-- ---------- dim_product ----------
INSERT INTO dw.dim_product (product_code)
SELECT DISTINCT product_code FROM staging.txn_clean WHERE product_code IS NOT NULL ORDER BY 1;

-- ---------- dim_card ----------
INSERT INTO dw.dim_card (natural_key, card1, card2, card3, card_network, card5, card_type)
SELECT DISTINCT card_nk, card1, card2, card3, card_network, card5, card_type
FROM staging.txn_clean
ORDER BY card_nk;

-- ---------- dim_address ----------
INSERT INTO dw.dim_address (natural_key, addr1, addr2)
SELECT DISTINCT addr_nk, addr1, addr2
FROM staging.txn_clean
WHERE addr_nk IS NOT NULL
ORDER BY addr_nk;

-- ---------- dim_email (role-playing: purchaser and recipient) ----------
INSERT INTO dw.dim_email (domain, provider, tld, is_anonymous)
SELECT domain,
       CASE
           WHEN domain = 'anonymous.com'                                       THEN 'anonymous'
           WHEN domain LIKE 'gmail%'                                           THEN 'google'
           WHEN domain ~ '^(yahoo|ymail|rocketmail)'                           THEN 'yahoo'
           WHEN domain ~ '^(hotmail|outlook|live|msn)'                         THEN 'microsoft'
           WHEN domain IN ('icloud.com', 'me.com', 'mac.com')                  THEN 'apple'
           WHEN domain ~ '^(aol|aim)'                                          THEN 'aol'
           WHEN domain ~ '^(protonmail)'                                       THEN 'privacy'
           WHEN domain ~ '^(comcast|att|verizon|charter|cox|sbcglobal|bellsouth|earthlink|optonline|frontier|centurylink|windstream|twc|roadrunner|cfl|suddenlink|frontiernet|netzero|juno|q\.com|embarqmail|prodigy|servicios-ta|cableone)'
                                                                               THEN 'isp'
           ELSE 'other'
       END,
       nullif(regexp_replace(domain, '^[^.]+\.?', ''), ''),
       domain = 'anonymous.com'
FROM (
    SELECT p_email AS domain FROM staging.txn_clean WHERE p_email IS NOT NULL
    UNION
    SELECT r_email FROM staging.txn_clean WHERE r_email IS NOT NULL
) d
ORDER BY domain;
