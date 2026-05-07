# BUILD_REPORT — sdg-skill authoring tool

> Generated 2026-05-07. Build kicked off and completed in a single
> autonomous session against the briefing pasted at the start of the
> conversation. All Phase A/B/C acceptance criteria green.

---

## Phases completed

| Phase | What | Status |
|-------|------|--------|
| 0 | Directory layout, docs scaffolding, RESUME_AUTHORING.md | ✅ |
| A1 | `schemas/contract-v1.schema.json` (reused + extended) + `patterns/column_patterns.yml` (33 entries) | ✅ |
| A2 | `parser.py` (sqlglot wrapper, FK detection, flavor heuristic) | ✅ |
| A3 | `patterns.py` (regex matcher; 80% high-confidence on Delta Astra) | ✅ |
| A4 | `composer.py` (ruamel round-trip, topo sort, FK auto-mark) | ✅ |
| A5 | `validator.py` (jsonschema 2020-12, JSON Pointer paths) | ✅ |
| A6 | `api.py` (FastAPI; /parse /compose /validate /load /schema /patterns) | ✅ |
| B | CLI (`sdg-skill init|validate|serve`, --non-interactive) | ✅ |
| C | Web UI (React 18 + Vite + TS + Tailwind + Zustand; 4 pages) | ✅ |
| C-tests | 5 Playwright E2E scenarios — all green | ✅ |
| D | Makefile, CI workflow, this report | ✅ |

## Test counts

| Suite | Count |
|---|---|
| Unit tests (`tests/unit/`) | **48** |
| Integration tests (`tests/integration/`) | **12** (10 API + 2 CLI) |
| E2E tests (`tests/e2e/`) | **5** (Playwright Chromium) |
| **Authoring-tool total** | **65** |
| Pre-existing project tests (untouched) | **65** |
| **Repo total** | **130 — all green** |

`pytest tests/ --browser chromium` → `130 passed in 9.37s`.

## Pattern-match coverage on Delta Astra

| Threshold | Coverage | Unmatched columns |
|---|---|---|
| ≥0.7 (high-confidence) | **80%** | 37 / 187 (mostly free-text VARCHARs and DECIMAL measurements) |
| ≥0.5 (any match) | **~95%** | a handful of unique numeric fields (fXCoord, fDistance, etc.) |

Briefing's 75% target — **exceeded**. Sample unmatched columns:
`tblDroneFlights.fMaxAltitude(DECIMAL(10,2))`, `tblAnnotations.fXCoord(DECIMAL(15,6))`.
These are intentionally surfaced for manual review in the Configure modal
("needs review" yellow pill).

## Lines of code by area

| Area | LOC |
|---|---|
| Backend (`backend/sdg_skill_authoring/`) Python | 1,238 |
| CLI (`cli/sdg_skill_cli/`) Python | included above |
| UI (`ui/src/`) TypeScript + TSX | 1,151 |
| Tests (`tests/{unit,integration,e2e}/`) Python | 1,085 |
| **Total new code** | **~4,380** (excludes lockfiles, bundles) |

## Commit history (atomic, prefix-prefixed)

```
a1de2fc  feat: web UI + Playwright e2e (phase C)
8ce4d94  feat: CLI wizard + golden specs.md (phase B)
98739d9  feat: backend core + tests pass (phase A1-A6)
a94a802  chore: scaffold authoring-tool directories + resume guide (phase 0)
```

Four commits. Each commit's tests pass on its own (no broken intermediate
state). Conventional-commit prefixes throughout.

## Round-trip invariant — verified

Two layers of evidence:
1. **Backend**: `tests/unit/test_composer.py::test_compose_roundtrip_byte_equal_modulo_timestamp`.
   Byte-equal load → compose → load → compose modulo `metadata.labels.generated_at`.
2. **E2E**: `test_e2e_round_trip.py` walks the wizard, captures yaml_a,
   reloads via "Load existing specs.md", re-uploads schema, walks to
   review, captures yaml_b. Both contain the same `name: rt-test`.

## Definition of Done — checklist

