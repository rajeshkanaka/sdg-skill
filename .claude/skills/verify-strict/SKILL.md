---
name: verify-strict
description: Use before opening a PR or claiming a task is done in the sdg-skill repo. Runs the full local quality gate (lint, typecheck, core tests, authoring tests) and reports a single pass/fail verdict. Catches the kinds of failures CI would catch, locally and quickly.
disable-model-invocation: true
---

# Strict local verification for sdg-skill

This is the local mirror of CI. Run it before opening a PR, before declaring
a task done, and before any "ready for review" claim. Don't claim success
until every step below has exited 0.

## Steps (run in order; stop at first failure)

1. **Lint.**
   ```bash
   make lint
   ```
   `ruff check .` — fail if any rule fires.

2. **Format check.** Verify no files would be reformatted (running format is
   a no-op in a clean tree):
   ```bash
   uv run ruff format --check .
   ```

3. **Typecheck.**
   ```bash
   make typecheck
   ```
   `mypy --strict sdg_skill` — fail on any error or untyped def.

4. **Core test suite + coverage gate.**
   ```bash
   make test
   ```
   Runs `pytest --cov=sdg_skill --cov-fail-under=85`. Fail if any test
   fails OR if coverage drops below 85%.

5. **Authoring test suite.** This is the gotcha — `tests/integration` and
   `tests/e2e` need `PYTHONPATH=backend:cli`, which the `make` targets set
   for you:
   ```bash
   make authoring-test
   ```
   Runs `authoring-unit` then `authoring-integration` then
   `authoring-e2e`. The `e2e` target rebuilds the UI, boots `uvicorn` and
   `vite preview`, and drives the chromium browser via Playwright.

## Report back

Print this exact shape after the run:

```
✅ lint            (ruff check)
✅ format          (ruff format --check)
✅ typecheck       (mypy --strict sdg_skill)
✅ test            (pytest, cov=<X>% / 85%)
✅ authoring-test  (unit + integration + e2e chromium)

VERDICT: PASS — safe to open PR / mark task done.
```

Or, on failure:

```
✅ lint
❌ typecheck       (mypy --strict sdg_skill — 3 errors)
   ── stop — fix the failures above before re-running.

VERDICT: FAIL
```

Show the first failure's actual output verbatim. Don't summarize errors —
the user needs to see the exact diagnostic to fix it.

## Don't

- **Don't** skip a step because "the change was small." The whole point of
  the gate is to catch the surprises.
- **Don't** rerun a single failing test in isolation and claim PASS.
  Re-run the full step that failed.
- **Don't** add `# noqa`, `# type: ignore`, or `--no-verify` to silence a
  failure. Fix the root cause; if the rule is wrong, change the rule
  config in `pyproject.toml` and explain why in the commit.
- **Don't** weaken the coverage gate (`--cov-fail-under=85`) to make a run
  pass.
