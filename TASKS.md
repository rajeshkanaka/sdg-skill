# sdg-skill — Tasks (rev 3, reconciled 2026-05-07)

> **Stable IDs.** Reference in commit messages (`T07: implement composer`).
> Never renumber. Add new tasks as `T<next>` and tick when done.
>
> **Acceptance checks** are commands or assertions, not prose.
>
> **TDD ordering.** Each implementation task is preceded by its test task.

---

## Legend

- `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked
- `(deps: T01, T02)` lists prerequisites
- `(P0)` Phase 0 must-have for the demo · `(P1)` Phase 1 · `(P2)` Phase 2

---

## Status snapshot — 2026-05-07

**What ships today (runtime path):**

- Parser, schema-hash, composer (schemas → `skills.md`), G09 well-formed gate, redaction, run-id, CLI `compose`. 209 tests collected with `PYTHONPATH=backend:cli`.
- Authoring tool (Phases A–E, not numbered in this file): `backend/sdg_skill_authoring/` (FastAPI + parser + composer + validator), `cli/sdg_skill_cli/` (Typer wizard), `ui/` (React + Vite), `schemas/contract-v1.schema.json`, `examples/delta-astra/`, template round-trip gate. Reportcard **B+**.

**What is still stub or missing on the runtime path:**

| Area | Status | Evidence |
|---|---|---|
| `sdg-skill generate` | **stub** — exits 64 with "not yet available" | `sdg_skill/cli.py:191` |
| `sdg-skill demo` | **stub** | `sdg_skill/cli.py:239` |
| `sdg-skill validate` | **partial** — runs **G09 only** | `sdg_skill/cli.py:200`; only `validator/g09_well_formed.py` exists |
| Gates G01–G08 | **missing** | no `sdg_skill/validator/gates.py` |
| Gate G10 (content safety) | **missing** | no module |
| FakeClient + generator loop | **missing** | `sdg_skill/generator/` is empty bar `__init__.py` |
| Vertex / Anthropic / OpenAI / Ollama clients | **missing** | `sdg_skill/generator/llm_clients/` is empty bar `__init__.py` |
| `manifest.json`, `provenance.json` writers | **missing** | no modules in `sdg_skill/io/` beyond `redact.py` + `run_id.py` |
| JSON Schemas for run artifacts | **missing** | `specs/schemas/` exists but is empty |
| Eval framework | **missing** | no `sdg_skill/eval/` |
| Structured JSON logger | **missing** | no `sdg_skill/io/log.py` (redaction itself is shipped) |

The README and getting-started already disclose this honestly: `compose=Works`, `validate=Partial (G09 only)`, `generate=Stub`, `demo=Stub`.

**Most-important remaining work**, in execution order, is summarised in `docs/plans/ESSENTIALS-NEXT.md`. The cells below are the long-form record.

---

## Phase 0 — End-to-end POC milestone (2026-04-29 12:00 IST)

### Bootstrap (governance + safety nets before any feature code)

- [x] **T01** Init git repo + create directory tree.
  - Acceptance: `test -d /Users/rajesh/side-track/sdg-skill/.git && find /Users/rajesh/side-track/sdg-skill/sdg_skill -type d | wc -l` ≥ 7.
- [x] **T02** Write pyproject.toml + .gitignore + .env.example.
  - Acceptance: `python -c "import tomllib; tomllib.loads(open('/Users/rajesh/side-track/sdg-skill/pyproject.toml').read())"` exits 0.
- [x] **T03** Write governance: PLAN.md, STATE.md, TASKS.md.
  - Acceptance: All three exist; STATE.md "Active task" matches an ID here.
- [x] **T04** Write README.md, CLAUDE.md, LICENSE, SECURITY.md, CODEOWNERS, docs/decisions.md (template), docs/eval-report.md (template). _(done 2026-04-28, pre-commit)_
  - Acceptance: Files exist and are non-empty; `head -1 LICENSE` matches the chosen licence.
  - (deps: T03)
- [x] **T05** Scaffold CI: `.github/workflows/ci.yml` with required checks: _(done 2026-04-28, pre-commit)_
  - `ruff check`
  - `ruff format --check`
  - `mypy --strict sdg_skill`
  - `pytest --cov=sdg_skill --cov-fail-under=85`
  - JSON-Schema lint (validate every file in `specs/schemas/` against
    `https://json-schema.org/draft/2020-12/schema`)
  - LLM-network tests gated on a repo secret (`SDG_SKILL_RUN_NETWORK_TESTS`)
  - Acceptance: Workflow file exists; `python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"` exits 0.
  - (deps: T04)
