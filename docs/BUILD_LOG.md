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

## Phase E — C+ → B+ campaign (2026-05-07)

A self-driven 3-increment lift, taking `reportcard.md` from C+ to B+ by
closing the three worst-graded sections of the universal-data-contract
research. Every increment shipped: schema patch → backend → UI → unit
tests → e2e Playwright → real-Chrome walkthrough → commit + push.

### Increment 1 — pin SHA + DDL flavor (commit `640e838`)

- `spec.schema_reference` is now a structured `{path, sha256, ddl_flavor,
  ddl_version?, pinned_at?}` object. Composer drops the bare
  `spec.schema_ref` string in favour of the new shape; schema oneOf
  preserves backward compat for legacy YAML files.
- `validator.verify_sha_match()` surfaces a typed
  `/spec/schema_reference/sha256` `sha_mismatch` issue when the YAML's
  pin disagrees with the parsed-DDL sha256. The `/validate` endpoint now
  optionally takes `raw_ddl` so the UI can trigger this check.
- Bug fix: `parser.parse_ddl()` normalizes `\r\n → \n` before hashing
  because browsers CRLF-normalize multipart text fields. Without this,
  the `/parse` and `/validate` endpoints produced different SHAs from
  the same DDL bytes.
- Tests: 20 new in `tests/unit/test_schema_reference.py`.
- Real-browser walkthrough: positive (schema_reference + sha256 + flavor
  + validator green) and negative (textarea-edit sha to all-zeros →
  `/spec/schema_reference/sha256` issue path) both passed.
- Closes reportcard.md §2 (C+ → B+).

### Increment 2 — null_policy + per-column null_rate (commit `c63536e`)

- `spec.null_policy` adds `default_null_rate` (0..1), `mechanism`
  (MCAR | MAR | MNAR — Rubin 1976), and a `per_column[]` array. The
  composer emits the block when defaults are set OR any column has a
  rate; `form_from_yaml` round-trips it.
- Composer now always emits a `generator` (defaults to
  `core.lorem_short`) so columns carrying only `null_rate` or `pii`
  still validate.
- UI: Tables page gains a "Null policy" card (3-radio + default-rate
  input). ConfigureModal grows a per-column `null_rate` slider with a
  clear control.
- Tests: 13 unit + 1 e2e Playwright.
- Real-browser walkthrough: MAR + 0.05 default + 0.4 on
  `tblUserMaster.strLastName`, validator green.
- Closes reportcard.md §8 (D → C+, research's #1 most-overlooked
  control).

### Increment 3 — spec.llm directives (commit `6439d4c`)

- `spec.llm` (LLMDirectives \$def) lets the contract pin
  `preferred_model`, `token_budget_per_row`, `batch_size`,
  `output_format` enum, `refusal_handling`, `content_safety` (block
  categories + `pii_invention_policy`), `do_not_invent[]`, and
  `prompt_hints` (realism_target / domain_voice / avoid_phrases).
- Composer auto-lifts every parsed FK column ("table.column",
  lex-sorted) into top-level `do_not_invent[]` — research's most
  LLM-relevant primitive. When `compliance != none`, it also defaults
  `pii_invention_policy: forbid`.
- UI: Review page gains a collapsible "LLM directives" expander with
  six fields and a parsed-FK count annotation.
- Tests: 16 unit + 1 e2e Playwright at increment-3 close. Full suite
  after subsequent parser hardening + mega-review remediation: **213
  passing**.
- Real-browser walkthrough: token_budget=250, output_format=jsonl,
  realism=high; FK columns auto-listed; validator green. (Initial run
  surfaced 44 inline FK columns; the parser hardening landed in
  ADR-012 raised this to 52 by recovering 8 ALTER TABLE audit FKs.)
- Closes reportcard.md §10 (F → C+, worst-graded section).

### Roll-up

- 3 schema patches; 1 SHA-related bug fix.
- 6 commits on main, conventional-prefixed.
- 49 new tests (20 + 13 + 16); 3 new Playwright e2e scenarios; 3 manual
  Chrome walkthroughs documented inline above.
- Reportcard verdict: **C+ → B+**. Sections 2 / 8 / 10 lifted. No row
  remains at F or D−.
