-- Two schemas: `staging` holds raw and cleaned copies of the source files,
-- `dw` holds the star schema that analysis and mining read from.
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS dw;
