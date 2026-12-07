import pytest

from frauddw.etl import _ident, split_days


def test_split_days_matches_proposal_layout():
    d = split_days(1, 182, 0.50, 0.1667, 14)
    assert (d.train_end, d.val_end, d.holdout_start) == (92, 122, 169)
    assert d.first_day < d.train_end < d.val_end <= d.holdout_start <= d.last_day


def test_split_days_rejects_overlap():
    with pytest.raises(ValueError):
        split_days(1, 30, 0.8, 0.3, 14)


def test_identifier_sanitising():
    assert _ident("TransactionID") == "transactionid"
    assert _ident("id-01") == "id_01"
    with pytest.raises(ValueError):
        _ident("bad; DROP TABLE x")
