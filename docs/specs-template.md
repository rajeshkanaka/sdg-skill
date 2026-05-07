# specs.md

> **Template revision:** 2026-05-07 · **Schema version:** `sdg-skill.io/v1`
>
> **AIM:** *one template that works across domains with customizable parameters.*

---

## What this file is

A universal, fill-in `specs.md` template that pairs with any project's `schema.sql`. The domain developer fills in the slots, value ranges, enum lists, distributions, and inter-column rules, then hands `schema.sql + specs.md` to the tool. The tool composes `skills.md`, the LLM-facing prompt/skill artifact that drives an LLM to produce realistic seed data, one CSV per table.

The format is identical for every team. Only **values** are filled in. **Keys** are never invented. That discipline is what stops every team from inventing its own dialect.

In v1 the template also carries optional sections for contract identity (`id` / `version` / `status`), a SHA-pinned schema reference, relationship integrity rules, severity tiers on every rule, an explicit `llm:` directives block, and per-column PII tags. Optional sections are used as needed and omitted otherwise.

For a worked example using this template, see [`docs/specs-astra-filled-example.md`](./specs-astra-filled-example.md).

## The 4-step flow

1. **Copy** this file into the project root, beside `schema.sql`.
2. **Fill** every `<placeholder>`. Delete any optional blocks that are not needed.
3. **Check** with any JSON Schema validator (or via an editor that reads the `# yaml-language-server` line).
4. **Run** the tool. It composes `skills.md`; the LLM then produces one CSV file per listed table.

---

## The fill-in template

```yaml
# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json

# === REQUIRED: identity ===
apiVersion: sdg-skill.io/v1            # only this value is allowed in v1
kind: DatasetContract                  # only this value is allowed in v1
id: 8c5a9e3a-7d2f-4b8e-9a1c-5f3e8b2a6d4c   # required; UUID v4 (mint with `uuidgen` or `python -c 'import uuid; print(uuid.uuid4())'`); stable across renames
version: 1.0.0                              # required; semver of THIS contract; bump on every change
status: active                              # required; draft | active | deprecated

# === REQUIRED: ownership ===
metadata:
  name: <dataset-name>                 # required; lowercase letters, digits, dashes
  description: |                       # required; one paragraph; the LLM reads this
    <Describe what this dataset is, who consumes it, and any compliance rules.>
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
    sha256: 3f5b7e9a2c8d1e4f6a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f   # required; 64 hex chars; run `sha256sum schema.sql`
    ddl_flavor: postgresql             # required; postgresql | mysql | sqlserver | oracle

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
    pii_policy: synthetic              # synthetic | redacted | none-allowed; per-column `pii.policy` overrides this for that column

  # --- OPTIONAL: named reusable value sets ---
  reference_data:
    <set_name>:
      kind: <enum|calendar>
      extends: <pack.base_set_name>    # optional; APPEND-only in v1
      values: [<v1>, <v2>, ...]

  # --- REQUIRED: per-table directives ---
  tables:
    <tblYourTable>:                    # name must match a table in schema.sql
      rows: <int>                      # absolute count; OR omit and use relationships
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
          values: [<v1>, <v2>, ...]    # for core.enum_ref (one-shot list)
          pattern: '<regex>'           # for core.pattern (single-quoted; preserves backslashes)
          null_rate: 0.05              # overrides defaults.null_rate
          pii:                         # OPTIONAL; tag this column if it holds personal data
            kind: email                # name | email | phone | id | address | health | other
            policy: synthesize         # synthesize | redact (default: synthesize); overrides `defaults.pii_policy` for this column
      cross_column_rules:              # OPTIONAL; rules within THIS table only
        - when: { column: <col>, <op>: <value> }
          then: { column: <col>, <op>: <value> }
          severity: error              # OPTIONAL; warn | error | block (default: error)

  # --- OPTIONAL: cross-table cardinalities ---
  relationships:
    - kind: rows_per_parent            # only kind in v1
      child:  <tblChild>
      parent: <tblParent>
      mean:   <number>                 # average children per parent; with poisson/bernoulli some parents may have 0
      distribution: <poisson|bernoulli|uniform>
      cardinality: 1:N                 # OPTIONAL; 1:1 | 1:N | N:1 | M:N
      orphan_policy: forbid            # OPTIONAL; forbid | allow_n_percent | cascade_delete
      orphan_rate: 0.05                # OPTIONAL; required when orphan_policy=allow_n_percent; range 0..1
      on_delete: cascade               # OPTIONAL; cascade | restrict | set_null | no_action
      on_update: no_action             # OPTIONAL; same enum as on_delete

  # --- OPTIONAL: dataset-level checks run after generation ---
  validators:
    - kind: <namespace.name>           # e.g. core.foreign_key
      params: { <key>: <value> }
      severity: warn                   # OPTIONAL; warn | error | block (default: error)

  # --- OPTIONAL: explicit LLM directives ---
  llm:
    output_format: jsonl               # OPTIONAL; csv | json | jsonl | sql_insert (default: csv)
    do_not_invent:                     # OPTIONAL; columns the LLM must take from FK pool / enum
      - <tblOrders.iFKCustomerId>
      - <tblOrders.strStatus>
    must_use_provided_values:          # OPTIONAL; columns whose values come only from `values:` or `ref:`
      - <tblOrders.strCurrency>
    prompt_hints:
      realism_target: high             # OPTIONAL; low | medium | high (default: medium)
      avoid_phrases: ["test order", "Lorem ipsum"]   # OPTIONAL; LLM treats these as hard "do not invent"
```