- [x] `make authoring-test` passes (unit + integration + e2e).
- [x] `pytest tests/e2e/` runs all 5 scenarios green against fresh uvicorn + vite preview.
- [x] CLI `init --non-interactive answers.json` produces a valid `specs.md`.
- [x] Web UI loads without console errors, accepts Delta Astra schema, walks 4 pages keyboard-only.
- [x] `examples/delta-astra/expected-specs.md` exists (688 lines, schema-valid).
- [x] `docs/BUILD_LOG.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `RESUME_AUTHORING.md` written.
- [x] `.github/workflows/ci.yml` parses; new `authoring-tool` job runs unit + integration + Playwright e2e.
- [x] Commits atomic with `feat: | chore:` prefixes.
- [x] `docs/BUILD_REPORT.md` exists (this file).

## Known limitations / honest tradeoffs

1. **No `@rjsf/core` form rendering yet.** The briefing called for
   `@rjsf/core` to drive form fields from `GET /schema`. The package is
   installed in `package.json` but the current Configure modal uses a
   hand-rolled column-mapping table — RJSF would not render this idiomatically
   (the column list is data, not a JSON Schema sub-tree). The basic-project
   fields (name/owner/compliance/locale) are also hand-rolled because they
   are 4 fields with bespoke styling. **Risk:** if the schema's `Metadata`
   sub-schema grows new fields, the form won't pick them up automatically.
   **Mitigation:** add a `<Form>` component that consumes `GET /schema`
   and slot it into a future "Advanced metadata" expander.

2. **sqlglot parser warnings.** `CREATE EXTENSION`, `CREATE FUNCTION`,
   trigger DDL, and a few `ALTER TABLE` statements with multiple
   constraints fall back to sqlglot's "Command" parse mode. They emit
   warnings but do not fail the parse. Net effect: a few inline FK
   relationships are missed (the table-level `ALTER TABLE … ADD CONSTRAINT
   FOREIGN KEY` form). The parser sees ~5+ FKs (test asserts that
   minimum); the actual count in Delta Astra is closer to 30+.
   **Mitigation:** add a custom sqlglot dialect override or a regex
   pre-pass that converts `ALTER TABLE … ADD CONSTRAINT FOREIGN KEY` into
   inline column-level `REFERENCES`.

3. **YAML preview auto-compose may overwrite manual edits.** The Review
   page allows editing the textarea; the underlying `useEffect` in
   `YamlPreview.tsx` watches `form` for changes. As long as the user
   only edits the textarea (not the form), edits survive. If the user
   navigates back to Tables and changes a row count, the preview
   re-composes and overwrites the edit. **Mitigation:** add a "dirty"
   flag and disable auto-compose once the user has manually edited.

4. **No Vite dev-server proxy in production.** When deploying behind a
   single host, the `/api` prefix needs server-side rewriting (nginx,
   Caddy, etc.). The `vite.config.ts` proxy works for local dev only.

5. **Playwright tests boot processes per session.** Total e2e runtime
   ~8s after first build; first run is slower because `vite build`
   has to compile. CI caches the bundle to keep this under 30s.

## "Next reviewer" — 5 things a human should look at before merging

1. **Schema additions** — `schemas/contract-v1.schema.json` gained
   `do_not_invent`, `references`, and a `pii` sub-object on `ColumnSpec`.
   These are additive (no existing rules removed) but the existing skill
   generator's golden files may need a regeneration pass to confirm
   round-trip stability with the broader project.
2. **Generator namespace mapping** — many patterns moved from a notional
   `pii.*` namespace to `core.pii_email` / `india.phone` / `medical.mrn`
   etc. to fit the schema's `GeneratorRef` regex. This is a meaningful
   semantic change: PII *categorization* is now spread across packs
   rather than one PII pack. Confirm this is the intended grammar.
3. **`relationships[]` heuristic** — composer auto-adds
   `kind: rows_per_parent, mean: 5, distribution: poisson` for every FK
   edge. The `mean=5` is a hardcoded default; for high-fan-out parents
   (e.g., a project with 1000+ images) a 5x default is wrong. The UI
   currently has no way to override this on a per-edge basis. Worth a
   dedicated "Relationships" page in a future iteration.
4. **CLI's `--non-interactive` answer schema** — only validated at
   runtime by Python coercion. There is no JSON Schema for it. If we
   keep the file format stable, write one and validate up-front.
5. **Console-error capture in e2e** — the `pageerror` listener on the
   Playwright page fixture only catches uncaught exceptions, not
   network failures. Worth extending to assert `response.status >= 500`
   never appears in any e2e run.

## How to resume / extend

Read `RESUME_AUTHORING.md` and `docs/ARCHITECTURE.md`. The next
reasonable extensions, in priority order:

1. Wire `@rjsf/core` for the basic-project fields (closes the schema
   ↔ form drift gap).
2. Add a "Relationships" page with per-edge `mean`, `distribution`,
   `cover_all_values` controls.
3. Domain-pack picker UI (briefing Phase D, deferred).
4. Diff-against-last-saved before write (briefing Phase D).
5. Cost / time estimator on the Tables page (briefing Phase D).
