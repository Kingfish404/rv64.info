PYTHON ?= python3
PORT ?= 8080

.PHONY: site rebuild verify check-probes encode-loops serve

site:
	$(PYTHON) -B scripts/report.py

rebuild:
	$(PYTHON) -B scripts/results.py
	$(PYTHON) -B scripts/report.py
	$(PYTHON) -B scripts/verify.py

verify:
	$(PYTHON) -B scripts/verify.py

check-probes:
	$(PYTHON) -B scripts/run.py
	$(PYTHON) -B scripts/run.py --task values
	$(PYTHON) -B scripts/run.py --task cache

encode-loops:
	$(PYTHON) -B scripts/encode_loops.py

serve:
	$(PYTHON) -m http.server --directory docs --bind 127.0.0.1 $(PORT)
