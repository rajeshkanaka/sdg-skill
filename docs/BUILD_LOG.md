# BUILD_LOG — sdg-skill authoring tool

> Narrative of what was built and when. Append-only. Phase milestones only,
> not per-commit chatter.

---

## Phase 0 — Setup (2026-05-07)

- New directory layout per briefing §5: `backend/`, `cli/`, `ui/`, `schemas/`,
  `patterns/`, `examples/delta-astra/`, `tests/{unit,integration,e2e}/`.
- Existing `sdg_skill/` Python module (Phase 0 skill-generator) left untouched.
  New authoring backend lives in `backend/sdg_skill_authoring/` to avoid name
  collision.
- Reused existing `schema/contract-v1.schema.json` (311 lines, comprehensive
  v1 grammar) by copying to briefing-spec'd path `schemas/contract-v1.schema.json`.
- Authored `patterns/column_patterns.yml` with 33 entries spanning identifiers,
  audit, booleans, PII (email/phone/names), addresses, money, status enums,
  URLs, India (PAN/Aadhaar/GSTIN/PIN), HIPAA (MRN/NPI), Firebase UID,
  geo coords.
- See `docs/DECISIONS.md` for rationale.
- Commit: `a94a802` — chore: scaffold authoring-tool directories + resume guide.

## Phase A — Backend core (2026-05-07)

- Wrote `backend/sdg_skill_authoring/{models,parser,patterns,composer,validator,api}.py`
  using strict TDD: tests first, then implementation.
- 47 unit + 10 integration tests landed green.
- Schema-grammar friction: my `pii.*` and `geo.*` generator namespaces hit
  the existing `GeneratorRef` regex. Renamed to `core.pii_email`,
  `india.phone`, `core.latitude`, etc. Updated patterns.yml + tests.
- Schema-grammar friction #2: composer's `relationships[]` shape used
  `kind: fk` but the schema requires `kind: rows_per_parent` with `child`,
  `parent`, `mean`, `distribution`. Updated composer.
- Schema gained additive fields: `do_not_invent`, `references`, `pii` block
  on `ColumnSpec`. No existing rules removed.
- Pattern coverage on Delta Astra: 80% high-confidence (≥0.7); briefing target 75%.
- Commit: `98739d9` — feat: backend core + tests pass (phase A1-A6).

## Phase B — CLI wizard (2026-05-07)

- `cli/sdg_skill_cli/wizard.py`: typer + questionary; `init|validate|serve`.
- `--non-interactive answers.json` for scripted runs.
- Generated golden output: `examples/delta-astra/expected-specs.md` (688 lines).
- 2 CLI integration tests added.
- Commit: `8ce4d94` — feat: CLI wizard + golden specs.md (phase B).

## Phase C — Web UI + Playwright e2e (2026-05-07)

- Vite + React 18 + TS + Tailwind + Zustand. IBM Plex Sans + JetBrains Mono.
- 4 pages: Upload, Tables, Configure (modal), Review.
- Persistent right-pane YAML preview with 300ms debounced `/compose`.
- Round-trip "Load existing specs.md".
- 5 Playwright e2e scenarios: happy_path, pattern_suggestions, round_trip,
  validation_errors, keyboard_a11y.
- Two compatibility fixes during e2e:
  - Compliance pills had hidden radio inputs; Playwright couldn't click.
    Moved `data-testid` to label + added `tabIndex={0}` for keyboard a11y.
  - Round-trip and validation tests had to wait for the debounced
    auto-compose to populate the textarea.
- Repo total: 130 tests green (`pytest tests/` includes pre-existing 65 +
  new 65).
- Commit: `a1de2fc` — feat: web UI + Playwright e2e (phase C).

## Phase D — Polish + ship (2026-05-07)

- Makefile: `authoring-test|unit|integration|e2e|dev|build|cli` targets.
- `.github/workflows/ci.yml` gained an `authoring-tool` job that runs
  unit + integration + Playwright e2e on every push.
- `docs/BUILD_REPORT.md` written with phase summary, LOC, coverage, test
  counts, limitations, next-reviewer items.
- Commit: see `git log --grep "phase D"`.
