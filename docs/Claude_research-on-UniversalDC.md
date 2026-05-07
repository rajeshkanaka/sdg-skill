# `specs.md` as a Universal Data Contract for LLM-Driven Synthetic Seed Data Generation: A Principal-Engineer Reference

## TL;DR

- **Adopt a two-file convention** in your repo: an authored YAML `specs.md` (the universal grammar; one DatasetContract per project) plus a machine-checkable `contract-v1.schema.json` (JSON Schema Draft 2020-12) that gates every PR. The grammar is fixed; only the values change per project.
- **The grammar should fuse ODCS v3.1.0's metadata/relationships skeleton** with **SDV's multi-table generation semantics**, **Great Expectations / SodaCL / Deequ-style validation gates**, **HIPAA Safe Harbor + GDPR Article 9 + Microsoft Presidio** as the privacy taxonomy, and **SQL:2011 + Kimball SCD Types 0–7** for temporal modelling. Everything else (CDC, streaming SLAs, pricing) is out of scope for seeding.
- **For LLM-driven seeding the contract must add five things no existing standard covers cleanly**: explicit *generation order* with topological-sort overrides; *FK fan-out* and orphan policies; *distribution + missingness* directives (MCAR/MAR/MNAR); an *llm* block (token budget, batch size, output format, "do-not-invent" lists, refusal policy); and a *reproducibility* block (seed policy, idempotency hash). The reference template below ships all five as first-class sections.

---

## Key Findings

### 1. No existing standard is sufficient on its own — but ODCS v3.1 is the right skeleton

Of the fifteen frameworks reviewed, **ODCS v3.1.0** (Bitol, LF AI & Data, December 2025) is the closest fit and the recommended grammatical foundation. Reasons:

- It is YAML-native, semver-versioned, JSON-Schema validated, and Apache 2.0 licensed.
- v3.1.0 added `relationships` as a first-class array on both schema objects and properties, with explicit `type: foreignKey`, composite keys (arrays in `from`/`to`), and `customProperties` for cardinality. This directly solves the multi-table FK problem (Bitol RFC-0023).
- It distinguishes `logicalType` (string/date/timestamp/time/number/integer/object/array/boolean) from `physicalType` (the DDL type — `VARCHAR(2)`, `DOUBLE`, `INT`, etc.). That abstraction is exactly what is needed when one `specs.md` must drive PostgreSQL, MySQL, SQL Server, and Oracle from the same authored intent.
- It already has `classification`, `tags`, `authoritativeDefinitions`, a structured `quality[]` with the seven Strong-Doan-Halevy DQ dimensions (`accuracy`, `completeness`, `conformity`, `consistency`, `coverage`, `timeliness`, `uniqueness`), and a `customProperties` array with the namespaced extension convention.

What ODCS lacks for LLM seeding (and what we add): row-volume formulas, distribution generators, FK fan-out cardinality, missingness mechanisms, an LLM directive block, k-anonymity targets, SCD type tags, and bitemporal-period declarations. None are breaking departures — all are added under ODCS `customProperties` and a sibling top-level `generation:` block, namespaced with `x-seed-*` keys per the OpenAPI 3.1 extension convention.

### 2. Best ideas, by source

