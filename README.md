<div align="center">

# sdg-skill

**Turn a database schema into a portable AI skill that any capable language model follows to produce constraint-valid CSV seed data — no Faker scripts, no hand-tuning.**

[![apiVersion](https://img.shields.io/badge/contract-sdg--skill.io%2Fv1-7b1fa2)](./schemas/contract-v1.schema.json)
[![Tests](https://img.shields.io/badge/tests-366%20passing-success)](#run-the-tests)
[![Python](https://img.shields.io/badge/python-3.11%2B-1976d2)](./pyproject.toml)
[![Node](https://img.shields.io/badge/node-20%2B-43853d)](./ui/package.json)

</div>

---

## What this does

Input: one PostgreSQL `CREATE TABLE` file.
Output: one CSV file per table, every row valid against the schema's constraints.

```mermaid
flowchart LR
    A["schema.sql"]:::input -- "Web UI" --> B["specs.md<br/><i>contract</i>"]:::artifact
    A --> C["Composer"]:::process
    B --> C
    C --> D["skills.md<br/><i>AI skill</i>"]:::artifact
    D --> E["Gemini<br/><i>one call per table</i>"]:::process
    E --> F["data/*.csv"]:::artifact
    F --> G["Validator<br/><i>10 release gates</i>"]:::process

    classDef input fill:#e3f2fd,stroke:#1976d2,color:#0d47a1
    classDef process fill:#f3e5f5,stroke:#7b1fa2,color:#4a148c
    classDef artifact fill:#e8f5e9,stroke:#388e3c,color:#1b5e20
```

Three files are involved:

| File         | What it is                                                                                     | Where it comes from                                  |
|--------------|------------------------------------------------------------------------------------------------|------------------------------------------------------|
| `schema.sql` | Database `CREATE TABLE` statements with PKs, FKs, uniques, checks.                             | The project team. Already exists.                    |
| `specs.md`   | Small YAML contract that says what the schema cannot — row counts, distributions, PII columns. | Authored once via the Web UI shipped with this tool. |
| `skills.md`  | The composed AI skill the language model reads. Versioned and hash-bound.                      | Generated automatically. Never edited by hand.       |

Both `schema.sql` and `specs.md` live at the **project root** — the folder that contains `pyproject.toml` and `Makefile`.

![alt text](docs/diagrams/user-flow-to-csv.png)
---

## One-time setup

Required tools: Python 3.11+, Node 20+, [`uv`](https://github.com/astral-sh/uv), [`pnpm`](https://pnpm.io).

```bash
git clone https://github.com/rajeshkanaka/sdg-skill.git
cd sdg-skill

make install                       # Python dependencies (~30s)
make ui-install                    # UI dependencies (~1 min)
uv run playwright install chromium # browser engine for tests, one-time (~200 MB)
```

That is the full bootstrap. No database needed.

### Vertex AI credentials

The generator calls Google Gemini through Vertex AI. Five environment variables wire it up — put them in a `.env` file at the project root (gitignored) or export them in your shell. The CLI auto-loads `.env` on every invocation; existing shell exports always win over `.env` values.

```ini
# .env  (copy this block, edit values, save as .env at the project root)

# Pick the LLM model. One of:
#   gemini-3-flash-preview   (default; preview, GLOBAL endpoint)
#   gemini-3.1-flash-lite    (preview, GLOBAL endpoint, cheapest preview)
#   gemini-3.1-pro-preview   (preview, GLOBAL endpoint, most capable)
#   gemini-2.5-pro           (GA, REGIONAL endpoint, e.g. us-central1)
#   gemini-2.5-flash-lite    (GA, REGIONAL endpoint, cheapest GA)
SDG_SKILL_VERTEX_MODEL=gemini-3-flash-preview

GOOGLE_APPLICATION_CREDENTIALS=./key.json
GOOGLE_GENAI_USE_VERTEXAI=1
# Use 'global' for any gemini-3-* / gemini-3.1-* preview model.
# Use a regional value (e.g. us-central1) for gemini-2.5-* GA models.
GOOGLE_CLOUD_LOCATION=global
GOOGLE_CLOUD_PROJECT=<gcp-project-id>
```

Place the service-account JSON file at `key.json` in the project root. `key.json`, `*-key.json`, `*.serviceaccount.json`, and every `.env*` (except `.env.example`) are gitignored.

To switch models, edit one line in `.env` and re-run. Pricing entries for the five supported models live in `sdg_skill/generator/pricing.py`.

---

## End-to-end: from schema to CSVs

Four steps. The middle two run in the browser; the last is one shell command.

### Step 1 > Save the schema file

Save the database schema as **`schema.sql`** at the project root.

Concrete example on this clone:

```
/Users/rajesh/side-track/sdg-skill/schema.sql
```

The file should hold `CREATE TABLE` statements with primary keys, foreign keys, and check constraints.

### Step 2 > Open the Web UI and author `specs.md`

The UI reads `schema.sql`, walks through three short pages of forms, and produces `specs.md`.

Two terminals, both at the project root.

**Terminal 1 — start the backend:**

```bash
PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000
```

**Terminal 2 — start the UI:**

```bash
make ui-dev
```

Open a browser at **http://127.0.0.1:5173** and walk the three pages:

1. **Upload.** Drop the `schema.sql` file. The parsed tables appear on the right.
2. **Tables.** Fill one short form per table. Most fields auto-populate from the column names — row counts (capped at 40 by default), per-column generators, PII flags. Keep the defaults unless a specific field needs tuning.
3. **Review.** Click **Validate** — green means the YAML is well-formed. Click **Download specs.md**.

The browser saves `specs.md` to the default download folder (typically `~/Downloads/`).

### Step 3 > Move `specs.md` next to `schema.sql`

The downloaded file must sit beside `schema.sql` at the project root:

```bash
mv ~/Downloads/specs.md ./specs.md
```

After this step the project root contains both files:

```
/Users/rajesh/side-track/sdg-skill/
├── schema.sql        # the database schema (Step 1)
└── specs.md          # the contract (Step 2)
```

### Step 4 > Run one command and get CSVs

Stop the backend and UI from Step 2 (`Ctrl-C` in both terminals). Make sure the four `GOOGLE_*` env vars from the credentials section are exported. Then:

```bash
uv run sdg-skill demo --schema schema.sql --provider vertex
```

The `demo` verb runs three steps back-to-back:

1. **Compose** — reads `schema.sql` and `specs.md`, writes `skills.md`.
2. **Generate** — calls Gemini once per table, writes one CSV per table.
3. **Validate** — runs ten release gates over the generated CSVs.

Typical wall-clock for a 16-table schema: 4–6 minutes. Typical cost: $0.15–$0.30 of Vertex Gemini credits.

When the run finishes, the terminal prints a summary table and the run dir path.

![alt text](sdg_output.png)

### Step 5 > Find the CSVs

Each run writes to `runs/<run-id>/`. Concrete example after a successful Delta Astra run:

```
/Users/rajesh/side-track/sdg-skill/runs/2026-05-09T08-51-48Z-a1b2c3d4/
├── data/                       # one CSV per table — the deliverable
│   ├── tblProjects.csv
│   ├── tblUserMaster.csv
│   └── ... (one file per table)
├── skills.md                   # the AI skill that produced these CSVs
├── specs.md                    # the contract used for this run
├── parsed_schema.json          # parsed view of schema.sql
├── compose_meta.json           # hashes, table count, sizes
├── manifest.json               # files + sha256 hashes
├── provenance.json             # model, version, timings, cost
└── validation_report.json      # ten gate results
```

Open any file under `data/` to inspect rows. Open `validation_report.json` to read the gate verdicts.

---

## What changes when

- **The schema changes.** Edit `schema.sql`, refresh the SHA-256 pin in `specs.md` (`sha256sum schema.sql`), then re-run the demo. The validator refuses to compose if the pin is stale.
- **A column needs a different distribution or PII tag.** Edit `specs.md` only. Re-run the demo.
- **A grammar field is missing.** The contract grammar is closed by design — open an issue rather than invent a key.

---

## Validator gates

A run is green when every applicable gate passes. A gate may *scope-skip* when the contract does not declare its input (for example, `G05` skips when no `xor_parent` block is authored).

| ID  | Gate                    | Catches                                        |
|-----|-------------------------|------------------------------------------------|
| G01 | `row_counts`            | wrong table sizes                              |
| G02 | `fk_orphans`            | dangling foreign keys                          |
| G03 | `uniques`               | UNIQUE-constraint violations                   |
| G04 | `enum_memberships`      | values outside declared enums                  |
| G05 | `xor_parent_constraint` | exclusive-parent table violations              |
| G06 | `file_url_domain`       | URLs in fields scoped to specific domains      |
| G07 | `distributions`         | implausible distributions (Lorem ipsum, dupes) |
| G08 | `null_rates`            | wrong NULL frequencies                         |
| G09 | `skill_well_formed`     | malformed `skills.md` (frontmatter / sections) |
| G10 | `content_safety`        | PII, real API keys, NSFW, injection payloads   |

---

## Vocabulary

| Term         | Meaning                                                                                                                         |
|--------------|---------------------------------------------------------------------------------------------------------------------------------|
| `schema.sql` | The database `CREATE TABLE` file. The source of structural truth.                                                               |
| `specs.md`   | The authored YAML contract. JSON-Schema-validated. Closed grammar.                                                              |
| `skills.md`  | The generated AI skill the language model follows. Hash-bound.                                                                  |
| **gate**     | One of `G01`–`G10`. A run is green only when every applicable gate passes.                                                      |
| **provider** | The language-model backend. Currently `vertex` (Gemini). `anthropic`, `openai`, and `ollama` are reserved for a future release. |
| **run**      | One end-to-end invocation. Identified by `<UTC-date>-<UTC-time>Z-<8 hex>`.                                                      |

---

## Project layout

| Path                              | Purpose                                                              |
|-----------------------------------|----------------------------------------------------------------------|
| `schemas/contract-v1.schema.json` | Single source of truth for the contract grammar.                     |
| `specs/schemas/`                  | Run-artefact JSON Schemas (validation-report, manifest, provenance). |
| `backend/sdg_skill_authoring/`    | FastAPI surface for the Web UI.                                      |
| `cli/sdg_skill_cli/`              | CLI wizard (alternative to the Web UI).                              |
| `ui/`                             | React + Vite + Tailwind UI (pages: Upload, Tables, Review).          |
| `patterns/column_patterns.yml`    | Column-name regex → suggested generator.                             |
| `examples/delta-astra/`           | A 16-table example with a golden contract.                           |
| `examples/schemas/`               | Toy and library schemas used by the test suite.                      |
| `evals/history.jsonl`             | Append-only fleet eval log.                                          |
| `tests/unit/`                     | Schema, parser, pattern, composer, validator tests.                  |
| `tests/integration/`              | FastAPI + CLI end-to-end tests.                                      |
| `tests/e2e/`                      | Playwright UI tests (Chromium).                                      |
| `docs/specs-template.md`          | Universal `specs.md` fill-in template.                               |
| `docs/decisions.md`               | Architecture decision records.                                       |
| `docs/plans/`                     | Campaign and review documents.                                       |

---

## Status

The four CLI verbs are wired end-to-end:

| Verb       | State                      | Notes                                                               |
|------------|----------------------------|---------------------------------------------------------------------|
| `compose`  | Works                      | `schema.sql` + `specs.md` → `skills.md` + sidecars                  |
| `generate` | Works (provider: `vertex`) | live Gemini calls; writes per-table CSVs + manifest + provenance    |
| `validate` | Works (`G01–G10`)          | pure-Python gates; refreshes manifest + provenance                  |
| `demo`     | Works (provider: `vertex`) | chains compose → generate → validate; emits the full trio + summary |

The next planned increments are reproducibility (`seed` and `idempotency`), a structured PII taxonomy, and validator severity tiers.

Pointers: [`STATE.md`](./STATE.md) (active work), [`TASKS.md`](./TASKS.md) (work breakdown), [`PLAN.md`](./PLAN.md) (rationale), [`docs/plans/`](./docs/plans/) (campaign and review docs).

---

## Run the tests

```bash
make test               # core skill-runtime tests (~22s)
make authoring-unit     # authoring tool unit tests (sub-second)
make authoring-test     # full sweep: unit + integration + Playwright e2e
```

Current state: **366 tests passing** (1 network-gated Vertex probe skipped without `SDG_SKILL_RUN_NETWORK_TESTS=1`). Coverage gate ≥ 85%.

The eval log at [`evals/history.jsonl`](./evals/history.jsonl) holds one row per fleet schema for offline regression checks. The summary is regenerated into [`docs/eval-report.md`](./docs/eval-report.md).

---

## Other ways to author `specs.md`

The Web UI in Step 2 is the recommended path. Two alternatives exist for advanced cases.

### CLI wizard

Interactive prompts in a terminal, no browser:

```bash
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --output specs.md
```

For automation or repeat use, a JSON answers file skips the prompts:

```bash
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --non-interactive answers.json --output specs.md
```

A reference answers file lives at [`examples/delta-astra/answers.json`](./examples/delta-astra/answers.json).

### Manual edit

For teams already familiar with the contract grammar:

```bash
cp docs/specs-template.md ./specs.md
```

Open `./specs.md`, replace every `<placeholder>`, delete blocks that do not apply. A working filled reference lives at [`examples/delta-astra/expected-specs.md`](./examples/delta-astra/expected-specs.md).

---

## Available generator packs

The contract picks each column's generator from a named pack. Three ship today:

- `core.*` — uuid, email, name, timestamp
- `india.*` — Indian phone, PIN code, city
- `medical.*` — HIPAA-aware redaction patterns

The full catalogue lives at [`patterns/column_patterns.yml`](./patterns/column_patterns.yml). Add a new namespace by appending entries of shape `generator: <namespace>.<name>`.

---

## Troubleshooting

| Error                                                                                                  | Cause                                                                                                   | Fix                                                                                                                                                                          |
|--------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `MissingVertexEnvError`                                                                                | A `GOOGLE_*` env var is unset, or the file at `GOOGLE_APPLICATION_CREDENTIALS` is missing or unreadable | Re-export the four env vars from the [Vertex AI credentials](#vertex-ai-credentials) section.                                                                                |
| `port 8000 already in use` (backend)                                                                   | Another `uvicorn` process holds the port                                                                | `lsof -ti:8000 \| xargs kill`, or pass `--port 8001` to `uvicorn`.                                                                                                           |
| Schema parse fails on `CREATE EXTENSION ...`                                                           | The parser ships PostgreSQL only today                                                                  | Strip unsupported statements from the DDL. For missing dialects, open an issue.                                                                                              |
| `--provider anthropic` (or `openai`, `ollama`) rejected                                                | Only `vertex` is wired today                                                                            | Use `vertex`.                                                                                                                                                                |
| `sdg-skill: command not found`                                                                         | A globally installed `sdg-skill` shadows the venv binary                                                | Always prefix commands with `uv run` (`uv run sdg-skill ...`). Re-run `make install` if the venv is stale.                                                                   |
| `compose --spec` fails with `schema_reference.sha256 mismatch`                                         | The DDL changed after the contract was authored                                                         | Re-run `sha256sum schema.sql` and update `spec.schema_reference.sha256` in `specs.md`.                                                                                       |
| `error: empty Vertex response ... finish_reason=MAX_TOKENS`                                            | The model hit the per-call output cap before closing the CSV fence                                      | Re-run with a smaller `--rows-per-table`, or open an issue with the (table, row count, column types) so the estimator in `sdg_skill/generator/token_budget.py` can be tuned. |
| `error: empty Vertex response ... finish_reason=SAFETY` (or `PROHIBITED_CONTENT`, `BLOCKLIST`, `SPII`) | The model self-blocked the candidate                                                                    | Tune `safety_settings` in `sdg_skill/generator/llm_clients/vertex.py`. The error's `safety_ratings` field names the offending category.                                      |
| `error: empty Vertex response ... finish_reason=RECITATION`                                            | The model approached training-data recitation                                                           | Re-run with a higher temperature, or reduce rows for the affected table.                                                                                                     |
| `error: empty Vertex response ... block_reason=...`                                                    | The prompt itself was rejected before generation                                                        | Tune `safety_settings`, or revise the prompt content (the contract's `llm.directives` block).                                                                                |

---

## Licence

Proprietary. See [`LICENSE`](./LICENSE).
