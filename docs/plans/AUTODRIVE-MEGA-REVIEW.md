# AUTODRIVE-ESSENTIALS — final review

**Date:** 2026-05-07. **Range:** `1c6b280` → `3ea8bb6` (E1 → E9).
**Verdict:** APPROVE-WITH-FIXUPS

## Summary

The campaign closes the runtime gap end-to-end against live Vertex Gemini: per-table generator loop, ten validator gates, manifest/provenance/validation_report trio, eval framework module, and a committed Delta Astra demo (`pass=7 fail=0 skip=3`, $0.143372, 295.8s). Residual risk is concentrated in the README (stale Phase-0 prose contradicts the Status table the campaign was meant to make true) and in the eval framework not being wired to the demo verb, so `evals/history.jsonl` ships empty despite a green live run.

## Hard-check results

| # | Check | Result | Evidence |
|---|-------|--------|----------|
| 1 | README claims match runtime | FAIL | `README.md:150` says `generate` is a stub and lists `fake` as a provider; `README.md:159` says `validate` runs G09 only; `README.md:188-191` Status table says all four verbs `Works`. Two paragraphs contradict the table. |
| 2 | No fake/dry-run/mock leakage in source/docs | FAIL (README only) | `grep -RIin -E "\b(fake\|dry-run\|mock\|replay)\b" sdg_skill/` returns docstring-only mentions; `README.md:150` and `README.md:246` advertise `fake` as a CLI provider. |
| 3 | CLI rejects unknown providers with exit 64 | PASS | `uv run sdg-skill generate ... --provider anthropic` → exit 64. `uv run sdg-skill demo --schema ... --provider anthropic` → exit 64. Both print the typed Phase-1 message. |
| 4 | Run-artefact trio matches schemas | PASS | `jsonschema.validate` on each of the three committed JSON files against `specs/schemas/*.schema.json` — `manifest.json: PASS`, `provenance.json: PASS`, `validation_report.json: PASS`. |
| 5 | Provenance carries every PLAN §10 field | PASS | `missing top: []`. `code{git_commit, platform, python_version}` present. `llm{provider, model, model_version, seed, temperature, top_p, usage{input_tokens, output_tokens, total_tokens}, usd_cost=0.143372, usd_cost_approximate=true}` present. `gate_results_summary={pass:7, fail:0, skip:3, total:10}`. |
| 6 | Eval history append-only, schema-valid | FAIL | `wc -l evals/history.jsonl` → `0`. The eval runner exists at `sdg_skill/eval/runner.py` but the `demo` verb never calls into it (`grep history.jsonl sdg_skill/cli.py` returns nothing). `docs/eval-report.md:10` still promises "_first run will be appended by `sdg-skill demo`_". |
| 7 | Replay rehearsal, zero network egress | PASS | `unset GOOGLE_*; uv run sdg-skill validate docs/demos/2026-05-07-delta-astra/` → exit 0; output `summary: pass=7 fail=0 skip=3 total=10` (byte-equal to the committed `validation_report.json.summary`). |
| 8 | No surprise runtime dependencies | PASS | `pyproject.toml` mandatory deps: typer, rich, pyyaml, jinja2, sqlglot, faker, python-dotenv, jsonschema. `[project.optional-dependencies].llm = [google-genai, anthropic, openai, httpx]` — exactly the set called out by the campaign. |
| 9 | Test surface integrity | PARTIAL | `pytest --collect-only`: `304 tests collected`, all green (1 network-gated skip). `ruff check sdg_skill/`: `All checks passed!`. `mypy --strict sdg_skill/`: **4 errors** — `parser/schema_parser.py:414` union-attr, `cli.py:1061` two errors (no-untyped-def + missing dict type-args), `cli.py:1094` func-returns-value. |
| 10 | ADR-014 alignment | PASS | `sdg_skill/generator/llm_clients/vertex.py:171` defaults `model="gemini-3-flash-preview"`; lines 126-130 raise a typed `MissingVertexEnvError` derivative when `GOOGLE_CLOUD_LOCATION != "global"` for `gemini-3-*` models, with a remediation snippet. |

## Findings

### BLOCKER (3)

- **B1 — README contradicts the Status table the campaign was built to make true.**
  - **What:** `README.md:150` declares `generate` "a stub in the current Phase 0 runtime" and `README.md:159` declares `validate` "runs gate G09 only", while `README.md:188-191` lists every verb as `Works`. The reader is left guessing which paragraph is authoritative.
  - **Where:** `README.md:150`, `README.md:159`.
  - **Why:** The campaign's first hard rule ("README claims match runtime") fails on the deliverable's front page. Future operators will read the prose first and skip the table.
  - **Fix:** Rewrite both paragraphs to describe the shipped behaviour (live Vertex `generate`; G01–G10 in `validate`).