- **ODCS v3.1.0 / PayPal Data Contract Template** — `apiVersion`/`kind`/`id`/`name`/`version`/`status`/`domain`/`tenant` fundamentals; `description.purpose`/`limitations`/`usage` triplet; `team` block (RFC-0016 structure with `members`, `tags`, `customProperties`); `authoritativeDefinitions[]`; `quality[]` with seven `dimension` enums; server-type enums including `postgresql`, `mysql`, `sqlserver`, `oracle`. Adopt directly.
- **Data Contract Specification (datacontract.com)** — Cleaner top-level layout (`info:` / `models:` / `definitions:` / `examples:`) and a nice `definitions` reuse pattern (define `customer_id` once, reference everywhere). Borrow `definitions:`; skip `servicelevels:` (out of scope for seeding).
- **dbt model contracts** — Two-tier constraint pattern: column-level (`not_null`, `unique`, `foreign_key`, `check` with `expression`) and model-level (composite `primary_key`, multi-column `foreign_key`, multi-column `check`). Borrow the `constraints: [{type, expression, name}]` shape; it is industry vernacular.
- **Great Expectations** — Expectation naming is dense and SQL-mappable; the `expect_column_values_to_be_between`, `expect_column_values_to_match_regex`, `expect_column_kl_divergence_to_be_less_than`, `expect_compound_columns_to_be_unique` family is a well-vetted vocabulary. Borrow as the value enum for `validation.expectations[].type`.
- **SodaCL** — Severity tiers (`pass`/`warn`/`fail`) and `for each dataset` loops. Adopt the severities (mapped to `warn|error|block`).
- **Deequ / PyDeequ** — `Completeness`, `Compliance`, `Distinctness`, `Uniqueness`, `Entropy`, `PatternMatch`, `Correlation`, `Size` are the canonical statistical vocabulary; check level is `Error` or `Warning`. Adopt as a vocabulary for `validation.statistical_checks[]`.
- **Synthetic Data Vault (SDV)** — Multi-table metadata model: per-table `primary_key` (composite supported in Enterprise), `sequence_key`, and an explicit `relationships:[{parent_table_name, parent_primary_key, child_table_name, child_foreign_key}]` array. Constraint vocabulary: `FixedCombinations`, `Inequality`, `Range`, `ScalarInequality`, `ScalarRange`, `Positive`, `Negative`, `OneHotEncoding`, `Unique`, `FixedIncrements`, plus CAG constraints `CompositeKey`, `ForeignToPrimaryKeySubset`, `PrimaryToPrimaryKey`, `SelfReferentialHierarchy`, `ReferenceTable`, `UniqueBridgeTable`. Adopt nearly verbatim — the most complete in the industry.
- **Frictionless Table Schema** — Field-level `constraints:{required, unique, minLength, maxLength, minimum, maximum, pattern, enum}` is the cleanest ergonomic shape; borrow directly. The `missingValues:[]` array is also superior to Postgres-style `NULL`-only handling.
- **JSON Schema Draft 2020-12** — Use as the meta-schema for `contract-v1.schema.json` (`$schema: "https://json-schema.org/draft/2020-12/schema"`), exploiting `$defs`, `oneOf`, `if`/`then`/`else`, `prefixItems`, `unevaluatedProperties: false` for strictness.
- **OpenAPI 3.1** — The `x-*` extension convention and `info`/`components` separation. Adopt `x-` for company-specific extensions.
- **Avro / Protobuf** — Avro's `logicalType` mechanism for annotating primitives. The Avro 1.11.1 specification defines `decimal`, `uuid`, `date`, `time-millis`, `time-micros`, `timestamp-millis`, `timestamp-micros`, `local-timestamp-millis`, `local-timestamp-micros`, and `duration`. Mirror these in our `semantic_type` field.
- **Schema.org / ISO/IEC 11179** — ISO 11179 distinguishes a *Data Element Concept* (semantic) from a *Data Element* (concrete representation). This is exactly the `business_name` vs `physical_name` distinction in ODCS. Borrow the discipline; do not import the full metamodel.
- **DAMA-DMBOK** — Source for the seven DQ dimensions used in the `quality.dimension` enum (already adopted via ODCS).
- **Faker / Mimesis** — Provider naming convention (`person.first_name`, `internet.email`, `address.city`, `ssn`, `bank.iban`, `automotive.license_plate`, `lorem.text`) plus locale strings as ISO 639-1_ISO 3166-1 alpha-2 (`en_US`, `de_DE`, `pt_BR`, `ja_JP`). Adopt as the canonical generator naming. Faker also supports a `use_weighting` flag that biases output toward real-world frequencies — surface that as `generator.use_weighting: true|false`.
- **Microsoft Presidio** — The canonical PII entity vocabulary. Use Presidio entity-name strings as the `pii.presidio_entity` enum: `CREDIT_CARD`, `CRYPTO`, `DATE_TIME`, `EMAIL_ADDRESS`, `IBAN_CODE`, `IP_ADDRESS`, `MAC_ADDRESS`, `NRP`, `LOCATION`, `PERSON`, `PHONE_NUMBER`, `MEDICAL_LICENSE`, `URL`, plus regional variants `US_BANK_NUMBER`, `US_DRIVER_LICENSE`, `US_ITIN`, `US_PASSPORT`, `US_SSN`, `US_NPI`, `US_MBI`, `UK_NHS`, `UK_NINO`, `IT_FISCAL_CODE`, `ES_NIF`, `IN_AADHAAR`, `SG_NRIC_FIN`, `AU_TFN`.
- **HIPAA Safe Harbor (45 CFR § 164.514(b)(2)(i))** — The 18 identifiers, in canonical order: (1) Names; (2) Geographic subdivisions smaller than a state; (3) All elements of dates (except year) directly related to an individual, plus ages over 89; (4) Telephone numbers; (5) Fax numbers; (6) Email addresses; (7) Social Security numbers; (8) Medical record numbers; (9) Health plan beneficiary numbers; (10) Account numbers; (11) Certificate/license numbers; (12) Vehicle identifiers and serial numbers; (13) Device identifiers and serial numbers; (14) Web URLs; (15) IP addresses; (16) Biometric identifiers including finger and voice prints; (17) Full-face photographs and comparable images; (18) Any other unique identifying number, characteristic, or code. Adopt verbatim as the `pii.hipaa_identifier` enum.
- **GDPR Article 9 — special categories** — racial or ethnic origin; political opinions; religious or philosophical beliefs; trade union membership; genetic data; biometric data (for the purpose of unique identification); data concerning health; data concerning sex life or sexual orientation. Adopt as `pii.gdpr_special_category` enum.
- **NIST Privacy Framework v1.0** (NIST CSWP, January 16 2020, DOI 10.6028/NIST.CSWP.01162020) — five Functions: Identify-P ("Develop the organizational understanding to manage privacy risk for individuals arising from data processing"), Govern-P, Control-P, Communicate-P, Protect-P. Use as the `privacy.nist_functions[]` tag set.
- **k-anonymity / l-diversity / t-closeness** — Three numeric privacy targets defined respectively by Sweeney (IJUFKS 2002), Machanavajjhala et al. (ICDE 2006), and Li, Li & Venkatasubramanian (ICDE 2007). Adopt as numeric fields under `privacy.disclosure_risk`. Common production thresholds are k≥5, l≥3, t≤0.2 — but these MUST be set per project, not by the grammar.
- **SQL:2011 (ISO/IEC 9075:2011 Part 2: SQL/Foundation)** — Defines three temporal table types: *application-time period tables* (valid time, via `PERIOD FOR <name>(start_col, end_col)`), *system-versioned tables* (transaction time, via `PERIOD FOR SYSTEM_TIME(row_start, row_end) ... WITH SYSTEM VERSIONING`), and *system-versioned application-time period tables* (bitemporal). Mirror these names exactly in the `temporal:` block.
- **Kimball SCD Types 0–7** — Type 0: retain original; Type 1: overwrite; Type 2: add a new row; Type 3: add a new attribute; Type 4: add mini-dimension; Type 5: type 4 + type 1 outrigger; Type 6: combined 1+2+3 ("unpredictable changes with single-version overlay"); Type 7: dual type-1 + type-2 surrogate keys. Use as the `temporal.scd_type` enum.
- **Gretel Synthetic Data Quality Score (SQS)** — Five sub-metrics: Column Distribution Stability (Jensen-Shannon Distance), Deep Structure Stability (Principal Component Analysis), Column Correlation Stability, Text Structure Similarity, Text Semantic Similarity. Adopt as named expectations under `validation.fidelity_metrics[]`.
- **Missingness theory (Rubin 1976)** — MCAR / MAR / MNAR. Adopt as the `null_policy.mechanism` enum; this is the single most-overlooked control in synthetic data and should be a first-class field.

### 3. Genuinely contested areas (flagged, not papered over)

- **Severity vocabulary.** dbt uses `severity: warn|error`; SodaCL uses `warn|fail`; ODCS uses `error|warn|info`; some teams want a `block` tier that fails the build immediately. There is no industry convergence. **Recommendation: `warn|error|block`** (a strict superset).
- **Logical-vs-physical type binding.** ODCS uses paired `logicalType`/`physicalType` strings; Frictionless uses a single `type` plus `format`; Avro uses a primitive plus `logicalType` annotation; dbt uses a single `data_type` and relies on adapter aliasing. **Recommendation: ODCS-style pairing**, because LLM-generated seed data must round-trip through real DDL.
- **Where to put FK relationships.** ODCS supports both schema-level and property-level (with implicit `from`). SDV requires schema-level. **Recommendation: schema-level only** — easier to reason about and to translate into a topological sort.
- **Whether to embed `schema.sql`.** PayPal's template assumes BigQuery-native; ODCS treats the schema as authoritative; dbt treats SQL as authoritative. **Recommendation: declare `schema_reference:` (path + SHA-256 + DDL flavor) and never duplicate column lists** — single source of truth is the SQL file.
- **Distribution naming.** SciPy uses `norm`, `lognorm`, `expon`, `pareto`, `zipfian`. R uses `rnorm`, `rlnorm`, `rexp`, `rpareto`. Faker has none of these. **Recommendation: SciPy names** — they are the lingua franca for ML practitioners.

---

## Details

### Section A — How the grammar maps to the user's pipeline

```
specs.md (YAML DatasetContract)
   │
   ├──► JSON Schema validation (contract-v1.schema.json, Draft 2020-12)
   │       ↓ fail → block PR
   ├──► Composer
   │       ↓
   └──► skills.md (LLM-facing skill / prompt)
           ↓
        LLM generation
           ↓
        Validation gates (Great Expectations / SodaCL / Deequ-style)
           ↓
        Manifest / provenance artifacts
```

