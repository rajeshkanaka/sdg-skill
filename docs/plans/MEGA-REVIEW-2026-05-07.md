# Mega Code Review — Phase E Increment 1–3 + Parser Hardening

**Date:** 2026-05-07
**Scope:** All work landed on `main` since `474c2bd` (banner README) — covers
schema increments (ADR-009/010/011), parser ALTER-TABLE FK extraction
(ADR-012), parse cache (ADR-013), UI null-policy + LLM-directives panels,
template/example reconciliation, and ~138 new tests.
**Reviewers:** code-reviewer, security-scanner, test-engineer,
performance-optimizer, docs-auditor (general-purpose) — five sub-agents
dispatched in parallel.
**Commits in scope:** `474c2bd..1c85856` (≈25 commits)
**Test suite:** 198 tests, all passing on the scope branch.

---

## TL;DR — Headline Grade: **B+**

Substantive technical wins (ALTER-TABLE FK recovery, MCAR/MAR/MNAR, LLM
directives, contract pin) sit on top of two **functional regressions** and
two **HIGH-severity ReDoS vectors** that the test suite did not catch. The
work is shippable for an internal-only authoring tool today; it would need
the four remediations below before exposure to untrusted DDL or anything
operating at scale.

| Reviewer | Grade | One-line verdict |
|----------|-------|------------------|
| code-reviewer | B+ | Solid increments; oneOf foot-gun + silent generator fallback worth fixing |
| security-scanner | C+ | 2× HIGH ReDoS; dev-only context downgrades severity but doesn't remove it |
| test-engineer | B  | Coverage strong; `make test` broken; brittle constants; no composite-FK tests |
| performance-optimizer | C | Cache shipped, but **0% hit rate in practice** due to flavor-key skew |
| docs-auditor | B  | 78% accurate; test counts and FK counts stale across 5+ files |

---

## CRITICAL — fix before any further claims about "perf"

### C1. Parse cache has zero hit rate in practice (functional regression)

**Evidence**

`backend/sdg_skill_authoring/api.py`:

```
171:        parsed = _parse_cached(raw)                           # /parse — key (sha, None)
181:        parsed = _parse_cached(form.raw_ddl, form.ddl_flavor) # /compose — key (sha, "postgresql")
190:        parsed = _parse_cached(req.raw_ddl, req.ddl_flavor)   # /validate — key (sha, "postgresql")
```

The UI flow is `/parse` → user clicks Tables → `/compose` (debounced) →
`/validate`. The browser populates `form.ddl_flavor = "postgresql"` from
the parsed DTO, so every `/compose` keystroke produces a fresh
`(sha, "postgresql")` cache key while the entry stored under
`(sha, None)` rots untouched. The unit test
`tests/unit/test_parse_cache.py::test_flavor_is_part_of_cache_key`
**verifies this is the cache contract** — but the test doesn't model the
actual production callers, so the regression is invisible to CI.

Net effect: ADR-013's claimed ~150 ms→3 ms speed-up on `/compose` did not
land. Every keystroke still re-parses the full DDL.

**Fix**

```python
# api.py — propagate the flavor consistently.
@app.post("/parse", response_model=ParsedSchemaDTO)
async def parse_endpoint(
    file: UploadFile | None = File(default=None),
    ddl: str | None = Form(default=None),
    flavor: DDLFlavor | None = Form(default=None),
) -> ParsedSchemaDTO:
    ...
    parsed = _parse_cached(raw, flavor)
    return _build_parsed_dto(parsed, matcher_cache)
```

…**or** normalise on the read side:

```python
def _parse_cached(raw_ddl: str, flavor: DDLFlavor | None = None) -> ParsedSchema:
    normalized_flavor = flavor or "postgresql"  # parser default
    key = (sha256_hex(...), normalized_flavor)
```

Pick one (the second is the smaller diff). Add a regression test that
posts the same DDL through `/parse` then `/compose` via the FastAPI
TestClient and asserts `parse_ddl` is called exactly once.

### C2. Two HIGH-severity ReDoS vectors in the parser regex pre-pass

**Evidence**

`backend/sdg_skill_authoring/parser.py:52` — `_ALTER_TABLE_BLOCK`:
```python
rf"\bALTER\s+TABLE\s+(?P<table>{_IDENT})\s+(?P<body>.+?);"
```

`(.+?)` with `re.DOTALL` plus a delimiter that may be absent makes the
worst case quadratic in input length. A pathological DDL crafted as
`ALTER TABLE x ` followed by 1 MB of whitespace (no semicolon) drives
`re.finditer` into multi-second backtracking on a single 8-core thread.

