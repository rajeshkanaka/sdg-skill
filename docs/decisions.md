# Architecture Decision Records — sdg-skill

> Append-only. One decision per H2. Format: `## ADR-NNN: <title>` then
> Context / Decision / Consequences. Never edit a prior ADR; supersede it
> by writing a new one referring to the old by number.

---

## ADR-001: specs.md is a versioned skill artefact, not free-form prose

**Date:** 2026-04-28
**Status:** Superseded by ADR-004 for artifact naming; accepted for Phase-0 prompt structure

### Context
The design brief clarified that Phase 0 needed a structured prompt artifact
any LLM could consume to generate data. Phase 0 named that generated artifact
`specs.md`; ADR-004 supersedes that naming and reserves `specs.md` for the
authored YAML `DatasetContract`.

### Decision
The generated skill artifact has the structure pinned in `PLAN.md` §5: required YAML
frontmatter (`name`, `description`, `version`, `schema_hash`,
`prompt_template_version`, `allowed_providers`, `default_provider`,
`emitted_at_utc`, `emitted_by`) followed by required sections §0–§6.
Validator gate `G09 skill_well_formed` enforces the contract.

### Consequences
- Composer cannot deviate from the template structure.
- Any change to the template bumps `prompt_template_version`.
- Any LLM consuming the generated skill artifact can be tested against the contract.
- Generated skill artifacts become diff-able and auditable across runs.

---

## ADR-002: Vertex Gemini Flash 2.5 + temperature=0 is the Phase-0 default provider

**Date:** 2026-04-28
**Status:** Accepted

### Context
Phase 0 budget is 24 hours. We need one provider working end-to-end for
the milestone target 2026-04-29 12:00 IST. The user's organisation has
Vertex AI configured with Gemini already.

### Decision
- Default provider: `vertex`.
- Default model: `gemini-3-flash-preview` (configurable via the
  `SDG_SKILL_VERTEX_MODEL` env var, set in `.env` or the shell — the CLI
  calls `dotenv.load_dotenv()` at import). Pricing for the supported
  set lives in `sdg_skill/generator/pricing.py`.
- Temperature: `0` (mandatory, not configurable in P0).
- Timeout: 30s per call.
- Retry: exponential backoff, max 3 attempts, jitter.

### Consequences
- Anthropic / OpenAI / Ollama clients deferred to Phase 1.
- Cross-provider eval matrix deferred to Phase 1.
- Cost metering uses Vertex's `usage_metadata`.
- The `provider` field in provenance is mandatory; defaults to `vertex`.

---

## ADR-003: Reflector deferred to Phase 1

**Date:** 2026-04-28
**Status:** Accepted

### Context
Industry-standard AI-first products self-correct via a reflector loop
that feeds validation failures back to the LLM. The 24-hour Phase-0
budget cannot accommodate a robust reflector implementation.

### Decision
Phase 0 ships single-shot generation. If validation fails, the run fails.
Phase 1 introduces `sdg_skill/reflector/refine.py` (T42 in TASKS.md),
bounded by `SDG_SKILL_MAX_REFLECT_ITERATIONS` (default 2).

### Consequences
- Phase 0 demo must be tuned (volumes + prompt) to land green on first try.
- The composer's §6 "constraint budget" instruction is the Phase-0
  substitute for a reflector — it biases the LLM toward constraint-aware
  emission via Self-Refine prompting.
- A Phase-0 failure mode is "rerun" (manual). A Phase-1 failure mode is
  "reflect" (automatic).

---

## ADR-004: specs.md is authored input; skills.md is generated output

**Date:** 2026-05-06
**Status:** Accepted

### Context

Phase 0 used `specs.md` to mean the generated prompt/skill artifact. That
overloaded the pivot vocabulary: the authored YAML `DatasetContract`
needs its own stable name, and the generated LLM-facing prompt needs a
different stable name.

### Decision

`specs.md` is the authored YAML `DatasetContract` template/contract supplied
with `schema.sql`. `skills.md` is the generated, versioned, hash-bound
LLM-facing prompt/skill artifact composed from `schema.sql + specs.md +
domain packs`.

