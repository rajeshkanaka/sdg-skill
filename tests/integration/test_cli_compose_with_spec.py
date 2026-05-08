"""Integration tests for ``sdg-skill compose --spec``.

The investigation in ``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``
documented that the runtime composer never read the authored
``specs.md``. This file pins the wiring at the CLI boundary: when a
project team passes ``--spec specs.md`` to ``compose``, the run dir
must carry the **authored** contract and the rendered ``skills.md``
must carry hints derived from it.

These tests exercise the real Typer entry point, the real composer,
and the real JSON-Schema validator. No client is involved: ``compose``
does not call any LLM. Tests load the shipped Delta Astra contract +
schema for true end-to-end coverage of the wiring path.

The contract grammar's ``Tables`` block requires keys to match
``^tbl[A-Za-z0-9_]+$``, so authored contracts here must use the same
``tbl*`` table-name convention the schema fleet ships with.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from sdg_skill.cli import app

REPO_ROOT = Path(__file__).resolve().parents[2]
DELTA_ASTRA_DIR = REPO_ROOT / "examples" / "delta-astra"


def _hex_sha_lf(text: str) -> str:
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture(scope="module")
def delta_astra_assets() -> tuple[Path, Path]:
    schema = DELTA_ASTRA_DIR / "schema.sql"
    spec = DELTA_ASTRA_DIR / "expected-specs.md"
    if not schema.is_file() or not spec.is_file():
        pytest.skip("delta-astra example assets not present in this checkout")
    return schema, spec


def test_compose_with_shipped_delta_astra_spec_folds_grammar(
    runner: CliRunner, tmp_path: Path, delta_astra_assets: tuple[Path, Path]
) -> None:
    """The very file the investigation flagged — 688 lines of authored
    grammar — must now flow into the rendered skill end-to-end."""
    schema_src, spec_src = delta_astra_assets
    schema_dst = tmp_path / "schema.sql"
    spec_dst = tmp_path / "specs.md"
    shutil.copy(schema_src, schema_dst)
    shutil.copy(spec_src, spec_dst)

    skills_path = tmp_path / "skills.md"
    result = runner.invoke(
        app,
        [
            "compose",
            str(schema_dst),
            "--spec",
            str(spec_dst),
            "--out",
            str(skills_path),
        ],
    )
    assert result.exit_code == 0, result.stderr or result.output

    plain = (
        skills_path.read_text(encoding="utf-8").replace("\\_", "_").replace("\\.", ".")
    )
    # Generators specific to the Delta Astra contract must surface in §3
    # contract hints rows.
    assert "core.uuid_v4" in plain
    assert "india.phone" in plain
    assert "india.city" in plain
    assert "india.pin_code" in plain
    assert "core.fk_reference" in plain
    # FK do_not_invent markers (the contract authored these).
    assert "do_not_invent" in plain
    # The authored copy lands beside the rendered skill so validate
    # later reads what the team actually authored.
    assert (skills_path.parent / "specs.md").read_text(
        encoding="utf-8"
    ) == spec_src.read_text(encoding="utf-8")
    # compose_meta.json carries the authored contract sha.
    meta = json.loads(
        (skills_path.parent / "compose_meta.json").read_text(encoding="utf-8")
    )
    assert meta["contract_present"] is True
    assert meta["contract_sha256"] == hashlib.sha256(spec_src.read_bytes()).hexdigest()


def _minimal_delta_astra_subset_contract(
    raw_sql: str, *, schema_sha_override: str | None = None
) -> dict:
    """A minimal but JSON-Schema-valid contract referencing the Delta
    Astra schema. Targets the simplest table (``tblRoleMaster``, no
    foreign keys) so the test stays fast.

    ``schema_sha_override`` is for negative-path tests (sha mismatch).
    """
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "delta-astra-mini",
            "description": "Minimum-viable contract used for CLI wiring tests.",
            "owner": "tests",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": schema_sha_override or _hex_sha_lf(raw_sql),
                "ddl_flavor": "postgresql",
            },
            "tables": {
                "tblRoleMaster": {
                    "rows": 4,
                    "columns": {
                        "iPKRoleMasterId": {"generator": "core.uuid_v4"},
                        "strRoleName": {"generator": "core.full_name"},
                    },
                },
            },
        },
    }


def test_compose_rejects_spec_with_sha_mismatch(
    runner: CliRunner, tmp_path: Path, delta_astra_assets: tuple[Path, Path]
) -> None:
    schema_src, _ = delta_astra_assets
    schema_dst = tmp_path / "schema.sql"
    shutil.copy(schema_src, schema_dst)

    raw_sql = schema_dst.read_text(encoding="utf-8")
    contract = _minimal_delta_astra_subset_contract(
        raw_sql, schema_sha_override="0" * 64
    )
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "compose",
            str(schema_dst),
            "--spec",
            str(spec_path),
            "--out",
            str(tmp_path / "skills.md"),
        ],
    )
    assert result.exit_code != 0
    combined = (result.stderr or "") + (result.output or "")
    assert "sha256" in combined.lower()


def test_compose_rejects_unknown_spec_key(
    runner: CliRunner, tmp_path: Path, delta_astra_assets: tuple[Path, Path]
) -> None:
    schema_src, _ = delta_astra_assets
    schema_dst = tmp_path / "schema.sql"
    shutil.copy(schema_src, schema_dst)
    raw_sql = schema_dst.read_text(encoding="utf-8")

    contract = _minimal_delta_astra_subset_contract(raw_sql)
    contract["metadata"]["fictional_field"] = "nope"
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "compose",
            str(schema_dst),
            "--spec",
            str(spec_path),
            "--out",
            str(tmp_path / "skills.md"),
        ],
    )
    assert result.exit_code != 0
    combined = (result.stderr or "") + (result.output or "")
    assert (
        "fictional_field" in combined
        or "additionalproperties" in combined.lower()
        or "additional properties" in combined.lower()
    )


def test_compose_without_spec_keeps_existing_path(
    runner: CliRunner, tmp_path: Path, delta_astra_assets: tuple[Path, Path]
) -> None:
    """No --spec means the legacy schema-only path runs unchanged."""
    schema_src, _ = delta_astra_assets
    schema_dst = tmp_path / "schema.sql"
    shutil.copy(schema_src, schema_dst)
    skills_path = tmp_path / "skills.md"

    result = runner.invoke(
        app,
        [
            "compose",
            str(schema_dst),
            "--out",
            str(skills_path),
        ],
    )
    assert result.exit_code == 0, result.stderr or result.output
    rendered = skills_path.read_text(encoding="utf-8")
    # No contract → no contract directives section, no contract hints rows.
    assert "Contract directives" not in rendered
    assert "do_not_invent" not in rendered
    # No authored copy gets written when no --spec is supplied.
    assert not (skills_path.parent / "specs.md").exists()
    meta = json.loads(
        (skills_path.parent / "compose_meta.json").read_text(encoding="utf-8")
    )
    assert meta["contract_present"] is False
    assert meta["contract_sha256"] is None