| `specs.md` section | Consumer in the pipeline |
|---|---|
| `metadata` | Composer header injection; provenance manifest |
| `schema_reference` | Composer reads the SQL, validates against table list |
| `tables[]` | Composer determines generation order (topological sort by FK), row volumes |
| `tables[].columns[]` | Composer builds per-column generator instructions for the LLM |
| `relationships[]` | Composer injects "use these parent IDs" into the LLM prompt |
| `temporal` | Composer enforces bitemporal/SCD shape in output |
| `privacy` | Composer redacts/swaps generators for PII columns; manifest records posture |
| `business_rules` | Composer injects natural-language rules into prompt; gates check post-hoc |
| `null_policy` / `distributions` | Composer encodes statistical hints into prompt |
| `validation` | Validation-gates module reads this verbatim |
| `llm` | Composer sets prompt budgets, output format, refusal handling |
| `reproducibility` | Composer seeds RNG; manifest records seed |
| `provenance` | Manifest writer |

### Section B — Grammar fixed, values domain-specific

The grammar — every key, every enum value — must be machine-validatable by `contract-v1.schema.json` so any project's `specs.md` produces a deterministic AST that the composer can walk. Values (table names, row counts, distributions, locale, regulatory regime, business rules) are project-specific. This is the OpenAPI / Kubernetes-CRD pattern: a fixed schema, an arbitrary-content document.

### Section C — Three universal grammar topics that deserve special justification

**Generation order** (topological sort by FK with manual override) is non-negotiable for RDBMS seeding. SDV implicitly walks the FK graph; we make it explicit via `tables[].generation_order` (an integer; ties broken alphabetically) so engineers can override on circular FKs (rare but real — `employee.manager_id → employee.id`) or self-referential hierarchies. Combined with `relationships[].cardinality` (`1:1`, `1:N`, `N:1`, `M:N`), `fan_out` (mean child rows per parent), `fan_out_distribution` (uniform/poisson/zipf/normal/exact), and `orphan_policy` (`forbid`, `allow_n_percent`, `cascade_delete`), the composer has enough information to generate parent-then-children deterministically.

**Missingness mechanism** (MCAR / MAR / MNAR per Rubin 1976) is the single most-overlooked control in synthetic data. Real RCT and EHR data are usually MAR or MNAR, not MCAR; getting this wrong is the most common root cause of "synthetic data scored 95% on Gretel but the model trained on it failed in production." A first-class `null_policy.mechanism` field forces the contract author to make a choice.

**LLM directives** (`llm.token_budget_per_row`, `llm.batch_size`, `llm.output_format ∈ {csv, json, sql_insert, jsonl}`, `llm.refusal_policy`, `llm.do_not_invent[]`, `llm.content_safety`) are not in any data-contract standard because no data-contract standard was designed for LLM generation. They are mandatory here. `do_not_invent[]` is particularly important: it tells the LLM "do not synthesize values for these columns; use the values I will provide via the FK parent table." Without it, an LLM will happily hallucinate `customer_id = 'CUST-12345'` when the parent table has `customer_id = 'C-00000042'`.

### Section D — The complete reference `specs.md` template

