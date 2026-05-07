# Getting started

A short guide for any project team that wants realistic, constraint-valid synthetic seed data without writing one-off Faker scripts.

## What this is

A tool that turns a PostgreSQL DDL file plus a small YAML contract into a portable AI skill. A capable language model follows that skill to emit CSV seed data, table by table. A pure-Python validator then checks the output against ten release gates, so a run is either fully green or it stops.

## Three files, one job each

| File | Role | Author |
|---|---|---|
| **`schema.sql`** | The database DDL — `CREATE TABLE` statements with PKs, FKs, uniques, checks. The structural truth. | The project team (already exists). |
| **`specs.md`** | A short YAML contract describing what the schema cannot say on its own — row counts, value ranges, distributions, PII columns, language-model directives. The semantic truth. | The project team. Written once per project. |
| **`skills.md`** | A versioned, hash-bound prompt artifact composed from the two files above. Any capable language model follows it to emit constraint-valid rows. The deliverable. | The tool. Generated. Never edited by hand. |

## The flow

```
schema.sql + specs.md  ─►  Composer  ─►  skills.md  ─►  LLM  ─►  CSVs  ─►  Validator
   (project files)         (tool)        (artifact)    (any)    (output)   (G01–G10)
```

---

## Working directory and `uv run`

**Every command in this guide runs from the repository root** — the directory that contains `pyproject.toml`, `Makefile`, and the project's `schema.sql`. `cd` there once at the start of a session and stay there:

```bash
cd /path/to/sdg-skill          # the repo root; replace with the local clone path
```

**Always prefix `sdg-skill` invocations with `uv run`.** A globally installed `sdg-skill` (for example, from an old `pip install --user`) can be on `PATH` ahead of the repo's `.venv` binary and silently lacks newer subcommands. `uv run` forces the repo's venv, which has the current command surface.

Every code block below is annotated with `# in: <repo root>` for clarity. Do not `cd` into `backend/`, `cli/`, or `ui/` — the commands set `PYTHONPATH` themselves.

---

## Step by step

### 1. Place the DDL

Put the project's `schema.sql` at the repo root, beside `pyproject.toml`. The DDL is the source of truth; nothing in the contract duplicates a column list.

### 2. Author `specs.md`

Three ways, pick one.

**Web UI (recommended for first-time authoring).** In two terminals, both at the repo root:

```bash
# in: <repo root>   — Terminal 1 (backend)
PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000
```

```bash
# in: <repo root>   — Terminal 2 (UI; the target cd's into ui/ internally)
make ui-dev
```

Open `http://127.0.0.1:5173`. Drop a `schema.sql`, fill three short forms, validate, save. The form is generated from the JSON Schema, so every field is documented and validated automatically.

**CLI wizard.** Interactive prompts:

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --output specs.md
```

Or scripted, with answers from a JSON file (good for CI):

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard init \
  schema.sql --non-interactive answers.json --output specs.md
```

**Manual.** Copy [`docs/specs-template.md`](./specs-template.md) beside `schema.sql`. Fill every `<placeholder>`. Delete any optional blocks that are not needed. A working filled reference lives at [`examples/delta-astra/expected-specs.md`](../examples/delta-astra/expected-specs.md).

### 3. Validate the contract

```bash
# in: <repo root>
PYTHONPATH=backend:cli uv run python -m sdg_skill_cli.wizard validate specs.md
```

The validator checks the YAML against [`schemas/contract-v1.schema.json`](../schemas/contract-v1.schema.json) (JSON Schema Draft 2020-12). A clean exit means the contract has the right shape, the SHA pin matches the DDL bytes, and every generator name resolves to a known pack.

### 4. Compose the skill

```bash
# in: <repo root>
uv run sdg-skill compose schema.sql --out runs/$(date +%s)/skills.md
```

The composer reads `schema.sql + specs.md` and writes `skills.md`. The artifact carries a frontmatter block with the schema hash, contract hash, model preferences, and timestamp — every field needed to reproduce a run later.

### 5. Run the language model

```bash
# in: <repo root>
uv run sdg-skill generate runs/<id>/skills.md --provider vertex
```

Supported providers: `vertex`, `anthropic`, `openai`, `ollama`, plus a deterministic `fake` for offline tests. The model emits one block of rows per table, in foreign-key-aware topological order. (Note: `generate` is a stub in the current Phase 0 runtime — the wiring lands in the next milestone. The composer and validator paths work today.)

### 6. Validate the output

```bash
# in: <repo root>
uv run sdg-skill validate runs/<id>/
```

Ten release gates run in pure Python — row counts, FK orphans, uniques, enum membership, scoped URLs, exclusive-parent rules, distributions, null rates, skill-file structure, content safety. Currently `sdg-skill validate` runs gate **G09** (`skill_well_formed`) only; gates G01–G08 and G10 are scheduled work. Any failed gate blocks the run; the report names the gate, the table, and the offending rows.

### 7. Inspect the run

```
runs/<run-id>/
├── specs.md                  # the contract used for this run
├── skills.md                 # the composed skill
├── data/                     # CSV per table, FK-consistent
├── manifest.json             # files + sha256
├── provenance.json           # model, version, hashes, timings, cost
├── validation_report.json    # G01–G10 results
└── eval.json                 # quality score
```

---

## What changes when

- **The DDL changes.** Edit `schema.sql`. Refresh `spec.schema_reference.sha256` in the contract (`sha256sum schema.sql`). The validator refuses to compose otherwise.
- **A column needs a different distribution or PII tag.** Edit `specs.md` only. Re-validate. Re-compose. The DDL stays untouched.
- **The grammar is missing a field needed for a project.** Raise it as an issue rather than inventing a key — the JSON Schema rejects unknown keys, and that rejection is the contract.

## Where to look next

- [`docs/specs-template.md`](./specs-template.md) — universal fill-in template; documents only the fields the canonical schema accepts today.
- [`examples/delta-astra/expected-specs.md`](../examples/delta-astra/expected-specs.md) — a worked filled contract for a real 16-table PostgreSQL schema. Regenerated on every change.
- [`schemas/contract-v1.schema.json`](../schemas/contract-v1.schema.json) — the JSON Schema; the source of truth for which keys are accepted.
- [`reportcard.md`](../reportcard.md) — current grade and the planned next increments (reproducibility, PII taxonomy, severity tiers).
