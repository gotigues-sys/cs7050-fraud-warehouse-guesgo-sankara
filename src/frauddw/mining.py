"""Milestone 3: classification with warehouse-enforced chronological splits.

Question: how much does the usual random k-fold estimate overstate fraud-detection
performance, compared with evaluating on later data as a deployed model would see it?

  * random k-fold    stratified k-fold over the development period (train + val splits)
  * chronological    fit on the train split, evaluate on the val split (both from dim_date)
  * future (truth)   fit on train + val, evaluate on the test split

leakage gap = random k-fold estimate - future performance.
Weekly decay: a model fitted on the train split is scored week by week and compared
with the PSI drift signal from the OLAP layer.
"""

from __future__ import annotations

import gc
import hashlib
import json
import logging
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

from .config import resolve  # noqa: E402
from .db import DB  # noqa: E402
from .quality import _md_table  # noqa: E402

log = logging.getLogger(__name__)

try:  # LightGBM is used when installed; sklearn's histogram GBDT otherwise
    import lightgbm as lgb  # type: ignore
except ImportError:  # pragma: no cover - depends on environment
    lgb = None

CATEGORICAL = ["product_code", "card_network", "card_type", "card1", "addr1", "addr2", "p_email_domain",
               "email_provider", "r_email_provider", "device_type", "manufacturer", "os_family",
               "browser_family"]
META = ["transaction_id", "day_num", "week_num", "split", "is_fraud"]


# ---------------------------------------------------------------- data
def load_features(db: DB, include_v: bool = True) -> pd.DataFrame:
    """One row per transaction: dimension attributes + measures + the feature extension table."""
    cols = db.query_df("""SELECT column_name, data_type FROM information_schema.columns
                          WHERE table_schema = 'dw' AND table_name = 'fact_transaction_features'
                            AND column_name <> 'transaction_id' ORDER BY ordinal_position""")
    if not include_v:
        cols = cols[~cols["column_name"].str.fullmatch(r"v\d+")]
    feat = ", ".join(f"x.{c}" for c in cols["column_name"])
    text_cols = set(cols.loc[cols["data_type"] == "text", "column_name"])
    numeric_cols = set(cols["column_name"]) - text_cols
    # explicit dtypes: categorical keys stay strings, numeric features are float32 (half the memory)
    dtype = {c: "object" for c in CATEGORICAL + sorted(text_cols)}
    dtype.update({c: "float32" for c in sorted(numeric_cols) + ["amount", "dist1", "dist2"]})
    df = db.query_df(f"""
        SELECT t.transaction_id, t.day_num, t.week_num, t.split, t.is_fraud,
               {", ".join("t." + c for c in CATEGORICAL)},
               t.amount, f.dist1, f.dist2, t.has_identity::int AS has_identity,
               t.address_missing::int AS address_missing{", " + feat if feat else ""}
        FROM dw.v_txn t
        JOIN dw.fact_transaction f USING (transaction_id)
        JOIN dw.fact_transaction_features x USING (transaction_id)
        ORDER BY t.transaction_id""", dtype=dtype, chunksize=50_000,
        categorical=CATEGORICAL + sorted(text_cols))
    return df


MISSING = "__missing__"


def _codes_and_labels(s: pd.Series) -> tuple[np.ndarray, list[str]]:
    """Integer codes (-1 = missing) and string labels of a categorical column.

    Works on pandas category codes, so no Python string is created per row: on 400k-row
    folds that saves gigabytes of short-lived objects.
    """
    if not isinstance(s.dtype, pd.CategoricalDtype):
        s = s.astype("category")
    return s.cat.codes.to_numpy(), [str(c) for c in s.cat.categories]


def _lookup(s: pd.Series, mapping: dict, default: float) -> np.ndarray:
    """Map every row's level (missing counts as the level MISSING) through `mapping`."""
    codes, labels = _codes_and_labels(s)
    lut = np.array([mapping.get(MISSING, default)] + [mapping.get(l, default) for l in labels], dtype=np.float64)
    return lut[codes + 1]