- [x] **T05a** Add `Makefile`: `test`, `lint`, `format`, `typecheck`, `demo`,
  `demo-fake`, `clean`. Each target ≤ 3 lines. _(done 2026-04-28, pre-commit)_
- [x] **T05b** Added `uv.lock` (60 packages resolved). _(done 2026-04-28, pre-commit)_
  - Acceptance: `uv sync --frozen` succeeds.
- [x] **T05c** Added `sdg_skill/__init__.py` exposing `__version__` via `importlib.metadata`. _(done 2026-04-28, pre-commit)_
- [x] **T05d** Copied `examples/schemas/delta_astra.sql` from sdg-poc;
  wrote `examples/schemas/{toy_2tables,library}.sql`. _(done 2026-04-28, pre-commit)_
- [x] **T06** First commit on main: scaffold + governance + CI + Makefile + lockfile + eval set. _(done 2026-04-28, 530ce6e)_
  - Acceptance: `git -C /Users/rajesh/side-track/sdg-skill log --oneline | wc -l` ≥ 1. ✓

### Foundations (cross-cutting; needed by every component below)

- [x] **T06a** Write `tests/conftest.py` with shared fixtures. _(`tests/conftest.py` shipped; full collection green at 209 tests)_
- [x] **T07** Tests for `sdg_skill/io/redact.py`. _(`tests/test_redact.py` shipped)_
- [x] **T08** Implement `sdg_skill/io/redact.py`. _(`sdg_skill/io/redact.py:1`)_
- [ ] **T09** Tests for structured logger (`sdg_skill/io/log.py`).
  - Acceptance: Emits JSON; redaction applied; level via `SDG_SKILL_LOG_LEVEL`
    (default INFO); `--no-redact` only honoured when `SDG_SKILL_DISABLE_REDACTION=1`.
  - (deps: T06a)
- [ ] **T10** Implement `sdg_skill/io/log.py` (stdlib-based JSON logger that wraps redact).
  - (deps: T09, T08)
- [x] **T11** Tests + impl for `sdg_skill/io/run_id.py`. _(`sdg_skill/io/run_id.py` + `tests/test_run_id.py` shipped)_

### Parser (TDD)

- [x] **T12** Tests for `sdg_skill/parser/schema_parser.py`. _(`tests/test_parser.py` + `tests/unit/test_parser_*.py` shipped)_
- [x] **T13** Implement `sdg_skill/parser/schema_parser.py` using sqlglot. _(also extracts `ALTER TABLE` FKs + caches by SHA per `2be9d32`)_
- [x] **T14** Schema-hash helper. _(`sdg_skill/parser/schema_hash.py`)_

### Composer (skills.md — the generated LLM skill)

- [x] **T15** `prompts/base_template.md.j2`. _(rich AI-first rewrite landed in `04ab44b`: cycle markers, ten-rule quality bar, failure-recovery decision table, emission protocol)_
- [x] **T16** Tests for `sdg_skill/composer/compose.py`. _(`tests/test_composer.py` + `tests/unit/test_composer.py`)_
- [x] **T17** Implement `sdg_skill/composer/compose.py`. _(`sdg_skill/composer/compose.py`, with `safe_md` escaping per PLAN §5b)_

