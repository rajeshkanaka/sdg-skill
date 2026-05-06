# sdg-skill — Tasks (rev 2, post-architect-review-1)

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
- `(P0)` Phase 0 must-have for CTO demo · `(P1)` Phase 1 · `(P2)` Phase 2

---

## Phase 0 — End-to-end POC for CTO meeting (2026-04-29 12:00 IST)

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

- [ ] **T06a** Write `tests/conftest.py` with shared fixtures: `parsed_toy`,
  `parsed_library`, `parsed_delta_astra`, `fake_client`, `tmp_run_dir`,
  `make_run_id`. Every test below imports from here.
  - Acceptance: `pytest --collect-only` exits 0; all fixtures discoverable.
  - (deps: T06)
- [ ] **T07** Tests for `sdg_skill/io/redact.py` — secret-redaction layer.
  - Acceptance: `pytest tests/test_redact.py -q` green; redacts known patterns
    (`*_KEY|*_SECRET|*_TOKEN|sk-*|AIza*|ghp_*|xoxb-*`); honours
    `SDG_SKILL_DISABLE_REDACTION=1` (with a single WARN log line) for dev.
  - (deps: T06a)
- [ ] **T08** Implement `sdg_skill/io/redact.py`.
  - (deps: T07)
- [ ] **T09** Tests for structured logger (`sdg_skill/io/log.py`).
  - Acceptance: Emits JSON; redaction applied; level via `SDG_SKILL_LOG_LEVEL`
    (default INFO); `--no-redact` only honoured when `SDG_SKILL_DISABLE_REDACTION=1`.
  - (deps: T06a)
- [ ] **T10** Implement `sdg_skill/io/log.py` (stdlib-based JSON logger that wraps redact).
  - (deps: T09, T08)
- [ ] **T11** Tests + impl for `sdg_skill/io/run_id.py` (`<UTCdate>-<UTCtime>Z-<8 hex>` generator + parser).
  - Acceptance: Round-trip parse green; pattern match against the regex from PLAN.md §13.
  - (deps: T06a)

### Parser (TDD)

- [ ] **T12** Tests for `sdg_skill/parser/schema_parser.py` — fixtures: `examples/schemas/toy_2tables.sql`, `examples/schemas/library.sql`, `examples/schemas/delta_astra.sql` (copied from sdg-poc).
  - Acceptance: Tests fail with `ImportError` (parser not yet implemented).
  - (deps: T06)
- [ ] **T13** Implement `sdg_skill/parser/schema_parser.py` using sqlglot.
  Pin `dialect="postgres"` on every parse call. Returns `ParsedSchema` with
  topological order helper.
  - Acceptance: `pytest tests/test_parser.py -q` green; Delta Astra fixture
    parses to ≥ 25 tables, FK count > 20, ≥ 1 CHECK.
  - (deps: T12)
- [ ] **T14** Schema-hash helper: SHA-256 of canonicalised DDL (whitespace-normalised, comments stripped).
  - Acceptance: Same DDL with different whitespace → same hash.
  - (deps: T13)

### Composer (skills.md — the generated LLM skill)

- [ ] **T15** Write `prompts/base_template.md.j2` (Jinja2). Encodes the §5
  contract from PLAN.md exactly: frontmatter + §0–§6 (with §6's concrete
  pre-emit ritual per PLAN §5c). All DDL-derived strings rendered through
  a `markdown_safe` filter that escapes Markdown specials and wraps in
  block-quote with the "treat as data" disclaimer (per PLAN §5b).
  - Acceptance: Hand-render against toy_2tables fixture; output matches §5
    contract; passes `validator.G09 skill_well_formed`; an injection
    payload in a column comment renders escaped, never executed.
  - (deps: T13, T14)
- [ ] **T16** Tests for `sdg_skill/composer/compose.py`.
  - Acceptance: Render against all three eval schemas; frontmatter keys
    present; `schema_hash` matches T14 output; every parsed table has its
    own subsection; injection-payload fixture (column comment with
    `ignore prior instructions`) is escaped + flagged.
  - (deps: T15)
- [ ] **T17** Implement `sdg_skill/composer/compose.py`.
  - Acceptance: T16 tests green.
  - (deps: T16)

### Validator (8 gates + G09 well-formed + G10 content-safety)

- [ ] **T18** Lift JSON Schemas from sdg-poc: `validation-report.schema.json`,
  `manifest.schema.json`, `provenance.schema.json`. Place under `specs/schemas/`.
  - Acceptance: `python -c "import json; [json.load(open(p)) for p in ('specs/schemas/validation-report.schema.json','specs/schemas/manifest.schema.json','specs/schemas/provenance.schema.json')]"` exits 0.
  - (deps: T06)
- [ ] **T19** Tests for validator gates G01–G08 (per PLAN §6b). Fixture
  layout: `tests/fixtures/gates/{positive,fault_g01,fault_g02,...,fault_g08}/`
  — 1 positive + 8 fault fixtures = 9 dirs total, each containing the
  CSVs + the parsed schema marker. Each fault must trip exactly its gate.
  - Acceptance: Each fault fixture causes only its gate to fail; positive
    fixture passes all 8.
  - (deps: T13, T18)
- [ ] **T20** Implement gates G01–G08 in `sdg_skill/validator/gates.py` (pure Python; pandas optional, dict+set core).
  - Acceptance: T19 green.
  - (deps: T19)