def _is_categorical(s: pd.Series) -> bool:
    return isinstance(s.dtype, pd.CategoricalDtype) or s.dtype == object


# ---------------------------------------------------------------- preprocessing
class Preprocessor:
    """Fold-safe encoding. Everything (categories, frequencies, medians, scales) is fitted on the
    training rows only, so no statistic from the evaluation rows reaches the model."""

    def __init__(self, mode: str, low_card_max: int = 30):
        assert mode in ("scaled", "trees")
        self.mode, self.low_card_max = mode, low_card_max

    def fit(self, df: pd.DataFrame) -> "Preprocessor":
        X = df.drop(columns=[c for c in META if c in df.columns])
        self.cat_cols = [c for c in X.columns if _is_categorical(X[c])]
        self.num_cols = [c for c in X.columns if c not in self.cat_cols]
        self.low = {}
        self.freq = {}
        for c in self.cat_cols:
            codes, labels = _codes_and_labels(X[c])
            counts = np.bincount(codes + 1, minlength=len(labels) + 1)
            names = [MISSING] + labels
            present = [(names[i], int(counts[i])) for i in np.argsort(-counts, kind="stable") if counts[i] > 0]
            if len(present) <= self.low_card_max:
                self.low[c] = [n for n, _ in present]
            else:
                self.freq[c] = {n: k / len(codes) for n, k in present}
        if self.mode == "scaled":
            # column-wise statistics on the training rows, without extra full-size copies
            num = np.empty((len(X), self.n_numeric), np.float32)
            self._fill_numeric(X, num)
            self.medians = np.zeros(self.n_numeric, np.float32)
            self.mean = np.zeros(self.n_numeric, np.float32)
            self.std = np.ones(self.n_numeric, np.float32)
            for j in range(self.n_numeric):
                col = num[:, j]
                missing = np.isnan(col)
                med = np.median(col[~missing]) if (~missing).any() else 0.0
                col[missing] = med
                self.medians[j], self.mean[j] = med, col.mean(dtype=np.float64)
                sd = col.std(dtype=np.float64)
                self.std[j] = sd if sd > 0 else 1.0
            del num
        return self

    @property
    def n_numeric(self) -> int:
        return len(self.num_cols) + len(self.freq)

    def _fill_numeric(self, X: pd.DataFrame, out: np.ndarray) -> None:
        """Write numeric and frequency-encoded columns into out[:, :n_numeric], in place."""
        for j, c in enumerate(self.num_cols):
            out[:, j] = X[c].to_numpy(dtype=out.dtype, na_value=np.nan)
        for k, (c, m) in enumerate(self.freq.items()):
            out[:, len(self.num_cols) + k] = _lookup(X[c], m, 0.0)   # unseen level -> frequency 0
        if self.mode == "scaled":  # signed log1p tames heavy tails for the linear model
            block = out[:, :self.n_numeric]
            neg = np.signbit(block)
            np.abs(block, out=block)
            np.log1p(block, out=block)
            np.negative(block, out=block, where=neg)

    def transform(self, df: pd.DataFrame, dtype=np.float32) -> np.ndarray:
        """Encode rows. `dtype` lets a model that needs float64 get it without a second copy."""
        X = df.drop(columns=[c for c in META if c in df.columns])
        n = len(X)
        if self.mode == "scaled":
            width = self.n_numeric + sum(len(v) for v in self.low.values())
            out = np.empty((n, width), dtype)
            self._fill_numeric(X, out)
            for j in range(self.n_numeric):
                col = out[:, j]
                col[np.isnan(col)] = self.medians[j]
                col -= self.mean[j]
                col /= self.std[j]
            pos = self.n_numeric
            for c, cats in self.low.items():
                idx = _lookup(X[c], {v: i for i, v in enumerate(cats)}, -1)   # unseen level -> all zeros
                for i in range(len(cats)):
                    out[:, pos] = idx == i
                    pos += 1
            return out
        out = np.empty((n, self.n_numeric + len(self.low)), dtype)
        self._fill_numeric(X, out)
        # unseen category -> NaN (treated as missing by both tree libraries)
        for k, (c, cats) in enumerate(self.low.items()):
            out[:, self.n_numeric + k] = _lookup(X[c], {v: i for i, v in enumerate(cats)}, np.nan)
        return out

    @property
    def categorical_mask(self) -> np.ndarray:
        return np.r_[np.zeros(self.n_numeric, bool), np.ones(len(self.low), bool)]


