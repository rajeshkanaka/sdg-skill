# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | 0 — POC for CTO meeting 2026-04-29 12:00 IST. **COMPOSE PATH SHIPPED.** |
| **Active task** | T35+ (Phase-0 generate path: FakeClient + Vertex client + per-table loop). The compose path — the deliverable specs.md — is done. |
| **Branch** | `main` |
| **Last commit** | `77a77f9` (T07–T34: compose path) + 1 follow-up (sqlglot stderr silencing + inline UNIQUE + 2 regression tests) |
| **Last action** | Two-round principal-architect review, all 12 targeted fixes verified by an independent reviewer; **0 demo-blockers**. CTO can now run `sdg-skill compose <any_postgres.sql>` and hand the resulting specs.md to any LLM (Vertex Gemini, Claude, GPT-4o, Llama). 56 tests, 87% coverage, ruff+format clean. Real-world validation: Delta Astra schema (16 tables, 48 FKs after ALTER detection) renders to a 24KB G09-passing skill with no stderr noise. |
| **Next action** | (a) Tomorrow's demo: `sdg-skill compose <customer_schema.sql> --out runs/demo/specs.md` then paste specs.md into Gemini/Claude. (b) Phase-0 next code task: T26–T30 (FakeClient + Vertex client + per-table topo loop) so `sdg-skill generate` removes the human-paste step. |
| **Blockers** | None. |
| **Decision log** | ADR-001 specs.md contract, ADR-002 Vertex Gemini Flash 2.5 + temp=0, ADR-003 reflector deferred to P1. See `docs/decisions.md`. |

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
