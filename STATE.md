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
| **Active task** | `T06a` — see `TASKS.md` |
| **Branch** | `main` |
| **Last commit** | `530ce6e` (T01–T05d: scaffold + governance + CI + lockfile) |
| **Last action** | Scaffold + governance + CI committed (T06 done). 60-package uv.lock generated. CI configured with ruff + mypy --strict + pytest --cov-fail-under=85 + JSON-Schema lint. Eval set (toy / library / delta_astra) committed. ADR-001/002/003 written. |
| **Next action** | T06a — write `tests/conftest.py` with shared fixtures (parsed_toy, parsed_library, parsed_delta_astra, fake_client, tmp_run_dir, make_run_id). After that: T07 (redact tests) → T08 (redact impl) → T09/T10 (logger) → T11 (run_id) → T12/T13/T14 (parser). |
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
