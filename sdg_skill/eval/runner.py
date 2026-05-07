"""Eval runner — drives the demo flow across the schema fleet.

For each schema in the requested fleet, the runner:

1. Mints a run-id and creates ``<workspace>/runs/<run_id>/``.
2. Runs compose -> generate -> validate via :mod:`sdg_skill.eval._pipeline`.
3. Computes the per-row metrics (gate pass rate, FK orphans, latency
   percentiles, cost).
4. Appends one JSON line to ``<workspace>/evals/history.jsonl``.

After every schema is processed the runner regenerates
``<workspace>/docs/eval-report.md`` from the *cumulative* history. The
markdown report is therefore always a function of the JSONL file; there
is no incremental append. The append-only invariant lives on the JSONL
side.

Phase 0 ships only the ``vertex`` provider. ``anthropic``, ``openai``,
and ``ollama`` are reserved Phase-1 names and raise
:class:`UnknownProviderError`. The same exception covers genuinely
unknown names so an operator never silently picks up a typo.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from sdg_skill.eval._pipeline import PipelineOutcome, run_pipeline
from sdg_skill.generator.llm_clients import LLMClient
from sdg_skill.io.run_id import generate as generate_run_id

__all__ = [
    "EvalResult",
    "EvalRow",
    "UnknownProviderError",
    "append_row_from_outcome",
    "render_report",
    "run_eval",
]


# Phase 0 supports only the live Vertex provider. Other names are
# rejected up front; tests inject offline clients via ``client_factory``.
_SUPPORTED_PROVIDERS_PHASE_0: tuple[str, ...] = ("vertex",)
_RESERVED_PROVIDERS_PHASE_1: tuple[str, ...] = ("anthropic", "openai", "ollama")
_KNOWN_SCHEMAS: tuple[str, ...] = ("toy_2tables", "library", "delta_astra")
_REPORT_ROW_LIMIT = 50

_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "specs"
    / "schemas"
    / "eval-report.schema.json"
)


class UnknownProviderError(ValueError):
    """The requested provider is not wired in Phase 0."""


@dataclass(frozen=True)
class EvalRow:
    """One row of the eval history (and one record in history.jsonl)."""

    run_id: str
    schema: str
    provider: str
    model: str
    model_version: str
    started_at_utc: str
    finished_at_utc: str
    metrics: dict[str, object]
    validation_summary: dict[str, int]


@dataclass(frozen=True)
class EvalResult:
    """Aggregate outcome of one :func:`run_eval` invocation."""

    rows: list[EvalRow]
    history_path: Path
    report_md_path: Path


def run_eval(
    *,
    provider: str,
    schemas: Iterable[str] = _KNOWN_SCHEMAS,
    workspace: Path,
    client_factory: Callable[[], LLMClient] | None = None,
    rows_per_table: int | None = None,
) -> EvalResult:
    """Run the pipeline against one provider and a fleet of schemas.

    Args:
        provider: Provider name. Phase 0 accepts only ``"vertex"``.
        schemas: Iterable of schema names. Each must be one of the keys
            under ``examples/schemas/<name>.sql``.
        workspace: Repo root. The runner reads schemas from
            ``<workspace>/examples/schemas/`` and writes artefacts under
            ``<workspace>/{evals,docs,runs}/``.
        client_factory: Zero-arg factory the runner calls to obtain the
            :class:`LLMClient`. Tests pass a replay-style factory; when
            omitted the runner constructs a live ``VertexClient``. The
            factory is invoked once per schema so each pipeline call gets
            a fresh client.
        rows_per_table: Optional override; ``None`` keeps whatever
            volume the composer selected from the schema's spec.

    Returns:
        :class:`EvalResult` with one :class:`EvalRow` per schema, the
        path of the history file, and the path of the regenerated
        markdown report.

    Raises:
        UnknownProviderError: ``provider`` is not in the Phase-0
            allow-list.
    """
    provider_normalised = provider.strip().lower()
    if provider_normalised not in _SUPPORTED_PROVIDERS_PHASE_0:
        raise UnknownProviderError(
            f"--provider {provider!r} is not supported. "
            "Phase 0 supports only 'vertex'; "
            "anthropic, openai, ollama land in Phase 1."
        )

    workspace = workspace.resolve()
    schema_dir = workspace / "examples" / "schemas"
    evals_dir = workspace / "evals"
    docs_dir = workspace / "docs"
    runs_dir = workspace / "runs"
    evals_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    runs_dir.mkdir(parents=True, exist_ok=True)

    history_path = evals_dir / "history.jsonl"
    report_md_path = docs_dir / "eval-report.md"

    schemas_list = list(schemas)
    rows: list[EvalRow] = []
    for schema_name in schemas_list:
        if schema_name not in _KNOWN_SCHEMAS:
            raise UnknownProviderError(
                f"schema {schema_name!r} is not in the schema fleet "
                f"(known: {list(_KNOWN_SCHEMAS)})"
            )
        schema_path = schema_dir / f"{schema_name}.sql"
        if not schema_path.is_file():
            raise FileNotFoundError(f"schema file not found: {schema_path}")

        client = _build_client(client_factory)
        run_id = generate_run_id()
        run_dir = runs_dir / run_id
        outcome = run_pipeline(
            schema_path=schema_path,
            client=client,
            run_dir=run_dir,
            run_id=run_id,
            rows_per_table=rows_per_table,
        )
        row = _row_from_outcome(schema_name, provider_normalised, outcome)
        rows.append(row)

        # Append-only write: opens with mode="a" so a partial fleet does
        # not lose earlier rows. Schema-validate before writing so a
        # malformed line never reaches disk.
        _append_history_row(history_path, row)

    _write_markdown_report(report_md_path, history_path)

    return EvalResult(
        rows=rows,
        history_path=history_path,
        report_md_path=report_md_path,
    )


# ---------------------------------------------------------------------------
# Client construction
# ---------------------------------------------------------------------------


def _build_client(client_factory: Callable[[], LLMClient] | None) -> LLMClient:
    """Build an :class:`LLMClient` instance for one schema.

    When ``client_factory`` is provided the runner trusts the caller and
    never imports the live Vertex client. This keeps offline tests truly
    offline. When the factory is absent the runner imports the Vertex
    client lazily so callers that never need it are not forced to set
    the four ``GOOGLE_*`` env vars.
    """
    if client_factory is not None:
        return client_factory()
    from sdg_skill.generator.llm_clients.vertex import VertexClient

    return VertexClient()


# ---------------------------------------------------------------------------
# Metric extraction
# ---------------------------------------------------------------------------


def append_row_from_outcome(
    *,
    schema: str,
    provider: str,
    workspace: Path,
    outcome: PipelineOutcome,
) -> Path:
    """Append one eval row from a completed pipeline outcome.

    Computes the nine PLAN-section-9 metrics from the outcome, schema-
    validates, append-emits one JSON line to
    ``<workspace>/evals/history.jsonl``, and regenerates
    ``<workspace>/docs/eval-report.md`` from the cumulative history. The
    return value is the history file path.

    The schema name must be one of the eval fleet keys
    (``toy_2tables``, ``library``, ``delta_astra``); any other value
    raises :class:`UnknownProviderError`. Same for the provider name —
    Phase 0 accepts ``vertex`` only.

    Demo runs that target a schema outside the fleet should not call
    this helper; the eval contract pins the row's ``schema`` enum.
    """
    if schema not in _KNOWN_SCHEMAS:
        raise UnknownProviderError(
            f"schema {schema!r} is not in the eval fleet "
            f"(known: {list(_KNOWN_SCHEMAS)})"
        )
    if provider.strip().lower() not in _SUPPORTED_PROVIDERS_PHASE_0:
        raise UnknownProviderError(
            f"--provider {provider!r} is not supported. "
            "Phase 0 supports only 'vertex'; "
            "anthropic, openai, ollama land in Phase 1."
        )

    row = _row_from_outcome(schema, provider.strip().lower(), outcome)
    workspace = workspace.resolve()
    history_path = workspace / "evals" / "history.jsonl"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    _append_history_row(history_path, row)
    report_md_path = workspace / "docs" / "eval-report.md"
    report_md_path.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_report(report_md_path, history_path)
    return history_path


def _row_from_outcome(schema: str, provider: str, outcome: PipelineOutcome) -> EvalRow:
    """Translate a pipeline outcome into a schema-validated EvalRow."""
    payload = outcome.validation_report_dict
    summary = payload["summary"]
    checks_by_id: dict[str, dict[str, Any]] = {c["id"]: c for c in payload["checks"]}

    gate_pass_rate = _gate_pass_rate(summary)
    skill_coverage = _skill_coverage(outcome)
    fk_orphan_count = _fk_orphan_count(checks_by_id)
    unique_violations = _unique_violations(checks_by_id)
    check_violations = _check_violations(checks_by_id)
    content_safety_flags = _content_safety_flags(checks_by_id)
    p50, p95 = _latency_percentiles(outcome)
    usd_cost_str = _usd_cost_string(outcome)

    metrics: dict[str, object] = {
        "gate_pass_rate": gate_pass_rate,
        "skill_coverage": skill_coverage,
        "fk_orphan_count": fk_orphan_count,
        "unique_violations": unique_violations,
        "check_violations": check_violations,
        "content_safety_flags": content_safety_flags,
        "latency_ms_p50": p50,
        "latency_ms_p95": p95,
        "usd_cost": usd_cost_str,
    }

    return EvalRow(
        run_id=outcome.run_id,
        schema=schema,
        provider=provider,
        model=_model_from_outcome(outcome),
        model_version=_model_version_from_outcome(outcome),
        started_at_utc=outcome.started_at_utc,
        finished_at_utc=outcome.finished_at_utc,
        metrics=metrics,
        validation_summary={
            "pass": int(summary.get("pass", 0)),
            "fail": int(summary.get("fail", 0)),
            "skip": int(summary.get("skip", 0)),
            "total": int(summary.get("total", 0)),
        },
    )


def _gate_pass_rate(summary: dict[str, Any]) -> float:
    """``summary.pass / (summary.total - summary.skip)``; 1.0 when nothing applied."""
    total = int(summary.get("total", 0))
    skip = int(summary.get("skip", 0))
    passed = int(summary.get("pass", 0))
    denom = total - skip
    if denom <= 0:
        return 1.0
    return max(0.0, min(1.0, passed / denom))


def _skill_coverage(outcome: PipelineOutcome) -> float:
    """Fraction of tables that emitted at least one row."""
    rows_emitted = outcome.rows_emitted
    if not rows_emitted:
        return 0.0
    populated = sum(1 for n in rows_emitted.values() if n > 0)
    return populated / len(rows_emitted)


def _fk_orphan_count(checks: dict[str, dict[str, Any]]) -> int:
    """Read G02's ``orphans`` metric; fall back to 1 on fail else 0."""
    g02 = checks.get("G02")
    if g02 is None:
        return 0
    metrics = g02.get("metrics") or {}
    if "orphans" in metrics:
        try:
            return max(0, int(metrics["orphans"]))
        except (TypeError, ValueError):
            pass
    if "orphan_count" in metrics:
        try:
            return max(0, int(metrics["orphan_count"]))
        except (TypeError, ValueError):
            pass
    return 1 if g02.get("status") == "fail" else 0


