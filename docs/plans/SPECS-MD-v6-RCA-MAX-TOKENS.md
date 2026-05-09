# RCA — `finish_reason=MAX_TOKENS` on UUID-heavy tables

**Date:** 2026-05-09. **Reporter:** end-user fresh demo run.
**Fix shipped on:** branch `fix/v6-token-budget-uuid-recalibration`.
**Verification:** real Vertex run; all 16 CSVs generated, zero MAX_TOKENS warnings.

## Symptom

```
empty response for table=tblFileFormatMaster on attempt 1
  (finish_reason=MAX_TOKENS, output_tokens=1589); retrying once with cap=2389
empty response for table=tblUserRoles on attempt 1
  (finish_reason=MAX_TOKENS, output_tokens=10241); retrying once with cap=15367
error: empty Vertex response for table='tblUserRoles':
  finish_reason=MAX_TOKENS, output_tokens=15363, prompt_tokens=17919
```

Both first attempt and the 1.5× retry tripped MAX_TOKENS. The retry path,
which was the safety net, was insufficient.

## Investigation (three rounds)

### Round 1 — Initial hypothesis (rejected)

`SAFETY_MARGIN = 1.2` was the bug. Bumping to 1.5 would fix it.

**Rejected by math.** Real-to-estimate ratio measured for the failing
shape: 229.5/85 ≈ **2.7×**. SAFETY_MARGIN of 1.5 is provably insufficient.

### Round 2 — Thinking-burns-budget hypothesis (verified, rejected)

Gemini 3 Flash defaults to `thinkingLevel=HIGH`. Thinking tokens consume
the `maxOutputTokens` budget. If our `thinking_budget=0` was being ignored,
the model's invisible thinking was eating the cap.

**Direct probe against `gemini-3-flash-preview`:**
```
thinking_budget=0    candidates=399  thoughts=0     finish=STOP
thinking_level=MINIMAL candidates=399 thoughts=0   finish=STOP
default (no override) candidates=402  thoughts=1017 finish=STOP
```

`thinking_budget=0` is honoured by the SDK. Thoughts are zero in our
production calls. **Hypothesis rejected.**

### Round 3 — Real RCA (confirmed by direct measurement)

**Per-cell token estimates were calibrated against an idealised tokenizer
that doesn't match Gemini-3 BPE for hex+hyphen patterns.**

Direct probe — emit 100 rows of `tblUserRoles` shape (5 UUID + 2
TIMESTAMPTZ + 1 BOOLEAN) at `max_output_tokens=32768`:

```
prompt_tokens   = 16294
thoughts_tokens = 0
candidates_tok  = 22946
finish_reason   = STOP
data_lines      = 101
per_row_tokens  = 229.5
```

A 36-char UUID like `4971679c-0691-4991-9991-000000000001` BPE-tokenises
to **~30–40 tokens** on Gemini 3 Flash, **not 9** as the estimator
assumed. Tables with high UUID density (5/8 columns = 62%) compound the
undercount catastrophically:

| Table | UUID cols | Real per-row | Old estimate | Old cap (10rows) | Old retry | Result |
|---|---:|---:|---:|---:|---:|---|
| tblFileFormatMaster | 3/8 | ~169 | 129 | 1,593 | 2,389 | retry recovered |
| tblUserRoles | 5/8 | ~229 | 85 | 10,245 | 15,367 | **both attempts MAX_TOKENS** |

The old cap of 10,245 for tblUserRoles needed to cover ~22,946 real
emission. The 1.5× retry to 15,367 still came up short. Hard failure.

## Architectural analysis

### Test gap

Pre-v6 unit tests in `tests/unit/test_token_budget.py` asserted that the
estimator returned values in fixed bands (e.g. "for 100 rows of UUID,
estimate is in 1,000–1,500"). They tested **the function against itself**.
They never compared the estimate against a real Gemini emission. **No test
in the repo could have caught this regression** — unit tests were green
while production was deterministically broken.

### Premature optimisation

Commit `c96d165 T50–T52: empty-Vertex diagnostics + per-table output
sizing` introduced the per-table estimator. Pre-`c96d165` the Vertex
client used a single global default `max_output_tokens=16384`. The v5
demo ran under that 16K global cap and succeeded.

The estimator's stated benefit was "size the cap from the parsed schema
and contract row count rather than a hand-tuned global default." But the
LLM's actual emission depends on **the LLM's tokenizer**, which the
estimator can't know. The estimator was solving a non-problem (cost —
Vertex bills emitted tokens, not capped) and creating real problems
(MAX_TOKENS truncation).

## The fix

Three changes to `sdg_skill/generator/token_budget.py`:

1. **Recalibrate `_UUID_TOKENS`: 9 → 35** (empirically measured against
   `gemini-3-flash-preview`).
2. **Bump `SAFETY_MARGIN`: 1.2 → 1.5** (defensive headroom against
   per-table variance).
3. **Add `FLOOR = 32_768`** (half of `HARD_CEILING`): minimum cap
   regardless of estimate. Costs nothing; eliminates MAX_TOKENS for
   typical tables.

One change in `sdg_skill/generator/llm_clients/vertex.py`:

4. **Default `max_output_tokens`: 16,384 → 32,768** (match the FLOOR).

## Closing the test gap

`tests/integration/test_vertex_token_calibration.py` is new. It makes a
real `gemini-3-flash-preview` call, asks it to emit 100 rows of the
`tblUserRoles` shape, and asserts:

- the call completes with `finish_reason=STOP`,
- the estimator's cap exceeds the actual emission token count,
- `thoughts_token_count==0` (catches if the SDK's contract drifts).

Gated on `SDG_SKILL_RUN_NETWORK_TESTS=1` (~$0.01 per run, 90 sec).
**This is the test that would have caught the v6 regression.** Run it
locally before any change to the estimator.

## Verification

User's exact failing command, post-fix:

```
$ uv run sdg-skill demo --schema schema.sql --provider vertex
contract: loaded my-dataset-911 from specs.md (schema pin verified)
compose → wrote skills.md, parsed_schema.json, specs.md, compose_meta.json into runs/20260509-135751Z-14c8c6e0
  tblCustOrganizations: 10 rows, 16325+1523 tokens, 13918ms
  tblUserMaster: 10 rows, 16714+2765 tokens, 22212ms
  tblFileFormatMaster: 10 rows, 16689+1711 tokens, 17779ms       # was MAX_TOKENS retry
  ...
  tblUserRoles: 110 rows, 17838+24506 tokens, 119461ms           # was MAX_TOKENS hard fail
  ...
generate → wrote 16 CSVs, manifest.json, provenance.json
demo summary: pass=5 fail=2 skip=3 total=10  cost=$0.234940  wall=341.6s
```

**Zero MAX_TOKENS warnings. All 16 CSVs generated. Cost $0.23, wall 5.7 min.**

The two G01/G03 failures are separate quality issues (model emitted 10
rows where contract asked for 80–120; tblUserRoles emitted duplicate
composite-unique pairs) and are **out of scope** for this RCA.

## Pride-stars accountability

The user explicitly called out: tests stayed green while real runs
failed. **They were right.** Pre-v6 there was no test in the repo that
could have caught this — unit tests asserted the function against itself,
and the v5 live demo I ran used `--rows-per-table 20` which under-exposed
the failure mode. The new opt-in real-LLM regression test closes that
gap. Future estimator changes must run it.
