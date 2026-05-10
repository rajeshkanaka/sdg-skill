---
name: demo
description: Use to run the canonical Delta Astra end-to-end demo for sdg-skill — composes the schema, calls the LLM, validates the output, and writes the manifest + provenance. Has a no-network fallback. Costs ~$1 and takes ~6 minutes when run against real Vertex.
disable-model-invocation: true
---

# Run the Delta Astra demo

This skill drives the canonical end-to-end demo: parse → compose → LLM call
→ validate → write provenance. Two modes:

- **Real** — `make demo` against Vertex Gemini. Costs roughly $1, takes
  about 6 minutes wall-clock, requires four `GOOGLE_*` env vars.
- **Fake** — `make demo-fake` with `--dry-run`. Uses `FakeClient`, no
  network, fast. Use this to validate the wiring or to demo offline.

## Pre-flight (real mode only)

Check the four env vars are set before invoking:

```bash
env | grep -E '^GOOGLE_' | sort
```

You need: `GOOGLE_APPLICATION_CREDENTIALS` (path to a JSON key — typically
`./key.json`), `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, and the
Vertex model env var. If any are missing, **stop** and tell the user which
ones — don't try to "guess" defaults; they're project-specific.

If `key.json` is present at the repo root, `GOOGLE_APPLICATION_CREDENTIALS`
likely needs to point at it (`./key.json`). Confirm with the user — never
assume.

## Steps

### Real demo

1. Pre-flight (above). If env is incomplete, stop.
2. Run:
   ```bash
   make demo
   ```
   This is `uv run sdg-skill demo --schema examples/schemas/delta_astra.sql --provider vertex`.
3. While running, the user will see ~6 minutes of progress.
4. After exit, locate the run dir:
   ```bash
   ls -1dt runs/*/ | head -1
   ```
5. Report the latest run dir contents:
   ```bash
   ls "$(ls -1dt runs/*/ | head -1)"
   ```
   You should see `manifest.json`, `provenance.json`,
   `validation_report.json`, plus any LLM output artifacts.

### Fake demo (no network)

1. Run:
   ```bash
   make demo-fake
   ```
   This is `uv run sdg-skill demo --schema examples/schemas/delta_astra.sql --dry-run`.
2. Same locate-and-list step as above:
   ```bash
   ls "$(ls -1dt runs/*/ | head -1)"
   ```

## Report back

Print:

```
MODE:        real | fake
EXIT:        0 | <code>
RUN DIR:     runs/<timestamp>/
ARTIFACTS:   manifest.json provenance.json validation_report.json [...]
GATES:       G05=PASS  G06=PASS  G08=PASS   (or whatever the report shows)
DURATION:    <wall-clock from the run output>
```

If `validation_report.json` exists, summarize its gate verdicts. If a gate
is `SKIP`, say so explicitly — that's almost always meaningful (e.g.,
"G08=SKIP — null_policy.per_column not declared in the contract").

## Don't

- **Don't** edit the LLM output before validation runs. The validator runs
  on raw LLM output by hard-rule #3.
- **Don't** set `SDG_SKILL_DISABLE_REDACTION=1` for the demo. That
  kill-switch is dev-only and explicitly forbidden in CI/prod paths.
- **Don't** clean `runs/` between the demo and the report — the report
  reads from the latest run dir.
- **Don't** retry on a non-zero exit without first reading the failure.
  Demo failures are usually informative (auth, quota, contract gap).
