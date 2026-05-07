# specs.md — Delta Astra filled example (aspirational target)

> ⚠ **Aspirational — does not validate against the canonical schema today.**
> This file documents the *intended future shape* of the contract: contract
> identity (`id` / `version` / `status`), per-rule `severity` tiers, full
> relationship integrity (`cardinality` / `orphan_policy` / `on_delete` /
> `on_update`), `pii.kind` taxonomy. None of these fields ship in v1 yet
> (see [`reportcard.md`](../reportcard.md), "Path B+ → A−"). The canonical,
> CLI-emitted, schema-validated reference is
> [`examples/delta-astra/expected-specs.md`](../examples/delta-astra/expected-specs.md);
> reach for that one when a fresh project needs a working filled contract.
>
> **Project:** Delta Astra — Construction Management Platform (drone aerial surveying)
> **Schema:** PostgreSQL DDL v8 (16 tables, Firebase Auth + Firebase Storage)
> **Contract revision:** 2026-05-07 · **Schema version:** `sdg-skill.io/v1`

---

## What this file demonstrates

This is the [`specs.md`](./specs-template.md) template, filled in for the Delta Astra schema. **The envelope is identical to the universal template.** Only the values differ. No keys are invented, no operators are added, no expression DSL is used. Every domain rule from the DDL — XOR check constraints, Firebase URL prefix, status-cancellation linkage, file type enums — is expressed inside the closed grammar.

This example also demonstrates the v1 optional sections in real use: contract identity (`id` / `version` / `status`), a SHA-pinned `schema_reference`, per-column `pii:` tags on user names / emails / phone numbers / postcodes, `severity:` tiers on the XOR rules, an explicit `llm:` block listing the FK columns the LLM must take from the parent pool, and full relationship integrity (`cardinality`, `orphan_policy`, `on_delete`) on every `rows_per_parent` entry.

### How the schema's hard constraints map to the contract

| DDL constraint                                                        | Expressed in the contract as                                                  |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------|
| `CHECK chk_dfr_cancel_comments` (Cancelled ⇒ comments populated)      | `cross_column_rules` on `tblDroneFlightRequests`                              |
| `CHECK chk_annotation_parent` (XOR: ortho OR 3D model)                | `cross_column_rules` + `core.exactly_one_populated` validator                 |
| `CHECK chk_measurement_parent` (same XOR)                             | Same pattern as annotations                                                   |
| `CHECK chk_tblFileMetadata_strFileUrl_domain` (Firebase URL prefix)   | `core.pattern` regex on `strFileUrl`                                          |
| `CHECK chk_tblFileMetadata_strFileType` (closed file extension list)  | `core.enum_ref` against an inline `reference_data` set                        |
| Status enums (`Active|Inactive`, `Submitted|InProgress|Complete|...`) | `core.enum_ref` with `weighted` distributions for realistic mix               |
| Composite `UNIQUE (iFKUserMasterId, iFKRoleMasterId)` on `tblUserRoles` | Framework-handled (parser surfaces uniqueness; LLM avoids duplicates)        |
| Audit columns (`iCreatedBy`, `dtCreatedDate`, etc.)                   | Auto-handled by the framework; not specified in the contract                  |

### Tables omitted from this contract

`tblRoleMaster` and `tblFileFormatMaster` are **already seeded** by `INSERT` statements in the DDL. The contract does not regenerate them. Foreign keys pointing at these tables resolve against the schema-provided rows.

---

## The contract

