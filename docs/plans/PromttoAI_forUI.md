

------

~~~markdown
# AGENT BRIEFING: Build `sdg-skill` — Schema-Aware Synthetic Data Contract Authoring Tool

## 1. Mission

Build a working local tool that takes a `schema.sql` file as input and produces a valid `specs.md` (YAML data contract) via two surfaces: a CLI wizard and a web UI. The web UI is the primary deliverable. The tool will be used by 1–3 year experience engineers at a consulting firm. Simplicity beats sophistication. Round-trip safety beats feature breadth.

You operate autonomously. Make decisions, log them in `DECISIONS.md`, and proceed. Do not pause to ask clarifying questions. Iterate until the acceptance tests in §8 pass.

## 2. Working Directory & Test Asset

- **Project root:** `/Users/rajesh/side-track/sdg-skill/`
- **Canonical test schema:** `/Users/rajesh/side-track/sdg-skill/schema.sql` (Delta Astra — real DDL with FKs and varied columns; this is your only end-to-end fixture)
- **Initial template reference:** the existing `specs-template.md` and `Universal_Data_Contract_Reference_Guide.docx` in the same directory. Read them first.

## 3. Non-Negotiables (architectural invariants — never violate)

1. **YAML is the canonical artifact.** The UI is an authoring surface, not a separate data store. Every form action produces YAML; every YAML file can be reopened in the form without loss.
2. **One source of truth for the grammar:** `schemas/contract-v1.schema.json` (JSON Schema Draft 2020-12). Both the YAML validator and the form fields are derived from this file. If a field exists in the form but not the schema, it's a bug.
3. **Round-trip preservation.** Use `ruamel.yaml` (not `pyyaml`). Comments, key ordering, and quoting style must survive a load→edit→save cycle. Add a CI test that proves it.
4. **Local-only, zero-auth, zero-cloud.** The tool runs on the engineer's laptop. No external API calls except optionally to LLMs for actual data generation (out of scope for this build).
5. **Pattern library is data, not code.** Column-name → generator suggestions live in `patterns/column_patterns.yml`, not hardcoded.
6. **TDD throughout.** Write the failing test first. Implement. Watch it pass. Commit.
7. **Atomic commits** with prefix: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`. One logical change per commit.
8. **Accessibility floor:** WCAG 2.1 AA. Keyboard navigable, labeled inputs, sufficient contrast.

## 4. Tech Stack (decided — do not re-evaluate)

| Layer | Choice | Reason |
|---|---|---|
| Backend language | Python 3.11+ | sqlglot is best-in-class; the team uses Python |
| Backend framework | FastAPI | Async, OpenAPI-native, runs locally with uvicorn |
| SQL parser | sqlglot | Multi-dialect AST (PostgreSQL, MySQL, SQL Server, Oracle) |
| YAML I/O | ruamel.yaml | Round-trip preserves comments and ordering |
| JSON Schema | jsonschema (>=4.18) | Draft 2020-12 support |
| CLI prompts | questionary | Cleaner than `input()` and stable |
| Frontend | React 18 + Vite + TypeScript | Fast iteration, type-safe |
| Styling | Tailwind CSS | Standard, no theming bikeshed |
| Form rendering | @rjsf/core (react-jsonschema-form) | Drives the form from JSON Schema |
| Frontend state | Zustand | Lightweight; no Redux |
| Browser tests | Playwright (Python) | Same language as backend; can be invoked from pytest |
| Backend tests | pytest | Standard |
| Package mgmt (Py) | uv | Fast, lockfile-based |
| Package mgmt (JS) | pnpm | Fast, disk-efficient |

If a chosen library blocks progress, log the blocker in `DECISIONS.md`, pick the closest alternative, and proceed.

## 5. Target Directory Layout

```
sdg-skill/
├── backend/
│   ├── sdg_skill/
│   │   ├── __init__.py
│   │   ├── parser.py              # sqlglot wrapper, returns ParsedSchema dataclass
│   │   ├── patterns.py            # loads patterns/column_patterns.yml, matches columns
│   │   ├── composer.py            # builds specs.md from form state + parsed schema
│   │   ├── validator.py           # validates specs.md against contract-v1.schema.json
│   │   ├── api.py                 # FastAPI app
│   │   └── models.py              # pydantic models shared with frontend types
│   └── pyproject.toml
├── cli/
│   └── sdg_skill_cli/
│       ├── __init__.py
│       └── wizard.py              # questionary-driven flow
├── ui/
│   ├── src/
│   │   ├── pages/                 # Upload, Tables, Configure, Review
│   │   ├── components/
│   │   ├── store/                 # zustand
│   │   ├── lib/api.ts             # typed client for FastAPI
│   │   └── App.tsx
│   ├── tests/                     # Playwright specs live here OR in tests/e2e/
│   ├── package.json
│   ├── vite.config.ts
│   └── tailwind.config.js
├── schemas/
│   └── contract-v1.schema.json    # the single source of truth for grammar
├── patterns/
│   └── column_patterns.yml        # name regex → generator suggestion
├── examples/
│   ├── delta-astra/
│   │   ├── schema.sql             # symlink or copy of the test schema
│   │   └── expected-specs.md      # golden output for regression
├── tests/
│   ├── unit/                      # pytest
│   ├── integration/               # backend end-to-end
│   └── e2e/                       # Playwright browser tests
├── docs/
│   ├── DECISIONS.md               # append-only design decisions log
│   ├── BUILD_LOG.md               # narrative of what you built and when
│   └── ARCHITECTURE.md            # one-page overview
├── .github/workflows/ci.yml       # runs unit + integration on push
├── README.md                      # quickstart for a new engineer
├── pyproject.toml                 # workspace root
└── Makefile                       # `make dev`, `make test`, `make ui`
```

## 6. Phased Work — build in this order, don't skip

### Phase A — Backend Core (build first, no UI yet)

**Deliverables:**
1. `schemas/contract-v1.schema.json`. Cover: `apiVersion`, `kind`, `metadata` (name, description, owner, compliance enum), `requires`, `spec.schema` (path, sha256, ddl_flavor), `spec.defaults` (locale, seed), `spec.tables[]` with columns and `per_parent` FK shorthand, `spec.relationships[]`, `banned[]`. Set `unevaluatedProperties: false` at root and on all sub-objects. Allow `^x-` extensions. Required fields explicit.
2. `patterns/column_patterns.yml` with at least 25 patterns covering: email, phone (locale-aware), names, dates/timestamps, money columns, booleans, status/enum columns, IDs (UUID/serial), India-specific (PAN, PIN, Aadhaar), HIPAA hints (MRN, NPI). Each entry: `pattern` (regex), `generator`, `pii: true|false`, `confidence: 0.0-1.0`.
3. `parser.py`: sqlglot-based. Input: path to .sql file. Output: a `ParsedSchema` dataclass with `tables: List[ParsedTable]`, each with `columns: List[ParsedColumn]` (name, physical_type, nullable, pk_member, fk_target). Detect DDL flavor. Compute SHA-256 of file contents.
4. `patterns.py`: given a `ParsedColumn`, return zero-or-more ranked `Suggestion(generator, pii, confidence, reason)`. Highest-confidence wins; ties broken by order in YAML.
5. `composer.py`: given user choices + parsed schema, emit a valid `specs.md` using ruamel.yaml. Topologically sort tables by FK. Auto-generate `relationships[]` from FK metadata. Auto-add `do_not_invent` for FK columns. Pretty-print with comments preserved.
6. `validator.py`: validate any YAML against the JSON Schema. Return a list of typed errors with JSON Pointer paths.
7. `api.py`: FastAPI app exposing — `POST /parse` (upload SQL, return ParsedSchema + suggestions), `POST /compose` (form state → YAML), `POST /validate` (YAML → errors), `GET /schema` (returns the JSON Schema for the frontend), `POST /load` (YAML → form state, for round-trip).

**Acceptance tests for Phase A** (write these first, watch them fail, implement until green):

- `tests/unit/test_parser_delta_astra.py`: parses the Delta Astra schema, asserts the expected number of tables (you discover this on first run; encode it once it's known), asserts at least 5 FKs detected, asserts every column has a non-null physical_type.
- `tests/unit/test_patterns_coverage.py`: for the Delta Astra schema, ≥75% of columns get a high-confidence (≥0.7) pattern match. Print the unmatched columns to stderr for review.
- `tests/unit/test_composer_roundtrip.py`: compose a `specs.md`, load it back, compose again, byte-equal output (modulo timestamp). Comments preserved.
- `tests/unit/test_validator.py`: malformed YAML (unknown key, wrong enum) is rejected with clear error path. Valid YAML passes.
- `tests/integration/test_api_endpoints.py`: each route returns 200 with correct schema for Delta Astra input.

### Phase B — CLI Wizard

**Deliverables:**
1. `sdg-skill init <path/to/schema.sql>` runs an interactive wizard.
2. Steps: ask name, owner (default from `git config user.email`), compliance level (none/pii/pci/hipaa), locale. Show parsed table list with row-count prompts. Per table, show pattern suggestions in a table-style display, allow toggle/edit. Save to `./specs.md` in the schema's directory.
3. Reuses backend modules — no logic duplication.
4. `--non-interactive` flag accepts a JSON file of answers, for testability.

**Acceptance tests:**
- `tests/integration/test_cli_delta_astra.py`: invoke `--non-interactive` with a fixture answer file, assert a valid `specs.md` is produced and passes JSON Schema validation.

### Phase C — Web UI (the primary deliverable)

**Deliverables:**

Pages, in order of user flow:

1. **Upload page** (`/`): drag-drop or file picker for `schema.sql`. On drop, POST `/parse`, store result in Zustand. Show the four basic-project fields (name, owner email, compliance radio, locale dropdown). "Next" button disabled until schema parsed.
2. **Tables page** (`/tables`): grid of detected tables with checkboxes (default all checked), row-count input, FK relationships shown as a simple text annotation under each table ("→ 5 per parent customer"). "Configure" button per table opens a modal.
3. **Configure modal**: shows columns in a table layout — Name | Type | Generator (dropdown, pre-selected from pattern match) | PII (checkbox, pre-toggled if pattern flagged it). For columns with no high-confidence match, surface a yellow "needs review" indicator. "Show advanced" reveals per-column distribution and null rate.
4. **Review page** (`/review`): full YAML preview pane on the right, summary stats on the left ("12 tables, ~108K rows, 4 FK relationships, 14 PII columns"), a "Validate" button that calls `/validate` and shows green or specific errors with field links. "Save to ./specs.md" button.

**UI requirements:**
- Persistent right-pane YAML preview visible on Tables and Configure pages — engineers learn the format by osmosis.
- Form fields auto-generated from the JSON Schema using @rjsf/core; do not hand-author form components for fields that exist in the schema. Custom widgets only for the column-mapping table.
- Round-trip: a "Load existing specs.md" button on the upload page, repopulates state via `/load`.
- Loading states everywhere; no silent waits >300ms.
- Toast notifications for save/error.
- Keyboard shortcuts: Enter to advance, Esc to close modals.

**Acceptance tests (Playwright, browser-driven, MUST PASS):**

Run with `pytest tests/e2e/`. Each test starts a uvicorn instance and a vite dev server, opens a real Chromium page, drives the UI, asserts state.

1. **`test_e2e_happy_path.py`**: Open `/`. Upload `/Users/rajesh/side-track/sdg-skill/schema.sql`. Wait for parse. Fill name "delta-astra-seed", confirm owner, select compliance "pii", locale "en-IN". Click Next. Verify all detected tables shown. Set row count for the largest table to 1000. Click Next. On Review, click Validate. Assert green "valid" indicator. Click Save. Assert file written at expected path and passes `validator.py`.
2. **`test_e2e_pattern_suggestions.py`**: Upload Delta Astra. Open Configure for a table containing `email`/`phone`/`name`-type columns. Assert the Generator dropdowns show pattern-matched values pre-selected and the PII checkbox is pre-toggled.
3. **`test_e2e_round_trip.py`**: Generate a `specs.md` via the UI. Reload page. Click "Load existing specs.md", select the saved file. Assert form re-populates with identical values. Save again. Diff the two files — should be byte-equal modulo a timestamp field.
4. **`test_e2e_validation_errors.py`**: On Review page, manually edit the YAML preview to inject an invalid value (e.g., set `compliance: invalid_value`). Click Validate. Assert error message points to the correct field with a usable hint.
5. **`test_e2e_keyboard_a11y.py`**: Tab through every form field on the Upload page. Assert each gets visible focus and an accessible name.

### Phase D — Polish (stretch; only if Phase C all green and time remains)

- Generator preview on hover ("Aarav, Priya, Rohan").
- Cost/time estimator on Tables page.
- Diff against last saved specs.md before write.
- Domain pack picker UI.

## 7. Iteration Protocol

For each phase, follow this loop:

```
loop_count = 0
while not all_acceptance_tests_pass(phase):
    loop_count += 1
    if loop_count > 5:
        write IMPASSE.md describing:
          - which test is failing
          - root cause hypothesis
          - what was tried
          - suggested next step for a human
        exit phase, escalate.
    
    failing = identify_failing_tests()
    for test in failing:
        diagnose root cause
        fix minimally — do not refactor unrelated code
        re-run the single failing test until green
    run full test suite for the phase
    if all green: commit with message describing the phase milestone