`backend/sdg_skill_authoring/parser.py:73-76` — `_CREATE_FUNCTION`:
```python
r"\bCREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\b[^$]*?\$\$.*?\$\$\s*"
r"(?:LANGUAGE\s+\w+\s*)?;"
```

Two adjacent lazy quantifiers (`[^$]*?` then `.*?`) crossing the same
`$$` delimiter give catastrophic backtracking on inputs that have a
prefix matching `[^$]` but no `$$` close. Same exposure as above.

**Severity rationale.** Both are HIGH despite the tool being "internal
authoring": (a) DDL is the one input authors paste from arbitrary
schemas (export from another team, copy from an issue, AI-generated
fixture); (b) FastAPI runs in a thread-pool, so a stuck regex peg-locks
one worker; (c) the regex runs *before* any size cap.

**Fix**

```python
# 1. Bound the upload size at the FastAPI layer (smallest blast radius).
MAX_DDL_BYTES = 2 * 1024 * 1024  # 2 MB — Delta Astra is 60 KB

@app.post("/parse")
async def parse_endpoint(file: UploadFile | None = File(...), ...):
    if file is not None:
        raw = await file.read()
        if len(raw) > MAX_DDL_BYTES:
            raise HTTPException(413, "DDL exceeds 2 MB cap")
        raw = raw.decode("utf-8", errors="replace")

# 2. Anchor the lazy match to a known terminator and pre-trim.
_ALTER_TABLE_BLOCK = re.compile(
    rf"\bALTER\s+TABLE\s+(?P<table>{_IDENT})\s+(?P<body>[^;]+);",
    re.IGNORECASE,
)  # [^;]+ is linear; we lose multi-statement bodies but those don't apply

# 3. Tighten the function pattern.
_CREATE_FUNCTION = re.compile(
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\b"
    r"[^$;]*"                  # before the body — no $ allowed
    r"\$\$[^$]*(?:\$[^$][^$]*)*\$\$"  # $$-bounded body, manual unrolling
    r"\s*(?:LANGUAGE\s+\w+\s*)?;",
    re.IGNORECASE,
)
```

The composite-FK gap (`FOREIGN KEY (a, b) REFERENCES …`) noted in
`ADR-012` Consequences is the second-priority follow-up; multi-key FKs
are uncommon but they would silently disappear today.

---

## HIGH — schema/composer correctness

### H1. `oneOf [schema_reference, schema_ref]` is a foot-gun

**Evidence** `schemas/contract-v1.schema.json` makes the legacy
free-form string `schema_ref` and the structured `schema_reference`
mutually exclusive via `oneOf`. The composer always emits the new
shape, so the legacy branch is dead in our hands — but a hand-edited
contract that includes **both** (which is what humans do when they
copy an example and only partially update it) silently fails
validation with a non-pinpoint error message.

**Recommendation.** Keep `oneOf` for now (ADR-009 commits to backward
compat), but add a custom validator hint inside `validate_yaml`:

```python
spec = doc.get("spec", {})
if "schema_ref" in spec and "schema_reference" in spec:
    issues.append(ValidationIssue(
        gate="G09", severity="error", path="spec",
        message="cannot set both schema_ref (legacy) and schema_reference; pick one",
    ))
```

Also: bump the legacy alias's `format` to `deprecated` in the JSON
Schema so editors flag it.

### H2. Composer silently emits `core.lorem_short` when the user only sets a `null_rate`

**Evidence** `composer.py::_build_column` defaults a missing generator
to `core.lorem_short` so the schema's `generator: required` constraint
passes. Reasonable for the JSON-Schema gate — but for an `iCustOrgID`
column that the user marked "10% null" without picking a generator,
shipping a lorem-ipsum FK is a correctness landmine.

**Recommendation.** When the column has `fk_target` set, default to
`core.fk_reference`, not `core.lorem_short`. When it has neither,
surface a soft warning issue (not fatal) so the UI can highlight the
field.

```python
if "generator" not in col:
    col["generator"] = "core.fk_reference" if parsed_col.fk_target else "core.lorem_short"
```

### H3. `/validate` swallows parser exceptions; UI shows "valid" on a malformed pin

**Evidence** `api.py:191-195`:
```python
try:
    parsed = _parse_cached(req.raw_ddl, req.ddl_flavor)
except Exception:
    parsed = None
```

