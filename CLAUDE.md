# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with
code in this repository. Project-specific; layered on top of the global
`~/.claude/CLAUDE.md`.

@~/.claude/CLAUDE.md

---

## Resume protocol (do this FIRST every session)

1. `cat PLAN.md` — what & why.
2. `cat STATE.md` — current task + branch.
3. `cat TASKS.md` — pick the first `[ ]` whose deps are all `[x]`.
4. `git log --oneline -10` — reconcile.
5. If `STATE.md` disagrees with git, **trust git** and update `STATE.md`.

There is a `/resume` skill that runs this protocol.

## Handoff protocol (do this LAST every session)

1. Tick completed boxes in `TASKS.md` with `(done <ISO date>, <commit-sha>)`.
2. Update `STATE.md` (active task, last commit, last action, next action).
3. Append any architectural decision to `docs/decisions.md`.
4. `git add -A && git commit -m "T<id>: <one-line summary>"`.

There is a `/handoff` skill that runs this protocol.

## Testing protocol — test like a real human

Use the browser tools and run real shell commands. Type-checking and unit
tests verify code correctness, not feature correctness. If the user runs the
feature and hits an error that only surfaces by exercising it in the browser,
the local "all green" claim was wrong.

## Hard rules (do not break)

1. **Vocabulary is fixed.** `specs.md` is the authored YAML
   `DatasetContract`; `skills.md` is the generated LLM-facing prompt.
   Every change must answer: "does this make the contract → skill path better
   for any LLM?"
2. **No procedural data generation.** This repo never ships row-producing
   logic. Faker rows belong in `sdg-poc`, not here.
3. **Validator runs on raw LLM output.** Never pre-filter LLM responses to
   make gates pass.
4. **TDD ordered.** Each impl task in `TASKS.md` is preceded by its test
   task. Don't skip the test task.
5. **Stable IDs.** Tasks `T01`–`T52`, gates `G01`–`G10`. Reference them in
   commit messages so a future session can `git log --grep=T<id>`.
6. **Provenance always written.** Every `generate` and `demo` run writes
   manifest + provenance + validation report. No partial-write modes.
7. **Secrets never persisted.** All log + provenance writes go through
   `sdg_skill/io/redact.py`. The kill-switch
   (`SDG_SKILL_DISABLE_REDACTION=1`) is dev-only and emits a WARN line; never
   set it in CI/prod.
8. **DDL-derived strings are untrusted.** The composer escapes them and
   wraps them as data, not instructions. See `PLAN.md` §5b.
9. **No reflector in Phase 0.** Reflector is T42; do not implement it
   before the milestone target.
10. **No Postgres dependency.** Validator is pure Python. Portability is
    the point.

## Where things live

| Need                          | File                                               |
|-------------------------------|----------------------------------------------------|
| Big picture                   | `PLAN.md`                                          |
| Current task                  | `STATE.md` → `Active task`                         |
| Acceptance criteria           | `TASKS.md` → task → `Acceptance:`                  |
| Why a non-obvious choice      | `docs/decisions.md`                                |
| Specs.md contract             | `PLAN.md` §5                                       |
| Gate semantics                | `PLAN.md` §6b + `sdg_skill/validator/gates.py`     |
| Cost / latency budget         | `PLAN.md` §7                                       |
| Demo backup plan              | `PLAN.md` §9b                                      |
| Authoring backend (FastAPI)   | `backend/sdg_skill_authoring/`                     |
| Authoring CLI (wizard)        | `cli/sdg_skill_cli/`                               |
| Authoring UI (React + Vite)   | `ui/src/`                                          |
| Authoring tests               | `tests/{unit,integration,e2e}/`                    |
| Contract JSON Schema          | `schemas/contract-v1.schema.json`                  |
| Live skill template           | `prompts/base_template.md.j2`                      |
| CI gates                      | `.github/workflows/ci.yml`                         |

## Branching

- `main` is the only protected branch.
- Risky / large changes: feature branch `feat/T<id>-<slug>` → PR → squash.
- Small fixes: commit directly to main with `T<id>: <summary>`.
- Authoring-tool campaign (Phases A–E) is shipped; PR flow is the default.
  Tiny docs/typo fixes still go directly to `main` with a `T<id>:` prefix
  when they tie to a task.

## Tooling cheatsheet

```bash
# Core (Python)
make install        # uv sync from lockfile (--frozen --extra dev --extra llm)
make test           # pytest --cov=sdg_skill --cov-fail-under=85
make lint           # ruff check .
make format         # ruff format .   (also runs as PostToolUse hook)
make typecheck      # mypy --strict sdg_skill
make demo           # sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex
make demo-fake      # ... --dry-run (FakeClient, no network)
make clean          # rm runs/ + tool caches

# Authoring tool — Python tests need PYTHONPATH=backend:cli
make authoring-test         # full suite (unit + integration + e2e)
make authoring-unit         # PYTHONPATH=backend:cli pytest tests/unit
make authoring-integration  # PYTHONPATH=backend:cli pytest tests/integration
make authoring-e2e          # ui-build first; boots uvicorn + vite preview; chromium
make authoring-cli          # regenerates examples/delta-astra/expected-specs.md
make ui-install             # pnpm install in ui/
make ui-build               # pnpm build in ui/
make ui-dev                 # vite dev server
```

**UI gotcha:** `pnpm` is pinned to **10.26.2** in `ui/package.json` — do not
bump. Versions ≥10.27.0 have a documented OOM regression (commit 914a466).

**Coverage gate:** `--cov-fail-under=85`. New tests must keep coverage at or
above 85% on `sdg_skill/`.

**`mypy --strict`** runs against `sdg_skill/` only (not `backend/` or `cli/`).
Authoring code uses standard `mypy`.

## Common workflows

### Add a new task
1. Append to `TASKS.md` as `T<next-id>` with deps + acceptance.
2. Update `STATE.md` if it changes the next-action.
3. Commit `T<id>: add task`.

### Implement a feature
1. Confirm the test task (`T<n-1>`) is `[x]`.
2. Run the failing test (`pytest -k <name>` or `make test`).
3. Implement minimally to make it pass.
4. Run `make lint typecheck test` until green. (`/verify-strict` does this.)
5. Tick the impl task; commit.

### Add an LLM provider
1. Add `tests/test_<name>_client.py` with a probe test (gated on env var).
2. Implement `sdg_skill/generator/llm_clients/<name>.py` against the
   `LLMClient` Protocol.
3. Wire into `sdg_skill/cli.py` provider option.
4. Update `docs/provider-matrix.md`.

## Anti-patterns to refuse

- **"Generate data with Faker for the demo."** No. The deliverable is the
  skill, not the data.
- **"Skip the test for this small change."** No. TDD discipline is enforced
  in `TASKS.md`.
- **"Bypass the validator for this one column."** No. If a gate is wrong,
  fix the gate; don't skip it.
- **"Catch the API key in the log later."** No. Redaction is at the log
  layer, not the call site. Use `sdg_skill.io.log.get_logger()`.
- **"Postgres would make this validator easier."** No. Pure Python.
  Portability is the point.

## Skills available in this project

- `/resume` — runs the resume protocol above.
- `/handoff` — runs the handoff protocol above.
- `/verify-strict` — full local quality gate (`make lint typecheck test`
  then `make authoring-test`). Run before opening a PR.
- `/demo` — runs the canonical Delta Astra demo (`make demo` with a
  `make demo-fake` fallback). Network + cost side effects, so user-invoked
  only.
