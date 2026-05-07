# BUILD_LOG — sdg-skill authoring tool

> Narrative of what was built and when. Append-only. Phase milestones only,
> not per-commit chatter.

---

## Phase 0 — Setup (2026-05-07)

- New directory layout per briefing §5: `backend/`, `cli/`, `ui/`, `schemas/`,
  `patterns/`, `examples/delta-astra/`, `tests/{unit,integration,e2e}/`.
- Existing `sdg_skill/` Python module (Phase 0 skill-generator) left untouched.
  New authoring backend lives in `backend/sdg_skill_authoring/` to avoid name
  collision.
- Reused existing `schema/contract-v1.schema.json` (311 lines, comprehensive
  v1 grammar) by copying to briefing-spec'd path `schemas/contract-v1.schema.json`.
- Authored `patterns/column_patterns.yml` with 33 entries spanning identifiers,
  audit, booleans, PII (email/phone/names), addresses, money, status enums,
  URLs, India (PAN/Aadhaar/GSTIN/PIN), HIPAA (MRN/NPI), Firebase UID,
  geo coords.
- See `docs/DECISIONS.md` for rationale.
