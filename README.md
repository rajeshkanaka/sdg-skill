<div align="center">

# sdg-skill

**From a database schema, produce a checked-in data contract and a portable skill that any capable language model can follow to generate constraint-valid synthetic data.**

[![apiVersion](https://img.shields.io/badge/contract-sdg--skill.io%2Fv1-7b1fa2)](./schemas/contract-v1.schema.json)
[![Tests](https://img.shields.io/badge/tests-184%20passing-success)](#run-the-tests)
[![Reportcard](https://img.shields.io/badge/grade-B%2B-388e3c)](./reportcard.md)
[![Python](https://img.shields.io/badge/python-3.11%2B-1976d2)](./pyproject.toml)
[![Node](https://img.shields.io/badge/node-20%2B-43853d)](./ui/package.json)

</div>

---

## What this is

Most teams that need realistic test data end up writing one-off scripts with a faker library. Those scripts couple data to code, drift away from the schema, and break foreign keys the moment the database changes.

This project takes a different path. A short, structured YAML file — called `specs.md` — describes the schema, the rules, and the generation hints. A composer turns that file into a versioned skill — `skills.md` — that a frontier-class language model can follow to emit data row by row. A pure-Python validator then checks the output against ten release gates so a run is either fully green or it stops.

The contract is the source of truth. The data is a derived artifact.

---

## What it can do

- **Parse a schema.** Read `CREATE TABLE` statements (PostgreSQL, MySQL, SQL Server, Oracle, SQLite, generic ANSI). Detect primary keys, foreign keys, uniques, defaults, checks.
- **Suggest column generators.** A small, data-driven pattern catalogue maps common column names (email, phone, address, currency, FK, primary key, audit timestamps, India-specific identifiers, healthcare codes) to safe generators.
- **Write the contract for you.** A web form and a CLI wizard both produce a YAML `DatasetContract` that is JSON-Schema-validated end to end. No free-form expressions, no surprises.
- **Pin the DDL.** The contract carries the SHA-256 of the schema bytes plus the dialect. If the schema changes, the validator refuses to keep going.
- **Carry statistical intent.** Per-column `null_rate`, plus a top-level missingness mechanism (`MCAR`, `MAR`, `MNAR`) so the produced data has plausible gaps, not random ones.
- **Speak to the language model.** A `spec.llm` block captures preferred model, token budget, batch size, output format, refusal handling, content-safety rules, and a list of FK columns the model must not invent. Compliance-tagged datasets default to forbidding invented identities.
- **Validate without a database.** Ten release gates run in pure Python — row counts, FK orphans, uniques, enum membership, scoped URLs, exclusive-parent rules, distributions, null rates, skill-file structure, and content safety.
- **Stay reproducible.** Every run writes a manifest, a provenance file (model, version, hashes, timings, cost), a validation report, and an evaluation score.

A reader who has never seen the project should be able to take a schema, drop it into the web UI, click through three pages, and walk away with a contract that any teammate can run against any supported model.

---

## How it fits together

```mermaid
flowchart LR
    A["schema.sql"]:::input --> P["Parser<br/><i>sqlglot</i>"]:::process
    P --> S["Suggestions<br/><i>pattern catalog</i>"]:::process
    S --> AUTH["Authoring tool<br/><i>Web UI · CLI wizard</i>"]:::process
    AUTH --> B["specs.md<br/><i>DatasetContract YAML</i>"]:::artifact
    B --> C["Composer<br/><i>Jinja2</i>"]:::process
    A --> C
    C --> D["skills.md<br/><i>versioned skill</i>"]:::artifact
    D --> E["Generator<br/><i>LLM client</i>"]:::process
    E --> F["CSVs<br/><i>per table</i>"]:::artifact
    F --> G["Validator<br/><i>G01–G10</i>"]:::process

    classDef input fill:#e3f2fd,stroke:#1976d2,color:#0d47a1
    classDef process fill:#f3e5f5,stroke:#7b1fa2,color:#4a148c
    classDef artifact fill:#e8f5e9,stroke:#388e3c,color:#1b5e20
```

Two surfaces share one backend:
- **Web UI** — React + Vite + Tailwind, four pages, zero install footprint after `pnpm install`.
- **CLI wizard** — interactive (questionary) or scripted (`--non-interactive answers.json`).

The backend is a small FastAPI app with five endpoints (`/parse`, `/compose`, `/validate`, `/load`, `/schema`). The same modules drive both surfaces, so the YAML produced by the UI is byte-equivalent to the YAML produced by the CLI.

---

## Quick install

Prerequisites: Python 3.11+, Node 20+, [`uv`](https://github.com/astral-sh/uv), and [`pnpm`](https://pnpm.io).

```bash
git clone https://github.com/rajeshkanaka/sdg-skill.git
cd sdg-skill

# Backend + tests
make install        # uv sync --frozen --extra dev --extra llm

# UI
make ui-install     # pnpm install in ui/
```

That is everything needed to run the authoring tool locally. No database, no cloud account.

---

## Run the web UI

In two terminals (from the repository root):

```bash
# Terminal 1 — backend
PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000

# Terminal 2 — UI
make ui-dev
```

Open `http://127.0.0.1:5173`. Drop a `schema.sql`, fill three short forms, validate, save.

The full step-by-step walkthrough — every page, every control, sample input and output, and what the saved file looks like — lives in **[`ui/README.md`](./ui/README.md)**.

---

## Run the CLI — step by step

The CLI is the right surface for CI and batch authoring.

### Author a contract

```bash
# Interactive (questionary prompts)
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  examples/schemas/library.sql \
  --output runs/library/specs.md

# Scripted (answers from a JSON file)
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  examples/delta-astra/schema.sql \
  --non-interactive examples/delta-astra/answers.json \
  --output examples/delta-astra/expected-specs.md
```

`answers.json` is a flat object that mirrors the wizard prompts — useful for reproducible CI runs.

### Validate a contract

```bash
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard validate \
  examples/delta-astra/expected-specs.md
```

### Status of the data-generation runtime

The authoring tool above is what ships today. The original Phase-0 generation runtime is partially landed:

| Command                              | Status                                                  |
|--------------------------------------|---------------------------------------------------------|
| `sdg-skill compose <schema.sql>`     | **Works.** Produces a single-shot LLM prompt artifact (the legacy Phase-0 `skills.md`). Run `sdg-skill compose --help` for the full flag set; there is no `--spec` flag yet. |
| `sdg-skill validate <run-dir>`       | **Partial.** Runs gate **G09** (`skill_well_formed`) only; gates G01–G08 and G10 are scheduled work. |
| `sdg-skill generate`                 | **Stub.** Exits with code 64 and a "not yet available" message — wires up to the LLM-client modules planned for Phase 0+. |
| `sdg-skill demo`                     | **Stub.** Same as `generate`; the end-to-end happy-path runner is scheduled work. |

When the runtime ships, a run directory will look like:

```
runs/<run-id>/
├── specs.md                  # authored YAML DatasetContract (input)
├── skills.md                 # generated, versioned LLM-facing skill
├── data/                     # CSV per table, FK-consistent
│   ├── authors.csv
│   ├── books.csv
│   └── ...
├── manifest.json             # files + sha256
├── provenance.json           # model, version, hashes, timings, usd_cost
├── validation_report.json    # G01–G10 gate results
└── eval.json                 # quantitative quality score
```

Planned language-model clients: `vertex`, `anthropic`, `openai`, `ollama`, and a deterministic `fake` for offline tests.

---

## Run the tests

```bash
make authoring-test     # unit + integration + Playwright e2e
make authoring-unit     # unit only (sub-second)
make authoring-e2e      # builds the UI and runs Playwright against Chromium
make test               # original Phase 0 skill-runtime tests
```

Current state: **184 tests passing** — 100 unit + 12 integration + 7 Playwright e2e + 65 top-level Phase-0 tests.

---

## Validator gates

A run is green only when every applicable gate passes.

| ID  | Gate                    | Layer       | Catches                                          |
|-----|-------------------------|-------------|--------------------------------------------------|
| G01 | `row_counts`            | counts      | wrong table sizes                                |
| G02 | `fk_orphans`            | integrity   | dangling foreign keys                            |
| G03 | `uniques`               | integrity   | UNIQUE-constraint violations                     |
| G04 | `enum_memberships`      | integrity   | values outside declared enums                    |
| G05 | `xor_parent_constraint` | integrity   | exclusive-parent table violations                |
| G06 | `file_url_domain`       | integrity   | URLs in fields scoped to specific domains        |
| G07 | `distributions`         | statistics  | implausible distributions (Lorem ipsum, dupes)   |
| G08 | `null_rates`            | statistics  | wrong NULL frequencies                           |
| G09 | `skill_well_formed`     | structure   | malformed `skills.md` (frontmatter / sections)   |
| G10 | `content_safety`        | safety      | PII, real API keys, NSFW, injection payloads    |

---

## Project layout

| Path | Purpose |
|---|---|
| `schemas/contract-v1.schema.json`   | The single source of truth. Adding a YAML field starts here. |
| `backend/sdg_skill_authoring/`      | FastAPI surface, parser, pattern matcher, composer, validator. |
| `cli/sdg_skill_cli/`                | Typer + questionary wizard. Reuses the backend modules. |
| `ui/`                               | React + Vite + Tailwind UI (pages: Upload, Tables, Review). |
| `patterns/column_patterns.yml`      | Data-driven catalogue: column-name regex → suggested generator. |
| `examples/delta-astra/`             | A realistic 16-table PostgreSQL example with a golden contract. |
| `examples/schemas/`                 | Toy and library schemas used by the test suite. |
| `tests/unit/`                       | Schema, parser, pattern, composer, validator coverage. |
| `tests/integration/`                | FastAPI + CLI end-to-end. |
| `tests/e2e/`                        | Playwright scenarios, including the Phase E increments. |
| `docs/ARCHITECTURE.md`              | One-page component overview. |
| `docs/BUILD_LOG.md`                 | Append-only narrative of each phase. |
| `docs/decisions.md`                 | Architecture decision records. |
| `reportcard.md`                     | Coverage of the contract grammar versus research norms. |

---

## Vocabulary

| Term | Meaning |
|---|---|
| `specs.md` | The authored YAML `DatasetContract`. Closed grammar, JSON-Schema-validated. |
| `skills.md` | The generated, versioned, hash-bound skill that the language model follows. |
| **gate** | One of `G01`–`G10`. A run is green only when every applicable gate passes. |
| **provider** | The language-model backend used at generation time (`vertex`, `anthropic`, `openai`, `ollama`, `fake`). |
| **run** | One end-to-end invocation. Identified by `<UTC-date>-<UTC-time>Z-<8 hex>`. |

---

## Status and direction

The contract grammar covers metadata, a SHA-pinned schema reference, table and column shapes with FK relationships, a missingness-mechanism block, and a language-model directives block. The reportcard rates the shipped tool **B+** against universal-data-contract research; the next planned increments are reproducibility (`seed` and `idempotency`), a structured PII taxonomy, and validator severity tiers.

For active work, see `STATE.md`. For the work breakdown, see `TASKS.md`. For project rationale, see `PLAN.md`. For the campaign that lifted the grade, see `docs/BUILD_LOG.md` (Phase E section) and `reportcard.md`.

---

## Licence

Proprietary. See [`LICENSE`](./LICENSE).
