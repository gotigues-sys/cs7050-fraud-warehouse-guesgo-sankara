"""Milestone 2b: association rules on fraudulent transactions, mined month by month.

For each month:
  1. Apriori finds itemsets that are frequent among that month's FRAUD transactions
     (items are attribute=value pairs such as product_code=C or device_type=mobile).
  2. Each frequent itemset X becomes a rule X -> fraud, scored against ALL transactions
     of the month: support, confidence P(fraud | X) and lift = confidence / base fraud rate.
  3. Rule turnover between consecutive months shows how fast fraud signatures change,
     and the lift of the first month's top rules is tracked in every later month.

Apriori is implemented here (no extra dependency) and checked against brute force in the tests.
"""

from __future__ import annotations

import itertools
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .config import resolve  # noqa: E402
from .db import DB  # noqa: E402
from .quality import _md_table  # noqa: E402

log = logging.getLogger(__name__)

ATTRIBUTE_SQL = {
    "product_code": "product_code", "card_network": "card_network", "card_type": "card_type",
    "device_type": "device_type", "os_family": "coalesce(os_family, 'none')",
    "browser_family": "coalesce(browser_family, 'none')", "manufacturer": "coalesce(manufacturer, 'none')",
    "email_provider": "email_provider", "amount_bucket": "'q' || amount_bucket",
    "has_identity": "has_identity::text", "address_missing": "address_missing::text",
}


# ---------------------------------------------------------------- Apriori
def apriori(X: np.ndarray, min_support: float, max_len: int = 3) -> dict[tuple[int, ...], float]:
    """Frequent itemsets of a boolean matrix (rows = transactions, columns = items).

    Returns {itemset (sorted column indices): support}.
    """
    n = X.shape[0]
    if n == 0:
        return {}
    X = X.astype(bool)
    support1 = X.mean(axis=0)
    frequent: dict[tuple[int, ...], float] = {(i,): float(s) for i, s in enumerate(support1) if s >= min_support}
    level = sorted(frequent)
    for k in range(2, max_len + 1):
        prev = set(level)
        candidates = set()
        for a, b in itertools.combinations(level, 2):
            if a[:-1] == b[:-1]:                      # join step: share the first k-2 items
                cand = tuple(sorted(set(a) | set(b)))
                if all(sub in prev for sub in itertools.combinations(cand, k - 1)):  # prune step
                    candidates.add(cand)
        level = []
        for cand in sorted(candidates):
            s = float(X[:, list(cand)].all(axis=1).mean())
            if s >= min_support:
                frequent[cand] = s
                level.append(cand)
        if not level:
            break
    return frequent


def one_hot(df: pd.DataFrame, attributes: list[str]) -> tuple[np.ndarray, list[str]]:
    items = []
    cols = []
    for a in attributes:
        for v in sorted(df[a].astype(str).unique()):
            items.append(f"{a}={v}")
            cols.append((df[a].astype(str) == v).to_numpy())
    return np.column_stack(cols) if cols else np.zeros((len(df), 0), bool), items


RULE_COLUMNS = ["rule", "antecedent", "length", "support", "support_in_fraud", "coverage", "confidence",
                "lift", "lift_lower", "n_covered", "n_fraud_covered", "n_fraud_cards"]


def wilson_lower(k: int, n: int, z: float = 1.96) -> float:
    """Lower bound of the Wilson score interval for a proportion k/n."""
    if n == 0:
        return 0.0
    p = k / n
    centre = p + z * z / (2 * n)
    margin = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - margin) / (1 + z * z / n)


def prune_redundant(rules: pd.DataFrame, margin: float = 1.05) -> pd.DataFrame:
    """Drop a rule if some rule with a strict subset of its antecedent has nearly the same lift."""
    lift = dict(zip(rules["antecedent"], rules["lift"]))
    keep = []
    for ante, l in zip(rules["antecedent"], rules["lift"]):
        items = ante.split(" & ")
        subs = [" & ".join(c) for k in range(1, len(items)) for c in itertools.combinations(items, k)]
        best_sub = max((lift[x] for x in subs if x in lift), default=0.0)
        keep.append(l > best_sub * margin)
    return rules.loc[np.asarray(keep, dtype=bool)]   # explicit row mask (an empty list would select columns)


