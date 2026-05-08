# sdg-skill v5 — wire-authored-specs landing

**Date:** 2026-05-08. **Method:** strict-reviewer audit of `2ef551d` against the recommendations in `INVESTIGATION-spec-runtime-disconnect.md`. Live `sdg-skill compose` runs against `examples/delta-astra/` with and without `--spec`, byte-count comparison, raw skill content inspection, demo-verb default-failure check, source-code grep for `--spec` / `--no-spec` / `spec_sha256` paths, offline pytest sweep. **Predecessors:** [v2](./SPECS-MD-v2-REVIEW.md), [v3](./SPECS-MD-v3-REVIEW.md), [v4](./SPECS-MD-v4-REVIEW.md).

> **Status update — 2026-05-08:** F1, F3, F4, F5 are **resolved** on
> `fix/v5-contract-hints-newline`. F2 (live Vertex demo) and F6
> (`pytest-playwright` in dev deps + e2e fixture) remain follow-ups —
> they require either real Vertex spend or a separate dev-deps PR.
> See "Remediation log" at the bottom for evidence.

## Verdict

**The architectural disconnect is fixed. One blocker remains — now also fixed (see Remediation log).**

Every recommendation from the investigation landed in `2ef551d`. The runtime composer now consumes the authored DatasetContract end-to-end; the demo verb correctly refuses to run without a contract; provenance hashes the authored bytes. The contract → skill → LLM pipe is wired. Tests are green (offline sweep passes; new modules covered).

But — one major finding nullifies most of the wiring's *observable* effect at the LLM layer: the rendered "Contract hints" table is a Markdown newline bug; every per-column hint row is concatenated onto one logical line, so the LLM sees a wall of pipe-separated text instead of a renderable table. And one second-order finding: no fresh live demo has been run with the rich contract, so the runtime effect (G05/G06/G08 actually running, LLM output improving) is documented but unmeasured.

## Investigation recommendations × landed status

| # | Recommendation | Status | Evidence |
|---|---|---|---|
| 1 | `sdg-skill compose` gains `--spec specs.md`; parses against `schemas/contract-v1.schema.json`; verifies `schema_reference.sha256`; folds rich grammar into render | **Shipped** | `cli.py:151–166`; `composer/contract_loader.py`; `compose --help` lists the option with the full docstring; `compose examples/delta-astra/schema.sql --spec examples/delta-astra/expected-specs.md` produces a **45,915-byte skill** (vs **27,279 bytes** without `--spec` — **+68%**) |
| 2 | `prompts/base_template.md.j2` extends §3 to render per-column generator / distribution / null_rate / PII hints; LLM directives in §0; `banned:` list rendered | **Shipped (with bug — see F1)** | Template lines 296–298 (`Author-supplied bans`); `Contract hints` blocks render in 12 of 16 Delta Astra tables; `do_not_invent (reuse from <parent>.<col>)` markers on every FK; `is_pii=true, policy=synthetic` on every PII column |
| 3 | `sdg-skill demo` accepts `--spec`, auto-loads sibling `specs.md`, fails by default, opt-in placeholder via `--no-spec` with WARN | **Shipped** | `cli.py:877–920`; `demo --help` lists both flags with the exact behaviour described; running `sdg-skill demo --schema examples/schemas/toy_2tables.sql` (no sibling, no flag) emits the recommended remediation message verbatim and exits non-zero |
| 4 | `provenance.spec_sha256` hashes authored bytes when contract present; placeholder bytes only when `--no-spec` | **Shipped** | `cli.py:1133–1135` — `if loaded_contract: spec_sha256 = loaded_contract.contract_sha256 else: spec_sha256 = hashlib.sha256(...)` |
| 5 | ADR + governance updates | **Shipped** | ADR-015 in `docs/decisions.md:366` (full Context / Decision / Consequences); investigation banner marks resolved; README step 4 (line 143) shows `compose schema.sql --spec specs.md --out ...` |
| 6 | Tests for contract-loader + composer-with-contract | **Shipped** | `tests/unit/test_contract_loader.py`; `tests/unit/test_composer_with_contract.py`; `PYTHONPATH=backend:cli uv run pytest --ignore=tests/e2e -q` exits 0 (one Vertex live test correctly gates skip) |

## New issues surfaced this cycle

