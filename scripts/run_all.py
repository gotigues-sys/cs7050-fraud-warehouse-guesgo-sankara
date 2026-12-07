"""Run the whole project with one command: ETL -> data quality -> OLAP + drift -> rules -> classification.

Usage:
    python scripts/run_all.py --config configs/default.yaml        # real IEEE-CIS data
    python scripts/run_all.py --config configs/synthetic.yaml      # smoke test, no download needed
    python scripts/run_all.py --config configs/default.yaml --only olap assoc
"""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from frauddw import assoc, etl, mining, olap, quality  # noqa: E402
from frauddw.config import load_config  # noqa: E402

STEPS = {
    "etl": etl.run,
    "quality": quality.write_report,
    "olap": olap.run,
    "assoc": assoc.run,
    "classification": mining.run,
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--only", nargs="+", choices=list(STEPS), help="run only these steps, in pipeline order")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(args.config)
    for name, fn in STEPS.items():
        if args.only and name not in args.only:
            continue
        t0 = time.time()
        logging.info("==> %s", name)
        fn(cfg)
        logging.info("<== %s (%.1f s)", name, time.time() - t0)


if __name__ == "__main__":
    main()
