# SPECS-MD-v2 — Execution Tasks

> Cross-session task sheet for executing `docs/plans/SPECS-MD-v2-PLAN.md`.
> Target file: `docs/specs-template.md`.
> Status legend: `[ ]` TODO · `[~]` IN_PROGRESS · `[x]` DONE · `[!]` BLOCKED

## Edit 1 — Contract identity (id / version / status)
- [x] E1.1 — Add `id` / `version` / `status` lines to identity block in YAML template (template.md:34-36)
- [x] E1.2 — Add "Status values" reference-card table (template.md:256-262)

## Edit 2 — Schema reference with SHA
- [x] E2.1 — Replace `schema_ref:` line with rich `schema_reference:` block (template.md:55-58)
- [x] E2.2 — Add "DDL flavors" reference-card table (template.md:238-245)

## Edit 3 — Relationship integrity
- [x] E3.1 — Extend `relationships:` example with `cardinality` / `orphan_policy` / `on_delete` / `on_update` (template.md:119-122)
- [x] E3.2 — Add "Cardinality" reference-card table (template.md:203-210)
- [x] E3.3 — Add "Orphan policies" reference-card table (template.md:212-218)
- [x] E3.4 — Add "On-delete / on-update actions" reference-card table (template.md:220-227)

## Edit 4 — Severity on rules and validators
- [x] E4.1 — Add `severity:` to `cross_column_rules` example (template.md:110)
- [x] E4.2 — Add `severity:` to `validators` example (template.md:128)
- [x] E4.3 — Add "Severity values" reference-card table (template.md:176-182)

## Edit 5 — LLM directives block
- [x] E5.1 — Insert `llm:` block under `spec:` (template.md:130-140)
- [x] E5.2 — Delete legacy `banned:` block (replaced by `llm.prompt_hints.avoid_phrases`)
- [x] E5.3 — Add "LLM output formats" reference-card table (template.md:247-254)

## Edit 6 — Per-column `pii:` sub-block
- [x] E6.1 — Add `pii:` to column block in YAML template (template.md:104-106)
- [x] E6.2 — Add "PII kinds" reference-card table (template.md:272-282)
- [x] E6.3 — Add "PII policies" reference-card table (template.md:284-289)

## Housekeeping
- [x] H1 — Bump "Template revision" date at top of file (template.md:3 → 2026-05-07)
- [x] H2 — Bump closing revision line at bottom of file (template.md:311 → 2026-05-07)
- [x] H3 — Append closing sentence to "What this file is" paragraph (template.md:15)
- [x] H4 — Update "Where free text is allowed" table (template.md:303-305)

## Polish edits (iteration 2 — fresh-engineer feedback)
- [x] P1 — UUID mint guidance on `id:` line
- [x] P2 — Inline canonical pack names on `requires:`
- [x] P3 — Precedence note on dataset-wide `pii_policy:`
- [x] P4 — Precedence note on per-column `pii.policy:`
- [x] P5 — Honest comment on `relationships.mean:`
- [x] P6 — Worked-example pointer added to "What this file is"
- [x] P7 — Plan file updated with "Polish edits" section so future re-runs include them

## Polish edits (iteration 3 — second-pass feedback)
- [x] P8 — Full 64-hex SHA example (replaced `3f5b7e9a2c8d1e4f...` truncation with full string + "64 hex chars" hint)
- [x] P9 — `orphan_rate:` shown in YAML body when `orphan_policy=allow_n_percent`
- Skipped: composition `all:`/`any:` example (pre-existing simple-example pattern preserved); `weighted` `values`/`weights` pairing (pre-existing, out of v2 scope); `reference_data.kind: calendar` description (pre-existing, out of v2 scope)

## Verification
- [x] V1 — Spec-compliance verifier (cycle 1): ALL_PASS
- [x] V2 — Reader-experience verifier (cycle 1): AMBIGUOUS — 6 friction points; all addressed via P1–P6
- [x] V2b — Reader-experience verifier (cycle 2): all 6 original friction points RESOLVED; overall completeness CLEAR; 5 new minor points (2 actioned via P8/P9, 3 pre-existing skipped)
- [x] V3 — Bash structural check: 16 sub-headings (7 original + 9 new), both revision dates 2026-05-07, all 12 new keys present in YAML, legacy `banned:` and `schema_ref:` removed

## Iteration history
- Cycle 1 (2026-05-07): writes task sheet, applies 15 structural edits, runs V1 + V2 in parallel. V1 PASS; V2 found 6 friction points.
- Cycle 2 (2026-05-07): applies 6 polish edits (P1–P6), updates plan with Polish-edits section (P7), runs V2b + V3 in parallel. V2b: 6/6 original points RESOLVED; 5 minor new points found. V3: structurally clean.
- Cycle 3 (2026-05-07): applies 2 in-scope polish edits (P8 SHA, P9 orphan_rate); skips 3 pre-existing out-of-scope points. **Stop.** Stopping condition met: V1 PASS + V2b CLEAR completeness + V3 structurally clean.