```

After each phase passes, append to `BUILD_LOG.md`: phase name, duration, key decisions, surprises, link to commits.

## 8. Definition of Done (the only stop condition)

Stop when ALL of the following are true:

- [ ] `make test` passes (unit + integration + e2e).
- [ ] `pytest tests/e2e/` runs to completion with all 5 Playwright scenarios green against a freshly-started backend + UI.
- [ ] Running `sdg-skill init /Users/rajesh/side-track/sdg-skill/schema.sql --non-interactive answers.json` produces a `specs.md` that passes `validator.py`.
- [ ] The web UI launched via `make dev` (or equivalent) loads without console errors, accepts the Delta Astra schema upload, and walks through all four pages end-to-end via keyboard alone.
- [ ] `examples/delta-astra/expected-specs.md` exists and represents the gold-standard output.
- [ ] `docs/BUILD_LOG.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, and `README.md` are filled in.
- [ ] CI workflow file exists at `.github/workflows/ci.yml` and is syntactically valid (`actionlint` or YAML parse).
- [ ] Git history is clean and atomic (run `git log --oneline` — every commit message follows the prefix convention).
- [ ] Final build report (§9) is generated.

If any criterion is failing after 5 iteration loops on its phase, exit and write `IMPASSE.md`. Do not loop indefinitely.

