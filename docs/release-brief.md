# sdg-skill — release brief

**Date:** 2026-05-07. **Status:** AUTODRIVE-ESSENTIALS campaign closed; the runtime path is live against Vertex Gemini.

## Shipped

- **End-to-end CLI flow.** Four verbs are wired: `compose`, `generate`, `validate`, `demo`. The `demo` verb chains the other three and emits a single summary.
- **Live LLM provider.** `sdg_skill/generator/llm_clients/vertex.py` drives `gemini-3-flash-preview` via the `google-genai` SDK at `GOOGLE_CLOUD_LOCATION="global"` (the preview model is not published to regional endpoints; ADR-014 pins this). Per-call retry on 429/503/504; thinking-budget defaults to 0 for structured-output runs.
- **Cost metering.** `sdg_skill/generator/pricing.py` carries per-1k-token rates for `gemini-3-flash-preview` and `gemini-2.5-flash`. `usd_cost(usage, model)` returns `Decimal` quantised to six decimal places. Provenance records the figure as a string with `usd_cost_approximate=true`.
- **Per-table generator loop.** Topological walk with cycle-FK back-edge handling, parent-pool propagation, and a strict CSV-fence parser with header validation.
- **Ten validator gates.** G01 row_counts, G02 fk_orphans, G03 uniques, G04 enum_memberships, G05 xor_parent_constraint, G06 file_url_domain, G07 distributions, G08 null_rates, G09 skill_well_formed, G10 content_safety. Each is a pure-Python function returning a typed `GateResult`. The orchestrator emits pass/fail/skip per gate plus a summary.
- **Run-artefact trio.** `manifest.json` (artefact inventory + sha256 + sizes), `provenance.json` (recipe + token usage + cost + per-stage timings), `validation_report.json` (gate outcomes). Each is atomically written and schema-validated against `specs/schemas/*.schema.json` before the file lands.
- **Eval framework.** `sdg_skill.eval.runner.run_eval()` walks the eval fleet (toy / library / delta_astra), computes nine PLAN-section-9 metrics per row, append-emits to `evals/history.jsonl`, and regenerates `docs/eval-report.md` from the cumulative history.
- **Redaction layer enforced.** Every string entering provenance or a gate report passes through `sdg_skill.io.redact.redact_str`. The G10 fault matrix proves API-key bytes never reach disk in plaintext.

## Green

- **Test surface:** 303 unit + integration tests passing (was 213 at campaign start). One network-gated probe skipped offline. Lint clean (`ruff`); type-check clean (`mypy --strict`) on the new surfaces.
- **Live Delta Astra demo, run `20260507-211807Z-fe23d4a3`:**
  - 16 tables, 160 rows produced.
  - Gate summary: `pass=7, fail=0, skip=3, total=10` (G05 / G06 / G08 scope-skip; the synthesised demo contract carries no `xor_parent`, no `file_url_domain`, and no `null_policy.per_column` entries).
  - `usd_cost ~ $0.143372` (well under the $1 ceiling).
  - Wall-clock 295.8s (under the 6-minute ceiling).
  - Artefacts committed to `docs/demos/2026-05-07-delta-astra/`.
- **Offline replay rehearsal:** `sdg-skill validate docs/demos/2026-05-07-delta-astra/` exits 0 with the same gate breakdown. Zero network egress. The committed `validation_report.json` is schema-valid against `specs/schemas/validation-report.schema.json`.

## Deferred (Phase 1)

- Multi-provider parity: `anthropic`, `openai`, `ollama`. The CLI accepts only `vertex` in P0 and rejects other names with a typed Phase-1 message.
- Reflector loop (validator-fail to generator-retry).
- Richer contract grammar: structured `xor_parent` block, scoped `file_url_domain`, per-column `null_policy` (G05 / G06 / G08 are scope-skipping today because the synthesised demo contract does not declare them).
- PII taxonomy (HIPAA-18, GDPR Art 9, Presidio entities) for G10. The current bank covers API keys, emails, phones, Luhn-checked PANs, and a small NSFW wordlist; the broader taxonomy is a Phase-1 increment.
- Validator severity tiers (advisory vs blocker per gate).
- Reproducibility primitives (`seed`, `idempotency`).

## Open decisions

- **Preview-model migration.** `gemini-3-flash-preview` is the current default. The decision should be revisited when the GA 3-flash lands; the pricing table already carries `gemini-2.5-flash` as a documented fallback.
- **G07 sample-size threshold.** The duplicate-rate gate skips columns with fewer than 25 non-null values (sampling variance dominates below that). The threshold is a constant in `sdg_skill/validator/gates.py`; production runs that produce tens of rows per table fall under it.
- **PAN redaction.** The redact module masks API-key shapes but not credit-card numbers. Hits in `validation_report.json` therefore expose the matched PAN excerpt. Extending `sdg_skill/io/redact.py` to mask PANs would close the gap.

## Demo fallback paths

1. **Live run** (default). `sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex` against the live Vertex provider.
2. **Cached live run.** Replay the committed `docs/demos/2026-05-07-delta-astra/` via `sdg-skill validate <path>`. Zero network; zero spend; the report and CSVs are byte-identical to the original run.
3. **Offline test surface.** `pytest -q --ignore=tests/e2e` exercises every code path against the tests-only `ReplayClient`. 303 tests, 4-second wall-clock, no quota or billing event.

## Pointers

- `STATE.md` — current task and last commit.
- `TASKS.md` — work breakdown with stable IDs.
- `PLAN.md` — design rationale, gate semantics, cost budget.
- `docs/decisions.md` — architectural decision records (ADR-001 through ADR-014).
- `docs/plans/AUTODRIVE-ESSENTIALS.md` — the campaign blueprint that closed the runtime path.
- `docs/eval-report.md` — history (regenerated on every `python -m sdg_skill.eval.runner`).
- `reportcard.md` — the contract-grammar grade.
