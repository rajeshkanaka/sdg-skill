# Report card — shipped tool vs universal-contract research

> Authored 2026-05-07. Compares `backend/` + `cli/` + `ui/` +
> `schemas/contract-v1.schema.json` against
> [`docs/Claude_research-on-UniversalDC.md`](./docs/Claude_research-on-UniversalDC.md).

---

## Verdict

**C+. Working tool, ~30% of the research's grammar surface.**

Bones are right. Depth is missing. Gaps are additive — no rewrite needed.

---

## Section coverage (research's 13 sections)

| # | Section | Schema | UI | Composer | Grade |
|---|---|---|---|---|---|
| 1 | Metadata header | partial | name, owner, compliance, locale | yes | **C** |
| 2 | Schema reference (sha256, ddl_flavor) | partial | implicit | partial | **C+** |
| 3 | Environment / locale | minimal | locale only | partial | **D** |
| 4 | Privacy posture (k-anon, NIST, threat) | minimal | 4-value pill | minimal | **D** |
| 5 | Tables (rows, columns, FK) | yes | yes | yes | **B+** |
| 6 | Relationships (fan_out, orphan, cascade) | yes | none | auto-default | **B** |
| 7 | Business rules (CHECK + severity) | none | none | none | **F** |
| 8 | Distributions / null policy (MCAR/MAR/MNAR) | partial | none | none | **D** |
| 9 | Validation gates (expectations, fidelity) | partial | none | none | **D** |
| 10 | LLM directives (token, refusal, content_safety) | none | none | none | **F** |
| 11 | Reproducibility (seed, idempotency) | none | none | none | **F** |
| 12 | Provenance (approvals, signoff) | partial | none | partial | **D** |
| 13 | Extensions (`x-*`) | yes | n/a | n/a | **A** |

**Distribution:** 1×A · 1×B+ · 1×B · 4×C · 5×D · 2×F.

---

## What we hit

- JSON Schema Draft 2020-12, `unevaluatedProperties: false`, `$defs`, `x-*` hatch.
- Locked `apiVersion` + `kind`.
- Schema-level relationships only (research recommendation).
- `schema_reference` as single source of truth (no duplicated columns).
- **Auto `do_not_invent: true` on every FK column** — research's most LLM-relevant primitive.
- Round-trip preservation via `ruamel.yaml`.
- Pattern catalog as data, not code.
- 130 tests including 5 real-browser e2e.

## What we missed (ranked)

1. **`null_policy.mechanism: MCAR|MAR|MNAR`** — research §C: "single most-overlooked control."
2. **LLM directives block** — research §C: "mandatory."
3. **Reproducibility** (`seed`, `idempotency.hash_inputs`).
4. **PII taxonomy** (HIPAA 18 + GDPR Art 9 + Presidio entities + masking enum).
5. **Distribution authoring in UI** (schema supports it).
6. **Severity tiers** in UI (`warn|error|block`).
7. **`generation_order` override** for FK cycles.
8. **Disclosure risk** (k-anonymity / l-diversity / t-closeness).
9. **Fan-out controls** per relationship.
10. **Temporal block** (SCD, bitemporal).

## Architectural divergences

| Decision | Research | Us | Action |
|---|---|---|---|
| `tables` shape | array | map | reconsider |
| `apiVersion` | generic `contract/v1.0` | vendor `sdg-skill.io/v1` | keep |
| Generator namespaces | provider (`faker.*`) | domain (`india.*`) | keep, document |
| PII model | structured taxonomy | single boolean | extend |

---

## UI completeness vs research's authoring surface

**~25%.** UI captures: name, owner, compliance pill, locale, per-table rows, per-column generator + PII flag.

UI does not capture: distributions, null policy, validators, fan-out overrides, LLM directives, k-anon, seed, banned bullets, provenance.

---

## Per-area grades

| Area | Grade |
|---|---|
| Grammar foundation | A |
| DDL → contract scaffolding | A− |
| Round-trip safety | A |
| Test rigour | A |
| Tooling (one schema, one pattern file) | A |
| UI ergonomics | B |
| Pattern catalog | B |
| LLM-pragmatic depth | D+ |
| Privacy depth | D |
| Statistical depth | D− |
| Governance | F |
| Reproducibility | F |

---

## Path C+ → B+ (3 increments, ~1 day each, additive)

### 1. Pin SHA + DDL flavor in YAML
Schema: `spec.schema_reference: { path, sha256, ddl_flavor }`.
Composer already has the data — emit it.
Validator: refuse build on SHA mismatch (research §A rule).
Closes section 2.

### 2. Null-policy mechanism + per-column null_rate
Schema: `spec.null_policy: { default_null_rate, mechanism: MCAR|MAR|MNAR, per_column[] }`.
UI: 3-radio on Tables page, per-column slider in Configure modal.
Closes the research's #1 gap.

### 3. LLM directives block
Schema: `spec.llm: { token_budget_per_row, batch_size, output_format, refusal_handling, content_safety, do_not_invent[], prompt_hints }`.
UI: Review-page expander.
Composer: lift FK `do_not_invent` flags to top-level list.
Closes section 10 (worst grade).

After these three: every D/F → C+ minimum. Roll-up: **C+ → B+**.

Beyond that (HIPAA/GDPR/Presidio, temporal/SCD, fidelity metrics, k-anon) — each is its own epic.