### Consequences

- Documentation must not use `specs.md` as the canonical name for the
  generated prompt artifact.
- Existing Phase-0 code paths and filenames that still write `specs.md` are
  legacy compatibility details until the planned output rename lands.
- Provenance distinguishes `spec_hash` (authored contract input) from
  `skills_hash` (rendered prompt output).

---

## ADR-009: spec.schema_ref → spec.schema_reference (legacy alias kept)

**Date:** 2026-05-07
**Status:** Accepted

### Context

`spec.schema_ref` was a free-form string, throwing away the integrity
primitive research §A calls out: pin the DDL by sha256. Phase E increment 1
needed a structured object so the composer can stamp `path`, `sha256`,
and `ddl_flavor`, and the validator can refuse a YAML whose pin disagrees
with the parsed DDL.

### Decision

`spec.schema_reference` is now a `{path, sha256, ddl_flavor, ddl_version?,
pinned_at?}` object. The legacy `spec.schema_ref` string is kept as a
backward-compatible alias via `oneOf` — exactly one of the two must be
present. The composer always emits the new shape; `form_from_yaml`
accepts either. `validator.verify_sha_match()` surfaces a typed
`sha_mismatch` issue when the pin disagrees with the parsed DDL.

### Consequences

- New contracts pin DDL bytes; renaming the file or swapping its
  contents breaks loudly instead of silently.
- Files written before increment 1 keep loading.
- Parser normalizes `\r\n → \n` before hashing because browser-side
  multipart upload would otherwise produce a different SHA than a raw
  JSON post.

---

## ADR-010: null_policy ships with MCAR/MAR/MNAR (Rubin 1976)

**Date:** 2026-05-07
**Status:** Accepted

### Context

Reportcard §8 was D — the schema mentioned `null_rate` but had no field
for the *missingness mechanism*. Research §C calls this the single most
overlooked control: rate alone gives a synthetic dataset that fails
correctness checks because it doesn't say *why* values are missing.

### Decision

Add `spec.null_policy: { default_null_rate, mechanism, per_column[] }`.
`mechanism` is one of `MCAR`, `MAR`, `MNAR` (Rubin 1976). Composer emits
the block when the form sets defaults OR any column has a `null_rate`;
`form_from_yaml` reads it back round-trip.

### Consequences

- Per-column `null_rate` is now first-class and surfaced in the UI's
  ConfigureModal as a slider.
- The composer always emits a `generator` for every column (defaults to
  `core.lorem_short`) so a column with only a `null_rate` still
  validates.
- HIPAA/GDPR taxonomy and disclosure-risk metrics remain follow-up work
  (path B+ → A−).

---

## ADR-011: composer auto-lifts FK columns into spec.llm.do_not_invent

**Date:** 2026-05-07
**Status:** Accepted

### Context

Reportcard §10 was the worst-graded section (F). The contract had no
LLM-pragmatic block — token budget, output format, refusal handling,
content safety. The most LLM-relevant primitive (do not invent FK
values) lived only as `do_not_invent: true` per-column, never lifted to
a top-level list the LLM can reason about as a single instruction.

### Decision

Add `spec.llm` (LLMDirectives) with `preferred_model`,
`token_budget_per_row`, `batch_size`, `output_format` enum,
`refusal_handling`, `content_safety` (block categories +
`pii_invention_policy`), `do_not_invent[]`, and `prompt_hints` (realism
/ voice / avoid phrases). The composer auto-populates `do_not_invent[]`
from every parsed FK column ("table.column", lex-sorted) so the LLM
gets a single canonical list of "must source from parent" references.
When `compliance != none`, the composer defaults
`content_safety.pii_invention_policy: forbid`.

### Consequences

- Generated specs.md is now an executable prompt-pack, not just an
  authoring document.
- `do_not_invent[]` is a derived field — `form_from_yaml` does not
  round-trip it; the composer rebuilds it from the parsed FK metadata
  every time.