def mine_month(df: pd.DataFrame, attributes: list[str], min_support: float, max_len: int,
               min_lift: float, min_fraud_cards: int = 5) -> pd.DataFrame:
    X, items = one_hot(df, attributes)
    fraud = df["is_fraud"].to_numpy() == 1
    base_rate = fraud.mean()
    cards = df["card_uid"].to_numpy() if "card_uid" in df else np.arange(len(df))
    if fraud.sum() == 0:
        return pd.DataFrame(columns=RULE_COLUMNS)
    freq = apriori(X[fraud], min_support, max_len)
    rows = []
    for itemset, sup_in_fraud in freq.items():
        attrs = [items[i].split("=")[0] for i in itemset]
        if len(set(attrs)) < len(attrs):   # two values of one attribute cannot co-occur
            continue
        covered = X[:, list(itemset)].all(axis=1)
        n_cov = int(covered.sum())
        n_both = int((covered & fraud).sum())
        conf = n_both / n_cov if n_cov else 0.0
        n_cards = len(np.unique(cards[covered & fraud]))
        if n_cards < min_fraud_cards:      # labels follow the card: one card is not a pattern
            continue
        rows.append({
            "rule": " & ".join(items[i] for i in itemset) + " -> fraud",
            "antecedent": " & ".join(items[i] for i in itemset),
            "length": len(itemset),
            "support": n_both / len(df),
            "support_in_fraud": sup_in_fraud,
            "coverage": n_cov / len(df),
            "confidence": conf,
            "lift": conf / base_rate if base_rate else np.nan,
            "lift_lower": wilson_lower(n_both, n_cov) / base_rate if base_rate else np.nan,
            "n_covered": n_cov,
            "n_fraud_covered": n_both,
            "n_fraud_cards": n_cards,
        })
    rules = pd.DataFrame(rows, columns=RULE_COLUMNS)
    if rules.empty:
        return rules
    rules = prune_redundant(rules[rules["lift"] >= min_lift])
    return rules.sort_values(["lift_lower", "support"], ascending=False).reset_index(drop=True)


def rule_lift(df: pd.DataFrame, antecedent: str) -> tuple[float, int]:
    """Lift and coverage of `antecedent -> fraud` in another period."""
    mask = np.ones(len(df), bool)
    for item in antecedent.split(" & "):
        a, v = item.split("=", 1)
        mask &= (df[a].astype(str) == v).to_numpy()
    n = int(mask.sum())
    base = df["is_fraud"].mean()
    if n == 0 or base == 0:
        return np.nan, n
    return df.loc[mask, "is_fraud"].mean() / base, n


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else np.nan


# ---------------------------------------------------------------- pipeline
def load_transactions(db: DB, attributes: list[str]) -> pd.DataFrame:
    unknown = set(attributes) - ATTRIBUTE_SQL.keys()
    if unknown:
        raise ValueError(f"Unknown association-rule attributes: {sorted(unknown)}")
    cols = ", ".join(f"{ATTRIBUTE_SQL[a]} AS {a}" for a in attributes)
    return db.query_df(f"SELECT month_num, split, is_fraud, card_uid, {cols} FROM dw.v_txn")


