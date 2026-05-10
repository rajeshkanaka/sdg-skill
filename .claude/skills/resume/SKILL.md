---
name: resume
description: Use when starting or resuming a session in the sdg-skill repo to figure out where work was last left off and what to pick up next. Reads PLAN.md, STATE.md, TASKS.md, recent git log, reconciles them, and reports the next unblocked task.
---

# Resume protocol for sdg-skill

Run this whenever a session starts or resumes. Don't skip steps — the goal
is a single, reconciled view of "where are we right now" before any code is
read or written.

## Steps

1. **Big picture.** `cat PLAN.md` — re-read what we're building and why.
2. **Current state.** `cat STATE.md` — note the active task, current branch,
   last commit, last action, next action, blockers.
3. **Backlog.** `cat TASKS.md` — find the first task whose box is `[ ]`
   (not started) and whose listed deps are all `[x]` (done). That is the
   next task to pick up unless `STATE.md` says otherwise.
4. **Git reality check.** `git log --oneline -10` — read the last 10
   commits.
5. **Reconcile.** If `STATE.md` disagrees with `git log` (e.g. STATE says
   "branch X" but git is on branch Y, or STATE's last commit SHA doesn't
   match the current HEAD), **trust git** and update `STATE.md` to match
   reality before doing anything else.

## Report back

Print a short summary, in this exact shape:

```
Phase:        <from STATE.md "Phase">
Branch:       <git current branch>     (STATE: <STATE branch>)
Last commit:  <SHA>  <subject>
Active task:  <task ID + 1-line>     (or "None — pick next unblocked")
Next task:    T<id> — <title>
Why:          <which dep just unblocked it OR "STATE designates this">
Blockers:     <from STATE.md, or "None">
```

If reconciliation was needed, add a line: `Reconciliation: <what was wrong
in STATE.md, what you changed>`.

## Don't

- Don't start coding until the report is printed and (if relevant) STATE.md
  is updated.
- Don't infer the active task from `git log` alone if STATE.md is internally
  consistent — STATE.md captures intent that git can't.
- Don't pick a task whose deps include a `[~]` (in progress) or `[!]`
  (blocked) — surface that and ask.
