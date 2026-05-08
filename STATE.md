# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | F — AUTODRIVE-ESSENTIALS closed; the runtime half now also reads the authored `specs.md` end-to-end (ADR-015). The investigation `docs/plans/INVESTIGATION-spec-runtime-disconnect.md` is RESOLVED. |
| **Active task** | None. The runtime path now consumes the authored `specs.md` via `compose --spec` and `demo --spec / --no-spec`. Verified: composing `examples/delta-astra/schema.sql` with `--spec examples/delta-astra/expected-specs.md` produces a 45,915-byte skill (was ~25 KB) carrying every authored generator, PII tag, FK `do_not_invent` marker, and the `Contract directives` block. `provenance.spec_sha256` hashes the authored bytes; the skill identity tuple finally captures what the team authored. The chained `compose --spec → validate` regression test proves G08 lands PASS (not SKIP) when the authored contract declares `null_policy.per_column` — the discriminator the advisor asked for. Test surface: 331 tests (was 304; +27 new); ruff clean; mypy --strict clean across 31 source files. |
| **Last commit** | `6b4bd63` (chain test) on `feat/wire-authored-specs`; squash-merge onto `main` after PR review. |
| **Branch** | `feat/wire-authored-specs` (per CLAUDE.md branching rule for risky / large changes; PR squash-merges into `main`). |
| **Last action** | Shipped contract loader (`sdg_skill/composer/contract_loader.py`), wired into composer (per-column generator/distribution/null_rate/PII/FK hints into §3 *Contract hints*; `spec.llm` into §0a *Contract directives*; `spec.banned` into §4), wired into CLI (`compose --spec`, `demo --spec`, `demo --no-spec`). 26 new tests across loader, composer, compose CLI, and demo CLI. |
| **Next action** | Squash-merge `feat/wire-authored-specs` into `main`. Open follow-up tasks: (1) eval pipeline at `sdg_skill/eval/_pipeline.py` still synthesises a placeholder; folding the loader in there closes the last placeholder path. (2) v1 contract schema amendment for `xor_parent` / `file_url_domain` relationship blocks, so projects can declare them in a schema-validated authored contract instead of relying on the gates' tolerant readers. |
| **Blockers** | None. Live Vertex demo against the new path remains a follow-up — exit-code-0 with G05/G06/G08 in PASS (not SKIP) is the remaining empirical signal that requires the four `GOOGLE_*` env vars and a small spend. |
| **Decision log** | ADR-001..ADR-014 (see prior history) · **ADR-015 authored specs.md flows into the runtime composer end-to-end (this PR)**. |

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