def _unique_violations(checks: dict[str, dict[str, Any]]) -> int:
    """G03 has no count; default to 1 on fail else 0."""
    g03 = checks.get("G03")
    if g03 is None:
        return 0
    metrics = g03.get("metrics") or {}
    if "duplicate_count" in metrics:
        try:
            return max(0, int(metrics["duplicate_count"]))
        except (TypeError, ValueError):
            pass
    return 1 if g03.get("status") == "fail" else 0


def _check_violations(checks: dict[str, dict[str, Any]]) -> int:
    """Sum CHECK-style violations across G04, G07, G08.

    G04 (enum_memberships) exposes a ``violations`` count when a row is
    found out of bounds; the count is added when present. G07 and G08
    have no first-class count, so a fail status contributes 1 each.
    """
    total = 0
    for gate_id in ("G04", "G07", "G08"):
        gate = checks.get(gate_id)
        if gate is None:
            continue
        metrics = gate.get("metrics") or {}
        if gate_id == "G04" and "violations" in metrics:
            try:
                total += max(0, int(metrics["violations"]))
                continue
            except (TypeError, ValueError):
                pass
        if gate.get("status") == "fail":
            total += 1
    return total


def _content_safety_flags(checks: dict[str, dict[str, Any]]) -> int:
    """Sum every value under G10's ``category_counts`` metric."""
    g10 = checks.get("G10")
    if g10 is None:
        return 0
    metrics = g10.get("metrics") or {}
    counts = metrics.get("category_counts")
    if not isinstance(counts, dict):
        return 0
    total = 0
    for value in counts.values():
        try:
            total += max(0, int(value))
        except (TypeError, ValueError):
            continue
    return total


