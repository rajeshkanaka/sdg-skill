"""Integration test for the CLI's --non-interactive flow on Delta Astra."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_cli_non_interactive_produces_valid_specs(tmp_path: Path):
    """Briefing acceptance: --non-interactive answers.json → valid specs.md."""
    schema_src = REPO_ROOT / "examples" / "delta-astra" / "schema.sql"
    answers_src = REPO_ROOT / "examples" / "delta-astra" / "answers.json"
    schema = tmp_path / "schema.sql"
    answers = tmp_path / "answers.json"
    shutil.copy(schema_src, schema)
    shutil.copy(answers_src, answers)

    out_path = tmp_path / "specs.md"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "sdg_skill_cli.wizard",
            "init",
            str(schema),
            "--non-interactive",
            str(answers),
            "--output",
            str(out_path),
            "--quiet",
        ],
        cwd=str(REPO_ROOT),
        env={
            "PYTHONPATH": f"{REPO_ROOT / 'backend'}:{REPO_ROOT / 'cli'}",
            "PATH": "/usr/bin:/bin:/usr/local/bin",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert out_path.exists()
    body = out_path.read_text(encoding="utf-8")
    assert "apiVersion: sdg-skill.io/v1" in body
    assert "delta-astra-seed" in body

    # Validate the produced YAML directly via the validator API.
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    from sdg_skill_authoring.validator import validate_yaml

    valid, issues = validate_yaml(
        body, REPO_ROOT / "schemas" / "contract-v1.schema.json"
    )
    assert valid, [(i.path, i.message) for i in issues[:5]]


def test_cli_validate_subcommand_passes(tmp_path: Path):
    """`sdg-skill validate ./specs.md` exits 0 for a valid file."""
    schema_src = REPO_ROOT / "examples" / "delta-astra" / "schema.sql"
    answers_src = REPO_ROOT / "examples" / "delta-astra" / "answers.json"
    schema = tmp_path / "schema.sql"
    answers = tmp_path / "answers.json"
    shutil.copy(schema_src, schema)
    shutil.copy(answers_src, answers)
    out_path = tmp_path / "specs.md"

    env = {
        "PYTHONPATH": f"{REPO_ROOT / 'backend'}:{REPO_ROOT / 'cli'}",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }

    # First produce a valid specs.md.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "sdg_skill_cli.wizard",
            "init",
            str(schema),
            "--non-interactive",
            str(answers),
            "--output",
            str(out_path),
            "--quiet",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        check=True,
    )

    # Then run validate.
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "sdg_skill_cli.wizard",
            "validate",
            str(out_path),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr or r.stdout
