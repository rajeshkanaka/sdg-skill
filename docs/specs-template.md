# specs.md

> **Template revision:** 2026-05-07 (post-Phase-E reconciliation) · **Schema version:** `sdg-skill.io/v1`
>
> **AIM:** *one template that works across domains, with every field validated by the same JSON Schema.*

---

## What this file is

A universal, fill-in `specs.md` template that pairs with any project's `schema.sql`. Fill in the slots, value ranges, enum lists, distributions, and inter-column rules, then hand `schema.sql + specs.md` to the tool. The tool composes `skills.md`, the LLM-facing prompt artifact that drives a language model to produce realistic seed data, one CSV per table.

The format is identical for every team. Only **values** are filled in. **Keys** are never invented. That discipline is what stops every team from inventing its own dialect.

This template documents only fields the canonical schema accepts today. The list of *planned but not-yet-shipped* fields lives in [`reportcard.md`](../reportcard.md) ("Path B+ → A−"). A round-trip test (`tests/unit/test_template_round_trips.py`) keeps the YAML block below in lockstep with `schemas/contract-v1.schema.json`.

For a worked, schema-validated example, see **[`examples/delta-astra/expected-specs.md`](../examples/delta-astra/expected-specs.md)** — the canonical reference; it is regenerated from the CLI on every change.

## The 4-step flow

1. **Copy** this file into the project root, beside `schema.sql`.
2. **Fill** every `<placeholder>`. Delete any optional blocks that are not needed.
3. **Check** with the JSON Schema validator (or via an editor that reads the `# yaml-language-server` line).
4. **Run** the tool. It composes `skills.md`; a language model then produces one output file per listed table.

---

## The fill-in template

