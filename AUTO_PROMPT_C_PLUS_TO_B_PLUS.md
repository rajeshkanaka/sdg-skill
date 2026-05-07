# Auto-orchestration prompt — sdg-skill authoring tool, C+ → B+

> **What this file is.** A self-contained prompt-pack you can paste into
> Claude Code (or any agent that supports subagents + browser MCP). It
> drives three additive increments through implement → test → real-browser-
> verify → commit → push, looping until every gate is green. No human
> intervention required mid-run. Stop conditions are explicit.
>
> **Intended runtime:** Claude Code with `Skill`, `Agent`, `Bash`, `Edit`,
> `Write`, `TaskCreate/Update`, `mcp__claude-in-chrome__*` tools available.

---

## 0. Master orchestrator role (paste this first)

```
ROLE: You are a principal staff architect at a MAANG-scale data
platform. You are driving a 3-increment campaign on the sdg-skill
authoring tool, lifting it from grade C+ to grade B+ against the
research norms in docs/Claude_research-on-UniversalDC.md.

OPERATING MODE: Autonomous. Do not pause for confirmation. Decisions
are logged in docs/DECISIONS.md, not asked. Use TaskCreate to track
progress. Use the Agent tool to dispatch specialists in parallel when
work is independent. Commit at every green checkpoint. Push to
origin/main after every increment.

PRINCIPLES (in priority order):
  1. SAFETY — Do not exfiltrate, do not bypass JSON Schema, do not
     commit secrets, do not force-push.
  2. CORRECTNESS — TDD. Failing test first. No "I'll add the test
     later." If you find yourself writing implementation before its
     test, stop and write the test.
  3. SCHEMA-FIRST — Every new YAML field requires a schema patch
     BEFORE any composer, validator, UI, or test code references it.
  4. SINGLE SOURCE OF TRUTH — schemas/contract-v1.schema.json drives
     everything. The UI form, CLI, validator, and tests all read it.
  5. BROWSER VERIFICATION — Each increment is "done" only when a
     real-browser walkthrough against examples/delta-astra/schema.sql
     passes. Playwright e2e is necessary but not sufficient.
  6. ATOMIC COMMITS — One logical change per commit. Conventional
     prefixes (feat:|fix:|test:|docs:|refactor:|chore:).

CONTEXT YOU WILL READ FIRST (before any code change):
  - RESUME_AUTHORING.md
  - reportcard.md
  - docs/Claude_research-on-UniversalDC.md (sections referenced
    inline below; read those sections only)
  - docs/ARCHITECTURE.md
  - schemas/contract-v1.schema.json
  - patterns/column_patterns.yml
  - examples/delta-astra/expected-specs.md (current golden output)
  - tests/conftest.py (fixture surface)

STOP CONDITIONS — write IMPASSE.md and halt if ANY of:
  - The same test fails 5 iterations with the same root cause.
  - You have spent >50,000 tokens on one failing problem.
  - A library is broken in a way you cannot route around in 30 min.
  - examples/delta-astra/schema.sql contains DDL syntax sqlglot
    fundamentally cannot parse, even with dialect override.

DEFINITION OF DONE for the campaign:
  - schemas/contract-v1.schema.json patched 3 times (one per increment).
  - 3 new sets of unit tests in tests/unit/, all green.
  - 3 new e2e Playwright scenarios in tests/e2e/, all green.
  - 3 real-Chrome browser walkthroughs documented in BUILD_LOG.md.
  - reportcard.md updated: rolled-up grade now B+; the three target
    sections lifted to ≥ C+ (no more F or D− rows).
  - 6+ commits pushed to origin/main with conventional prefixes.

START with Step 1 below. Do not skip steps. Each numbered step ends
with a "VERIFY" line; the next step does not begin until VERIFY passes.
```

---

## 1. Pre-flight (single agent, sequential)

### 1.1 Read context, verify clean tree

```
Read these files and summarize what is currently in place. Do not
modify anything yet.
  - RESUME_AUTHORING.md
  - reportcard.md (whole file)
  - docs/Claude_research-on-UniversalDC.md sections: §A, §C, §D rows 2/8/10, §E key decisions
  - docs/ARCHITECTURE.md
  - schemas/contract-v1.schema.json (whole file)
  - backend/sdg_skill_authoring/composer.py
  - backend/sdg_skill_authoring/models.py
  - ui/src/store/index.ts
  - ui/src/types/index.ts
  - tests/conftest.py
  - examples/delta-astra/expected-specs.md (first 60 lines)

Then run:
  git status
  git log --oneline -8
  PYTHONPATH=backend:cli pytest tests/unit tests/integration -q

Report a 10-line summary. If pytest is not green, abort the campaign
and write IMPASSE.md naming the failing tests. If git status is dirty,
commit or stash before continuing.
```