### Validator (8 gates + G09 well-formed + G10 content-safety)

- [x] **T18** Lift JSON Schemas from sdg-poc: `validation-report.schema.json`,
  `manifest.schema.json`, `provenance.schema.json`. Place under `specs/schemas/`.
  - **Status:** Done. Three schemas authored under `specs/schemas/` with Draft 2020-12 + `additionalProperties: false`. Adapted to PLAN §6b gates (G01–G10, five categories) and PLAN §10 provenance fields (run id, source hashes, package and prompt-template versions, llm identity, token usage, USD cost, per-stage timings, gate summary). Sixteen new tests in `tests/unit/test_run_artifact_schemas.py`: load + self-validate against the meta-schema + positive fixture + negative fixture (one constraint violated each) + structural invariants for gate ids, categories, provenance fields, and manifest artefact kinds.
  - Acceptance: `python -c "import json; [json.load(open(p)) for p in ('specs/schemas/validation-report.schema.json','specs/schemas/manifest.schema.json','specs/schemas/provenance.schema.json')]"` exits 0. Pytest collects 229 (was 213). (done 2026-05-07, AUTODRIVE-E1)
  - (deps: T06)
- [x] **T19** Tests for validator gates G01–G08 (per PLAN §6b). Fixture
  layout: `tests/fixtures/gates/{positive,fault_g01,fault_g02,...,fault_g08}/`
  — 1 positive + 8 fault fixtures = 9 dirs total, each containing the
  CSVs + the parsed schema marker + a contract YAML. Each fault trips
  exactly its named gate; the positive fixture passes (or scope-skips)
  every gate.
  - Acceptance: parametrised matrix in `tests/unit/test_gates.py`. All
    nine fixtures green; the positive yields `summary={pass:7,fail:0,skip:3,total:10}` (G05/G06/G10 scope-skip). (done 2026-05-07, AUTODRIVE-E3)
  - (deps: T13, T18)
- [x] **T20** Implement gates G01–G08 in `sdg_skill/validator/gates.py`
  (pure Python; stdlib `csv` + dict + set; no pandas). Each gate is a
  pure function returning a typed `GateResult`. `sdg_skill/validator/runner.py`
  orchestrates G01..G09 and adds a G10 placeholder skip ("pending E4").
  The `sdg-skill validate <run_dir>` CLI verb now drives the orchestrator,
  schema-validates the report against `specs/schemas/validation-report.schema.json`
  before writing, prints a one-line summary per check, and exits 0 on
  pass / 2 on fail.
  - Acceptance: T19 green; full test count up from 240 to 258. (done
    2026-05-07, AUTODRIVE-E3)
  - (deps: T19)
- [x] **T21** Tests for `G09 skill_well_formed`. _(`tests/test_g09_well_formed.py`)_
- [x] **T22** Implement `G09 skill_well_formed`. _(`sdg_skill/validator/g09_well_formed.py`)_
- [x] **T23** Tests for `G10 content_safety` — flags PII patterns, real-looking
  API keys (`sk-…`, `AIza…`, `ghp_…`, `xoxb-…`, `AKIA…`), credit-card PANs
  (Luhn-checked), email and phone shapes, NSFW token list, and common
  injection payloads (`<script>`, `'; DROP`, `${jndi:`, `../../`, `{{ }}`).
  Per-category fault matrix at `tests/fixtures/gates/fault_g10_*/`. (done
  2026-05-07, AUTODRIVE-E4)
  - Acceptance: Synthetic positive + negative fixtures.
  - (deps: T20)
- [x] **T24** Implement `G10 content_safety` at
  `sdg_skill/validator/g10_content_safety.py`. Three layers: a regex
  bank for API keys (5 vendors), private-key markers, emails (column-
  scoped), phones (E.164 + US), credit-card PANs (Luhn-validated),
  XSS / SQLi / log4j / path-traversal / SSTI injection markers; a
  conservative NSFW wordlist at `sdg_skill/validator/data/g10_wordlist.txt`;
  and a Luhn helper. Hits go through `redact_str` before they enter the
  report; raw API-key bytes never reach `validation_report.json`. The
  hit list is capped at 50 with a `truncated` flag. (done 2026-05-07,
  AUTODRIVE-E4)
  - (deps: T23)
