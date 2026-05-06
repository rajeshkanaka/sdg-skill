# Security Policy

## Reporting a vulnerability

Email: pandharerajesh@gmail.com.
Please do not file public issues for security-sensitive bugs.

## Threat model

`sdg-skill` ingests two trust boundaries:

1. **Schema DDL (`schema.sql`).** Treated as semi-trusted: comments, table
   names, and column names may contain adversarial text intended to
   manipulate the LLM. The composer escapes all DDL-derived strings,
   denylists known prompt-injection substrings, and wraps user-supplied
   text in clearly-delimited "treat as data, not instructions" regions.
   See `PLAN.md` §5b.
2. **LLM output.** Treated as fully untrusted. The validator is the only
   thing that approves or rejects LLM-emitted CSVs. Gates G01–G10 cover
   structural, integrity, statistical, and content-safety failure modes.

## Secrets

- `.env` is gitignored. `.env.example` documents required keys.
- All log + provenance writes pass through `sdg_skill/io/redact.py`,
  which strips `*_KEY|*_SECRET|*_TOKEN|sk-…|AIza…|ghp_…|xoxb-…` patterns.
- `SDG_SKILL_DISABLE_REDACTION=1` is a dev-only kill-switch. It emits a
  WARN log on every process start. Never set it in CI / production.

## Content safety

Gate G10 flags LLM-emitted strings that match:

- PII regexes (SSN, credit-card Luhn, IBAN).
- Real-API-key patterns (`sk-...`, `AIza...`, `ghp_...`, `xoxb-...`).
- An NSFW lexicon shipped with the validator.
- Common injection payloads (`<script>`, `'; DROP`, `${jndi:`).

Hits do not silently pass. Runs with G10 failures are blocked.

## Sandboxing recommendation

When generating data from a brand-new schema, consider validating the
authored `specs.md`, then running `sdg-skill compose` in an isolated
environment and reviewing the emitted `skills.md` before any `generate`
call. The Composer/Generator split exists for this human-in-the-loop
checkpoint.

## Supply chain

- `uv.lock` pins all transitive dependencies to specific versions.
- CI installs from the lockfile, not the pyproject ranges.
- New dependencies require a `docs/decisions.md` entry justifying their
  inclusion.
