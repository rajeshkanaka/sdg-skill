# Plan: make `docs/specs-template.md` perfect

> **Reconciliation note (2026-05-07).** A review (`SPECS-MD-v2-REVIEW.md`) found
> that the original execution of this plan added template fields the canonical
> JSON Schema rejects. The current state, item by item:
>
> | Item                           | Status     | Notes |
> |--------------------------------|------------|-------|
> | 1. Contract identity (`id`/`version`/`status`)        | **deferred** — schema does not accept these yet; tracking under reportcard §12 (Provenance). |
> | 2. SHA-pinned `schema_reference`                      | **shipped** — Phase E increment 1 (commit `640e838`); ADR-009. |
> | 3. Relationship integrity (cardinality / orphan / on_delete) | **deferred** — reportcard §6. |
> | 4. Severity tiers on rules and validators             | **deferred** — reportcard §9. |
> | 5. `llm:` directives block                            | **shipped** — Phase E increment 3 (commit `6439d4c`); ADR-011 (auto FK do_not_invent). |
> | 6. Per-column `pii:` tags with `kind` taxonomy        | **partial** — `pii.is_pii` + `pii.policy` ship; the `kind` taxonomy is deferred to reportcard §4 (Privacy). |
>
> A round-trip test (`tests/unit/test_template_round_trips.py`) now keeps the
> template's YAML block in lockstep with `schemas/contract-v1.schema.json`, so
> template drift is caught at commit time. Future expansion of items 1, 3, 4
> follows the reportcard's "Path B+ → A−" sequence; this plan document is
> retained for historical context only.

---

This plan is a prompt to an AI agent. The agent's only deliverable is an updated `docs/specs-template.md`. No code, schema, or other files are touched.

## Goal

`docs/specs-template.md` already documents the v1 closed-grammar contract (apiVersion, metadata, requires, spec, defaults, reference_data, tables, relationships, validators, banned). It is missing six concept areas a project team needs to describe a dataset cleanly enough for any capable LLM to generate good seed data. After this plan is executed, the template documents all six as optional sections, with example YAML inline and a closed-enum table for every new value list.

## What you (the AI agent) must NOT change

- `apiVersion: sdg-skill.io/v1` — value stays exactly as-is. All six additions are optional keys under v1.
- The four-step flow ("Copy / Fill / Check / Run") — voice and shape stay the same.
- Existing required keys in the YAML block — every key shown today still appears, in the same order, with the same inline comment style.
- The phrase "Closed-grammar reference card" and the sub-section voice ("Every item is fixed in v1. To extend, ship a new pack version.") — preserved.

## What you must change

Six insertions in the YAML fill-in template, nine new mini-tables in the reference card, one new row in the "Where free text is allowed" table, two date bumps, and one short sentence in "What this file is".

---

## Edit 1 — Contract identity

**In the YAML fill-in template,** inside the `# === REQUIRED: identity ===` block, immediately after the existing `kind: DatasetContract` line, insert:

```yaml
id: 8c5a9e3a-7d2f-4b8e-9a1c-5f3e8b2a6d4c   # required; UUID v4; stable across renames
version: 1.0.0                              # required; semver of THIS contract; bump on every change
status: active                              # required; draft | active | deprecated
```

**In the reference card,** add this table under a new sub-heading `### Status values`:

| Value | Meaning |
|---|---|
| `draft` | Contract under construction; CI may refuse to compose this in production builds |
| `active` | Contract in use; safe to compose |
| `deprecated` | Kept for replay only; new runs should use a successor contract |

---

## Edit 2 — Schema reference with SHA

**In the YAML fill-in template,** under `spec:`, replace the line:
```yaml
  schema_ref: ./schema.sql             # relative path to your DDL
```
with:
```yaml
  schema_reference:
    path: ./schema.sql                 # required; relative path to your DDL
    sha256: 3f5b7e9a2c8d1e4f...        # required; SHA-256 of the file at path; run `sha256sum schema.sql`
    ddl_flavor: postgresql             # required; postgresql | mysql | sqlserver | oracle
```

