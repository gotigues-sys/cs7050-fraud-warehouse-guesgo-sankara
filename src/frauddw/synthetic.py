"""Synthetic data with the IEEE-CIS schema, for testing the pipeline without Kaggle access.

The generator reproduces the structural properties that matter for this project:

* Card-level labelling: once a card is fraudulent, all of its transactions are labelled fraud
  (the IEEE-CIS labelling rule), so identity features leak under random splits.
* A recoverable card identity: D1 is "days since card start", so card1 + addr1 + (day - D1)
  reconstructs a card key, as in top public solutions.
* Covariate drift: mobile share and holiday spending change over time.
* Concept drift: fraud campaigns rotate across product codes / e-mail domains, and the
  strongest fraud signal (V258) weakens as fraudsters adapt.

Numbers produced from this data are NOT findings about real fraud.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PRODUCTS = np.array(["W", "C", "R", "H", "S"])
PRODUCT_P = np.array([0.74, 0.11, 0.06, 0.06, 0.03])
EMAILS = np.array(["gmail.com", "yahoo.com", "hotmail.com", "anonymous.com", "aol.com",
                   "outlook.com", "icloud.com", "comcast.net"])
EMAIL_P = np.array([0.40, 0.17, 0.08, 0.07, 0.06, 0.05, 0.05, 0.12])
NETWORKS = np.array(["visa", "mastercard", "american express", "discover"])
NETWORK_P = np.array([0.65, 0.31, 0.02, 0.02])
CARD5 = np.array([226.0, 224.0, 166.0, 102.0, 117.0, 138.0, 195.0, 137.0])

# Fraud campaigns: (start_day, end_day, product, email)
CAMPAIGNS = [(0, 60, "C", "anonymous.com"), (60, 120, "W", "gmail.com"), (120, 10_000, "H", "outlook.com")]

DESKTOP_INFO = np.array(["Windows", "MacOS", "Trident/7.0", "rv:11.0", "Linux"])
DESKTOP_INFO_P = np.array([0.55, 0.30, 0.08, 0.05, 0.02])
MOBILE_INFO = np.array(["iOS Device", "SM-G930V Build/NRD90M", "SAMSUNG SM-G960U Build/R16NW",
                        "Moto G (5) Plus Build/NPNS25.137-35-5", "Pixel 2 Build/OPM1.171019.021",
                        "SM-J700M Build/MMB29K", "LG-H872 Build/NRD90U", "moto e5 play Build/OPGS28.54-53-8"])
MOBILE_INFO_P = np.array([0.45, 0.12, 0.10, 0.08, 0.08, 0.07, 0.05, 0.05])
OS_BY_INFO = {
    "Windows": ["Windows 10", "Windows 7"], "MacOS": ["Mac OS X 10_12_6", "Mac OS X 10_13_2"],
    "Trident/7.0": ["Windows 7"], "rv:11.0": ["Windows 8.1"], "Linux": ["Linux"],
}
BROWSERS_DESKTOP = np.array(["chrome 63.0", "chrome 65.0", "firefox 57.0", "edge 16.0", "safari generic"])
BROWSERS_MOBILE = np.array(["mobile safari 11.0", "chrome 63.0 for android", "samsung browser 6.2",
                            "chrome generic", "mobile safari generic"])


def _choice(rng, values, p, size):
    return values[rng.choice(len(values), size=size, p=p / p.sum())]


def generate(n_cards: int = 6000, n_days: int = 182, seed: int = 7,
             target_fraud_rate: float = 0.035) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (transaction, identity) DataFrames shaped like the Kaggle training files."""
    rng = np.random.default_rng(seed)

    # ---------------- card-level attributes ----------------
    start = rng.uniform(0, n_days - 5, n_cards)
    first_day = np.floor(start - rng.uniform(0, 400, n_cards)).astype(int)
    # product mix drifts: product C grows sharply in the last third of the period
    late = start > 0.66 * n_days
    product = np.where(late, _choice(rng, PRODUCTS, np.array([0.55, 0.30, 0.06, 0.06, 0.03]), n_cards),
                       _choice(rng, PRODUCTS, PRODUCT_P, n_cards))
    # e-mail mix drifts: icloud grows over time
    email_p = np.tile(EMAIL_P, (n_cards, 1))
    email_p[:, 6] *= 1 + 2.0 * start / n_days
    email_p /= email_p.sum(1, keepdims=True)
    email = EMAILS[(email_p.cumsum(1) > rng.random((n_cards, 1))).argmax(1)]

    # campaign match at the card's start day -> elevated fraud propensity
    match = np.zeros(n_cards, dtype=bool)
    for c0, c1, prod, mail in CAMPAIGNS:
        in_window = (start >= c0) & (start < c1)
        match |= in_window & ((product == prod) | (email == mail))
    propensity = np.where(match, 0.09, 0.012)

    n_legit = 1 + rng.negative_binomial(2, 0.2, n_cards)          # mean ~9
    n_fraud = 3 + rng.negative_binomial(3, 0.2, n_cards)          # mean ~15, bursty
    # scale propensity so the transaction-level fraud rate hits the target
    lo, hi = 0.01, 20.0
    for _ in range(60):
        k = (lo + hi) / 2
        p = np.clip(propensity * k, 0, 0.95)
        rate = (p * n_fraud).sum() / ((p * n_fraud) + (1 - p) * n_legit).sum()
        lo, hi = (k, hi) if rate < target_fraud_rate else (lo, k)
    is_fraud_card = rng.random(n_cards) < np.clip(propensity * k, 0, 0.95)
    n_txn = np.where(is_fraud_card, n_fraud, n_legit)
    duration = np.where(is_fraud_card, rng.exponential(10, n_cards), rng.exponential(45, n_cards))

    card1 = rng.integers(1000, 18400, n_cards)                    # collisions allowed, as in real data
    card2 = np.where(rng.random(n_cards) < 0.1, np.nan, rng.integers(100, 600, n_cards).astype(float))
    card3 = np.where(rng.random(n_cards) < 0.9, 150.0, 185.0)
    card4 = _choice(rng, NETWORKS, NETWORK_P, n_cards)
    card5 = _choice(rng, CARD5, np.ones(len(CARD5)), n_cards)
    card6 = np.where(rng.random(n_cards) < 0.75, "debit", "credit")
    addr_missing = rng.random(n_cards) < np.where(is_fraud_card, 0.30, 0.10)
    addr1 = np.where(addr_missing, np.nan, rng.integers(100, 540, n_cards).astype(float))
    addr2 = np.where(addr_missing, np.nan, np.where(rng.random(n_cards) < 0.98, 87.0, 60.0))
    r_email = np.where(rng.random(n_cards) < 0.75, None, email).astype(object)

    # device per card; mobile share grows over time (covariate drift)
    p_mobile = 0.30 + 0.30 * start / n_days + np.where(is_fraud_card, 0.25, 0.0)
    is_mobile = rng.random(n_cards) < np.clip(p_mobile, 0, 0.95)
    has_identity = rng.random(n_cards) < np.where(is_fraud_card, 0.60, 0.15 + 0.20 * start / n_days)
    dev_info = np.where(is_mobile, _choice(rng, MOBILE_INFO, MOBILE_INFO_P, n_cards),
                        _choice(rng, DESKTOP_INFO, DESKTOP_INFO_P, n_cards))
    os_str = np.array([
        rng.choice(OS_BY_INFO[d]) if d in OS_BY_INFO
        else ("iOS 11.2.1" if d == "iOS Device" else rng.choice(["Android 7.0", "Android 8.0.0", "Android"]))
        for d in dev_info
    ])
    browser = np.where(is_mobile, _choice(rng, BROWSERS_MOBILE, np.ones(5), n_cards),
                       _choice(rng, BROWSERS_DESKTOP, np.ones(5), n_cards))

    # ---------------- expand to transactions ----------------
    cid = np.repeat(np.arange(n_cards), n_txn)
    offset = rng.random(len(cid)) * duration[cid]
    day_f = start[cid] + offset
    inside = day_f < n_days                      # activity after the observation window is not recorded
    cid, day_f = cid[inside], day_f[inside]
    n = len(cid)
    order = np.lexsort((day_f, cid))
    cid, day_f = cid[order], day_f[order]
    day = np.floor(day_f).astype(int)
    fraud = is_fraud_card[cid].astype(int)

    # running position within card (cumulative count) and days since previous transaction
    first_pos = np.r_[0, np.flatnonzero(np.diff(cid)) + 1]
    pos = np.arange(n) - np.repeat(first_pos, np.diff(np.r_[first_pos, n]))
    prev_gap = np.r_[np.nan, np.diff(day_f)]
    prev_gap[first_pos] = np.nan

    holiday = ((day >= 20) & (day <= 40)).astype(float)
    amt_legit = rng.lognormal(4.0, 0.9, n) * (1 + 0.3 * holiday)
    camp2 = (day >= 60) & (day < 120)
    amt_fraud = np.where(camp2, rng.lognormal(4.7, 0.6, n), rng.lognormal(3.5, 0.6, n))
    amount = np.round(np.where(fraud == 1, amt_fraud, amt_legit), 3)

    # fraud signal in V258 weakens over time (adaptation = concept drift)
    v258_shift = 2.0 * (1 - 0.7 * day / n_days)
    v258 = np.where(fraud == 1, rng.normal(1 + v258_shift, 0.8), rng.normal(1.0, 0.6, n))
    v258 = np.where(rng.random(n) < 0.15, np.nan, np.round(np.clip(v258, 0, None)))

    c1 = 1 + rng.poisson(np.where(fraud == 1, 3.0, 0.6))
    cum_amt = pd.Series(amount).groupby(cid).cumsum().to_numpy()

    d1 = (day - first_day[cid]).astype(float)
    tx = pd.DataFrame({
        "TransactionID": np.arange(2_987_000, 2_987_000 + n),
        "isFraud": fraud,
        "TransactionDT": (86_400 + day_f * 86_400).astype(np.int64),
        "TransactionAmt": amount,
        "ProductCD": product[cid],
        "card1": card1[cid], "card2": card2[cid], "card3": card3[cid], "card4": card4[cid],
        "card5": card5[cid], "card6": card6[cid],
        "addr1": addr1[cid], "addr2": addr2[cid],
        "dist1": np.where(rng.random(n) < 0.6, np.nan,
                          np.round(rng.exponential(np.where(fraud == 1, 150, 20)))),
        "dist2": np.where(rng.random(n) < 0.93, np.nan, np.round(rng.exponential(60, n))),
        "P_emaildomain": email[cid], "R_emaildomain": r_email[cid],
        "C1": c1, "C2": c1 + rng.poisson(0.3, n), "C5": rng.poisson(0.5, n),
        "C13": pos + 1 + rng.poisson(2, n), "C14": np.minimum(pos + 1, 1 + rng.poisson(1, n)),
        "D1": d1,
        "D4": np.where(rng.random(n) < 0.3, np.nan, d1 + rng.integers(0, 3, n)),
        "D10": np.round(prev_gap, 0),
        "D15": np.where(rng.random(n) < 0.2, np.nan, d1 + rng.integers(0, 5, n)),
        "M4": np.where(rng.random(n) < 0.4, None, rng.choice(["M0", "M1", "M2"], n)),
        "M6": np.where(rng.random(n) < 0.3, None, np.where(rng.random(n) < 0.5, "T", "F")),
        "V1": np.where(rng.random(n) < 0.5, np.nan, 1.0),
        "V12": np.where(rng.random(n) < 0.2, np.nan, rng.poisson(0.5, n).astype(float)),
        "V258": v258,
        "V294": rng.poisson(np.where(fraud == 1, 2.0, 0.5)).astype(float),
        "V307": np.round(cum_amt, 2),
        "V317": np.round(amount * rng.uniform(0, 2, n), 2),
    })
    for col in ("R_emaildomain", "M4", "M6"):
        tx[col] = tx[col].astype(object).where(tx[col].notna(), np.nan)

    ident_rows = has_identity[cid]
    ic = cid[ident_rows]
    m = int(ident_rows.sum())
    ident = pd.DataFrame({
        "TransactionID": tx["TransactionID"].to_numpy()[ident_rows],
        "id_01": -5.0 * rng.poisson(np.where(fraud[ident_rows] == 1, 3, 1)),
        "id_02": np.round(rng.lognormal(11, 1, m)),
        "id_12": np.where(rng.random(m) < 0.8, "NotFound", "Found"),
        "id_30": os_str[ic],
        "id_31": browser[ic],
        "DeviceType": np.where(is_mobile[ic], "mobile", "desktop"),
        "DeviceInfo": dev_info[ic],
    })
    return tx, ident


def write(raw_dir: str | Path, **kwargs) -> tuple[Path, Path]:
    """Generate and write train_transaction.csv / train_identity.csv into raw_dir."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    tx, ident = generate(**kwargs)
    tp, ip = raw_dir / "train_transaction.csv", raw_dir / "train_identity.csv"
    tx.to_csv(tp, index=False)
    ident.to_csv(ip, index=False)
    return tp, ip