## 9. Final Build Report

When done, generate `docs/BUILD_REPORT.md` containing:

- Phases completed and time per phase.
- Total commits, total LOC by language.
- Pattern-match coverage % on the Delta Astra schema (target: ≥75% high-confidence).
- Test counts: unit, integration, e2e. All must be green.
- Known limitations and tradeoffs (be honest).
- A "next reviewer" section: 3–5 things a human should look at before merging.

## 10. Anti-Patterns (do NOT do these)

- Do not hardcode Delta Astra-specific logic; the tool must work on any RDBMS DDL.
- Do not bypass JSON Schema validation anywhere in the pipeline.
- Do not invent fields not present in the JSON Schema. If a need arises, update the schema first, then the code.
- Do not use `localStorage` as the canonical YAML store; the YAML file on disk is canonical.
- Do not write logic in JSX. Keep React components presentational; logic in `lib/` and `store/`.
- Do not auto-format generated YAML with a non-roundtrip library; ruamel.yaml only.
- Do not silently catch exceptions in the parser; surface to the user with a clear message.
- Do not pause to ask the user clarifying questions. Make a decision, log it, proceed.
- Do not commit secrets, .env files, or large binaries.

## 11. When to Escalate

Stop and write `IMPASSE.md` (do not keep looping) if:

- A library you depend on is broken in a way you cannot route around in 30 minutes.
- The Delta Astra schema contains DDL syntax that sqlglot fundamentally cannot parse, even with dialect override.
- An acceptance test fails 5 iterations in a row with the same root cause.
- You have used >50,000 tokens on a single failing test without progress.

`IMPASSE.md` should describe what was attempted, what's stuck, and the single most-useful question for a human to answer.

## 12. Start Sequence

1. `cd /Users/rajesh/side-track/sdg-skill/`
2. `cat schema.sql | head -50` to sample the test asset.
3. `cat specs-template.md` and skim the docx if accessible.
4. Initialize git if not already a repo. Create the directory structure in §5.
5. Begin Phase A. Write the JSON Schema first, then the parser tests (failing), then the parser. TDD throughout.
6. After each phase passes acceptance, commit with a milestone message and append to `BUILD_LOG.md`.
7. After all phases, write `BUILD_REPORT.md` and stop.

You have full autonomy within these guardrails. Decisions are logged, not asked. Begin.
~~~

------

## How to use this prompt

1. Open Claude Code (or whichever agent has filesystem + browser tools) in the `/Users/rajesh/side-track/sdg-skill/` directory.
2. Paste the entire briefing above as the first message.
3. Walk away for 2–4 hours. Check `docs/BUILD_LOG.md` periodically to see progress without interrupting.
4. If you see `IMPASSE.md` appear, that's your signal to step in — the agent self-stopped with a specific question.

## What this prompt is doing differently from a typical "build me a UI" prompt

- **Acceptance tests are the contract, not a wishlist.** The agent cannot fake done — Playwright either passes or fails against the real Delta Astra schema.
- **The JSON Schema is the architectural fulcrum.** Both the form and the validator derive from it. The agent cannot drift into "two products that pretend to be one."
- **TDD is enforced procedurally**, not just suggested. Tests written first means the success criteria are explicit before any implementation guess.
- **Iteration cap (5 loops per phase) prevents runaway**. Most autonomous agents fail by looping forever on the same broken assumption. Hard stop forces escalation.
- **Decision log + build log + impasse doc** create a paper trail. When you review the result, you can audit the journey, not just the artifact.
- **Pattern library as data, not code.** The Kanaka team can teach the tool new patterns over time without touching Python.

That last point is the AI-first part. The tool isn't built once and frozen — it's built so the team can keep teaching it. That's what survives the Vedic-text problem long-term.