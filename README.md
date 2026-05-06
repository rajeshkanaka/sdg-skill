# sdg-skill

> **Read `schema.sql` plus an authored `specs.md`, write a portable AI skill (`skills.md`).
> Any capable LLM follows `skills.md` to produce constraint-valid seed data.
> No procedural data generation on our side.**

`sdg-skill` is the prompt-engineering side of synthetic data. Teams author
`specs.md` as a YAML `DatasetContract`; we parse the schema, validate the
contract, compose `skills.md`, validate LLM output, check content safety, and
write provenance. The LLM (Vertex Gemini, Claude, GPT-4o, Llama, …) does the
data generation. The generated deliverable is a *skill*, not a script.

## Why

Procedural generators couple data to code. Faker-based pipelines work, but
they need per-schema tuning, they don't capture domain semantics, and they
can't learn from new schemas without engineering effort.

A checked-in `specs.md` contract keeps domain truth on disk. A generated
`skills.md` — versioned and hash-bound to the schema, contract, and domain
packs — moves the data-generation intelligence to the LLM. Any team with
access to a frontier-class model can run the same skill, get the same shape
of data, and verify it with the same gates.

## Quick start

```bash
# 1. Install
git clone <this repo> && cd sdg-skill
make install

# 2. Configure (Vertex Gemini default)
cp .env.example .env
# fill GOOGLE_CLOUD_PROJECT + run: gcloud auth application-default login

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

Note: the current Phase-0 CLI still has legacy compatibility paths that write
the generated prompt artifact to `specs.md` when no `--spec` contract is
provided. The permanent vocabulary is `specs.md` for authored input and
`skills.md` for generated output.

## What you get per run

```
runs/<run-id>/
├── specs.md                  # authored YAML DatasetContract
├── skills.md                 # generated LLM-facing skill/prompt artifact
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

## Architecture

```
schema.sql ─┐
            ├──▶ Composer ──▶ skills.md ──▶ Generator ──▶ CSVs ──▶ Validator
specs.md ───┘     (Jinja2)     (versioned    (LLM client:           (G01–G10)
                              skill)        Vertex / Claude /
                                            OpenAI / Ollama /
                                            FakeClient)
```

Phase 1 inserts a Reflector loop between Validator failure and Generator retry.

## Validator gates

| ID  | Gate                  | Layer       | Catches                                          |
|-----|-----------------------|-------------|--------------------------------------------------|
| G01 | row_counts            | counts      | wrong table sizes                                |
| G02 | fk_orphans            | integrity   | dangling foreign keys                            |
| G03 | uniques               | integrity   | UNIQUE-constraint violations                     |
| G04 | enum_memberships      | integrity   | values outside declared enums                    |
| G05 | xor_parent_constraint | integrity   | exclusive-parent table violations                |
| G06 | file_url_domain       | integrity   | URLs in fields scoped to specific domains        |
| G07 | distributions         | statistics  | implausible distributions (Lorem ipsum, dupes)   |
| G08 | null_rates            | statistics  | wrong NULL frequencies                           |
| G09 | skill_well_formed     | structure   | malformed `skills.md` (frontmatter / sections)   |
| G10 | content_safety        | safety      | PII, real API keys, NSFW, injection payloads    |

A run is green iff all applicable gates pass. Failed gates block the run.

## Project structure

| Path                             | Purpose                                      |
|----------------------------------|----------------------------------------------|
| `PLAN.md`                        | Stable plan (read first)                     |
| `STATE.md`                       | Volatile session state (read second)         |
| `TASKS.md`                       | Ordered task list with stable IDs            |
| `docs/decisions.md`              | ADR append-only log                          |
| `schema/contract-v1.schema.json` | JSON Schema for authored `specs.md`          |
| `prompts/base_template.md.j2`    | The Jinja template that produces `skills.md` |
| `sdg_skill/parser/`              | sqlglot DDL → ParsedSchema                   |
| `sdg_skill/composer/`            | ParsedSchema + `specs.md` → `skills.md`      |
| `sdg_skill/generator/`           | `skills.md` → CSVs (per-table topo loop)     |
| `sdg_skill/generator/llm_clients/` | vertex / anthropic / openai / ollama / fake |
| `sdg_skill/validator/`           | Pure-Python gate runner                      |
| `sdg_skill/io/`                  | run_id / manifest / provenance / log / redact |
| `specs/schemas/`                 | JSON Schemas for every emitted artefact      |
| `examples/schemas/`              | Eval-set schemas (toy, library, delta_astra) |
| `examples/specs/`                | Reference authored `specs.md` inputs         |
| `tests/`                         | TDD-ordered unit + integration tests         |

## Status

Phase 0 — POC for CTO meeting (2026-04-29 12:00 IST). See `STATE.md` for
current task. See `TASKS.md` for the work-breakdown. See `PLAN.md` for the
why.

## Licence

Proprietary. See `LICENSE`.