class Model:
    def __init__(self, name: str, params: dict, low_card_max: int, seed: int):
        self.name, self.params, self.seed = name, params, seed
        self.prep = Preprocessor("scaled" if name == "logreg" else "trees", low_card_max)

    @property
    def backend(self) -> str:
        if self.name == "logreg":
            return "sklearn LogisticRegression"
        return "LightGBM" if lgb is not None else "sklearn HistGradientBoosting"

    @property
    def input_dtype(self):
        """sklearn's HistGradientBoosting converts its input to float64; build it that way directly."""
        return np.float64 if self.name != "logreg" and lgb is None else np.float32

    def fit(self, df: pd.DataFrame) -> "Model":
        X = self.prep.fit(df).transform(df, self.input_dtype)
        return self.fit_arrays(X, df["is_fraud"].to_numpy())

    def fit_arrays(self, X: np.ndarray, y: np.ndarray) -> "Model":
        """Fit on an already-encoded matrix (self.prep must be fitted)."""
        p = self.params
        if self.name == "logreg":
            self.est = LogisticRegression(C=p["C"], max_iter=p["max_iter"])
            self.est.fit(X, y)
        elif lgb is not None:
            self.est = lgb.LGBMClassifier(
                n_estimators=p["n_estimators"], learning_rate=p["learning_rate"], num_leaves=p["num_leaves"],
                subsample=p["subsample"], subsample_freq=1, colsample_bytree=p["colsample_bytree"],
                min_child_samples=p["min_child_samples"], random_state=self.seed, verbose=-1)
            self.est.fit(X, y, categorical_feature=list(np.flatnonzero(self.prep.categorical_mask)))
        else:
            self.est = HistGradientBoostingClassifier(
                max_iter=p["n_estimators"], learning_rate=p["learning_rate"], max_leaf_nodes=p["num_leaves"],
                min_samples_leaf=p["min_child_samples"], categorical_features=self.prep.categorical_mask,
                early_stopping=False, random_state=self.seed)
            self.est.fit(X, y)
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        return self.est.predict_proba(self.prep.transform(df, self.input_dtype))[:, 1]


# ---------------------------------------------------------------- metrics
def recall_at_fpr(y: np.ndarray, p: np.ndarray, fpr: float) -> float:
    f, t, _ = roc_curve(y, p)
    return float(np.interp(fpr, f, t))


def metrics(y: np.ndarray, p: np.ndarray, fpr: float = 0.01) -> dict[str, float]:
    if len(np.unique(y)) < 2:
        return {"auroc": np.nan, "auprc": np.nan, "recall_at_fpr": np.nan, "brier": brier_score_loss(y, p)}
    return {"auroc": roc_auc_score(y, p), "auprc": average_precision_score(y, p),
            "recall_at_fpr": recall_at_fpr(y, p, fpr), "brier": brier_score_loss(y, p)}


def bootstrap_ci(y: np.ndarray, p: np.ndarray, fpr: float, n_boot: int, seed: int,
                 level: float = 0.95) -> dict[str, tuple[float, float]]:
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        draws.append(metrics(y[idx], p[idx], fpr))
    d = pd.DataFrame(draws)
    lo, hi = (1 - level) / 2, 1 - (1 - level) / 2
    return {m: (float(d[m].quantile(lo)), float(d[m].quantile(hi))) for m in d.columns}