- `validate_yaml(text, schema_path, parsed=None)` semantics extend to
  emit a `sha_mismatch` issue when `parsed` is supplied. Symmetrical
  with this ADR's "the composer trusts the parsed schema as source of
  truth, not the YAML's pin."

---

## ADR-012: parser strips and regex-extracts ALTER TABLE FKs

**Date:** 2026-05-07
**Status:** Accepted

### Context

PostgreSQL allows breaking a circular FK between two tables by declaring
the columns first and adding the constraint later via `ALTER TABLE …
ADD CONSTRAINT … FOREIGN KEY`. Delta Astra uses this pattern for the 8
audit FKs on its 4 master tables (`tblRoleMaster`,
`tblFileFormatMaster`, `tblCustOrganizations`, `tblUserMaster`).

`sqlglot` 27.x falls back to an opaque `Command` node for these statements
and emits a "contains unsupported syntax" warning. The original parser
only walked `exp.Create` AST nodes, so those 8 FKs silently disappeared
from the parsed schema — and from the composer's auto-built
`spec.llm.do_not_invent[]` list. The composer was under-counting FKs by
~15% on a real schema; the e2e test caught it only because its bound
was loose (`>= 5`).

### Decision

The parser runs a regex pre-pass over the raw DDL:

1. `_extract_alter_table_fks(ddl)` walks every `ALTER TABLE … ADD
   CONSTRAINT … FOREIGN KEY (col) REFERENCES other(col)` clause, including
   multiple comma-separated `ADD CONSTRAINT` clauses inside one
   statement, and returns `{table: {col: (ref_table, ref_col)}}`.
2. `_strip_unsupported(ddl)` removes the statements sqlglot cannot model
   (`CREATE EXTENSION`, `CREATE OR REPLACE FUNCTION … $$ … $$`, and
   `ALTER TABLE …`) before sqlglot parses the file.
3. Extracted FKs are merged onto matching `ParsedColumn` entries —
   inline `REFERENCES` always wins; ALTER TABLE fills only when
   `fk_target is None`.
4. `logging.getLogger("sqlglot").setLevel(logging.ERROR)` is set at
   module load as a belt-and-braces guard against future sqlglot
   warning patterns.

### Consequences

- 8 missed FKs on Delta Astra recovered; `do_not_invent[]` lifts from
  44 to 52 entries.
- Topological sort changed to reflect the real dependency graph;
  `tblUserMaster` now precedes `tblRoleMaster` because the latter has an
  audit FK to the former. The cycle (`tblCustOrganizations` ↔
  `tblUserMaster`) is broken by the existing min-unmet-deps tiebreak.
- The contract pin SHA is computed from the **full, unstripped** DDL —
  this decision must not invalidate previously-saved `specs.md` files.
- Composite-FK ALTER TABLE statements (`FOREIGN KEY (a, b) REFERENCES …`)
  are out of scope; the regex assumes single-column FKs. Filed as a
  follow-up if a real schema needs it.

---

## ADR-013: SHA-keyed parse cache for the FastAPI surface

**Date:** 2026-05-07
**Status:** Accepted

### Context

The UI debounces `/compose` per keystroke, so a fast-typing author can
issue 5-10 compose calls per second. Each call re-runs `parse_ddl()` on
the full DDL — ~150 ms for the Delta Astra fixture — and re-emits the
sqlglot warnings the user just stripped. That is wasted work and ugly
log noise.

### Decision

`api.py` gains an `_parse_cached(raw_ddl, flavor)` helper backed by an
`OrderedDict` keyed on `(sha256(LF-normalized_ddl), flavor)`, max 32
entries, LRU eviction. A `threading.Lock` guards the OrderedDict so the
FastAPI threadpool can hammer it safely. Concurrency is handled by
double-checked locking: concurrent first-time misses on the same key
may all run `parse_ddl` independently, but the first writer wins and
subsequent threads return the winner's `ParsedSchema`.

The newline normalization in the cache key matches `parse_ddl`'s SHA
behavior, so a multipart-uploaded DDL (browser CRLF-normalized) and a
raw JSON repost of the same DDL collapse to the same cache slot.

