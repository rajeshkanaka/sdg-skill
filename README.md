<div align="center">

# sdg-skill

**From a database schema, produce a checked-in data contract and a portable skill that any capable language model can follow to generate constraint-valid synthetic data.**

[![apiVersion](https://img.shields.io/badge/contract-sdg--skill.io%2Fv1-7b1fa2)](./schemas/contract-v1.schema.json)
[![Tests](https://img.shields.io/badge/tests-340%20passing-success)](#run-the-tests)
[![Python](https://img.shields.io/badge/python-3.11%2B-1976d2)](./pyproject.toml)
[![Node](https://img.shields.io/badge/node-20%2B-43853d)](./ui/package.json)

</div>

A short guide for any project team that wants realistic, constraint-valid synthetic seed data without writing one-off Faker scripts.

---

## What this is

A tool that turns a PostgreSQL DDL file plus a small YAML contract into a portable AI skill. A capable language model follows that skill to emit CSV seed data, table by table. A pure-Python validator then checks the output against ten release gates, so a run is either fully green or it stops.

## Use it for any project

`sdg-skill` is a clone-and-use tool. Drop a project's `schema.sql` at the repo root (gitignored), author its `specs.md`, run the four verbs from this directory. One clone hosts as many project schemas as needed; each run lands under `runs/<run-id>/`.

## Three files, one job each

| File | Role | Author |
|---|---|---|
| **`schema.sql`** | The database DDL — `CREATE TABLE` statements with PKs, FKs, uniques, checks. The structural truth. | The project team (already exists). |
| **`specs.md`** | A short YAML contract describing what the schema cannot say on its own — row counts, value ranges, distributions, PII columns, language-model directives. The semantic truth. | The project team. Written once per project. |
| **`skills.md`** | A versioned, hash-bound prompt artifact composed from the two files above. Any capable language model follows it to emit constraint-valid rows. The deliverable. | The tool. Generated. Never edited by hand. |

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

---

## Quick install

Prerequisites: Python 3.11+, Node 20+, [`uv`](https://github.com/astral-sh/uv), and [`pnpm`](https://pnpm.io).

```bash
git clone https://github.com/rajeshkanaka/sdg-skill.git
cd sdg-skill

make install                       # backend + tests
make ui-install                    # UI deps (pnpm install in ui/)
uv run playwright install chromium # browser engine for the e2e suite (~200 MB; one-time)
```

That is everything needed to run the authoring tool locally. No database needed.

---

## Vertex AI configuration

Export these four environment variables to point `sdg-skill generate` and `sdg-skill demo` at the team's existing Vertex AI setup:

```bash
export GOOGLE_APPLICATION_CREDENTIALS="$(pwd)/key.json"   # path to the service-account JSON
export GOOGLE_GENAI_USE_VERTEXAI=1
export GOOGLE_CLOUD_LOCATION="global"
export GOOGLE_CLOUD_PROJECT="<gcp-project-id>"           # the team's GCP project ID
```

`key.json`, `*-key.json`, and `*.serviceaccount.json` at the repo root are already gitignored.

---

## Working directory and `uv run`

**Every command in this guide runs from the repository root** — the directory that contains `pyproject.toml`, `Makefile`, and the project's `schema.sql`. The rest of the guide assumes that working directory:

```bash
cd /path/to/sdg-skill          # the repo root; replace with the local clone path
```

**Always prefix `sdg-skill` commands with `uv run`.** A globally installed `sdg-skill` (for example, from an old `pip install --user`) can sit on `PATH` ahead of the repo's `.venv` binary and silently lack newer subcommands. `uv run` forces the repo's venv, which carries the current command surface.

Every code block below carries a `# in: <repo root>` label. There is no need to `cd` into `backend/`, `cli/`, or `ui/` — the commands set `PYTHONPATH` themselves.

---

## Step by step

### 1. Place the DDL

Put the project's `schema.sql` at the repo root, beside `pyproject.toml`. The DDL is the source of truth; nothing in the contract duplicates a column list.

### 2. Author `specs.md`

**Goal:** produce a file named `specs.md` at the repo root, beside `schema.sql`. That file is the contract — it says what the schema cannot (row counts, value ranges, distributions, PII tags, language-model directives). Every later step reads it from this exact location.

Three paths produce the same `specs.md`. Pick one:

| Path | Best for | Effort |
|---|---|---|
| **A. Web UI** | First-time authoring; live validation while filling forms | 5–10 min |
| **B. CLI wizard** | Repeat use or CI; comfortable in a terminal | 3–5 min |
| **C. Manual edit** | Already familiar with the contract grammar | 5–15 min |

#### Path A — Web UI (recommended for first-time authoring)

Two terminals, both at the repo root.

```bash
# in: <repo root>   — Terminal 1 (backend)
PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000
```

```bash
# in: <repo root>   — Terminal 2 (UI)
make ui-dev
```

Open `http://127.0.0.1:5173` and walk the three pages:

1. **Upload.** Drop the project's `schema.sql`. The parsed tables appear on the right.
2. **Tables.** Fill one short form per table (row counts, per-column distributions, PII tags). Most fields auto-populate from the pattern catalogue based on column names.
3. **Review.** Click **Validate** — green means the YAML passes the JSON Schema. Click **Download specs.md**.

The browser saves `specs.md` to its default download folder (typically `~/Downloads/`). Move it to the repo root:

```bash
# in: <repo root>
mv ~/Downloads/specs.md ./specs.md
```

That move is the only filesystem step the browser cannot do; from here the file is in the right place for steps 3, 4, and 5.

#### Path B — CLI wizard

Interactive prompts, written straight to disk at the repo root:

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --output specs.md
```

The wizard reads `schema.sql`, asks one question per table, suggests defaults from the pattern catalogue, and writes the answers to `./specs.md`. Press Enter to accept each default.

For CI or repeat runs, skip prompts and feed answers from a JSON file:

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --non-interactive answers.json --output specs.md
```

A reference answers file lives at [`examples/delta-astra/answers.json`](./examples/delta-astra/answers.json).

#### Path C — Manual edit

```bash
# in: <repo root>
cp docs/specs-template.md ./specs.md
```

Open `./specs.md`, replace every `<placeholder>`, and delete any optional block that does not apply. A working filled reference lives at [`examples/delta-astra/expected-specs.md`](./examples/delta-astra/expected-specs.md).

#### Available generator packs

The contract picks each column's generator from a named pack. Three ship today:

- `core.*` — uuid, email, name, timestamp
- `india.*` — Indian phone, PIN code, city
- `medical.*` — HIPAA-aware redaction patterns

Browse the full catalogue at [`patterns/column_patterns.yml`](./patterns/column_patterns.yml). Add a new namespace by appending entries of shape `generator: <namespace>.<name>`.

### 3. Validate the contract

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard validate specs.md
```

The validator checks the YAML against [`schemas/contract-v1.schema.json`](./schemas/contract-v1.schema.json) (JSON Schema Draft 2020-12). A clean exit means the contract has the right shape, the SHA pin matches the DDL bytes, and every generator name resolves to a known pack.

### 4. Compose, generate, validate (verb by verb)

Each verb runs on its own. Together they consume the authored `specs.md` and produce the run trio (skill, CSVs, validation report). Step 5 chains the three into a single `demo` invocation; step 4 is useful for CI scripts that need step-level control.

**4a. Compose the skill.**

```bash
# in: <repo root>
RUN_DIR=runs/$(date +%s)
uv run sdg-skill compose schema.sql --spec specs.md --out "$RUN_DIR/skills.md"
```

`compose --spec` does three things:

1. Loads the authored `specs.md` and validates it against [`schemas/contract-v1.schema.json`](./schemas/contract-v1.schema.json).
2. Verifies `spec.schema_reference.sha256` against the supplied DDL when the pin is present.
3. Folds the rich grammar into the rendered `skills.md`:
   - per-column generators
   - distributions
   - null rates
   - PII tags (`is_pii`, `policy`)
   - `do_not_invent` FK markers
   - `llm` directives
   - `banned:` list

The authored contract is also copied verbatim into `$RUN_DIR/specs.md` so step 4c reads what the team authored. `compose_meta.json` carries the authored contract's SHA-256 under `contract_sha256`, so provenance captures the contract that drove the run.

**4b. Run the language model.**

```bash
# in: <repo root>
uv run sdg-skill generate "$RUN_DIR/skills.md" \
  --parsed-schema "$RUN_DIR/parsed_schema.json" \
  --out-dir "$RUN_DIR/data" \
  --provider vertex
```

Currently `vertex` is the only wired provider (Gemini 3 Flash Preview at `GOOGLE_CLOUD_LOCATION="global"`; see ADR-014). `anthropic`, `openai`, and `ollama` are reserved for a future release; the CLI rejects them with a clear "not yet wired" message until then. The four `GOOGLE_*` env vars from the [Vertex AI configuration](#vertex-ai-configuration) section must be exported in the shell first. The model emits one block of rows per table, in foreign-key-aware topological order, with parent-pool propagation across the topo walk. `manifest.json` and `provenance.json` land in `$RUN_DIR/`.

**4c. Validate the output.**

```bash
# in: <repo root>
uv run sdg-skill validate "$RUN_DIR/"
```

Ten release gates run in pure Python: row counts, FK orphans, uniques, enum membership, exclusive-parent rules, scoped URLs, distributions, null rates, skill-file structure, and content safety. The orchestrator walks G01..G10 in order and emits one of three outcomes per gate — `pass`, `fail`, or `skip`. A `skip` (also called a *scope-skip*) is the right answer when the contract does not declare the gate's input — for example, G05 skips when no `xor_parent` block is present. Any `fail` blocks the run; the report names the gate, the table, and the offending rows.

### 5. Quick-start one-shot — `demo`

`demo` chains compose → generate → validate. By default it loads the authored `specs.md` next to the schema (or pass `--spec <path>` explicitly); the rendered skill, generated CSVs, and validation report all reflect the team's contract.

```bash
# in: <repo root>
uv run sdg-skill demo --schema schema.sql --provider vertex
# Equivalent when specs.md sits next to schema.sql:
uv run sdg-skill demo --schema schema.sql --spec specs.md --provider vertex
```

When neither a sibling `specs.md` nor an explicit `--spec` is supplied, `demo` fails fast — opting for a placeholder contract is an explicit choice:

```bash
# Unauthored smoke test only. WARN: G05 / G06 / G08 will scope-skip.
uv run sdg-skill demo --schema schema.sql --no-spec --provider vertex
```

The verb prints a per-step summary and exits 0 when every applicable gate passes (or scope-skips). The default run dir is `runs/<run_id>/`; override with `--run-dir <path>` if needed.

### 6. Inspect the run

```
runs/<run-id>/
├── specs.md                  # the contract used for this run (authored copy when --spec was supplied or auto-loaded; the --no-spec stub otherwise)
├── skills.md                 # the composed skill — carries §0a directives + §3 contract hints when a contract drove the run
├── compose_meta.json         # schema_hash, spec_hash (rendered skill), contract_sha256 (authored bytes), table count, totals
├── parsed_schema.json        # parser sidecar (DDL → typed schema)
├── data/                     # CSV per table, FK-consistent
├── manifest.json             # files + sha256
├── provenance.json           # model, version, hashes, timings, cost
└── validation_report.json    # G01–G10 results
```

---

## What changes when

- **The DDL changes.** The next steps: edit `schema.sql`, then refresh `spec.schema_reference.sha256` in the contract (`sha256sum schema.sql`). The validator refuses to compose otherwise.
- **A column needs a different distribution or PII tag.** `specs.md` is the only file that needs editing. Re-validate, then re-compose. The DDL stays untouched.
- **The grammar is missing a field needed for a project.** The right path is to raise an issue rather than invent a key — the JSON Schema rejects unknown keys, and that rejection is the contract.

---

## Run the tests

```bash
# in: <repo root>
make authoring-unit     # unit only (sub-second)
make test               # original Phase-0 skill-runtime tests
make authoring-test     # unit + integration + Playwright e2e (see note below)
```

Current state: **340 tests passing** (333 unit + integration, 7 Playwright e2e against a real Chromium browser, 1 network-gated Vertex probe skipped without `SDG_SKILL_RUN_NETWORK_TESTS=1`).

Two committed Delta Astra demos sit under [`docs/demos/`](./docs/demos/):

- **`2026-05-07-delta-astra/`** — pre-wiring run with the placeholder `specs.md`. Replays offline with zero network egress; useful as a regression target for the manifest / provenance / validation-report writers.
- **`2026-05-08-delta-astra-v5/`** — post-wiring run with the authored `expected-specs.md` folded in via `--spec`. Provider Vertex Gemini `gemini-3-flash-preview` at `LOCATION="global"`. Cost ~$0.27, wall clock ~6.5 min, rows per table 20. Gate summary: 6 pass / 1 fail / 3 skip. **G02 (FK orphans) passes with 960 FK values resolved cleanly across 16 tables** — the empirical signal that the `do_not_invent` markers and `india.*` generators from the authored contract reached the LLM (output carries Indian metros, +91 phone formats, real PIN codes). The single fail (G01) is an artifact of the row-cap (20 vs the contract's 80–120); the three skips (G05 / G06 / G08) are blocks the contract does not declare and are a known v1-schema amendment follow-up.

Live Vertex eval rows for two fleet schemas (`toy_2tables` and `delta_astra`) live in [`evals/history.jsonl`](./evals/history.jsonl); the third schema (`library`) and a row matching the post-wiring demo land when the eval runner is next exercised. The regenerated summary lives in [`docs/eval-report.md`](./docs/eval-report.md).

The Playwright e2e suite under `tests/e2e/` runs as part of the default sweep. After `make install`, a one-time `uv run playwright install chromium` downloads the browser engine; subsequent runs reuse it. The harness boots `uvicorn` on port 8000 and a `vite preview` on port 4173 automatically, drives them with Chromium, and tears them down at the end of the session.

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
| G10 | `content_safety`        | safety      | PII, real API keys, NSFW, injection payloads     |

---

## Project layout

| Path | Purpose |
|---|---|
| `schemas/contract-v1.schema.json`   | The single source of truth for the authored contract. Adding a YAML field starts here. |
| `specs/schemas/`                    | Run-artefact JSON Schemas: `validation-report.schema.json`, `manifest.schema.json`, `provenance.schema.json`. Loaded by the run writers and by the offline replay rehearsal. |
| `backend/sdg_skill_authoring/`      | FastAPI surface, parser, pattern matcher, composer, validator. |
| `cli/sdg_skill_cli/`                | Typer + questionary wizard. Reuses the backend modules. |
| `ui/`                               | React + Vite + Tailwind UI (pages: Upload, Tables, Review). |
| `patterns/column_patterns.yml`      | Data-driven catalogue: column-name regex → suggested generator. |
| `examples/delta-astra/`             | A realistic 16-table PostgreSQL example with a golden contract. |
| `examples/schemas/`                 | Toy and library schemas used by the test suite. |
| `evals/history.jsonl`               | Append-only fleet eval log. One row per fleet schema, regenerated into `docs/eval-report.md` on every `eval` or `demo` run. |
| `tests/unit/`                       | Schema, parser, pattern, composer, validator coverage. |
| `tests/integration/`                | FastAPI + CLI end-to-end. |
| `tests/e2e/`                        | Playwright scenarios. Boot uvicorn + vite preview, drive Chromium. Run by `make authoring-e2e` and the default `pytest` sweep. |
| `docs/specs-template.md`            | Universal `specs.md` fill-in template. |
| `docs/specs-astra-filled-example.md`| Aspirational filled example (schema-validated reference is `examples/delta-astra/expected-specs.md`). |
| `docs/decisions.md`                 | Architecture decision records. |
| `docs/plans/`                       | Campaign and review documents. |

---

## Vocabulary

| Term | Meaning |
|---|---|
| `specs.md` | The authored YAML `DatasetContract`. Closed grammar, JSON-Schema-validated. |
| `skills.md` | The generated, versioned, hash-bound skill that the language model follows. |
| **gate** | One of `G01`–`G10`. A run is green only when every applicable gate passes. |
| **provider** | The language-model backend used at generation time. Currently `vertex` only. `anthropic`, `openai`, and `ollama` are reserved for a future release and rejected with a clear "not yet wired" message until then. |
| **run** | One end-to-end invocation. Identified by `<UTC-date>-<UTC-time>Z-<8 hex>`. |

---

## Status

The runtime path is closed. The four CLI verbs are wired end-to-end:

| Verb       | State                              | Notes                                                         |
|------------|------------------------------------|---------------------------------------------------------------|
| `compose`  | Works                              | schema.sql → skills.md + parsed_schema.json + compose_meta.json |
| `generate` | Works (provider: vertex)           | live Gemini calls; writes per-table CSVs + manifest + provenance |
| `validate` | Works (G01–G10)                    | pure-Python gates; refreshes manifest + provenance after the run |
| `demo`     | Works (provider: vertex)           | chains compose → generate → validate; emits the full trio + summary |

Authoring grammar covers metadata, a SHA-pinned schema reference, table and column shapes with FK relationships, a missingness-mechanism block, and a language-model directives block. The next planned increments are reproducibility (`seed` and `idempotency`), a structured PII taxonomy, and validator severity tiers.

Pointers: `STATE.md` (active work), `TASKS.md` (work breakdown), `PLAN.md` (rationale), [`docs/plans/`](./docs/plans/) (campaign and review docs).

---

## Troubleshooting

| Error | Likely cause | Fix |
|---|---|---|
| `MissingVertexEnvError` from `sdg-skill generate` | One of the four `GOOGLE_*` env vars is unset, or the file at `GOOGLE_APPLICATION_CREDENTIALS` is missing or unreadable | Re-export the four env vars from the [Vertex AI configuration](#vertex-ai-configuration) section |
| `port 8000 already in use` when starting the backend | Another `uvicorn` process holds the port | `lsof -ti:8000 \| xargs kill` then retry, or pass `--port 8001` to `uvicorn` |
| Schema parse fails on `CREATE EXTENSION ...` or non-PostgreSQL DDL | The parser ships PostgreSQL only today | Strip the unsupported statements from the DDL; for missing dialects, open an issue |
| `--provider anthropic` (or `openai`, `ollama`) rejected | Only `vertex` is wired today | Use `vertex`, or wait for the future release |
| `sdg-skill: command not found` after `make install` | A globally installed `sdg-skill` (for example, from an old `pip install --user`) sits on `PATH` ahead of the repo's `.venv` binary, or the install has not been run | Always prefix with `uv run` (`uv run sdg-skill ...`); rerun `make install` if the venv is stale |
| `compose --spec` fails with `schema_reference.sha256 mismatch` | The DDL was edited after the contract was authored; the pin no longer matches the bytes | Re-run `sha256sum schema.sql` and update `spec.schema_reference.sha256` in the contract, then re-validate |
| `error: empty Vertex response ... finish_reason=MAX_TOKENS` | The model hit the per-call output cap before closing the csv fence. The cap is sized per-table from the schema and contract row count; very wide tables at high row counts can still bump the ceiling. | Re-run with a smaller `--rows-per-table`, or open an issue with the (table name, row count, column types) so the estimator in `sdg_skill/generator/token_budget.py` can be tuned. The hard ceiling is 65,536 tokens per call. |
| `error: empty Vertex response ... finish_reason=SAFETY` (or `PROHIBITED_CONTENT`, `BLOCKLIST`, `SPII`) | The model self-blocked the candidate. The retry is skipped on these reasons because the same prompt re-trips the same filter. | Tune `safety_settings` in `sdg_skill/generator/llm_clients/vertex.py` (`GenerateContentConfig`), or revise the contract column generators so the prompt avoids the harm category. The error's `safety_ratings` field names the offending category. |
| `error: empty Vertex response ... finish_reason=RECITATION` | The model approached training-data recitation and stopped. Often surfaces on tables with realistic-looking PII patterns (addresses, names) at low temperature. | Re-run with a higher `temperature` (override the default `0.0` in `vertex.py`), or reduce rows for the affected table to break the pattern. |
| `error: empty Vertex response ... block_reason=...` | The prompt itself was rejected before any candidate was generated. | Tune `safety_settings` in `vertex.py`, or revise the prompt content (the contract's `llm.directives` block is the usual lever). |

---

## Licence

Proprietary. See [`LICENSE`](./LICENSE).