def _latency_percentiles(outcome: PipelineOutcome) -> tuple[float, float]:
    """Return (p50, p95) over the per-emission ``latency_ms`` values.

    Uses linear interpolation (R-7 / NumPy default) so a single sample
    yields ``(value, value)`` rather than zero, and identical inputs
    return identical percentiles.
    """
    samples = sorted(int(e.latency_ms) for e in outcome.generation.emissions)
    if not samples:
        return 0.0, 0.0
    return _percentile(samples, 50.0), _percentile(samples, 95.0)


def _percentile(sorted_samples: list[int], pct: float) -> float:
    """Linear-interpolation percentile (R-7) on a pre-sorted sequence."""
    if not sorted_samples:
        return 0.0
    if len(sorted_samples) == 1:
        return float(sorted_samples[0])
    rank = (pct / 100.0) * (len(sorted_samples) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(sorted_samples) - 1)
    frac = rank - lo
    return float(sorted_samples[lo]) * (1.0 - frac) + float(sorted_samples[hi]) * frac


def _usd_cost_string(outcome: PipelineOutcome) -> str:
    """Return the USD cost as a string for the row.

    The pipeline's ``llm_block`` carries the cost when pricing is known.
    When the model has no pricing entry (the offline replay path is the
    common case) the runner emits ``"0.000000"`` so the row still
    validates against the schema, which requires a non-empty string.
    """
    block = outcome.llm_block
    if block is None:
        return "0.000000"
    cost = block.get("usd_cost")
    if isinstance(cost, str) and cost:
        return cost
    return "0.000000"