def run(cfg: dict) -> Path:
    a = cfg["assoc"]
    out_dir = resolve(cfg["reports"]["dir"]) / "assoc"
    fig_dir = resolve(cfg["reports"]["figures_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)
    db = DB.from_config(cfg)
    df = load_transactions(db, a["attributes"])

    months = sorted(df["month_num"].unique())
    per_month, top = {}, {}
    summary = []
    for m in months:
        dm = df[df["month_num"] == m]
        rules = mine_month(dm, a["attributes"], a["min_support"], a["max_len"], a["min_lift"],
                           a.get("min_fraud_cards", 5))
        rules.insert(0, "month_num", m)
        per_month[m] = rules
        top[m] = set(rules["antecedent"].head(a["top_k"])) if len(rules) else set()
        summary.append({"month_num": m, "transactions": len(dm), "frauds": int(dm["is_fraud"].sum()),
                        "fraud_rate_pct": round(100 * dm["is_fraud"].mean(), 2), "rules": len(rules),
                        "best_lift": round(rules["lift"].max(), 2) if len(rules) else None})
    all_rules = pd.concat(per_month.values(), ignore_index=True)
    all_rules.to_csv(out_dir / "rules_by_month.csv", index=False)

    # turnover of the top-k rule set between consecutive months
    turnover = pd.DataFrame([
        {"from_month": m0, "to_month": m1, "jaccard_top_k": round(jaccard(top[m0], top[m1]), 3),
         "rules_kept": len(top[m0] & top[m1]), "rules_new": len(top[m1] - top[m0])}
        for m0, m1 in zip(months[:-1], months[1:])])
    turnover.to_csv(out_dir / "rule_turnover.csv", index=False)

    # persistence: lift of the first month's top rules (first month that has any) in every month
    first = next((m for m in months if len(per_month[m])), months[0])
    tracked = list(per_month[first]["antecedent"].head(min(8, a["top_k"])))
    persistence = pd.DataFrame([
        {"antecedent": r, "month_num": m, "lift": rule_lift(df[df["month_num"] == m], r)[0]}
        for r in tracked for m in months], columns=["antecedent", "month_num", "lift"])
    persistence.to_csv(out_dir / "rule_persistence.csv", index=False)

    fig_path = fig_dir / "assoc_rule_persistence.png"
    if len(persistence):
        fig, ax = plt.subplots(figsize=(9, 4))
        for r, g in persistence.groupby("antecedent", sort=False):
            ax.plot(g["month_num"], g["lift"], marker="o", ms=3, label=r if len(r) < 60 else r[:57] + "...")
        ax.axhline(1, color="grey", ls="--", lw=1)
        ax.set_xlabel("Month")
        ax.set_ylabel("Lift of rule (X -> fraud)")
        ax.set_title(f"Do month {first}'s strongest fraud rules still hold later?")
        ax.legend(fontsize=7, frameon=False, loc="upper right")
        fig.tight_layout()
        fig.savefig(fig_path, dpi=150)
        plt.close(fig)

    show = ["month_num", "rule", "support", "confidence", "lift", "lift_lower", "n_fraud_cards"]
    top_table = (all_rules.groupby("month_num", group_keys=False).head(3)[show]
                 .round({"support": 4, "confidence": 3, "lift": 2, "lift_lower": 2}))
    md = ["# Association rules on fraudulent transactions", "",
          f"Items: {', '.join(a['attributes'])}. Frequent itemsets are mined in each month's fraud "
          f"slice (min support {a['min_support']} within fraud, up to {a['max_len']} items); "
          f"each becomes a rule X -> fraud scored on all of that month's transactions "
          f"(kept if lift ≥ {a['min_lift']} and the covered fraud comes from at least "
          f"{a.get('min_fraud_cards', 5)} distinct cards, because IEEE-CIS labels a reported card's later transactions as fraud too). "
          "Rules are ranked by `lift_lower`, the lift implied by the 95% Wilson lower bound of the "
          "confidence, so small lucky rules do not dominate; a rule is dropped when a shorter rule "
          "it contains has almost the same lift.", "",
          "## Rules per month", "", _md_table(pd.DataFrame(summary)), "",
          "## Top 3 rules per month", "", _md_table(top_table), "",
          f"## Turnover of the top {a['top_k']} rules between consecutive months", "",
          "Jaccard similarity of the rule sets (1 = identical, 0 = no rule in common).", "",
          _md_table(turnover), "",
          f"## Persistence of month {first}'s top rules", "",
          (_md_table(persistence.pivot(index="antecedent", columns="month_num", values="lift").round(2)
                     .reset_index()) if len(persistence) else "No month produced rules."), "",
          f"Figure: `{fig_path.relative_to(resolve(cfg['reports']['dir']))}`", ""]
    path = out_dir / "assoc_report.md"
    path.write_text("\n".join(md))
    log.info("Association-rule report -> %s", path)
    return path
