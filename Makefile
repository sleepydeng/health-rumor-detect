.PHONY: setup test lint run seed clean

setup:
	python -m venv .venv
	python -m pip install -U pip
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

seed:
	python scripts/build_seed.py

run:
	python -m uvicorn hrd.serving.api:app --reload

clean:
	rm -rf .venv .pytest_cache **/__pycache__ *.egg-info