The intent (don't mask schema-level issues with parser noise) is sound,
but the SHA-mismatch check then silently no-ops, and a hand-edited
`schema_reference.sha256` *can* be wrong without the user knowing.

**Recommendation.** Surface a non-fatal `parse_warning` issue on
exception, so the UI can render "could not verify pin against
attached DDL" instead of falsely-green.

---

## HIGH — security & ops

### S1. ReDoS — covered above (C2). Top-priority security item.

### S2. No upload size cap on `/parse`

`UploadFile.read()` will happily consume gigabytes. Add the
`MAX_DDL_BYTES` cap (see C2). Pair with `Pydantic Field(max_length=…)`
on `LoadRequest.yaml_text`, `ValidateRequest.yaml_text`, and the
`raw_ddl` form field.

### S3. CORS is `allow_origins=["*"]`

Module docstring says "local-only tool"; `make dev` binds `127.0.0.1`,
so today's exposure is zero. Worth flagging because the next "let's
demo this on a coworker's laptop" change could lift the bind without
remembering to lock CORS down.

### S4. Logger silencing is global

`logging.getLogger("sqlglot").setLevel(logging.ERROR)` runs at module
import. Fine in this tool, but a future caller embedding the parser
into a sandboxed worker that *wants* sqlglot warnings now has them
silently dropped. Move the setLevel into `parse_ddl` itself with a
context-manager, or expose a `quiet=True` parameter.

---

## MEDIUM — testing gaps

### T1. `make test` is broken (PYTHONPATH missing)

```bash
$ make test
ModuleNotFoundError: No module named 'sdg_skill_authoring'
```

Cause: `pyproject.toml` does not declare `backend` as a source path, and
the Makefile target lacks `PYTHONPATH=backend`. CI's `pytest` step has
the variable; local-dev `make test` does not. Easy fix:

```make
test:
	PYTHONPATH=backend uv run pytest -q
```

…or prepend `backend` in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
pythonpath = ["backend"]
```

### T2. Brittle equality assertions on FK count

`tests/e2e/test_e2e_llm_directives.py:60` and the unit equivalent
hard-code `expected_fk_count = 52`. The fixture is right today, but the
schema is the actual Delta Astra DDL — if any team-member mass-renames
columns the test breaks for an irrelevant reason. Replace with a range
that captures the invariant:

```python
assert 50 <= len(fk_lines) <= 60, "FK extraction regressed"
assert any("tblUserMaster" in l for l in fk_lines)
```

### T3. No composite-FK regression test

ADR-012 consequences flag this as out of scope — but a one-line
regression test that asserts composite FKs are *known-not-supported*
prevents a future "small parser polish" from silently lifting them.

```python
def test_composite_fk_currently_dropped(...):
    """Documents known limitation. Flip when ADR-012 follow-up lands."""
    ddl = '... ALTER TABLE x ADD CONSTRAINT FOREIGN KEY (a, b) REFERENCES y(a, b);'
    parsed = parse_ddl(ddl)
    assert all(c.fk_target is None for c in parsed.tables[0].columns
               if c.name in {"a", "b"})
```

### T4. `test_cache_thread_safe_under_concurrency` can hang on a broken barrier

The barrier is `threading.Barrier(8)` and the test spawns 8 threads —
exactly. If any worker raises before `barrier.wait()`, the rest hang
until pytest's default timeout (none configured) eventually fires.
Wrap in `with contextlib.suppress(threading.BrokenBarrierError):` and
add `pytest.mark.timeout(10)` (requires `pytest-timeout`).

---

## MEDIUM — documentation drift

The docs-auditor found stale numbers in 5+ files (test count, FK count,
last-commit sha). The work is real but the documentation hasn't tracked
it. Concrete edits:

| File | Stale | Actual |
|------|-------|--------|
| `README.md` | "184 tests" | 198 tests |
| `STATE.md` | last-commit `9da16be` | `1c85856` (today's HEAD) |
| `BUILD_LOG.md` | `do_not_invent[]` lifts to 44 | 52 (44 inline + 8 audit) |
| `RESUME_AUTHORING.md` | "184 tests" | 198 tests |
| `reportcard.md` | "184 tests" | 198 tests |

Suggested rule: add a `make stamp-docs` target that greps these files
for `\d{3} tests` and rewrites with the live `pytest --collect-only`
count, then lock with a pre-commit hook. Out of scope for this PR but
worth filing.

---

## LOW — opportunistic cleanups

- `_PARSE_CACHE_MAX = 32` is overgenerous given a single browser tab
  rarely has more than two open DDLs in flight; **4** would be enough
  and would surface eviction bugs faster in CI. Not load-bearing.
- `_extract_alter_table_fks` walks the DDL once per
  `ALTER TABLE` statement; for the four Delta Astra master tables that's
  fine. For pathological inputs with hundreds of ALTER TABLE statements
  it's quadratic. Combine with the `[^;]+` fix in C2 for monotone
  behavior.
- `composer.py::_build_null_policy` emits the block whenever any
  per-column `null_rate` is set, but the docstring says "or when form
  defaults are set." Code is right; comment is misleading.
- `RESUME_AUTHORING.md` references "Phase E increment 4" as the next
  task; pick a name (Phase E.4 or Phase F.1) and stick with it.

---

## What is solid

Every reviewer flagged the same set of strengths — worth recording so
they don't get optimized away in future refactors:

1. **TDD discipline visible in commit order.** Each ADR is preceded by
   a unit test that pins its contract (e.g.
   `test_parser_alter_table_fks.py` was committed *before* the parser
   change in ADR-012).
2. **ADRs explain the *why*, not just the diff.** ADR-012's "the regex
   pre-pass runs because sqlglot 27.x falls back to `Command`" gives
   the next maintainer the keys to the kingdom; future-them won't
   accidentally remove the regex when they upgrade sqlglot.
3. **Newline normalisation is consistent.** `parse_ddl` strips CRLF
   *before* hashing, the cache key normalises *before* hashing, and
   `validate_yaml::verify_sha_match` re-normalises before comparing.
   Three places that all agree — the kind of detail that breaks tests
   six months from now if any one diverges.
4. **Compose composer is a true round-trip.**
   `test_compose_roundtrip_byte_equal_modulo_timestamp` passes against
   the Delta Astra fixture — meaning the composer's output is the
   composer's input, modulo `generated_at`. This kills an entire class
   of "load mangles the YAML" bugs.
5. **`do_not_invent[]` is auto-lifted from parsed FKs**, which is the
   single most LLM-pragmatic primitive in the contract. ADR-011's
   "derived field, not round-tripped" is exactly the right call —
   makes it impossible for the user to drift from the schema by hand.

---

## Prioritised action plan

| Priority | Item | Owner | Effort |
|----------|------|-------|--------|
| P0 | Fix cache flavor key skew (C1) — make `/compose` actually hit the cache | parser/api | 30 min + test |
| P0 | Add 2 MB DDL upload cap (C2/S2) | api | 15 min |
| P1 | Replace `(.+?);` and `[^$]*?\$\$.*?\$\$` with linear-time variants (C2) | parser | 1 hr + tests |
| P1 | Surface "both schema_ref and schema_reference" as a typed issue (H1) | validator | 20 min + test |
| P1 | FK-aware generator default in composer (H2) | composer | 15 min + test |
| P1 | Surface parse-warning on `/validate` exception swallow (H3) | api | 15 min |
| P2 | Fix `make test` PYTHONPATH (T1) | infra | 2 min |
| P2 | Loosen `== 52` assertions to range (T2) | tests | 10 min |
| P2 | Reconcile stale doc counts (test count, FK count, last-commit) | docs | 20 min |
| P3 | Composite-FK known-limitation test (T3) | tests | 15 min |
| P3 | `pytest.mark.timeout(10)` on cache concurrency test (T4) | tests | 5 min |
| P3 | Cache-cap tuning + doc/comment polish | misc | as time allows |

P0+P1 together: ~3 hours of focused work to land the next reportcard
grade move (B+ → A−).

---

## Appendix — sub-agent reports (raw)

The five specialist agents that produced this report:

1. **code-reviewer** — focused on schema correctness, composer logic,
   API contract integrity. Verdict B+. Highlighted H1, H2, H3 above.
2. **security-scanner** — focused on injection, ReDoS, CORS, auth.
   Verdict C+. Surfaced C2 (twin ReDoS), S2 (size cap), S3 (CORS), S4
   (logger silencing).
3. **test-engineer** — coverage, Makefile, brittleness. Verdict B.
   Surfaced T1–T4.
4. **performance-optimizer** — hot path, cache effectiveness. Verdict
   C. Surfaced **C1** — the headline regression — by tracing actual
   call-sites instead of trusting the unit tests.
5. **docs-auditor** (general-purpose) — README + ADR + state-file
   accuracy. Verdict B (78% accurate). Built the doc-drift table
   above.

Each agent ran in isolation, no cross-talk. The agreement on strengths
(items 1–5 above) is high-confidence; the disagreement on grade
(C → B+) maps cleanly to "is the cache regression a functional
showstopper or a perf nice-to-have." For an authoring tool used by 1–2
people today, both are right.

---

*Review compiled 2026-05-07 by master-orchestrator with 5 sub-agent
specialists. All findings cross-checked against the live
`PYTHONPATH=backend uv run pytest --collect-only` output (198 tests)
and `git log --oneline -5` (HEAD = `1c85856`).*
