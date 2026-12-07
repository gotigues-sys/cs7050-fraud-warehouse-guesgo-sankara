"""Milestone 2a: OLAP views, example OLAP operations and PSI drift monitoring."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .config import PROJECT_ROOT, resolve  # noqa: E402
from .db import DB  # noqa: E402
from .quality import _md_table  # noqa: E402

log = logging.getLogger(__name__)
SQL_DIR = PROJECT_ROOT / "sql"
SPLIT_COLORS = {"train": "#4C72B0", "val": "#55A868", "test": "#DD8452", "holdout": "#8172B3"}

# attribute name -> column of dw.v_txn
ATTRIBUTE_COLUMNS = {
    "card_network": "t.card_network", "card_type": "t.card_type", "product_code": "t.product_code",
    "device_type": "t.device_type", "email_provider": "t.email_provider",
    "amount_bucket": "t.amount_bucket::text", "os_family": "t.os_family",
    "browser_family": "t.browser_family", "manufacturer": "t.manufacturer",
}


def attribute_values_sql(attributes: list[str]) -> str:
    unknown = set(attributes) - ATTRIBUTE_COLUMNS.keys()
    if unknown:
        raise ValueError(f"Unknown drift attributes: {sorted(unknown)}")
    return ", ".join(f"('{a}', {ATTRIBUTE_COLUMNS[a]})" for a in attributes)


def build(cfg: dict) -> DB:
    db = DB.from_config(cfg)
    d = cfg["drift"]
    db.run_file(SQL_DIR / "50_olap_views.sql", {"n_buckets": d["amount_buckets"]})
    db.run_file(SQL_DIR / "60_drift.sql", {"attribute_values": attribute_values_sql(d["attributes"]),
                                           "eps": d["epsilon"]})
    return db


def run_examples(db: DB, out_dir: Path) -> list[tuple[str, str, str, pd.DataFrame]]:
    results = []
    for path in sorted((SQL_DIR / "olap").glob("*.sql")):
        sql = path.read_text()
        df = db.query_df("\n".join(l for l in sql.splitlines() if not l.strip().startswith("--")))
        df.to_csv(out_dir / f"{path.stem}.csv", index=False)
        comment = []
        for line in sql.splitlines():
            if not line.startswith("--"):
                break
            comment.append(line.lstrip("- ").strip())
        title, _, desc = " ".join(comment).partition(": ")
        for c in df.columns:  # integers come back as floats when the column has NULLs
            if df[c].dtype.kind == "f" and df[c].dropna().apply(float.is_integer).all():
                df[c] = df[c].astype("Int64")
        results.append((path.stem, title or path.stem, desc, df))
    return results


def plot_weekly(db: DB, fig_dir: Path) -> Path:
    df = db.query_df("""
        SELECT week_num, min(split) AS split, sum(txn_count) AS txns, sum(fraud_count) AS frauds
        FROM dw.mv_cube_daily GROUP BY week_num ORDER BY week_num""")
    df["fraud_rate"] = 100 * df["frauds"] / df["txns"]
    fig, ax1 = plt.subplots(figsize=(9, 3.8))
    ax1.bar(df["week_num"], df["txns"], color=[SPLIT_COLORS.get(s, "grey") for s in df["split"]], alpha=0.55)
    ax1.set_xlabel("Week")
    ax1.set_ylabel("Transactions")
    ax2 = ax1.twinx()
    ax2.plot(df["week_num"], df["fraud_rate"], color="black", marker="o", ms=3, lw=1.5)
    ax2.set_ylabel("Fraud rate (%)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.55) for c in SPLIT_COLORS.values()]
    ax1.legend(handles + [plt.Line2D([], [], color="black", marker="o")],
               list(SPLIT_COLORS) + ["fraud rate"], loc="upper left", fontsize=8, ncol=5, frameon=False)
    ax1.set_title("Weekly volume (bars, coloured by split) and fraud rate")
    fig.tight_layout()
    path = fig_dir / "weekly_volume_fraud_rate.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_psi(psi: pd.DataFrame, threshold: float, fig_dir: Path) -> Path:
    pivot = psi.pivot(index="attribute", columns="week_num", values="psi")
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(pivot) + 1.6))
    vmax = max(0.25, float(np.nanmax(pivot.to_numpy())))
    im = ax.imshow(pivot.to_numpy(), aspect="auto", cmap="Reds", vmin=0, vmax=vmax)
    ax.set_yticks(range(len(pivot)), pivot.index)
    ax.set_xticks(range(0, len(pivot.columns), 2), pivot.columns[::2])
    ax.set_xlabel("Week")
    for (i, j), v in np.ndenumerate(pivot.to_numpy()):
        if v >= threshold:
            ax.text(j, i, "•", ha="center", va="center", color="black", fontsize=8)
    train_weeks = psi.loc[psi["split"] == "train", "week_num"]
    if len(train_weeks):
        x = list(pivot.columns).index(train_weeks.max()) + 0.5
        ax.axvline(x, color="black", lw=1, ls="--")
        ax.text(x + 0.3, len(pivot) - 0.55, "end of train \u2192", fontsize=8, va="bottom")
    fig.colorbar(im, ax=ax, label="PSI vs train period")
    ax.set_title(f"Weekly drift by attribute (dot = PSI ≥ {threshold})")
    fig.tight_layout()
    path = fig_dir / "drift_psi_heatmap.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def run(cfg: dict) -> Path:
    out_dir = resolve(cfg["reports"]["dir"]) / "olap"
    fig_dir = resolve(cfg["reports"]["figures_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)
    db = build(cfg)
    examples = run_examples(db, out_dir)

    threshold = cfg["drift"]["alarm_threshold"]
    psi = db.query_df("SELECT week_num, split, attribute, psi, week_rows FROM dw.mv_drift_psi ORDER BY 1, 3")
    psi.to_csv(out_dir / "drift_psi.csv", index=False)
    post = psi[psi["split"] != "train"]
    summary = (post.groupby("attribute")
               .agg(max_psi=("psi", "max"), mean_psi=("psi", "mean"),
                    weeks_alarmed=("psi", lambda s: int((s >= threshold).sum())),
                    first_alarm_week=("week_num", lambda w: (w[post.loc[w.index, "psi"] >= threshold].min()
                                                             if (post.loc[w.index, "psi"] >= threshold).any()
                                                             else None)))
               .reset_index().sort_values("max_psi", ascending=False))
    summary[["max_psi", "mean_psi"]] = summary[["max_psi", "mean_psi"]].round(3)
    summary["first_alarm_week"] = summary["first_alarm_week"].astype("Int64")
    train_max = psi[psi["split"] == "train"].groupby("attribute")["psi"].max().round(3)
    summary["max_psi_within_train"] = summary["attribute"].map(train_max)
    summary.to_csv(out_dir / "drift_summary.csv", index=False)

    figs = [plot_weekly(db, fig_dir), plot_psi(psi, threshold, fig_dir)]

    md = ["# OLAP operations and drift monitoring", "",
          "All queries run against `dw.mv_cube_daily`, a materialized cuboid at day grain "
          "(day rolls up to week and month).", ""]
    for stem, title, desc, df in examples:
        md += [f"## {title.title()}", "", desc, "", f"Query: `sql/olap/{stem}.sql` — {len(df)} rows "
               f"(first 12 shown; full result in `olap/{stem}.csv`).", "", _md_table(df.head(12)), ""]
    md += ["## Drift summary (weeks after the train period)", "",
           f"PSI compares each week's distribution of an attribute with the train period. "
           f"Alarm threshold: PSI ≥ {threshold}. `max_psi_within_train` is the noise level "
           "inside the reference period itself.", "", _md_table(summary), ""]
    md += ["## Figures", ""] + [f"- `{p.relative_to(resolve(cfg['reports']['dir']))}`" for p in figs] + [""]
    path = out_dir / "olap_report.md"
    path.write_text("\n".join(md))
    log.info("OLAP report -> %s", path)
    return path
