# CLAUDE.md — sdg-skill project guidance

> Project-specific instructions for any AI assistant (Claude, Codex, etc.)
> working in this repo. Layered on top of the user's global `~/.claude/CLAUDE.md`.

@~/.claude/CLAUDE.md

---

## Resume protocol (do this FIRST every session)

1. `cat /Users/rajesh/side-track/sdg-skill/PLAN.md` — what & why.
2. `cat /Users/rajesh/side-track/sdg-skill/STATE.md` — current task + branch.
3. `cat /Users/rajesh/side-track/sdg-skill/TASKS.md` — pick first `[ ]`
   whose deps are all `[x]`.
4. `git -C /Users/rajesh/side-track/sdg-skill log --oneline -10` — reconcile.
5. If STATE.md disagrees with `git`, **trust git** and update STATE.md.

## Handoff protocol (do this LAST every session)

1. Tick completed boxes in `TASKS.md` with `(done <ISO date>, <commit-sha>)`.
2. Update `STATE.md` (active task, last commit, last action, next action).
3. Append any architectural decision to `docs/decisions.md`.
4. `git add -A && git commit -m "T<id>: <one-line summary>"`.

# Most Important Testing protocol

Test like a real human developer using browser tools and running real shell commands. When the user runs this and they get some new errors which can only be seen if you run it like a real human, then your 5 marks will immediately get reduced and your 1 pride star will be lost. You have only 10 pride stars, so don't lose any.

## Hard rules for this codebase

1. **Vocabulary is fixed.** `specs.md` is the authored YAML
   `DatasetContract`; `skills.md` is the generated LLM-facing prompt/skill.
   Every change must answer "does this make the contract-to-skill path
   better for any LLM?"
2. **No procedural data generation.** This repo never ships row-producing
   logic. If you find yourself writing a Faker call to emit data into a
   CSV, stop — that belongs in `sdg-poc`, not here.
3. **Validator runs on raw LLM output.** Never pre-filter LLM responses to
   make gates pass. The whole point is to detect when the LLM gets it wrong.
4. **TDD ordered.** Each implementation task is preceded by its test task
   in `TASKS.md`. Don't skip the test task.
5. **Stable IDs.** Tasks are `T01`–`T48`. Gates are `G01`–`G10`. Reference
   them in commit messages so a future session can `git log --grep`.
6. **Provenance always written.** Every `generate` and `demo` run writes
   manifest + provenance + validation_report. No partial-write modes.
7. **Secrets never persisted.** All log + provenance writes go through
   `sdg_skill/io/redact.py`. The kill-switch (`SDG_SKILL_DISABLE_REDACTION=1`)
   is dev-only and emits a WARN line; never set it in CI/prod.
8. **DDL-derived strings are untrusted.** Composer escapes them and wraps
   them as data, not instructions. See PLAN.md §5b.
9. **No reflector in Phase 0.** Reflector is T42; do not implement it before
   the milestone target.
10. **No Postgres dependency.** Validator is pure Python. The whole point
    is portability.

## Where things live

| Need                          | File                                               |
|-------------------------------|----------------------------------------------------|
| Big picture                   | `PLAN.md`                                          |
| Current task                  | `STATE.md` → `Active task`                         |
| Acceptance criteria           | `TASKS.md` → task → `Acceptance:`                  |
| Why a non-obvious choice?     | `docs/decisions.md`                                |
| Specs.md contract             | `PLAN.md` §5                                       |
| Gate semantics                | `PLAN.md` §6b + `sdg_skill/validator/gates.py`     |
| Cost / latency budget         | `PLAN.md` §7                                       |
| Demo backup plan              | `PLAN.md` §9b                                      |
| Authoring backend (FastAPI)   | `backend/sdg_skill_authoring/`                     |
| Authoring CLI (wizard)        | `cli/sdg_skill_cli/`                               |
| Authoring UI (React + Vite)   | `ui/src/`                                          |
| Authoring tests               | `tests/{unit,integration,e2e}/`                    |

## Branching

- `main` is the only protected branch.
- For risky / large changes: feature branch `feat/T<id>-<slug>` → PR → squash.
- For small fixes: commit directly to main with `T<id>: <summary>`.
- Authoring-tool campaign (Phases A–E) is shipped; PR flow is the default.
  Small docs/typo fixes still go directly to `main` with a `T<id>:` prefix
  when they tie to a task.

## Common workflows

### Add a new task
1. Append to `TASKS.md` as `T<next-id>` with deps + acceptance.
2. Update `STATE.md` if it changes the next-action.
3. Commit with `T<id>: add task`.

### Implement a feature
1. Confirm the test task (`T<n-1>`) is `[x]`.
2. Run the failing test (`pytest -k <name>` or `make test`).
3. Implement minimally to make it pass.
4. Run `make lint typecheck test` until green.
5. Tick the impl task; commit.

### Add an LLM provider
1. Add a `tests/test_<name>_client.py` with a probe test (gated on env var).
2. Implement `sdg_skill/generator/llm_clients/<name>.py` against the
   `LLMClient` Protocol.
3. Wire into `sdg_skill/cli.py` provider option.
4. Update `docs/provider-matrix.md`.

## Anti-patterns to refuse

- **"Let me just generate data with Faker for the demo."** — No. The
  deliverable is the skill, not the data.
- **"I'll skip the test for this small change."** — No. TDD discipline is
  enforced in `TASKS.md`.
- **"Let me bypass the validator for this one column."** — No. If a gate
  is wrong, fix the gate; don't skip it.
- **"I'll catch the API key in the log later."** — No. Redaction is at the
  log layer, not the call site. Use `sdg_skill.io.log.get_logger()`.
- **"Postgres would make this validator easier."** — No. Pure Python.
  Portability is the point.

## Tooling cheatsheet

```bash
make install        # uv sync from lockfile
make test           # pytest --cov=sdg_skill --cov-fail-under=85
make lint           # ruff check
make format         # ruff format
make typecheck      # mypy --strict sdg_skill
make demo           # sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex
make demo-fake      # sdg-skill demo ... --dry-run (FakeClient, no network)
make clean          # rm -rf runs/ .pytest_cache/ .ruff_cache/ .mypy_cache/

# Authoring tool (backend/ + cli/ + ui/) — Python tests need PYTHONPATH=backend:cli
make authoring-test         # full suite: unit + integration + e2e (Playwright)
make authoring-unit         # PYTHONPATH=backend:cli pytest tests/unit
make authoring-integration  # PYTHONPATH=backend:cli pytest tests/integration
make authoring-e2e          # ui-build then tests/e2e (chromium); boots uvicorn + vite preview
make authoring-cli          # regenerate examples/delta-astra/expected-specs.md
make ui-install             # pnpm install in ui/
make ui-build               # pnpm build in ui/
make ui-dev                 # vite dev server

# UI gotcha: pnpm is pinned to 10.26.2 in ui/package.json — do not bump.
# pnpm 10.27.0+ has a documented OOM regression (see commit 914a466).
```
