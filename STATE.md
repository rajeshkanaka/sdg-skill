# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | F — AUTODRIVE-ESSENTIALS campaign in flight. The authoring half (compose + validate G09) ships at 213 tests, B+ reportcard. The runtime half (generate, validate G01–G10, demo) is being closed under `docs/plans/AUTODRIVE-ESSENTIALS.md`. |
| **Active task** | AUTODRIVE-ESSENTIALS — block **E9** in flight next (live demo across the eval fleet + release brief). Done so far: **E1** (run-artefact JSON Schemas), **E7** (Vertex Gemini client at `gemini-3-flash-preview` / `global`), **E2** (generator loop + `generate` verb), **E3** (gates G01–G08), **E4** (G10 content_safety), **E5** (run-artefact writers), **E6** (`demo` verb), **E8** (eval framework: `sdg_skill.eval.runner` + `specs/schemas/eval-report.schema.json` + append-only `evals/history.jsonl` + regenerated `docs/eval-report.md`; nine metrics per row including `gate_pass_rate`, `skill_coverage`, percentile latencies, `usd_cost`; runner rejects any provider that is not `vertex` in P0 with a Phase-1 message). Execution order: E1 → E7 → E2 → E3 → E4 → E5 → E6 → E8 → E9. |
| **Branch** | `main`. Per-block branches `feat/E<n>-<slug>` are created and squashed into main per `AUTODRIVE-ESSENTIALS.md` §5. |
| **Last commit** | `ad8f411` — `docs: scrub role-addressing tokens from tracked files` (11 files, 70 inserts / 70 deletes). |
| **Last action** | Voice rule applied repo-wide: every role-addressing token (`CTO`, `leadership`, `stakeholder`, `executive`, `exec`) was rewritten to remove the addressee. The substantive content (decisions, dates, file paths) is preserved. Reference `docs/cto-brief.md` is renamed to `docs/release-brief.md`. |
| **Next action** | Drive E1: lift `validation-report.schema.json`, `manifest.schema.json`, `provenance.schema.json` into `specs/schemas/`. Adapt to PLAN §10 (provenance fields) and §6b (gate IDs G01–G10, gate categories). TDD ordered: tests first, then schemas. |
| **Blockers** | None. Vertex auth is staged: `key.json` in repo root (gitignored), service-account JSON validated, project `adktalentpulse360`, location `global` (mandatory for `gemini-3-flash-preview` — see ADR-014). The four `GOOGLE_*` env vars must be exported in any shell that touches blocks E7 or later. |
| **Decision log** | ADR-001 legacy prompt structure · ADR-002 Vertex Gemini Flash 2.5 + temp=0 · ADR-003 reflector deferred · ADR-004 vocabulary correction (`specs.md` authored, `skills.md` generated) · ADR-009 `schema_reference` object + legacy alias · ADR-010 `null_policy` with Rubin 1976 mechanism · ADR-011 composer auto-lifts FK `do_not_invent` · ADR-012 parser strips and regex-extracts ALTER TABLE FKs · ADR-013 SHA-keyed parse cache (cache key normalised by `parsed.ddl_flavor` post-fix). |

## AUTODRIVE-ESSENTIALS — campaign brief

The campaign closes the runtime gap so that the README's seven-step flow works end-to-end against `--provider vertex` (live Gemini, real network, real spend). The plan lives at `docs/plans/AUTODRIVE-ESSENTIALS.md`. Execution order: **E1 → E7 → E2 → E3 → E4 → E5 → E6 → E8 → E9**. E7 moves second so every later browser smoke runs against the real LLM.

Hard rules (excerpt — full set in `AUTODRIVE-ESSENTIALS.md` §4):

- No fake/replay/mock/dry-run on the user-visible CLI. The CLI accepts only real-LLM provider names. A tests-only `ReplayClient` lives under `tests/_fixtures/` and is never importable from `sdg_skill.*`.
- Every `generate` and `demo` run writes manifest + provenance + validation_report. No partial-write modes.
- Every log line and every provenance field passes through `sdg_skill.io.redact.redact()`.
- Real Vertex calls only past E7. Budget: `usd_cost < $1.00` and wall-clock `< 6 min` per Delta Astra demo.