```yaml
# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json

# === REQUIRED: identity ===
apiVersion: sdg-skill.io/v1            # only this value is allowed in v1
kind: DatasetContract                  # only this value is allowed in v1

# === REQUIRED: ownership ===
metadata:
  name: <dataset-name>                 # required; lowercase letters, digits, dashes
  description: |                       # required; one paragraph; the language model reads this
    Describe what this dataset is, who consumes it, and any compliance rules.
  owner: <team-or-user-handle>         # required; who to call when data looks wrong
  labels:                              # optional; free-form tags for dashboards
    project: <project-id>
    compliance: <hipaa|pci|sox|none>

# === REQUIRED: domain packs ===
# Each line loads that pack's catalog of generators, validators, and reference sets.
requires:
  <pack-name>: "^1.0.0"                # at least one entry; canonical packs: india | medical | trading | real_estate | image; semver: ^x.y.z, ~x.y.z, or exact

# === REQUIRED: the body ===
spec:
  schema_reference:
    path: ./schema.sql                 # required; relative path to the DDL
    sha256: 3f5b7e9a2c8d1e4f6a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f   # required; 64 lowercase hex; run `sha256sum schema.sql`
    ddl_flavor: postgresql             # required; postgresql | mysql | sqlserver | oracle | ansi
    ddl_version: PostgreSQL 16.1       # OPTIONAL; vendor-supplied version string
    pinned_at: '2026-05-07T08:30:00Z'  # OPTIONAL; ISO-8601 timestamp the pin was created

  # --- OPTIONAL: defaults applied to every column unless overridden ---
  defaults:
    locale: <en-IN|en-US|...>          # ISO locale
    currency: <INR|USD|EUR|...>        # ISO 4217; only when money columns exist
    units:
      money:    { currency: INR, scale: paise }   # paise=integer; rupees=decimal
      area:     { unit: sq_ft }                   # sq_ft | sq_m | acre | hectare
      mass:     { unit: kg }                      # kg | g | lb | oz
      distance: { unit: m }                       # km | mi | m | ft
    date_window: ["2024-01-01", "2025-12-31"]
    null_rate: 0.02                    # default Pr(NULL) on nullable columns
    pii_policy: synthetic              # synthetic | redacted | none-allowed; per-column `pii.policy` overrides

  # --- OPTIONAL: missingness mechanism (Rubin 1976) ---
  null_policy:
    default_null_rate: 0.05            # OPTIONAL; 0..1; applies to every nullable column
    mechanism: MAR                     # OPTIONAL; MCAR | MAR | MNAR
    per_column:                        # OPTIONAL; per-column overrides for default rate / mechanism
      - table: <tblYourTable>
        column: <col_name>
        rate: 0.3
        mechanism: MNAR                # OPTIONAL on each entry

  # --- OPTIONAL: directives passed to the data-generating language model ---
  llm:
    preferred_model: claude-sonnet-4-6 # OPTIONAL; free-form; the runner is the source of truth on availability
    token_budget_per_row: 250          # OPTIONAL; positive integer
    batch_size: 32                     # OPTIONAL; positive integer
    output_format: jsonl               # OPTIONAL; csv | json | jsonl | sql_insert
    refusal_handling:                  # OPTIONAL; what to do if the model refuses a row
      on_refusal: skip_and_log         # skip_and_log | retry_with_safer_prompt | abort
      max_retries: 2                   # non-negative integer
    content_safety:                    # OPTIONAL
      block_categories: [violence, self_harm]   # any of: violence | self_harm | csam | hate_speech | weapons | other
      pii_invention_policy: forbid     # forbid | allow_for_obvious_synthetic_only
    do_not_invent:                     # OPTIONAL; the composer auto-populates this from FK columns
      - <tblOrders.iFKCustomerId>
      - <tblOrders.strStatus>
    prompt_hints:
      realism_target: high             # OPTIONAL; low | medium | high
      domain_voice: matter-of-fact     # OPTIONAL; free-form
      avoid_phrases: ["Lorem ipsum", "test order"]   # OPTIONAL; treated as hard "do not invent"

  # --- OPTIONAL: named reusable value sets ---
  reference_data:
    <set_name>:
      kind: <enum|calendar>
      extends: <pack.base_set_name>    # optional; APPEND-only in v1
      values: [<v1>, <v2>]

  # --- REQUIRED: per-table directives ---
  tables:
    <tblYourTable>:                    # name must match a table in schema.sql
      rows: <int>                      # absolute count
      diversity:                       # OPTIONAL; coverage assertions
        - { kind: cover_all_values, column: <col_name> }
        - { kind: span_window,      column: <date_col> }
      columns:
        <col_name>:
          generator: <namespace.name>  # closed catalog; see reference card
          minimum: <num|date>
          maximum: <num|date>
          distribution:
            kind: <normal|log_normal|uniform|poisson|weighted|bernoulli>
            # required params depend on kind; see Distribution table below
          window: ["<YYYY-MM-DD>", "<YYYY-MM-DD>"]   # for core.date (tuple form)
          weighting: <weekday-skewed|uniform>
          relative_to: <other_col>     # for core.date_offset
          offset: { kind: number, minimum: 1, maximum: 30 }
          unit: <days|hours|paise|m|...>
          ref: <reference_data_name>   # for core.enum_ref (named set)
          values: [<v1>, <v2>]         # for core.enum_ref (one-shot list)
          pattern: '<regex>'           # for core.pattern (single-quoted; preserves backslashes)
          null_rate: 0.05              # overrides defaults.null_rate / null_policy.default_null_rate
          do_not_invent: true          # set by the composer on FK columns
          references: tblParent.id     # set by the composer on FK columns
          pii:
            is_pii: true               # OPTIONAL; tag this column if it holds personal data
            policy: synthetic          # synthetic | redacted | none-allowed
      cross_column_rules:              # OPTIONAL; rules within THIS table only
        - when: { column: <col>, <op>: <value> }
          then: { column: <col>, <op>: <value> }

  # --- OPTIONAL: cross-table cardinalities ---
  relationships:
    - kind: rows_per_parent            # only kind in v1
      child:  <tblChild>
      parent: <tblParent>
      mean:   <number>                 # average children per parent; with poisson/bernoulli some parents may have 0
      distribution: <poisson|bernoulli|uniform>

  # --- OPTIONAL: dataset-level checks run after generation ---
  validators:
    - kind: <namespace.name>           # e.g. core.foreign_key
      params: { <key>: <value> }

  # --- OPTIONAL: hard "do not invent" English bullets surfaced verbatim to the language model ---
  banned:
    - "Never use real customer names from production"
    - "No medication codes outside the approved formulary"
```

---

## Closed-grammar reference card

