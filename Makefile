PYTHON ?= python
DATASET ?= all
FORCE ?=

.PHONY: setup download-data verify-data verify-slugs train-all evaluate test serve

setup:
	uv venv env --python 3.12
	uv pip install --index-strategy unsafe-best-match --python env/bin/python -r requirements.txt

download-data:
	$(PYTHON) scripts/download_data.py --dataset $(DATASET) $(if $(FORCE),--force,)

verify-data:
	$(PYTHON) scripts/verify_data.py --dataset $(DATASET)

verify-slugs:
	$(PYTHON) scripts/download_data.py --verify-slugs --dataset $(DATASET)

train-all:
	$(PYTHON) -m src.train --dataset baf --model all --config configs/baf.yaml
	$(PYTHON) -m src.train --dataset paysim --model all --config configs/paysim.yaml
	$(PYTHON) -m src.train --dataset ieee_cis --model all --config configs/ieee_cis.yaml
	$(PYTHON) -m src.train --dataset ibm_aml --model all --config configs/ibm_aml.yaml
	$(PYTHON) -m src.train --dataset elliptic --model all --config configs/elliptic.yaml

evaluate:
	$(PYTHON) -c "from pathlib import Path; from src.evaluation.reporting import update_comparison_tables; print(update_comparison_tables(Path('reports')).to_string(index=False))"

test:
	$(PYTHON) -m pytest tests -q

serve:
	$(PYTHON) -m uvicorn src.api.app:app --host 0.0.0.0 --port 8080
