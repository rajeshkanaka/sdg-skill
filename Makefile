.PHONY: help install test lint format typecheck demo demo-fake clean

help: ## Show this help.
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

install: ## Install all deps from the lockfile.
	uv sync --frozen --extra dev --extra llm

test: ## Run pytest with coverage gate (≥85%).
	uv run pytest --cov=sdg_skill --cov-fail-under=85 --cov-report=term-missing

lint: ## Run ruff check.
	uv run ruff check .

format: ## Run ruff format.
	uv run ruff format .

typecheck: ## Run mypy --strict on sdg_skill.
	uv run mypy --strict sdg_skill

demo: ## End-to-end demo against Delta Astra (Vertex Gemini, real LLM call).
	uv run sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex

demo-fake: ## End-to-end demo with FakeClient (no network).
	uv run sdg-skill demo --schema examples/schemas/delta_astra.sql --dry-run

clean: ## Remove run dirs + tool caches.
	rm -rf runs/ .pytest_cache/ .ruff_cache/ .mypy_cache/ htmlcov/ .coverage
