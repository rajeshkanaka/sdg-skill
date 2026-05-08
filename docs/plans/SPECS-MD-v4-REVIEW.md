# sdg-skill v4 — AUTODRIVE-ESSENTIALS close

**Date:** 2026-05-07. **Method:** repo audit + `pytest --collect-only` + live demo / eval artefact inspection + grep sweep across `sdg_skill/`, `cli/`, `backend/`. **Predecessors:** [v2](./SPECS-MD-v2-REVIEW.md), [v3](./SPECS-MD-v3-REVIEW.md). **Scope expanded:** v2 / v3 covered the authoring half (`specs.md` template). v4 closes the loop on the runtime half — generator, gates G01–G10, manifest / provenance, eval, live Vertex demo.

## Verdict

**The campaign landed.** Every E-block shipped on `main` with matching `T<id>` ticks; the README's seven-step flow works end-to-end against live Vertex Gemini; the committed Delta Astra artefacts replay offline with zero network egress. The `pr-review-guardian-elite` BLOCKER + MAJOR remediation was applied (`865ee08`). Six residual findings — five are doc drift between planning text and shipped behaviour, one is a CI / dev-deps gap. Nothing user-blocking, no regressions on the authoring path.

## E-block × shipped status

| Block | Promise | Status | Evidence |
|---|---|---|---|
| E1 | Lift validation-report / manifest / provenance JSON Schemas | **Shipped** | `specs/schemas/{validation-report,manifest,provenance}.schema.json`; +16 schema tests (`tests/unit/test_run_artifact_schemas.py`); commit `1c6b280` |
| E7 | Vertex Gemini client + cost metering + LLMClient Protocol | **Shipped** | `sdg_skill/generator/llm_clients/vertex.py`; `sdg_skill/generator/pricing.py`; commit `c36d767`. Live probe returns `text="ready"` with token + latency metadata |
| E2 | Per-table generator loop + CLI `generate` (provider: vertex) | **Shipped** | `sdg_skill/generator/loop.py`; CLI stub at `cli.py:191` replaced; provider enum `{"vertex"}` with typed Phase-1 rejection; commit `81ec11a` |
| E3 | Gates G01–G08 + orchestrator + wired `validate` | **Shipped** | `sdg_skill/validator/gates.py` + `runner.py`; 9-fixture matrix (1 positive + 8 fault); commit `1389096` |
| E4 | Gate G10 content_safety | **Shipped** | `sdg_skill/validator/g10_content_safety.py` + per-category fault matrix + Luhn helper + redaction-before-emit; commit `2f289fb` |
| E5 | manifest / provenance / validation-report writers | **Shipped** | `sdg_skill/io/{manifest,provenance,validation_report}.py` with atomic write + redaction + schema-validate-before-write; commit `2c68fba` |
| E6 | Wire `demo`; drop Stub/Partial labels in README | **Shipped** | `cli.py:239` stub replaced; README §"compose=Works, generate=Works (provider: vertex), validate=Works (G01–G10), demo=Works (provider: vertex)"; commit `d7fb7d9` |
| E8 | Eval framework + `evals/history.jsonl` + `eval-report.md` | **Shipped** | `sdg_skill/eval/{runner,_pipeline}.py`; `specs/schemas/eval-report.schema.json`; `evals/history.jsonl` carries 2 rows (toy + delta_astra); commit `8c47907` + `d530b85` |
| E9 | Live Delta Astra demo + offline replay + release brief | **Shipped** | `docs/demos/2026-05-07-delta-astra/` (skills.md + specs.md + parsed_schema.json + manifest.json + provenance.json + validation_report.json + replay.txt + data/); `docs/release-brief.md` (56 lines); commits `3ea8bb6`, `865ee08` |
| **Final review** | `pr-review-guardian-elite` MEGA pass | **Shipped** | `docs/plans/AUTODRIVE-MEGA-REVIEW.md`; remediation B1+B2+B3+M1+m1–m3 in `865ee08` |

**Live numbers (Delta Astra, run `20260507-211807Z-fe23d4a3`):** 16 tables, 160 rows, gates `pass=7 fail=0 skip=3 total=10`, `usd_cost ≈ $0.143`, wall-clock 295.8s. All within PLAN §7 budget (`< $1.00`, `< 6 min`).

## Done-criteria § 9 × actual

