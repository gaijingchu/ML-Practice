.PHONY: format up test

format:
	uvx ruff format
	uvx ruff check --fix

up:
	docker compose up --build

test:
	uv run pytest