### Consequences

- Fast-path repeats now cost only the SHA computation (~3 ms for a
  ~30 KB DDL).
- The cache is per-process; restart loses it. That's intentional — it
  is a request-debounce optimization, not a persistence layer.
- The `/load` endpoint does not parse, so it does not interact with the
  cache. The other three endpoints (`/parse`, `/compose`, `/validate`)
  share one cache.

---

## ADR-014: Lock Vertex provider default to `gemini-3-flash-preview` at `GOOGLE_CLOUD_LOCATION="global"`

**Date:** 2026-05-07
**Status:** Accepted

### Context

The AUTODRIVE-ESSENTIALS plan named `gemini-3-flash-preview` as the
Phase-0 default. The first live probe against Vertex with
`GOOGLE_CLOUD_LOCATION="us-central1"` for project `adktalentpulse360`
returned `404 Not Found` for that model id; an interim ADR draft
proposed falling back to `gemini-2.5-flash`. A second probe against
the same project with `GOOGLE_CLOUD_LOCATION="global"` succeeded:
`text="ready"`, `prompt_token_count=7`, `candidates_token_count=1`,
`thoughts_token_count=21`, `total_token_count=29`,
`model_version="gemini-3-flash-preview"`. The 404 was therefore not a
project-access gate but a region-publication fact: the preview model
is exposed only at the global Vertex endpoint.

### Decision

The Vertex client default is `gemini-3-flash-preview` with
`temperature=0.0` and `top_p=0.95`. The default is owned by
`sdg_skill.generator.llm_clients.vertex.VertexClient.__init__`. The
constructor enforces a defence-in-depth check: when the model id
starts with `gemini-3-`, `GOOGLE_CLOUD_LOCATION` must be `global`.
Any other location raises `MissingVertexEnvError` at construction so
the misconfiguration cannot silently surface as a 404 mid-run.

The pricing module retains an entry for `gemini-2.5-flash` as a
documented fallback for sites that want the GA model. The
`gemini-3-flash-preview` entry mirrors the 2.5-flash rates because
Google has not yet published a public list price for the preview
model; the value is marked approximate via
`provenance.llm.usd_cost_approximate=true`. Output-token pricing on
both models bills thinking tokens together with visible candidate
tokens, so `UsageMetadata.output_tokens` is the sum of the two.

### Consequences

- Every Phase-0 demo run is reproducible against a single model id at
  a single endpoint (`global`).
- Thinking-token usage is reflected in the cost line written to
  provenance, even though the tokens are hidden from the response
  body. A short-prompt, low-`max_output_tokens` call still incurs a
  measurable thinking-token bill.
- A regional location such as `us-central1` is rejected at construction
  for `gemini-3-*` models. Operators who must run a regional endpoint
  pass `model="gemini-2.5-flash"` explicitly.
- The pricing table is intentionally small (two models). Adding more
  is a one-line change plus a hand-checked cost test.

---

## ADR-015: Authored `specs.md` flows into the runtime composer end-to-end

**Date:** 2026-05-08
**Status:** Accepted

### Context

The investigation in `docs/plans/INVESTIGATION-spec-runtime-disconnect.md`
confirmed that the runtime CLI (`sdg-skill compose | demo`) never read
the authored `specs.md` DatasetContract that the project team produced
via the authoring tool. Every runtime call synthesised a 38-line
placeholder (`name: demo-run` + per-table `rows: 10`) and wrote it
into the run dir. The 688-line authored contract at
`examples/delta-astra/expected-specs.md` sat untouched.

Three of the ten validator gates (G05 xor_parent, G06 file_url_domain,
G08 null_rates) always scope-skipped because their inputs only exist
in the authored contract. `provenance.spec_sha256` hashed the
placeholder bytes — the skill identity tuple `(schema_hash, spec_hash,
skills_hash)` did not capture what the team actually authored.

### Decision

Ship a runtime contract loader and wire it through `compose` + `demo`:

