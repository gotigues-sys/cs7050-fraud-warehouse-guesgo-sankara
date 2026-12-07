"""ETL: CSV files -> staging (raw text) -> cleaned staging -> star schema.

Order of steps:
  1. create schemas
  2. extract: load both CSVs into staging tables (all columns as text, names lower-cased)
  3. transform: cast/clean into staging.txn_clean and compute natural keys (SQL)
  4. create the star schema (SQL DDL)
  5. load dimensions (SQL), conform devices (Python rules) and load dim_device
  6. load the fact table and the 1:1 feature extension table
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import device_rules
from .config import PROJECT_ROOT, resolve
from .db import DB

log = logging.getLogger(__name__)
SQL_DIR = PROJECT_ROOT / "sql"

# Identity columns that hold numbers (the rest hold codes or strings).
IDENTITY_NUMERIC = {f"id_{i:02d}" for i in list(range(1, 12)) + [13, 14, 17, 18, 19, 20, 21, 22, 24, 25, 26, 32]}
# Identity columns already modelled in dim_device.
IDENTITY_IN_DEVICE = {"id_30", "id_31", "devicetype", "deviceinfo"}


@dataclass(frozen=True)
class SplitDays:
    first_day: int
    train_end: int
    val_end: int
    holdout_start: int
    last_day: int


def split_days(first_day: int, last_day: int, train_frac: float, val_frac: float,
               holdout_days: int) -> SplitDays:
    span = last_day - first_day + 1
    train_end = first_day + round(span * train_frac)
    val_end = train_end + round(span * val_frac)
    holdout_start = last_day - holdout_days + 1
    if not first_day < train_end < val_end <= holdout_start <= last_day:
        raise ValueError(f"Split fractions do not fit the day range {first_day}-{last_day}")
    return SplitDays(first_day, train_end, val_end, holdout_start, last_day)


def _ident(name: str) -> str:
    name = name.strip().lower().replace("-", "_")
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise ValueError(f"Unexpected column name in CSV header: {name!r}")
    return name


def stage_csv(db: DB, csv_path: Path, table: str) -> int:
    header = pd.read_csv(csv_path, nrows=0).columns
    cols = [_ident(c) for c in header]
    ddl = (f"DROP TABLE IF EXISTS staging.{table};\n"
           f"CREATE TABLE staging.{table} ({', '.join(f'{c} text' for c in cols)});")
    db.execute(ddl)
    db.copy_in(f"staging.{table}", csv_path, cols)
    # Statistics are needed before the staging join: without them PostgreSQL can pick a
    # nested-loop join over 590k x 144k rows, which runs for a very long time.
    db.execute(f"ANALYZE staging.{table};")
    n = int(db.scalar(f"SELECT count(*) FROM staging.{table}"))
    log.info("Staged %s rows into staging.%s", f"{n:,}", table)
    return n


def ensure_raw_data(cfg: dict) -> Path:
    raw_dir = resolve(cfg["data"]["raw_dir"])
    if not (raw_dir / "train_transaction.csv").exists():
        if cfg["data"]["source"] != "synthetic":
            raise FileNotFoundError(
                f"{raw_dir}/train_transaction.csv not found. Download the IEEE-CIS data (see README) "
                "or run with configs/synthetic.yaml.")
        from . import synthetic
        log.info("Generating synthetic data into %s", raw_dir)
        synthetic.write(raw_dir, **cfg["data"].get("synthetic", {}))
    return raw_dir


def load_devices(db: DB, out_dir: Path) -> pd.DataFrame:
    raw = db.query_df("""
        SELECT DISTINCT device_nk AS natural_key, device_type, device_info AS device_info_raw,
               os_raw, browser_raw
        FROM staging.txn_clean WHERE device_nk IS NOT NULL ORDER BY 1""")
    conformed = device_rules.conform_frame(raw)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "dim_device_rule_conformed.csv"
    conformed.to_csv(path, index=False)
    db.copy_in("dw.dim_device", path, list(conformed.columns))
    log.info("Loaded %d device members (rule-based conforming)", len(conformed))
    return conformed


def feature_table_sql(db: DB) -> str:
    cols = db.query_df("""
        SELECT table_name, column_name FROM information_schema.columns
        WHERE table_schema = 'staging' AND table_name IN ('train_transaction', 'train_identity')
        ORDER BY table_name, ordinal_position""")
    exprs = ["t.transactionid::bigint AS transaction_id"]
    for r in cols.itertuples(index=False):
        c = r.column_name
        if r.table_name == "train_transaction":
            if re.fullmatch(r"[cdv]\d+", c):
                exprs.append(f"t.{c}::real AS {c}")
            elif re.fullmatch(r"m\d", c):
                exprs.append(f"t.{c} AS {c}")
        elif c.startswith("id_") and c not in IDENTITY_IN_DEVICE:
            exprs.append(f"i.{c}::real AS {c}" if c in IDENTITY_NUMERIC else f"i.{c} AS {c}")
    select = ",\n    ".join(exprs)
    return f"""
DROP TABLE IF EXISTS dw.fact_transaction_features;
CREATE TABLE dw.fact_transaction_features AS
SELECT
    {select}
FROM staging.train_transaction t
LEFT JOIN staging.train_identity i ON i.transactionid = t.transactionid;
ALTER TABLE dw.fact_transaction_features ADD PRIMARY KEY (transaction_id);
ALTER TABLE dw.fact_transaction_features
    ADD FOREIGN KEY (transaction_id) REFERENCES dw.fact_transaction (transaction_id);
"""


def run(cfg: dict) -> SplitDays:
    t0 = time.time()
    db = DB.from_config(cfg)
    db.ensure_database()
    raw_dir = ensure_raw_data(cfg)
    db.run_file(SQL_DIR / "00_schemas.sql")

    # 1-2. extract
    stage_csv(db, raw_dir / "train_transaction.csv", "train_transaction")
    stage_csv(db, raw_dir / "train_identity.csv", "train_identity")

    # 3. transform
    db.run_file(SQL_DIR / "20_clean_staging.sql")
    first, last = (int(db.scalar(f"SELECT {f}(day_num) FROM staging.txn_clean")) for f in ("min", "max"))
    s = cfg["split"]
    days = split_days(first, last, s["train_frac"], s["val_frac"], s["holdout_days"])
    log.info("Split days: %s", days)

    # 4-5. star schema + dimensions
    db.run_file(SQL_DIR / "10_star_schema.sql")
    db.run_file(SQL_DIR / "30_load_dimensions.sql", {
        "start_date": cfg["data"]["start_date"], "train_end": days.train_end,
        "val_end": days.val_end, "holdout_start": days.holdout_start})
    load_devices(db, resolve(cfg["reports"]["dir"]) / "etl")

    # 6. facts
    db.run_file(SQL_DIR / "40_load_fact.sql")
    db.execute(feature_table_sql(db))
    log.info("ETL finished in %.1f s", time.time() - t0)
    return days