```yaml
# =====================================================================
#  specs.md  —  DatasetContract for LLM-driven synthetic seed data
#  Grammar version: contract/v1.0
#  Validated by: contract-v1.schema.json (JSON Schema Draft 2020-12)
# =====================================================================
#
# Conventions:
#   * Keys are camelCase (matches ODCS v3.1).
#   * Custom keys start with x-  (matches OpenAPI 3.1, ODCS customProperties).
#   * Required fields are commented "REQUIRED"; everything else is optional.
#   * Enum values are listed in comments.
#   * No CDC / streaming / SLA fields — out of scope for seeding.
# ---------------------------------------------------------------------

# -------------------- 1. METADATA HEADER -----------------------------
apiVersion: contract/v1.0           # REQUIRED. Grammar version (semver).
kind: DatasetContract               # REQUIRED. Always "DatasetContract".
id: 8c5a9e3a-7d2f-4b8e-9a1c-5f3e8b2a6d4c   # REQUIRED. UUID v4. Stable across renames.
name: acme_health_emr_seed_v1       # REQUIRED. URL-safe slug, ^[a-z][a-z0-9_]{2,63}$.
version: 1.2.0                      # REQUIRED. Semver of THIS contract instance.
status: active                      # REQUIRED. draft | proposed | active | deprecated | retired
domain: healthcare                  # REQUIRED. Business domain (free-form, lowercase).
tenant: acme-health                 # Organization or BU.
description:
  purpose: |                        # REQUIRED. ≥ 20 chars.
    Provides synthetic seed data for the EMR core (patients, encounters,
    observations, medications) for development and CI environments. NOT
    suitable for ML training that requires realistic distribution fidelity
    of rare ICD-10 codes — see limitations.
  limitations: |
    Distribution of diagnoses is not real-world; rare-disease prevalence is
    inflated to ~3x to ensure non-empty test cases. No real PHI is used.
    Missingness mechanism is set to MAR (assumption); if real data is MNAR,
    downstream models may inherit bias.
  usage: |
    Dev environments, CI integration tests, demo dashboards, training LLM
    evaluators. Forbidden uses: clinical decision support, billing
    simulations, real-population analytics.
owner:
  name: Data Platform Team
  email: data-platform@acme-health.example.com
  slack: '#data-platform'
team:                               # ODCS RFC-0016 structure.
  name: emr-seed-wg
  members:
    - name: Asha Patel
      email: asha.patel@acme-health.example.com
      role: contract-owner          # contract-owner | reviewer | approver | contributor
    - name: Diego Ramirez
      email: diego.ramirez@acme-health.example.com
      role: approver
authoritativeDefinitions:
  - type: businessDefinition
    url: https://wiki.acme-health.example.com/emr-glossary
  - type: privacyStatement
    url: https://acme-health.example.com/privacy/synthetic-data-policy.pdf
tags: [seed-data, healthcare, hipaa, emr, dev-only]
changeLog:                          # Append-only; oldest first.
  - version: 1.0.0
    date: 2026-01-15
    author: asha.patel@acme-health.example.com
    summary: Initial contract.
    breaking: false
  - version: 1.1.0
    date: 2026-03-02
    author: diego.ramirez@acme-health.example.com
    summary: Added Medication table; introduced bitemporal periods on Patient.
    breaking: false
  - version: 1.2.0
    date: 2026-04-28
    author: asha.patel@acme-health.example.com
    summary: Tightened k-anonymity target from k≥3 to k≥5 per privacy review.
    breaking: false
lineage:
  upstream:
    - type: ddl
      url: ./schema/emr_v3.sql
      sha256: 3f5b7e9a2c8d1e4f6a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f
  downstream:
    - type: skills_md
      url: ./build/skills.md
    - type: manifest
      url: ./build/manifest.json

# -------------------- 2. SCHEMA REFERENCE ----------------------------
schema_reference:                   # REQUIRED.
  path: ./schema/emr_v3.sql         # REQUIRED. Path to canonical DDL file.
  sha256: 3f5b7e9a2c8d1e4f6a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f
  ddl_flavor: postgresql            # REQUIRED. postgresql | mysql | sqlserver | oracle | ansi
  ddl_version: '15'                 # PostgreSQL 15, MySQL 8.0, SQL Server 2022, Oracle 19c, etc.
  pinned_at: 2026-04-01T00:00:00Z   # When this SHA was last verified.
  search_path: [public, audit]      # Schemas inside the DDL file to consider.

# -------------------- 3. ENVIRONMENT / LOCALE ------------------------
environment:
  timezone: America/New_York        # IANA tz database; default for all date columns.
  default_locale: en_US             # Faker-style ISO-639-1_ISO-3166-1.
  currencies: [USD]                 # ISO 4217.
  languages: [en]                   # ISO 639-1.
  countries: [US]                   # ISO 3166-1 alpha-2.
  regulatory_regime: [HIPAA, US-State-CCPA]
  business_calendar: us_federal     # us_federal | uk_bank | none | <custom-id>
  holiday_calendar: us_federal_holidays_2026

# -------------------- 4. PRIVACY POSTURE -----------------------------
privacy:
  classification: restricted        # public | internal | confidential | restricted
  data_residency: [us-east-1, us-east-2]
  retention:
    period: P30D                    # ISO 8601 duration.
    purge_on_expiry: true
  disclosure_risk:
    k_anonymity: 5                  # Sweeney 2002.
    l_diversity: 3                  # Machanavajjhala et al. 2006.
    t_closeness: 0.2                # Li et al. 2007 (earth-mover's distance threshold).
  re_identification_budget:
    membership_inference_auc: 0.55  # Adversary AUC must stay below this.
    attribute_inference_auc: 0.60
  nist_functions: [Identify-P, Control-P, Protect-P]
  threat_model: |
    Adversary: curious internal developer with read access to seed DB.
    Out of scope: state-level adversary, side-channel attacks.
  pseudonymization_strategy: synthesis   # synthesis | tokenization | hashing | format-preserving-encryption
  leakage_tests:
    - membership_inference
    - attribute_inference
    - nearest_neighbor_distance     # Are any synthetic rows ≤ ε of a real row?

# -------------------- 5. TABLES (per-table specifications) -----------
tables:

  # ---- Table 1: patient ---------------------------------------------
  - name: patient                   # REQUIRED. Matches table in schema.sql.
    physical_name: emr.patient      # Schema-qualified.
    description: One row per patient. PHI-bearing.
    classification: restricted
    tags: [phi, dimension]
    row_volume:
      mode: absolute                # absolute | ratio | formula
      value: 10000                  # 10,000 patients.
    generation_order: 1             # Lower = earlier. Override topo sort.
    deduplication_keys: [mrn]       # Logical keys for dedup before insert.
    primary_key: [patient_id]
    columns:
      - name: patient_id
        physical_type: UUID
        logical_type: string
        semantic_type: uuid
        required: true
        unique: true
        generator:
          provider: faker
          method: uuid4
        pii:
          classification: restricted
          hipaa_identifier: other_unique_id   # 18th HIPAA identifier.
          gdpr_special_category: null
          presidio_entity: null
          masking_strategy: synthesize        # synthesize|redact|hash|tokenize|format-preserve
        tags: [pk]

      - name: mrn
        physical_type: VARCHAR(16)
        logical_type: string
        semantic_type: medical_record_number
        required: true
        unique: true
        regex: '^MRN-[0-9]{10}$'
        generator:
          provider: regex
          pattern: 'MRN-[0-9]{10}'
        pii:
          classification: restricted
          hipaa_identifier: medical_record_number
          presidio_entity: US_NPI
          masking_strategy: synthesize

      - name: first_name
        physical_type: VARCHAR(64)
        logical_type: string
        semantic_type: person_first_name
        required: true
        generator:
          provider: faker
          method: first_name
          locale: en_US
          use_weighting: true
        pii:
          classification: restricted
          hipaa_identifier: name
          presidio_entity: PERSON
          masking_strategy: synthesize

      - name: birth_date
        physical_type: DATE
        logical_type: date
        semantic_type: birth_date
        required: true
        distribution:
          family: uniform_date
          min: 1935-01-01
          max: 2025-12-31
        generator:
          provider: faker
          method: date_between
        pii:
          classification: restricted
          hipaa_identifier: date_element
          masking_strategy: shift_dates_by_consistent_offset_per_subject

      - name: zip3
        physical_type: CHAR(3)
        logical_type: string
        description: First 3 digits of US ZIP. HIPAA Safe Harbor truncation.
        required: true
        regex: '^[0-9]{3}$'
        forbidden_values: ["036","059","063","102","203","556","692","790","821",
                            "823","830","831","878","879","884","890","893"]   # 3-digit ZIPs ≤20k pop.
        generator:
          provider: faker
          method: postcode_in_state
          locale: en_US
          post_process: substring_0_3
        pii:
          classification: restricted
          hipaa_identifier: geo_subdivision

      - name: ssn
        physical_type: CHAR(11)
        logical_type: string
        required: false
        null_rate: 1.0                # NEVER populate SSN in seed data.
        generator: { provider: literal, value: null }
        pii:
          classification: restricted
          hipaa_identifier: ssn
          presidio_entity: US_SSN
          masking_strategy: redact

      - name: created_at
        physical_type: TIMESTAMP WITH TIME ZONE
        logical_type: timestamp
        semantic_type: audit_created_at
        required: true
        generator:
          provider: faker
          method: date_time_between
          start_date: '-2y'
          end_date: 'now'

      - name: updated_at
        physical_type: TIMESTAMP WITH TIME ZONE
        logical_type: timestamp
        semantic_type: audit_updated_at
        required: true
        derived_from:
          expression: "GREATEST(created_at, NOW() - INTERVAL '30 days')"

  # ---- Table 2: encounter -------------------------------------------
  - name: encounter
    description: One row per clinical encounter. FK to patient.
    row_volume:
      mode: ratio
      multiplier_of: patient
      value: 4.5                    # ~4.5 encounters per patient.
      distribution: { family: poisson, lambda: 4.5 }
    generation_order: 2
    primary_key: [encounter_id]
    columns:
      - { name: encounter_id, physical_type: UUID, logical_type: string,
          required: true, unique: true,
          generator: { provider: faker, method: uuid4 } }
      - { name: patient_id, physical_type: UUID, logical_type: string,
          required: true,
          generator: { provider: foreign_key, source: patient.patient_id } }
      - { name: encounter_start, physical_type: TIMESTAMPTZ, logical_type: timestamp,
          required: true,
          distribution: { family: uniform_date, min: '2024-01-01', max: '2026-04-30' } }
      - { name: encounter_end, physical_type: TIMESTAMPTZ, logical_type: timestamp,
          required: true,
          derived_from:
            expression: "encounter_start + (random_minutes() * INTERVAL '1 minute')"
            param_distribution: { family: lognormal, mu: 3.5, sigma: 0.8 }
            constraint: "encounter_end > encounter_start" }

  # ---- Table 3: patient_history (bitemporal) ------------------------
  - name: patient_history
    description: |
      Bitemporal history of patient demographics. SQL:2011
      system-versioned application-time period table.
    row_volume:
      mode: ratio
      multiplier_of: patient
      value: 1.8
    generation_order: 3
    temporal:
      type: bitemporal              # none | system_versioned | application_time | bitemporal
      system_time:
        start_column: row_start
        end_column: row_end
      valid_time:
        start_column: effective_from
        end_column: effective_to
      scd_type: type_2              # type_0 .. type_7 (Kimball).
      monotonicity: strict          # row_start strictly increases per natural key.
    primary_key: [patient_id, row_start]
    columns:
      - { name: patient_id, physical_type: UUID,
          generator: { provider: foreign_key, source: patient.patient_id } }
      - { name: effective_from, physical_type: DATE, required: true }
      - { name: effective_to,   physical_type: DATE, required: true }
      - { name: row_start, physical_type: TIMESTAMPTZ, required: true }
      - { name: row_end,   physical_type: TIMESTAMPTZ, required: true }

# -------------------- 6. RELATIONSHIPS (multi-table FK) --------------
relationships:
  - name: encounter_to_patient
    type: foreignKey                # foreignKey | one_to_one | many_to_many
    cardinality: N:1                # 1:1 | 1:N | N:1 | M:N
    from: { table: encounter, columns: [patient_id] }
    to:   { table: patient,   columns: [patient_id] }
    fan_out:
      mean: 4.5
      distribution: poisson         # uniform | poisson | zipf | normal | exact
      min: 0
      max: 50
    orphan_policy: forbid           # forbid | allow_n_percent | cascade_delete
    on_delete: cascade
    on_update: cascade

  - name: patient_history_to_patient
    type: foreignKey
    cardinality: N:1
    from: { table: patient_history, columns: [patient_id] }
    to:   { table: patient,         columns: [patient_id] }
    fan_out: { mean: 1.8, distribution: poisson, min: 1 }
    orphan_policy: forbid

# -------------------- 7. BUSINESS RULES / INVARIANTS -----------------
business_rules:
  - id: BR-001
    description: encounter_end must be after encounter_start.
    expression: "encounter.encounter_end > encounter.encounter_start"
    severity: block
    sql_check_mirror: |
      ALTER TABLE encounter ADD CONSTRAINT chk_encounter_dates
      CHECK (encounter_end > encounter_start);
  - id: BR-002
    description: A patient cannot have overlapping bitemporal history rows.
    expression: |
      NOT EXISTS (
        SELECT 1 FROM patient_history a JOIN patient_history b
        ON a.patient_id = b.patient_id AND a.row_start <> b.row_start
        WHERE a.effective_from < b.effective_to
          AND b.effective_from < a.effective_to
      )
    severity: error
  - id: BR-003
    description: At least 60% of patients should have ≥1 encounter (realism).
    expression: |
      (SELECT COUNT(DISTINCT patient_id) FROM encounter)::float
      / (SELECT COUNT(*) FROM patient) >= 0.60
    severity: warn

# -------------------- 8. DISTRIBUTIONS / NULL POLICY -----------------
distributions:                      # Global defaults; per-column overrides win.
  numeric_default:     { family: normal,           mu: 0,  sigma: 1 }
  categorical_default: { family: weighted_choice }
  text_default:        { family: zipf,             s: 1.07 }

null_policy:
  default_null_rate: 0.0
  mechanism: MAR                    # MCAR | MAR | MNAR
  per_column:
    - { table: patient, column: ssn,         rate: 1.0,  mechanism: MNAR }
    - { table: patient, column: middle_name, rate: 0.30, mechanism: MCAR }

outlier_policy:
  default_rate: 0.005               # 0.5% outliers in numeric columns.
  detection_method: iqr_3           # iqr_3 | z_score_3 | none

# -------------------- 9. VALIDATION / QUALITY GATES ------------------
validation:
  row_count_tolerance: 0.05         # ±5% of declared volume.
  expectations:
    - { id: EX-001, type: expect_column_values_to_not_be_null,
        table: patient, column: patient_id, severity: block }
    - { id: EX-002, type: expect_compound_columns_to_be_unique,
        table: patient_history, columns: [patient_id, row_start], severity: block }
    - { id: EX-003, type: expect_column_kl_divergence_to_be_less_than,
        table: patient, column: birth_date,
        reference_distribution: us_population_2020, threshold: 0.15, severity: warn }
    - { id: EX-004, type: expect_foreign_key_integrity,
        from: encounter.patient_id, to: patient.patient_id, severity: block }
    - { id: EX-005, type: expect_column_value_lengths_to_be_between,
        table: patient, column: mrn, min: 14, max: 14, severity: error }
  fidelity_metrics:                 # Gretel SQS-style sub-metrics.
    - { name: column_distribution_stability, threshold: 0.85, severity: warn }
    - { name: column_correlation_stability,  threshold: 0.80, severity: warn }
    - { name: deep_structure_stability,      threshold: 0.75, severity: warn }
  ks_test_thresholds:
    default_p_value: 0.01           # KS test fails if p < 0.01.
  custom_assertions:
    - id: CA-001
      sql: |
        SELECT COUNT(*) AS n FROM patient WHERE birth_date > CURRENT_DATE
      expected: { equals: 0 }
      severity: block

# -------------------- 10. LLM-SPECIFIC DIRECTIVES --------------------
llm:
  preferred_model: claude-sonnet-4.5    # Hint; composer may override.
  token_budget_per_row: 250
  batch_size: 100
  output_format: jsonl                  # csv | json | jsonl | sql_insert
  refusal_handling:
    on_refusal: skip_and_log            # skip_and_log | retry_with_safer_prompt | abort
    max_retries: 3
  content_safety:
    block_categories: [violence, self_harm, csam, hate_speech]
    pii_invention_policy: forbid        # forbid | allow_for_obvious_synthetic_only
  do_not_invent:                        # Columns the LLM MUST take from FK parent.
    - encounter.patient_id
    - patient_history.patient_id
  must_use_provided_values:
    - { table: patient, column: zip3, source: enum }
  prompt_hints:
    realism_target: high                # low | medium | high
    domain_voice: clinical_us_english
    avoid_phrases: ["test patient", "John Doe", "Jane Doe", "Lorem ipsum"]
  token_efficiency:
    omit_redundant_columns: true        # If derivable, do not ask LLM to generate.
    use_shortest_legal_format: true

# -------------------- 11. REPRODUCIBILITY ----------------------------
reproducibility:
  seed_policy: fixed                    # fixed | per_run | per_table
  seed: 1337                            # 64-bit unsigned int.
  deterministic: true
  idempotency:
    hash_inputs:
      - schema_reference.sha256
      - apiVersion
      - version
      - reproducibility.seed
    expected_manifest_sha256: null      # Set by composer on first build.

# -------------------- 12. PROVENANCE ---------------------------------
provenance:
  source_of_truth: ./schema/emr_v3.sql
  contributors:
    - { name: Asha Patel,    role: author }
    - { name: Diego Ramirez, role: reviewer }
    - { name: Privacy Office, role: approver, approved_at: 2026-04-15 }
  signoff_required: true
  approvals:
    - { approver: Privacy Office,        date: 2026-04-15, scope: privacy }
    - { approver: Architecture Review,   date: 2026-04-20, scope: schema }
  build_artifact:
    skills_md_path: ./build/skills.md
    manifest_path:  ./build/manifest.json
    generated_data_path: ./build/seed/

# -------------------- 13. EXTENSIONS (x-*) ---------------------------
x-acme-cost-budget:
  llm_dollars_per_build: 5.00
  fail_above: 8.00
x-acme-jira-ticket: DATA-4711
```

