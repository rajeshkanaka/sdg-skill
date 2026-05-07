# Essentials — what to build next

**Date:** 2026-05-07. **Audience:** anyone resuming work on `sdg-skill`. **Read time:** 3 minutes.

This is the short, opinionated list. The long-form record lives in [`TASKS.md`](../../TASKS.md). When the items here ship, the README's seven-step flow stops being half-stub.

---

## What ships today

The authoring half of the system is real: `schema.sql` → authored `specs.md` → composed `skills.md`, with a JSON-Schema-validated contract and a G09 well-formed gate on the generated artifact. The web UI, CLI wizard, and FastAPI backend are all live. Reportcard B+. 209 tests passing (`PYTHONPATH=backend:cli uv run pytest`).

## What does not ship today

The runtime half is missing. The CLI confirms it:

- `sdg-skill generate` — exits with `not yet available` (`sdg_skill/cli.py:191`).
- `sdg-skill validate <run_dir>` — runs **G09 only**; the eight integrity/statistics gates and the safety gate are not implemented.
- `sdg-skill demo` — stub.

So the README's steps **5 (run the language model)**, **6 (validate the output)**, and **7 (inspect the run)** cannot complete end-to-end against a real or fake LLM today. Closing this gap is the project's single highest-leverage investment.

---

## The essentials, in execution order

Each block is a single PR-sized chunk. Acceptance is a command, not prose. Dependencies are listed; respect the order.

### E1 · Run-artifact JSON Schemas — *unblocks every later step*

Lift `validation-report.schema.json`, `manifest.schema.json`, `provenance.schema.json` from `sdg-poc` into `specs/schemas/` (the directory exists and is empty).

- **Why first.** Every gate result, manifest, and provenance record below validates against one of these. Without them, the run-artifact contract is implicit.
- **Acceptance.** `python -c "import json; [json.load(open(p)) for p in ('specs/schemas/validation-report.schema.json','specs/schemas/manifest.schema.json','specs/schemas/provenance.schema.json')]"` exits 0.
- **TASKS.md ID.** T18.

### E2 · FakeClient + per-table generator loop — *unblocks `sdg-skill generate`*

Implement `sdg_skill/generator/llm_clients/fake.py` (deterministic, replays canned CSVs from `tests/fixtures/canned/`) and `sdg_skill/generator/loop.py` (per-table topological loop, CSV fence parser, FK pool propagation). Wire the `LLMClient` Protocol so `vertex.py` can drop in next.

- **Why second.** No data flows without this. A deterministic FakeClient also makes every later test offline.
- **Acceptance.** `uv run sdg-skill generate runs/<id>/skills.md --provider fake` writes one CSV per table under `runs/<id>/data/`; toy 3-table fixture round-trips end-to-end.
- **TASKS.md IDs.** T26, T27, T28, T29.

### E3 · Validator gates G01–G08 — *the headline gap*

Implement `sdg_skill/validator/gates.py` (pure Python, no Postgres) covering: row counts, FK orphans, uniques, enum membership, XOR-parent constraint, file-URL domain, distributions, null rates. Build the fixture matrix `tests/fixtures/gates/{positive,fault_g01..fault_g08}/`; each fault must trip exactly one gate.

- **Why third.** Once data is generated, this is the only thing that decides a run is green.
- **Acceptance.** Each fault fixture causes only its named gate to fail; the positive fixture passes all eight.
- **TASKS.md IDs.** T19, T20.

### E4 · Gate G10 content safety — *the remaining gate*

Regex bank + small wordlist for PII patterns, real-looking API keys (`sk-…`, `AIza…`, `ghp_…`), NSFW tokens, common injection payloads (`<script>`, `'; DROP`, `${jndi:`).

- **Acceptance.** Synthetic positive and negative fixtures both behave correctly.
- **TASKS.md IDs.** T23, T24.

### E5 · Manifest, provenance, validation-report writers — *makes runs reproducible*

Implement `sdg_skill/io/manifest.py`, `sdg_skill/io/provenance.py`, and the `validation_report.json` writer (extend `sdg_skill/cli.py`'s current G09-only writer to G01–G10). Provenance fields per PLAN §10; everything routes through `redact()`.

- **Acceptance.** A demo run emits `manifest.json`, `provenance.json`, `validation_report.json`, all validating against the schemas from E1.
- **TASKS.md IDs.** T31, T32, T25.

### E6 · CLI wiring — *makes the README true*

Replace the `generate` and `demo` stubs in `sdg_skill/cli.py:191` and `:239` with real implementations that compose the modules above. Update `validate` to run all ten gates, not just G09.

- **Acceptance.** The README's steps 5–7 work end-to-end against `--provider fake` with zero network. The four `--help` calls exit 0.
- **TASKS.md ID.** T34 (re-tick).

### E7 · Vertex Gemini client + cost metering — *makes the LLM half real*

Implement `sdg_skill/generator/llm_clients/vertex.py` (`google-genai`, `temperature=0`, 30s timeout, exponential backoff with jitter, records `model_version` + `usage_metadata`) and `sdg_skill/generator/pricing.py` (per-token Vertex Gemini Flash 2.5 prices, `usd_cost(usage_metadata, model)` helper, `approximate: true`).

- **Acceptance.** `uv run sdg-skill generate runs/<id>/skills.md --provider vertex` against the Delta Astra schema produces CSVs that pass G01–G10; cost recorded in `provenance.json` < $1.00; wall clock < 6 min.
- **TASKS.md IDs.** T30, T30a.

### E8 · Eval framework — *the regression-detection signal*

Implement `sdg_skill/eval/runner.py`: runs the demo across the three eval schemas with a chosen provider, emits `runs/<id>/eval.json`, appends one line to `evals/history.jsonl`, refreshes `docs/eval-report.md`. Add `specs/schemas/eval-report.schema.json` (PLAN §9 metrics).

- **Acceptance.** `evals/history.jsonl` grows by exactly one line per run; `eval.json` validates against the schema.
- **TASKS.md IDs.** T34a, T35.

### E9 · End-to-end demo + brief — *the proof*

Smoke run with FakeClient across all three eval schemas (T36); live run with Vertex against Delta Astra, artefacts committed to `docs/demos/<date>-delta-astra/` (T37); replay rehearsal of the committed artefacts to validate the offline backup path (T37a); one-page brief at `docs/cto-brief.md` (T38).

- **Acceptance.** `uv run sdg-skill validate docs/demos/<date>-delta-astra/` exits 0; the brief lists shipped / green / deferred / decisions-needed in one page.

---

## Lower-priority, on the books but defer

- **Structured JSON logger (T9, T10).** Redaction itself ships; emit-as-JSON is nice-to-have, not blocking. Pick up after E6.
- **Phase 1 providers (T39–T41) + Reflector (T42).** Cross-provider parity and retry-on-failure are P1 work. Vertex first.
- **Phase 2 (T45–T48).** Replay, diff, overrides DSL, public release.
- **Path B+ → A− grammar increments.** Reproducibility (`seed` + `idempotency`), PII taxonomy (HIPAA-18 / GDPR Art 9 / Presidio), validator severity tiers. See `reportcard.md`. These improve the contract, not the runtime — schedule independently of E1–E9.

---

## Done-criteria for the campaign as a whole

The seven-step flow in `README.md` works end-to-end against `--provider fake` with zero network, and against `--provider vertex` for one schema with `usd_cost < $1.00` and wall clock `< 6 min`. The committed `docs/demos/` artefacts re-validate offline. After that, the project's runtime claim matches its authoring claim, and `validate` is no longer "Partial (G09 only)".
