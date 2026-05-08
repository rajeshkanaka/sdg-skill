# sdg-skill v6 — v5 remediation pass

**Date:** 2026-05-08. **Method:** strict-reviewer audit of `8ab7b7c` against the v5 findings F1–F6. Live `compose --spec` re-run, raw skill inspection (the same `sed` slice that exposed F1), test-source grep for the F3 fixture, TASKS.md scan for T49, `compose --help` scan for sidecar mentions, offline pytest sweep, `evals/history.jsonl` line count. **Predecessors:** [v2](./SPECS-MD-v2-REVIEW.md), [v3](./SPECS-MD-v3-REVIEW.md), [v4](./SPECS-MD-v4-REVIEW.md), [v5](./SPECS-MD-v5-REVIEW.md).

## Verdict

**Four of six v5 findings cleanly resolved. The two deferred (F2, F6) remain deferred and that's honest — both are documented as follow-ups in the v5 status banner.** No new blockers; one new minor (G3) carried out of the F3 fix.

The Contract-hints table now renders as a real Markdown table — the LLM at generation time will actually parse the per-column hints as a structured grid, not as a pipe-blob. The `+200` bytes (45,915 → 46,115) the fix added are exactly the inter-row newlines. Tests stay green; `T49` lives in TASKS.md under "Phase F — wire-authored-specs (closed)"; `compose --help` now lists the sidecar artefacts. The wiring is honest end-to-end at the prompt-template level.

## v5 findings × v6 status

| # | v5 finding | Status | Evidence |
|---|---|---|---|
| **F1** | Markdown newline bug — Contract-hints rows concatenated on one logical line | **Resolved** | `sed -n '122,141p' /tmp/skill-v5-fix.md` shows the header / separator / one row per line. Real Markdown table. Bytes 45,915 → 46,115 (+200, the missing newlines). Commit `8ab7b7c` |
| F2 | No fresh live Vertex demo with the rich contract | **Deferred** (per v5 banner) | `evals/history.jsonl` still 2 rows; last entry `run_id=20260507-214558Z-7039bf26 finished=2026-05-07T21:50:04Z` (pre-wiring). Acceptable — needs real Vertex spend |
| F3 | Renderer's null_rate / distribution / mechanism columns unverified end-to-end | **Resolved** | `tests/unit/test_composer_with_contract.py:291` adds `test_contract_hints_columns_carry_distribution_null_rate_pii` with the explicit comment "v5 review F3"; `test_compose_renders_pii_policy_and_null_rate:142` asserts `"0.05"` (the null_rate value) appears in the rendered skill |
| F4 | TASKS.md missing T-id for the wiring | **Resolved** | TASKS.md:341–343 — "Phase F — wire-authored-specs (closed) · T49 Wire authored specs.md into composer + demo end-to-end (ADR-015)" |
| F5 | `compose --help` did not mention `parsed_schema.json` / `compose_meta.json` sidecars | **Resolved** | Help output now lists `parsed_schema.json — the structured ParsedSchema (consumed later by ...)` and `compose_meta.json — schema_hash, spec_hash, contract_sha256 (when ...)` |
| F6 | `tests/e2e/*.py` ERROR on collection unless `--ignore=tests/e2e`; `pytest-playwright` not in dev deps | **Deferred** (per v5 banner; carry-over from v4 N6) | Offline sweep still uses `--ignore=tests/e2e`; collection-only on tests/e2e shows the seven test names without obvious errors, but the actual run still depends on Playwright deps that are not in the `dev` extra |

## New issues surfaced this cycle

| # | Issue | Severity |
|---|---|---|
| **G1** | Delta Astra reference contract still declares **no** null_rate, distributions, or mechanism on any column. F3's renderer test proves the *machinery* surfaces those fields, but no real-data round-trip exercises them. When F2 lands, the live demo will still emit em-dashes in those columns unless `examples/delta-astra/expected-specs.md` is enriched first. Recommend: add 2–3 representative declarations (e.g., `strCustStatus` distribution, `strPhone` null_rate 0.10, `dtCreatedDate` mechanism MCAR) before the next live run, so G08 actually has work to do | Minor |
| G2 | F1 fix added two consecutive blank lines after each Contract-hints table (line 141 + 142 in the rendered skill). Cosmetic only — Markdown collapses to one — but the trailing newline emission could be tightened to a single blank-line separator for cleaner diffs | Trivial |
| G3 | F6 has now slipped through three reviews (v4 N6, v5 F6, v6 F6). The "tests pass" claim is fragile because it depends on the `--ignore=tests/e2e` flag every time. Schedule it explicitly or delete the seven `tests/e2e/*.py` files until Playwright deps land | Minor |

## Recommended next moves

1. **Run F2 — the one PR that actually proves the wiring works.** With `8ab7b7c` merged, run `uv run sdg-skill demo --schema examples/delta-astra/schema.sql --spec examples/delta-astra/expected-specs.md --provider vertex` (Vertex env exported). Commit fresh artefacts to `docs/demos/2026-05-08-delta-astra/`. The new `validation_report.json` is the proof: gates G05 / G06 should run for real (their inputs come from the rich contract's relationships block); G08 will still scope-skip until G1 is addressed. Append a fresh row to `evals/history.jsonl`.
2. **Address G1 in the same PR as F2** — enrich `examples/delta-astra/expected-specs.md` with a handful of null_rate / distribution / mechanism declarations so the live run exercises G08 + the rendered hint columns are not all em-dashes.
3. **F6 / G3 — close it for real.** Either add `pytest-playwright` to `[project.optional-dependencies].dev` and a session fixture that boots uvicorn + vite preview, or delete the seven e2e test files until that work is scheduled. The current "ignore on every run" is technical debt every reviewer trips over.

## Single-line summary

The remediation pass is clean — the prompt template is now Markdown-correct, the renderer is unit-tested for the rich-grammar fields, governance is in order. One live demo + one contract enrichment + one dev-deps PR remain. None of them require redesign.
