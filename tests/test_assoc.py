import itertools

import numpy as np
import pandas as pd

from frauddw.assoc import apriori, jaccard, mine_month, prune_redundant, wilson_lower


def brute_force(X, min_support, max_len):
    out = {}
    for k in range(1, max_len + 1):
        for combo in itertools.combinations(range(X.shape[1]), k):
            s = X[:, list(combo)].all(axis=1).mean()
            if s >= min_support:
                out[combo] = s
    return out


def test_apriori_matches_brute_force():
    rng = np.random.default_rng(0)
    X = rng.random((400, 7)) < rng.uniform(0.2, 0.7, 7)
    fast = apriori(X, 0.08, max_len=3)
    slow = brute_force(X, 0.08, 3)
    assert fast.keys() == slow.keys()
    for k in fast:
        assert abs(fast[k] - slow[k]) < 1e-12


def test_apriori_empty_input():
    assert apriori(np.zeros((0, 3), bool), 0.1) == {}


def test_wilson_lower_bound():
    assert wilson_lower(0, 0) == 0.0
    assert 0 < wilson_lower(5, 5) < 1          # 5/5 is not certainty
    assert wilson_lower(500, 500) > wilson_lower(5, 5)
    assert wilson_lower(30, 100) < 0.30


def test_prune_redundant_drops_superset_with_same_lift():
    rules = pd.DataFrame({"antecedent": ["a=1", "a=1 & b=1", "a=1 & c=1"], "lift": [5.0, 5.1, 9.0]})
    kept = prune_redundant(rules)
    assert list(kept["antecedent"]) == ["a=1", "a=1 & c=1"]


def test_rules_need_several_distinct_fraud_cards():
    # one fraud card with many transactions must not produce a rule on its own
    rows = [{"product_code": "C", "device_type": "mobile", "is_fraud": 1, "card_uid": "card_A"}] * 30
    rows += [{"product_code": "W", "device_type": "desktop", "is_fraud": 0, "card_uid": f"c{i}"}
             for i in range(300)]
    df = pd.DataFrame(rows)
    assert mine_month(df, ["product_code", "device_type"], 0.05, 2, 2.0, min_fraud_cards=5).empty
    assert not mine_month(df, ["product_code", "device_type"], 0.05, 2, 2.0, min_fraud_cards=1).empty


def test_jaccard():
    assert jaccard({1, 2}, {2, 3}) == 1 / 3
    assert np.isnan(jaccard(set(), set()))


def test_prune_redundant_handles_no_rules():
    empty = pd.DataFrame({"antecedent": pd.Series([], dtype=object), "lift": pd.Series([], dtype=float)})
    out = prune_redundant(empty)
    assert out.empty and list(out.columns) == ["antecedent", "lift"]