---

## Closed-grammar reference card

> Every item is **fixed** in v1. To extend, ship a new pack version.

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

### Severity values

| Value     | When violated                                                |
|-----------|--------------------------------------------------------------|
| `warn`    | Logged in the validation report; the run continues           |
| `error`   | The run fails; default for backwards compatibility           |
| `block`   | The build halts immediately                                  |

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

### Cardinality

| Value | Meaning                                                |
|-------|--------------------------------------------------------|
| `1:1` | Exactly one child per parent                           |
| `1:N` | One parent has many children                           |
| `N:1` | Many children share one parent                         |
| `M:N` | Many-to-many; resolved via a junction table            |

### Orphan policies

| Value              | Meaning                                                                          |
|--------------------|----------------------------------------------------------------------------------|
| `forbid`           | Every child row must reference an existing parent row                            |
| `allow_n_percent`  | A bounded fraction of children may have a null FK; pair with `orphan_rate: <0..1>` |
| `cascade_delete`   | Orphans removed at run time                                                      |

### On-delete / on-update actions

| Value        | Meaning                                          |
|--------------|--------------------------------------------------|
| `cascade`    | Propagate the change to children                 |
| `restrict`   | Block the change if children exist               |
| `set_null`   | Null out the child FK                            |
| `no_action`  | Defer the check (DB default)                     |

### Unit shapes

| Dimension  | Shape                                         | Allowed `unit` values                    |
|------------|-----------------------------------------------|------------------------------------------|
| `money`    | `{ currency: <ISO 4217>, scale: <name> }`     | `paise`, `rupees`, `cents`, `dollars`    |
| `area`     | `{ unit: <name> }`                            | `sq_ft`, `sq_m`, `acre`, `hectare`       |
| `mass`     | `{ unit: <name> }`                            | `kg`, `g`, `lb`, `oz`                    |
| `distance` | `{ unit: <name> }`                            | `km`, `mi`, `m`, `ft`                    |

### DDL flavors

| Value         | DDL dialect                          |
|---------------|--------------------------------------|
| `postgresql`  | PostgreSQL 12+                       |
| `mysql`       | MySQL 8.0 / MariaDB 10.5+            |
| `sqlserver`   | SQL Server 2019+                     |
| `oracle`      | Oracle 19c+                          |

### LLM output formats

| Value         | Use when                                              |
|---------------|-------------------------------------------------------|
| `csv`         | Default. One CSV per table; RFC 4180 quoting          |
| `json`        | One JSON document per run; `{table: [rows]}`          |
| `jsonl`       | One JSON object per line; one file per table          |
| `sql_insert`  | One `.sql` per table; `INSERT` statements             |

### Status values

| Value         | Meaning                                                                         |
|---------------|---------------------------------------------------------------------------------|
| `draft`       | Contract under construction; CI may refuse to compose this in production builds |
| `active`      | Contract in use; safe to compose                                                |
| `deprecated`  | Kept for replay only; new runs should use a successor contract                  |

### `pii_policy` values

| Value          | Meaning                                                                  |
|----------------|--------------------------------------------------------------------------|
| `synthetic`    | All PII fields machine-generated; never resemble real records            |
| `redacted`     | PII fields use a fixed redaction token                                   |
| `none-allowed` | No PII columns; validator rejects any column tagged as PII               |

### PII kinds

| Value      | Use for                                                                  |
|------------|--------------------------------------------------------------------------|
| `name`     | Person's first / last / full name                                        |
| `email`    | Email address                                                            |
| `phone`    | Phone number (any format)                                                |
| `id`       | Government or regulator ID — SSN, PAN, Aadhaar, NINO, etc.               |
| `address`  | Street address, city, postcode                                           |
| `health`   | Diagnosis codes, medications, health records                             |
| `other`    | Any other personal data not listed above                                 |

### PII policies

| Value         | Meaning                                                                  |
|---------------|--------------------------------------------------------------------------|
| `synthesize`  | Generate a fake value that does not resemble any real person (default)   |
| `redact`      | Replace every value with a fixed redaction token                         |

### `window:` shape rules

- For `core.date` → `window` is a **tuple**: `["YYYY-MM-DD", "YYYY-MM-DD"]`
- For `core.datetime` → `window` is a **struct**: `{ calendar_ref, time_of_day, timezone }`
- Mixing the two shapes is a validation error.

---

## Where free text is allowed

| Location                | Purpose                                                    |
|-------------------------|------------------------------------------------------------|
| `metadata.description`           | One paragraph for human auditors; the LLM also reads it    |
| `metadata.labels.*`              | Free-form tag values; consumed by dashboards               |
| `llm.prompt_hints.avoid_phrases` | English bullets the LLM treats as hard "do not invent"     |

Everywhere else, the JSON Schema rejects unknown keys, unknown operators, and unknown generator names. That rejection **is** the contract.

---

*End of `specs.md` template (revision 2026-05-07).*
