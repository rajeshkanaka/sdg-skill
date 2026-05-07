# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | E — C+ → B+ campaign **shipped**. Authoring tool (UI + CLI + backend) green at 184 tests. Reportcard regraded **B+**. |
| **Active task** | None — campaign closed by review-driven reconciliation (template ↔ schema gate, deleted duplicate `schema/`, README claims pruned to what ships). Next: pick from "Path B+ → A−" (reproducibility, PII taxonomy, severity tiers — see `reportcard.md`). |
| **Branch** | `main` (clean once the reconciliation commit is pushed). |
| **Last commit** | `9da16be` — `docs(readme): rewrite root + UI READMEs as a clear story`. Reconciliation commit follows. |
| **Last action** | Acted on `docs/plans/SPECS-MD-v2-REVIEW.md`: added template round-trip gate test, stripped unsupported fields from `docs/specs-template.md`, bannered the aspirational filled example, repaired README CLI claims, deleted duplicate `schema/` directory, refreshed test count to 184. |
| **Next action** | Decide which of the three "Path B+ → A−" increments to ship next: reproducibility (seed + idempotency), PII taxonomy (HIPAA-18 / GDPR Art 9 / Presidio entities), or validator severity tiers. |
| **Blockers** | None. |
| **Decision log** | ADR-001 legacy prompt structure · ADR-002 Vertex Gemini Flash 2.5 + temp=0 · ADR-003 reflector deferred · ADR-004 vocabulary correction (`specs.md` authored, `skills.md` generated) · ADR-009 `schema_reference` object + legacy alias · ADR-010 `null_policy` with Rubin 1976 mechanism · ADR-011 composer auto-lifts FK `do_not_invent`. |

## Canonical references for the CTO meeting (2026-04-29 12:00 IST)

| Document | Purpose | First-read |
|---|---|---|
| **`docs/plans/CONTRACT-v1.md`** | Universal-contract pivot plan with two-round principal-architect reflection | Start at "How to read this document" block + §1 + §4.4 + §14 |
| `docs/plans/CONTRACT-v1-arch.md` | Implementation phasing companion: T49–T70 task IDs, file inventory, risk matrix | After CTO buy-in on the canonical plan |
| `docs/sdg-skill-flow.excalidraw` | Today's pipeline (pre-pivot) flow diagram. JSON valid; PNG render pending chromium env fix | Optional visual aid for the demo |
| `docs/decisions.md` | ADR log; ADR-004 (pivot) + ADR-005 (domain packs) to be appended after sign-off | Audit trail |

## Recent session log (committed work)

### Demo-fix round — landed in `04ab44b`
Three demo-blockers found in a real LLM test against Delta Astra, all fixed:
1. Topological sort broke on FK cycles (tblAnnotations was emitted first despite 4 unmet FKs). Replaced with cycle-aware topo: Kahn's BFS + min-unmet-deps tiebreak + back-edge tracking. Generic, not schema-specific.
2. `UNIQUE (a, b)` rendered as `()` because sqlglot puts columns in `node.this` as a Schema node. Added 4-fallback `_extract_unique_cols()` extractor; empty UNIQUEs are skipped.
3. Prompt was insufficient for AI-first quality. Full rewrite of `prompts/base_template.md.j2`: §0 self-sufficiency, §1 worked example with `cycle:` budget family, §3 cycle banner + per-table cycle markers + ⚠ cycle-FK FK markers, §4 ten-rule quality bar with explicit cycle-FK bootstrap, §5 nine-row failure-recovery decision table, §6 hard stop directive. Renamed §5/§6 from `Negative constraints/Pre-emit ritual` to `Failure recovery/Emission protocol`.

Tests: 65 passing (up from 56). Real Delta Astra render is demo-ready — `/tmp/delta_specs.md`, 27289 bytes, G09 PASS. tblCustOrganizations + tblUserMaster lead the topo with cycle markers; tblAnnotations now at position 14 (was 1); UNIQUE renders as `(iFKUserMasterId, iFKRoleMasterId)`.

### Pivot plan — written, awaiting CTO sign-off
`docs/plans/CONTRACT-v1.md` (1144 lines, 15 sections). Synthesized from two parallel sub-agent investigations (industry contract-DSL prior art research + sdg-skill codebase strategy) plus deep grammar design. Two principal-architect reflection rounds applied (10 R1 critiques + 9 R2 critiques, all resolved). Three side-by-side filled-in YAML examples (medical Medisol patient records, Nifty trading book with paise scaling, Indian metro property listings) prove the universal grammar holds across domains. Companion arch doc `docs/plans/CONTRACT-v1-arch.md` carries T49–T70 task IDs, file inventory, risk matrix, test plan, provenance flow.

### Open items deferred to post-CTO-sign-off
1. **Excalidraw flow diagram** — JSON valid, render hit chromium timeout. Resume: `cd /Users/rajesh/.claude/skills/excalidraw-diagram-skill/references && uv sync && uv run playwright install chromium` then re-render. Once Phase A T55 lands, the diagram needs a "Contract" zone left of the parser.
2. **`sdg-skill harvest` post-processor** — Designed in §6.2 of CONTRACT-v1.md (stub harvester ships in Phase A T61a per Architect B's R1.B3 critique). Full LLM-streaming harvester is Phase 1. Solves the GPT-5-style polished UX for every LLM (Claude/Gemini/GPT/Llama) without having the LLM hallucinate `sandbox:/mnt/data` links or fake validation counts.
3. **Seven CTO sign-off items** — listed in `docs/plans/CONTRACT-v1.md` §14.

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
