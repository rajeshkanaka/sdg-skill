# specs.md

> **Template revision:** 2026-04-29 · **Schema version:** `sdg-skill.io/v1`
>
> **AIM:** *one template that works across domains with customizable parameters.*

---

## What this file is

A universal, fill-in `specs.md` template that pairs with any project's `schema.sql`. The domain developer fills in the slots, value ranges, enum lists, distributions, and inter-column rules, then hands `schema.sql + specs.md` to the tool. The tool composes `skills.md`, the LLM-facing prompt/skill artifact that drives an LLM to produce realistic seed data, one CSV per table.

The format is identical for every team. You only fill in **values**. You never invent **keys**. That is what stops every team from inventing its own dialect.

## The 4-step flow

1. **Copy** this file into your project root, beside `schema.sql`.
2. **Fill** every `<placeholder>`. Delete optional blocks you do not need.
3. **Check** with any JSON Schema validator (or your editor, via the `# yaml-language-server` line).
4. **Run** the tool. It composes `skills.md`; the LLM then produces one CSV file per table you listed.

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
  description: |                       # required; one paragraph; the LLM reads this
    <Describe what this dataset is, who consumes it, and any compliance rules.>
  owner: <team-or-user-handle>         # required; who to call when data looks wrong
  labels:                              # optional; free-form tags for dashboards
    project: <project-id>
    compliance: <hipaa|pci|sox|none>

# === REQUIRED: domain packs ===
# Each line loads that pack's catalog of generators, validators, and reference sets.
requires:
  <pack-name>: "^1.0.0"                # at least one entry; semver: ^x.y.z, ~x.y.z, or exact

# === REQUIRED: the body ===
spec:
  schema_ref: ./schema.sql             # relative path to your DDL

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
    pii_policy: synthetic              # synthetic | redacted | none-allowed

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
      cross_column_rules:              # OPTIONAL; rules within THIS table only
        - when: { column: <col>, <op>: <value> }
          then: { column: <col>, <op>: <value> }

  # --- OPTIONAL: cross-table cardinalities ---
  relationships:
    - kind: rows_per_parent            # only kind in v1
      child:  <tblChild>
      parent: <tblParent>
      mean:   <number>
      distribution: <poisson|bernoulli|uniform>

  # --- OPTIONAL: dataset-level checks run after generation ---
  validators:
    - kind: <namespace.name>           # e.g. core.foreign_key
      params: { <key>: <value> }

  # --- OPTIONAL: hard "do not invent" rules surfaced verbatim to the LLM ---
  banned:
    - "<example: real PAN numbers>"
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

The validator rejects any `<namespace>.<name>` not exported by your resolved packs.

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

### Unit shapes

| Dimension  | Shape                                         | Allowed `unit` values                    |
|------------|-----------------------------------------------|------------------------------------------|
| `money`    | `{ currency: <ISO 4217>, scale: <name> }`     | `paise`, `rupees`, `cents`, `dollars`    |
| `area`     | `{ unit: <name> }`                            | `sq_ft`, `sq_m`, `acre`, `hectare`       |
| `mass`     | `{ unit: <name> }`                            | `kg`, `g`, `lb`, `oz`                    |
| `distance` | `{ unit: <name> }`                            | `km`, `mi`, `m`, `ft`                    |

### `pii_policy` values

| Value          | Meaning                                                                  |
|----------------|--------------------------------------------------------------------------|
| `synthetic`    | All PII fields machine-generated; never resemble real records            |
| `redacted`     | PII fields use a fixed redaction token                                   |
| `none-allowed` | No PII columns; validator rejects any column tagged as PII               |

### `window:` shape rules

- For `core.date` → `window` is a **tuple**: `["YYYY-MM-DD", "YYYY-MM-DD"]`
- For `core.datetime` → `window` is a **struct**: `{ calendar_ref, time_of_day, timezone }`
- Mixing the two shapes is a validation error.

---

## Where free text is allowed

| Location                | Purpose                                                    |
|-------------------------|------------------------------------------------------------|
| `metadata.description`  | One paragraph for human auditors; the LLM also reads it    |
| `metadata.labels.*`     | Free-form tag values; consumed by dashboards               |
| `banned[]`              | English bullets the LLM treats as hard "do not invent"     |

Everywhere else, the JSON Schema rejects unknown keys, unknown operators, and unknown generator names. That rejection **is** the contract.

---

*End of `specs.md` template (revision 2026-04-29).*
