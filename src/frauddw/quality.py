"""Data-quality report: reconcile the warehouse against the staged source files."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import resolve
from .db import DB

log = logging.getLogger(__name__)

DIMENSIONS = {
    "dim_card": ("card_key", "card_key"),
    "dim_address": ("address_key", "address_key"),
    "dim_product": ("product_key", "product_key"),
    "dim_email (purchaser)": ("email_key", "purchaser_email_key"),
    "dim_email (recipient)": ("email_key", "recipient_email_key"),
    "dim_device": ("device_key", "device_key"),
}


@dataclass
class Check:
    name: str
    expected: str
    actual: str
    status: str  # PASS | FAIL | INFO


def _num(db: DB, sql: str) -> float:
    v = db.scalar(sql)
    return float(v) if v is not None else 0.0


def run_checks(db: DB) -> list[Check]:
    checks: list[Check] = []

    def equal(name, a_sql, b_sql, tol=0.0):
        a, b = _num(db, a_sql), _num(db, b_sql)
        ok = abs(a - b) <= tol
        checks.append(Check(name, f"{a:,.4f}".rstrip("0").rstrip("."), f"{b:,.4f}".rstrip("0").rstrip("."),
                            "PASS" if ok else "FAIL"))

    equal("Row count: source vs fact",
          "SELECT count(*) FROM staging.train_transaction", "SELECT count(*) FROM dw.fact_transaction")
    equal("Duplicate transaction IDs in source",
          "SELECT 0", "SELECT count(*) - count(DISTINCT transactionid) FROM staging.train_transaction")
    equal("Fraud count: source vs fact",
          "SELECT sum(isfraud::int) FROM staging.train_transaction", "SELECT sum(is_fraud) FROM dw.fact_transaction")
    equal("Amount total: source vs fact",
          "SELECT round(sum(transactionamt::numeric), 2) FROM staging.train_transaction",
          "SELECT round(sum(transaction_amt), 2) FROM dw.fact_transaction", tol=0.01)
    equal("Identity rows: source vs facts with a device",
          "SELECT count(*) FROM staging.train_identity i "
          "WHERE EXISTS (SELECT 1 FROM staging.train_transaction t WHERE t.transactionid = i.transactionid)",
          "SELECT count(*) FROM dw.fact_transaction WHERE device_key <> 0")
    equal("Feature table rows vs fact rows",
          "SELECT count(*) FROM dw.fact_transaction", "SELECT count(*) FROM dw.fact_transaction_features")
    equal("Days in range with no transactions",
          "SELECT 0", "SELECT count(*) FROM dw.dim_date d WHERE NOT EXISTS "
                      "(SELECT 1 FROM dw.fact_transaction f WHERE f.date_key = d.date_key)")
    equal("Facts with unknown card or product",
          "SELECT 0", "SELECT count(*) FROM dw.fact_transaction WHERE card_key = 0 OR product_key = 0")

    for label, (_, fk) in DIMENSIONS.items():
        share = _num(db, f"SELECT avg((({fk}) = 0)::int) FROM dw.fact_transaction")
        checks.append(Check(f"Share of facts using Unknown member: {label}", "informational",
                            f"{share:.1%}", "INFO"))
    return checks


def split_summary(db: DB) -> pd.DataFrame:
    return db.query_df("""
        SELECT d.split, min(d.full_date) AS first_date, max(d.full_date) AS last_date,
               count(*) AS transactions, round(avg(f.is_fraud) * 100, 2) AS fraud_rate_pct
        FROM dw.fact_transaction f JOIN dw.dim_date d USING (date_key)
        GROUP BY d.split
        ORDER BY min(d.day_num)""")


def table_sizes(db: DB) -> pd.DataFrame:
    tables = ["fact_transaction", "fact_transaction_features", "dim_date", "dim_card", "dim_address",
              "dim_product", "dim_email", "dim_device"]
    sql = " UNION ALL ".join(f"SELECT '{t}' AS table_name, count(*) AS rows FROM dw.{t}" for t in tables)
    return db.query_df(sql)


def null_profile(db: DB) -> pd.DataFrame:
    """Null rate of every source column (transaction and identity files)."""
    frames = []
    for table in ("train_transaction", "train_identity"):
        cols = db.query_df(f"""SELECT column_name FROM information_schema.columns
                               WHERE table_schema='staging' AND table_name='{table}'
                               ORDER BY ordinal_position""")["column_name"].tolist()
        exprs = ", ".join(f"avg(({c} IS NULL)::int) AS {c}" for c in cols)
        row = db.query_df(f"SELECT {exprs} FROM staging.{table}")
        frames.append(pd.DataFrame({"source_table": table, "column": cols,
                                    "null_rate": row.iloc[0].to_numpy(dtype=float)}))
    return pd.concat(frames, ignore_index=True)


def _md_table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]

    def fmt(v):
        if v is None or (isinstance(v, float) and v != v) or v is pd.NA:
            return ""
        return str(v)

    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def write_report(cfg: dict) -> Path:
    db = DB.from_config(cfg)
    out = resolve(cfg["reports"]["dir"])
    out.mkdir(parents=True, exist_ok=True)
    checks = run_checks(db)
    nulls = null_profile(db)
    nulls.to_csv(out / "data_quality_null_profile.csv", index=False)

    bands = pd.cut(nulls["null_rate"], [-0.001, 0, 0.25, 0.5, 0.75, 0.999, 1.0],
                   labels=["0%", "0-25%", "25-50%", "50-75%", "75-99.9%", "100%"])
    band_counts = bands.value_counts().reindex(bands.cat.categories).rename_axis("null rate").reset_index(name="columns")
    worst = nulls.sort_values("null_rate", ascending=False).head(15).copy()
    worst["null_rate"] = (worst["null_rate"] * 100).round(1).astype(str) + "%"

    check_df = pd.DataFrame([c.__dict__ for c in checks]).rename(columns=str.capitalize)
    n_fail = sum(c.status == "FAIL" for c in checks)
    md = [
        "# Data-quality report",
        "",
        f"Source: `{cfg['data']['raw_dir']}` ({cfg['data']['source']}). Database: `{db.dbname}`.",
        "",
        f"**{len(checks) - n_fail - sum(c.status == 'INFO' for c in checks)} checks passed, {n_fail} failed.**",
        "",
        "## Reconciliation checks",
        "",
        _md_table(check_df),
        "",
        "## Rows per split (from dim_date)",
        "",
        _md_table(split_summary(db)),
        "",
        "## Table sizes",
        "",
        _md_table(table_sizes(db)),
        "",
        "## Missing values in the source columns",
        "",
        _md_table(band_counts),
        "",
        "Columns with the most missing values:",
        "",
        _md_table(worst[["source_table", "column", "null_rate"]]),
        "",
        "Full profile: `data_quality_null_profile.csv`.",
        "",
    ]
    path = out / "data_quality.md"
    path.write_text("\n".join(md))
    log.info("Data-quality report: %d failed checks -> %s", n_fail, path)
    if n_fail:
        log.warning("Data-quality checks failed: %s", [c.name for c in checks if c.status == "FAIL"])
    return path