def fold_ci(values: list[float], level: float = 0.95) -> tuple[float, float, float]:
    v = np.asarray(values, float)
    mean = float(v.mean())
    if len(v) < 2:
        return mean, np.nan, np.nan
    h = stats.t.ppf(0.5 + level / 2, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v))
    return mean, mean - h, mean + h


# ---------------------------------------------------------------- experiment
METRIC_NAMES = ["auroc", "auprc", "recall_at_fpr", "brier"]


def evaluate_model(name: str, df: pd.DataFrame, c: dict, seed: int,
                   step_cache: Path | None = None) -> tuple[list[dict], pd.DataFrame]:
    """Run every protocol for one model.

    Each fit's result is saved under `step_cache` as soon as it finishes, so a crash or a rerun
    repeats only the missing fits. The largest fit (train + val) runs first, while memory is fresh.
    """
    params = c.get(name, {})
    fpr, n_boot = c["fpr_target"], c["n_bootstrap"]
    split = df["split"].to_numpy()
    y_all = df["is_fraud"].to_numpy()
    dev_idx = np.flatnonzero(np.isin(split, ["train", "val"]))
    train_idx, val_idx = np.flatnonzero(split == "train"), np.flatnonzero(split == "val")
    test_idx = np.flatnonzero(split == "test")
    k_folds = c["random_kfold_k"]

    def make():
        return Model(name, params, c["low_card_max"], seed)

    def fit_predict(train_idx, eval_idx):
        # encode, then drop the row slice before training so the two never sit in memory
        # alongside the estimator's own copy of the matrix
        m = make()
        sub = df.iloc[train_idx]
        X = m.prep.fit(sub).transform(sub, m.input_dtype)
        del sub
        gc.collect()
        m.fit_arrays(X, y_all[train_idx])
        del X
        gc.collect()
        p = m.predict_proba(df.iloc[eval_idx])
        return m, p

    def cached(step: str, compute):
        path = step_cache.with_name(f"{step_cache.name}_{step}.pkl") if step_cache else None
        if path is not None and path.exists():
            log.info("%s: %s reused from %s", name, step, path.name)
            return pd.read_pickle(path)
        out = compute()
        if path is not None:
            pd.to_pickle(out, path)
        gc.collect()
        log.info("%s: %s done", name, step)
        return out

    def with_ci(protocol, y, p):
        ci = bootstrap_ci(y, p, fpr, n_boot, seed)
        return [{"model": name, "protocol": protocol, "metric": m, "value": v,
                 "ci_low": ci[m][0], "ci_high": ci[m][1]} for m, v in metrics(y, p, fpr).items()]

    # 3) truth first (largest fit): train + val -> test split
    def future():
        _, p = fit_predict(dev_idx, test_idx)
        return with_ci("future (dev -> test)", y_all[test_idx], p)
    future_rows = cached("future", future)

    # 2) chronological: train split -> val split, plus the weekly decay of that frozen model
    def chronological():
        model, p = fit_predict(train_idx, val_idx)
        rows = with_ci("chronological (train -> val)", y_all[val_idx], p)
        later_idx = np.flatnonzero(np.isin(split, ["val", "test"]))
        scores = model.predict_proba(df.iloc[later_idx])
        weeks = df["week_num"].to_numpy()[later_idx]
        y_later = y_all[later_idx]
        weekly = [{"model": name, "week_num": int(w), "rows": int((weeks == w).sum()),
                   "frauds": int(y_later[weeks == w].sum()), **metrics(y_later[weeks == w], scores[weeks == w], fpr)}
                  for w in np.unique(weeks)]
        return rows, pd.DataFrame(weekly)
    chrono_rows, weekly = cached("chronological", chronological)

    # 1) random stratified k-fold on the development period (the usual practice)
    skf = StratifiedKFold(k_folds, shuffle=True, random_state=seed)
    per_fold = {m: [] for m in METRIC_NAMES}
    for k, (tr, te) in enumerate(skf.split(dev_idx, y_all[dev_idx]), 1):
        def fold(tr=tr, te=te):
            _, p = fit_predict(dev_idx[tr], dev_idx[te])
            return metrics(y_all[dev_idx[te]], p, fpr)
        for m, v in cached(f"fold{k}of{k_folds}", fold).items():
            per_fold[m].append(v)
    fold_rows = []
    for m in METRIC_NAMES:
        mean, lo, hi = fold_ci(per_fold[m])
        fold_rows.append({"model": name, "protocol": "random k-fold (dev)", "metric": m,
                          "value": mean, "ci_low": lo, "ci_high": hi})
    return fold_rows + chrono_rows + future_rows, weekly


