PYTHON ?= python3
CONFIG ?= configs/qwen3.5-9b-4bit.json
RESULTS = $(filter-out %.yield.json,$(wildcard results/*.json))
ALL_RESULTS = $(filter-out %.yield.json results/reproduced/%,$(wildcard results/*.json results/*/*.json))

.PHONY: test verify reproduce dataset figures

test:
	$(PYTHON) -m unittest discover -s tests -t . -v

# No model needed: re-grade every saved answer and rebuild the tables.
verify:
	$(PYTHON) -m spicebench.report $(ALL_RESULTS) --verify
	$(if $(RESULTS),$(PYTHON) -m spicebench.report $(RESULTS))

reproduce:
	PYTHON=$(PYTHON) scripts/reproduce.sh $(CONFIG)

dataset:
	$(PYTHON) -m spicebench.export

figures:
	$(PYTHON) -m spicebench.figure