- [x] **T25** Wire `validation_report.json` writer. The
  `sdg-skill validate` CLI verb runs the orchestrator (G01–G10),
  schema-validates the report against `specs/schemas/validation-report.schema.json`
  before writing, prints a one-line summary per check, and exits 0 on
  pass / 2 on fail. (done 2026-05-07, AUTODRIVE-E3 + AUTODRIVE-E4)
  - Acceptance: Positive fixture report exits 0; any fault fixture
    exits 2; report file validates against the schema; redaction
    applies to every emitted string.
  - (deps: T18, T20, T22, T24)

### Generator (LLM clients)

- [x] **T26** Tests for the tests-only `ReplayClient`. Deterministic; reads
  canned CSVs from `tests/_fixtures/canned/` and replays per-table on demand.
  Note: the fixture lives under `tests/_fixtures/` (not the production
  `sdg_skill.*` package) per AUTODRIVE rule "no fake on the user-visible CLI".
  - Acceptance: Same input → same output, byte-equal across runs; missing
    fixture raises `ReplayFixtureMissingError`. (done 2026-05-07, AUTODRIVE-E2)
  - (deps: T11)
- [x] **T27** Implement `LLMClient` Protocol + tests-only `ReplayClient`.
  Protocol lives at `sdg_skill/generator/llm_clients/__init__.py`. The
  `ReplayClient` lives at `tests/_fixtures/replay_client.py` with a docstring
  forbidding import from any module under `sdg_skill.*`. (done 2026-05-07,
  AUTODRIVE-E2)
  - (deps: T26)
- [x] **T28** Tests for the per-table topological generator loop using the
  tests-only `ReplayClient`. Asserts toy schema round-trips with the right
  table count, row counts, parent_pools growth, and a `MalformedCsvFenceError`
  on malformed responses. (done 2026-05-07, AUTODRIVE-E2)
  - (deps: T17, T27)
- [x] **T29** Implement `sdg_skill/generator/loop.py` (per-table topo loop +
  CSV fence parser + FK pool propagation). Defaults to walking
  `parsed.topological_order_with_back_edges()`; injects parent pool values
  per-table; parses `\`\`\`csv table=<name>` fences with header validation.
  CLI `sdg-skill generate <skills_md> --parsed-schema <p> --out-dir <d>
  --provider vertex` replaces the stub at `cli.py:191`. The `--provider`
  option accepts only `"vertex"` in P0 and rejects other names with a
  Phase-1 message. Live smoke against toy_2tables on Vertex
  `gemini-3-flash-preview` at `GOOGLE_CLOUD_LOCATION="global"` produced 5+5
  valid rows, FK-consistent, RFC-4180 quoted, in 25.7s wall-clock for
  ~$0.003 of Vertex spend. (done 2026-05-07, AUTODRIVE-E2)
  - (deps: T28)
- [x] **T30** Implement `sdg_skill/generator/llm_clients/vertex.py` using
  `google-genai`. Mandatory: `temperature=0`, `top_p=0.95`, per-call
  timeout (30s), exponential backoff retry (max 3, jitter), records
  `model_version` and `usage_metadata` (input/output/total tokens with
  thinking tokens summed into output per ADR-014).
  - **Status:** Done. `LLMClient` Protocol + `UsageMetadata` +
    `CompletionResult` live in `sdg_skill/generator/llm_clients/__init__.py`.
    `VertexClient` defaults to `gemini-3-flash-preview` and enforces
    `GOOGLE_CLOUD_LOCATION="global"` (the preview model is not published
    to regional endpoints; see ADR-014). Live probe at the global
    endpoint returns `text="ready"`, `model_version="gemini-3-flash-preview"`,
    visible candidate + thinking tokens, latency under 11s.
  - Acceptance: `SDG_SKILL_RUN_NETWORK_TESTS=1 pytest tests/unit/test_vertex_client.py` exits 0 with the four `GOOGLE_*` env vars exported. (done 2026-05-07, AUTODRIVE-E7)
  - (deps: T29)