def leakage_gap(results: pd.DataFrame) -> pd.DataFrame:
    piv = results.pivot_table(index=["model", "metric"], columns="protocol", values="value").reset_index()
    out = piv[["model", "metric"]].copy()
    truth = piv["future (dev -> test)"]
    out["random k-fold"] = piv["random k-fold (dev)"]
    out["chronological"] = piv["chronological (train -> val)"]
    out["future (truth)"] = truth
    out["gap: random - truth"] = piv["random k-fold (dev)"] - truth
    out["gap: chronological - truth"] = piv["chronological (train -> val)"] - truth
    return out[out["metric"] != "brier"].reset_index(drop=True)


def plot_decay(weekly: pd.DataFrame, psi: pd.DataFrame, fig_path: Path) -> None:
    fig, ax1 = plt.subplots(figsize=(9, 4))
    for name, g in weekly.groupby("model"):
        ax1.plot(g["week_num"], g["auprc"], marker="o", ms=3, label=f"{name} AUPRC")
    ax1.set_xlabel("Week")
    ax1.set_ylabel("AUPRC of model frozen after train split")
    ax2 = ax1.twinx()
    m = psi.groupby("week_num")["psi"].mean().reindex(sorted(weekly["week_num"].unique()))
    ax2.bar(m.index, m.values, color="#DD8452", alpha=0.3, label="mean PSI")
    ax2.set_ylabel("Mean PSI across attributes")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, fontsize=8, frameon=False, loc="upper right")
    ax1.set_title("Weekly performance after training vs. warehouse drift signal")
    fig.tight_layout()
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)


