# CTO Presentation Script: sdg-skill Contract Pivot

## 1. Opening (30 seconds)

Today I want to show the corrected direction for `sdg-skill`.

The vocabulary is now clean: `specs.md` is the team-authored YAML
`DatasetContract`, and `skills.md` is the generated LLM-facing skill. That
split matters because it separates domain truth, which the project team owns,
from prompt engineering, which the tool owns.

## 2. Problem We Are Solving (1 minute)

Teams need high-quality seed data without writing one-off Faker scripts for
every schema. A schema alone tells us table structure, but it does not capture
domain intent such as realistic ranges, value distributions, compliance rules,
or cross-column behavior.

The solution is to make domain intent explicit in a reusable file. That file is
`specs.md`.

The tool then turns `schema.sql + specs.md` into `skills.md`, which any capable
LLM can follow to produce CSV seed data. We still validate the LLM output; we do
not trust it blindly.

## 3. Permanent Vocabulary (1 minute)

First, `specs.md` is the developer-authored `DatasetContract`. It sits beside
`schema.sql` and describes the domain rules in a fixed grammar.

Second, `skills.md` is the generated, LLM-facing prompt artifact. It is already
in the right shape and should be treated as the final AI skill output.

So the permanent flow is:

```text
schema.sql + specs.md -> composer -> skills.md -> LLM -> CSV seed data -> validator
```

## 4. Why This Architecture Holds Across Domains (2 minutes)

The key design choice is a closed grammar. Every team uses the same envelope:
`apiVersion`, `kind`, `metadata`, and `spec`. They do not invent keys or write a
new mini-language. They only fill controlled slots: generators, ranges, enums,
distributions, relationships, validators, and banned values.

That gives us two things at the same time:

1. Enough flexibility for medical, trading, banking, real estate, image, and
   generic schemas.
2. Enough structure for CI validation, provenance, repeatability, and audits.

Domain-specific richness comes from versioned packs. For example, a medical pack
can provide ICD-10 generators and PHI validators. A trading pack can provide
tick-size alignment and market-hour rules. The core grammar stays stable.

## 5. Why `skills.md` Is the Right Generated Artifact (1 minute)

`skills.md` is already doing the right job. It gives the LLM a clear role,
strict output format, table order, row counts, constraints, and validation
expectations. It is provider-agnostic, so the same generated skill can be used
with Vertex Gemini, Claude, OpenAI, or local models.

That is why we should not rename or weaken `skills.md`. It is the polished
deliverable.

## 6. Demo Sequence (4 minutes)

1. Open `README.md` and show the cleaned flow:
   `schema.sql + specs.md -> skills.md -> LLM -> CSVs -> validator`.
2. Open `docs/specs-template.md` and show that `specs.md` is a fixed YAML
   contract, not free-form prose.
3. Open `docs/specs-astra-filled-example.md` and show Delta Astra-specific
   rules expressed inside the same envelope.
4. Run or describe `python test_schema.py` to show the contract schema accepts
   valid examples and rejects invented keys, bad generator namespaces, and
   malformed predicates.
5. Open a generated `skills.md` artifact and show the final LLM instructions:
   role, output format, table order, constraint budget, failure recovery, and
   emission protocol.
6. Close with the validation story: generated CSVs must pass row counts, foreign
   keys, uniqueness, enums, XOR constraints, URL patterns, distributions, null
   rates, structure, and content safety.

## 7. Decision Requests (1 minute)

The sign-off I need is on the contract boundary:

1. `specs.md` is the permanent authored contract name.
2. `skills.md` is the permanent generated prompt/skill name.
3. The v1 grammar stays closed by default; extensions come through versioned
   domain packs.
4. We keep validation outside the LLM. The LLM generates; our gates decide if
   the run is acceptable.

## 8. Closing Message (30 seconds)

The cleanup is now clear and practical: teams author `specs.md`; `sdg-skill`
generates `skills.md`; the LLM produces CSVs; our validator decides whether the
output is good enough. That gives us domain flexibility without letting every
team invent a new format.
