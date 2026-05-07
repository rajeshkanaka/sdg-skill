"""Per-run ``validation_report.json`` writer.

The validation report answers *whether the data was correct*. It is the
third member of the run-artefact trio (manifest + provenance + this).

The shape is fixed by ``specs/schemas/validation-report.schema.json``.
The dict is round-trip validated against that schema before any byte is
written; failures raise :class:`ValidationReportSchemaError` and abort
the write so partial files cannot land.

The orchestrator in :mod:`sdg_skill.validator.runner` already exposes
:class:`ValidationReport` and :func:`report_to_dict`; this module is the
one place that turns those into a persisted file. ``generate`` (E5) and
``validate`` (E3) both call through it so they cannot drift apart.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from sdg_skill.validator.runner import (
    ValidationReport,
    report_to_dict,
)

__all__ = [
    "ValidationReportSchemaError",
    "build_validation_report",
    "write_validation_report",
]


_REPORT_FILENAME = "validation_report.json"
_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "specs"
    / "schemas"
    / "validation-report.schema.json"
)


class ValidationReportSchemaError(ValueError):
    """The assembled validation_report dict failed schema validation."""


def _load_schema() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema


def build_validation_report(report: ValidationReport) -> dict[str, Any]:
    """Convert the orchestrator's report into the persisted-schema dict.

    The function delegates the field-for-field shape to
    :func:`sdg_skill.validator.runner.report_to_dict`, then validates the
    output against the E1 schema. A schema mismatch is the only reason
    this function can fail.

    Raises:
        ValidationReportSchemaError: The dict failed schema validation.
    """
    payload = report_to_dict(report)

    validator = Draft202012Validator(_load_schema())
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        joined = "; ".join(f"{list(e.path)}: {e.message}" for e in errors)
        raise ValidationReportSchemaError(
            f"validation_report failed schema validation: {joined}"
        )
    return payload


def write_validation_report(report_dict: dict[str, Any], run_dir: Path) -> Path:
    """Atomically write ``validation_report.json`` into ``run_dir``.

    The dict must already have passed schema validation (callers should
    obtain it from :func:`build_validation_report`). Returns the resolved
    final path.
    """
    target = run_dir / _REPORT_FILENAME
    tmp = target.with_suffix(".json.tmp")
    blob = json.dumps(report_dict, indent=2, sort_keys=True)
    fh = tmp.open("w", encoding="utf-8")
    try:
        fh.write(blob)
        fh.flush()
        os.fsync(fh.fileno())
    finally:
        fh.close()
    os.replace(tmp, target)
    return target