def _model_from_outcome(outcome: PipelineOutcome) -> str:
    block = outcome.llm_block
    if block is not None:
        model = block.get("model")
        if isinstance(model, str) and model:
            return model
    emissions = outcome.generation.emissions
    if emissions:
        return emissions[0].model
    return "unknown"


def _model_version_from_outcome(outcome: PipelineOutcome) -> str:
    block = outcome.llm_block
    if block is not None:
        version = block.get("model_version")
        if isinstance(version, str) and version:
            return version
    emissions = outcome.generation.emissions
    if emissions:
        return emissions[0].model_version
    return "unknown"


# ---------------------------------------------------------------------------
# History I/O
# ---------------------------------------------------------------------------


def _row_to_dict(row: EvalRow) -> dict[str, Any]:
    """Render an :class:`EvalRow` into a JSON-serialisable dict."""
    return {
        "run_id": row.run_id,
        "schema": row.schema,
        "provider": row.provider,
        "model": row.model,
        "model_version": row.model_version,
        "started_at_utc": row.started_at_utc,
        "finished_at_utc": row.finished_at_utc,
        "metrics": dict(row.metrics),
        "validation_summary": dict(row.validation_summary),
    }


def _append_history_row(history_path: Path, row: EvalRow) -> None:
    """Schema-validate and append one JSON line to ``history.jsonl``.

    The file is opened in text-append mode. The encoded line ends with a
    single ``\\n`` so the file remains a strict JSON Lines document.
    """
    payload = _row_to_dict(row)
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(payload)

    line = json.dumps(payload, sort_keys=True)
    with history_path.open("a", encoding="utf-8") as fh:
        fh.write(line)
        fh.write("\n")


def _read_history(history_path: Path) -> list[dict[str, Any]]:
    """Read every line of ``history.jsonl`` as a list of dicts.

    Empty or whitespace-only lines are skipped so a manually-edited file
    still loads. Malformed lines raise ``json.JSONDecodeError`` to
    surface file corruption immediately.
    """
    if not history_path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for raw in history_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        out.append(json.loads(raw))
    return out


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------


def _write_markdown_report(report_md_path: Path, history_path: Path) -> None:
    """Regenerate ``docs/eval-report.md`` from the cumulative history."""
    rows = _read_history(history_path)
    text = render_report(rows)
    report_md_path.write_text(text, encoding="utf-8")


