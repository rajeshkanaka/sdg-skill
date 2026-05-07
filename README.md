# sdg-skill

`sdg-skill` reads `schema.sql` and an authored `specs.md` (YAML `DatasetContract`) and emits `skills.md` — a portable, versioned, hash-bound AI skill that any capable LLM (Vertex Gemini, Anthropic Claude, OpenAI, local Ollama) can follow to generate constraint-valid seed data. The deliverable is the *skill*, not the data.

The tool covers schema parsing, contract validation, prompt composition, output validation through ten release gates plus content safety, and provenance recording. The LLM performs the actual data generation; the validator decides whether a run is acceptable.

---

## Highlights

- **Closed YAML grammar** for `specs.md` — `apiVersion: sdg-skill.io/v1`, JSON-Schema-validated, no expression DSL, no provider-specific logic.
- **Versioned domain packs** — `india.*`, `medical.*`, `trading.*`, `real_estate.*`, `image.*` ship reusable generators, validators, and reference sets.
- **Per-column PII tags** with closed kinds (`name | email | phone | id | address | health | other`) and policies (`synthesize | redact`).
- **Severity tiers** (`warn | error | block`) on every cross-column rule and validator.
- **Explicit `llm:` directives block** — `do_not_invent`, `must_use_provided_values`, `output_format`, `prompt_hints`. The same `skills.md` runs against any supported provider.
- **Full relationship integrity** — `cardinality`, `orphan_policy`, `on_delete`, `on_update` per `rows_per_parent` entry.
- **Pure-Python validator** — ten release gates G01–G10 with no Postgres dependency.
- **Reproducible runs** — `manifest.json`, `provenance.json`, `validation_report.json`, and `eval.json` written for every run.

---

## Why

Procedural generators couple data to code. Faker-based pipelines work but need per-schema tuning, miss domain semantics, and cannot learn from new schemas without engineering effort.

A checked-in `specs.md` contract keeps domain truth on disk. A generated `skills.md` — versioned and hash-bound to the schema, contract, and domain packs — moves the data-generation intelligence to the LLM. Any team with access to a frontier-class model can run the same skill, get the same shape of data, and verify it with the same gates.

---

## Quick start

```bash
# 1. Install
git clone https://github.com/rajeshkanaka/sdg-skill.git && cd sdg-skill
make install

# 2. Configure (Vertex Gemini is the default provider)
cp .env.example .env
# fill GOOGLE_CLOUD_PROJECT, then run: gcloud auth application-default login

# 3. Author the contract, then compose the skill (LLM-agnostic)
sdg-skill init examples/schemas/library.sql --out specs.md
sdg-skill compose examples/schemas/library.sql --spec specs.md --out runs/$(date +%s)/skills.md

# 4. Generate data via Vertex Gemini
sdg-skill generate runs/<id>/skills.md --provider vertex

# 5. Validate
sdg-skill validate runs/<id>/

# Or chain everything:
sdg-skill demo --schema examples/schemas/library.sql --provider vertex
```

References for authoring a contract:

- [`docs/specs-template.md`](./docs/specs-template.md) — universal fill-in template.
- [`docs/specs-astra-filled-example.md`](./docs/specs-astra-filled-example.md) — worked example for the Delta Astra construction schema.

---

## What a run produces

```
runs/<run-id>/
├── specs.md                  # authored YAML DatasetContract (legacy alias path)
├── skills.md                 # generated LLM-facing skill / prompt artifact
├── data/                     # CSV per table, FK-consistent
│   ├── authors.csv
│   ├── books.csv
│   └── ...
├── manifest.json             # files + sha256
├── provenance.json           # schema_hash, spec_hash, skills_hash, model,
│                             # model_version, temperature, timings, usd_cost
├── validation_report.json    # G01–G10 gate results
└── eval.json                 # quantitative quality score
```

---

## Architecture

```
schema.sql ─┐
            ├──▶ Composer ──▶ skills.md ──▶ Generator ──▶ CSVs ──▶ Validator
specs.md ───┘     (Jinja2)     (versioned    (LLM client:           (G01–G10,
                                skill)        Vertex / Claude /      pure Python)
                                              OpenAI / Ollama /
                                              FakeClient)
```

Phase 1 inserts a Reflector loop between Validator failure and Generator retry.

---

## Validator gates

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

A run is green iff every applicable gate passes. Any failed gate blocks the run.

---

## Project structure

| Path                                  | Purpose                                          |
|---------------------------------------|--------------------------------------------------|
| `PLAN.md`                             | Stable plan (read first)                         |
| `STATE.md`                            | Volatile session state (read second)             |
| `TASKS.md`                            | Ordered task list with stable IDs                |
| `docs/specs-template.md`              | Universal `specs.md` fill-in template            |
| `docs/specs-astra-filled-example.md`  | Worked example for the Delta Astra schema        |
| `docs/decisions.md`                   | ADR append-only log                              |
| `docs/plans/`                         | Pivot and grammar-expansion plans                |
| `schema/contract-v1.schema.json`      | JSON Schema for authored `specs.md`              |
| `prompts/base_template.md.j2`         | Jinja template that produces `skills.md`         |
| `sdg_skill/parser/`                   | sqlglot DDL → `ParsedSchema`                     |
| `sdg_skill/composer/`                 | `ParsedSchema` + `specs.md` → `skills.md`        |
| `sdg_skill/generator/`                | `skills.md` → CSVs (per-table topo loop)         |
| `sdg_skill/generator/llm_clients/`    | `vertex` / `anthropic` / `openai` / `ollama` / `fake` |
| `sdg_skill/validator/`                | Pure-Python gate runner                          |
| `sdg_skill/io/`                       | `run_id` / `manifest` / `provenance` / `log` / `redact` |
| `specs/schemas/`                      | JSON Schemas for every emitted artefact          |
| `examples/schemas/`                   | Eval-set schemas (toy, library, `delta_astra`)   |
| `examples/specs/`                     | Reference authored `specs.md` inputs             |
| `tests/`                              | TDD-ordered unit and integration tests           |

---

## Vocabulary

- **`specs.md`** — the authored YAML `DatasetContract` that lives alongside `schema.sql`. Closed grammar, JSON-Schema-validated, ODCS-aligned in shape.
- **`skills.md`** — the generated, versioned, hash-bound LLM-facing prompt artifact. The same file runs against any supported provider.
- **gate** — one of G01–G10. A run is green iff every applicable gate passes.
- **provider** — LLM backend (`vertex`, `anthropic`, `openai`, `ollama`, `fake`).
- **run** — one `sdg-skill generate` or `demo` invocation, identified by `<UTCdate>-<UTCtime>Z-<8 hex>`.

---

## Status

The Phase 0 compose-then-validate path is shipped. The authored grammar has been expanded with six optional sections — contract identity, SHA-pinned `schema_reference`, relationship integrity, severity tiers, an `llm:` directives block, and per-column `pii:` tags — under unchanged `apiVersion: sdg-skill.io/v1`. Legacy `specs.md` files continue to validate.

For active work, see `STATE.md`. For the work breakdown, see `TASKS.md`. For project rationale, see `PLAN.md`. For the v2 grammar-expansion plan, see [`docs/plans/SPECS-MD-v2-PLAN.md`](./docs/plans/SPECS-MD-v2-PLAN.md).

---

## Licence

Proprietary. See [`LICENSE`](./LICENSE).