- **B2 — `fake` advertised as a user-visible provider.**
  - **What:** `README.md:150` ("plus a deterministic `fake` for offline tests") and `README.md:246` (vocabulary table) list `fake` as one of the providers a user can pass on the CLI. The CLI rejects it with exit 64.
  - **Where:** `README.md:150`, `README.md:246`.
  - **Why:** `docs/plans/AUTODRIVE-ESSENTIALS.md:7` explicitly forbids fake-provider mentions on user-visible surfaces. The README is the user-visible surface.
  - **Fix:** Drop `fake` from both lines; if `ReplayClient` needs naming, scope it to "tests-only fixture, never on the CLI."

- **B3 — `evals/history.jsonl` ships empty; demo never appends.**
  - **What:** `wc -l evals/history.jsonl → 0`. The Delta Astra live run finished green but no row was emitted. The `demo` verb does not import or call `sdg_skill.eval.runner`.
  - **Where:** `sdg_skill/cli.py` (`demo` and `generate` verbs); `docs/eval-report.md:10`.
  - **Why:** PLAN §9 commits `evals/history.jsonl` as the regression-detection signal; `docs/eval-report.md:10` promises that `sdg-skill demo` will append the first row. Neither is true.
  - **Fix:** Either wire the demo verb to call the eval runner once on success, or rewrite `docs/eval-report.md:10` and `sdg_skill/eval/runner.py` to make `python -m sdg_skill.eval.runner` the documented entry point and run it as part of the campaign close.

### MAJOR (2)

- **M1 — `mypy --strict sdg_skill/` is not clean.** Four errors: `parser/schema_parser.py:414` (`union-attr` on `Any | None`), `cli.py:1061` (`no-untyped-def` + missing `dict` type-args), `cli.py:1094` (`func-returns-value`). The release brief claims "type-check clean (`mypy --strict`) on the new surfaces." Fix the four sites or scope the brief's claim explicitly.

- **M2 — PAN redaction is missing.** `redact_str("4111-1111-1111-1111")` returns the input unchanged; `sdg_skill/io/redact.py:17-27` masks API-key shapes only. G10 emits Luhn-validated PAN excerpts into `validation_report.json`, which lands on disk and may be committed (as the demo did). The release brief acknowledges this under Open decisions; the gap remains.

### MINOR (3)

- **m1 — Stale test-count claims in README.** `README.md:8` badge says `tests-184`; `README.md:193` body says `213 tests passing`; the actual collection is `304 tests`. The campaign added 91+ tests, none of which are visible to a casual reader.
- **m2 — `docs/eval-report.md` carries a contract the runtime does not satisfy.** Line 10 ("_first run will be appended by `sdg-skill demo`_") and line 33 ("CI compares the latest run's `gate_pass_rate` to the trailing-N median") describe a flow the shipped code does not implement.
- **m3 — `eval.json` is documented in the README run-dir layout but is not produced.** `README.md:169` lists `eval.json # quality score` as part of the run-dir trio; no demo run carries one (`find docs/demos/ -name eval.json` is empty).

### NICE-TO-HAVE (3)

- **n1 — `print()` in `sdg_skill/io/redact.py:49`.** The kill-switch warning would be cleaner via the same logger every other module uses; today it sidesteps the redaction layer it is part of.
- **n2 — `sdg_skill/cli.py:105` and `:126` use `print()` for the version banner.** Stylistic; rest of the CLI uses `rich.console.Console`. Consolidating prevents drift.
- **n3 — Decimal-as-string for `usd_cost` would round-trip more safely.** `provenance.json` records `usd_cost: 0.143372` as a JSON number; the brief mentions a `Decimal` quantised to six places. Numbers with trailing zeros and very small costs are vulnerable to float-formatting drift across readers.

## Closing

Residual risk lives almost entirely in the documentation layer: the runtime is honest, the artefacts are schema-valid, the gates are pure-Python, the trio replays offline. The README contradicts itself, the eval framework is shipped but not wired, and `mypy --strict` is two short edits away from clean. The minimum fix-list to close: (1) rewrite the two stale README paragraphs and drop `fake` from the provider list; (2) wire `evals/history.jsonl` to the demo verb (or correct `docs/eval-report.md`); (3) resolve the four `mypy --strict` errors. Each fits in one line of patch. With those landed the campaign ships green; without them the README is the visible failure mode.
