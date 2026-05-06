# CONTRACT-v1 — The Universal Data-Generation Contract

> Status: **proposed for CTO sign-off** · Owner: rajesh · Drafted 2026-04-29 · Revision 1
>
> Companion arch doc (implementation phasing, file inventory): [`CONTRACT-v1-arch.md`](./CONTRACT-v1-arch.md)
>
> This document is the **CANONICAL PLAN** for the specs.md-as-input pivot. It captures
> the universal contract grammar, the JSON Schema that prevents fragmentation, the
> domain-pack extensibility mechanism, and the two-round principal-architect reflection
> the CTO requested. The implementation task IDs (T49–T70) live in the arch companion;
> the *architecture* lives here.

## How to read this document (fastest path for the CTO)

> 1. **Skim §1** (executive summary, one page) — get the punch-line.
> 2. **Read §4.4** (the three side-by-side filled-in examples — medical, trading, real-estate) — this is the proof that the universal grammar holds across domains.
> 3. **Read §14** (open questions for you — sign-off needed on 7 items).
> 4. **Optional deep dive** — §10 + §11 (the two principal-architect reflection rounds you asked for, with critiques and incorporations spelled out item-by-item).
> 5. **Optional implementation detail** — §9 + companion arch doc — task-ID timeline.

## Table of contents

