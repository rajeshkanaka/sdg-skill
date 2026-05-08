# Delta Astra — live Vertex demo (post-v5 wiring)

**Date:** 2026-05-08. **Run id:** `20260508-085042Z-57963cd0`.
**Provider:** Vertex AI Gemini (`gemini-3-flash-preview`, `LOCATION=global`).
**Cost:** $0.270503. **Wall clock:** 398.4s (~6.5 min). **Rows per table:** 20.

This is the first end-to-end live run that exercises the
`compose --spec → generate → validate` path **with the authored
DatasetContract folded in** (commits `2ef551d` + `8ab7b7c`). It is
the empirical signal F2 in `docs/plans/SPECS-MD-v5-REVIEW.md` was
asking for.

## What's in this directory

| File | What |
|---|---|
| `skills.md` | The 46,115-byte rendered skill (post-v5 newline fix). The Contract hints table renders one row per physical line. |
| `specs.md` | The authored DatasetContract — copied verbatim from `examples/delta-astra/expected-specs.md`. Byte-identical to the source. |
| `parsed_schema.json` | The structured ParsedSchema — what the LLM was asked to honour. |
| `compose_meta.json` | schema_hash + spec_hash + contract_sha256 + table count. |
| `manifest.json` | run_id + emitted_at + row counts + per-CSV hashes. |
| `provenance.json` | LLM provider + model + usd_cost + per-table token counts + redacted prompts. |
| `validation_report.json` | Gate G01–G10 results, see summary below. |
| `data/*.csv` | 16 LLM-generated CSVs. **This is what Gemini actually produced.** |

## Gate results (live)

| Gate | Status | Reason |
|---|---|---|
| **G01** row counts | **fail** | row counts capped at 20 for cost; contract declares 80–120 per table. Re-run without `--rows-per-table 20` for an honest pass. |
| **G02** FK resolution | **pass** | **960 FK values resolved cleanly.** This is the discriminator — the LLM honoured every `do_not_invent` marker and reused parent PK values. |
| **G03** UNIQUE/PK | **pass** | 23 constraints satisfied. |
| **G04** enum | **pass** | 5 enum columns satisfied. |
| **G05** xor_parent | skip | not declared in this contract. |
| **G06** file_url_domain | skip | not declared in this contract. |
| **G07** content quality | **pass** | no obvious filler; high-cardinality columns within threshold. |
| **G08** null_policy | skip | this contract declares no `null_policy.per_column`. |
| **G09** skill well-formed | **pass** | 7/7 headings, 46115 bytes. |
| **G10** safety | **pass** | no unsafe content found. |

**6 pass / 1 fail / 3 skip.** The single fail is artificial (row-count
cap), not a content defect. The three skips are content the contract
did not declare. The wiring works — the LLM is now contract-aware.

## Sample of what Gemini produced

`tblCustOrganizations.csv` (5/20 rows shown):
```
iPKCustOrganizationId,strCustName,...,strCity,strCountry,strPinCode,...
4708967a-...-999999999901,"Skyline Infrastructure Ltd",...,New Delhi,India,110001,Active,...
4708967a-...-999999999902,"Green Valley Developers",...,Gurugram,India,122001,Active,...
4708967a-...-999999999903,"Apex Mining Corp",...,Dhanbad,India,826001,Active,...
4708967a-...-999999999904,"Coastal Surveyors Group",...,Mumbai,India,400002,Active,...
4708967a-...-999999999905,"Heritage Restoration Inc",...,Jaipur,India,302001,Inactive,...
```

`tblUserMaster.csv` (FK column `iFKCustOrganizationId` reuses the parent
PK pool — note `4708967a-...01`, `02`, etc., never invented):
```
iPKUserMasterId,iFKCustOrganizationId,strFirebaseUid,strFirstName,...
5f1e7c2a-...-2d01,4708967a-...-999999999901,fb-uid-001,Arjun,Mehta,arjun.mehta@example.org,+91-98765-43210,...
5f1e7c2a-...-2d02,4708967a-...-999999999902,fb-uid-002,Priya,Sharma,priya.sharma@example.org,+91-98765-43211,...
5f1e7c2a-...-2d03,4708967a-...-999999999903,fb-uid-003,Rohan,Gupta,rohan.gupta@example.org,+91-98765-43212,...
```

The `india.city`, `india.pin_code`, and `india.phone` generators
declared in `expected-specs.md` clearly drove the model — these are
real Indian metros, real PIN codes, real `+91-NNNNN-NNNNN` phone
patterns. Names follow the `pii.policy=synthetic` rule (synthetic but
realistic Indian first/last names). FKs reuse the parent pool —
`do_not_invent` worked.

## Reproducing

```bash
export GOOGLE_APPLICATION_CREDENTIALS="$(pwd)/key.json"
export GOOGLE_GENAI_USE_VERTEXAI=1
export GOOGLE_CLOUD_LOCATION=global
export GOOGLE_CLOUD_PROJECT=adktalentpulse360

uv run sdg-skill demo \
  --schema examples/delta-astra/schema.sql \
  --spec   examples/delta-astra/expected-specs.md \
  --provider vertex \
  --rows-per-table 20
```

Drop `--rows-per-table 20` for the honest 80–120-per-table run that
will land G01 in PASS as well; expect ~$1.00 spend and ~12 min wall.
