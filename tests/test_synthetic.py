from frauddw.synthetic import generate


def test_schema_and_fraud_rate():
    tx, ident = generate(n_cards=1500, seed=1)
    for col in ["TransactionID", "isFraud", "TransactionDT", "TransactionAmt", "ProductCD", "card1",
                "card4", "card6", "addr1", "dist2", "P_emaildomain", "D1", "V258"]:
        assert col in tx.columns
    for col in ["TransactionID", "DeviceType", "DeviceInfo", "id_30", "id_31"]:
        assert col in ident.columns
    assert 0.02 < tx["isFraud"].mean() < 0.06
    assert tx["TransactionID"].is_unique
    assert set(ident["TransactionID"]) <= set(tx["TransactionID"])


def test_labels_are_card_level():
    tx, _ = generate(n_cards=1500, seed=2)
    day = tx["TransactionDT"] // 86400
    uid = tx["card1"].astype(str) + "_" + tx["addr1"].astype(str) + "_" + (day - tx["D1"]).astype(str)
    # nearly every reconstructed card is all-fraud or all-legit (collisions allowed)
    purity = tx.groupby(uid)["isFraud"].agg(lambda s: max(s.mean(), 1 - s.mean()))
    assert (purity == 1).mean() > 0.95
