from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from sdg_skill.cli import app


@pytest.fixture
def runner() -> CliRunner:
    # mix_stderr=False so we can assert separately on stdout vs stderr.
    return CliRunner()


def test_version_subcommand(runner):
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "sdg-skill" in result.stdout


def test_version_flag(runner):
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "sdg-skill" in result.stdout


def test_version_short_flag(runner):
    result = runner.invoke(app, ["-V"])
    assert result.exit_code == 0
    assert "sdg-skill" in result.stdout


def test_compose_help(runner):
    result = runner.invoke(app, ["compose", "--help"])
    assert result.exit_code == 0
    assert "schema" in result.stdout.lower()


def test_compose_writes_specs_md(runner, schema_toy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "specs.md"
    result = runner.invoke(app, ["compose", str(schema_toy), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert out.exists()
    text = out.read_text()
    assert text.startswith("---\n")
    assert "§0. Role" in text
    meta_path = out.parent / "compose_meta.json"
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text())
    assert meta["table_count"] == 2
    assert meta["schema_hash"].startswith("sha256:")


def test_compose_with_row_override(runner, schema_toy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "specs.md"
    result = runner.invoke(
        app, ["compose", str(schema_toy), "--out", str(out), "--rows", "7"]
    )
    assert result.exit_code == 0
    assert "rows: 7" in out.read_text()


def test_compose_validates_by_default(runner, schema_toy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "specs.md"
    result = runner.invoke(app, ["compose", str(schema_toy), "--out", str(out)])
    assert result.exit_code == 0
    # Human-readable output now goes to stderr (combined into result.output by CliRunner).
    assert "G09 skill_well_formed: PASS" in result.output


def test_compose_to_stdout(runner, schema_toy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["compose", str(schema_toy), "--stdout"])
    assert result.exit_code == 0
    assert result.stdout.startswith("---\n")
    assert "§0. Role" in result.stdout


def test_compose_dash_out_means_stdout(runner, schema_toy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["compose", str(schema_toy), "--out", "-"])
    assert result.exit_code == 0
    assert result.stdout.startswith("---\n")


def test_compose_rejects_nul_bytes(runner, tmp_path):
    bad = tmp_path / "bad.sql"
    bad.write_bytes(b"CREATE TABLE t (id INT);\x00\x00")
    result = runner.invoke(app, ["compose", str(bad), "--stdout"])
    assert result.exit_code == 2
    assert "NUL" in result.output


def test_validate_rejects_run_dir_missing_artefacts(runner, tmp_path):
    """The validate verb expects parsed_schema.json + specs.md + skills.md."""
    run_dir = tmp_path / "20260507-120000Z-deadbeef"
    run_dir.mkdir()
    result = runner.invoke(app, ["validate", str(run_dir)])
    assert result.exit_code == 2
    combined = (result.stderr or "") + (result.output or "")
    # The error message lists each missing artefact by name.
    assert "parsed_schema.json" in combined
    assert "skills.md" in combined


def test_generate_no_args_exits_nonzero(runner):
    """The generate verb requires positional and option arguments."""
    result = runner.invoke(app, ["generate"])
    # Typer surfaces missing-argument errors with exit code 2 by default.
    assert result.exit_code != 0


def test_generate_help_advertises_vertex_only(runner):
    """The help text must steer operators toward vertex and away from stubs."""
    import re

    result = runner.invoke(app, ["generate", "--help"], terminal_width=300)
    assert result.exit_code == 0
    # Strip Rich's ANSI escape sequences before substring-searching, so
    # option names like ``--out-dir`` are not broken by embedded color
    # codes between characters.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output).lower()
    assert "vertex" in plain
    assert "--out-dir" in plain
    assert "--parsed-schema" in plain
    for forbidden in ("fake", "dry-run", "mock", "replay"):
        assert forbidden not in plain, f"help text leaks {forbidden!r}: {plain}"


def _strip_ansi(s: str) -> str:
    import re

    return re.sub(r"\x1b\[[0-9;]*m", "", s)


def test_demo_help_documents_provider_lock(runner):
    """Demo is now wired end-to-end. The stub is gone; the help text must
    declare provider scope (vertex only in P0) and reject the offline flags."""
    result = runner.invoke(app, ["demo", "--help"], terminal_width=300)
    assert result.exit_code == 0
    plain = _strip_ansi(result.stdout)
    assert "--schema" in plain
    assert "--provider" in plain
    assert "vertex" in plain.lower()
    for forbidden in ("fake", "dry-run", "mock", "replay"):
        assert forbidden not in plain, f"help text leaks {forbidden!r}: {plain}"


def test_demo_rejects_unknown_provider(runner, tmp_path, monkeypatch):
    """The demo verb must reject any provider that is not 'vertex' in Phase 0."""
    monkeypatch.chdir(tmp_path)
    schema = tmp_path / "schema.sql"
    schema.write_text("CREATE TABLE t (id SERIAL PRIMARY KEY);\n", encoding="utf-8")
    result = runner.invoke(
        app, ["demo", "--schema", str(schema), "--provider", "anthropic"]
    )
    assert result.exit_code == 64
    assert "Phase 1" in _strip_ansi(result.stdout + (result.stderr or ""))