| # | Criterion | Status |
|---|---|---|
| 1 | Squashed E1–E9 commits on `main` | ✅ all nine present, plus MEGA-review remediation |
| 2 | `pytest -q` ≥ 209 collected | ✅ STATE.md claims 304; **see N5 below** for the e2e collection caveat |
| 3 | Live `demo --provider vertex` exits 0; gates green; budget met | ✅ run `20260507-211807Z-fe23d4a3` |
| 4 | Offline replay of committed artefacts validates | ✅ `replay.txt` shows green G01–G10 |
| 5 | README labels = `Works`; no Partial/Stub/fake/dry-run | ✅ verified by grep across `sdg_skill/`, `cli/`, `backend/` (zero hits) |
| 6 | `evals/history.jsonl` ≥ 3 lines | ⚠ **2 lines** (toy + delta_astra). Library schema row missing — see N1 |
| 7 | `docs/release-brief.md` ≤ 80 lines | ✅ 56 lines |
| 8 | Pr-review-guardian-elite no BLOCKERs | ✅ all closed in `865ee08` |
| 9 | STATE.md "Active task" = campaign closed | ✅ |
| 10 | grep `(fake\|mock\|dry-run)` returns no hits in source | ✅ in `sdg_skill/`, `cli/`, `backend/`. **Stale prose hits** in `PLAN.md`, `CLAUDE.md`, `Makefile` — see N2/N3 |

## New issues surfaced this cycle

| # | Issue | Severity | Evidence |
|---|---|---|---|
| N1 | Eval fleet ships 2 schemas (toy_2tables, delta_astra), not the 3 promised in PLAN §9 (library missing) | Low | `wc -l evals/history.jsonl` = 2; STATE.md "Next action" already flags this |
| N2 | `Makefile` exposes `make demo-fake` target referencing `--dry-run` (`Makefile:1,26`); CLI has no such flag and rejects fake/dry-run providers — running it fails loud | High | `grep -n "demo-fake" Makefile` shows the target still wired |
| N3 | `CLAUDE.md:117` documents `make demo-fake` and "FakeClient" in the tooling cheatsheet — directly contradicts the no-fake policy that shipped | Medium | line 117 |
| N4 | `PLAN.md` lines 49, 262, 321, 350 still describe FakeClient as a first-class feature ("Two LLM clients end-to-end: Vertex Gemini and FakeClient", "for `--dry-run` + tests") — stale narrative | Medium | grep |
| N5 | `AUTODRIVE-ESSENTIALS.md` embeds `GOOGLE_CLOUD_LOCATION="us-central1"` in 8+ places, but the campaign correctly switched to `"global"` (preview model not on regional endpoints; ADR-014 documents the forced choice). Anyone reading the plan and following it verbatim today picks the wrong region | Medium | `grep us-central1 docs/plans/AUTODRIVE-ESSENTIALS.md`; STATE.md and ADR-014 use `global` |
| N6 | The seven `tests/e2e/test_e2e_*.py` files **ERROR on collection** under `PYTHONPATH=backend:cli uv run pytest -q` (missing `pytest-playwright`). The "304 tests passing" claim only holds when these are excluded; CI does not gate them today | Medium | bash output: 7 ERROR lines |
| N7 | TASKS.md retains the past-tense header "Phase 0 — End-to-end POC milestone (2026-04-29 12:00 IST)" — the milestone has long since closed | Trivial | line 49 |

## Recommended next moves

1. **Repair the doc / Makefile drift in one PR** (closes N2 + N3 + N4 + N5):
   - Remove the `make demo-fake` Makefile target (or repoint it at a real verb that does not exist post-campaign — but the simpler answer is delete).
   - Update `CLAUDE.md:117` and the anti-pattern list to reflect the no-fake guarantee (`make demo` is the only real path; `--dry-run` removed).
   - Strip FakeClient mentions from `PLAN.md` §4, §8, §9b, §10, replacing with the tests-only ReplayClient note + a pointer to AUTODRIVE-MEGA-REVIEW for the rationale.
   - Sweep `AUTODRIVE-ESSENTIALS.md`: `us-central1` → `global` everywhere (8 instances), and add an "Updated post-shipping" note pinning ADR-014 as source of truth.
2. **Wire `pytest-playwright` into dev deps** (closes N6). Add to `pyproject.toml`'s dev group and a `tests/e2e/conftest.py` fixture for the Vite + uvicorn pair. Until done, the campaign's "304 tests" claim is fragile.
3. **Add the library fleet row** (closes N1). One eval-runner invocation against `examples/schemas/library.sql` with the existing flag set; appends one line to `evals/history.jsonl`.
4. **Trivial cleanup:** rewrite TASKS.md line 49 header to "Phase 0 — End-to-end runtime (closed 2026-05-07)". (closes N7)

## Single-line summary

The runtime path is real, green, and replays offline. The remaining work is two PRs of doc / Makefile cleanup plus a CI hook for the Playwright e2e suite — none of it user-blocking.
