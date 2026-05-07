"""End-to-end smoke for ``sdg-skill validate``.

Drives the CLI verb against the gate-test fixtures so the real entry
point is exercised, not just the orchestrator. The fixtures live under
``tests/fixtures/gates/``; we copy them into a tmp path whose name is a
valid run id (the schema pins ``run_id`` to a strict pattern).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from sdg_skill.cli import app

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures" / "gates"
SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "validation-report.schema.json"

VALID_RUN_ID = "20260507-120000Z-deadbeef"


def _stage_fixture(src: Path, dest_parent: Path) -> Path:
    dest = dest_parent / VALID_RUN_ID
    shutil.copytree(src, dest)
    return dest


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def test_validate_passes_on_positive_fixture(runner: CliRunner, tmp_path: Path) -> None:
    run_dir = _stage_fixture(FIXTURES_ROOT / "positive", tmp_path)
    result = runner.invoke(app, ["validate", str(run_dir)])
    assert result.exit_code == 0, result.stderr or result.output
    report_path = run_dir / "validation_report.json"
    assert report_path.exists()
    payload = json.loads(report_path.read_text(encoding="utf-8"))

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(payload)

    assert payload["passed"] is True
    assert payload["summary"]["fail"] == 0
    assert payload["summary"]["total"] == 10


def test_validate_fails_on_known_broken_fixture(
    runner: CliRunner, tmp_path: Path
) -> None:
    run_dir = _stage_fixture(FIXTURES_ROOT / "fault_g02", tmp_path)
    result = runner.invoke(app, ["validate", str(run_dir)])
    assert result.exit_code == 2, result.stderr or result.output
    payload = json.loads(
        (run_dir / "validation_report.json").read_text(encoding="utf-8")
    )
    assert payload["passed"] is False
    fails = [c for c in payload["checks"] if c["status"] == "fail"]
    assert [c["id"] for c in fails] == ["G02"]


def test_validate_complains_about_missing_artefacts(
    runner: CliRunner, tmp_path: Path
) -> None:
    empty = tmp_path / VALID_RUN_ID
    empty.mkdir()
    result = runner.invoke(app, ["validate", str(empty)])
    assert result.exit_code == 2
    combined = (result.stderr or "") + (result.output or "")
    assert "parsed_schema.json" in combined
    assert "specs.md" in combined
    assert "skills.md" in combined


def test_validate_rejects_bad_run_dir_name(runner: CliRunner, tmp_path: Path) -> None:
    run_dir = tmp_path / "not-a-run-id"
    shutil.copytree(FIXTURES_ROOT / "positive", run_dir)
    result = runner.invoke(app, ["validate", str(run_dir)])
    assert result.exit_code == 2
    combined = (result.stderr or "") + (result.output or "")
    assert "valid run id" in combined
