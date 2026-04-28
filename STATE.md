# sdg-skill — Session State

> **Read me first when resuming.** This file is the single source of truth for
> "where are we right now". It is rewritten on every session boundary and on
> every task completion. If this file disagrees with `git log`, **trust git**
> and reconcile this file.

---

## Right now

| Field | Value |
|-------|-------|
| **Phase** | 0 — POC for CTO meeting 2026-04-29 12:00 IST |
| **Active task** | `T04` — see `TASKS.md` |
| **Branch** | `main` |
| **Last commit** | _none yet — repo just initialised_ |
| **Last action** | Two-round principal-architect review applied. PLAN.md rev 3 + TASKS.md rev 3 land industry-grade controls: specs.md contract pinned, prompt-injection defence in composer, stable G01–G10 gate IDs, content-safety gate G10, 85% coverage CI, lockfile, Makefile, eval-history regression signal, demo backup plan, cost metering pinned to Vertex usage_metadata, redaction layer + dev-only kill-switch. T01–T03 done. |
| **Next action** | T04 — write README.md, CLAUDE.md, LICENSE, SECURITY.md, CODEOWNERS, decisions.md template, eval-report.md template. Then T05/T05a/T05b/T05c (CI + Makefile + lockfile + __init__.py), then T06 (first commit). |
| **Blockers** | None. |
| **Decision log** | `docs/decisions.md` (template created as part of T04). First three ADRs pre-decided: (1) Vertex Gemini Flash 2.5 + temperature=0 for Phase 0; (2) specs.md as versioned skill artefact with frontmatter + §0–§6 contract; (3) reflector deferred to Phase 1 to honour 24h budget. |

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
