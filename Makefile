PYTHON ?= python3
export PYTHONPATH := src
export PYTHONDONTWRITEBYTECODE := 1
.PHONY: run test desk bench container
run:
	$(PYTHON) scripts/demo.py
test:
	$(PYTHON) -m unittest discover -s tests -v
desk:
	$(PYTHON) -m bondledger serve
bench:
	$(PYTHON) scripts/bench.py
container:
	docker build -t ledgerline . && docker run --rm ledgerline
