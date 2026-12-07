.PHONY: test lint typecheck fake check
test:
	uv run pytest
lint:
	uv run ruff check .
typecheck:
	uv run mypy --strict src
fake:
	uv run pitv-hub --fake
check: lint typecheck test