- [x] **T30a** Implement `sdg_skill/generator/pricing.py` — per-token USD
  pricing constants + a `usd_cost(usage_metadata, model)` helper. Marked
  approximate via `provenance.llm.usd_cost_approximate=true`.
  - **Status:** Done. `PRICING` covers `gemini-3-flash-preview` (preview
    rates mirror 2.5-flash until Google publishes a public list price)
    and `gemini-2.5-flash` (GA fallback). `usd_cost` returns `Decimal`
    quantized to six decimal places; unknown models raise
    `UnknownPricingError` (fail loud).
  - Acceptance: hand-calculated reference row passes to six decimal
    places; zero-token row returns `Decimal("0.000000")`; unknown model
    raises typed error. (done 2026-05-07, AUTODRIVE-E7)
  - (deps: T30)

### Manifest + provenance

- [x] **T31** Tests + impl for `sdg_skill/io/manifest.py` (artefact
  inventory + sha256 + atomic write). The writer walks `run_dir`,
  classifies every artefact (`skills`, `csv`, `manifest`,
  `provenance`, `validation_report`, `eval`), records sha256 and bytes,
  validates against `specs/schemas/manifest.schema.json` before write,
  and persists atomically (`.tmp` + `fsync` + `os.replace`). The
  `generate` and `validate` CLI verbs both call it. (done 2026-05-07,
  AUTODRIVE-E5)
  - (deps: T18)
- [x] **T32** Tests + impl for `sdg_skill/io/provenance.py`. Fields
  per PLAN §10: `run_id`, `started_at_utc`, `finished_at_utc`,
  `package_version`, `prompt_template_version`, `schema_sha256`,
  `spec_sha256`, `skills_sha256`, `code{git_commit, python_version,
  platform}`, `llm{provider, model, model_version, temperature, top_p,
  seed, usage{input_tokens, output_tokens, total_tokens}, usd_cost,
  usd_cost_approximate}`, `timings_ms`, `gate_results_summary`. All
  string values pass through `redact_str`; `usd_cost` is `Decimal`
  serialised as a string at the JSON boundary. The writer
  schema-validates before persisting and writes atomically. (done
  2026-05-07, AUTODRIVE-E5)
  - (deps: T18, T08)

### CLI

- [x] **T33** Tests for `sdg_skill/cli.py` (typer + CliRunner). _(`tests/test_cli.py` shipped)_
- [x] **T34** Implement `sdg_skill/cli.py`. Every verb wired:
  `compose` → `generate` → `validate` → `demo`. Provider option enum
  is `{"vertex"}` in P0 with a typed Phase-1 rejection for other names.
  No `fake` / `dry-run` / `mock` / `replay` strings in the CLI surface
  or `--help` output. Live demo against `examples/schemas/toy_2tables.sql`
  on `gemini-3-flash-preview` produced run `20260507-205345Z-3fa1be3b`:
  2 tables, 10 rows, gates 7 pass / 3 scope-skip / 0 fail, $0.003078
  USD, 6.3s wall-clock. (done 2026-05-07, AUTODRIVE-E6)
  - (deps: T33)

### Evaluation framework

- [x] **T34a** Write `specs/schemas/eval-report.schema.json` covering all
  metrics from PLAN section 9: gate_pass_rate, skill_coverage,
  fk_orphan_count, unique_violations, check_violations,
  content_safety_flags, latency_ms_p50, latency_ms_p95, usd_cost.
  Draft 2020-12 with additionalProperties false. (done 2026-05-07,
  AUTODRIVE-E8)
  - (deps: T18)
