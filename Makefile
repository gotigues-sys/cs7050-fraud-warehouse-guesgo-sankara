CONFIG ?= configs/default.yaml
PY     ?= python

.PHONY: all synthetic data test clean

all:            ## run the full pipeline on the real data
	$(PY) scripts/run_all.py --config $(CONFIG)

synthetic:      ## smoke test on generated data (no download needed)
	$(PY) scripts/run_all.py --config configs/synthetic.yaml

data:           ## download the IEEE-CIS files with the Kaggle CLI (accept the competition rules first)
	kaggle competitions download -c ieee-fraud-detection -p data/raw
	unzip -o data/raw/ieee-fraud-detection.zip train_transaction.csv train_identity.csv -d data/raw

test:
	$(PY) -m pytest -q

clean:
	rm -rf reports/synthetic data/raw_synthetic .pytest_cache