**In the reference card,** add this table under a new sub-heading `### DDL flavors`:

| Value | DDL dialect |
|---|---|
| `postgresql` | PostgreSQL 12+ |
| `mysql` | MySQL 8.0 / MariaDB 10.5+ |
| `sqlserver` | SQL Server 2019+ |
| `oracle` | Oracle 19c+ |

---

## Edit 3 — Relationship integrity

**In the YAML fill-in template,** extend the existing `relationships:` example so it ends up as:

```yaml
  relationships:
    - kind: rows_per_parent            # only kind in v1
      child:  <tblChild>
      parent: <tblParent>
      mean:   <number>
      distribution: <poisson|bernoulli|uniform>
      cardinality: 1:N                 # OPTIONAL; 1:1 | 1:N | N:1 | M:N
      orphan_policy: forbid            # OPTIONAL; forbid | allow_n_percent | cascade_delete
      on_delete: cascade               # OPTIONAL; cascade | restrict | set_null | no_action
      on_update: no_action             # OPTIONAL; same enum as on_delete
```

**In the reference card,** add three tables under three new sub-headings:

`### Cardinality`

| Value | Meaning |
|---|---|
| `1:1` | Exactly one child per parent |
| `1:N` | One parent has many children |
| `N:1` | Many children share one parent |
| `M:N` | Many-to-many; resolved via a junction table |

`### Orphan policies`

| Value | Meaning |
|---|---|
| `forbid` | Every child row must reference an existing parent row |
| `allow_n_percent` | A bounded fraction of children may have a null FK; pair with `orphan_rate: <0..1>` |
| `cascade_delete` | Orphans removed at run time |

`### On-delete / on-update actions`

| Value | Meaning |
|---|---|
| `cascade` | Propagate the change to children |
| `restrict` | Block the change if children exist |
| `set_null` | Null out the child FK |
| `no_action` | Defer the check (DB default) |

---

## Edit 4 — Severity on rules and validators

**In the YAML fill-in template,** extend the `cross_column_rules` example (inside the per-table block) and the `validators` example (at `spec` level) so each entry shows the new optional `severity:` key:

```yaml
      cross_column_rules:              # OPTIONAL; rules within THIS table only
        - when: { column: <col>, <op>: <value> }
          then: { column: <col>, <op>: <value> }
          severity: error              # OPTIONAL; warn | error | block (default: error)
```

```yaml
  validators:
    - kind: <namespace.name>           # e.g. core.foreign_key
      params: { <key>: <value> }
      severity: warn                   # OPTIONAL; warn | error | block (default: error)
```

**In the reference card,** add this table under a new sub-heading `### Severity values`:

| Value | When violated |
|---|---|
| `warn` | Logged in the validation report; the run continues |
| `error` | The run fails; default for backwards compatibility |
| `block` | The build halts immediately |

---

## Edit 5 — LLM directives block

**In the YAML fill-in template,** insert the following new top-level optional block under `spec:`, after the `validators:` block and before the existing `banned:` block. Then **delete the existing `banned:` block** — its purpose is now covered by `llm.prompt_hints.avoid_phrases`.

```yaml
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

**In the reference card,** add this table under a new sub-heading `### LLM output formats`:

| Value | Use when |
|---|---|
| `csv` | Default. One CSV per table; RFC 4180 quoting |
| `json` | One JSON document per run; `{table: [rows]}` |
| `jsonl` | One JSON object per line; one file per table |
| `sql_insert` | One `.sql` per table; INSERT statements |

---

## Edit 6 — Per-column PII tags

**In the YAML fill-in template,** inside the `<col_name>:` example under `tables.<tblYourTable>.columns`, add an optional `pii:` sub-block as the last per-column key:

```yaml
        <col_name>:
          generator: <namespace.name>
          # ... existing per-column keys ...
          pii:                         # OPTIONAL; tag this column if it holds personal data
            kind: email                # name | email | phone | id | address | health | other
            policy: synthesize         # synthesize | redact (default: synthesize)
```