- [x] **T35** Implement `sdg_skill/eval/runner.py`. The `run_eval()`
  entry walks the requested fleet (toy_2tables, library, delta_astra),
  runs the demo pipeline against each via `_pipeline.run_pipeline`,
  computes the nine metrics, schema-validates each row, appends one
  line to `evals/history.jsonl` (open-append, never truncate), and
  regenerates `docs/eval-report.md` from the cumulative history
  (newest-first per group). The runner rejects any provider that is
  not vertex in Phase 0 with a Phase-1 message. Tests inject the
  tests-only ReplayClient via the `client_factory` argument. (done
  2026-05-07, AUTODRIVE-E8)
  - (deps: T34, T34a)

### End-to-end demo

- [x] **T36** Offline smoke run via the tests-only `ReplayClient`. The
  eval runner exercises the full pipeline against canned CSVs without
  touching the network. (done 2026-05-07, AUTODRIVE-E8)
  - (deps: T35)
- [x] **T37** Live run with Vertex Gemini (`gemini-3-flash-preview` at
  `GOOGLE_CLOUD_LOCATION="global"`) against `examples/schemas/delta_astra.sql`.
  Run id: `20260507-211807Z-fe23d4a3`. 16 tables, 160 rows;
  `pass=7 fail=0 skip=3 total=10`; `usd_cost ~ $0.143372`; wall-clock
  295.8s. Artefacts committed to `docs/demos/2026-05-07-delta-astra/`
  (skills.md, specs.md, parsed_schema.json, manifest.json,
  provenance.json, validation_report.json, data/*.csv). (done 2026-05-07,
  AUTODRIVE-E9)
  - (deps: T36, T30, T30a)
- [x] **T37a** Replay rehearsal:
  `sdg-skill validate docs/demos/2026-05-07-delta-astra/` exits 0 with
  the same gate breakdown as the live run. Output captured at
  `docs/demos/2026-05-07-delta-astra/replay.txt`. (done 2026-05-07,
  AUTODRIVE-E9)
  - (deps: T37)
- [x] **T38** Write `docs/release-brief.md` (56 lines, neutral tone;
  shipped / green / deferred / open decisions / three demo fallback
  paths). (done 2026-05-07, AUTODRIVE-E9)
  - (deps: T37a)

---

## Phases A–E — Authoring-tool campaign (parallel to Phase 0; shipped)

These phases were not numbered with `T<id>`s when planned, but they shipped and are now part of the codebase. Recorded here for completeness; do **not** invent retrospective IDs.

- [x] **Phase A** — JSON Schema `schemas/contract-v1.schema.json` (Draft 2020-12; closed grammar).
- [x] **Phase B** — CLI wizard at `cli/sdg_skill_cli/` (`init`, `validate`); golden filled spec at `examples/delta-astra/expected-specs.md`. _(commit `8ce4d94`)_
- [x] **Phase C** — Web UI at `ui/` (React + Vite + Tailwind; pages: Upload / Tables / Review) + Playwright e2e suite. _(commit `a1de2fc`)_
- [x] **Phase D** — FastAPI authoring backend at `backend/sdg_skill_authoring/` (parser, pattern matcher, composer, validator) + Makefile authoring targets + CI authoring job. _(commit `523cab4`)_
- [x] **Phase E** — `C+ → B+` campaign: SHA-pinned `schema_reference`, `null_policy` with Rubin 1976 mechanism, `llm` directives block with auto-lifted FK `do_not_invent`. _(commits `640e838`, `c63536e`, `6439d4c`)_
- [x] **Phase E follow-up** — template ↔ schema reconciliation gate at `tests/unit/test_template_round_trips.py`; aspirational filled example bannered; duplicate `schema/` directory removed. _(commit `22985ee`)_

Three "Path B+ → A−" increments are still on the books: reproducibility (`seed` + `idempotency`), structured PII taxonomy (HIPAA-18 / GDPR Art 9 / Presidio entities), validator severity tiers.

---

## Phase 1 — Multi-provider parity + Reflector

- [ ] **T39** Tests + impl `anthropic.py` client.
- [ ] **T40** Tests + impl `openai.py` client.
- [ ] **T41** Tests + impl `ollama.py` client (httpx).
- [ ] **T42** Reflector: tests + impl. Bounded by `SDG_SKILL_MAX_REFLECT_ITERATIONS`.
- [ ] **T43** Run T35 across all four providers × all three schemas.
- [ ] **T44** Provider matrix written to `docs/provider-matrix.md`.

## Phase 2 — Hardening + DSL + replay

- [ ] **T45** `sdg-skill replay <run-id>` reproduces a prior run from provenance.json.
- [ ] **T46** `sdg-skill diff <run-id-a> <run-id-b>` shows artefact-level differences.
- [ ] **T47** Distribution overrides DSL (`overrides.yaml` folded into composer).
- [ ] **T48** First public release `v0.4.0`.

## Phase F — wire-authored-specs (closed)

- [x] **T49** Wire authored `specs.md` into composer + demo end-to-end (ADR-015).
  Closes the architectural disconnect documented in
  `docs/plans/INVESTIGATION-spec-runtime-disconnect.md`. Lands
  `sdg_skill/composer/contract_loader.py`, `compose --spec`,
  `demo --spec / --no-spec`, the `Contract directives` template block,
  the per-column `Contract hints` table, and provenance hashing of the
  authored bytes. Fixes follow-up newline bug from v5 review (F1).
  *(done 2026-05-08, commits `2ef551d`..HEAD)*

---

## Phase G — empty-Vertex diagnostics + per-table output sizing

Driven by a live failure on Delta Astra `tblProjects`: Vertex returned
an empty body, the parser raised `MalformedCsvFenceError("payload[:500]=''")`,
and the team had no visibility into whether the cause was `MAX_TOKENS`,
`SAFETY`, `RECITATION`, or another `finish_reason`. The current code
discards `raw.candidates[0].finish_reason`, `raw.prompt_feedback.block_reason`,
and `safety_ratings`, leaving every empty response indistinguishable.

The static 16,384-token output cap is also too small for any wide table
at the contract's row count (e.g. `tblProjects`: 100 rows × 15 cols
≈ 25,600 tokens). A contract-aware tool should size the cap from the
parsed schema and contract row count, not a hand-tuned default.

Source of truth for `finish_reason` enum values: Google Gen AI Python
SDK (`/googleapis/python-genai`, v1.33.0) — possible values include
`STOP`, `MAX_TOKENS`, `SAFETY`, `RECITATION`, `LANGUAGE`, `OTHER`,
`BLOCKLIST`, `PROHIBITED_CONTENT`, `SPII`, `MALFORMED_FUNCTION_CALL`,
`IMAGE_*`. Source: `docs/genai.html` in the SDK repo.

- [ ] **T50** Tests for `sdg_skill.generator.token_budget`. Pure-function
  coverage of `estimate_csv_output_tokens(table, rows)`: per-cell estimates
  for UUID / VARCHAR(N) / TEXT / TIMESTAMPTZ / BOOLEAN / INTEGER / NUMERIC,
  CSV delimiter overhead, 1.2× safety margin, hard ceiling at 65,536.
  Lives at `tests/unit/test_token_budget.py`. **Acceptance:** every test
  imports `estimate_csv_output_tokens`, fails red on a fresh checkout,
  and pins token-cost arithmetic so future tweaks are intentional.
- [ ] **T51** Tests for empty-Vertex diagnostics in
  `sdg_skill.generator.llm_clients.vertex`. Establishes the SDK mock
  pattern by patching `genai.Client.models.generate_content` with
  synthetic `GenerateContentResponse` objects covering each documented
  empty-text shape (`finish_reason ∈ {SAFETY, MAX_TOKENS, RECITATION,
  PROHIBITED_CONTENT, BLOCKLIST}` and `prompt_feedback.block_reason`
  with no candidates) plus a control case with non-empty text. Asserts
  `VertexClient.complete()` raises `EmptyVertexResponseError` carrying
  `finish_reason`, `block_reason`, `safety_ratings`, `output_tokens`,
  `table`. Asserts the per-call `max_output_tokens` override is honoured.
  Lives at `tests/unit/test_vertex_client_diagnostics.py`. **Acceptance:**
  six failing test cases on a fresh checkout; pins the diagnostic contract.
- [ ] **T52** Implement Phase G. Lands:
  - `sdg_skill/generator/token_budget.py` — pure module exposing
    `estimate_csv_output_tokens(table, rows) -> int` with `HARD_CEILING`
    and `SAFETY_MARGIN` constants.
  - `sdg_skill/generator/llm_clients/vertex.py` — `EmptyVertexResponseError`,
    `_diagnose_empty_response(raw, table, prompt_token_count)`, per-call
    `max_output_tokens: int | None = None` override on `complete()`,
    raise on empty text after `_text_from_response`.
  - `sdg_skill/generator/llm_clients/__init__.py` — extend `LLMClient`
    Protocol's `complete` signature with the optional `max_output_tokens`
    kwarg so future providers can honour or ignore it.
  - `sdg_skill/generator/loop.py` — import and use
    `estimate_csv_output_tokens` to size each call; classify
    `EmptyVertexResponseError`: `{SAFETY, RECITATION, PROHIBITED_CONTENT,
    BLOCKLIST, SPII}` → no retry, re-raise; `MAX_TOKENS` → retry once
    with cap × 1.5 (capped at `HARD_CEILING`); other → retry once with
    same cap.
  - `sdg_skill/cli.py` — catch `EmptyVertexResponseError` in `generate`
    and `demo` verbs, print structured diagnostic block + remediation
    hint per `finish_reason`, exit 2.
  - `README.md` — three Troubleshooting rows for the documented
    empty-response failure modes.
  **Acceptance:** T50 + T51 tests green; full pytest sweep green
  (≥ 333 tests, coverage ≥ 85%); ruff and mypy --strict clean; one
  squash-merge PR.

---

## Phase-0 critical path (24-hour budget)

```
T04 → T05 → T06 (commit scaffold)
       ↓
T07–T11 (foundations, parallel)
       ↓
T12–T14 (parser)
       ↓
T15–T17 (composer)              T18 (lift schemas)
       ↓                              ↓
T19–T22 (gates G01–G09)               │
       ↓                              ↓
T26–T30 (generator + Vertex)   T23–T25 (G10 + report writer)
                              ↓
                       T31–T32 (manifest + provenance)
                              ↓
                       T33–T34 (CLI)
                              ↓
                       T35–T36 (eval, smoke)
                              ↓
                       T37–T38 (live demo + brief)
```

If we slip: drop T35/T36 (eval framework runs ad-hoc instead) and ship
T37–T38 only. Eval framework can land Phase 1.

## Notes for future me

- **Reuse from sdg-poc, do not import.** Copy small artefacts (JSON Schemas,
  the gate function shapes, the demo schema). No runtime dependency.
- **Per-table generation, not whole-schema.** Whole-schema-in-one-shot blows
  the context window on Delta Astra. The dependency-ordered loop is non-negotiable.
- **Determinism caveat.** Within-provider deterministic via temperature=0 +
  model_version recording. Cross-provider promise is *gate-equivalence*, not
  byte-equivalence.
- **Don't over-prompt.** `skills.md` describes constraints + acceptance + format —
  it does not re-teach SQL or DDL semantics. The authored `specs.md` contract
  carries domain-specific intent.
- **Skill identity = `(version, prompt_template_version, schema_hash, spec_hash, skills_hash)`.** Any
  change bumps `version` in `skills.md` frontmatter.
