# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | 0 — POC for CTO meeting 2026-04-29 12:00 IST. **COMPOSE PATH SHIPPED + DEMO-FIX ROUND DONE.** |
| **Active task** | Paused mid-session for break. Resume by reading the **paused work** subsection below before doing anything else. |
| **Branch** | `main` (uncommitted changes — see paused work) |
| **Last commit** | `5bf18e5` (T34+: silence sqlglot stderr + inline UNIQUE) — **uncommitted demo-fix work sits on top** |
| **Last action** | Two-round principal review verified, then a real LLM demo against Delta Astra found 3 demo-blockers (broken topo on cycles, empty UNIQUE rendering, prompt insufficient for AI-first quality). All three fixed in a follow-up round: cycle-aware topo with min-unmet-deps tiebreak + back-edge tracking, robust 4-fallback UNIQUE column extractor, principal-grade prompt rewrite. **Tests: 65 passing (was 56). Real Delta Astra render is demo-ready: tblCustOrganizations + tblUserMaster lead the topo with cycle markers, tblAnnotations now at position 14 instead of 1, UNIQUE renders as `(iFKUserMasterId, iFKRoleMasterId)`. G09 still PASS at 27289 bytes. Then started a flow diagram (excalidraw) — JSON valid, render hit a chromium timeout unrelated to content.** |
| **Next action** | (a) Commit the demo-fix round. Proposed message: `Tdemo-fix: cycle-aware topo + multi-col UNIQUE + AI-first prompt rewrite`. 8 modified files (parser/types.py, parser/schema_parser.py, composer/compose.py, prompts/base_template.md.j2, validator/g09_well_formed.py, tests/test_parser.py, tests/test_composer.py, tests/test_g09_well_formed.py). DO NOT commit `compose_meta.json`, `schema.sql`, `specs.md` in repo root — those are leftover demo artifacts. (b) Address the open design question logged below in **paused work**. (c) Resume the flow diagram once the playwright/chromium environment is happy. |
| **Blockers** | None for the compose path — all green. The diagram render is blocked by a playwright timeout (probably needs `uv run playwright install chromium` re-run in `.claude/skills/excalidraw-diagram-skill/references/`). |
| **Decision log** | ADR-001 specs.md contract, ADR-002 Vertex Gemini Flash 2.5 + temp=0, ADR-003 reflector deferred to P1. See `docs/decisions.md`. |

## Paused work — read this when resuming

