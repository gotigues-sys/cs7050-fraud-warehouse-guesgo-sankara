import numpy as np
import pandas as pd

from frauddw.mining import Model, Preprocessor, fold_ci, metrics, recall_at_fpr


def frame(n, seed):
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.1).astype(int)
    return pd.DataFrame({
        "transaction_id": np.arange(n), "day_num": 0, "week_num": 0, "split": "train", "is_fraud": y,
        "amount": rng.lognormal(4, 1, n) * (1 + 2 * y),
        "c1": np.where(rng.random(n) < 0.1, np.nan, rng.poisson(1 + 3 * y)),
        "product_code": pd.Series(rng.choice(["W", "C", "H"], n), dtype=object),
        "card1": pd.Series(rng.integers(0, 500, n).astype(str), dtype=object),   # high cardinality
    })


def test_preprocessor_fits_on_training_rows_only():
    train, test = frame(400, 0), frame(100, 1)
    test["product_code"] = "NEW"                      # unseen category
    pre = Preprocessor("trees", low_card_max=30).fit(train)
    assert "card1" in pre.freq and "product_code" in pre.low
    Xt = pre.transform(test)
    assert np.isnan(Xt[:, pre.categorical_mask]).all()  # unseen -> missing, not a new code
    # frequency map comes from the training rows alone
    assert abs(sum(pre.freq["card1"].values()) - 1.0) < 1e-9


def test_scaled_mode_has_no_missing_values():
    train = frame(300, 2)
    X = Preprocessor("scaled").fit(train).transform(frame(50, 3))
    assert not np.isnan(X).any()


def test_models_return_probabilities():
    train, test = frame(600, 4), frame(200, 5)
    for name, params in [("logreg", {"C": 1.0, "max_iter": 200}),
                         ("gbdt", {"n_estimators": 30, "learning_rate": 0.1, "num_leaves": 15, "subsample": 0.8,
                                   "colsample_bytree": 0.8, "min_child_samples": 10})]:
        p = Model(name, params, 30, 0).fit(train).predict_proba(test)
        assert p.shape == (200,) and (p >= 0).all() and (p <= 1).all()
        assert metrics(test["is_fraud"].to_numpy(), p)["auroc"] > 0.7


def test_recall_at_fpr_extremes():
    y = np.r_[np.zeros(100), np.ones(10)]
    assert recall_at_fpr(y, y.astype(float), 0.01) == 1.0
    assert recall_at_fpr(y, -y.astype(float), 0.01) == 0.0


def test_fold_ci_contains_mean():
    mean, lo, hi = fold_ci([0.9, 0.92, 0.91, 0.93, 0.9])
    assert lo < mean < hi