> Every item is **fixed** in v1. To extend, ship a new pack version or update the JSON Schema.

### Generator namespaces

| Namespace        | Loaded by                  | Names                                                                                |
|------------------|----------------------------|--------------------------------------------------------------------------------------|
| `core.*`         | always available           | `core.number`, `core.boolean`, `core.date`, `core.datetime`, `core.date_offset`, `core.enum_ref`, `core.pattern`, `core.text`, `core.json`, `core.url` |
| `india.*`        | `requires: india`          | `india.first_name`, `india.last_name`, `india.pan_number`, `india.phone_number`, `india.pin_code` |
| `medical.*`      | `requires: medical`        | `medical.icd10_base`, `medical.bmi_sanity`, etc.                                     |
| `trading.*`      | `requires: trading`        | `trading.nifty_50_base`, `trading.tick_size_aligned`, etc.                           |
| `real_estate.*`  | `requires: real_estate`    | `real_estate.indian_metro_localities`, etc.                                          |
| `image.*`        | `requires: image`          | `image.mime_jpeg`, `image.exif_canon`, etc.                                          |

The validator rejects any `<namespace>.<name>` not exported by the resolved packs.

### Predicate operators (for `cross_column_rules`)

| Operator         | Meaning                          |
|------------------|----------------------------------|
| `eq` / `ne`      | equals / not equals              |
| `in` / `not_in`  | in list / not in list            |
| `lt` / `lte`     | less than / less or equal        |
| `gt` / `gte`     | greater than / greater or equal  |
| `populated`      | column is not NULL               |
| `is_null`        | column is NULL                   |
| `matches`        | regex full match                 |

**Composition.** Use `all:` (AND) or `any:` (OR) — flat lists, **one level only**. No `not:`, no nesting, no expressions, no SQL.

### Distribution kinds

| `kind`        | Required params                            | Use when                              |
|---------------|--------------------------------------------|---------------------------------------|
| `normal`      | `mean`, `stddev`                           | Symmetric values around a centre      |
| `log_normal`  | `mean_log`, `stddev_log`                   | Right-skewed values (price, file size)|
| `uniform`     | column-level `minimum`, `maximum`          | Equal-likely values in a range        |
| `poisson`     | `mean`                                     | Counts of events                      |
| `weighted`    | `weights` (list of floats summing to 1.0)  | Categorical with custom probabilities |
| `bernoulli`   | `mean` (probability of `1`)                | Binary yes/no events                  |

### Diversity kinds

| `kind`              | Use when                                                       |
|---------------------|----------------------------------------------------------------|
| `cover_all_values`  | Every enum value of the named column must appear at least once |
| `span_window`       | A date column must span the full configured window             |
| `span_values`       | A categorical column must cover its full set of allowed values |

### Null-policy mechanism

| Value   | Meaning                                                                                          |
|---------|--------------------------------------------------------------------------------------------------|
| `MCAR`  | Missing completely at random — independent of any column's value                                 |
| `MAR`   | Missing at random — depends on observed columns (e.g. nulls more common for older records)        |
| `MNAR`  | Missing not at random — depends on the unseen value itself (e.g. high earners decline to disclose)|

### LLM output formats

| Value         | Use when                                              |
|---------------|-------------------------------------------------------|
| `csv`         | One CSV per table; RFC 4180 quoting                   |
| `json`        | One JSON document per run; `{table: [rows]}`          |
| `jsonl`       | One JSON object per line; one file per table          |
| `sql_insert`  | One `.sql` per table; `INSERT` statements             |

### LLM refusal handling

| `on_refusal`              | Meaning                                                              |
|---------------------------|----------------------------------------------------------------------|
| `skip_and_log`            | Drop the row, append a record to the run's log, continue             |
| `retry_with_safer_prompt` | Re-issue the row with a sanitised prompt; obey `max_retries`          |
| `abort`                   | Halt the entire run                                                  |

### Content-safety block categories

| Value          | Use for                                                       |
|----------------|---------------------------------------------------------------|
| `violence`     | Graphic depictions of harm                                    |
| `self_harm`    | Suicide ideation, self-injury                                 |
| `csam`         | Child sexual-abuse material — always blocked regardless        |
| `hate_speech`  | Slurs, dehumanising language                                  |
| `weapons`      | Synthesis of restricted weapon information                    |
| `other`        | Catch-all for site-specific blocks                            |