1. **`sdg_skill/composer/contract_loader.py`** loads the authored YAML,
   validates it against `schemas/contract-v1.schema.json`, verifies
   `spec.schema_reference.sha256` against the LF-normalised SHA of the
   supplied DDL when present, accepts the legacy `spec.schema_ref`
   form (no SHA pin) for backward compatibility, and returns
   `(contract_dict, contract_sha256)`.
2. **`compose()`** accepts an optional `contract` and `contract_sha256`
   kwarg. The rendered skill carries a §0a *Contract directives* block
   when the contract declares `spec.llm`, a §3 *Contract hints* table
   per table when the contract declares per-column generators /
   distributions / null_rates / PII tags / `do_not_invent` FK markers
   (with the FK target path), and a §4 *Author-supplied bans* item
   when `spec.banned` is present. `compose_meta` carries a new
   `contract_sha256` field (sha-256 of the *authored* YAML bytes),
   distinct from `spec_hash` (sha-256 of the *rendered* skill) which
   keeps its existing semantics so downstream readers do not break.
3. **`sdg-skill compose`** gains `--spec <path>`. The authored YAML is
   copied byte-for-byte into the run dir as `specs.md` so the
   downstream `validate` verb reads the team's contract, not a stub.
4. **`sdg-skill demo`** gains `--spec <path>` and `--no-spec`. Default
   behaviour: a sibling `<schema_dir>/specs.md` is auto-loaded when
   present. With no explicit `--spec` and no sibling, demo fails with
   a clear remediation hint. `--no-spec` opts into the legacy
   placeholder synthesis with a loud `WARN: running without authored
   contract; G05 / G06 / G08 will scope-skip; output is schema-aware
   only` line. Passing both `--spec` and `--no-spec` is rejected as
   contradictory.
5. Demo's `provenance.spec_sha256` hashes the *authored* YAML bytes
   when a contract was loaded, so the skill identity tuple finally
   captures the team's contract.

### Consequences

- The README's "two-input → one-output" story matches the runtime.
- Authored contract grammar (per-column generators, PII tags, FK
  `do_not_invent` markers, distributions, null_rates, llm directives,
  banned list) reaches the LLM via the rendered skill. Verified end-
  to-end: composing `examples/delta-astra/schema.sql` with
  `examples/delta-astra/expected-specs.md` lifts the rendered skill
  from ~25 KB to 45,915 B; substrings `india.phone`, `india.city`,
  `india.pin_code`, `core.uuid_v4`, `core.fk_reference`,
  `do_not_invent (reuse from tblCustOrganizations.iPKCustOrganizationId)`,
  and `is_pii=true, policy=synthetic` all surface in §3.
- G05 / G06 / G08 run for real when the contract declares
  `relationships.xor_parent`, `relationships.file_url_domain`, and
  `null_policy.per_column` blocks. The existing positive gate fixture
  already exercises G08 against a contract that declares one
  per-column null_rate; this remains a regression test.
- `provenance.spec_sha256` distinguishes runs whose authored contracts
  differ. The skill identity tuple is meaningful again.
- The placeholder synthesis path remains, hidden behind the explicit
  `--no-spec` opt-in. Migration is a one-line change for any operator
  who relied on the silent default (add `--no-spec` or author a
  `specs.md` next to the schema).
- The shipped 688-line example contract at
  `examples/delta-astra/expected-specs.md` is no longer aspirational —
  it now drives runtime behaviour when supplied via `--spec`.
- The strict JSON schema's table-name regex `^tbl[A-Za-z0-9_]+$` and
  the `relationships` block's `kind: rows_per_parent` constant are
  preexisting constraints that this ADR does not change. Projects
  that need `xor_parent` / `file_url_domain` relationships in a
  schema-validated authored contract will require a v1 schema
  amendment in a separate ADR; today the gates' tolerant readers
  accept the relaxed YAML in fixtures.

---

## ADR-NNN: <title>  (template — copy this block for new ADRs)

**Date:** YYYY-MM-DD
**Status:** Proposed | Accepted | Superseded by ADR-MMM

### Context

### Decision

### Consequences
