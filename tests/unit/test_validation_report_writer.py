"""Unit tests for ``sdg_skill.io.validation_report`` (E5).

The writer is a thin shim over the orchestrator's :func:`report_to_dict`
plus a schema validation step. Two things are exercised here:

1. The dict produced from a real ``validate_run()`` call against the
   E3 positive fixture validates against the canonical E1 schema.
2. The writer persists atomically and the on-disk JSON matches the
   in-memory dict byte-for-byte (modulo formatting).
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import yaml

from sdg_skill.io.validation_report import (
    build_validation_report,
    write_validation_report,
)
from sdg_skill.parser.serialize import from_dict as parsed_from_dict
from sdg_skill.validator.runner import validate_run

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "validation-report.schema.json"
POSITIVE_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "gates" / "positive"


def test_round_trip_through_writer_validates(tmp_path: Path) -> None:
    parsed = parsed_from_dict(
        json.loads(
            (POSITIVE_FIXTURE / "parsed_schema.json").read_text(encoding="utf-8")
        )
    )
    contract = yaml.safe_load(
        (POSITIVE_FIXTURE / "specs.md").read_text(encoding="utf-8")
    )
    skills_md = (POSITIVE_FIXTURE / "skills.md").read_text(encoding="utf-8")
    report = validate_run(
        run_dir=POSITIVE_FIXTURE,
        parsed=parsed,
        contract=contract,
        skills_md=skills_md,
        run_id="20260507-120000Z-deadbeef",
    )

    payload = build_validation_report(report)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.validate(payload, schema)

    target = write_validation_report(payload, tmp_path)
    assert target == tmp_path / "validation_report.json"

    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk == payload
