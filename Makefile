.PHONY: help install test lint format typecheck demo demo-fake clean \
	authoring-test authoring-unit authoring-integration authoring-e2e \
	authoring-dev authoring-build authoring-cli ui-install ui-build ui-dev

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
	rm -rf runs/ .pytest_cache/ .ruff_cache/ .mypy_cache/ htmlcov/ .coverage ui/dist ui/.vite

# ============================================================
# Authoring tool (backend/ + cli/ + ui/)
# ============================================================

authoring-test: authoring-unit authoring-integration authoring-e2e ## Full authoring test suite (unit + integration + e2e).

authoring-unit: ## Authoring unit tests.
	PYTHONPATH=backend:cli uv run pytest tests/unit -q

authoring-integration: ## Authoring integration tests (FastAPI TestClient + CLI subprocess).
	PYTHONPATH=backend:cli uv run pytest tests/integration -q

authoring-e2e: ui-build ## Authoring Playwright e2e — boots uvicorn + vite preview.
	PYTHONPATH=backend:cli uv run pytest tests/e2e -q --browser chromium

authoring-dev: ## Run uvicorn + Vite dev server (two terminals: prefer the one-liner below).
	@echo "Run in two terminals:"
	@echo "  1) uvicorn sdg_skill_authoring.api:app --reload (PYTHONPATH=backend)"
	@echo "  2) cd ui && pnpm dev"

authoring-build: ui-build ## Build UI bundle.

authoring-cli: ## Generate specs.md for the Delta Astra schema (golden answers).
	PYTHONPATH=backend:cli python -m sdg_skill_cli.wizard init \
		examples/delta-astra/schema.sql \
		--non-interactive examples/delta-astra/answers.json \
		--output examples/delta-astra/expected-specs.md \
		--quiet

ui-install: ## pnpm install in ui/
	cd ui && pnpm install

ui-build: ## pnpm build in ui/
	cd ui && pnpm build

ui-dev: ## pnpm dev in ui/ (auto-reloads)
	cd ui && pnpm dev