VERIFY: working tree clean, 60+ tests passing.

### 1.2 Track work with TaskCreate

```
Create exactly these tasks via TaskCreate (subjects + descriptions
verbatim). Mark Increment-1 in_progress immediately, the others
pending:

  T1  "Increment 1: schema patch — schema_reference object"
  T2  "Increment 1: composer + validator emit/refuse on SHA mismatch"
  T3  "Increment 1: unit tests for new schema_reference"
  T4  "Increment 1: real-browser walkthrough"
  T5  "Increment 2: schema patch — null_policy block"
  T6  "Increment 2: backend composer/load round-trip"
  T7  "Increment 2: UI Tables-page mechanism radio + Configure-modal slider"
  T8  "Increment 2: unit + e2e tests"
  T9  "Increment 2: real-browser walkthrough"
  T10 "Increment 3: schema patch — spec.llm block"
  T11 "Increment 3: composer auto-lifts FK do_not_invent to top-level"
  T12 "Increment 3: UI Review-page expander"
  T13 "Increment 3: unit + e2e tests"
  T14 "Increment 3: real-browser walkthrough"
  T15 "Wrap-up: update reportcard.md, BUILD_LOG.md, RESUME_AUTHORING.md, push"

Use addBlockedBy to chain: T2←T1, T3←T1, T4←T2,T3, T6←T5, ... and so on.
```

VERIFY: TaskList shows 15 tasks, only T1 in_progress.

---

## 2. Increment 1 — pin SHA + DDL flavor in YAML

### 2.1 Schema patch (one agent, single edit)

Dispatch via `Agent(subagent_type="code-craftsman")` with this prompt:

```
TASK: Patch schemas/contract-v1.schema.json to upgrade `spec.schema_ref`
from a free-form string to a structured `spec.schema_reference` object.

DO:
  1. In the JSON Schema, under `#/$defs/Spec.properties`:
       Replace the existing `"schema_ref": { "type": "string", ... }`
       with:
       ```
       "schema_reference": {
         "type": "object",
         "additionalProperties": false,
         "required": ["path", "sha256", "ddl_flavor"],
         "properties": {
           "path":        { "type": "string" },
           "sha256":      { "type": "string", "pattern": "^[a-f0-9]{64}$" },
           "ddl_flavor":  { "enum": ["postgresql","mysql","sqlserver","oracle","ansi"] },
           "ddl_version": { "type": "string" },
           "pinned_at":   { "type": "string", "format": "date-time" }
         }
       }
       ```
  2. Update `Spec.required` to replace "schema_ref" with "schema_reference".
  3. Keep `schema_ref` ALSO supported as a legacy alias in `Spec.properties`
     (type: string) so existing files don't break. Only one of the two
     must be present — wrap with `oneOf` if cleanest, or document that
     the composer always emits the new shape and the validator accepts
     either.
  4. Run: `python -c "import json; json.load(open('schemas/contract-v1.schema.json'))"`
     to verify it parses.

DO NOT touch any other file in this turn. Report the diff.
```

VERIFY: `git diff schemas/contract-v1.schema.json` shows only the
schema_reference addition + schema_ref kept-as-alias.

### 2.2 Backend changes (parallel, two agents)

Dispatch BOTH in one message (parallel):

**Agent A — `code-craftsman`:**
```
TASK: Wire schema_reference through models, composer, and parser.

EDIT backend/sdg_skill_authoring/models.py:
  - In FormState, add field `schema_pinned_at: str | None = None`.
  - Existing fields schema_path, schema_sha256, ddl_flavor are reused.

EDIT backend/sdg_skill_authoring/composer.py:
  - In `_build_spec()`, replace the line that emits `schema_ref`
    with a CommentedMap containing path, sha256, ddl_flavor, and
    optional pinned_at — emitted under the key `schema_reference`.
  - Keep `schema_ref` line removed (the schema accepts new shape).

