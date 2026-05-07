# ARCHITECTURE — sdg-skill authoring tool

> One-page overview. Read this before changing any module.

---

## Goal

Take a `schema.sql` file and produce a valid `specs.md` (YAML
`DatasetContract`) via two surfaces — a CLI wizard and a web UI.
The web UI is the primary deliverable.

## Component map

```
                           +-----------------------+
schema.sql  -->  parser.py | sqlglot AST           |  ParsedSchema
                           +-----------------------+
                                      |
                                      v
                           +-----------------------+
                           | patterns.py           |
                           | regex match column→   |  Suggestion[]
                           | generator hints       |
                           +-----------------------+
                                      |
   user choices (form/CLI)            v
   ----------------------> +-----------------------+
                           | composer.py           |
                           | ruamel.yaml round-trip|  specs.md (YAML)
                           +-----------------------+
                                      |
                                      v
                           +-----------------------+
                           | validator.py          |
                           | jsonschema 2020-12    |  ValidationError[]
                           +-----------------------+
                                      |
                                      v
                                  Surfaces:
                                  - api.py     (FastAPI)
                                  - wizard.py  (questionary)
                                  - ui/        (React + Vite + RJSF)
```

## The five backend modules (each <300 lines)

| Module | Responsibility | Key types | Tested by |
|---|---|---|---|
| `parser.py` | sqlglot wrapper. Takes a path, returns `ParsedSchema`. | `ParsedSchema`, `ParsedTable`, `ParsedColumn` | `tests/unit/test_parser_*.py` |
| `patterns.py` | Loads `patterns/column_patterns.yml`. Matches columns. | `Suggestion`, `PatternMatcher` | `tests/unit/test_patterns_*.py` |
| `composer.py` | Renders `specs.md` from `ParsedSchema` + form state. Round-trip with ruamel.yaml. | `ContractDoc` (dict) | `tests/unit/test_composer_*.py` |
| `validator.py` | Validates a YAML doc against `schemas/contract-v1.schema.json`. | `ValidationError(path, msg, code)` | `tests/unit/test_validator.py` |
| `api.py` | FastAPI surface: `POST /parse|compose|validate|load`, `GET /schema`. | pydantic request/response models in `models.py` | `tests/integration/test_api_endpoints.py` |

## The four UI pages

1. `/` (Upload) — drag-drop schema.sql, basic-project fields. Calls `/parse`.
2. `/tables` (Tables) — grid of detected tables, row-count inputs, FK summary.
   Persistent YAML preview pane (calls `/compose` on debounced change).
3. `/configure/:tableName` (modal) — column-mapping table: Name | Type |
   Generator | PII. Pre-selected from pattern matches.
4. `/review` (Review) — full YAML preview, validate button, save button.

## Round-trip invariant

A `specs.md` written by the tool must, when reloaded via `POST /load` and
re-composed via `POST /compose`, produce a byte-equal output (modulo a
single `metadata.labels.generated_at` timestamp). Enforced by
`tests/unit/test_composer_roundtrip.py` and e2e `test_e2e_round_trip.py`.

## Source of truth

`schemas/contract-v1.schema.json` (Draft 2020-12) is the only place where
the contract grammar lives. Adding a field anywhere else without first
updating the schema is a bug. The frontend pulls the schema at startup
via `GET /schema` and feeds it into RJSF; the CLI wizard reads the same
file.

## Out of scope for this build

- Actual data generation (rows). The skill-generator (existing
  `sdg_skill/` package) handles that; this tool only authors the contract.
- Cloud / multi-user. Local-only, zero-auth.
- Custom generators beyond the patterns library. New generators require
  a JSON Schema update (`generator` enum) plus a patterns entry.
