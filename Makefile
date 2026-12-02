# One check: `make check`. Dev tools come from uv (`make install`); the program
# itself needs only Python 3.10+ and gcc.
PY      = uv run --frozen python3
SOURCES = $(shell git ls-files '*.py')

.PHONY: all install run debug check lint lint-strict format-check hidden-state \
	build-check selftest fmt clean

all: check

install:
	uv sync --frozen

run:
	./examshelp

debug:
	PYTHONPATH=. python3 -m pdb -m engine

check: lint lint-strict format-check hidden-state build-check selftest

# 42's lint rule, word for word.
lint:
	uv run --frozen flake8 .
	uv run --frozen mypy . --warn-return-any --warn-unused-ignores \
		--ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

lint-strict:
	uv run --frozen mypy . --strict

format-check:
	uv run --frozen ruff format --check --line-length 79 .

# What flake8 and mypy let through: hidden state, raises without `from`.
hidden-state:
	$(PY) tools/check_python.py $(SOURCES)

# Every reference solution compiles and passes; every stub fails.
build-check:
	$(PY) -m engine.scripts.build_db --check

selftest:
	$(PY) -m engine.scripts.selftest

fmt:
	uv run --frozen ruff format --line-length 79 .

clean:
	find . -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .mypy_cache .ruff_cache
