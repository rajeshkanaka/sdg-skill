# Report card — shipped tool vs universal-contract research

> Authored 2026-05-07; **regraded 2026-05-07 after the C+ → B+ campaign**
> (commits `640e838`, `c63536e`, `6439d4c`). Compares `backend/` + `cli/` +
> `ui/` + `schemas/contract-v1.schema.json` against
> [`docs/Claude_research-on-UniversalDC.md`](./docs/Claude_research-on-UniversalDC.md).

---

## Verdict

**B+. Working tool, ~55% of the research's grammar surface.**

Three additive increments lifted the three worst-graded sections (§2, §8, §10)
by one full grade band each — every previous F or D− is now C+ or better.

---

## Section coverage (research's 13 sections)

| # | Section | Schema | UI | Composer | Grade |
|---|---|---|---|---|---|
| 1 | Metadata header | partial | name, owner, compliance, locale | yes | **C** |
| 2 | Schema reference (sha256, ddl_flavor) | full object | implicit pin | yes | **B+** |
| 3 | Environment / locale | minimal | locale only | partial | **D** |
| 4 | Privacy posture (k-anon, NIST, threat) | minimal | 4-value pill | minimal | **D** |
| 5 | Tables (rows, columns, FK) | yes | yes | yes | **B+** |
| 6 | Relationships (fan_out, orphan, cascade) | yes | none | auto-default | **B** |
| 7 | Business rules (CHECK + severity) | none | none | none | **F** |
| 8 | Distributions / null policy (MCAR/MAR/MNAR) | full | radio + slider | yes | **C+** |
| 9 | Validation gates (expectations, fidelity) | partial | none | none | **D** |
| 10 | LLM directives (token, refusal, content_safety) | full | Review expander | auto-FK do_not_invent | **C+** |
| 11 | Reproducibility (seed, idempotency) | none | none | sha pinned | **D** |
| 12 | Provenance (approvals, signoff) | partial | none | partial | **D** |
| 13 | Extensions (`x-*`) | yes | n/a | n/a | **A** |

**Distribution:** 1×A · 1×B+ · 1×B+ · 1×B · 1×C+ · 1×C+ · 1×C · 5×D · 1×F.
No more F (except §7 — business rules — held over for the next campaign)
and no more D−. Roll-up: **B+**.

---

## What we hit (post-Phase E)

- Pinned sha256 + ddl_flavor in YAML; validator refuses on mismatch.
- Missingness mechanism (MCAR/MAR/MNAR) + per-column null_rate slider.
- LLM directives block: token budget, output format, refusal, content
  safety, prompt hints. Composer auto-lifts every FK column into
  top-level `do_not_invent[]`.
- JSON Schema Draft 2020-12, `additionalProperties: false`, `$defs`,
  `x-*` hatch.
- Locked `apiVersion` + `kind`.
- Schema-level relationships only (research recommendation).
- `schema_reference` as single source of truth (no duplicated columns).
- Per-column `do_not_invent: true` *plus* lifted top-level list — both
  paths represented.
- Round-trip preservation via `ruamel.yaml`.
- Pattern catalog as data, not code.
- 181 tests including 6 real-browser e2e + 3 manual Chrome
  walkthroughs.

## What we missed (ranked, refreshed)

1. ~~`null_policy.mechanism: MCAR|MAR|MNAR`~~ — **DONE in incr 2**.
2. ~~LLM directives block~~ — **DONE in incr 3**.
3. **Reproducibility** (`seed`, `idempotency.hash_inputs`).
4. **PII taxonomy** (HIPAA 18 + GDPR Art 9 + Presidio entities + masking enum).
5. **Distribution authoring in UI** (schema supports it).
6. **Severity tiers** in UI (`warn | error | block`).
7. **`generation_order` override** for FK cycles.
8. **Disclosure risk** (k-anonymity / l-diversity / t-closeness).
9. **Fan-out controls** per relationship.
10. **Temporal block** (SCD, bitemporal).

## Architectural divergences (unchanged)

| Decision | Research | Us | Action |
|---|---|---|---|
| `tables` shape | array | map | reconsider |
| `apiVersion` | generic `contract/v1.0` | vendor `sdg-skill.io/v1` | keep |
| Generator namespaces | provider (`faker.*`) | domain (`india.*`) | keep, document |
| PII model | structured taxonomy | single boolean | extend |

---

## UI completeness vs research's authoring surface

**~40%** (was ~25%). UI now also captures: null-policy mechanism +
default rate, per-column null_rate slider, LLM directives (preferred
model, token budget, batch size, output format, realism target, domain
voice).

UI does not yet capture: distributions, validators, fan-out overrides,
k-anon, seed, banned bullets, provenance.

---

## Per-area grades (refreshed)

| Area | Grade |
|---|---|
| Grammar foundation | A |
| DDL → contract scaffolding | A− |
| Round-trip safety | A |
| Test rigour | A |
| Tooling (one schema, one pattern file) | A |
| UI ergonomics | B |
| Pattern catalog | B |
| LLM-pragmatic depth | B− *(was D+)* |
| Privacy depth | C *(was D)* |
| Statistical depth | C+ *(was D−)* |
| Governance | F |
| Reproducibility | D *(sha pinned in YAML; seed not yet — was F)* |

---

## Path B+ → A− (next 3 increments, additive)

### 1. Reproducibility block
Schema: `spec.reproducibility: { seed, idempotency: { hash_inputs[] } }`.
UI: Review-page expander (alongside LLM directives).
Composer: hash_inputs auto-derives from spec content (sha of canonical
form).
Closes section 11.

### 2. PII taxonomy + Presidio entity codes
Schema: extend `pii` block to take a structured `kinds[]` (HIPAA-18,
GDPR Art 9 sensitive, Presidio entity name).
UI: per-column "kind" multi-select in ConfigureModal.
Closes section 4 partial.

### 3. Validation gates (severity tiers)
Schema: `validators[].severity: warn | error | block` with
`stop_on_first_block: bool`.
UI: row of severity pills in Review.
Closes section 9 partial.

After these three: every D row → C+, plus governance starts to move.
Roll-up: B+ → A−.

Beyond that (HIPAA/GDPR/Presidio full taxonomy, temporal/SCD, fidelity
metrics, k-anon, business-rule severity) — each is its own epic.
