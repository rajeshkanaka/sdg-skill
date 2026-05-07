# RESUME_AUTHORING.md — read this first if resuming the authoring-tool build

> **What this is.** A self-contained resume guide for the
> "schema-aware specs.md authoring tool" build kicked off 2026-05-07.
> If you (a future Claude session, post-compact) are reading this, you are
> mid-build. Continue from the **NEXT STEP** below.

---

## What we are building

A working local tool that takes `schema.sql` → produces a valid `specs.md`
(YAML `DatasetContract`) via two surfaces:
1. **Web UI** (primary) — React + Vite + TS + Tailwind + RJSF + Zustand.
2. **CLI wizard** — questionary + typer.

Backed by a FastAPI server (`backend/`) that wraps a sqlglot parser, a
regex pattern matcher, a ruamel.yaml round-trip composer, and a
jsonschema validator.

The *full* original briefing was pasted at the start of this conversation
("AGENT BRIEFING: Build sdg-skill"). Re-paste it into context if you need
the full §6 phase breakdown and §8 Definition of Done.

## Where the new code lives (do NOT touch the existing `sdg_skill/` package)

```
backend/
  pyproject.toml
  sdg_skill_authoring/      # new package (avoid name clash with /sdg_skill)
    __init__.py
    parser.py
    patterns.py
    composer.py
    validator.py
    api.py
    models.py
cli/
  pyproject.toml
  sdg_skill_cli/
    __init__.py
    wizard.py
ui/
  package.json
  vite.config.ts
  src/
    pages/{Upload,Tables,Configure,Review}.tsx
    components/
    store/
    lib/api.ts
    types/
    App.tsx
schemas/
  contract-v1.schema.json   # canonical contract grammar (single source of truth)
patterns/
  column_patterns.yml       # 33 entries
examples/delta-astra/
  schema.sql                # copy of /schema.sql
  expected-specs.md         # golden output (created in Phase A4)
tests/
  unit/
  integration/
  e2e/                       # Playwright Python
docs/
  BUILD_LOG.md              # narrative
  DECISIONS.md              # design choices
  ARCHITECTURE.md           # component diagram
  BUILD_REPORT.md           # final, written in Phase D
```

The pre-existing `sdg_skill/` Python module (Phase 0 skill-generator) is
**unrelated** and must be left untouched. It is the LLM-prompt generator,
not the contract authoring tool.

## Phase status (as of last commit)

Read `git log --oneline -- backend/ cli/ ui/ schemas/ patterns/` to see
real progress. The **NEXT STEP** below is the planning intent; if git
disagrees, trust git.

| Phase | Goal | Done? |
|---|---|---|
| 0 | Directory layout, configs, docs scaffolding | check `git log --grep "phase 0"` |
| A1 | Schema + patterns library | check `git log --grep "phase A1"` |
| A2 | parser.py + tests | check `git log --grep "phase A2"` |
| A3 | patterns.py + tests | check `git log --grep "phase A3"` |
| A4 | composer.py + tests | check `git log --grep "phase A4"` |
| A5 | validator.py + tests | check `git log --grep "phase A5"` |
| A6 | api.py + integration tests | check `git log --grep "phase A6"` |
| B | CLI wizard | check `git log --grep "phase B"` |
| C | Web UI | check `git log --grep "phase C"` |
| C-tests | Playwright E2E | check `git log --grep "phase C-tests"` |
| D | BUILD_REPORT.md + DoD | check `git log --grep "phase D"` |
| E (incr 1/3) | Pin SHA + DDL flavor in YAML | commit `640e838` |
| E (incr 2/3) | null_policy MCAR/MAR/MNAR + per-column null_rate | commit `c63536e` |
| E (incr 3/3) | spec.llm directives + auto FK do_not_invent | commit `6439d4c` |

## NEXT STEP

1. `cd /Users/rajesh/side-track/sdg-skill`
2. `git log --oneline -10` — see the most recent commit on the authoring work.
3. Look at the commit message to identify which phase you finished last.
4. Pick the next pending task from `TaskList` (in this session) or by
   reading `docs/BUILD_LOG.md` (last bullet).
5. Run `cd backend && uv pip install -e ".[dev]"` if backend deps are
   not yet installed in `.venv`.
6. Run `pytest tests/unit -x` — should be green if Phase A is done.
7. Continue with the next phase's TDD loop (write failing test, implement,
   green, commit).

## Definition of Done (briefing §8 — stop only when ALL true)

- [x] `make test` passes (unit + integration + e2e). 181 green at 2026-05-07.
- [x] `pytest tests/e2e/` runs Playwright scenarios green.
      (5 original + null_policy + llm_directives = 7 e2e scenarios.)
- [x] CLI `--non-interactive answers.json` produces a valid `specs.md`.
- [x] Web UI `make dev` walks the pages keyboard-only without console errors.
- [x] `examples/delta-astra/expected-specs.md` exists.
- [x] `docs/BUILD_LOG.md`, `DECISIONS.md`, `ARCHITECTURE.md`, `README.md` filled.
- [x] `.github/workflows/ci.yml` parses as YAML.
- [x] `git log --oneline` shows clean atomic commits with `feat:|fix:|test:|docs:|refactor:|chore:` prefixes.
- [x] `docs/BUILD_REPORT.md` exists with phase summary, LOC, coverage, test counts.

### Phase E DoD (C+ → B+ campaign — 2026-05-07)

- [x] 3 schema patches (incr 1/2/3) — `spec.schema_reference`,
      `spec.null_policy`, `spec.llm`.
- [x] 49 new unit tests across `test_schema_reference.py`,
      `test_null_policy.py`, `test_llm_directives.py`.
- [x] 2 new Playwright e2e scenarios (`test_e2e_null_policy.py`,
      `test_e2e_llm_directives.py`).
- [x] 3 manual real-Chrome walkthroughs documented in
      `docs/BUILD_LOG.md`.
- [x] `reportcard.md` regraded C+ → B+.
- [x] 6 conventional-prefix commits pushed to `origin/main`.

## If you hit `IMPASSE.md`

The briefing §11 says: stop and write `IMPASSE.md` if a single test fails
5 iterations on the same root cause, or you've burned >50K tokens on one
problem. Do not loop indefinitely.

## Anti-patterns the original briefing called out (briefing §10)

- Do not hardcode Delta Astra-specific logic.
- Do not bypass JSON Schema validation anywhere.
- Do not invent fields not in the schema; update the schema first.
- Do not use `localStorage` as canonical; YAML on disk is canonical.
- Do not write logic in JSX; logic goes in `lib/` and `store/`.
- Do not use a non-roundtrip YAML library.
- Do not silently catch parser exceptions.
- Do not pause to ask the user clarifying questions.
- Do not commit secrets, .env files, or large binaries.
