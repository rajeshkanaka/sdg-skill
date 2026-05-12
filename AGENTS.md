# AGENTS.md

## Cursor Cloud specific instructions

### Services overview

| Service | Start command | Port | Notes |
|---------|---------------|------|-------|
| FastAPI backend | `PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000` | 8000 | Pure Python, no DB |
| Vite dev server | `make ui-dev` (or `cd ui && pnpm dev`) | 5173 | Proxies `/api` to `:8000` |

### Key commands

See `CLAUDE.md` → "Tooling cheatsheet" for the full list. Quick reference:

- **Lint**: `make lint`
- **Typecheck**: `make typecheck` (runs `mypy --strict` on `sdg_skill/` only)
- **Core tests**: `make test` (pytest with ≥85% coverage gate)
- **Authoring unit tests**: `make authoring-unit`
- **Authoring integration tests**: `make authoring-integration`
- **Authoring e2e tests**: `make authoring-e2e` (builds UI first, then runs Playwright Chromium)
- **Full authoring suite**: `make authoring-test`
- **Compose (no LLM)**: `uv run sdg-skill compose examples/schemas/delta_astra.sql --spec examples/delta-astra/expected-specs.md --out /tmp/skills.md`

### Gotchas

- **`ui/index.html`** is a required Vite scaffold file. If missing, `pnpm build`, `pnpm dev`, and e2e tests all fail. It was not present in the original repo and had to be created.
- **pnpm is pinned to 10.26.2** — versions ≥10.27.0 have a documented OOM regression (see commit `914a466`). Do not upgrade.
- **esbuild build scripts warning** from pnpm is cosmetic — the UI builds and runs fine despite the "Ignored build scripts: esbuild" message.
- **`--dry-run` flag** referenced in `make demo-fake` does not exist in the current CLI. To test compose without LLM credentials, use the `compose` verb directly.
- **Authoring tests** need `PYTHONPATH=backend:cli` — the Makefile handles this, but if running pytest manually, set it explicitly.
- **`make test`** includes e2e tests, so Playwright Chromium must be installed (`uv run playwright install --with-deps chromium`).
- **Network-gated tests** (Vertex AI probe) are skipped unless `SDG_SKILL_RUN_NETWORK_TESTS=1` is set. These require Google Cloud credentials.
- **No database dependency** — the entire project is pure Python + Node. No Postgres, Redis, or Docker needed.
