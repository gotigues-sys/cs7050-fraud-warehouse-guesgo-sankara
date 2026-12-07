"""End-to-end run on a small synthetic dataset in a throwaway database.

Skipped automatically when no PostgreSQL server is reachable with the current PG* settings.
"""

import shutil
import subprocess
import uuid

import pytest

from frauddw import assoc, etl, mining, olap, quality
from frauddw.config import load_config
from frauddw.db import DB


def _server_available() -> bool:
    if shutil.which("psql") is None:
        return False
    return subprocess.run(["psql", "-X", "-d", "postgres", "-Atc", "select 1"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not _server_available(), reason="no PostgreSQL server reachable")


@pytest.fixture()
def cfg(tmp_path):
    cfg = load_config("configs/synthetic.yaml")
    cfg["data"]["raw_dir"] = str(tmp_path / "raw")
    cfg["data"]["synthetic"] = {"n_cards": 1200, "n_days": 182, "seed": 3}
    cfg["database"]["dbname"] = f"frauddw_test_{uuid.uuid4().hex[:8]}"
    cfg["reports"] = {"dir": str(tmp_path / "reports"), "figures_dir": str(tmp_path / "reports" / "figures")}
    cfg["classification"].update({"n_bootstrap": 20, "random_kfold_k": 3, "gbdt": {
        **cfg["classification"]["gbdt"], "n_estimators": 40}})
    yield cfg
    subprocess.run(["psql", "-X", "-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{cfg["database"]["dbname"]}"'],
                   capture_output=True)


def test_full_pipeline(cfg, tmp_path):
    etl.run(cfg)
    db = DB.from_config(cfg)
    checks = quality.run_checks(db)
    assert [c.name for c in checks if c.status == "FAIL"] == []
    quality.write_report(cfg)

    olap.run(cfg)
    psi = db.query_df("SELECT * FROM dw.mv_drift_psi")
    assert len(psi) > 0 and (psi["psi"] >= 0).all()
    # the daily cube rolls up exactly to the fact table
    assert int(db.scalar("SELECT sum(txn_count) FROM dw.mv_cube_daily")) == \
        int(db.scalar("SELECT count(*) FROM dw.fact_transaction"))

    assoc.run(cfg)
    mining.run(cfg)
    for rel in ["data_quality.md", "olap/olap_report.md", "assoc/assoc_report.md",
                "classification/classification_report.md", "classification/leakage_gap.csv"]:
        assert (tmp_path / "reports" / rel).exists(), rel
