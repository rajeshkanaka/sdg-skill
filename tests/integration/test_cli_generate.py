"""Integration tests for ``sdg-skill generate``.

The verb is tested at the CliRunner boundary so option parsing and error
messages are exercised end-to-end. The Vertex client is monkey-patched
to a :class:`ReplayClient` so the suite never makes a network call or
incurs a billing event.
"""

from __future__ import annotations

from pathlib import Path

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


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _stage_skills_and_sidecar(tmp_path: Path) -> tuple[Path, Path]:
    """Compose skills.md and dump the parsed-schema sidecar into ``tmp_path``."""
    skills_path = tmp_path / "skills.md"
    sidecar_path = tmp_path / "parsed_schema.json"

    text, _meta = compose_from_file(TOY_SCHEMA)
    skills_path.write_text(text, encoding="utf-8")

    parsed = parse_schema(TOY_SCHEMA.read_text(encoding="utf-8"))
    dump_parsed_schema(parsed, sidecar_path)
    return skills_path, sidecar_path


def test_generate_rejects_unknown_provider(runner, tmp_path):
    skills_path, sidecar_path = _stage_skills_and_sidecar(tmp_path)
    result = runner.invoke(
        app,
        [
            "generate",
            str(skills_path),
            "--parsed-schema",
            str(sidecar_path),
            "--out-dir",
            str(tmp_path / "out"),
            "--provider",
            "fake",
        ],
    )
    assert result.exit_code == 64
    assert "fake" in result.output.lower()


def test_generate_against_toy_with_replay_client(runner, tmp_path, monkeypatch):
    """Run the verb end to end with the ReplayClient transparently substituted."""
    skills_path, sidecar_path = _stage_skills_and_sidecar(tmp_path)
    out_dir = tmp_path / "data"

    def _factory(*args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        _ = args, kwargs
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
        ],
    )
    assert result.exit_code == 0, result.output

    authors_csv = out_dir / "authors.csv"
    posts_csv = out_dir / "posts.csv"
    assert authors_csv.exists()
    assert posts_csv.exists()

    authors_lines = authors_csv.read_text(encoding="utf-8").strip().splitlines()
    assert authors_lines[0] == "id,name,email,created_at"
    assert len(authors_lines) == 6  # header + 5 rows

    posts_lines = posts_csv.read_text(encoding="utf-8").strip().splitlines()
    assert posts_lines[0] == "id,author_id,title,body,status,published_at"
    assert len(posts_lines) == 9  # header + 8 rows

    # Per-table summary is emitted to stderr (combined into result.output).
    assert "authors: 5 rows" in result.output
    assert "posts: 8 rows" in result.output