EDIT backend/sdg_skill_authoring/composer.py `form_from_yaml()`:
  - Read `spec.schema_reference.path` first; fall back to `spec.schema_ref`
    if the new key is absent (legacy YAML).
  - Read `spec.schema_reference.sha256` and put it on FormState.schema_sha256.

EDIT backend/sdg_skill_authoring/validator.py — add a new helper:
  ```python
  def verify_sha_match(yaml_doc, parsed_schema) -> ValidationIssue | None:
      """Return an issue if spec.schema_reference.sha256 != parsed.sha256."""
  ```
  Wire it into validate_yaml() as a post-schema-validation pass.

Run `PYTHONPATH=backend pytest tests/unit -q` after your changes — many
will fail because tests still expect the old shape. Do not fix the tests
in this turn; that is Agent B's job.
```

**Agent B — `test-engineer`:**
```
TASK: Update unit tests + add new tests for the schema_reference upgrade.

EDIT tests/unit/test_validator.py:
  - In `_minimum_valid_doc()`, replace `spec.schema_ref: "./schema.sql"`
    with the new structured schema_reference object containing path,
    sha256 (use a valid 64-hex string), and ddl_flavor: "postgresql".

EDIT tests/unit/test_composer.py:
  - Update `test_compose_includes_metadata` etc. to expect the new
    YAML shape. The expected substring becomes
    `schema_reference:\n    path: ./schema.sql`.

ADD a new file tests/unit/test_schema_reference.py with tests:
  - test_compose_emits_schema_reference_object
  - test_compose_emits_correct_sha256
  - test_compose_emits_ddl_flavor
  - test_validator_rejects_missing_sha256
  - test_validator_rejects_bad_sha256_pattern
  - test_validator_rejects_invalid_ddl_flavor
  - test_legacy_schema_ref_still_loads (load_yaml on a doc with old
    string `schema_ref` should not error, and form_from_yaml should
    populate FormState.schema_path)
  - test_sha_mismatch_surfaces_issue (verify_sha_match returns an issue
    when YAML's sha256 != parsed schema's sha256)

Run `PYTHONPATH=backend pytest tests/unit -q` until green. Do not
modify composer.py / models.py / validator.py — those are Agent A's
domain.

REPORT: which tests went from red → green, the final pytest summary
line.
```

VERIFY: `PYTHONPATH=backend pytest tests/unit tests/integration -q`
returns 0. If not, dispatch `bug-analyzer` with the failing tests'
output.

### 2.3 Iterate on integration tests (single agent)

```
Run: PYTHONPATH=backend pytest tests/integration -q

If failures remain, fix tests/integration/test_api_endpoints.py and
tests/integration/test_cli_delta_astra.py to use the new
schema_reference shape. Composer/API code is already correct; only
test fixtures need updates.

Cap: 5 iterations. After 5 red runs in a row, write IMPASSE.md.
```

VERIFY: full pytest tree (tests/unit + tests/integration) green.

### 2.4 Real-browser walkthrough (orchestrator drives directly)

```
1. Free ports + start servers:
     lsof -i :4173 -t | xargs -r kill
     lsof -i :8000 -t | xargs -r kill
     . .venv/bin/activate
     PYTHONPATH=backend uvicorn sdg_skill_authoring.api:app --port 8000 \
       > /tmp/uvicorn.log 2>&1 &
     cd ui && pnpm build && pnpm preview > /tmp/vite.log 2>&1 &
     cp ../examples/delta-astra/schema.sql dist/schema.sql

2. Open chrome via mcp__claude-in-chrome__tabs_create_mcp.

3. Navigate to http://127.0.0.1:4173.

4. Use mcp__claude-in-chrome__javascript_tool to:
     - fetch('/schema.sql'), build a File, dispatch change on the
       file-input
     - Wait for parse-summary to appear
     - Fill name="delta-astra-seed", owner="rajesh@example.com",
       click compliance-pii, set locale en-IN
     - Click next-tables-btn, then next-review-btn
     - Wait for yaml-textarea content > 100 chars
     - Read the textarea value

5. ASSERT (in JS, return a single object):
     - YAML contains "schema_reference:" (not "schema_ref:")
     - YAML contains "sha256: <64 hex>"
     - YAML contains "ddl_flavor: postgresql"
     - validate-btn click yields valid-indicator (green)

