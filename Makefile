.PHONY: install dev test lint typecheck build review

install:
	pip install -e .

dev:
	pip install -e ".[dev,llm]"

test:
	pytest

lint:
	ruff check .

typecheck:
	mypy src

build:
	python -m build

review:
	aicr review --repo . --all
