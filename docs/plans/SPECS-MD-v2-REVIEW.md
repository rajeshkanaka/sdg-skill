# specs.md v2 — review

**Date:** 2026-05-07. **Method:** four parallel review agents (drift, schema-duplication, README accuracy, template↔schema alignment).

## Verdict

**`docs/specs-template.md` is broken.** It documents 7 fields the JSON Schema rejects. A fresh engineer copying it fails `validate-spec` on day 1. The README has broken runtime commands. The plan is partially obsolete. Two `contract-v1.schema.json` files exist.

## Findings

| # | Finding | Severity | Evidence |
|---|---|---|---|
| 1 | Template documents fields the schema rejects | **Critical** | Root `id`/`version`/`status`; `relationships.{cardinality, orphan_policy, orphan_rate, on_delete, on_update}` (closed `Relationship` $def L385–396); `severity:` on `cross_column_rules` (L339–347) and `validators` (L398–409); `llm.must_use_provided_values` (closed `LLMDirectives`); per-column `pii.kind`; per-column `pii.policy: synthesize\|redact` — schema uses `synthetic\|redacted\|none-allowed` |
| 2 | README runtime commands stubbed or wrong | **High** | `sdg-skill compose --spec` — no such flag (`cli.py:69-103`); `sdg-skill generate --provider vertex` — stub exits 64 (`cli.py:190-196`); `sdg-skill demo` — stub (`cli.py:238-244`); `sdg-skill validate` runs only G09; `make demo` invokes the broken stub |
| 3 | Two filled-example references compete | **High** | `docs/specs-astra-filled-example.md` (aspirational; would fail validation) vs `examples/delta-astra/expected-specs.md` (CLI-emitted; validates). README points at the broken one |
| 4 | Duplicate schema dirs | **Medium** | `schema/contract-v1.schema.json` (311 lines, stale) vs `schemas/contract-v1.schema.json` (411 lines, canonical). Only loose reference to stale: `test_schema.py:19` |
| 5 | "181 tests" badge unverified | **Medium** | Real `def test_` count ~170; README's own inline breakdown sums to 116 |
| 6 | SPECS-MD-v2-PLAN partially obsolete | **Medium** | Items 2, 5 shipped (better than spec'd); items 1, 3, 4 template-only; item 6 shipped in degraded `is_pii: boolean` shape with enum drift |
| 7 | STATE.md stale | **Low** | Cites future-tense CTO meeting (2026-04-29) and last commit `04ab44b` (11 behind HEAD) |
| 8 | Node 20+ badge unbacked | **Low** | `ui/package.json` has no `engines` field |

## Recommended sequence

1. **Add `tests/unit/test_template_round_trips.py`** — extract the template's YAML block, fill `<placeholder>`s with valid samples, assert it validates against `schemas/contract-v1.schema.json`. One test, ~30 lines, catches every drift in finding #1 and prevents recurrence.
2. **Pick a side per broken field.** Extend schema for severity tiers + per-column PII taxonomy (already on reportcard's "Path B+ → A−"). Strip template for identity, relationship-integrity, and `must_use_provided_values` until shipped. Reconcile `pii.policy` enum to a single vocabulary.
3. **Reconcile filled examples.** Point README + template at `examples/delta-astra/expected-specs.md` as canonical. Banner `docs/specs-astra-filled-example.md` as "aspirational target — not all fields validate today."
4. **README repairs.** Delete or label the Phase-0 runtime block; fix `sdg-skill compose` flags; recompute test count from `pytest --collect-only -q`; add `"engines": {"node": ">=20"}` to `ui/package.json`.
5. **Cleanup.** Delete `schema/` (singular); update `test_schema.py` to load `schemas/`; refresh `STATE.md` to current HEAD and phase.
6. **Update `SPECS-MD-v2-PLAN.md`** as a reconciliation doc — mark items 2/5 DONE with ADR refs, items 1/3/4 deferred, item 6 partial with enum drift; redirect future work to reportcard's three increments (reproducibility, PII taxonomy, severity tiers).

## Single-line summary

The visual upgrades shipped work. What's underneath does not. Step 1 is the gate — no other fix lands until the round-trip test exists, because without it any future template change drifts again silently.
