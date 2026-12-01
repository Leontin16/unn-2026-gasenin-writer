.PHONY: install format lint typecheck test check run

PYTHON := .venv/bin/python
RUFF := .venv/bin/ruff
MYPY := .venv/bin/mypy

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -r requirements-dev.txt

format:
	$(RUFF) format .

lint:
	$(RUFF) format --check .
	$(RUFF) check .

typecheck:
	$(MYPY) bot tests

test:
	$(PYTHON) -m unittest discover -s tests -v

check: lint typecheck test

run:
	$(PYTHON) -m bot