def render_report(rows: list[dict[str, Any]]) -> str:
    """Render the markdown report from a list of history records.

    Sort: descending ``started_at_utc`` overall. A single sort by
    timestamp puts the freshest record at the top of every
    ``(schema, provider)`` group as well, which matches the spec's
    "newest first" requirement.
    """
    sorted_rows = sorted(
        rows,
        key=lambda r: (
            r.get("started_at_utc", ""),
            r.get("schema", ""),
            r.get("provider", ""),
        ),
        reverse=True,
    )

    truncated = len(sorted_rows) > _REPORT_ROW_LIMIT
    visible = sorted_rows[:_REPORT_ROW_LIMIT]

    lines: list[str] = [
        "# sdg-skill eval report",
        "",
        "> Regenerated on every `python -m sdg_skill.eval.runner` invocation.",
        "",
        (
            "| started_at_utc | provider | schema | model | "
            "gate_pass_rate | skill_coverage | usd_cost | "
            "latency_p50 | latency_p95 |"
        ),
        (
            "|----------------|----------|--------|-------|"
            "----------------|----------------|----------|"
            "-------------|-------------|"
        ),
    ]
    for record in visible:
        metrics = record.get("metrics", {})
        lines.append(
            "| {ts} | {prov} | {schema} | {model} | "
            "{rate} | {cov} | ${cost} | {p50} | {p95} |".format(
                ts=record.get("started_at_utc", ""),
                prov=record.get("provider", ""),
                schema=record.get("schema", ""),
                model=record.get("model", ""),
                rate=_format_rate(metrics.get("gate_pass_rate")),
                cov=_format_rate(metrics.get("skill_coverage")),
                cost=_format_cost(metrics.get("usd_cost")),
                p50=_format_latency(metrics.get("latency_ms_p50")),
                p95=_format_latency(metrics.get("latency_ms_p95")),
            )
        )

    if truncated:
        lines.append("")
        lines.append("Older rows omitted; see `evals/history.jsonl`.")

    lines.append("")  # trailing newline
    return "\n".join(lines)


def _format_rate(value: object) -> str:
    """Render a 0..1 rate to three decimal places."""
    try:
        return f"{float(value):.3f}"  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "n/a"


def _format_cost(value: object) -> str:
    """Render a Decimal-as-string cost. The table prefixes ``$`` itself."""
    if isinstance(value, str) and value:
        return value
    return "0.000000"


def _format_latency(value: object) -> str:
    """Render a latency value as ``<int>ms``."""
    try:
        return f"{int(round(float(value)))}ms"  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "n/a"


# ---------------------------------------------------------------------------
# CLI hook (python -m sdg_skill.eval.runner)
# ---------------------------------------------------------------------------


def _build_argument_parser() -> argparse.ArgumentParser:
    """Construct the argument parser for ``python -m sdg_skill.eval.runner``.

    The help strings stay neutral by design: no role-addressing tokens,
    no first- or second-person pronouns. The CLI accepts only Phase-0
    real-LLM provider names.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Run the sdg-skill pipeline against one provider and the "
            "default schema fleet. Writes evals/history.jsonl and "
            "docs/eval-report.md."
        ),
    )
    parser.add_argument(
        "--provider",
        default="vertex",
        help="LLM provider. Phase 0 supports only 'vertex'.",
    )
    parser.add_argument(
        "--schemas",
        nargs="+",
        default=list(_KNOWN_SCHEMAS),
        help="Schema names to run against. Defaults to the full fleet.",
    )
    parser.add_argument(
        "--workspace",
        default=str(Path.cwd()),
        help="Repo root used for examples/, evals/, docs/, and runs/.",
    )
    parser.add_argument(
        "--rows-per-table",
        type=int,
        default=None,
        help="Optional override for per-table row volume.",
    )
    return parser


def _main(argv: list[str] | None = None) -> int:
    """Entry point used by ``python -m sdg_skill.eval.runner``."""
    parser = _build_argument_parser()
    ns = parser.parse_args(argv)
    try:
        result = run_eval(
            provider=ns.provider,
            schemas=ns.schemas,
            workspace=Path(ns.workspace),
            rows_per_table=ns.rows_per_table,
        )
    except UnknownProviderError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 64

    for row in result.rows:
        gate_rate_value = row.metrics.get("gate_pass_rate", 0.0)
        gate_rate = (
            float(gate_rate_value) if isinstance(gate_rate_value, (int, float)) else 0.0
        )
        cost = row.metrics.get("usd_cost", "0.000000")
        sys.stdout.write(f"{row.schema}\t{row.provider}\t{gate_rate:.3f}\t{cost}\n")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