def run(cfg: dict) -> Path:
    c = cfg["classification"]
    out_dir = resolve(cfg["reports"]["dir"]) / "classification"
    fig_dir = resolve(cfg["reports"]["figures_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)
    db = DB.from_config(cfg)
    t0 = time.time()
    df = load_features(db, c.get("include_v_columns", True))
    log.info("Loaded %d rows x %d columns from the warehouse in %.1f s", *df.shape, time.time() - t0)

    all_rows, weekly = [], []
    backends = {}
    cache_dir = out_dir / "_cache"
    cache_dir.mkdir(exist_ok=True)
    for name in c["models"]:
        t1 = time.time()
        key = hashlib.sha1(json.dumps({
            "model": name, "backend": Model(name, {}, 0, 0).backend, "params": c.get(name, {}),
            "k": c["random_kfold_k"], "fpr": c["fpr_target"], "n_boot": c["n_bootstrap"],
            "low_card_max": c["low_card_max"], "seed": cfg["seed"], "shape": list(df.shape),
            "fraud": int(df["is_fraud"].sum())}, sort_keys=True, default=str).encode()).hexdigest()[:12]
        cache = cache_dir / f"{name}_{key}.pkl"
        if cache.exists():
            rows, wk = pd.read_pickle(cache)
            log.info("%s: reusing results saved in %s", name, cache.name)
        else:
            rows, wk = evaluate_model(name, df, c, cfg["seed"], step_cache=cache_dir / f"{name}_{key}")
            pd.to_pickle((rows, wk), cache)
        all_rows += rows
        weekly.append(wk)
        backends[name] = Model(name, c.get(name, {}), c["low_card_max"], cfg["seed"]).backend
        log.info("%s done in %.1f s", name, time.time() - t1)
    results = pd.DataFrame(all_rows)
    weekly = pd.concat(weekly, ignore_index=True)
    results.to_csv(out_dir / "protocol_results.csv", index=False)
    weekly.to_csv(out_dir / "weekly_decay.csv", index=False)
    gap = leakage_gap(results)
    gap.to_csv(out_dir / "leakage_gap.csv", index=False)

    psi = db.query_df("SELECT week_num, attribute, psi FROM dw.mv_drift_psi")
    plot_decay(weekly, psi, fig_dir / "weekly_decay_vs_psi.png")
    mean_psi = psi.groupby("week_num")["psi"].mean()
    corr = []
    for name, g in weekly.groupby("model"):
        g = g.dropna(subset=["auprc"])
        x = mean_psi.reindex(g["week_num"]).to_numpy()
        ok = ~np.isnan(x)
        if ok.sum() >= 4:
            r, pval = stats.spearmanr(x[ok], g["auprc"].to_numpy()[ok])
            corr.append({"model": name, "weeks": int(ok.sum()), "spearman_rho(psi, auprc)": round(r, 3),
                         "p_value": round(pval, 4)})

    table = results.copy()
    table["value (95% CI)"] = [f"{v:.4f} ({lo:.4f}-{hi:.4f})" if pd.notna(lo) else f"{v:.4f}"
                               for v, lo, hi in zip(table["value"], table["ci_low"], table["ci_high"])]
    table = table.pivot_table(index=["model", "protocol"], columns="metric", values="value (95% CI)",
                              aggfunc="first").reset_index()[["model", "protocol"] + METRIC_NAMES]
    split_sizes = (df.groupby("split")["is_fraud"].agg(["size", "mean"])
                   .reindex(["train", "val", "test", "holdout"]).dropna().reset_index())
    split_sizes["size"] = split_sizes["size"].astype(int)
    split_sizes["mean"] = (100 * split_sizes["mean"]).round(2)
    split_sizes.columns = ["split", "rows", "fraud_rate_pct"]

    md = ["# Classification: random vs. chronological evaluation", "",
          f"Models: {', '.join(f'{k} ({v})' for k, v in backends.items())}. "
          f"Features pulled from the warehouse: {df.shape[1] - len(META)} columns. "
          "Splits come from `dw.dim_date.split`.", "",
          "## Rows per split", "", _md_table(split_sizes), "",
          "## Results by protocol", "",
          f"`recall_at_fpr` = recall at {c['fpr_target']:.0%} false-positive rate. Random k-fold CIs are "
          f"t-intervals over {c['random_kfold_k']} folds; the others are bootstrap intervals "
          f"({c['n_bootstrap']} resamples).", "", _md_table(table), "",
          "## Leakage gap", "",
          "How far each estimate is from the performance actually obtained on the later test period "
          "(positive = the estimate was too optimistic).", "", _md_table(gap.round(4)), "",
          "Read AUROC and recall at the fixed false-positive rate first: they do not depend on the share "
          "of fraud in the evaluation set. AUPRC does (its no-skill value equals the fraud rate), so part "
          "of an AUPRC gap can come from the fraud rate differing between the splits above rather than "
          "from the model getting worse.", "",
          "## Weekly decay vs. drift", "",
          "Model fitted on the train split only, scored on every later week. Rank correlation between "
          "that week's mean PSI and the model's AUPRC (negative = more drift, worse model):", "",
          _md_table(pd.DataFrame(corr)) if corr else "Not enough weeks to compute a correlation.", "",
          "Figure: `figures/weekly_decay_vs_psi.png`; weekly values in `classification/weekly_decay.csv`.", ""]
    path = out_dir / "classification_report.md"
    path.write_text("\n".join(md))
    log.info("Classification report -> %s (%.1f s)", path, time.time() - t0)
    return path