### Section E — Companion `contract-v1.schema.json` (sketch)

This is the JSON Schema Draft 2020-12 that gates the YAML in CI. Truncated from a fully-expanded ~1,200 line file but covers the critical structure, enums, and required fields.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://acme.example.com/contracts/contract-v1.schema.json",
  "title": "DatasetContract for LLM-driven synthetic seed data",
  "type": "object",
  "required": ["apiVersion","kind","id","name","version","status","domain",
               "description","schema_reference","tables"],
  "unevaluatedProperties": false,
  "properties": {
    "apiVersion": { "const": "contract/v1.0" },
    "kind":       { "const": "DatasetContract" },
    "id":         { "type": "string", "format": "uuid" },
    "name":       { "type": "string", "pattern": "^[a-z][a-z0-9_]{2,63}$" },
    "version":    { "type": "string", "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+(-[A-Za-z0-9.-]+)?$" },
    "status":     { "enum": ["draft","proposed","active","deprecated","retired"] },
    "domain":     { "type": "string" },
    "tenant":     { "type": "string" },
    "description": {
      "type": "object",
      "required": ["purpose"],
      "properties": {
        "purpose":     { "type": "string", "minLength": 20 },
        "limitations": { "type": ["string","null"] },
        "usage":       { "type": ["string","null"] }
      }
    },
    "owner":   { "$ref": "#/$defs/Owner" },
    "team":    { "$ref": "#/$defs/Team" },
    "tags":    { "type": "array", "items": { "type": "string" } },
    "changeLog": { "type": "array", "items": { "$ref": "#/$defs/ChangeLogEntry" } },
    "lineage":  { "$ref": "#/$defs/Lineage" },

    "schema_reference": {
      "type": "object",
      "required": ["path","sha256","ddl_flavor"],
      "properties": {
        "path":        { "type": "string" },
        "sha256":      { "type": "string", "pattern": "^[a-f0-9]{64}$" },
        "ddl_flavor":  { "enum": ["postgresql","mysql","sqlserver","oracle","ansi"] },
        "ddl_version": { "type": "string" },
        "pinned_at":   { "type": "string", "format": "date-time" },
        "search_path": { "type": "array", "items": { "type": "string" } }
      },
      "unevaluatedProperties": false
    },

    "environment": {
      "type": "object",
      "properties": {
        "timezone":          { "type": "string" },
        "default_locale":    { "type": "string", "pattern": "^[a-z]{2}_[A-Z]{2}$" },
        "currencies":        { "type": "array",
                                "items": { "type": "string", "pattern": "^[A-Z]{3}$" } },
        "regulatory_regime": { "type": "array",
                                "items": { "enum": ["HIPAA","GDPR","CCPA","US-State-CCPA",
                                                    "PCI-DSS","SOX","GLBA","PIPEDA","LGPD","none"] } }
      }
    },

    "privacy": {
      "type": "object",
      "properties": {
        "classification":  { "enum": ["public","internal","confidential","restricted"] },
        "data_residency":  { "type": "array", "items": { "type": "string" } },
        "disclosure_risk": {
          "type": "object",
          "properties": {
            "k_anonymity":  { "type": "integer", "minimum": 1 },
            "l_diversity":  { "type": "integer", "minimum": 1 },
            "t_closeness":  { "type": "number",  "minimum": 0, "maximum": 1 }
          }
        },
        "nist_functions": {
          "type": "array",
          "items": { "enum": ["Identify-P","Govern-P","Control-P","Communicate-P","Protect-P"] }
        },
        "pseudonymization_strategy": {
          "enum": ["synthesis","tokenization","hashing","format-preserving-encryption"]
        }
      }
    },

    "tables": { "type": "array", "minItems": 1, "items": { "$ref": "#/$defs/Table" } },

    "relationships":   { "type": "array", "items": { "$ref": "#/$defs/Relationship" } },
    "business_rules":  { "type": "array", "items": { "$ref": "#/$defs/BusinessRule" } },
    "distributions":   { "$ref": "#/$defs/Distributions" },
    "null_policy":     { "$ref": "#/$defs/NullPolicy" },
    "validation":      { "$ref": "#/$defs/Validation" },
    "llm":             { "$ref": "#/$defs/LLMDirectives" },
    "reproducibility": { "$ref": "#/$defs/Reproducibility" },
    "provenance":      { "$ref": "#/$defs/Provenance" }
  },
  "patternProperties": { "^x-": { } },

  "$defs": {

    "Table": {
      "type": "object",
      "required": ["name","row_volume","columns"],
      "properties": {
        "name":              { "type": "string" },
        "physical_name":     { "type": "string" },
        "description":       { "type": "string" },
        "classification":    { "enum": ["public","internal","confidential","restricted"] },
        "tags":              { "type": "array", "items": { "type": "string" } },
        "row_volume":        { "$ref": "#/$defs/RowVolume" },
        "generation_order":  { "type": "integer", "minimum": 0 },
        "deduplication_keys":{ "type": "array", "items": { "type": "string" } },
        "primary_key":       { "type": "array", "items": { "type": "string" }, "minItems": 1 },
        "temporal":          { "$ref": "#/$defs/Temporal" },
        "columns":           { "type": "array", "minItems": 1,
                                "items": { "$ref": "#/$defs/Column" } }
      },
      "unevaluatedProperties": false
    },

    "RowVolume": {
      "type": "object",
      "required": ["mode"],
      "oneOf": [
        { "properties": { "mode": { "const": "absolute" },
                          "value": { "type": "integer", "minimum": 0 } },
          "required": ["mode","value"] },
        { "properties": { "mode": { "const": "ratio" },
                          "multiplier_of": { "type": "string" },
                          "value": { "type": "number", "minimum": 0 },
                          "distribution": { "$ref": "#/$defs/Distribution" } },
          "required": ["mode","multiplier_of","value"] },
        { "properties": { "mode": { "const": "formula" },
                          "expression": { "type": "string" } },
          "required": ["mode","expression"] }
      ]
    },

    "Column": {
      "type": "object",
      "required": ["name","physical_type","logical_type"],
      "properties": {
        "name":           { "type": "string" },
        "physical_type":  { "type": "string" },
        "logical_type":   { "enum": ["string","integer","number","boolean","date","time",
                                      "timestamp","object","array"] },
        "semantic_type":  { "type": "string" },
        "required":       { "type": "boolean" },
        "unique":         { "type": "boolean" },
        "regex":          { "type": "string" },
        "null_rate":      { "type": "number", "minimum": 0, "maximum": 1 },
        "allowed_values": { "type": "array" },
        "forbidden_values":{ "type": "array" },
        "distribution":   { "$ref": "#/$defs/Distribution" },
        "generator":      { "$ref": "#/$defs/Generator" },
        "derived_from":   { "$ref": "#/$defs/DerivedFrom" },
        "pii":            { "$ref": "#/$defs/PII" },
        "tags":           { "type": "array", "items": { "type": "string" } }
      },
      "unevaluatedProperties": false
    },

    "Distribution": {
      "type": "object",
      "required": ["family"],
      "properties": {
        "family": { "enum": ["uniform","uniform_int","uniform_date",
                              "normal","lognormal","exponential","pareto",
                              "zipf","poisson","weighted_choice","categorical","custom"] }
      },
      "additionalProperties": true
    },

    "Generator": {
      "type": "object",
      "required": ["provider"],
      "properties": {
        "provider": { "enum": ["faker","mimesis","sdv","regex","literal",
                                "foreign_key","sql","llm"] },
        "method":   { "type": "string" },
        "locale":   { "type": "string" },
        "pattern":  { "type": "string" },
        "value":    { },
        "source":   { "type": "string" },
        "use_weighting": { "type": "boolean" }
      }
    },

    "PII": {
      "type": "object",
      "properties": {
        "classification":    { "enum": ["public","internal","confidential","restricted"] },
        "hipaa_identifier":  { "enum": [
            "name","geo_subdivision","date_element","phone_number","fax_number",
            "email_address","ssn","medical_record_number","health_plan_beneficiary_number",
            "account_number","certificate_or_license_number","vehicle_identifier",
            "device_identifier","url","ip_address","biometric_identifier",
            "full_face_photo","other_unique_id"] },
        "gdpr_special_category": { "enum": [
            "racial_or_ethnic_origin","political_opinions","religious_or_philosophical_beliefs",
            "trade_union_membership","genetic_data","biometric_data_for_identification",
            "health_data","sex_life_or_sexual_orientation"] },
        "presidio_entity":   { "type": "string" },
        "masking_strategy":  { "enum": ["synthesize","redact","hash","tokenize",
                                          "format-preserve",
                                          "shift_dates_by_consistent_offset_per_subject"] }
      }
    },

    "Temporal": {
      "type": "object",
      "required": ["type"],
      "properties": {
        "type": { "enum": ["none","system_versioned","application_time","bitemporal"] },
        "system_time": { "type": "object",
                          "properties": { "start_column": { "type": "string" },
                                          "end_column":   { "type": "string" } } },
        "valid_time":  { "type": "object",
                          "properties": { "start_column": { "type": "string" },
                                          "end_column":   { "type": "string" } } },
        "scd_type": { "enum": ["type_0","type_1","type_2","type_3",
                                "type_4","type_5","type_6","type_7"] },
        "monotonicity": { "enum": ["strict","non_strict","none"] }
      }
    },

    "Relationship": {
      "type": "object",
      "required": ["name","type","from","to","cardinality"],
      "properties": {
        "name":        { "type": "string" },
        "type":        { "enum": ["foreignKey","one_to_one","many_to_many"] },
        "cardinality": { "enum": ["1:1","1:N","N:1","M:N"] },
        "from": { "type": "object", "required": ["table","columns"],
                  "properties": { "table": { "type": "string" },
                                  "columns": { "type": "array",
                                                "items": { "type": "string" } } } },
        "to":   { "type": "object", "required": ["table","columns"],
                  "properties": { "table": { "type": "string" },
                                  "columns": { "type": "array",
                                                "items": { "type": "string" } } } },
        "fan_out": {
          "type": "object",
          "properties": {
            "mean":         { "type": "number", "minimum": 0 },
            "distribution": { "enum": ["uniform","poisson","zipf","normal","exact"] },
            "min":          { "type": "integer", "minimum": 0 },
            "max":          { "type": "integer", "minimum": 0 }
          }
        },
        "orphan_policy": { "enum": ["forbid","allow_n_percent","cascade_delete"] },
        "on_delete":     { "enum": ["cascade","restrict","set_null","no_action"] },
        "on_update":     { "enum": ["cascade","restrict","set_null","no_action"] }
      }
    },

    "NullPolicy": {
      "type": "object",
      "properties": {
        "default_null_rate": { "type": "number", "minimum": 0, "maximum": 1 },
        "mechanism":         { "enum": ["MCAR","MAR","MNAR"] },
        "per_column": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["table","column","rate"],
            "properties": {
              "table":     { "type": "string" },
              "column":    { "type": "string" },
              "rate":      { "type": "number", "minimum": 0, "maximum": 1 },
              "mechanism": { "enum": ["MCAR","MAR","MNAR"] }
            }
          }
        }
      }
    },

    "Validation": {
      "type": "object",
      "properties": {
        "row_count_tolerance": { "type": "number", "minimum": 0, "maximum": 1 },
        "expectations": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["id","type","severity"],
            "properties": {
              "id":       { "type": "string" },
              "type":     { "type": "string" },
              "severity": { "enum": ["warn","error","block"] }
            }
          }
        }
      }
    },

    "LLMDirectives": {
      "type": "object",
      "properties": {
        "preferred_model":      { "type": "string" },
        "token_budget_per_row": { "type": "integer", "minimum": 1 },
        "batch_size":           { "type": "integer", "minimum": 1 },
        "output_format":        { "enum": ["csv","json","jsonl","sql_insert"] },
        "refusal_handling": {
          "type": "object",
          "properties": {
            "on_refusal":  { "enum": ["skip_and_log","retry_with_safer_prompt","abort"] },
            "max_retries": { "type": "integer", "minimum": 0 }
          }
        },
        "do_not_invent": { "type": "array", "items": { "type": "string" } }
      }
    },

    "Reproducibility": {
      "type": "object",
      "required": ["seed_policy","deterministic"],
      "properties": {
        "seed_policy":   { "enum": ["fixed","per_run","per_table"] },
        "seed":          { "type": "integer", "minimum": 0 },
        "deterministic": { "type": "boolean" }
      }
    },

    "Owner": {
      "type": "object",
      "required": ["name","email"],
      "properties": {
        "name":  { "type": "string" },
        "email": { "type": "string", "format": "email" },
        "slack": { "type": "string" }
      }
    },

    "Team":          { "type": "object" },
    "ChangeLogEntry":{ "type": "object" },
    "Lineage":       { "type": "object" },
    "BusinessRule":  { "type": "object" },
    "Distributions": { "type": "object" },
    "DerivedFrom":   { "type": "object" },
    "Provenance":    { "type": "object" }
  }
}
```

Key design decisions in the JSON Schema:

1. `"unevaluatedProperties": false` at the root and on all major sub-objects (borrowed from ODCS v3.1's stricter schema). Prevents typos like `relationship` (singular) from silently being ignored.
2. `"patternProperties": { "^x-": {} }` at the root — explicitly allows OpenAPI-style extensions while still being strict everywhere else.
3. `oneOf` on `RowVolume` enforces that `mode: absolute` requires `value`, `mode: ratio` requires `multiplier_of` and `value`, and `mode: formula` requires `expression`.
4. Enums for every taxonomy — HIPAA identifiers, GDPR special categories, SCD types, NIST functions, masking strategies, severities. This is what makes the file machine-checkable.
5. `$defs` for every non-trivial sub-object — keeps the top level readable.

---

## Recommendations

### Stage 1 — Adopt this template as-is in `/docs/CONTRACT_GUIDE.md` (Day 1–7)

1. Copy the YAML template above into `templates/specs.template.md` in the tool repo.
2. Copy the JSON Schema sketch into `schemas/contract-v1.schema.json` and complete the truncated `$defs` (`Team`, `ChangeLogEntry`, `Lineage`, `BusinessRule`, `Distributions`, `DerivedFrom`, `Provenance`) by following the same patterns.
3. Add a CI gate using `ajv` (Draft 2020-12 compliant) or `python-jsonschema` ≥4.0.0 (partial Draft 2020-12 support from v4.0.0; full reference-resolution compliance from v4.18.0 via the new `referencing` library; current stable release v4.26.0): `ajv validate -s schemas/contract-v1.schema.json -d projects/*/specs.md --strict --all-errors --spec=draft2020`.
4. Wire the gate to fail the PR build if validation fails. **Threshold to change:** if the false-positive rate of the schema gate exceeds ~5% of valid PRs in the first month, loosen `unevaluatedProperties` to `true` on the leaf objects only.

### Stage 2 — Build the composer to consume this exact grammar (Day 8–30)

1. The composer reads `specs.md`, performs a topological sort over `relationships[]` (use `generation_order` only as a tiebreaker), and emits a per-table generation plan into `skills.md`.
2. The composer should refuse to build if `reproducibility.deterministic: true` and `schema_reference.sha256` does not match the actual SHA of the file at the path. **Threshold:** if more than 10% of builds break on this check, the team is bypassing the contract — investigate.
3. The composer should map `pii.hipaa_identifier` and `pii.gdpr_special_category` into automatic `do_not_log` directives in the LLM prompt (defense in depth).

### Stage 3 — Run a real pilot (Day 30–60)

1. Pick one project (healthcare or banking, per the user's domain). Author its `specs.md`. Generate seed data. Compare distribution stability against real (de-identified) data using **SDMetrics** (github.com/sdv-dev/SDMetrics, MIT-licensed, maintained by DataCebo) — it is model-agnostic and provides Column Distribution Stability, Column Pair Trends, and KS-test suites that mirror Gretel's SQS report.
2. **Threshold to change template:** if the column-distribution-stability score is < 0.80 across more than 20% of columns, the `distributions:` defaults are wrong for that domain — add a `distribution_profile:` field that lets projects pick `healthcare`, `banking`, `retail`, `government` defaults, and re-run.

### Stage 4 — Promote selectively (Day 60+)

1. Add `x-` extensions cautiously. **Rule:** every `x-` extension that survives 90 days and is used in ≥3 projects should be promoted into the core grammar in v1.1.
2. **Bump grammar to v1.1** once you have ≥3 production users. **Bump to v2.0** only on a breaking change (e.g., renaming `relationships` → `references`, or moving `pii` out of column).

### Anti-recommendations (things NOT to do)

- **Do not** import the full ODCS `servers:`, `slaProperties:`, or `pricing:` sections. Out of scope for seeding; ~30% file noise.
- **Do not** allow free-form Markdown in critical fields. Free-form YAML strings are fine for `description.purpose` but never for `pii.hipaa_identifier` or `temporal.scd_type` — those must be enums.
- **Do not** version the contract grammar with the project. Grammar = `apiVersion: contract/v1.0` (one source of truth, evolves slowly). Project = `version: 1.2.0` (evolves often).
- **Do not** put generation logic in the contract. The contract DECLARES intent; the composer IMPLEMENTS it. If you find yourself writing a Python lambda inside the YAML, that is a smell.

---

## Caveats

- **ODCS v3.1.0 is at Incubation level under LF AI & Data** ("Bitol is a Linux Foundation AI & Data Incubation project licensed under the Apache 2.0 license"). The standard may evolve; the `relationships:` syntax is brand-new (RFC-0023). If you depend on tooling that supports only v3.0.x, you must use `customProperties` for relationships instead. Pin to v3.1.0 explicitly in your README.
- **HIPAA Safe Harbor's 18 identifiers are stable but not exhaustive.** The 18th catch-all identifier ("any other unique identifying number, characteristic, or code") covers everything the first 17 miss. Real-world expert determination often catches things Safe Harbor does not (e.g., ZIP+4 inferred from address blocks, free-text notes mentioning rare conditions). The `pii` block is a *floor*, not a *ceiling*.
- **GDPR's "special categories" under Article 9 are not the same as "personal data" under Article 4.** The latter is much broader — IP addresses, online identifiers, device IDs are all personal data even though they are not in the special-category list. Mark them via `pii.classification: restricted` and `pii.presidio_entity` rather than `gdpr_special_category`.
- **The five Gretel SQS sub-metrics are proprietary to Gretel.** The names (Column Distribution Stability via Jensen-Shannon Distance, Deep Structure Stability via Principal Component Analysis, Column Correlation Stability, Text Structure Similarity, Text Semantic Similarity) and exact weights are documented but the implementation is not open-source. Equivalent metrics exist in SDMetrics, Synthcity, and YData Quality. Treat them as a vocabulary, not a binding API.
- **k-anonymity, l-diversity, and t-closeness are well-defined privacy *targets*, not generation primitives.** Setting `k_anonymity: 5` does not by itself produce 5-anonymous data; the composer must enforce it (typically via post-hoc generalization/suppression). State the target; verify with a tool like ARX or Python `pycanon`. Do not assume the LLM will hit it.
- **MAR vs MNAR cannot be empirically distinguished from a single dataset.** Setting `null_policy.mechanism: MAR` is a *modelling assumption*, not a fact. If the real data is MNAR and you generate as MAR, downstream models will be biased. Document the assumption in `description.limitations`.
- **The `do_not_invent[]` field depends on the LLM honoring it.** Frontier models honor explicit "use this exact value" instructions ~99% of the time at temperature ≤ 0.3, but not 100%. The validation gate (`expect_foreign_key_integrity`) is the safety net. **Threshold:** if FK integrity fails on > 0.5% of rows in production runs, increase prompt explicitness or drop to a deterministic FK-only generator for that column.
- **SQL:2011 bitemporal support is uneven across RDBMS.** PostgreSQL has no native `PERIOD FOR SYSTEM_TIME` (use the `temporal_tables` extension or implement manually); MySQL has none; SQL Server has system-versioned temporal tables since 2016 but no application-time periods; Oracle 12c+ has Flashback Data Archive (close but not identical); MariaDB 10.3+ supports both per the SQL:2011 spec. The contract's `temporal:` block declares *intent*; the composer must translate to whatever the target DDL supports.
- **No standard exists for the LLM directives block.** This is genuinely novel territory. The fields proposed (`token_budget_per_row`, `do_not_invent`, `refusal_handling`, `content_safety`) are inferred from the OpenAI / Anthropic / Mistral API surfaces and from emerging practice in tools like Faker-LLM, Gretel Navigator, and LangChain output parsers. Expect this section to churn the most across grammar versions; treat it as v0.x stability for the first six months.
- **Long files are a real failure mode.** A `specs.md` for a 200-table EMR system is ~5,000 lines. Mitigate by allowing `$ref:` to external YAML fragments (JSON Schema permits it; ODCS allows authoritativeDefinitions URIs). Recommended Stage 4 enhancement: split per-table column specs into `tables/<table_name>.yml` files referenced via `$ref` from the main `specs.md`.
- **Speculative content in this guide.** The CI thresholds (5% FP, 10% build break, 0.5% FK failure, 20% column drift, 0.80 stability) are reasonable defaults but not validated against your production data. Treat them as starting points; tune in Stage 3.