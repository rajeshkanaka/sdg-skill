# Architecture Decision Records — sdg-skill

> Append-only. One decision per H2. Format: `## ADR-NNN: <title>` then
> Context / Decision / Consequences. Never edit a prior ADR; supersede it
> by writing a new one referring to the old by number.

---

## ADR-001: specs.md is a versioned skill artefact, not free-form prose

**Date:** 2026-04-28
**Status:** Superseded by ADR-004 for artifact naming; accepted for Phase-0 prompt structure

### Context
The CTO clarified that Phase 0 needed a structured prompt artifact any LLM
could consume to generate data. Phase 0 named that generated artifact
`specs.md`; ADR-004 supersedes that naming and reserves `specs.md` for the
authored YAML `DatasetContract`.

### Decision
The generated skill artifact has the structure pinned in `PLAN.md` §5: required YAML
frontmatter (`name`, `description`, `version`, `schema_hash`,
`prompt_template_version`, `allowed_providers`, `default_provider`,
`emitted_at_utc`, `emitted_by`) followed by required sections §0–§6.
Validator gate `G09 skill_well_formed` enforces the contract.

### Consequences
- Composer cannot deviate from the template structure.
- Any change to the template bumps `prompt_template_version`.
- Any LLM consuming the generated skill artifact can be tested against the contract.
- Generated skill artifacts become diff-able and auditable across runs.

---

## ADR-002: Vertex Gemini Flash 2.5 + temperature=0 is the Phase-0 default provider

**Date:** 2026-04-28
**Status:** Accepted

### Context
Phase 0 budget is 24 hours. We need one provider working end-to-end for
the CTO meeting at 2026-04-29 12:00 IST. The user's organisation has
Vertex AI configured with Gemini already.

### Decision
- Default provider: `vertex`.
- Default model: `gemini-2.5-flash` (configurable via `SDG_SKILL_VERTEX_MODEL`).
- Temperature: `0` (mandatory, not configurable in P0).
- Timeout: 30s per call.
- Retry: exponential backoff, max 3 attempts, jitter.

### Consequences
- Anthropic / OpenAI / Ollama clients deferred to Phase 1.
- Cross-provider eval matrix deferred to Phase 1.
- Cost metering uses Vertex's `usage_metadata`.
- The `provider` field in provenance is mandatory; defaults to `vertex`.

---

## ADR-003: Reflector deferred to Phase 1

**Date:** 2026-04-28
**Status:** Accepted

### Context
Industry-standard AI-first products self-correct via a reflector loop
that feeds validation failures back to the LLM. The 24-hour Phase-0
budget cannot accommodate a robust reflector implementation.

### Decision
Phase 0 ships single-shot generation. If validation fails, the run fails.
Phase 1 introduces `sdg_skill/reflector/refine.py` (T42 in TASKS.md),
bounded by `SDG_SKILL_MAX_REFLECT_ITERATIONS` (default 2).

### Consequences
- Phase 0 demo must be tuned (volumes + prompt) to land green on first try.
- The composer's §6 "constraint budget" instruction is the Phase-0
  substitute for a reflector — it biases the LLM toward constraint-aware
  emission via Self-Refine prompting.
- A Phase-0 failure mode is "rerun" (manual). A Phase-1 failure mode is
  "reflect" (automatic).

---

## ADR-004: specs.md is authored input; skills.md is generated output

**Date:** 2026-05-06
**Status:** Accepted

### Context

Phase 0 used `specs.md` to mean the generated prompt/skill artifact. That
overloaded the CTO pivot vocabulary: the authored YAML `DatasetContract`
needs its own stable name, and the generated LLM-facing prompt needs a
different stable name.

### Decision

`specs.md` is the authored YAML `DatasetContract` template/contract supplied
with `schema.sql`. `skills.md` is the generated, versioned, hash-bound
LLM-facing prompt/skill artifact composed from `schema.sql + specs.md +
domain packs`.

### Consequences

- Documentation must not use `specs.md` as the canonical name for the
  generated prompt artifact.
- Existing Phase-0 code paths and filenames that still write `specs.md` are
  legacy compatibility details until the planned output rename lands.
- Provenance distinguishes `spec_hash` (authored contract input) from
  `skills_hash` (rendered prompt output).

---

## ADR-NNN: <title>  (template — copy this block for new ADRs)

**Date:** YYYY-MM-DD
**Status:** Proposed | Accepted | Superseded by ADR-MMM

### Context

### Decision

### Consequences