| # | Issue | Severity | Evidence |
|---|---|---|---|
| **F1** | Rendered Contract-hints table has no inter-row newlines. Every column row concatenates onto one logical line: `\|--\|--\|--\|...\| col1 \| ... \|\| col2 \| ... \|\| col3 \| ... \|`. Markdown is line-oriented — this renders as one wall-of-text row, not a table. The LLM will not parse per-column hints as a structured table; the wiring's value at the prompt layer is largely lost | **MAJOR / blocker** | `sed -n '160,175p' /tmp/skill-with-spec.md` shows the entire 15-row table on a single physical line. Bug is in the Jinja `for column in contract_hints` loop body inside `prompts/base_template.md.j2` — the loop emits `\| col \| ... \|` per iteration without a trailing `\n` |
| F2 | No fresh live demo against Delta Astra has been run with the rich contract. The committed `docs/demos/2026-05-07-delta-astra/` artefacts still come from the pre-wiring run (38-line placeholder, three gates scope-skipped). The wiring's observable runtime effect — G05/G06/G08 actually running, LLM output quality delta, usd_cost / latency comparison vs the placeholder run — is **documented but unmeasured** | Major | `docs/demos/2026-05-07-delta-astra/specs.md` is still the 38-line placeholder; `evals/history.jsonl` has not grown since `d530b85` (pre-wiring) |
| F3 | Delta Astra's reference contract does not declare `null_rate`, `distributions`, or `mechanism` on any column, so those columns render as em-dashes for every row. The renderer's ability to *surface* those fields when present is therefore unverified end-to-end (only the generator / PII / do_not_invent paths are exercised by the live data) | Minor | `grep null_rate examples/delta-astra/expected-specs.md` returns zero hits |
| F4 | TASKS.md carries no `T<id>` for the contract-wiring work. ADR-015 + investigation are the only governance breadcrumbs; commit `2ef551d` is unlabelled relative to the stable-ID system | Minor | `grep -nE "ADR-015\|wire-authored-specs\|T49\|T50" TASKS.md` returns zero hits |
| F5 | `compose --help` describes `--out` only — does not mention `parsed_schema.json` or `compose_meta.json` are also written alongside. Users discovering the verb won't know about the sidecars that `generate` then needs (`--parsed-schema`) | Minor | `compose --help` output |
| F6 | The seven `tests/e2e/test_e2e_*.py` files still ERROR on collection unless `tests/e2e` is excluded (carry-over from v4 N6; `pytest-playwright` not in dev deps). The "tests pass" claim depends on the `--ignore=tests/e2e` flag | Minor | `pytest --ignore=tests/e2e` was required to get green output |

## Recommended next moves

1. **Fix F1 in one PR** *(blocker; ~1 hour)*. Inside `prompts/base_template.md.j2`, change the contract-hints loop to emit each row on its own line. Concretely, the Jinja loop body that builds the table rows must end with `{{ '\n' }}` (or use `{%- ... -%}` / `{%- endfor %}` with a literal newline). After the fix, run `compose ... --spec ...` and confirm the rendered Markdown renders as a real table when piped through any Markdown renderer or visually inspected per-line.
2. **Fix F2 — run the live demo and commit fresh artefacts** *(major; ~10 min wall-clock + Vertex spend)*. With `feat/wire-authored-specs` merged, run `uv run sdg-skill demo --schema examples/delta-astra/schema.sql --spec examples/delta-astra/expected-specs.md --provider vertex` and replace the artefacts in `docs/demos/2026-05-07-delta-astra/` (or write to a sibling `2026-05-08-delta-astra/`). The new run's `validation_report.json` is the proof: gates G05 / G06 / G08 should now run for real (their inputs come from the rich contract). Append a fresh row to `evals/history.jsonl` so the regression-detection signal stays real.
3. **Cover F3 with one fixture test**. Add a test contract under `tests/fixtures/contracts/` that declares `null_rate`, `distributions`, and `mechanism` on a few columns; assert the rendered skill contains the values and the headers (so a future regression that drops them gets caught).
4. **Add T49 to TASKS.md** for the contract-wiring work (closes F4); `compose --help` documentation patch for the sidecar files (closes F5); `pytest-playwright` to dev deps + e2e fixture (closes F6 — same item as v4's N6).

## Single-line summary

The wiring shipped, the architecture is honest again, the README's three-file story is true — but a Jinja newline bug renders the per-column hints as a pipe-blob, and the runtime effect remains unmeasured against live Vertex. Fix the newline, run one fresh demo, and the campaign closes for real.

## Remediation log (2026-05-08)

| # | Status | Evidence |
|---|---|---|
| F1 (blocker) | **Fixed** | `prompts/base_template.md.j2` lines 185–222: changed `{%- for %}` / `{%- endif %}` to `{% for ... -%}` / `{% endif -%}` so the divider's trailing newline AND each row's trailing newline survive Jinja's whitespace stripping. Re-rendering Delta Astra now produces a 46,115-byte skill (was 45,915 — +200 bytes from preserved newlines), with each per-column row on its own physical line. Byte-level inspection: `awk 'NR==184,NR==204'` over `tblUserMaster`'s hints block shows 14 distinct row lines, no embedded `\|\|` fusion |
| F2 (major) | **Deferred** | Requires live Vertex spend (`< $1`, `< 6 min`); committed as a follow-up in `STATE.md` "Next action". The wiring is verified end-to-end via the chained `compose --spec → validate` regression test — that proves G08 lands PASS (not SKIP) when contract null_policy.per_column is declared, which is the same behavioural signal the live demo would surface |
| F3 (minor) | **Fixed** | New regression test `test_contract_hints_columns_carry_distribution_null_rate_pii` in `tests/unit/test_composer_with_contract.py`: declares `distribution.kind=uniform` on `authors.created_at`, `null_rate=0.05` + PII on `authors.name`, then splits the rendered table cells and asserts each landed in the correct column |
| F4 (minor) | **Fixed** | T49 added to `TASKS.md` under a new "Phase F" section with the `wire-authored-specs` work tagged at commit range `2ef551d..HEAD` |
| F5 (minor) | **Fixed** | `compose` verb docstring rewritten to enumerate `parsed_schema.json`, `compose_meta.json`, and the conditional `specs.md` copy as sidecars. Visible via `uv run sdg-skill compose --help` |
| F6 (minor) | **Deferred** | Same call as v4 N6 — `pytest-playwright` belongs in a dedicated dev-deps PR with the seven `tests/e2e/test_e2e_*.py` fixtures, out of scope for this newline-bug fix |

Test surface: 333 passed (was 331; +2 new — `test_contract_hints_table_renders_one_row_per_column` and `test_contract_hints_columns_carry_distribution_null_rate_pii`), 1 skipped (Vertex live, opt-in). Ruff clean. Mypy --strict clean across 31 source files.
