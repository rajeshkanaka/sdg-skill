"""Validation orchestrator — run G01..G10.

The orchestrator is intentionally thin: it sequences the eight pure gate
functions in :mod:`sdg_skill.validator.gates`, the G09 ``skill_well_formed``
check from :mod:`sdg_skill.validator.g09_well_formed`, and the G10
``content_safety`` check from :mod:`sdg_skill.validator.g10_content_safety`.
The result is a :class:`ValidationReport` whose serialisation matches
``specs/schemas/validation-report.schema.json`` exactly so the writer in
E5 (and the CLI verb in :mod:`sdg_skill.cli`) can dump it without any
further reshaping.

Skips are first-class: ``passed`` is True if and only if no gate
returned ``status="fail"``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sdg_skill.parser.types import ParsedSchema
from sdg_skill.validator.g09_well_formed import check as check_well_formed
from sdg_skill.validator.g10_content_safety import gate_content_safety
from sdg_skill.validator.gates import (
    GateResult,
    gate_distributions,
    gate_enum_memberships,
    gate_file_url_domain,
    gate_fk_orphans,
    gate_null_rates,
    gate_row_counts,
    gate_uniques,
    gate_xor_parent_constraint,
)

__all__ = [
    "ValidationReport",
    "report_to_dict",
    "validate_run",
]


@dataclass(frozen=True)
class ValidationReport:
    """Final orchestrator output — one entry per gate G01..G10."""

    run_id: str
    passed: bool
    started_at_utc: str
    finished_at_utc: str
    summary: dict[str, int]
    checks: list[GateResult]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def validate_run(
    *,
    run_dir: Path,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    skills_md: str,
    run_id: str | None = None,
) -> ValidationReport:
    """Run every gate against the per-table CSVs under ``run_dir/data/``.

    Args:
        run_dir: Directory holding ``data/<table>.csv`` per emitted table.
            The ``run_dir.name`` is used as ``run_id`` unless ``run_id``
            is supplied explicitly.
        parsed: Schema rehydrated from ``parsed_schema.json``.
        contract: The authored contract YAML loaded as a dict (the file
            stored at ``run_dir/specs.md`` once compose+contract pivot is
            wired end-to-end).
        skills_md: The composed skills.md text (drives G09).
        run_id: Optional override; when ``None`` the orchestrator uses
            ``run_dir.name``. The CLI verb is responsible for shaping
            this so the final report passes JSON-Schema validation.

    Returns:
        :class:`ValidationReport` with ten checks. ``passed`` is True if
        and only if every applicable gate returned pass or skip.
    """
    started_at = _utc_now_iso()
    csv_dir = run_dir / "data"

    checks: list[GateResult] = []

    # G01..G08 — gates over emitted CSVs.
    for runner in (
        gate_row_counts,
        gate_fk_orphans,
        gate_uniques,
        gate_enum_memberships,
        gate_xor_parent_constraint,
        gate_file_url_domain,
        gate_distributions,
        gate_null_rates,
    ):
        checks.append(runner(parsed=parsed, contract=contract, csv_dir=csv_dir))

    # G09 — skill_well_formed (already implemented).
    checks.append(_g09_check(skills_md))

    # G10 — content_safety. Scans every CSV cell + the rendered skills.md
    # for secrets, injection markers, raw PII (scoped), Luhn-valid PANs,
    # and an extensible NSFW / abuse wordlist. All strings that land in
    # the report have already been pushed through ``redact_str``.
    checks.append(
        gate_content_safety(
            parsed=parsed,
            contract=contract,
            csv_dir=csv_dir,
            skills_md=skills_md,
        )
    )

    summary = _summary(checks)
    finished_at = _utc_now_iso()

    return ValidationReport(
        run_id=run_id if run_id is not None else run_dir.name,
        passed=summary["fail"] == 0,
        started_at_utc=started_at,
        finished_at_utc=finished_at,
        summary=summary,
        checks=checks,
    )


def report_to_dict(report: ValidationReport) -> dict[str, Any]:
    """Serialise to the exact shape ``validation-report.schema.json`` requires."""
    return {
        "run_id": report.run_id,
        "passed": report.passed,
        "started_at_utc": report.started_at_utc,
        "finished_at_utc": report.finished_at_utc,
        "summary": dict(report.summary),
        "checks": [
            {
                "id": c.id,
                "name": c.name,
                "category": c.category,
                "status": c.status,
                "detail": c.detail,
                "metrics": dict(c.metrics),
            }
            for c in report.checks
        ],
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _summary(checks: list[GateResult]) -> dict[str, int]:
    summary = {"pass": 0, "fail": 0, "skip": 0, "total": len(checks)}
    for c in checks:
        if c.status == "pass":
            summary["pass"] += 1
        elif c.status == "fail":
            summary["fail"] += 1
        elif c.status == "skip":
            summary["skip"] += 1
    return summary


def _g09_check(skills_md: str) -> GateResult:
    """Adapt :func:`check_well_formed` to a :class:`GateResult`."""
    res = check_well_formed(skills_md)
    return GateResult(
        id=res.id,
        name=res.name,
        category=res.category,
        status="pass" if res.passed else "fail",
        detail=res.detail,
        metrics=dict(res.metrics),
    )


def _utc_now_iso() -> str:
    """ISO-8601 UTC timestamp with seconds precision and a ``+00:00`` offset.

    The validation-report schema declares ``format: date-time`` which
    accepts either ``Z`` or ``+00:00``; we use the latter so
    ``datetime.fromisoformat`` round-trips on Python 3.10 without any
    extra parsing.
    """
    return datetime.now(UTC).isoformat(timespec="seconds")