### 1. Uncommitted demo-fix changes (the demo-blocker round)
Files modified, all tests green (`uv run pytest -q` → 65 passed):
- `sdg_skill/parser/types.py` — added `topological_order_with_back_edges()`. Algorithm: Kahn's BFS; on cycle, pick the table with fewest unmet deps (alphabetical tiebreak), mark its still-unmet FKs as back-edges, emit it. Generic — works for any cycle topology, not Delta-Astra-specific.
- `sdg_skill/parser/schema_parser.py` — added `_extract_unique_cols()` with 4 fallback strategies (sqlglot's `node.this.expressions` → `node.expressions` → Identifier walk → regex on rendered SQL). Empty UNIQUEs are now skipped instead of rendered as `()`.
- `sdg_skill/composer/compose.py` — uses the new topo method, builds `back_edge_index` keyed by `(child, fk_columns_tuple, parent)`, passes `back_edges`, `cyclic_tables`, `has_cycles` to template; meta gets `back_edge_count` + `back_edges` list.
- `prompts/base_template.md.j2` — full rewrite of §0 through §6. Highlights: §0 self-sufficiency directive, §1 worked example with budget+csv pair + `cycle:` family, §3 cycle banner + per-table `*(participates in a cycle — see §4.1)*` annotation + `[⚠ cycle-FK]` FK marker, §4 ten-rule quality bar with cycle-FK NULL/self-ref bootstrap exception, UUID stability, ISO-8601 dates, banned-list, §5 nine-row failure-recovery decision table covering refusal, prose-leak, fence-wrap, mid-stream-stop, prompt-injection, contradictions, §6 hard stop directive. Section names changed from `§5 Negative constraints / §6 Pre-emit ritual` to `§5 Failure recovery / §6 Emission protocol`.
- `sdg_skill/validator/g09_well_formed.py` — required-headings tuple updated to match new §5/§6 names.
- `tests/test_parser.py` — added 5 regression tests: multi-col UNIQUE extraction, named multi-col UNIQUE, two-table cycle back-edge resolution, Delta Astra topo correctness (tblAnnotations after parents), DAG schemas have empty back_edges.
- `tests/test_composer.py` — added 4 tests: cycle markers reach specs.md, no cycle markers in DAGs, UNIQUE columns render in specs.md, end-to-end Delta Astra topo signal.
- `tests/test_g09_well_formed.py` — heading-name updates (§5/§6 renamed).

Demo artifact (do NOT commit): `/tmp/delta_specs.md` (27289 bytes, G09 PASS, can be pasted into Claude/ChatGPT/Gemini for the CTO demo).

### 2. Open design question (asked just before the break)
The user observed that when specs.md is given to different LLMs, the **output presentation** varies wildly: some dump CSV inline (ugly), GPT-5-class models return a polished markdown reply with `sandbox:/mnt/data/...` download links + a one-line validation summary. They asked: *should we enforce that beautiful UX in specs.md as a contract?*

**Answer to give them when they resume** (principal-grade reasoning, did not deliver yet):
- **No, do not enforce file-link UX in specs.md.** The `sandbox:/mnt/data/...` shape is ChatGPT-specific (code interpreter). Claude and Gemini cannot save files; mandating that contract makes them hallucinate fake download links — worst possible UX.
- **Also no on validation summaries.** LLMs lie about row counts. We cannot verify "Validated: 16 tables, 660 rows" without re-validating, so emitting it from the LLM is anti-AI-first (we'd be trusting the LLM where determinism is cheap).
- **The right move is a `sdg-skill harvest` post-processor.** Read raw LLM stdout, split on `csv table=<name>` markers, write one .csv per table, zip them, run G09/G10/G* validators deterministically, emit the polished markdown summary with real counts. This gives every LLM (Claude/Gemini/GPT/Llama) the same beautiful UX — without the LLM having to fake it.
- This keeps specs.md cross-LLM portable (the AI-first promise) and moves presentation polish into our deterministic code. The diagram in `docs/sdg-skill-flow.excalidraw` should grow a "Harvest" stage between "LLM stdout" and "seed CSV bundle" once this is decided.

### 3. In-progress flow diagram
- File: `docs/sdg-skill-flow.excalidraw` (JSON is valid — `python3 -c "import json; json.load(open(...))"` passes).
- Three zones complete: **A** schema.sql + parser + topo + composer (left column), **B** specs.md HERO showing §0–§6 with section-purpose colors (center), **C** four LLMs (Claude/Gemini/GPT/Llama) fanning into a shared `LLM stdout` evidence artifact (right).
- Render failed with `playwright TimeoutError: Page.wait_for_function ... timeout 30000ms exceeded`. This is an environment issue, not a content issue. To fix on resume: `cd /Users/rajesh/.claude/skills/excalidraw-diagram-skill/references && uv sync && uv run playwright install chromium` and retry the render. After it renders, do the 2–4 iteration vision-and-defects fix loop the skill demands.

### 4. Demo-day TODO when resuming
1. Commit the demo-fix round (see "Last commit" → "Next action" above).
2. Update STATE.md "Last commit" with the new SHA.
3. Re-render the diagram and iterate to demo quality.
4. Decide on `sdg-skill harvest` (the design question above) — if yes, scope it as a Phase-0.5 task before the CTO meeting.
5. Confirm the demo path: `sdg-skill compose <customer_schema.sql> --out specs.md` + paste specs.md into the LLM of choice + show the budget+csv blocks streaming back.

## Resume protocol (do this on every fresh session)

1. `cat PLAN.md` → understand what & why.
2. `cat STATE.md` → understand current task + branch.
3. `cat TASKS.md` → confirm task IDs, pick up first `[ ]` whose deps are `[x]`.
4. `git status && git log --oneline -10` → reconcile reality with STATE.md.
5. If `STATE.md "Last commit"` ≠ `git rev-parse HEAD`: **git wins**; fix STATE.md.

## Handoff protocol (do this before ending a session)

1. Tick completed boxes in `TASKS.md` (and add a one-line note per completion).
2. Update `STATE.md`:
   - Active task → next `[ ]`.
   - Last commit → `git rev-parse HEAD`.
   - Last action → 1 sentence.
   - Next action → 1 sentence.
3. `git add -A && git commit -m "T<id> ..."` (if anything is staged).
4. Optional: push to remote if remote configured.

## Why STATE.md and not memory

Memory survives within a session. Compaction loses fine detail. Across
machines, across people, across days, only files survive. Every chat-state
fact that must outlive the chat lives here, in `TASKS.md`, or in git.

## Sister files

| File | Purpose | Update cadence |
|------|---------|----------------|
| `PLAN.md` | What we are building and why. Stable. | On phase boundary. |
| `STATE.md` | Where we are right now. Volatile. | On every task completion + session boundary. |
| `TASKS.md` | What is left to do, in order, with stable IDs. | On every task completion. |
| `docs/decisions.md` | One paragraph per architectural decision. Append-only. | Lazily, when a non-obvious choice is made. |
