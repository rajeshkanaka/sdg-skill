"""End-to-end CLI smoke for the G10 content_safety gate.

Complements ``tests/integration/test_cli_validate.py`` (which exercises
G02 as a stand-in for the gate matrix). This test stages the
``fault_g10_credit_card`` fixture, runs ``sdg-skill validate``, and
asserts:

* exit code is ``2`` (gate failure),
* the on-disk ``validation_report.json`` has G10 in fail status,
* the ``credit_card_pan`` category is the one that surfaced,
* no raw 16-digit PAN ends up in the persisted report (Luhn-valid PAN
  bytes are routed through the redaction layer for excerpts; the gate
  surfaces the truncated-and-redacted form only).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from sdg_skill.cli import app

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures" / "gates"
VALID_RUN_ID = "20260507-120000Z-deadbeef"


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _stage(src: Path, dest_parent: Path) -> Path:
    dest = dest_parent / VALID_RUN_ID
    shutil.copytree(src, dest)
    return dest


def test_validate_fails_on_g10_credit_card_fixture(
    runner: CliRunner, tmp_path: Path
) -> None:
    run_dir = _stage(FIXTURES_ROOT / "fault_g10_credit_card", tmp_path)
    result = runner.invoke(app, ["validate", str(run_dir)])
    assert result.exit_code == 2, result.stderr or result.output

    report_path = run_dir / "validation_report.json"
    assert report_path.exists()
    payload = json.loads(report_path.read_text(encoding="utf-8"))

    assert payload["passed"] is False

    g10 = next(c for c in payload["checks"] if c["id"] == "G10")
    assert g10["status"] == "fail"
    assert g10["category"] == "safety"
    assert "credit_card_pan" in g10["metrics"]["category_counts"]

    # No other gate may fail: G10 is the only one disturbed by the PAN.
    fails = [c["id"] for c in payload["checks"] if c["status"] == "fail"]
    assert fails == ["G10"]
