-- Star schema for card-not-present transactions.
-- Grain of the fact table: one row per transaction.
-- Every dimension has an "Unknown" member with key 0, so fact foreign keys are never NULL.

DROP TABLE IF EXISTS dw.fact_transaction_features CASCADE;
DROP TABLE IF EXISTS dw.fact_transaction CASCADE;
DROP TABLE IF EXISTS dw.dim_date, dw.dim_card, dw.dim_address, dw.dim_product,
                     dw.dim_email, dw.dim_device CASCADE;

-- Date dimension. `split` is the train/validation/test/holdout flag, so every
-- chronological split in the project is a join on this table.
CREATE TABLE dw.dim_date (
    date_key          integer PRIMARY KEY,          -- yyyymmdd
    day_num           integer NOT NULL UNIQUE,      -- TransactionDT / 86400
    full_date         date    NOT NULL,
    year              smallint NOT NULL,
    month             smallint NOT NULL,
    month_name        text     NOT NULL,
    iso_week          smallint NOT NULL,
    week_num          integer  NOT NULL,            -- project week (day_num / 7)
    month_num         integer  NOT NULL,            -- project month, 1 = first month in the data
    day_of_week       smallint NOT NULL,            -- 1 = Monday ... 7 = Sunday
    is_weekend        boolean  NOT NULL,
    is_holiday_season boolean  NOT NULL,            -- Dec 15 - Jan 5
    split             text     NOT NULL CHECK (split IN ('train', 'val', 'test', 'holdout'))
);

CREATE TABLE dw.dim_card (
    card_key      serial PRIMARY KEY,
    natural_key   text NOT NULL UNIQUE,             -- card1..card6 joined with '|'
    card1         integer,                          -- anonymised card/issuer identifier
    card2         integer,
    card3         integer,
    card_network  text,                             -- card4: visa, mastercard, ...
    card5         integer,
    card_type     text                              -- card6: debit, credit, ...
);

CREATE TABLE dw.dim_address (
    address_key   serial PRIMARY KEY,
    natural_key   text NOT NULL UNIQUE,
    addr1         integer,                          -- billing region
    addr2         integer                           -- billing country
);

CREATE TABLE dw.dim_product (
    product_key   serial PRIMARY KEY,
    product_code  text NOT NULL UNIQUE
);

-- Role-playing dimension: used for both purchaser and recipient e-mail domains.
CREATE TABLE dw.dim_email (
    email_key     serial PRIMARY KEY,
    domain        text NOT NULL UNIQUE,
    provider      text NOT NULL,                    -- google, microsoft, yahoo, apple, isp, ...
    tld           text,
    is_anonymous  boolean NOT NULL
);

-- Device dimension. Raw strings are kept; conformed attributes come from the
-- rule-based normaliser (src/frauddw/device_rules.py).
CREATE TABLE dw.dim_device (
    device_key          serial PRIMARY KEY,
    natural_key         text NOT NULL UNIQUE,
    device_type         text,
    device_info_raw     text,
    os_raw              text,
    browser_raw         text,
    manufacturer        text,
    device_model        text,
    os_family           text,
    os_version          text,
    browser_family      text,
    browser_version     text,
    conform_method      text,                       -- how the attributes were derived ('rule')
    conform_confidence  real
);

INSERT INTO dw.dim_card    (card_key, natural_key) VALUES (0, 'Unknown');
INSERT INTO dw.dim_address (address_key, natural_key) VALUES (0, 'Unknown');
INSERT INTO dw.dim_product (product_key, product_code) VALUES (0, 'Unknown');
INSERT INTO dw.dim_email   (email_key, domain, provider, is_anonymous) VALUES (0, 'Unknown', 'unknown', false);
INSERT INTO dw.dim_device  (device_key, natural_key, device_type, manufacturer, os_family, browser_family, conform_method)
     VALUES (0, 'Unknown', 'unknown', 'Unknown', 'Unknown', 'Unknown', 'none');

CREATE TABLE dw.fact_transaction (
    transaction_id       bigint PRIMARY KEY,
    date_key             integer NOT NULL REFERENCES dw.dim_date (date_key),
    transaction_dt       bigint  NOT NULL,          -- seconds from the reference point
    card_key             integer NOT NULL REFERENCES dw.dim_card (card_key),
    address_key          integer NOT NULL REFERENCES dw.dim_address (address_key),
    product_key          integer NOT NULL REFERENCES dw.dim_product (product_key),
    purchaser_email_key  integer NOT NULL REFERENCES dw.dim_email (email_key),
    recipient_email_key  integer NOT NULL REFERENCES dw.dim_email (email_key),
    device_key           integer NOT NULL REFERENCES dw.dim_device (device_key),
    card_uid             text,                      -- degenerate dimension: card1_addr1_cardstartday
    transaction_amt      numeric(14, 4) NOT NULL,
    dist1                real,
    dist2                real,
    is_fraud             smallint NOT NULL CHECK (is_fraud IN (0, 1))
);