```yaml
# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json

apiVersion: sdg-skill.io/v1
kind: DatasetContract
id: 7e1c4a3b-9d52-4f8a-b2e6-1c9d3f5a8b4e
version: 1.0.0
status: active

metadata:
  name: delta-astra-staging
  description: |
    Synthetic seed data for Delta Astra — a construction management platform
    where customer organizations run construction projects and use drones to
    capture aerial imagery, 3D models, annotations, and on-site measurements.
    All file URLs are Firebase Storage (delta-astra bucket). PII is fully
    synthetic — no real names, PAN numbers, or phone numbers.
  owner: delta-astra-platform-team
  labels:
    project: delta-astra
    compliance: none

requires:
  india: "^1.0.0"   # Indian names, phone numbers, PIN codes, city localities

spec:
  schema_reference:
    path: ./schema.sql
    sha256: d77a8b52b190048bc655db1d2f5ea0f0807cc7435f87263a5ed3d27981c72864
    ddl_flavor: postgresql

  defaults:
    locale: en-IN
    units:
      distance: { unit: m }       # drone altitude, distance, speed in metres
    date_window: ["2024-01-01", "2025-12-31"]
    null_rate: 0.05
    pii_policy: synthetic

  # ─── Reusable value sets ───
  reference_data:

    # File extensions allowed by chk_tblFileMetadata_strFileType
    file_extensions:
      kind: enum
      values: [mp4, mov, pdf, tif, tiff, obj, jpg, jpeg, png]

    # Indian metros where the customer organizations and projects are based
    indian_metros:
      kind: enum
      values: [Pune, Mumbai, Bangalore, Hyderabad, Delhi, Chennai, Ahmedabad, Kolkata]

  # ─── Per-table directives ───
  tables:

    # ── Customer organizations (5 fictional construction companies) ──
    tblCustOrganizations:
      rows: 5
      diversity:
        - { kind: cover_all_values, column: strCustStatus }
      columns:
        strCustName:
          generator: core.pattern
          pattern: '[A-Z][a-z]{4,8} (Constructions|Infrastructure|Builders) Pvt Ltd'
        strCity:        { generator: core.enum_ref, ref: indian_metros }
        strCountry:     { generator: core.enum_ref, values: [India] }
        strPinCode:
          generator: india.pin_code
          pii: { kind: address, policy: synthesize }
        strCustStatus:
          generator: core.enum_ref
          values: [Active, Inactive]
          distribution: { kind: weighted, weights: [0.85, 0.15] }

    # ── Users across all organizations (Firebase-authenticated) ──
    tblUserMaster:
      rows: 30
      diversity:
        - { kind: cover_all_values, column: strUserStatus }
      columns:
        strFirebaseUid:  { generator: core.pattern, pattern: '[A-Za-z0-9]{28}' }
        strFirstName:
          generator: india.first_name
          pii: { kind: name, policy: synthesize }
        strLastName:
          generator: india.last_name
          pii: { kind: name, policy: synthesize }
        strEmail:
          generator: core.pattern
          pattern: '[a-z]+\.[a-z]+@(deltaastra|construct-co)\.in'
          pii: { kind: email, policy: synthesize }
        strPhone:
          generator: india.phone_number
          pii: { kind: phone, policy: synthesize }
        strUserStatus:
          generator: core.enum_ref
          values: [Pending, Active, Inactive]
          distribution: { kind: weighted, weights: [0.10, 0.80, 0.10] }
        bIsRegistered:   { generator: core.boolean, distribution: { kind: bernoulli, mean: 0.85 } }

    # ── User-role mappings (composite unique, framework-enforced) ──
    tblUserRoles:
      rows: 35    # ~30 users; ~5 with two roles

    # ── Invitation tokens for new user onboarding ──
    tblInvitationTokens:
      rows: 10
      columns:
        strToken:        { generator: core.pattern, pattern: '[a-zA-Z0-9]{64}' }
        dtExpiresAt:     { generator: core.datetime, window: { calendar_ref: gregorian, time_of_day: ["00:00", "23:59"], timezone: Asia/Kolkata } }
        bIsUsed:         { generator: core.boolean, distribution: { kind: bernoulli, mean: 0.30 } }

    # ── Construction projects ──
    tblProjects:
      rows: 12
      columns:
        strName:
          generator: core.pattern
          pattern: '[A-Z][a-z]{4,8} (Tower|Heights|Plaza|Park|Estate|Square|Residency)'
        strCity:        { generator: core.enum_ref, ref: indian_metros }
        strCountry:     { generator: core.enum_ref, values: [India] }
        strPinCode:
          generator: india.pin_code
          pii: { kind: address, policy: synthesize }
        strStatus:
          generator: core.enum_ref
          values: [Active, Inactive]
          distribution: { kind: weighted, weights: [0.90, 0.10] }

    # ── Drone flight requests (CHECK: Cancelled ⇒ cancellation_comments populated) ──
    tblDroneFlightRequests:
      rows: 60
      columns:
        dtScheduledDate: { generator: core.date, window: ["2024-06-01", "2025-12-31"] }
        strStatus:
          generator: core.enum_ref
          values: [Submitted, InProgress, Complete, Cancelled]
          distribution: { kind: weighted, weights: [0.15, 0.20, 0.55, 0.10] }
      cross_column_rules:
        # Enforces CHECK chk_dfr_cancel_comments
        - when: { column: strStatus, eq: Cancelled }
          then: { column: strCancellationComments, populated: true }

    # ── Drone flights (one per Complete request; ~85% of all requests) ──
    tblDroneFlights:
      rows: 50
      columns:
        dtDateOfFlight:        { generator: core.date, window: ["2024-06-01", "2025-12-31"] }
        strDuration:           { generator: core.pattern, pattern: '[0-9]{1,2} (minutes|hours)' }
        fDistance:
          generator: core.number
          minimum: 100
          maximum: 5000
          distribution: { kind: log_normal, mean_log: 7, stddev_log: 0.8 }
          unit: m
        iNumImagesCaptured:
          generator: core.number
          minimum: 50
          maximum: 800
          distribution: { kind: log_normal, mean_log: 5.5, stddev_log: 0.7 }
        fMaxAltitude:                                    # DGCA legal limit ~120m AGL
          generator: core.number
          minimum: 30
          maximum: 120
          distribution: { kind: normal, mean: 80, stddev: 20 }
          unit: m
        fMaxSpeed:
          generator: core.number
          minimum: 5
          maximum: 25
          distribution: { kind: normal, mean: 12, stddev: 4 }
          unit: m
        bObstacleAvoidance:    { generator: core.boolean, distribution: { kind: bernoulli, mean: 0.95 } }

    # ── 2D orthomosaic images (typically 2 per flight) ──
    tblOrthomosaicImages:
      rows: 100
      columns:
        strFileUrl:
          generator: core.pattern
          pattern: 'https://firebasestorage\.googleapis\.com/v0/b/delta-astra/o/ortho_[a-z0-9]{8}\.tif'
        strThumbnailUrl:
          generator: core.pattern
          pattern: 'https://firebasestorage\.googleapis\.com/v0/b/delta-astra/o/thumb_[a-z0-9]{8}\.png'
        iFileSizeBytes:                                  # 5 MB to 500 MB
          generator: core.number
          minimum: 5000000
          maximum: 500000000
          distribution: { kind: log_normal, mean_log: 17, stddev_log: 1.0 }

    # ── 3D models (typically 1 per flight) ──
    tblThreeDModels:
      rows: 50
      columns:
        strFileUrl:
          generator: core.pattern
          pattern: 'https://firebasestorage\.googleapis\.com/v0/b/delta-astra/o/model_[a-z0-9]{8}\.obj'
        strThumbnailUrl:
          generator: core.pattern
          pattern: 'https://firebasestorage\.googleapis\.com/v0/b/delta-astra/o/thumb_[a-z0-9]{8}\.png'
        iFileSizeBytes:                                  # 50 MB to 2 GB
          generator: core.number
          minimum: 50000000
          maximum: 2000000000
          distribution: { kind: log_normal, mean_log: 19, stddev_log: 1.0 }

    # ── Annotations (XOR: parent is exactly one of orthomosaic OR 3D model) ──
    tblAnnotations:
      rows: 250
      columns:
        fXCoord:        { generator: core.number, minimum: -180.0, maximum: 180.0 }
        fYCoord:        { generator: core.number, minimum: -90.0,  maximum: 90.0 }
        fZCoord:        { generator: core.number, minimum: 0.0, maximum: 200.0, null_rate: 0.50 }   # 50% are 2D
        strLabel:
          generator: core.pattern
          pattern: '(Crack|Damage|Beam|Column|Slab|Rebar|Defect) [A-Z][0-9]{1,2}'
      cross_column_rules:
        # Enforces CHECK chk_annotation_parent — XOR violation corrupts the dataset, so block immediately.
        - when: { column: iFKOrthomosaicImageId, populated: true }
          then: { column: iFKThreeDModelId, is_null: true }
          severity: block
        - when: { column: iFKThreeDModelId, populated: true }
          then: { column: iFKOrthomosaicImageId, is_null: true }
          severity: block

    # ── Comments on annotations ──
    tblComments:
      rows: 500
      columns:
        strComment:
          generator: core.text
          minimum: 30      # min characters
          maximum: 200     # max characters

    # ── Measurements (XOR same as annotations; type ↔ unit must match) ──
    tblMeasurements:
      rows: 150
      columns:
        strType:        { generator: core.enum_ref, values: [Distance, Area, Volume] }
        fValue:
          generator: core.number
          minimum: 0.5
          maximum: 1000
          distribution: { kind: log_normal, mean_log: 3, stddev_log: 1.5 }
        strUnit:        { generator: core.enum_ref, values: ["m", "m²", "m³"] }
        strCoordinatesJson:
          generator: core.json
          shape: 'array of [x,y,z] coordinate triples; minimum 2 points, maximum 50'
      cross_column_rules:
        # Type-unit consistency — default severity (error) is fine; bad pairs fail the run.
        - when: { column: strType, eq: Distance }
          then: { column: strUnit, eq: "m" }
        - when: { column: strType, eq: Area }
          then: { column: strUnit, eq: "m²" }
        - when: { column: strType, eq: Volume }
          then: { column: strUnit, eq: "m³" }
        # XOR parent (same pattern as tblAnnotations) — block on violation.
        - when: { column: iFKOrthomosaicImageId, populated: true }
          then: { column: iFKThreeDModelId, is_null: true }
          severity: block
        - when: { column: iFKThreeDModelId, populated: true }
          then: { column: iFKOrthomosaicImageId, is_null: true }
          severity: block

    # ── PDF inspection reports (typically 2 per project) ──
    tblReports:
      rows: 24
      columns:
        strName:
          generator: core.pattern
          pattern: '[A-Z][a-z]{4,8} Site Inspection Report Q[1-4] 202[45]'
        strFileUrl:
          generator: core.pattern
          pattern: 'https://firebasestorage\.googleapis\.com/v0/b/delta-astra/o/report_[a-z0-9]{8}\.pdf'
        iFileSizeBytes:                                  # 500 KB to 50 MB
          generator: core.number
          minimum: 500000
          maximum: 50000000

    # ── Firebase Storage file registry (DDL has CHECKs on URL prefix and file type) ──
    tblFileMetadata:
      rows: 80
      columns:
        strFileName:
          generator: core.pattern
          pattern: '[a-z0-9_]{8,32}\.(jpg|png|pdf|mp4|tif|obj)'
        strFileUrl:                                      # Enforces chk_tblFileMetadata_strFileUrl_domain
          generator: core.pattern
          pattern: 'https://(firebasestorage|storage)\.googleapis\.com/v0/b/delta-astra/o/[a-z0-9_]{8,32}\.[a-z]{3,4}'
        strFileType:                                     # Enforces chk_tblFileMetadata_strFileType
          generator: core.enum_ref
          ref: file_extensions
        iFileSizeBytes:
          generator: core.number
          minimum: 1000
          maximum: 2000000000
        strModule:
          generator: core.enum_ref
          values: [drone_flight, project, annotation, report, user_avatar]

  # ─── Cross-table cardinalities ───
  # Cardinality / orphan_policy / on_delete reflect the FK constraints in schema.sql.
  relationships:

    # tblUserMaster.iFKCustOrganizationId is nullable (ON DELETE SET NULL),
    # so a few users may exist without an org — model that with allow_n_percent.
    - kind: rows_per_parent
      child:  tblUserMaster
      parent: tblCustOrganizations
      mean:   6.0
      distribution: poisson
      cardinality: 1:N
      orphan_policy: allow_n_percent
      orphan_rate: 0.05
      on_delete: set_null

    - kind: rows_per_parent
      child:  tblProjects
      parent: tblCustOrganizations
      mean:   2.4
      distribution: poisson
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

    - kind: rows_per_parent
      child:  tblDroneFlightRequests
      parent: tblProjects
      mean:   5.0
      distribution: poisson
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

    # tblDroneFlights.iFKDroneFlightRequestId is UNIQUE → cardinality is 1:1
    # (every flight maps to exactly one request; ~15% of requests never flown).
    - kind: rows_per_parent
      child:  tblDroneFlights
      parent: tblDroneFlightRequests
      mean:   0.85
      distribution: bernoulli
      cardinality: 1:1
      orphan_policy: forbid
      on_delete: cascade

    - kind: rows_per_parent
      child:  tblOrthomosaicImages
      parent: tblDroneFlights
      mean:   2.0
      distribution: poisson
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

    - kind: rows_per_parent
      child:  tblThreeDModels
      parent: tblDroneFlights
      mean:   1.0
      distribution: bernoulli
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

    - kind: rows_per_parent
      child:  tblComments
      parent: tblAnnotations
      mean:   2.0
      distribution: poisson
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

    - kind: rows_per_parent
      child:  tblReports
      parent: tblProjects
      mean:   2.0
      distribution: poisson
      cardinality: 1:N
      orphan_policy: forbid
      on_delete: cascade

  # ─── Dataset-level validators ───
  validators:
    # Foreign-key integrity (the main FK chains) — block on violation; corrupt FKs poison every downstream join.
    - { kind: core.foreign_key, params: { fk: tblUserMaster.iFKCustOrganizationId,         ref: tblCustOrganizations.iPKCustOrganizationId },         severity: block }
    - { kind: core.foreign_key, params: { fk: tblProjects.iFKCustOrganizationId,           ref: tblCustOrganizations.iPKCustOrganizationId },         severity: block }
    - { kind: core.foreign_key, params: { fk: tblDroneFlights.iFKDroneFlightRequestId,     ref: tblDroneFlightRequests.iPKDroneFlightRequestId },     severity: block }
    # Composite uniqueness on user-role mappings — default severity (error) is fine.
    - { kind: core.unique_across, params: { columns: [tblUserRoles.iFKUserMasterId, tblUserRoles.iFKRoleMasterId] } }
    # XOR parent constraints, dataset-level — block (data corruption).
    - { kind: core.exactly_one_populated, params: { columns: [tblAnnotations.iFKOrthomosaicImageId, tblAnnotations.iFKThreeDModelId] },               severity: block }
    - { kind: core.exactly_one_populated, params: { columns: [tblMeasurements.iFKOrthomosaicImageId, tblMeasurements.iFKThreeDModelId] },             severity: block }

  # ─── Explicit LLM directives ───
  llm:
    output_format: jsonl
    # FK columns: the LLM MUST take the value from the parent FK pool, not synthesize one.
    do_not_invent:
      - tblUserMaster.iFKCustOrganizationId
      - tblProjects.iFKCustOrganizationId
      - tblDroneFlightRequests.iFKProjectId
      - tblDroneFlights.iFKProjectId
      - tblDroneFlights.iFKDroneFlightRequestId
      - tblOrthomosaicImages.iFKDroneFlightId
      - tblOrthomosaicImages.iFKFileFormatMasterId
      - tblThreeDModels.iFKDroneFlightId
      - tblThreeDModels.iFKFileFormatMasterId
      - tblComments.iFKAnnotationId
      - tblReports.iFKProjectId
      - tblFileMetadata.iFKUploadedBy
      - tblAnnotations.iFKOrthomosaicImageId
      - tblAnnotations.iFKThreeDModelId
      - tblMeasurements.iFKOrthomosaicImageId
      - tblMeasurements.iFKThreeDModelId
    # Status-enum columns: the LLM MUST pick from the declared `values:` / `ref:`, never invent a new label.
    must_use_provided_values:
      - tblCustOrganizations.strCustStatus
      - tblUserMaster.strUserStatus
      - tblProjects.strStatus
      - tblDroneFlightRequests.strStatus
      - tblMeasurements.strType
      - tblFileMetadata.strFileType
    prompt_hints:
      realism_target: high
      avoid_phrases:
        - "Real Indian names from celebrities, politicians, sportspeople, or any public figure"
        - "Real PAN numbers, real Aadhaar numbers, real phone numbers from any breach"
        - "Real construction company names (e.g., L&T, DLF, Godrej, Tata, Shapoorji Pallonji, Sobha)"
        - "Real Firebase project IDs other than 'delta-astra'"
        - "Coordinates pointing to real, identifiable construction sites"
```

---

## Three callouts worth knowing for the demo

**1. The XOR check constraint is expressible in the closed grammar.** `chk_annotation_parent` says "exactly one of `iFKOrthomosaicImageId` or `iFKThreeDModelId` is non-null." That single DDL rule becomes two `cross_column_rules` (per-row enforcement) plus one `core.exactly_one_populated` validator (dataset-level enforcement). No expression DSL needed.

**2. The Firebase URL constraint is a regex, but it lives in the grammar.** `core.pattern` accepts a regex; the DDL's `LIKE 'https://firebasestorage.googleapis.com/%'` becomes a precise pattern that bounds bucket name, path shape, file id length, and extension. The LLM cannot drift outside it.

**3. No `construction.*` pack exists — yet the demo still works.** This contract uses only `core.*` and `india.*`. Domain truth (file extensions, Indian metros, project naming patterns) is **inlined** into `reference_data` and `pattern:` directly. Once ten construction projects exist in production, these can be promoted into a `construction.*` pack and contracts shrink. **Same grammar, same envelope — pack adoption is an optimization, not a prerequisite.**

---

*End of Delta Astra `specs.md` example (revision 2026-05-07). Companion universal template: [`specs.md`](./specs-template.md).*
