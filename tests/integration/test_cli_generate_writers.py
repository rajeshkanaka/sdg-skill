"""End-to-end check that ``sdg-skill generate`` writes the run-artefact trio.

The verb already produces per-table CSVs (E2). E5 adds the manifest and
provenance writers; this test pins their on-disk shape against the
canonical E1 schemas and confirms both files land alongside the CSVs in
the run directory.

The Vertex client is monkey-patched to a :class:`ReplayClient` so the
suite never makes a network call or incurs a billing event.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from typer.testing import CliRunner

from sdg_skill import cli as cli_module
from sdg_skill.cli import app
from sdg_skill.composer.compose import compose_from_file
from sdg_skill.parser.schema_parser import parse_schema
from sdg_skill.parser.serialize import dump as dump_parsed_schema
from tests._fixtures.replay_client import ReplayClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TOY_SCHEMA = REPO_ROOT / "examples" / "schemas" / "toy_2tables.sql"
CANNED_DIR = REPO_ROOT / "tests" / "_fixtures" / "canned"
SCHEMAS_DIR = REPO_ROOT / "specs" / "schemas"


def _load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def _stage_run_dir(run_dir: Path) -> tuple[Path, Path, Path]:
    """Compose skills.md, dump the parsed-schema sidecar, and stage schema.sql.

    Returns ``(skills_path, sidecar_path, schema_path)``.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    skills_path = run_dir / "skills.md"
    sidecar_path = run_dir / "parsed_schema.json"
    schema_path = run_dir / "schema.sql"

    schema_path.write_text(TOY_SCHEMA.read_text(encoding="utf-8"), encoding="utf-8")

    text, _meta = compose_from_file(TOY_SCHEMA)
    skills_path.write_text(text, encoding="utf-8")

    parsed = parse_schema(TOY_SCHEMA.read_text(encoding="utf-8"))
    dump_parsed_schema(parsed, sidecar_path)
    return skills_path, sidecar_path, schema_path


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def test_generate_writes_manifest_and_provenance(
    runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Use a canonical run dir name so the writer reuses it as run_id and
    # the run dir/<table>.csv layout matches the canonical convention.
    run_id = "20260507-120000Z-deadbeef"
    run_dir = tmp_path / run_id
    skills_path, sidecar_path, schema_path = _stage_run_dir(run_dir)
    out_dir = run_dir / "data"

    def _factory(*args: Any, **kwargs: Any) -> ReplayClient:  # noqa: ARG001
        return ReplayClient(CANNED_DIR)

    monkeypatch.setattr(cli_module, "VertexClient", _factory)

    result = runner.invoke(
        app,
        [
            "generate",
            str(skills_path),
            "--parsed-schema",
            str(sidecar_path),
            "--out-dir",
            str(out_dir),
            "--schema-path",
            str(schema_path),
        ],
    )
    assert result.exit_code == 0, result.output

    # Per-table CSVs land under data/.
    assert (out_dir / "authors.csv").is_file()
    assert (out_dir / "posts.csv").is_file()

    manifest_path = run_dir / "manifest.json"
    provenance_path = run_dir / "provenance.json"
    assert manifest_path.is_file(), "manifest.json was not written"
    assert provenance_path.is_file(), "provenance.json was not written"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))

    jsonschema.validate(manifest, _load_schema("manifest"))
    jsonschema.validate(provenance, _load_schema("provenance"))

    # Both files agree on the run id.
    assert manifest["run_id"] == run_id
    assert provenance["run_id"] == run_id

    # The manifest inventories the CSVs and the skill artifact.
    artefact_names = {a["name"] for a in manifest["artefacts"]}
    assert {"authors.csv", "posts.csv", "skills.md"}.issubset(artefact_names)

    # Provenance with the ReplayClient (no pricing entry) records llm=None
    # rather than fabricating a zero cost.
    assert provenance["llm"] is None

    # Row counts match what the ReplayClient canned.
    assert manifest["row_counts"] == {"authors": 5, "posts": 8}
