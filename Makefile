PYTHON ?= python

.PHONY: test package check

test:
	$(PYTHON) -S scripts/engine.py selftest

package:
	$(PYTHON) scripts/build.py

check: test
	$(PYTHON) -S scripts/engine.py --version