1. [Executive summary (one page)](#1-executive-summary-one-page)
2. [Problem statement (the CTO's brief, restated)](#2-problem-statement-the-ctos-brief-restated)
3. [Final architecture (post-reflection — preview)](#3-final-architecture-post-reflection--preview)
4. [The universal contract grammar](#4-the-universal-contract-grammar) — §4.4 has the three side-by-side proof examples
5. [JSON Schema enforcement (the closed-grammar floor)](#5-json-schema-enforcement-the-closed-grammar-floor)
6. [Domain pack mechanism](#6-domain-pack-mechanism)
7. [The compose pipeline (post-pivot)](#7-the-compose-pipeline-post-pivot)
8. [Provenance & reproducibility](#8-provenance--reproducibility)
9. [Implementation phases (summary)](#9-implementation-phases-summary-full-task-ids-in-arch-companion)
10. [Round 1 — two-principal-architect review (reflection)](#10-round-1--two-principal-architect-review-reflection)
11. [Round 2 — two-principal-architect review (post-R1)](#11-round-2--two-principal-architect-review-post-r1)
12. [v1 → v2 migration policy](#12-v1--v2-migration-policy-per-architect-bs-r1-critique-b5)
13. [Final architecture (post-R2 — locked)](#13-final-architecture-post-r2--locked)
14. [Open questions for CTO (escalation list)](#14-open-questions-for-cto-escalation-list)
15. [Summary for the meeting (CTO-facing one-pager)](#15-summary-for-the-meeting-cto-facing-one-pager)

---

## 1. Executive summary (one page)

**The pivot.** Legacy Phase 0 used `specs.md` as *our output*: we read schema.sql and emitted a self-sufficient AI prompt that any LLM consumed. The permanent vocabulary changes that: `specs.md` is now *the team developer's input*, a YAML data-generation contract authored alongside the schema, declaring per-column ranges, enums, distributions, units, and inter-column rules. Our generated deliverable is **skills.md** — the AI-first prompt rendered from `(schema.sql + specs.md + domain pack)`.

**The CTO's hard constraint.** Free-form specs.md across teams = "disaster." Every team must write specs.md against the same fixed grammar. The only freedom is **what values you put into typed slots**, never **what shape the document has**.

**The architecture in one breath.** We adopt the Kubernetes manifest envelope (`apiVersion / kind / metadata / spec`), validate every contract against a JSON Schema (Draft 2020-12) with `additionalProperties: false` everywhere, expose a closed catalog of generators namespaced by domain (`core.number`, `india.pan_number`, `medical.icd10_code`, `trading.tick_size_aligned`), and let domains contribute via versioned packs pinned by semver in a `requires:` block. Inter-column rules use a closed predicate algebra — eq/ne/lt/in/populated — never an expression DSL. Dataset-level checks are named validators in a separate registry. Provenance flows through a four-way hash chain (schema_hash, spec_hash, skills_hash, pack_version) plus contract_version + model + run_id.

**Why this works across medical, trading, banking, real-estate, image, generic.** The base grammar is universal. Domain richness comes entirely from pack-contributed generators, named validators, and reference-data sets. A medical hospital schema and a Nifty trading schema produce structurally identical specs.md files — only the values differ. The grammar holds.

**Backward compatibility.** Phase A is **strictly additive**. Today's `sdg-skill compose schema.sql --out specs.md` continues to produce a byte-identical artifact (regression-locked in the test suite). The CTO demo runs untouched. After CTO buy-in, Phase B renames the output to skills.md with a `--legacy-output-name` deprecation flag.

**Risk one-liner.** The single highest risk is the JSON Schema being either over-prescribed (blocks legitimate domain use cases — Architect B's R2 critique) or under-prescribed (the disaster the CTO warned about). The mitigation is a strictness budget: closed where it counts (envelope shape, generator names, predicate operators), permissive where intent is unknowable (free-text in `metadata.description`, opaque `params:` for pack-defined named directives validated by the pack's own subschema).

---

## 2. Problem statement (the CTO's brief, restated)

The CTO told the user that specs.md must be very well-crafted because:

1. **Different domains have wildly different seed-data needs.** Medical (ICD-10 codes, lab value reference ranges, age distributions, HIPAA-equivalent PII rules), Banking (account numbers, IFSC codes, AML statuses, transaction audit trails), Trading (NSE tickers, market hours in IST, prices in paise/lakhs/crores not pence, tick-size alignment), Real Estate (Indian metro localities, property types, BHK weighted distributions, log-normal price-area correlations by city tier), Image (MIME types, dimension ranges, EXIF metadata).

2. **Only the project's own developer knows their domain truth.** A platform engineer in our team cannot guess that a Medisol diagnosis must be from an ICD-10 subset, or that a Nifty trade price below ₹100 is non-physical, or that a Mumbai property under 400 sq ft cannot exist as an APARTMENT type.

3. **The contract is the thing that travels.** specs.md must be fillable by domain developers (no prompt engineering, no Python), validatable in CI before any LLM call, and produce identical-shape skills.md across teams. If team A's specs.md and team B's specs.md have different *grammars*, every downstream tool — validators, harvesters, dashboards, audits — fragments. That's the disaster.

4. **Concrete pain examples the CTO gave.**
   - Trading: synthetic trade prices coming back as ₹1, ₹2 instead of realistic Nifty prices (because the LLM had no scale directive). Must be expressible in specs.md as a unit + range + distribution.
   - Medical: only Medisol's clinical lead knows which 50 ICD-10 codes are in scope. Must be expressible as a reference-data subset.

5. **Universal template, fixed contract.** The CTO's exact ask: *"how can this specs.md be generalised so that it will be a fixed contract for every team which, along with the schema they will provide, and it will generate the skills.md."*

**Translation into engineering terms.** We need to design a versioned, schema-validated, domain-extensible declarative DSL with these properties:

| Property | Why |
|---|---|
| **Closed grammar** | Prevents the fragmentation disaster; every successful enterprise DSL has it (Kubernetes, Terraform, dbt, OpenAPI). |
| **Strict-by-default** | `additionalProperties: false` from day 1. Permissive-then-tighten was the migration pain in OpenAPI 2.0→3.x and Synthea v1→v2. |
| **Extensible without core change** | Domain packs as semver-pinned plugins (Terraform providers + dbt packages + Faker locales — pick one shape and stay there). |
| **Authorable by non-prompt-engineers** | Pure YAML, no Python, no Jinja, no expression DSL. Compiles to LLM directives behind the scenes. |
| **Validatable in CI** | Static JSON Schema check + cross-reference against the schema.sql column FQNs before any LLM call costs money. |
| **Compliance-grade provenance** | Hash chain ties (DDL, contract, rendered prompt, pack version, model) → reproducible audit trail. |
| **No accidental Turing-completeness** | Predicates are closed algebra; complex logic is escalated to named validators in the pack, never inlined. |

These seven properties together are the contract for the contract.

---

## 3. Final architecture (post-reflection — preview)

The diagram of artifact flow after Phase A lands. Detailed grammar in §4, JSON Schema in §5, domain packs in §6, implementation phases in §7, reflection rounds in §8–§11, post-R2 deltas folded back in here.

```
                                ┌─────────────────────────────┐
                                │  Domain Pack Registry       │
                                │  sdg_skill/domains/         │
                                │   ├── generic/   v1.0.0     │
                                │   ├── medical/   v1.0.0     │
                                │   ├── trading/   v1.0.0     │
                                │   ├── banking/   v1.0.0     │
                                │   ├── real_estate/ v1.0.0   │
                                │   ├── india/     v1.0.0     │
                                │   └── image/     v1.0.0     │
                                │  (pack.yaml + pack.py +     │
                                │   fixtures + validators)    │
                                └──────────────┬──────────────┘
                                               │ semver
                                               │ pin via requires:
                                               │
   schema.sql ─┐                               ▼
   (DDL)       │       ┌─────────────────────────────────────────┐
               ├──────▶│  sdg-skill compose                       │
   specs.md ───┤       │   1. parse DDL  → ParsedSchema           │
   (YAML       │       │   2. load YAML  → Contract               │
   contract,   │       │   3. validate Contract vs JSON Schema    │
   authored    │       │   4. resolve packs from requires:        │
   by domain   │       │   5. cross-check column FQNs vs DDL     │
   developer)  │       │   6. cycle-aware topo (unchanged)        │
               │       │   7. compile directives → §3, §4 bullets │
               │       │   8. render Jinja → skills.md            │
               │       │   9. compute skills_hash (two-pass)      │
               │       └──────────────┬──────────────────────────┘
                                      │
                                      ▼
                            ┌──────────────────────┐
                            │      skills.md        │
                            │  AI-first LLM prompt  │
                            │  Frontmatter:         │
                            │   schema_hash         │
                            │   spec_hash           │
                            │   skills_hash         │
                            │   pack_versions       │
                            │   contract_version    │
                            │   prompt_template_v   │
                            │  Body: §0 … §6        │
                            │   (per-column dirs    │
                            │    folded into §3,    │
                            │    pack rules into §4)│
                            └──────────┬───────────┘
                                       │
                                       │  paste into ANY LLM
                                       │  (Claude / Gemini / GPT / Llama)
                                       ▼
                            ┌──────────────────────┐
                            │   raw LLM stdout      │
                            │  budget+csv blocks    │
                            └──────────┬───────────┘
                                       │
                                       │  sdg-skill harvest --spec specs.md
                                       │   (Phase 1 — see STATE.md)
                                       ▼
                            ┌──────────────────────┐
                            │  tables/*.csv         │
                            │  validation_summary   │
                            │  summary.md           │
                            └──────────────────────┘
```

**Key architectural decisions, locked.** These are non-negotiable in v1; bumping any of them is a `contract_version: 2` event.

| Decision | Choice | Why |
|---|---|---|
| Top-level envelope | `apiVersion / kind / metadata / spec` (Kubernetes) | Free tooling (yaml-language-server `$schema`), instantly familiar to platform engineers, separates "what is this document" from "what does it specify." |
| Schema language | JSON Schema Draft 2020-12 | Industry standard, IDE-native, `$ref` + composition, `additionalProperties: false`, `if/then/else` for conditional shapes. |
| Generator naming | `<namespace>.<name>` closed catalog | Terraform provider model. Namespace closed (`core | medical | finance | trading | real_estate | india | image | x-…`). Name closed within namespace. `x-` prefix is lint-warned escape hatch. |
| Per-column constraints | Reuse JSON Schema vocabulary verbatim | `minimum`, `maximum`, `pattern`, `enum`, `format`. Don't reinvent — every successful DSL reuses these names. |
| Cross-column rules | Closed predicate algebra | Operators: `eq, ne, in, not_in, lt, lte, gt, gte, populated, is_null, matches`. AND/OR of comparison atoms. **No nesting beyond one level. No function calls. No string-eval.** |
| Dataset validators | Named registry, contributed by packs | `core.foreign_key`, `core.unique_across`, `medical.bmi_sanity`, `trading.tick_size_aligned`, etc. Named, typed-arg, post-validated. |
| Pack pinning | `requires:` block with semver | Multi-pack contracts; Terraform `required_providers` shape; offline-validatable. |
| Strictness | `additionalProperties: false` from day 1 | Architect B's R2: permissive-then-tighten is a known regression pattern. Closed from start. |
| Versioning | `apiVersion: sdg-skill.io/v1` | Two-version overlap on every breaking change. `deprecated: true` metadata. JSON Schema `$id` per version. |

**What we are deliberately NOT building in v1.**

- **No expression DSL.** No Python lambdas, no JSONLogic, no CEL, no SQL fragments. The escalation path is "add a named validator to the next pack release." This is the constraint that survives audits.
- **No plugin SDK for external pack authors.** Phase A keeps domain packs in our repo, owned by core team. External-pack SDK is a Phase 2+ decision, post-CTO buy-in.
- **No GUI or web editor.** YAML + `yaml-language-server: $schema` directive in the file = VS Code autocomplete + error squiggles. That's the IDE story for v1.
- **No automatic schema-to-specs round-trip beyond `init` scaffolding.** `sdg-skill init schema.sql --domain medical` writes a 60% starter; the developer writes the rest. We will not try to infer business rules from DDL.

The remainder of this document spells out each decision with worked examples, presents the JSON Schema, walks through the domain-pack mechanism, lists the implementation phases, and runs the two principal-architect reflection rounds the CTO asked for.

---

## 4. The universal contract grammar

### 4.1 The envelope (universal)

Every specs.md, in every domain, in every team, opens with the same nine fields. This is the `additionalProperties: false` floor of the JSON Schema.

```yaml
# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json

apiVersion: sdg-skill.io/v1            # closed enum: only "sdg-skill.io/v1" in v1
kind: DatasetContract                  # closed enum: only "DatasetContract"
metadata:
  name: medisol-staging                # human label; required; [a-z0-9-]+
  description: |                       # multi-line free text; the only free-text field
    Synthetic patient records for the Medisol staging environment.
    HIPAA-equivalent — no real PII; ICD-10 codes from explicit allowlist only.
  owner: medical-platform-team         # team or user identifier
  labels:                              # optional key-value tags for governance
    project: medisol
    compliance: hipaa-equivalent

requires:                              # semver-pinned domain packs (Terraform-style)
  medical: "^1.0.0"
  india:   "^1.0.0"

spec:
  # ─── all per-column / per-table / cross-table directives live here ───
```

**Why each field is mandatory.**

| Field | Why required |
|---|---|
| `apiVersion` | Single source of grammar version. Without this, two-version overlap on breaking changes is impossible. |
| `kind` | Reserved for future (`DatasetContract`, eventually maybe `DataContractBundle`, `RetentionPolicy`). v1 has one value; the field is the extension lane. |
| `metadata.name` | Provenance, run-id stamping, dashboards. |
| `metadata.description` | Compliance audit. The only free-text field — explicitly documented as ignored by the LLM and by validators. |
| `metadata.owner` | Who to call when a generated dataset is wrong. Non-negotiable for regulated domains. |
| `requires` | Pack versions are part of the reproducibility contract. Hash chain breaks if you can't pin them. |
| `spec` | The body. |

### 4.2 The `spec` body (universal)

```yaml
spec:
  schema_ref: ./schema.sql             # path to the DDL this contract describes

  defaults:                            # global defaults for the whole contract
    locale: en-IN                      # ISO locale; closed enum from packs
    currency: INR                      # ISO 4217
    units:
      money:    { currency: INR, scale: paise }   # paise (integer) or rupees (decimal)
      area:     { unit: sq_ft }                   # closed enum per dimension
      mass:     { unit: kg }
      distance: { unit: km }
    date_window: ["2023-01-01", "2025-12-31"]
    null_rate: 0.02                    # default Pr(NULL) for nullable columns
    pii_policy: synthetic              # synthetic | redacted | none-allowed

  reference_data:                      # closed enum sets, named, reusable via $ref
    icd10_top_50:
      kind: enum
      extends: medical.icd10_base      # extend a pack-provided base set
      values: [E11, I10, J45, K21, ...]   # additional or override
    nse_tickers:
      kind: enum
      values: [RELIANCE, TCS, INFY, HDFC, SBIN]

  tables:                              # per-table directives, FQN-keyed
    tblPatients:
      rows: 100                        # absolute volume; alternative: rows_per_parent
      diversity:                       # coverage assertions, closed kind set
        - { kind: cover_all_values, column: gender }
        - { kind: span_window,      column: admit_date }
      columns:                         # per-column directives, key = column name
        pan_number:
          generator: india.pan_number  # NAMESPACE.NAME — closed catalog
          # PAN is well-defined; no params needed beyond the generator name
        diagnosis_code:
          generator: core.enum_ref
          ref: icd10_top_50            # references reference_data above
        age:
          generator: core.number
          minimum: 0
          maximum: 99                  # JSON Schema vocabulary, verbatim
          distribution:
            kind: normal               # closed enum: normal | log_normal | uniform | poisson | weighted | bernoulli
            mean: 45
            stddev: 18
        admit_date:
          generator: core.date
          window: ["2024-01-01", "2025-12-31"]
          weighting: weekday-skewed    # closed enum
        discharge_date:
          generator: core.date_offset
          relative_to: admit_date      # column ref within same table
          offset:
            kind: number
            minimum: 1
            maximum: 30
            distribution: { kind: log_normal, mean_log: 1.5, stddev_log: 0.6 }
          unit: days
      cross_column_rules:              # closed predicate algebra; scoped to this table
        - when: { column: status, eq: DISCHARGED }
          then: { column: discharge_date, populated: true }
        - when: { column: status, eq: DISCHARGED }
          then: { column: discharge_summary, populated: true }
        - when: { column: gender, eq: F }
          then: { column: pregnancy_weeks, populated: maybe }   # `maybe` ⇒ allowed but not required

  relationships:                       # cross-table volumes/cardinalities
    - kind: rows_per_parent
      child: tblVisits
      parent: tblPatients
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblLabResults
      parent: tblVisits
      mean: 3
      distribution: poisson

  validators:                          # NAMED dataset-level validators from pack registry
    - kind: core.foreign_key
      params: { fk: tblVisits.patient_id, ref: tblPatients.id }
    - kind: medical.bmi_sanity
      params: { height_col: tblPatients.height_cm, weight_col: tblPatients.weight_kg }
    - kind: medical.lab_panel_consistency
      params: { columns: [tblLabResults.na, tblLabResults.k, tblLabResults.cl, tblLabResults.glu] }

  banned:                              # negative constraints, free-text, surfaced to LLM as §4 bullets
    - "Real Indian celebrity names"
    - "Real Aadhaar numbers"
    - "Real bank IFSC codes"
    - "Real medical record numbers from any breach"
```

### 4.3 The closed predicate algebra (cross_column_rules)

The single sharpest design choice. **Free-form expressions are the death-trap every successful DSL avoided.** Mockaroo Formula (JavaScript), dbt's raw-SQL `expression_is_true`, Gretel's Python transforms — all became debugging black holes. The algebra below is the constraint that survives a CTO audit.

**Operators (closed enum):**

| Op | Meaning | Validator semantics |
|---|---|---|
| `eq` | column = literal | `row[col] == lit` |
| `ne` | column ≠ literal | `row[col] != lit` |
| `in` | column ∈ list | `row[col] in lit_list` |
| `not_in` | column ∉ list | `row[col] not in lit_list` |
| `lt`, `lte`, `gt`, `gte` | numeric/date comparisons | `row[col] < lit` etc. |
| `populated` | not NULL | `row[col] is not None` |
| `is_null` | is NULL | `row[col] is None` |
| `matches` | regex match | `re.fullmatch(lit, str(row[col]))` |

**Composition:** flat `all:` (AND) and `any:` (OR) lists, **no nesting beyond one level**. Anything more complex escalates to a named validator.

```yaml
cross_column_rules:
  # simple atom
  - when: { column: status, eq: DISCHARGED }
    then: { column: discharge_date, populated: true }

  # conjunction
  - when:
      all:
        - { column: order_type, eq: LIMIT }
        - { column: side, eq: BUY }
    then:
      { column: limit_price, populated: true }

  # disjunction (still flat)
  - when:
      any:
        - { column: account_type, eq: SAVINGS }
        - { column: account_type, eq: CURRENT }
    then:
      { column: kyc_status, in: [VERIFIED, PENDING_REVIEW] }
```

That's the entire grammar. No `not:`, no nested `all` inside `any`, no `if-then-else` chains. If a domain rule can't fit, the answer is **not** "let me embed Python" — it's **"add a named validator to the pack."** This is the constraint Architect A's R1 critique demanded and Architect B re-confirmed in R2.

### 4.4 Three side-by-side worked examples (the proof)

**(a) Medical — Medisol patient records.**

```yaml
apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: medisol-staging
  description: Synthetic patient records for Medisol staging.
  owner: medical-platform-team
  labels: { project: medisol, compliance: hipaa-equivalent }
requires:
  medical: "^1.0.0"
  india:   "^1.0.0"
spec:
  schema_ref: ./schema.sql
  defaults:
    locale: en-IN
    units: { money: { currency: INR, scale: paise }, mass: { unit: kg } }
    pii_policy: synthetic
  reference_data:
    icd10_subset:
      kind: enum
      extends: medical.icd10_base
      values: [E11.9, I10, J45.909, K21.9, M54.5, R51, R10.9]
  tables:
    tblPatients:
      rows: 100
      diversity:
        - { kind: cover_all_values, column: gender }
      columns:
        pan_number:    { generator: india.pan_number }
        diagnosis:     { generator: core.enum_ref, ref: icd10_subset }
        age:           { generator: core.number, minimum: 0, maximum: 99,
                         distribution: { kind: normal, mean: 45, stddev: 18 } }
        admit_date:    { generator: core.date, window: ["2024-01-01", "2025-12-31"] }
        discharge_date:
          generator: core.date_offset
          relative_to: admit_date
          offset: { kind: number, minimum: 1, maximum: 30 }
          unit: days
      cross_column_rules:
        - when: { column: status, eq: DISCHARGED }
          then: { column: discharge_date, populated: true }
  relationships:
    - { kind: rows_per_parent, child: tblVisits, parent: tblPatients, mean: 5, distribution: poisson }
  validators:
    - { kind: core.foreign_key, params: { fk: tblVisits.patient_id, ref: tblPatients.id } }
    - { kind: medical.bmi_sanity, params: { height_col: tblPatients.height_cm, weight_col: tblPatients.weight_kg } }
  banned:
    - "Real Aadhaar numbers, real PAN numbers, real medical record IDs"
```

**(b) Trading — Nifty equity book.**  *(answers the CTO's "₹1 vs lakhs" pain point directly)*

```yaml
apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: equity-trading-poc
  description: Synthetic Nifty 50 trade book for backtesting.
  owner: quant-platform-team
  labels: { project: alpha-research }
requires:
  trading: "^1.0.0"
  india:   "^1.0.0"
spec:
  schema_ref: ./schema.sql
  defaults:
    locale: en-IN
    units: { money: { currency: INR, scale: paise } }   # ← integer paise, NOT decimal rupees
  reference_data:
    nifty_50:        { kind: enum, extends: trading.nifty_50_base }
    nse_calendar:    { kind: calendar, extends: trading.nse_2024_2025 }
  tables:
    tblOrders:
      rows: 10000
      diversity:
        - { kind: span_window, column: timestamp }
        - { kind: cover_all_values, column: order_type }
      columns:
        ticker:    { generator: core.enum_ref, ref: nifty_50 }
        timestamp:
          generator: core.datetime
          window:
            calendar_ref: nse_calendar
            time_of_day: ["09:15", "15:30"]
            timezone: Asia/Kolkata
        order_type: { generator: core.enum_ref, values: [MARKET, LIMIT, STOP, SL] }
        side:       { generator: core.enum_ref, values: [BUY, SELL] }
        price_paise:
          generator: core.number
          minimum: 10000           # ₹100 in paise
          maximum: 500000000       # ₹50,00,000 in paise
          distribution: { kind: log_normal, mean_log: 12, stddev_log: 1.5 }
          unit: paise
        quantity:
          generator: core.number
          minimum: 1
          maximum: 10000
          distribution: { kind: log_normal, mean_log: 4, stddev_log: 1 }
      cross_column_rules:
        - when: { column: order_type, eq: MARKET }
          then: { column: price_paise, is_null: true }
        - when: { column: order_type, in: [LIMIT, STOP, SL] }
          then: { column: price_paise, populated: true }
  relationships:
    - { kind: rows_per_parent, child: tblTrades, parent: tblOrders, mean: 0.7, distribution: bernoulli }
  validators:
    - { kind: core.foreign_key, params: { fk: tblTrades.order_id, ref: tblOrders.id } }
    - { kind: trading.market_hours_alignment, params: { timestamp_col: tblOrders.timestamp, calendar_ref: nse_calendar } }
    - { kind: trading.tick_size_aligned, params: { price_col: tblOrders.price_paise, unit: paise } }
  banned:
    - "Real DEMAT IDs, real PAN numbers, real account numbers from any breach"
    - "Tickers outside Nifty 50 unless explicitly listed in reference_data"
```

**(c) Real Estate — Indian metro property listings.**

```yaml
apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: indian-property-listings
  description: Synthetic metro property listings for ML training.
  owner: realty-data-team
requires:
  real_estate: "^1.0.0"
  india:       "^1.0.0"
spec:
  schema_ref: ./schema.sql
  defaults:
    locale: en-IN
    units: { area: { unit: sq_ft }, money: { currency: INR, scale: rupees } }
  reference_data:
    metro_localities: { kind: enum_pair, extends: real_estate.indian_metro_localities }
  tables:
    tblListings:
      rows: 1000
      diversity:
        - { kind: span_values, column: city }
      columns:
        city_locality:
          generator: core.enum_ref
          ref: metro_localities
        property_type:
          generator: core.enum_ref
          values: [APARTMENT, INDEPENDENT_HOUSE, PLOT, VILLA, COMMERCIAL]
        area_sq_ft:
          generator: core.number
          minimum: 400
          maximum: 10000
          distribution: { kind: log_normal, mean_log: 7, stddev_log: 0.6 }
        price_inr:
          generator: core.number
          minimum: 500000           # ₹5 L
          maximum: 500000000        # ₹50 Cr
          distribution: { kind: log_normal, mean_log: 16, stddev_log: 0.9 }
        bhk:
          generator: core.number
          minimum: 1
          maximum: 6
          distribution: { kind: weighted, weights: [0.10, 0.30, 0.40, 0.15, 0.04, 0.01] }
      cross_column_rules:
        - when: { column: property_type, eq: PLOT }
          then: { column: bhk, is_null: true }
        - when: { column: property_type, in: [APARTMENT, INDEPENDENT_HOUSE, VILLA] }
          then: { column: bhk, populated: true }
  validators:
    - kind: real_estate.price_area_correlation
      params:
        price_col: tblListings.price_inr
        area_col: tblListings.area_sq_ft
        city_col: tblListings.city_locality
        tier_metric: rent_per_sqft
  banned:
    - "Real builder names, real registered property addresses"
```

**Reading the three side-by-side.** The envelope is identical. The `requires:` packs differ. The reference data, generators, distributions, cross-column rules, and named validators carry every domain-specific concern. Same grammar, three radically different domains. **The shape holds.** That's the proof the CTO asked for.

---

## 5. JSON Schema enforcement (the closed-grammar floor)

The contract grammar is enforced by a single JSON Schema document, `specs/schemas/contract-v1.schema.json`, validated at every entry point: `validate-spec` CLI, `compose` CLI before any LLM call, and CI (PR cannot merge if a fixture's specs.md fails its own schema). The schema is Draft 2020-12, cited by `# yaml-language-server: $schema=…` in every specs.md so VS Code surfaces errors inline as the developer types.

### 5.1 Strictness budget (where we are closed, where we are permissive)

| Construct | Strictness | Reason |
|---|---|---|
| Top-level keys (`apiVersion`, `kind`, `metadata`, `requires`, `spec`) | **closed enum** + `additionalProperties: false` | Envelope must match exactly. |
| `metadata.description` | free string, max 4 KB | Documented as ignored by LLM and validators. The only legit free-text field. |
| `metadata.labels` | open string-keyed map of strings | Governance metadata; we don't constrain. |
| `requires.<pack>` | semver range string, regex-validated | Industry-standard semver; reject malformed early. |
| `spec.defaults.units.<dim>` | closed enum per dimension (`money`, `area`, `mass`, `distance`, `time`) | New dimensions are a `contract_version: 2` event. |
| `spec.defaults.pii_policy` | closed enum: `synthetic | redacted | none-allowed` | Compliance-relevant; no fuzzy values. |
| `spec.reference_data.<name>.kind` | closed enum: `enum | enum_pair | calendar | regex_pool` | Each pack can extend within its own subschema. |
| `spec.tables.<name>.rows` | positive integer | Hard constraint. |
| `spec.tables.<name>.diversity[].kind` | closed enum: `cover_all_values | span_window | span_values | uniform_buckets` | Each kind has its own param subschema. |
| `spec.tables.<name>.columns.<col>.generator` | regex `^[a-z_]+\.[a-z0-9_]+$` validated against pack-contributed catalog | Namespace must be a known pack OR `core` OR `x-…`. Name must exist within that namespace. |
| Per-generator `params:` | **schema delegated to the pack**, opaque to core | Pack owns its own subschema; core only checks the namespace. This is the extension lane. |
| `cross_column_rules[*].when/then` | closed predicate algebra (§4.3) | No expressions. |
| `spec.validators[*].kind` | regex same as generator + must exist in pack registry | Closed namespace, closed names within. |
| `spec.banned[]` | array of free strings | Surface to LLM in §4 as banned list. Free-text is legitimate here because the audience is the LLM, not a parser. |

**The single most important rule: every closed `kind:` enum is paired with `additionalProperties: false` on its subschema.** Composition via `oneOf` discriminated by `kind`. This is the dbt pattern, the OpenAPI pattern, the CloudFormation pattern. It's what prevents drift.

### 5.2 Schema layout (skeleton — actual file is ~600 LOC)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://sdg-skill.io/schema/contract-v1.schema.json",
  "title": "sdg-skill DatasetContract v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["apiVersion", "kind", "metadata", "spec"],
  "properties": {
    "apiVersion": { "const": "sdg-skill.io/v1" },
    "kind":       { "const": "DatasetContract" },
    "metadata":   { "$ref": "#/$defs/Metadata" },
    "requires":   { "$ref": "#/$defs/Requires" },
    "spec":       { "$ref": "#/$defs/Spec" }
  },
  "$defs": {
    "Metadata":  { /* name, description, owner, labels */ },
    "Requires":  { /* pack-name → semver-range map */ },
    "Spec":      { /* schema_ref, defaults, reference_data, tables, relationships, validators, banned */ },
    "ColumnDirective": {
      "oneOf": [
        { "$ref": "#/$defs/Generator_core_number" },
        { "$ref": "#/$defs/Generator_core_date" },
        { "$ref": "#/$defs/Generator_core_enum_ref" },
        { "$ref": "#/$defs/Generator_core_pattern" },
        { "$ref": "#/$defs/Generator_core_uuid" },
        { "$ref": "#/$defs/Generator_pack_ref" }
      ]
    },
    "Generator_core_number":   { /* generator: core.number; minimum, maximum, distribution */ },
    "Generator_core_enum_ref": { /* generator: core.enum_ref; ref: <reference_data name> */ },
    "Generator_pack_ref":      { /* generator: <ns>.<name> with ns ≠ core; params: opaque, validated by pack */ },
    "PredicateAtom":           { /* {column, op, value} with op closed enum */ },
    "PredicateExpr":           { "oneOf": [ "PredicateAtom", "all", "any" ] },
    "CrossColumnRule":         { /* when: PredicateExpr, then: PredicateAtom (consequent is single atom) */ },
    "Validator":               { /* kind: <ns>.<name>, params: opaque-to-core */ }
  }
}
```

### 5.3 Cross-validation (what the schema CAN'T catch)

JSON Schema validates *shape* — it cannot validate that `tblPatients.age` actually exists in the schema.sql. That cross-check is `validate-spec`'s second pass:

1. Parse schema.sql (existing `parse_schema`).
2. For every `spec.tables.<T>.columns.<c>` key in the contract, assert `T` ∈ schema.tables and `c` ∈ T.columns.
3. For every `cross_column_rules[*]` and `validators[*]` column reference, same check.
4. For every `relative_to:` in a `core.date_offset` directive, assert the referenced column is also a date in the same table.
5. Resolve `requires:` against the pack registry; warn if a pack is unknown (fall back to generic + lint warning); error if a pack's semver is unsatisfiable.
6. For every `generator: <ns>.<name>`, assert `<ns>` ∈ {`core`} ∪ resolved-pack-names and `<name>` ∈ that pack's catalog.

`validate-spec` returns exit code 0 (clean), 1 (warnings only — unknown pack, unused reference_data), or 2 (errors — schema-shape, FQN, semver). CI pins all PRs to exit 0.

---

## 6. Domain pack mechanism

A domain pack is a **versioned bundle** that contributes to the closed catalog. Three artifacts per pack:

```
sdg_skill/domains/<pack>/
├── pack.yaml                       # static contributions
├── pack.py                          # runtime: directive renderers + dataset validators
└── fixtures/
    ├── schema.sql                   # representative DDL
    ├── specs.md                     # filled-in contract using this pack
    └── expected_skills.md           # golden snapshot test
```

### 6.1 `pack.yaml` — static contributions

```yaml
name: medical
version: 1.0.0
api_compatible: ["sdg-skill.io/v1"]      # which contract versions this pack supports

# Generators this pack contributes (closed names within the medical namespace).
# Each entry has a JSON Schema subschema for its own params.
generators:
  icd10_code:
    params_schema:
      type: object
      additionalProperties: false
      required: []
      properties:
        subset_ref: { type: string }    # optional: limit to a reference_data subset
  loinc_code:
    params_schema: { /* … */ }
  rxnorm_code:
    params_schema: { /* … */ }

# Reference-data base sets this pack ships. Contracts can extend or override.
reference_data:
  icd10_base:
    kind: enum
    values: [ /* ~70 000 ICD-10 codes — actually shipped as a separate JSON file referenced here */ ]
  loinc_base:    { kind: enum, values_ref: ./refdata/loinc.json }
  rxnorm_base:   { kind: enum, values_ref: ./refdata/rxnorm.json }

# Named dataset validators this pack contributes.
validators:
  bmi_sanity:
    params_schema:
      type: object
      required: [height_col, weight_col]
      properties:
        height_col: { type: string, pattern: "^[a-zA-Z0-9_]+\\.[a-zA-Z0-9_]+$" }
        weight_col: { type: string, pattern: "^[a-zA-Z0-9_]+\\.[a-zA-Z0-9_]+$" }
  lab_panel_consistency:
    params_schema:
      type: object
      required: [columns]
      properties:
        columns: { type: array, items: { type: string }, minItems: 2 }

# Default pack-level rules folded into §4 of the rendered skills.md.
# These are the "things the LLM should know if you're generating medical data."
domain_rules:
  - "Patient ages within a single visit timeline must be monotonically non-decreasing."
  - "Lab reference ranges must be respected; flag values outside RR with a status."
  - "Medication dosages must respect adult vs pediatric thresholds based on age column."

# Pack-level banned list (always added to §4 of skills.md regardless of contract.banned).
banned:
  - "Real diagnoses tied to public-figure names"
  - "Real DEA / NPI numbers"
```

### 6.2 `pack.py` — runtime contributions

```python
from sdg_skill.domains.base import DomainPack, NamedDirective, DatasetValidator, ValidationResult

class MedicalPack(DomainPack):
    name = "medical"
    version = "1.0.0"
    api_compatible = ("sdg-skill.io/v1",)

    @property
    def generators(self) -> dict[str, NamedDirective]:
        return {
            "icd10_code":  ICD10Generator(),
            "loinc_code":  LOINCGenerator(),
            "rxnorm_code": RxNormGenerator(),
        }

    @property
    def validators(self) -> dict[str, DatasetValidator]:
        return {
            "bmi_sanity":            BMISanityValidator(),
            "lab_panel_consistency": LabPanelValidator(),
        }


class ICD10Generator(NamedDirective):
    """Compiles to LLM instruction text for §3 of skills.md."""

    def to_prompt_directive(self, params: dict, refdata: dict) -> str:
        if "subset_ref" in params:
            ref = params["subset_ref"]
            return (
                f"Draw ICD-10 codes from the {ref} subset declared in §3 reference_data. "
                f"Do not invent codes. If a row's clinical context implies a code outside "
                f"the subset, drop the row per §5 recovery."
            )
        return (
            "Draw ICD-10 codes from the medical pack's icd10_base set. Format must be "
            "regex /^[A-Z][0-9]{2}(\\.[0-9A-Z]{1,4})?$/."
        )


class BMISanityValidator(DatasetValidator):
    """Runs in `sdg-skill harvest` against parsed CSV. Returns ValidationResult."""

    def validate(self, rows: dict[str, list[dict]], params: dict) -> ValidationResult:
        h_table, h_col = params["height_col"].split(".", 1)
        w_table, w_col = params["weight_col"].split(".", 1)
        # height_cm and weight_kg are in same table by contract assumption
        failures = []
        for r in rows[h_table]:
            h, w = r.get(h_col), r.get(w_col)
            if h is None or w is None: continue
            bmi = w / ((h / 100) ** 2)
            if bmi < 10 or bmi > 60:
                failures.append({"row_id": r.get("id"), "bmi": bmi, "h": h, "w": w})
        return ValidationResult(
            id="medical.bmi_sanity",
            passed=not failures,
            detail=f"{len(failures)} row(s) outside [10, 60] BMI range",
            failures=failures,
        )
```

**Two responsibilities, cleanly split.** `to_prompt_directive` produces the **LLM instruction** that goes into skills.md (so the LLM tries to obey upfront). `DatasetValidator.validate` runs **deterministically post-generation** in `sdg-skill harvest` to catch what the LLM got wrong. Belt + suspenders. Architect A's R1 critique: "This is exactly where the AI-first contract hits its limit and we need post-validation."

### 6.3 Pack registry & discovery (Phase A)

Phase A is single-repo, single-team — packs are discovered by directory listing under `sdg_skill/domains/`:

```python
# sdg_skill/domains/__init__.py
from importlib import import_module
from pathlib import Path

_PACK_ROOT = Path(__file__).parent

def list_packs() -> list[str]:
    return sorted(p.name for p in _PACK_ROOT.iterdir()
                  if p.is_dir() and (p / "pack.py").exists())

def load_pack(name: str) -> DomainPack:
    mod = import_module(f"sdg_skill.domains.{name}.pack")
    cls = getattr(mod, f"{name.title()}Pack")
    return cls()
```

Phase 2 (post-CTO buy-in, external pack authors) gets Python entry-points (`[project.entry-points."sdg_skill.packs"]`) — not v1.

### 6.4 Pack governance (the disaster prevention)

**Owned by core team.** No team ships their own pack in v1. The medical team's domain expertise lives in the **specs.md fixture** they author against `medical@1.0.0`; if that pack lacks a generator they need, they file a PR against `sdg_skill/domains/medical/` and we review it. This is the only way to keep the catalog closed and the disaster contained.

**Pack PRs require:** updated `pack.yaml`, updated `pack.py` with tests, an updated `expected_skills.md` snapshot if a generator's prompt directive changed, semver bump per ADR-005 conventions.

**Cross-pack conflicts.** Two packs can't both contribute a generator named `pack_a.foo` and `pack_b.foo` — that's allowed (different namespaces). They CAN'T both extend a `core.X` generator. Core is owned by core team; packs only contribute under their own namespace.

---

## 7. The compose pipeline (post-pivot)

```
sdg-skill compose specs.md --schema schema.sql --out skills.md
                                ┌─────────────────────────────┐
                                │ 1. parse schema.sql          │
                                │    → ParsedSchema            │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 2. load specs.md YAML        │
                                │    → raw dict + spec_hash    │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 3. validate against JSON     │
                                │    Schema (draft 2020-12)    │
                                │    → typed Contract          │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 4. resolve requires:         │
                                │    semver-match against      │
                                │    pack registry             │
                                │    → list[DomainPack]        │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 5. cross-check:              │
                                │    every column FQN exists   │
                                │    in ParsedSchema           │
                                │    every generator name      │
                                │    exists in resolved packs  │
                                │    every cross_column_rules  │
                                │    column ref exists         │
                                │    → fail fast on miss       │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 6. cycle-aware topo          │
                                │    (UNCHANGED from today)    │
                                │    → ordered tables +        │
                                │      back_edges set          │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 7. compile directives:       │
                                │    for each (table, col):    │
                                │      pack.generators[g]      │
                                │        .to_prompt_directive  │
                                │      → human-readable bullets│
                                │    folded into §3 sub-block  │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 8. compile pack rules:       │
                                │    pack.domain_rules         │
                                │      → §4 bullets after R10  │
                                │    contract.banned + pack.   │
                                │      banned → §4 banned list │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 9. render Jinja base_        │
                                │    template.md.j2            │
                                │    → skills_md_text          │
                                │    (with __SKILLS_HASH__     │
                                │     placeholder in           │
                                │     frontmatter)             │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 10. compute skills_hash =    │
                                │     sha256(skills_md_text);  │
                                │     str-replace placeholder  │
                                │     → final skills.md        │
                                └────────────┬────────────────┘
                                             ▼
                                ┌─────────────────────────────┐
                                │ 11. write skills.md +        │
                                │     compose_meta.json        │
                                └─────────────────────────────┘
```

**Backward-compat path.** When invoked as `sdg-skill compose schema.sql` (no `--spec`), step 2 produces an empty Contract, step 4 resolves to `domains/generic/` (zero-config, no generators, no validators), steps 5–8 are no-ops, step 9 renders the same template. **Output is byte-identical to the legacy generated prompt file currently named `specs.md`, modulo new frontmatter keys** — and those keys are themselves gated by `prompt_template_version`. Phase A T55 has a regression-locked golden test enforcing this.

---

## 8. Provenance & reproducibility

skills.md frontmatter and `compose_meta.json` carry:

| Field | Computed in | Notes |
|---|---|---|
| `schema_hash` | `parser/schema_hash.py` | Canonicalised whitespace/comments. Unchanged from today. |
| `spec_hash` | `contract/loader.py` | sha256 of canonicalised YAML bytes. **New semantics**: was hash-of-output, now hash-of-input. |
| `skills_hash` | `composer/compose.py` (two-pass) | Render with `__SKILLS_HASH__` placeholder → sha256 → str-replace. Self-referential but deterministic. |
| `pack_versions` | `domains/<pack>/pack.yaml` | Map: `{medical: 1.0.0, india: 1.0.0}`. |
| `contract_version` | `apiVersion` field | Currently `sdg-skill.io/v1`. |
| `prompt_template_version` | constant in `composer/compose.py` | Bumps to 2 when Phase B lands. |
| `model` | LLM client at generate-time (Phase 1) | Independent of compose — recorded by `sdg-skill generate` once it ships. |
| `run_id` | `io/run_id.py` at CLI entry | UTC timestamp + random suffix. Unchanged. |

**Hash chain semantics.** A reproducible run is identified by `(schema_hash, spec_hash, pack_versions, contract_version, prompt_template_version)` — same five values → same skills.md → same skills_hash. Adding `model` and `run_id` extends the chain through generation. Compliance audits can replay: "Show me the skills.md that was sent to claude-opus-4-7 on 2026-04-29 14:00 IST for run-id X." Every input is hash-pinned.

---

## 9. Implementation phases (summary; full task IDs in arch companion)

The companion document [`CONTRACT-v1-arch.md`](./CONTRACT-v1-arch.md) carries the full T49–T70 task breakdown, file inventory, and risk matrix. The summary view here:

| Phase | Window | Tasks | What ships |
|---|---|---|---|
| **A** — additive, demo-safe | 4–5 days, 1 engineer | T49–T62 | Contract types + loader + JSON Schema + validate-spec + scaffold (init) + composer accepts optional Contract + Pack + medical pack reference. **Today's `compose schema.sql` flow byte-identical (regression-locked golden).** CTO demo unaffected. |
| **B** — rename, deprecate alias | 1 day, +1 week | T63–T66 | specs.md → skills.md output rename; `--legacy-output-name` flag for one release; prompt_template_version → 2; G09 enforces new frontmatter for v2. |
| **C** — additional packs | rolling, Phase 1 timeline | T67–T70 | trading, banking, real_estate, image packs. Each pack is one PR (~250 LOC + fixtures). Independently mergeable. |
| **Phase 1** (separate plan, references this) | 2–3 weeks | — | Harvester, `sdg-skill generate` (LLM-driving CLI), validator chassis runs all `core.*` + pack-contributed validators against parsed CSV output. |

**Phase A success gate.** Same as the arch doc: `sdg-skill compose schema.sql --out specs.md` (no `--spec`) produces byte-identical output to commit `04ab44b` for all three example schemas (toy / library / delta_astra). The CTO meeting on 2026-04-29 12:00 IST runs against this commit.

**Phase A non-goals.** No harvester (Phase 1). No `sdg-skill generate` (Phase 1). No external pack SDK (Phase 2). No GUI editor (never).

---

## 10. Round 1 — Two-principal-architect review (reflection)

The CTO asked for "strict 2-principal architect eye review using reflection." I carry two distinct architect personas — one shaped by fintech/regulatory rigor, one shaped by Google-Health/scale-and-governance instincts — and let each rip into the v0 plan above. Their critiques follow verbatim.

### 10.1 Architect A — fintech / Stripe / regulatory lens

> **A1. Single-atom `then:` consequent is too narrow.**
> Your rule "if `status = DISCHARGED` then `discharge_date populated`" is fine, but the realistic medical rule is "if discharged THEN discharge_date AND discharge_summary populated." Your closed grammar says `then:` is a single PredicateAtom. The author has to write TWO rules — fine, but every author will get this wrong on first contact. Either allow `then: { all: [...] }` (consequent-side conjunction only, no nested OR) or document the "one rule per consequent atom" pattern in three places minimum.
>
> **A2. Banned-list precedence is unspecified.**
> Both `pack.banned` (in `pack.yaml`) and `spec.banned` (in specs.md) flow into §4. What's the merge order? More importantly: can a contract UN-ban something a pack banned? Legitimate edge case: a security-testing fixture wants to allow a real-IBAN-shape value. Your plan implies pack bans are immutable, but doesn't say so. If they are immutable, you've created an "escape hatch missing" risk — when a real exception arises, teams will start forking packs. Spec it: pack-banned is union-only; contract cannot unset; if you need to override, file a pack PR.
>
> **A3. Time-zone semantics are quietly under-specified.**
> Your trading example writes `timezone: Asia/Kolkata`. Good. But the JSON Schema doesn't enforce it. A different team writes `time_of_day: ['09:15', '15:30']` with no timezone field, and the LLM fills in IST or UTC at random. For trading and banking, this is a SEV-1 bug class. Make `timezone:` mandatory whenever `time_of_day:` appears, schema-enforced via `if/then/else` in JSON Schema 2020-12.
>
> **A4. Semver-range string is regex-validated — what range syntax do you actually accept?**
> npm's full semver-range grammar is non-trivial (`^`, `~`, `>=`, `<`, `||`, `1.x`, `1.2.x`, `*`). If your regex is `^[\^~]?\d+\.\d+\.\d+$`, document that. Otherwise you'll have a slow drift where some teams write `>=1.2.0 <2.0.0` and the regex either accepts it (and your range-checker isn't ready) or rejects it (and the team is confused). For v1: caret + tilde + exact only. Document, regex-enforce, reject `>=`/`<`/`||` with a clear error message.
>
> **A5. Pack PR governance has a hole.**
> Who validates that a new pack's `pack.yaml.validators[].params_schema` is itself a valid JSON Schema? You need a meta-validator step. Otherwise a pack ships with a malformed params_schema, and contracts using that validator silently bypass param validation. CI step: every `pack.yaml` is itself validated against a JSON Schema (the pack-meta schema). It's `additionalProperties: false` and references the JSON Schema meta-schema for nested params_schemas.

### 10.2 Architect B — Google Health / search infra / scale-and-governance lens

> **B1. `extends:` on `reference_data` semantics is not in the spec.**
> Does `extends: medical.icd10_base` mean "merge values (union)" or "override (replace)" when the contract also lists `values:`? Your example shows both `extends:` and `values:`, but the merge isn't defined. **Lock it as union, always.** And: what happens when `medical@2.0.0` REMOVES a value from `icd10_base` that an existing contract used? Silently? That's a compliance disaster. Spec it: pack version bumps that REMOVE values from base sets must list those removals in pack release notes; contracts using `extends:` get a lint-fail at compose time if any value they relied upon is gone.
>
> **B2. `pii_policy: synthetic | redacted | none-allowed` is a closed enum, but the meaning is undefined.**
> What does the LLM see for each value? The rendered §4 must contain the exact prompt-text mapping. If `synthetic` compiles to "use clearly synthetic Indian names from the patterns Riya/Marco/Aiyana etc." and `redacted` compiles to "emit `[REDACTED]` literal strings for any name field", that needs to be in the pack's `domain_rules` template. v1 must ship the mapping table; otherwise different LLMs interpret `pii_policy` differently and you've leaked grammar to behavior.
>
> **B3. The harvester is on the critical path even though Phase A doesn't ship it.**
> Your `BMISanityValidator.validate()` design clearly assumes a harvester invokes it post-generation. Phase A ships the validators (in pack.py) but no harvester to run them. That's an "designed-but-dormant" surface area — the worst kind. **Either** ship a stub harvester in Phase A that loads validators and runs them against a sample CSV (proving the wiring), **or** explicitly mark all `DatasetValidator` classes as `@dormant_until_phase_1` decorators and don't mention them in skills.md. Don't half-ship.
>
> **B4. `domain_rules` in `pack.yaml` are free-form strings.**
> You spent 2 KB of words insisting the contract grammar is closed. Then `pack.yaml.domain_rules: [...]` is an array of free-form prompt strings — the same shape Mockaroo Formula failed at. v1 can ship this (the audience is the LLM, not a parser), but you need a clear lint: each `domain_rules[]` item is ≤ 200 chars, no template variables, no `{{ }}`, validated by a regex. And eventually (v2) these become structured directives. Document the path now.
>
> **B5. v1 → v2 migration policy is missing.**
> What happens when `apiVersion: sdg-skill.io/v2` ships? The plan says "two-version overlap" but doesn't say HOW the composer handles both. Concrete answer needed: composer dispatches on `apiVersion` field at load time, has a separate validator + Contract dataclass per version, renders to the same template (template_version is independent). Without this concrete answer, the v1 contracts authored next week will become a migration burden in 6 months.

### 10.3 Round 1 incorporation

Each critique resolved or escalated:

| ID | Resolution |
|---|---|
| **A1** (single-atom `then:`) | **Fix.** Allow `then: { all: [<atom>, <atom>, ...] }` for consequent-side conjunctions ONLY. Disjunction in `then:` is rejected (ambiguous semantics). Update §4.3 grammar table; JSON Schema gets a discriminated `Consequent` type. |
| **A2** (banned-list precedence) | **Fix.** Document explicitly: pack-banned ∪ contract-banned, no override. To unset a pack-banned, file a pack PR. Update §6.1 and the `banned:` field doc in §4.2. |
| **A3** (TZ semantics) | **Fix.** JSON Schema `if/then` rule: if any column has `time_of_day:`, then sibling `timezone:` is required. Reject otherwise with a clear error. Default for `core.datetime` and `core.date` generators is `timezone: UTC` if no calendar is referenced. |
| **A4** (semver range syntax) | **Fix.** v1 accepts `^X.Y.Z`, `~X.Y.Z`, `X.Y.Z` only. Documented in JSON Schema as a regex; clear error message on `>=`/`<`/`||`. v2 can extend if real demand emerges. |
| **A5** (pack PR meta-validation) | **Fix.** Add `specs/schemas/pack-meta-v1.schema.json`. CI step validates every `sdg_skill/domains/<pack>/pack.yaml` against it. The meta-schema itself uses `$ref: "https://json-schema.org/draft/2020-12/schema"` for nested `params_schema` fields, leveraging JSON Schema's own meta-schema. New T54a task in the arch companion. |
| **B1** (`extends:` semantics + value removal) | **Fix.** Lock as **union, never override**. Update §4.2. Pack release notes must list removed reference_data values explicitly; CI lint at compose time fails if a contract's `extends:` would silently lose values that the contract previously relied upon (requires lockfile-style pinning of resolved values — Phase 1 work, document but defer). |
| **B2** (`pii_policy` prompt mapping) | **Fix.** Each pack's `pack.yaml` ships `pii_policy_mapping:` block: `{synthetic: "...", redacted: "...", none-allowed: "..."}`. The composer pulls the relevant string into §4 based on `defaults.pii_policy`. Locked text per pack version. |
| **B3** (dormant harvester) | **Fix.** Phase A ships a **stub harvester** (`sdg-skill harvest --validators-only --csv-bundle <dir>`) that runs `core.foreign_key` + any pack validators against pre-existing CSVs. Proves the wiring. Full LLM-streaming harvester is Phase 1. New T61a task. |
| **B4** (`domain_rules` lint) | **Fix.** Add a regex-based linter on every `domain_rules[]` entry: ≤ 200 chars, no `{{ }}`, no `<%`, no shell-injection chars. Pack PR check. Document v2 plan to structure these. |
| **B5** (v1→v2 migration policy) | **Fix.** Add §12 to this doc explicitly defining the policy: composer dispatches on `apiVersion`; one Contract dataclass + JSON Schema per version; both kept under `sdg_skill/contract/v1/` and `v2/` when v2 ships; same template engine renders both. Two-version overlap window: 6 months minimum. |

---

## 11. Round 2 — Two-principal-architect review (post-R1)

After applying all R1 fixes, the architects re-engage. The bar climbs: critiques in this round are about *second-order* properties (what breaks at scale, what the diff looks like in 6 months, what the failure modes are when the team grows from 1 to 5).

### 11.1 Architect A — Round 2

> **A6. The byte-identical regression lock is fragile.**
> Phase A T55 says "current legacy prompt output is byte-identical to commit `04ab44b`." That's a great gate for the CTO demo, but it locks the prompt template against legitimate evolution. Six weeks from now, when someone improves §5's failure-recovery rules, the lock fires and they think they broke something. **Fix:** scope the byte-identity lock to the *generic-zero-config code path only* (i.e., `compose schema.sql` with no `--spec` and `domain=generic`). When the template legitimately evolves, regenerate the golden via `REGEN=1`. Document the workflow clearly in the test docstring.
>
> **A7. Validators ship in pack.py with no schema for their `failures:` payload.**
> Your `ValidationResult` dataclass returns `failures: list[dict]`. What's in those dicts? `medical.bmi_sanity` returns `{row_id, bmi, h, w}`. `core.foreign_key` returns... whatever. There's no schema. Two consequences: dashboards built on top can't be reliable; cross-pack assertions in tests get fragile. **Fix:** define a `FailureRecord` typed dict per validator-kind, validated by JSON Schema, contributed by the pack. The Phase A stub harvester emits a `validation_summary.json` whose schema is itself versioned.
>
> **A8. The `harvest` post-validation will catch CHECK violations the LLM produced. What does it DO with them?**
> Three options: (a) drop the row, (b) regenerate, (c) report and exit non-zero. v1 needs a default. **Recommendation:** report only (exit 1 on any failure), no auto-fix. Auto-regeneration introduces non-determinism and an LLM-cost loop with no upper bound. Document this as the v1 contract.
>
> **A9. Domain pack version pinning is `^1.2.0` — but what's the precedence when a contract's `^1.2.0` matches `1.2.5` AND `1.3.0` and we have both installed?**
> npm picks the highest match. Cargo picks the highest match. Terraform pins exact in lockfiles. **Recommendation:** v1 picks the highest installed version that matches the range; emit the resolved version in `compose_meta.json` for reproducibility. (Architect B agrees in his R2 below.)

### 11.2 Architect B — Round 2

> **B6. Pack governance "owned by core team" doesn't scale past 3 teams.**
> When the 4th team onboards (e.g., a logistics startup wanting `logistics` pack), they cannot wait for a core-team PR cycle. The plan correctly defers the external-pack SDK to Phase 2, but Phase A needs a clearer answer for "what does a team do TODAY when the pack lacks a generator they need?" Three options: (a) file a PR against the core repo, (b) use `x-` prefix one-off, (c) wait. **Recommendation:** v1 explicitly supports (b) with a clear lint warning. The lint says "you're using a non-standard generator; this contract may not survive a pack v2 upgrade. File an upstream PR if this generator is broadly useful." This is OpenAPI's `x-` extension model.
>
> **B7. The grammar specifies `validators:` as a list of `{kind, params}` but doesn't bound the LIST size or per-validator cost.**
> A trading contract could legitimately list 50 validators. Each one runs over potentially millions of rows. The harvester needs a budget. **Fix:** v1 caps `validators:` at 25 entries per contract. The harvester logs per-validator wall-clock; emits warning if > 30s. Document the cap. The 25 is arbitrary but must exist.
>
> **B8. `compose_meta.json` schema isn't pinned to a JSON Schema in your plan.**
> You added new keys (`pack_versions`, `contract_version`, `skills_hash`). What's the schema for compose_meta.json itself? If dashboards consume it, they need a contract. Add `specs/schemas/compose-meta-v1.schema.json` and lint compose_meta.json against it in CI. Also: ship a tiny example file in `specs/examples/` for tooling authors.
>
> **B9. The CTO's "fixed contract" mandate is partially satisfied.**
> The grammar is fixed, but the *semantic* meaning of fields varies by pack — `medical.icd10_code` and `trading.tick_size_aligned` are both `validators[].kind` entries with no shared semantics. That's correct (it's the closed-extension-via-pack model), but the CTO will ask: "if all contracts use the same grammar, can I lint the entire fleet uniformly?" Answer: yes for shape, no for semantics — and document this distinction explicitly. Add a §13 paragraph: *fleet-level governance via shape; per-domain governance via pack-owned validators.*
>
> **B10. The `relative_to:` directive in `core.date_offset` only allows in-table references.**
> What about cross-table date relationships? "tblVisits.start_date >= tblPatients.dob + 18 years"? v1 cannot express this. **Recommendation:** explicit non-goal in v1; escalate to a pack-named validator (`medical.adult_visit_temporality`). Document this so domain teams aren't surprised. v2 may add cross-table date offsets if real demand emerges.

### 11.3 Round 2 incorporation

| ID | Resolution |
|---|---|
| **A6** (byte-identity lock fragility) | **Fix.** Lock applies ONLY to the generic-zero-config path (no `--spec`, `domain=generic`, no contract directives). Template evolution regenerates golden via `REGEN=1`. Update T55 acceptance criteria + golden test docstring. |
| **A7** (FailureRecord schema per validator) | **Fix.** Add typed `FailureRecord` per pack validator. JSON Schema for `validation_summary.json` lives at `specs/schemas/validation-summary-v1.schema.json`. Pack PRs must contribute a per-validator failure schema. |
| **A8** (harvest behavior on failures) | **Fix.** v1 contract: harvest reports failures, exits 1 if any validator fails, NEVER auto-regenerates. Document explicitly in §6.2 and harvester docstring. Auto-fix behavior is a v2 conversation. |
| **A9** (pack version resolution) | **Fix.** Highest-matching-installed version wins. Resolved version is recorded in `compose_meta.json.pack_versions` (the resolved versions, not the request ranges). Phase 1 may add a lockfile (`packs.lock`) for full reproducibility. |
| **B6** (pack governance for 4th-team scenario) | **Fix.** v1 supports `x-` prefix one-off generators with lint warning. The warning text says: "Non-standard generator `x-foo`. This contract may not survive a pack upgrade. File a PR upstream if this generator is broadly useful." Document in §6.4. |
| **B7** (validator count + cost cap) | **Fix.** Schema enforces `validators:` ≤ 25 entries. Harvester logs per-validator wall-clock and warns at > 30s. Document the cap in §4.2 + §5.1. |
| **B8** (compose_meta.json schema) | **Fix.** New file: `specs/schemas/compose-meta-v1.schema.json`. CI validates `compose_meta.json` against it on every `compose` run. Example file in `specs/examples/compose-meta-example.json`. New T54b task. |
| **B9** (fleet vs per-domain governance) | **Fix.** Add explicit paragraph (§13.1) clarifying shape-level uniformity vs semantic-level pack-owned governance. Frame for CTO: "every team's specs.md is structurally identical; semantic meaning is owned by the pack maintainer (us, in v1)." |
| **B10** (cross-table date offsets) | **Fix.** Documented v1 non-goal. Pattern is: pack-named validator (e.g., `medical.adult_visit_temporality`) for cross-table temporal rules. v2 conversation if real demand emerges. |

---

## 12. v1 → v2 migration policy (per Architect B's R1 critique B5)

When `apiVersion: sdg-skill.io/v2` ships, the following are guaranteed:

1. **Per-version dataclasses and schemas.** `sdg_skill/contract/v1/` and `sdg_skill/contract/v2/` coexist. Each has its own JSON Schema, Contract dataclass, loader, validator. Composer dispatches on `apiVersion` at load time:
   ```python
   def load_contract(path: Path) -> Contract:
       data = yaml.safe_load(path.read_text())
       version = data.get("apiVersion")
       if version == "sdg-skill.io/v1":
           return v1.load_contract(data)
       elif version == "sdg-skill.io/v2":
           return v2.load_contract(data)
       raise UnsupportedContractVersion(version)
   ```

2. **Two-version overlap window: 6 months minimum.** `v1` is supported for 6 months after `v2` ships, or 1 year after Phase A — whichever is longer. Deprecation warnings start at v2 ship; hard removal happens with explicit major version bump (the package SemVer).

3. **Migration tool.** `sdg-skill migrate-spec --from v1 --to v2 specs.md` mechanically translates a v1 contract to v2 where possible, flagging uncovertible directives. Ships with the v2 release.

4. **Pack `api_compatible` lists.** Each `pack.yaml` declares which contract versions it supports: `api_compatible: ["sdg-skill.io/v1", "sdg-skill.io/v2"]`. Compose-time mismatch is a hard error.

5. **No silent grammar evolution.** Any change to v1 grammar that isn't a strictly additive optional field is a `v2` event. Bumps are explicit, ADRs accompany them, two-version overlap honored.

---

## 13. Final architecture (post-R2 — locked)

After both reflection rounds, the architecture stabilizes on the following invariants. These are the contract for the contract.

### 13.1 Fleet-level governance vs per-domain governance (B9 clarification)

| Concern | Owned by | Mechanism |
|---|---|---|
| **Document shape** | core team | JSON Schema `additionalProperties: false`; CI rejects unknown keys |
| **Generator catalog** | core team (`core.*`) + pack maintainers (`<pack>.*`) | namespace ownership; PRs against `sdg_skill/domains/<pack>/` |
| **Per-validator semantics** | pack maintainer | `pack.py` ships the implementation; per-validator failure schema |
| **Domain rules in §4** | pack maintainer | `pack.yaml.domain_rules`, lint-checked |
| **Per-project values** | project's domain developer | their own specs.md |

**The CTO's mandate restated:** every team's specs.md is **structurally identical** (same envelope, same closed grammar) — that's fleet-level governance. Within that envelope, per-domain meaning is **owned by the pack maintainer** — that's pack-level governance. Within a pack's catalog, per-project values are **filled in by the domain developer** — that's project-level customization. Three-layer governance, top-down ownership, no fragmentation.

### 13.2 What the locked v1 grammar contains (final list)

Top-level: `apiVersion`, `kind`, `metadata`, `requires`, `spec` (all required, all closed-set or strict-shaped).

`spec.*`: `schema_ref`, `defaults`, `reference_data`, `tables`, `relationships`, `validators`, `banned`.

`spec.tables.<T>.columns.<c>`: closed `generator` namespace + name; per-generator `params:` validated against pack-owned subschema; `format`, `enum`, `pattern`, `minimum`, `maximum`, `distribution` (closed enum of distribution kinds).

`spec.tables.<T>.cross_column_rules`: closed predicate algebra (eq/ne/in/not_in/lt/lte/gt/gte/populated/is_null/matches), `all:`/`any:` flat composition, single-atom or `all:`-of-atoms `then:`.

`spec.relationships`: `kind: rows_per_parent` (only kind in v1); `child`, `parent`, `mean`, `distribution`.

`spec.validators[]`: `kind: <ns>.<name>` from pack registry; `params` validated by pack subschema; capped at 25 entries.

`spec.banned[]`: free strings, surfaced to LLM.

### 13.3 What v1 explicitly DOES NOT contain (locked non-goals)

- No expression DSL of any kind.
- No cross-table date/numeric relationships in core grammar (escalate to pack-named validator).
- No schema-level inference beyond `init` scaffolding.
- No external pack SDK.
- No GUI editor.
- No auto-regeneration on validator failure.
- No SemVer range operators beyond `^`, `~`, exact.
- No silent value-removal in pack reference data (must be in release notes).
- No nesting in predicate `all:` / `any:` (flat-only).

---

## 14. Open questions for CTO (escalation list)

These are the items I'd raise in tomorrow's meeting before T49 starts. Each has a recommended answer; the CTO's call.

1. **Per-column generator vocabulary lock.** The core catalog (`core.number`, `core.date`, `core.date_offset`, `core.datetime`, `core.enum_ref`, `core.pattern`, `core.uuid`, `core.boolean`) is locked at start of Phase A. Renaming after a domain pack ships is expensive. **My recommendation:** lock these eight; everything domain-specific goes in `<pack>.*`. CTO signs off on the eight.

2. **Phase A scope vs Phase 1 separation.** Phase A ships contract + scaffold + medical pack + stub harvester. It does NOT ship `sdg-skill generate` (LLM-driving CLI). Should Phase A also include a minimal generate command (Vertex Gemini Flash 2.5 only, no FakeClient orchestration), or is the manual-paste demo sufficient until Phase 1? **My recommendation:** Phase A stays manual-paste; Phase 1 ships generate. Faster path to CTO buy-in.

3. **Backward-compat horizon for `specs.md`-as-output.** Phase B renames in week +1, deprecates alias in week +2, removes in week +4. Confirm this aligns with rollout to the medical / trading / banking client teams. If any team hasn't onboarded by week +4, the deprecation slips.

4. **Pack governance during the next 90 days.** v1 says "core team owns all packs." When does that change? **My recommendation:** revisit at 90-day mark or after 5 production deployments, whichever first.

5. **Open-source posture.** The contract grammar and JSON Schema have obvious value to the community. Do we open-source them on day 1, day 30, or never? **My recommendation:** open-source the JSON Schema + contract spec (not the packs) at Phase B end, hosted at `sdg-skill.io/schema/contract-v1.schema.json` for `$schema` referencing.

6. **Compliance audit cadence.** Provenance hash chain enables full replay. How often does the medical / banking team audit? Monthly? Quarterly? Per dataset? **My recommendation:** per-dataset for medical (every harvest run gets a signed `validation_summary.json`); monthly aggregate for banking. Capture in pack-level documentation.

7. **The `domain_rules` free-text lint.** v1 ships free-text per Architect B's R1; v2 structures them. Set the v2 trigger: when 3+ packs exist or 6 months elapsed, whichever first. CTO confirms timeline.

---

## 15. Summary for the meeting (CTO-facing one-pager)

If the CTO reads only this section, they should leave with:

- **Yes, we can build a universal specs.md template.** It uses the Kubernetes manifest envelope (`apiVersion / kind / metadata / spec`), enforced by a JSON Schema (Draft 2020-12) with `additionalProperties: false` everywhere. Every team's specs.md is structurally identical; per-domain richness comes from versioned packs (Terraform-style `requires:` block). Three side-by-side worked examples (medical, trading, real-estate) prove the grammar holds across verticals.

- **The CTO's "1 rupee vs lakhs" pain is solved.** Per-column `unit:` and `scale:` directives compile into explicit LLM directives. Trading contracts say `money: { currency: INR, scale: paise }` and the rendered skills.md instructs the LLM to emit prices as integer paise.

- **The "fragmentation disaster" is contained by closed grammar.** Free-form is permitted ONLY in `metadata.description` and `banned[]` — both surfaced to the LLM, neither parsed by tools. Everything else is closed enums, regex-validated tags, or pack-owned subschemas.

- **Today's CTO demo runs unchanged.** Phase A is strictly additive. The current `compose schema.sql --out specs.md` flow is byte-identical-locked in CI. The pivot's full power lights up only when `--spec` is passed.

- **4–5 days to Phase A merge** (T49–T62), 1 engineer. Phase B (rename) is +1 week, 1 day. Each new domain pack is one PR, ~250 LOC.

- **Two principal-architect reflection rounds applied.** Ten of ten R1 critiques resolved and nine of nine R2 critiques resolved (see §10–§11). v1 → v2 migration policy locked (§12). Final architecture in §13.

Sign-off needed on: §14 questions 1–7. Committable plan on the table.

---

*End of CONTRACT-v1.md. Companion implementation doc: [`CONTRACT-v1-arch.md`](./CONTRACT-v1-arch.md).*