The dataset-wide `defaults.pii_policy` keeps its existing meaning: it is the fallback for any column that has no `pii:` block. A column-level `pii:` overrides the default for that column only.

**In the reference card,** add two tables under two new sub-headings:

`### PII kinds`

| Value | Use for |
|---|---|
| `name` | Person's first / last / full name |
| `email` | Email address |
| `phone` | Phone number (any format) |
| `id` | Government or regulator ID — SSN, PAN, Aadhaar, NINO, etc. |
| `address` | Street address, city, postcode |
| `health` | Diagnosis codes, medications, health records |
| `other` | Any other personal data not listed above |

`### PII policies`

| Value | Meaning |
|---|---|
| `synthesize` | Generate a fake value that does not resemble any real person (default) |
| `redact` | Replace every value with a fixed redaction token |

---

## Housekeeping edits

1. **Bump the revision date** at the top of the file: change `**Template revision:** 2026-04-29` to today's ISO date.
2. **Bump the closing revision line** at the bottom of the file from `*End of specs.md template (revision 2026-04-29).*` to today's date.
3. **Update the "What this file is" paragraph** by appending one sentence at the end:
   > In v1 the template also carries optional sections for contract identity (`id`/`version`/`status`), a SHA-pinned schema reference, relationship integrity rules, severity tiers on every rule, an explicit `llm:` directives block, and per-column PII tags. Use them when your project needs them; leave them out when it does not.
4. **Add one row to the "Where free text is allowed" table:**

| Location | Purpose |
|---|---|
| `llm.prompt_hints.avoid_phrases` | English bullets the LLM treats as hard "do not invent" |

---

## Polish edits — fresh-engineer comment improvements

These six inline-comment improvements emerged from a fresh-engineer simulation of the resulting template. They add no new keys, no new features — just sharper inline guidance on lines that already exist after the six structural edits. Applied as a follow-up batch after the structural edits land.

1. **Mint hint for `id:`** — append to the `id:` line comment so the engineer knows how to produce a real UUID instead of copying the example value verbatim:
   `id: 8c5a9e3a-... # required; UUID v4 (mint with `uuidgen` or `python -c 'import uuid; print(uuid.uuid4())'`); stable across renames`

2. **Inline canonical pack names on `requires:`** — append to the `<pack-name>:` comment:
   `# at least one entry; canonical packs: india | medical | trading | real_estate | image; semver: ^x.y.z, ~x.y.z, or exact`

3. **Precedence note on dataset-wide `pii_policy:`** — append to the comment:
   `# synthetic | redacted | none-allowed; per-column `pii.policy` overrides this for that column`

4. **Precedence note on per-column `pii.policy:`** — append to the comment:
   `# synthesize | redact (default: synthesize); overrides `defaults.pii_policy` for this column`

5. **Honest comment on `relationships.mean:`** — append:
   `# average children per parent; with poisson/bernoulli some parents may have 0`

6. **Worked-example pointer** — add a one-line paragraph immediately after the new closing sentence of "What this file is":
   `For a worked example using this template, see [`docs/specs-astra-filled-example.md`](./specs-astra-filled-example.md).`

## Definition of done

- All six insertions are present in the YAML fill-in template, in the order above, with comments matching the existing template's voice.
- All nine new mini-tables (Status values, DDL flavors, Cardinality, Orphan policies, On-delete actions, Severity values, LLM output formats, PII kinds, PII policies) are present in the "Closed-grammar reference card" section, each under its own `###` sub-heading.
- The "Where free text is allowed" table has the new `llm.prompt_hints.avoid_phrases` row.
- The "What this file is" paragraph has the new closing sentence.
- Both revision dates (top header and closing line) are bumped to today.
- The legacy `schema_ref:` line and the legacy `banned:` block are removed from the template (their replacements are documented above).
- The file still reads top-to-bottom as one coherent template — no orphaned references, no broken markdown tables, no duplicate sub-headings.
- A fresh engineer reading the resulting template can copy it, fill in their project's values, and produce a complete `specs.md` without consulting any other document.
