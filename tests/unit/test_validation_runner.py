"""Round-trip + JSON-Schema conformance for :func:`validate_run`.

The orchestrator must emit a report whose dict form passes the
``validation-report.schema.json`` (E1) validator. This test is the
contract between E3 and E5 (the writer that lands later).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from sdg_skill.parser.serialize import from_dict as parsed_from_dict
from sdg_skill.validator.runner import report_to_dict, validate_run

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "validation-report.schema.json"
POSITIVE_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "gates" / "positive"


@pytest.fixture(scope="module")
def report_dict() -> dict:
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
    return report_to_dict(report)


def test_report_validates_against_e1_schema(report_dict: dict) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(report_dict)


def test_summary_totals_balance(report_dict: dict) -> None:
    summary = report_dict["summary"]
    assert summary["pass"] + summary["fail"] + summary["skip"] == summary["total"]
    assert summary["total"] == 10


def test_timestamps_round_trip(report_dict: dict) -> None:
    started = datetime.fromisoformat(report_dict["started_at_utc"])
    finished = datetime.fromisoformat(report_dict["finished_at_utc"])
    assert started <= finished


def test_passed_flag_matches_summary(report_dict: dict) -> None:
    assert report_dict["passed"] == (report_dict["summary"]["fail"] == 0)


def test_every_gate_id_is_present(report_dict: dict) -> None:
    ids = [c["id"] for c in report_dict["checks"]]
    assert ids == [f"G{n:02d}" for n in range(1, 11)]


def test_g10_passes_on_positive_fixture(report_dict: dict) -> None:
    g10 = next(c for c in report_dict["checks"] if c["id"] == "G10")
    assert g10["status"] == "pass"
    assert g10["category"] == "safety"
    assert g10["name"] == "content_safety"
    assert g10["metrics"]["category_counts"] == {}
    assert g10["metrics"]["truncated"] is False