Stop / done criteria (excerpt — full set in §9): squashed E1–E9 commits on main; pytest green at ≥ 209 collected; live `sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex` exits 0 with all ten gates PASS or scope-SKIP; offline replay of committed `docs/demos/<date>-delta-astra/` artefacts validates with zero network egress; README status block lists all four CLI verbs as `Works`.

## Recent session log (committed work)

### Role-addressing scrub — landed in `ad8f411`
Eleven docs were scrubbed of every role-addressing token. The change is content-only: dates, decisions, file paths and architectural facts are preserved. Reference `docs/cto-brief.md` becomes `docs/release-brief.md` (E9 artefact path). CONTRACT-v1.md TOC anchors were re-synced after the section heading rewrites.

### Demo-fix round — landed in `04ab44b`
Three demo-blockers found in a real LLM test against Delta Astra, all fixed:
1. Topological sort broke on FK cycles (tblAnnotations was emitted first despite 4 unmet FKs). Replaced with cycle-aware topo: Kahn's BFS + min-unmet-deps tiebreak + back-edge tracking. Generic, not schema-specific.
2. `UNIQUE (a, b)` rendered as `()` because sqlglot puts columns in `node.this` as a Schema node. Added 4-fallback `_extract_unique_cols()` extractor; empty UNIQUEs are skipped.
3. Prompt was insufficient for AI-first quality. Full rewrite of `prompts/base_template.md.j2`: §0 self-sufficiency, §1 worked example with `cycle:` budget family, §3 cycle banner + per-table cycle markers + ⚠ cycle-FK FK markers, §4 ten-rule quality bar with explicit cycle-FK bootstrap, §5 nine-row failure-recovery decision table, §6 hard stop directive. Renamed §5/§6 from `Negative constraints/Pre-emit ritual` to `Failure recovery/Emission protocol`.

Tests: 65 passing (up from 56). Real Delta Astra render is demo-ready — `/tmp/delta_specs.md`, 27289 bytes, G09 PASS. tblCustOrganizations + tblUserMaster lead the topo with cycle markers; tblAnnotations now at position 14 (was 1); UNIQUE renders as `(iFKUserMasterId, iFKRoleMasterId)`.

### Pivot plan — written, awaiting sign-off
`docs/plans/CONTRACT-v1.md` (1144 lines, 15 sections). Synthesized from two parallel sub-agent investigations (industry contract-DSL prior art research + sdg-skill codebase strategy) plus deep grammar design. Two principal-architect reflection rounds applied (10 R1 critiques + 9 R2 critiques, all resolved). Three side-by-side filled-in YAML examples (medical Medisol patient records, Nifty trading book with paise scaling, Indian metro property listings) prove the universal grammar holds across domains. Companion arch doc `docs/plans/CONTRACT-v1-arch.md` carries T49–T70 task IDs, file inventory, risk matrix, test plan, provenance flow.

### Open items deferred to post-sign-off
1. **Excalidraw flow diagram** — JSON valid, render hit chromium timeout. Resume: `cd /Users/rajesh/.claude/skills/excalidraw-diagram-skill/references && uv sync && uv run playwright install chromium` then re-render. Once Phase A T55 lands, the diagram needs a "Contract" zone left of the parser.
2. **`sdg-skill harvest` post-processor** — Designed in §6.2 of CONTRACT-v1.md (stub harvester ships in Phase A T61a per Architect B's R1.B3 critique). Full LLM-streaming harvester is Phase 1. Solves the GPT-5-style polished UX for every LLM (Claude/Gemini/GPT/Llama) without having the LLM hallucinate `sandbox:/mnt/data` links or fake validation counts.
3. **Seven sign-off items** — listed in `docs/plans/CONTRACT-v1.md` §14.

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
