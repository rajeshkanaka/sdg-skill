# specs.md v3 — review

**Date:** 2026-05-07. **Method:** bash gate-test execution + one final-eye review agent. **Predecessor:** [`SPECS-MD-v2-REVIEW.md`](./SPECS-MD-v2-REVIEW.md).

## Verdict

**Cycle-2 reconciliation worked.** All 8 V2 findings closed (one with a cosmetic split-label nit). Round-trip gate test passes 3/3 — the durable insurance is in place. Residual issues are all Low / Trivial; nothing user-blocking, no regressions.

## Cycle-2 findings × Cycle-3 status

| # | V2 finding | Status | Evidence |
|---|---|---|---|
| 1 | Template documented fields the schema rejects (Critical) | **Resolved** | All 7 broken fields stripped or quarantined; `pii.policy` enum reconciled to `synthetic\|redacted\|none-allowed`. Round-trip test green. (`docs/specs-template.md:139,287-291,316-327`; `tests/unit/test_template_round_trips.py` 3/3 pass) |
| 2 | README runtime commands stubbed or wrong (High) | **Resolved** | Each Phase-0 command labelled honestly: `compose=Works`, `validate=Partial (G09 only)`, `generate=Stub`, `demo=Stub`. (`README.md:139-144`) |
| 3 | Two filled-example references compete (High) | **Resolved** | Template points at `examples/delta-astra/expected-specs.md` as canonical (`docs/specs-template.md:17`); aspirational example carries hard ⚠ banner (`docs/specs-astra-filled-example.md:1-11`) |
| 4 | Duplicate `schema/` and `schemas/` dirs (Medium) | **Resolved** | `schema/` deleted; only `schemas/contract-v1.schema.json` remains |
| 5 | "181 tests" badge unverified (Medium) | **Partially resolved** | Badge now says 184; `pytest --collect-only` returns exactly 184. Total correct, sub-bullet labels (`README.md:175`) still off (claims 100+12+7+65; actual split is 94+12+10+3 e2e + 65 legacy) |
| 6 | SPECS-MD-v2-PLAN partially obsolete (Medium) | **Resolved** | Reconciliation note prepended with item-by-item shipped/deferred/partial table; doc marked "retained for historical context only" (`docs/plans/SPECS-MD-v2-PLAN.md:1-21`) |
| 7 | STATE.md stale (Low) | **Mostly resolved** | "Right now" block refreshed to Phase E shipped + "Active task: None — campaign closed". Stale CTO-meeting block (2026-04-29) below the refresh remains (`STATE.md:23`) |
| 8 | Node 20+ badge unbacked (Low) | **Resolved** | `"engines": { "node": ">=20" }` added to `ui/package.json` |

## New issues surfaced this cycle

| # | Issue | Severity | Evidence |
|---|---|---|---|
| N1 | Round-trip test fills `<namespace.name>` with `core.uuid_v4`, not in template's documented `core.*` catalogue | Low | `tests/unit/test_template_round_trips.py:56` vs `docs/specs-template.md:173` |
| N2 | Template doesn't document `schema_ref` legacy alias or `columns.<col>.shape` for `core.json` — both used by the canonical filled example | Low | Schema permits at `schemas/contract-v1.schema.json:76,283`; canonical example uses both; template surfaces neither |
| N3 | Round-trip test only exercises `eq` (1 of 11 documented predicate operators) and skips `null_policy.per_column.mechanism` | Low | Blind spots in the gate; future regressions in those areas slip through |
| N4 | Template's `extends` example value is `india.cities`, not present in any pack catalogue | Trivial | `docs/specs-template.md:108` — misleading placeholder |
| N5 | Stale CTO-meeting block in `STATE.md` below the refreshed "Right now" | Trivial | `STATE.md:23` |
| N6 | README test-breakdown sub-bullet labels don't match collection split | Trivial | `README.md:175`; total (184) is correct |

## Recommended next moves

1. **Document the schema-only fields a real engineer hits.** Add `schema_ref` (legacy string alias) and `columns.<col>.shape` (used by `core.json`) to the template's reference card. They are in active use in `examples/delta-astra/expected-specs.md`; omitting them is a documentation gap the next reader trips on. (Closes N2)
2. **Strengthen the round-trip gate.** Parametrize `<op>` across all 11 predicate operators and round-trip `null_policy.per_column.mechanism`. Both are cheap parametrize blocks; both close blind spots N1 and N3 in one PR.
3. **Cleanup pass.** Drop the stale CTO-meeting block from `STATE.md`; fix the test-breakdown sub-bullet labels in `README.md` to reflect the actual `pytest --collect-only` split. (Closes N5, N6)

## Single-line summary

The reconciliation is sound. The remaining work is doc-polish on three small items, none of which would block a fresh engineer from authoring a passing `specs.md` today.