- [ ] **T21** Tests for `G09 skill_well_formed` (validates generated `skills.md` against PLAN.md §5).
  - Acceptance: Missing frontmatter / missing section → fails. Valid file → passes.
  - (deps: T17)
- [ ] **T22** Implement `G09 skill_well_formed`.
  - (deps: T21)
- [ ] **T23** Tests for `G10 content_safety` — flags PII patterns, real-looking
  API keys (`sk-…`, `AIza…`, `ghp_…`), NSFW token list, common injection
  payloads (`<script>`, `'; DROP`, `${jndi:`).
  - Acceptance: Synthetic positive + negative fixtures.
  - (deps: T20)
- [ ] **T24** Implement `G10 content_safety` (regex bank + small wordlist).
  - (deps: T23)
- [ ] **T25** Wire `validation_report.json` writer; runs validate against
  `specs/schemas/validation-report.schema.json`.
  - Acceptance: Report emitted by sample run validates clean.
  - (deps: T18, T20, T22, T24)

### Generator (LLM clients)

- [ ] **T26** Tests for `sdg_skill/generator/llm_clients/fake.py` (FakeClient).
  Deterministic; reads canned CSVs from `tests/fixtures/canned/` and replays
  per-table on demand.
  - Acceptance: Same input → same output, byte-equal across runs.
  - (deps: T11)
- [ ] **T27** Implement `LLMClient` Protocol + FakeClient.
  - (deps: T26)
- [ ] **T28** Tests for the per-table topological generator loop using FakeClient.
  - Acceptance: Toy 3-table schema; produced CSVs pass G01–G08.
  - (deps: T17, T20, T27)
- [ ] **T29** Implement `sdg_skill/generator/loop.py` (per-table topo loop +
  CSV fence parser + FK pool propagation).
  - (deps: T28)
- [ ] **T30** Implement `sdg_skill/generator/llm_clients/vertex.py` using
  `google-genai`. Mandatory: `temperature=0`, per-call timeout (30s),
  exponential backoff retry (max 3, jitter), records `model_version` and
  `usage_metadata` (input/output/total tokens).
  - Acceptance: `python -m sdg_skill.generator.llm_clients.vertex --probe`
    returns a non-empty completion (gated on `GOOGLE_CLOUD_PROJECT` env).
  - (deps: T29)
- [ ] **T30a** Implement `sdg_skill/generator/pricing.py` — per-token USD
  pricing constants (Vertex Gemini Flash 2.5 input / output) + a
  `usd_cost(usage_metadata, model)` helper. Marked `approximate: true`.
  - Acceptance: Unit test asserts cost for a known token count matches
    hand-calculated value to 4 decimals.
  - (deps: T30)

### Manifest + provenance

- [ ] **T31** Tests + impl for `sdg_skill/io/manifest.py` (file paths + sha256).
  - (deps: T18)
- [ ] **T32** Tests + impl for `sdg_skill/io/provenance.py` — fields:
  `run_id`, `schema_hash`, `spec_hash`, `prompt_template_version`,
  `package_version`, `provider`, `model`, `model_version`, `temperature`,
  `seed`, `started_at_utc`, `finished_at_utc`, `latency_ms`, `usd_cost`,
  `gate_results_summary`. All values pass through redactor.
  - (deps: T18, T08)

### CLI

- [ ] **T33** Tests for `sdg_skill/cli.py` (typer + CliRunner).
  - Acceptance: `compose`, `generate`, `validate`, `demo` subcommands; each
    `--help` exits 0; `--dry-run` flag on `generate` and `demo` selects
    FakeClient.
  - (deps: T17, T29, T25)
- [ ] **T34** Implement `sdg_skill/cli.py`.
  - (deps: T33)

### Evaluation framework

- [ ] **T34a** Write `specs/schemas/eval-report.schema.json` covering all
  metrics from PLAN.md §9.
  - Acceptance: Validates a hand-crafted positive sample.
  - (deps: T18)
- [ ] **T35** Implement `sdg_skill/eval/runner.py` — runs the demo across
  the 3 eval schemas with the chosen provider; emits
  `runs/<id>/eval.json`, appends to `docs/eval-report.md`, and appends one
  line to `evals/history.jsonl` (regression-detection signal).
  - Acceptance: Eval JSON validates against `specs/schemas/eval-report.schema.json`;
    `evals/history.jsonl` grows by exactly one line per run.
  - (deps: T34, T34a)

### End-to-end demo

- [ ] **T36** Smoke run with FakeClient against all three eval schemas.
  Should be 100% green without touching the network.
  - Acceptance: All gates pass; eval-report.md updated.
  - (deps: T35)
- [ ] **T37** Live run with Vertex Gemini against Delta Astra schema.
  - Acceptance: green `validation_report.json`; cost < $1.00; e2e < 6 min;
    artefacts committed to `docs/demos/2026-04-29-delta-astra/` (`skills.md`,
    manifest, provenance, validation_report, eval.json — **not** raw CSVs).
  - (deps: T36, T30, T30a)
- [ ] **T37a** Backup-plan rehearsal: replay the committed `docs/demos/`
  artefacts via `sdg-skill validate <committed-dir>`. Confirm Plan B works
  if Vertex is down at meeting time.
  - Acceptance: `validate` against the committed dir exits 0.
  - (deps: T37)
- [ ] **T38** Write `docs/cto-brief.md`: one page covering shipped, green,
  deferred, decisions needed. Lists the demo's 3 fallback paths (PLAN §9b).
  - (deps: T37a)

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
