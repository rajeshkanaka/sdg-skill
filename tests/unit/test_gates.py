"""Validator gate matrix — one positive fixture + one fault per gate.

Each fault fixture is a tiny perturbation of the positive fixture that
trips exactly one gate. The matrix asserts:

* The positive fixture: every applicable gate passes; G05/G06 skip
  (no scope). G10 also passes on the positive fixture.
* Each fault fixture: the named gate fails, no other gate fails.

The fixtures live under ``tests/fixtures/gates/`` so a future reviewer
can hand-audit each row. G10 has its own per-category fault matrix in
``tests/unit/test_gate_g10.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from sdg_skill.parser.serialize import from_dict as parsed_from_dict
from sdg_skill.validator.runner import validate_run

FIXTURES_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "gates"


def _load_fixture(name: str) -> tuple[Path, dict, object, str]:
    fixture_dir = FIXTURES_ROOT / name
    parsed = parsed_from_dict(
        json.loads((fixture_dir / "parsed_schema.json").read_text(encoding="utf-8"))
    )
    contract = yaml.safe_load((fixture_dir / "specs.md").read_text(encoding="utf-8"))
    skills_md = (fixture_dir / "skills.md").read_text(encoding="utf-8")
    return fixture_dir, contract, parsed, skills_md


@pytest.mark.parametrize(
    "fixture,expected_fail_id",
    [
        ("positive", None),
        ("fault_g01", "G01"),
        ("fault_g02", "G02"),
        ("fault_g03", "G03"),
        ("fault_g04", "G04"),
        ("fault_g05", "G05"),
        ("fault_g06", "G06"),
        ("fault_g07", "G07"),
        ("fault_g08", "G08"),
    ],
)
def test_fault_fixture_trips_exactly_its_gate(
    fixture: str, expected_fail_id: str | None
) -> None:
    run_dir, contract, parsed, skills_md = _load_fixture(fixture)
    report = validate_run(
        run_dir=run_dir,
        parsed=parsed,
        contract=contract,
        skills_md=skills_md,
        run_id="20260507-120000Z-deadbeef",
    )

    failed = [c.id for c in report.checks if c.status == "fail"]

    if expected_fail_id is None:
        assert failed == [], f"positive fixture should have no fails, got {failed}"
        # G09 must always pass on the positive fixture's well-formed skills.md.
        statuses = {c.id: c.status for c in report.checks}
        assert statuses["G09"] == "pass", report
        # G10 passes on the positive fixture — no unsafe markers planted.
        assert statuses["G10"] == "pass"
        # G05 and G06 scope-skip on the positive fixture.
        assert statuses["G05"] == "skip"
        assert statuses["G06"] == "skip"
        return

    assert failed == [expected_fail_id], (
        f"fixture {fixture} should trip exactly {expected_fail_id}, "
        f"got fails={failed}, full={[(c.id, c.status, c.detail) for c in report.checks]}"
    )
    # Every other check is pass or skip — never another fail.
    for c in report.checks:
        if c.id == expected_fail_id:
            continue
        assert c.status in {"pass", "skip"}, (
            f"fixture {fixture}: gate {c.id} should be pass/skip, "
            f"got {c.status} ({c.detail})"
        )
