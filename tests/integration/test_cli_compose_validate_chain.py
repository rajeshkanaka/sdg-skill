"""End-to-end chain test: ``compose --spec`` → ``validate``.

This is the regression that proves the wiring chain produced a real
behavioural change, not just a structural one. Before the fix at
``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``, gate G08
(null_rates) always scope-skipped because the placeholder contract
declared an empty ``null_policy.per_column``. With the loader wired
in, an authored contract that declares ``null_policy.per_column``
must drive G08 to PASS — not SKIP.

The test stages a tiny PostgreSQL schema, authors a contract that
declares a per-column null rate, runs the real ``compose --spec``
verb, drops canned CSVs into the run dir whose null counts match the
authored rate, runs the real ``validate`` verb, and asserts G08 is
PASS in the resulting validation_report.json.

No mocks. The composer, contract loader, parser, gate orchestrator,
JSON-Schema validators (for both the contract and the run-artefact
schemas), and CLI runner are all real.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from sdg_skill.cli import app

CHAIN_RUN_ID = "20260508-120000Z-deadbeef"


def _hex_sha_lf(text: str) -> str:
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def chain_workspace(tmp_path: Path) -> dict[str, Path]:
    """Stage a schema + authored contract + canned CSVs for the chain.

    The schema uses ``tbl*``-prefixed table names so the strict
    contract grammar accepts it. The contract pins ``null_policy.per_column``
    on ``tblBar.strNote`` at rate 0.30, and the canned CSV emits 10 rows
    with exactly 3 empty ``strNote`` values (30%). G08's tolerance is
    +/- 15%, so the rate lands inside the band.
    """
    schema_text = (
        "CREATE TABLE tblFoo (\n"
        "    iPKFoo INT PRIMARY KEY,\n"
        "    strName TEXT NOT NULL\n"
        ");\n"
        "\n"
        "CREATE TABLE tblBar (\n"
        "    iPKBar INT PRIMARY KEY,\n"
        "    iFKFoo INT NOT NULL REFERENCES tblFoo(iPKFoo),\n"
        "    strNote TEXT\n"
        ");\n"
    )
    schema_path = tmp_path / "schema.sql"
    schema_path.write_text(schema_text, encoding="utf-8")

    contract = {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "chain-test",
            "description": "Authored contract for the compose→validate chain test.",
            "owner": "tests",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": _hex_sha_lf(schema_text),
                "ddl_flavor": "postgresql",
            },
            "null_policy": {
                "mechanism": "MAR",
                "per_column": [
                    {
                        "table": "tblBar",
                        "column": "strNote",
                        "rate": 0.30,
                    }
                ],
            },
            "tables": {
                "tblFoo": {
                    "rows": 5,
                    "columns": {
                        "iPKFoo": {"generator": "core.uuid_v4"},
                        "strName": {"generator": "core.full_name"},
                    },
                },
                "tblBar": {
                    "rows": 10,
                    "columns": {
                        "iPKBar": {"generator": "core.uuid_v4"},
                        "iFKFoo": {
                            "generator": "core.fk_reference",
                            "do_not_invent": True,
                            "references": "tblFoo.iPKFoo",
                        },
                        "strNote": {
                            "generator": "core.lorem_short",
                            "null_rate": 0.30,
                        },
                    },
                },
            },
        },
    }
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    # Canned CSVs that satisfy the contract:
    #   - tblFoo: 5 rows, no nulls.
    #   - tblBar: 10 rows; strNote empty (NULL) on rows 2, 5, 8 → 30% rate.
    csvs: dict[str, str] = {
        "tblFoo.csv": (
            "iPKFoo,strName\n"
            "1,Riya Kowalski\n"
            "2,Marco Reinhardt\n"
            "3,Aiyana Patel-Okeke\n"
            "4,Hideo Singh\n"
            "5,Emeka Okafor\n"
        ),
        "tblBar.csv": (
            "iPKBar,iFKFoo,strNote\n"
            "1,1,relevant note\n"
            "2,2,\n"
            "3,3,another note\n"
            "4,4,follow-up\n"
            "5,5,\n"
            "6,1,evening shift\n"
            "7,2,callback queued\n"
            "8,3,\n"
            "9,4,resolved\n"
            "10,5,reopened\n"
        ),
    }

    return {
        "schema": schema_path,
        "spec": spec_path,
        "tmp_path": tmp_path,
        "csvs": csvs,  # type: ignore[dict-item]
    }


def test_compose_then_validate_runs_g08_pass_not_skip(
    runner: CliRunner, chain_workspace: dict[str, Path]
) -> None:
    """The headline regression: with an authored ``null_policy.per_column``
    declared and CSV null rates matching, G08 must PASS — not SKIP.

    Before the fix, demo's placeholder synthesis emitted
    ``null_policy: {per_column: {}}`` which forced G08 to scope-skip on
    every run. The chained test below proves the wiring actually
    threads the authored contract through to the gate orchestrator.
    """
    tmp_path = chain_workspace["tmp_path"]
    schema_path = chain_workspace["schema"]
    spec_path = chain_workspace["spec"]
    csvs: dict[str, str] = chain_workspace["csvs"]  # type: ignore[assignment]

    # The validation-report schema pins run_id to YYYYMMDD-HHMMSSZ-<8 hex>.
    run_dir = tmp_path / CHAIN_RUN_ID
    run_dir.mkdir()
    skills_path = run_dir / "skills.md"

    # ---- Step 1: real compose --spec ----
    result = runner.invoke(
        app,
        [
            "compose",
            str(schema_path),
            "--spec",
            str(spec_path),
            "--out",
            str(skills_path),
        ],
    )
    assert result.exit_code == 0, result.stderr or result.output

    # The compose verb already wrote skills.md, parsed_schema.json,
    # specs.md (verbatim authored bytes), and compose_meta.json into
    # the run dir. Confirm.
    for name in ("skills.md", "parsed_schema.json", "specs.md", "compose_meta.json"):
        assert (run_dir / name).is_file(), f"compose did not write {name}"

    # The authored contract bytes must be byte-identical in run_dir.
    assert (run_dir / "specs.md").read_text(encoding="utf-8") == spec_path.read_text(
        encoding="utf-8"
    )

    # ---- Step 2: stage canned CSVs (the LLM stand-in for the chain) ----
    data_dir = run_dir / "data"
    data_dir.mkdir()
    for name, body in csvs.items():
        (data_dir / name).write_text(body, encoding="utf-8")

    # The validate verb requires manifest.json + provenance.json to
    # exist before it refreshes them. Stage minimal valid stubs.
    manifest_stub = {
        "run_id": CHAIN_RUN_ID,
        "schema_version": 1,
        "emitted_at_utc": "2026-05-08T12:00:00Z",
        "source_hashes": {
            "schema_sha256": _hex_sha_lf(schema_path.read_text(encoding="utf-8")),
            "spec_sha256": hashlib.sha256(spec_path.read_bytes()).hexdigest(),
            "skills_sha256": hashlib.sha256(skills_path.read_bytes()).hexdigest(),
        },
        "row_counts": {"tblFoo": 5, "tblBar": 10},
        "artefacts": [],
    }
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest_stub, indent=2), encoding="utf-8"
    )

    # ---- Step 3: real validate ----
    result = runner.invoke(app, ["validate", str(run_dir)])
    # The CSVs have no PK collisions, every FK resolves, no UNIQUE
    # violations, no enum surprises. The strNote null rate is 0.30 ±0.0,
    # well inside G08's tolerance band. So validate must exit 0.
    assert result.exit_code == 0, (
        f"validate failed unexpectedly. exit={result.exit_code}\n"
        f"stderr={result.stderr}\n"
        f"output={result.output}"
    )

    payload = json.loads(
        (run_dir / "validation_report.json").read_text(encoding="utf-8")
    )
    g08 = next(c for c in payload["checks"] if c["id"] == "G08")
    # The discriminator: G08 must be PASS, not SKIP. A SKIP would
    # mean the contract path is broken — exactly the bug the
    # investigation flagged.
    assert g08["status"] == "pass", (
        f"G08 expected status='pass'; got status={g08['status']!r} "
        f"detail={g08['detail']!r}. The chain is broken: "
        "compose --spec did not surface null_policy.per_column to validate."
    )