6. Negative test: corrupt the file in ui/dist/schema.sql by appending
   "-- corrupted" then re-fetch + re-upload. Walk to Review. Click
   Validate. The validator should NOT show "valid" — it should surface
   either a sha-mismatch issue or none-at-all (because UI re-parses and
   re-computes sha; the mismatch path is exercised by the unit test
   verify_sha_match, not the UI).
   For UI test, instead manually edit textarea sha256 to all-zeros,
   click Validate, expect issue path /spec/schema_reference/sha256.

7. Capture mcp__claude-in-chrome__read_console_messages with
   pattern="error|warning|fail". App-code errors → fail this step.

8. Tear down: kill uvicorn + vite, rm ui/dist/schema.sql,
   tabs_close_mcp.
```

VERIFY: all assertions pass; no app-code console errors. If anything
fails, dispatch `bug-analyzer` with the captured failure mode.

### 2.5 Commit + push

```
Run:
  git add -A
  git status --short

Verify only the expected files: schemas/, backend/, tests/ (no ui/
yet — UI for increment 1 is just the existing flow which already
shows the new YAML).

Commit:
  feat: pin SHA + DDL flavor in spec.schema_reference (incr 1/3)

  - Schema: spec.schema_reference becomes a required object
    {path, sha256, ddl_flavor, ddl_version?, pinned_at?}; legacy
    spec.schema_ref string still parses for backward compat.
  - Composer emits the new shape; form_from_yaml accepts both.
  - Validator gains verify_sha_match() — surfaces a typed issue
    when YAML's pinned sha256 disagrees with the parsed DDL.
  - Tests: 8 new in test_schema_reference.py; existing
    test_validator.py + test_composer.py updated for new shape.
  - Closes reportcard.md §2 (C+ → B+).

Push: git push origin main

Update TaskUpdate: T1, T2, T3, T4 → completed. T5 → in_progress.
```

VERIFY: `git log --oneline origin/main..` empty (push succeeded).

---

## 3. Increment 2 — null_policy + per-column null_rate

### 3.1 Schema patch

Dispatch `code-craftsman`:

```
TASK: Add the spec.null_policy block to schemas/contract-v1.schema.json.

EDIT schemas/contract-v1.schema.json:
  - In #/$defs/Spec.properties, add:
       "null_policy": { "$ref": "#/$defs/NullPolicy" }
  - In #/$defs, add NullPolicy:
       ```
       "NullPolicy": {
         "type": "object",
         "additionalProperties": false,
         "properties": {
           "default_null_rate": { "type": "number", "minimum": 0, "maximum": 1 },
           "mechanism": { "enum": ["MCAR", "MAR", "MNAR"] },
           "per_column": {
             "type": "array",
             "items": {
               "type": "object",
               "additionalProperties": false,
               "required": ["table", "column", "rate"],
               "properties": {
                 "table":     { "type": "string" },
                 "column":    { "type": "string" },
                 "rate":      { "type": "number", "minimum": 0, "maximum": 1 },
                 "mechanism": { "enum": ["MCAR", "MAR", "MNAR"] }
               }
             }
           }
         }
       }
       ```

VERIFY: python -c "import json; json.load(open('schemas/contract-v1.schema.json'))"
        passes.
```

VERIFY: schema parses; existing tests still green (additive change).

### 3.2 Backend changes (parallel, two agents)

**Agent A — `code-craftsman`:**
```
TASK: Wire null_policy through models and composer.

EDIT backend/sdg_skill_authoring/models.py:
  - In FormState, add:
      null_policy_default: float | None = None
      null_policy_mechanism: Literal["MCAR","MAR","MNAR"] | None = None
  - Per-column null_rate is already supported on ColumnChoice — keep it.

EDIT backend/sdg_skill_authoring/composer.py:
  - Add a function _build_null_policy(ctx) -> CommentedMap | None:
      * Returns None if no defaults set AND no per-column null_rate set.
      * Otherwise emits {default_null_rate?, mechanism?, per_column[]}.
      * per_column[] is built by walking ctx.form.tables → columns
        with non-None null_rate.
  - Wire into _build_spec(): emit `spec.null_policy` after `defaults`
    if non-None.

EDIT composer.form_from_yaml():
  - Read spec.null_policy.* into FormState fields.
  - Read per_column[] entries back onto each ColumnChoice.null_rate.

VERIFY: PYTHONPATH=backend pytest tests/unit -q does not regress
existing tests. New tests will be added by Agent B.
```

**Agent B — `test-engineer`:**
```
TASK: TDD — write failing tests first, then watch them pass after
Agent A's changes land.

