# Delta Astra — v6 token-budget fix verification

**Date:** 2026-05-09. **Run id:** `20260509-135751Z-14c8c6e0`.
**Provider:** Vertex AI Gemini (`gemini-3-flash-preview`, `LOCATION=global`).
**Cost:** $0.234940. **Wall clock:** 341.6s (5.7 min).

This is the verification run for the v6 RCA at
`docs/plans/SPECS-MD-v6-RCA-MAX-TOKENS.md`. The user reported
`finish_reason=MAX_TOKENS` deterministically failing on `tblUserRoles`
even after the 1.5× retry. Three rounds of investigation traced it to
the per-cell UUID token estimate (9 → recalibrated to 35) plus the
SAFETY_MARGIN being insufficient (1.2 → 1.5) plus a missing FLOOR
(added at 32,768).

## Outcome

**All 16 tables emitted CSVs. Zero MAX_TOKENS warnings.** The exact
same command that failed before now completes:

```
uv run sdg-skill demo --schema schema.sql --provider vertex
```

| Table | Rows emitted | Output tokens | Was failing before? |
|---|---:|---:|---|
| tblFileFormatMaster | 10 | 1,711 | retry-recovery noise |
| tblUserRoles | 110 | 24,506 | **hard MAX_TOKENS failure** |
| (the other 14 tables) | 10 each | <3,500 each | clean |

## Gates

| Gate | Status | Reason |
|---|---|---|
| G01 row counts | fail | model emitted 10 rows where contract asked 80-120; **separate prompt-engineering issue, not the v6 token-budget bug** |
| G02 FK resolution | pass | 880 FKs resolved cleanly — `do_not_invent` markers honoured |
| G03 UNIQUE/PK | fail | tblUserRoles composite-unique violation; **separate quality issue** |
| G04 enum | pass | 5 enum columns satisfied |
| G05 xor_parent | skip | not declared |
| G06 file_url_domain | skip | not declared |
| G07 content quality | pass | no obvious filler |
| G08 null_policy | skip | not declared |
| G09 skill well-formed | pass | 7/7 headings |
| G10 safety | pass | no unsafe content |

The v6 RCA target (zero MAX_TOKENS) is achieved. G01 and G03 are
unrelated quality issues with their own follow-up paths.
