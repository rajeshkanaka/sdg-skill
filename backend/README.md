<div align="center">

# sdg-skill — authoring backend

**FastAPI + sqlglot + ruamel.yaml. The HTTP and library surface that powers the `specs.md` authoring tool.**

Parses `schema.sql`, suggests generators per column, composes a contract-grammar-conformant `specs.md` (round-trip safe), and validates any YAML against `schemas/contract-v1.schema.json`.

[![Status](https://img.shields.io/badge/status-tests%20green-success)](../README.md#run-the-tests)
[![Contract](https://img.shields.io/badge/contract-sdg--skill.io%2Fv1-7b1fa2)](../schemas/contract-v1.schema.json)
[![Python](https://img.shields.io/badge/python-3.11%2B-1976d2)](./pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-58%20passing-388e3c)](../tests/unit)
[![License](https://img.shields.io/badge/license-Proprietary-lightgrey)](../LICENSE)

</div>

This package (`sdg_skill_authoring`) is one of three components that make up the authoring tool. The companion CLI lives in [`../cli/`](../cli) and the web UI in [`../ui/`](../ui). It is independent from the top-level skill-generator package (`sdg_skill/`); the two share only the contract grammar.

---

## Highlights

- **Pure-Python parser** — sqlglot wrapper that handles PostgreSQL, MySQL, SQL Server, and Oracle DDL via dialect auto-detection. Returns a frozen `ParsedSchema` with table, column, FK, PK, UNIQUE, and CHECK metadata.
- **Pattern catalog as data** — column-name regex → generator mapping in `../patterns/column_patterns.yml`. Adding a generator means editing YAML, not Python.
- **Round-trip-safe composer** — `ruamel.yaml(typ="rt")` so comments, key order, and quoting style survive a load → edit → save cycle.
- **JSON-Schema 2020-12 validator** — typed errors with JSON Pointer paths so the UI can highlight the offending field.
- **Single grammar source** — every layer reads `../schemas/contract-v1.schema.json`. Adding a field there is the only sanctioned way to extend the contract.
- **FastAPI surface** — five JSON endpoints, no auth, local-only, CORS-permissive. Designed to be reverse-proxied behind the Vite dev server in development.

---

## Quick start

```bash
# 1. Install (editable, into a virtualenv at the repo root)
cd ..
. .venv/bin/activate                                # or: python -m venv .venv && source .venv/bin/activate
pip install -e ./backend
pip install pytest pytest-asyncio httpx              # only needed for tests

# 2. Run the server
PYTHONPATH=backend uvicorn sdg_skill_authoring.api:app --reload --port 8000

# 3. Smoke-test
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/schema | head -20
curl -sX POST -F 'ddl=CREATE TABLE x("id" UUID PRIMARY KEY);' http://127.0.0.1:8000/parse
```

The server reads:

- `../schemas/contract-v1.schema.json` — the contract grammar
- `../patterns/column_patterns.yml` — the column-name → generator catalog

---

## API

| Method | Path        | Body                                              | Returns                                  |
|--------|-------------|---------------------------------------------------|------------------------------------------|
| GET    | `/health`   | —                                                 | `{status, version}`                      |
| GET    | `/schema`   | —                                                 | the JSON Schema (for RJSF)               |
| GET    | `/patterns` | —                                                 | loaded pattern catalog (debug)           |
| POST   | `/parse`    | multipart `file=schema.sql` **or** form `ddl=...` | `ParsedSchemaDTO` with column suggestions |
| POST   | `/compose`  | `FormState` JSON                                  | `{yaml_text}`                            |
| POST   | `/validate` | `{yaml_text}`                                     | `{valid, issues[]}` with JSON Pointer paths |
| POST   | `/load`     | `{yaml_text}`                                     | `{form, issues[]}` (best-effort reverse) |

Pydantic request and response models live in [`sdg_skill_authoring/models.py`](./sdg_skill_authoring/models.py).

---

## Architecture

```mermaid
flowchart LR
    A["schema.sql<br/><i>raw DDL</i>"]:::input --> B["parser.py<br/><i>sqlglot</i>"]:::process
    B --> C["ParsedSchema<br/><i>frozen dataclass</i>"]:::artifact
    C --> D["patterns.py<br/><i>regex matcher</i>"]:::process
    D --> E["Suggestion[]<br/><i>ranked by confidence</i>"]:::artifact
    F["FormState<br/><i>UI / CLI input</i>"]:::input --> G["composer.py<br/><i>ruamel.yaml</i>"]:::process
    C --> G
    G --> H["specs.md<br/><i>YAML</i>"]:::artifact
    H --> I["validator.py<br/><i>jsonschema 2020-12</i>"]:::process
    I --> J["ValidationIssue[]<br/><i>JSON Pointer paths</i>"]:::artifact

    classDef input fill:#e3f2fd,stroke:#1976d2,color:#0d47a1
    classDef process fill:#f3e5f5,stroke:#7b1fa2,color:#4a148c
    classDef artifact fill:#e8f5e9,stroke:#388e3c,color:#1b5e20
```

The FastAPI layer ([`api.py`](./sdg_skill_authoring/api.py)) is a thin façade over these five modules. Every module is independently importable and unit-tested.

---

## Project structure

| Path                                          | Purpose                                                      |
|-----------------------------------------------|--------------------------------------------------------------|
| `pyproject.toml`                              | Hatchling project manifest, dependency pins, ruff config     |
| `sdg_skill_authoring/__init__.py`             | Package marker, `__version__`                                |
| `sdg_skill_authoring/models.py`               | Pydantic DTOs + frozen parser dataclasses                    |
| `sdg_skill_authoring/parser.py`               | sqlglot DDL → `ParsedSchema`                                 |
| `sdg_skill_authoring/patterns.py`             | YAML catalog → column → ranked `Suggestion[]`                |
| `sdg_skill_authoring/composer.py`             | `FormState` + `ParsedSchema` → `specs.md` (round-trip)       |
| `sdg_skill_authoring/validator.py`            | YAML → `(valid, issues[])` against the contract JSON Schema  |
| `sdg_skill_authoring/api.py`                  | FastAPI app exposing the five endpoints above                |

---

## Tests

The unit and integration tests live one level up so they can be shared with the CLI and e2e suites.

```bash
cd ..
PYTHONPATH=backend pytest tests/unit          # 47 tests — parser, patterns, composer, validator
PYTHONPATH=backend pytest tests/integration   # 10 tests — FastAPI TestClient end-to-end
```

Test counts and pattern-coverage numbers are summarised in the root [README's "Run the tests" section](../README.md#run-the-tests).

---

## Design choices

- **Why `ruamel.yaml` and not `pyyaml`?** Round-trip preservation. `pyyaml` cannot keep comments, key ordering, or quoting style across a load → edit → save cycle. The composer's contract-test (`test_composer_roundtrip_byte_equal_modulo_timestamp`) enforces this.
- **Why a separate package name (`sdg_skill_authoring`)?** The repo already has a top-level `sdg_skill/` package (the legacy skill-generator). A different name avoids import-path collisions and keeps the two installable into the same virtualenv.
- **Why patterns in YAML, not Python?** Domain experts iterate on regex catalogs without touching code. Tests stay agnostic to the catalog of generators; the catalog is constrained by the JSON Schema's `GeneratorRef` enum.
- **Why no Postgres dependency?** The validator is pure Python — no live database connection required, no migration needed in CI, no environment drift between local and prod.

Full rationale in [`../docs/DECISIONS.md`](../docs/DECISIONS.md).

---

## Vocabulary

- **`specs.md`** — the authored YAML `DatasetContract`. Closed grammar, JSON-Schema-validated.
- **`ParsedSchema`** — the frozen output of `parser.parse_ddl(text)`.
- **`Suggestion`** — a single (generator, pii, confidence, reason) tuple from the pattern matcher.
- **`FormState`** — the in-flight authoring state, shared between the UI store and the API request body.
- **`ValidationIssue`** — `{path, message, code}` triple where `path` is a JSON Pointer into the YAML doc.

---

## Licence

Proprietary. See [`../LICENSE`](../LICENSE).