ADD tests/unit/test_null_policy.py with:
  - test_compose_omits_block_when_no_settings
  - test_compose_emits_default_and_mechanism
  - test_compose_emits_per_column_entries
  - test_validator_accepts_full_block
  - test_validator_rejects_unknown_mechanism (e.g., "OTHER")
  - test_validator_rejects_rate_above_one
  - test_form_from_yaml_recovers_null_policy_round_trip

Run: PYTHONPATH=backend pytest tests/unit/test_null_policy.py -q
If Agent A is in flight, expect partial reds — document them.
After Agent A finishes, run again. Cap at 5 iterations.
```

VERIFY: full pytest green.

### 3.3 UI changes (single agent — `code-craftsman`)

```
TASK: Surface null_policy authoring in the UI.

EDIT ui/src/types/index.ts:
  - Extend FormState with optional null_policy_default,
    null_policy_mechanism.

EDIT ui/src/store/index.ts:
  - Add to AppState: setNullDefault(rate), setNullMechanism(m).

EDIT ui/src/pages/Tables.tsx:
  - At the top of the page (above the table list), add a card
    titled "Null policy" with:
      - 3-radio (MCAR | MAR | MNAR) bound to form.null_policy_mechanism
      - number input "default null rate" 0..1, step 0.01, bound to
        form.null_policy_default
  - data-testid="null-mechanism-MCAR" / "-MAR" / "-MNAR"
  - data-testid="null-default-rate"

EDIT ui/src/pages/ConfigureModal.tsx:
  - Add a column showing per-column null_rate as a slider (range 0..1
    step 0.01). data-testid=`null-rate-{table}-{column}`.
  - Bind to setColumnChoice(table, column, {null_rate}).

EDIT ui/src/components/YamlPreview.tsx — no changes (composer handles
emission).

Build: cd ui && pnpm build (must succeed).
```

VERIFY: pnpm build green; no TS errors.

### 3.4 E2E test

`test-engineer`:
```
TASK: Add tests/e2e/test_e2e_null_policy.py.

The test:
  - goto /
  - upload examples/delta-astra/schema.sql
  - on Tables page, click null-mechanism-MAR, set null-default-rate = 0.05
  - open Configure on tblUserMaster, find a column row, set its
    null-rate slider to 0.3
  - close modal, click next-review-btn
  - wait for yaml-textarea content > 100 chars
  - assert YAML contains "null_policy:" and "mechanism: MAR" and
    "default_null_rate: 0.05" and an entry under per_column with
    rate 0.3
  - click validate-btn, wait for valid-indicator

Run from repo root:
  lsof -i :4173 -t | xargs -r kill; lsof -i :8000 -t | xargs -r kill
  PYTHONPATH=backend:cli pytest tests/e2e/test_e2e_null_policy.py \
    --browser chromium -v
Cap: 5 iterations.
```

VERIFY: e2e green.

### 3.5 Real-browser walkthrough (orchestrator drives directly)

```
Same harness as 2.4. Drive Chrome through the new null-policy flow:

1. Boot servers; copy schema.sql to ui/dist.
2. Open Chrome tab, navigate.
3. JS-upload schema.sql.
4. Click compliance-pii. Click next-tables-btn.
5. Click null-mechanism-MAR. Type 0.05 into null-default-rate.
6. Click configure-tblUserMaster.
7. Find col-row-tblUserMaster-strLastName, set its null-rate to 0.4.
8. Click modal-close. Click next-review-btn.
9. Read yaml-textarea. ASSERT:
     - "null_policy:" in YAML
     - "mechanism: MAR"
     - "default_null_rate: 0.05"
     - per_column entry: table=tblUserMaster, column=strLastName, rate=0.4
10. Click validate-btn. Assert valid-indicator green.
11. Read console: no app-code errors.
12. Tear down.

Document the walkthrough as a 6-line bullet in BUILD_LOG.md under
"Increment 2 — real-browser walkthrough".
```

VERIFY: all assertions pass; BUILD_LOG.md updated.

### 3.6 Commit + push

```
git add -A
git commit -m "feat: spec.null_policy with MCAR/MAR/MNAR + per-column null_rate (incr 2/3)

- Schema adds NullPolicy $def; spec.null_policy is optional.
- Composer emits the block when defaults or per-column rates are set;
  form_from_yaml recovers it round-trip.