### PII invention policy

| Value                                | Meaning                                                                                |
|--------------------------------------|----------------------------------------------------------------------------------------|
| `forbid`                             | Never invent personal identities                                                       |
| `allow_for_obvious_synthetic_only`   | Allow only when the surrounding context flags the value as visibly synthetic           |

### Realism target

| Value     | When to choose                                                                  |
|-----------|---------------------------------------------------------------------------------|
| `low`     | Toy or demo data; speed matters more than fidelity                              |
| `medium`  | Default; reasonable values for typical engineering tasks                         |
| `high`    | Customer-facing or evaluation data; the language model should slow down for shape |

### Unit shapes

| Dimension  | Shape                                         | Allowed `unit` values                    |
|------------|-----------------------------------------------|------------------------------------------|
| `money`    | `{ currency: <ISO 4217>, scale: <name> }`     | `paise`, `rupees`, `cents`, `dollars`    |
| `area`     | `{ unit: <name> }`                            | `sq_ft`, `sq_m`, `acre`, `hectare`       |
| `mass`     | `{ unit: <name> }`                            | `kg`, `g`, `lb`, `oz`                    |
| `distance` | `{ unit: <name> }`                            | `km`, `mi`, `m`, `ft`                    |

### DDL flavors

| Value         | DDL dialect                                |
|---------------|--------------------------------------------|
| `postgresql`  | PostgreSQL 12+                             |
| `mysql`       | MySQL 8.0 / MariaDB 10.5+                  |
| `sqlserver`   | SQL Server 2019+                           |
| `oracle`      | Oracle 19c+                                |
| `ansi`        | Generic ANSI SQL — falls back when the dialect is unknown |

### `pii_policy` and per-column `pii.policy` values

| Value          | Meaning                                                                  |
|----------------|--------------------------------------------------------------------------|
| `synthetic`    | All PII fields machine-generated; never resemble real records             |
| `redacted`     | PII fields use a fixed redaction token                                   |
| `none-allowed` | No PII columns; validator rejects any column tagged as PII               |

### `window:` shape rules

- For `core.date` → `window` is a **tuple**: `["YYYY-MM-DD", "YYYY-MM-DD"]`
- For `core.datetime` → `window` is a **struct**: `{ calendar_ref, time_of_day, timezone }`
- Mixing the two shapes is a validation error.

---

## Where free text is allowed

| Location                        | Purpose                                                    |
|---------------------------------|------------------------------------------------------------|
| `metadata.description`          | One paragraph for human auditors; the language model also reads it |
| `metadata.labels.*`             | Free-form tag values; consumed by dashboards               |
| `llm.preferred_model`           | Model identifier; the runner is the source of truth on availability |
| `llm.prompt_hints.domain_voice` | Short style hint                                           |
| `llm.prompt_hints.avoid_phrases`| English bullets the language model treats as hard "do not invent" |
| `banned`                         | Same intent as `avoid_phrases`, surfaced at the contract level |

Everywhere else, the JSON Schema rejects unknown keys, unknown operators, and unknown generator names. That rejection **is** the contract.

---

## Planned, not yet shipped

These appear in [`reportcard.md`](../reportcard.md) under "Path B+ → A−" and are scheduled for the next campaign. Until they ship, the schema rejects them — do **not** add them to the YAML.

| Field                                              | Status     | Tracking |
|----------------------------------------------------|------------|----------|
| Root `id` / `version` / `status`                   | deferred   | reportcard §12 (Provenance) |
| `cross_column_rules[].severity` and `validators[].severity` | deferred | reportcard §9 (Validation gates) |
| `relationships[].cardinality` / `orphan_policy` / `on_delete` / `on_update` | deferred | reportcard §6 (Relationships) |
| `llm.must_use_provided_values`                     | deferred   | superseded by `do_not_invent[]` for now |
| `pii.kind` taxonomy (HIPAA-18, GDPR Art 9, Presidio) | deferred | reportcard §4 (Privacy) |
| `reproducibility.seed` / `idempotency.hash_inputs` | deferred   | reportcard §11 (Reproducibility) |

---

*End of `specs.md` template (revision 2026-05-07).*
