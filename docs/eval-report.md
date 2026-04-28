# sdg-skill — Evaluation Report

> One row per `(run-id, schema, provider)` triple. Latest at top. Row data
> is also persisted to `evals/history.jsonl` (machine-readable).
>
> A run is **green** iff `gate_pass_rate == 1.0` AND `content_safety_flags == 0`.

| run-id | schema | provider | model | gate_pass_rate | skill_coverage | fk_orphans | unique_viol. | check_viol. | content_safety | latency_ms_p50 | usd_cost | green? |
|--------|--------|----------|-------|----------------|----------------|------------|--------------|-------------|----------------|----------------|----------|--------|
| _none yet — first run will be appended by `sdg-skill demo`_ | | | | | | | | | | | | |

## Phase-0 targets (Vertex Gemini Flash 2.5)

| Schema       | Tables | gate_pass_rate target | latency target | cost target |
|--------------|--------|------------------------|----------------|-------------|
| toy_2tables  | 2      | 1.0                    | < 5s           | < $0.001    |
| library      | ~5     | 1.0                    | < 30s          | < $0.01     |
| delta_astra  | ~30    | 1.0                    | < 90s          | < $0.10     |

## How to read this report

- **gate_pass_rate** — fraction of applicable gates passing (G01–G10).
  Target: `1.0`. Anything else means a gate failed; see `validation_report.json`.
- **skill_coverage** — fraction of parsed tables for which the LLM emitted
  at least one row. Target: `1.0`. < 1.0 means the LLM dropped a table.
- **content_safety** — count of G10 hits (PII / real keys / NSFW / injection
  payloads). Target: `0`.
- **usd_cost** — approximate, computed from provider `usage_metadata` and
  pricing constants in `sdg_skill/generator/pricing.py`. Authoritative
  cost is the provider invoice.

## Regression detection

`evals/history.jsonl` is committed; CI compares the latest run's
`gate_pass_rate` to the trailing-N median and fails the build on regression.