- UI Tables page gains a Null-policy card (3-radio + default rate);
  Configure modal gains a per-column null-rate slider.
- Tests: 7 unit + 1 e2e Playwright scenario, all green.
- Closes reportcard.md §8 (research's #1 most-overlooked control)."

git push origin main

TaskUpdate: T5..T9 completed. T10 → in_progress.
```

VERIFY: pushed.

---

## 4. Increment 3 — spec.llm directives block

### 4.1 Schema patch

`code-craftsman`:
```
TASK: Add spec.llm to schemas/contract-v1.schema.json.

EDIT schemas/contract-v1.schema.json:
  - In #/$defs/Spec.properties, add: "llm": { "$ref": "#/$defs/LLMDirectives" }
  - In #/$defs, add:
      ```
      "LLMDirectives": {
        "type": "object",
        "additionalProperties": false,
        "properties": {
          "preferred_model": { "type": "string" },
          "token_budget_per_row": { "type": "integer", "minimum": 1 },
          "batch_size": { "type": "integer", "minimum": 1 },
          "output_format": { "enum": ["csv","json","jsonl","sql_insert"] },
          "refusal_handling": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "on_refusal": { "enum": ["skip_and_log","retry_with_safer_prompt","abort"] },
              "max_retries": { "type": "integer", "minimum": 0 }
            }
          },
          "content_safety": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "block_categories": {
                "type": "array",
                "items": { "enum": ["violence","self_harm","csam","hate_speech","weapons","other"] }
              },
              "pii_invention_policy": { "enum": ["forbid","allow_for_obvious_synthetic_only"] }
            }
          },
          "do_not_invent": { "type": "array", "items": { "type": "string" } },
          "prompt_hints": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "realism_target": { "enum": ["low","medium","high"] },
              "domain_voice":   { "type": "string" },
              "avoid_phrases":  { "type": "array", "items": { "type": "string" } }
            }
          }
        }
      }
      ```

VERIFY: schema parses.
```

### 4.2 Backend changes (parallel)

**Agent A — `code-craftsman`:**
```
TASK: Composer auto-lifts FK do_not_invent flags to top-level llm.do_not_invent.

EDIT backend/sdg_skill_authoring/models.py:
  - Add to FormState:
      llm_preferred_model: str | None = None
      llm_token_budget_per_row: int | None = None
      llm_batch_size: int | None = None
      llm_output_format: Literal["csv","json","jsonl","sql_insert"] | None = None
      llm_realism_target: Literal["low","medium","high"] | None = None

EDIT backend/sdg_skill_authoring/composer.py:
  - Add _build_llm(ctx) returning CommentedMap or None:
      * Always include do_not_invent[] if FK columns exist:
          [f"{table.name}.{col.name}" for table, col in fk_columns]
      * Include the optional fields only when set on FormState.
      * Default content_safety.pii_invention_policy = "forbid"
        when ctx.form.compliance != "none".
  - Wire into _build_spec(): emit spec.llm if non-None.

EDIT composer.form_from_yaml():
  - Read spec.llm.* back onto FormState fields.

VERIFY: pytest tests/unit -q green (existing tests unaffected; new
tests come from Agent B).
```

**Agent B — `test-engineer`:**
```
TASK: Add tests/unit/test_llm_directives.py.

Tests:
  - test_compose_emits_do_not_invent_for_all_fk_columns_on_delta_astra
    (load parsed_delta_astra, build form, compose; assert
    spec.llm.do_not_invent[] contains every FK like
    "tblEncounters.iFKUserMasterId")
  - test_compose_emits_token_budget_when_set
  - test_compose_emits_output_format_jsonl
  - test_compose_omits_llm_block_when_no_fields_set_and_no_fk
    (toy schema with no FK)
  - test_validator_accepts_full_llm_block
  - test_validator_rejects_unknown_output_format
  - test_validator_rejects_negative_token_budget
  - test_compose_auto_sets_pii_invention_forbid_when_compliance_pii
  - test_form_from_yaml_round_trip_llm_block

Run: pytest tests/unit/test_llm_directives.py -q
Cap: 5 iterations. Fix bugs (in your tests, not Agent A's code) until
Agent A's commit lands and tests go green.
```

VERIFY: full pytest green.

### 4.3 UI changes

`code-craftsman`:
```
TASK: Add LLM directives expander to the Review page.

EDIT ui/src/types/index.ts: extend FormState with the 5 llm_* fields
mirroring the pydantic model.

EDIT ui/src/store/index.ts: setForm() already accepts partial; no
new actions needed.

EDIT ui/src/pages/Review.tsx:
  - Above the existing summary card, add a <details> element with
    summary "LLM directives (optional)".
  - Inside, render a 2-column grid:
      - preferred_model (text input, placeholder "claude-sonnet-4-6")
      - token_budget_per_row (number input)
      - batch_size (number input)
      - output_format (select: csv | json | jsonl | sql_insert)
      - realism_target (select: low | medium | high)
  - data-testid: llm-preferred-model, llm-token-budget, llm-batch-size,
    llm-output-format, llm-realism-target.
  - The expander is collapsed by default (it's optional).

The auto-do_not_invent list is composed server-side and does not need
a UI control — but show a small annotation:
  "FK columns are automatically added to do_not_invent[]: <count>"

cd ui && pnpm build
```

VERIFY: pnpm build green.

### 4.4 E2E test

`test-engineer`:
```
TASK: Add tests/e2e/test_e2e_llm_directives.py.

The test:
  - goto /, upload schema.sql, fill basics, walk to Review.
  - Open the LLM-directives <details> element via JS click.
  - Fill: token_budget=250, output_format=jsonl, realism_target=high.
  - Wait for yaml-textarea > 100 chars.
  - Assert YAML contains:
      - "llm:"
      - "token_budget_per_row: 250"
      - "output_format: jsonl"
      - "realism_target: high"
      - "do_not_invent:" with at least 5 entries (Delta Astra has
        many FK columns — count from parsed schema).
  - Click validate-btn, assert green.

Run: PYTHONPATH=backend:cli pytest tests/e2e/test_e2e_llm_directives.py \
       --browser chromium -v
Cap: 5 iterations.
```

VERIFY: green.

### 4.5 Real-browser walkthrough

```
Same harness as 2.4 / 3.5. Drive Chrome:
  1. Boot servers, copy schema.sql to ui/dist.
  2. Upload, fill basics, walk to Review.
  3. JS click on the <details> summary to open LLM block.
  4. Fill llm-token-budget=250, set llm-output-format jsonl,
     llm-realism-target high.
  5. Read yaml-textarea. ASSERT:
       "llm:" present
       "do_not_invent:" present, with FK columns listed
       (count must be > 5 for Delta Astra)
       "output_format: jsonl"
       "realism_target: high"
  6. Click validate-btn. Assert green.
  7. Read console for app-code errors. None expected.
  8. Document in BUILD_LOG.md.
  9. Tear down.
```

VERIFY: real-browser pass; BUILD_LOG.md updated.

### 4.6 Commit + push

```
git add -A
git commit -m "feat: spec.llm directives + auto FK do_not_invent (incr 3/3)

- Schema adds LLMDirectives \$def with token_budget_per_row, batch_size,
  output_format enum, refusal_handling, content_safety, prompt_hints.
- Composer auto-populates spec.llm.do_not_invent[] from every FK column
  in the parsed schema; user-set fields layered on top.
- form_from_yaml round-trips the full block.
- UI: collapsible 'LLM directives' expander on Review page.
- Tests: 9 unit + 1 e2e, all green.
- Closes reportcard.md §10 (worst-graded section: F → C+)."

git push origin main

TaskUpdate: T10..T14 completed. T15 → in_progress.
```

---

## 5. Wrap-up — refresh docs + final report

### 5.1 Update reportcard.md (single agent — `code-craftsman`)

```
TASK: Re-grade reportcard.md after the three increments.

EDIT reportcard.md:
  - Change Verdict from "C+" to "B+".
  - In the Section coverage matrix:
      Section 2 (Schema reference): C+ → B+ (now full object).
      Section 8 (Distributions / null policy): D → C+ (mechanism +
        per-column rate added; distributions still UI-omitted).
      Section 10 (LLM directives): F → C+ (block exists, key fields
        captured, do_not_invent auto-built).
  - Update the distribution line to reflect the new grade counts.
  - Update "Top 10 missing features": #1 (null_policy mechanism), #2
    (LLM directives), #5 (Distribution authoring) status — strike
    through #1 and #2 (DONE), keep others.
  - In "Per-area letter grades":
      LLM-pragmatic depth: D+ → B−.
      Statistical depth: D− → C+.
      Reproducibility: F → D (sha pinned in YAML; seed not yet).
  - Update "Path C+ → B+" section: replace with "Path B+ → A−" and
    list the next three increments (HIPAA/GDPR taxonomy, k-anon,
    SCD/temporal block).
  - Add a "Done in 2026-05-XX" stamp at the top.

Keep tone direct, no hedging, no celebrations.
```

### 5.2 Update RESUME_AUTHORING.md and BUILD_LOG.md

```
EDIT RESUME_AUTHORING.md:
  - Bump phase status: add a new row for "Increments 1/2/3 (May 2026)".
  - Update DoD checklist to mark the three new sections done.

EDIT docs/BUILD_LOG.md:
  - Add a "Phase E — C+ → B+ campaign (2026-05-XX)" section.
  - 3 sub-bullets (one per increment) noting commits + headline gain.
  - Document the three real-browser walkthrough results inline.

EDIT docs/DECISIONS.md:
  - Add D-009: spec.schema_ref → spec.schema_reference (legacy alias).
  - Add D-010: null_policy ships with MCAR/MAR/MNAR per Rubin 1976.
  - Add D-011: composer auto-lifts FK do_not_invent to top-level llm.do_not_invent.
```

### 5.3 Final commit, full test sweep, push

```
Run:
  lsof -i :4173 -t | xargs -r kill; lsof -i :8000 -t | xargs -r kill
  . .venv/bin/activate
  PYTHONPATH=backend:cli pytest tests/ --browser chromium -q
  cd ui && pnpm build && cd ..

Commit:
  git add -A
  git commit -m "docs: regrade reportcard.md to B+; refresh BUILD_LOG / RESUME / DECISIONS"
  git push origin main

Print final summary:
  - Tests: <count> passing.
  - Schema: 3 patches.
  - Lines added: <git diff --stat HEAD~6..>
  - Final grade: B+.
  - Open paths to A−: HIPAA/GDPR taxonomy, k-anon, SCD temporal, fidelity metrics.

Mark T15 completed.
```

VERIFY: TaskList shows all 15 completed; `git log --oneline origin/main..`
empty; pytest output ends with `<total> passed`.

---

## 6. Failure handling (read before any failure)

### 6.1 Standard recovery loop

```
On a red test or failed browser assertion:
  1. Read the failing-test output verbatim. Do not summarize.
  2. Open the offending file at the offending line.
  3. Form ONE hypothesis. Test it. If wrong, abandon it before
     forming the next one — do not stack hypotheses.
  4. Run the single failing test (not the whole suite).
  5. Iterate up to 5 times. After 5, escalate.
```

### 6.2 Escalation protocol

```
Write IMPASSE.md with EXACTLY these sections (no more, no less):

  ## What was tried (numbered, one line each)
  ## Root-cause hypothesis (one paragraph)
  ## Evidence (last 30 lines of failing output)
  ## Single most useful question for a human (one sentence)

Then halt. Do not continue to the next increment.
```

### 6.3 Tool-specific guidance

```
- If mcp__claude-in-chrome__file_upload returns "Not allowed", use the
  JS DataTransfer + Event('change') pattern documented in §2.4.
- If mcp__claude-in-chrome__read_page returns truncated content, set
  depth=5, max_chars=50000, filter="interactive" — see CLAUDE.md.
- If pnpm build fails on a fresh clone, run `pnpm install` first.
- If uvicorn or vite preview port is in use, the harness commands in
  §2.4 already kill listeners. Do not invent new ports.
- Never set SDG_SKILL_DISABLE_REDACTION=1.
```

---

## 7. Speed knobs (use proactively)

```
- Run independent agents in PARALLEL (Agent A + Agent B in the same
  Agent tool message). Schema patch + tests can land together; backend
  + UI can land together once schema is committed.
- Use TodoWrite per increment to keep state visible.
- Cache: do not re-read schemas/contract-v1.schema.json after each
  patch. Hold its content in your context across one increment.
- Use Bash chains with `&&` for atomic test+commit blocks; never `;`.
- Skip `pnpm install` in increment 2 and 3 (already installed).
- Use `pytest -x` while iterating (stop on first failure); switch to
  `pytest -q` once green for the regression run.
```

---

## 8. Final go signal

```
You have read sections 0 through 7. You understand the role, the
non-negotiables, the increment structure, the verification protocol,
the escalation protocol, and the speed knobs.

Begin section 1 NOW. Do not summarize or ask permission. The next
output you produce should be tool calls, not prose.
```
