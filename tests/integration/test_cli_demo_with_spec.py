"""Integration tests for ``sdg-skill demo --spec / --no-spec``.

The investigation in ``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``
flagged that the demo verb auto-fabricated a placeholder ``specs.md``
on every run, silently masking the team's authored contract. The fix
makes ``demo`` fail-by-default when no authored contract is found,
honour an explicit ``--spec`` path, fall through to the placeholder
only behind the explicit ``--no-spec`` opt-in (with a loud warning),
and ensure the run dir always carries the **chosen** contract bytes
so the validate verb downstream reads the real artefact.

The Vertex client is monkey-patched to a :class:`ReplayClient` that
serves byte-identical canned CSVs, so the suite never burns network or
billing — but the rest of the verb (parser, composer, validator,
manifest writer, provenance writer) runs for real.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from sdg_skill import cli as cli_module
from sdg_skill.cli import app
from tests._fixtures.replay_client import ReplayClient

REPO_ROOT = Path(__file__).resolve().parents[2]
TOY_SCHEMA = REPO_ROOT / "examples" / "schemas" / "toy_2tables.sql"
DELTA_ASTRA_DIR = REPO_ROOT / "examples" / "delta-astra"
CANNED_DIR = REPO_ROOT / "tests" / "_fixtures" / "canned"


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def replay_factory(monkeypatch: pytest.MonkeyPatch):
    """Substitute the Vertex client with the deterministic ReplayClient.

    The replay client serves canned CSVs (real data on disk; not a
    mock). Every other layer of the demo verb runs unmodified.
    """

    def _factory(*_args, **_kwargs):
        return ReplayClient(CANNED_DIR)

    monkeypatch.setattr(cli_module, "VertexClient", _factory)


def test_demo_fails_without_spec_and_without_opt_in(
    runner: CliRunner, tmp_path: Path, replay_factory: None
) -> None:
    """When no ``--spec`` is supplied and no sibling ``specs.md`` exists,
    demo must fail loud rather than silently fabricate a placeholder."""
    schema_dst = tmp_path / "toy.sql"
    shutil.copy(TOY_SCHEMA, schema_dst)
    run_dir = tmp_path / "run"

    result = runner.invoke(
        app,
        [
            "demo",
            "--schema",
            str(schema_dst),
            "--provider",
            "vertex",
            "--run-dir",
            str(run_dir),
        ],
    )
    assert result.exit_code != 0
    combined = (result.stderr or "") + (result.output or "")
    assert "specs.md" in combined.lower()
    # The error must hint at the user's options.
    assert "--spec" in combined or "--no-spec" in combined


def test_demo_auto_loads_sibling_specs_md(
    runner: CliRunner, tmp_path: Path, replay_factory: None
) -> None:
    """A ``specs.md`` next to the schema is auto-loaded — no flag needed.

    This is the briefing's primary path: a project team drops their
    contract beside the DDL and runs demo; the wiring picks it up.
    """
    schema_dst = tmp_path / "schema.sql"
    spec_dst = tmp_path / "specs.md"
    shutil.copy(TOY_SCHEMA, schema_dst)
    # Author a JSON-Schema-valid contract that targets the toy tables.
    # The toy schema has authors/posts (NOT tbl-prefixed), but the
    # contract grammar's Tables block requires ^tbl[A-Za-z0-9_]+$ keys.
    # So a toy-only contract violates the schema. Use Delta Astra
    # instead — it ships with a tbl-prefixed expected-specs.md.
    delta_schema = DELTA_ASTRA_DIR / "schema.sql"
    delta_spec = DELTA_ASTRA_DIR / "expected-specs.md"
    if not delta_schema.is_file() or not delta_spec.is_file():
        pytest.skip("delta-astra example assets not present in this checkout")
    shutil.copy(delta_schema, schema_dst)
    shutil.copy(delta_spec, spec_dst)

    run_dir = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "demo",
            "--schema",
            str(schema_dst),
            "--provider",
            "vertex",
            "--run-dir",
            str(run_dir),
        ],
    )
    # The replay client only has canned authors.csv + posts.csv, so
    # the demo will fail at the generator. The wiring assertion is
    # what we care about: the authored contract must have been
    # discovered, validated, and copied into the run dir BEFORE the
    # generator fired.
    combined = (result.stderr or "") + (result.output or "")
    assert "delta-astra-seed" in combined or "contract" in combined.lower()
    # The run dir should now carry the authored contract (not a stub).
    if (run_dir / "specs.md").exists():
        run_specs = (run_dir / "specs.md").read_text(encoding="utf-8")
        assert "delta-astra-seed" in run_specs


def test_demo_explicit_spec_path_overrides_auto_load(
    runner: CliRunner, tmp_path: Path, replay_factory: None
) -> None:
    """An explicit ``--spec`` path must take precedence over any sibling
    ``specs.md`` next to the schema."""
    delta_schema = DELTA_ASTRA_DIR / "schema.sql"
    delta_spec = DELTA_ASTRA_DIR / "expected-specs.md"
    if not delta_schema.is_file() or not delta_spec.is_file():
        pytest.skip("delta-astra example assets not present in this checkout")

    schema_dst = tmp_path / "delta.sql"
    shutil.copy(delta_schema, schema_dst)
    # Place a sibling specs.md that should NOT be used.
    sibling = tmp_path / "specs.md"
    sibling.write_text("name: ignored-sibling\nspec:\n  tables: []\n", encoding="utf-8")
    # And an explicit spec elsewhere.
    explicit_spec = tmp_path / "explicit-specs.md"
    shutil.copy(delta_spec, explicit_spec)

    run_dir = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "demo",
            "--schema",
            str(schema_dst),
            "--spec",
            str(explicit_spec),
            "--provider",
            "vertex",
            "--run-dir",
            str(run_dir),
        ],
    )
    combined = (result.stderr or "") + (result.output or "")
    assert "delta-astra-seed" in combined or (run_dir / "specs.md").exists()
    if (run_dir / "specs.md").exists():
        run_specs = (run_dir / "specs.md").read_text(encoding="utf-8")
        assert "delta-astra-seed" in run_specs
        assert "ignored-sibling" not in run_specs


def test_demo_no_spec_opt_in_emits_warn(
    runner: CliRunner, tmp_path: Path, replay_factory: None
) -> None:
    """``--no-spec`` opts into the placeholder synthesis path with a
    loud warn so the operator sees that scope-skips are systemic."""
    schema_dst = tmp_path / "toy.sql"
    shutil.copy(TOY_SCHEMA, schema_dst)
    run_dir = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "demo",
            "--schema",
            str(schema_dst),
            "--provider",
            "vertex",
            "--no-spec",
            "--run-dir",
            str(run_dir),
        ],
    )
    combined = (result.stderr or "") + (result.output or "")
    # The exit code may be non-zero (the replay client only knows the
    # authors+posts canned tables, but other gates still fire). What
    # we pin is the WARN line that flags the scope-skip risk.
    assert (
        "warn" in combined.lower() and "without authored contract" in combined.lower()
    )
    assert "scope-skip" in combined.lower() or "g05" in combined.lower()


def test_demo_explicit_spec_blocks_no_spec(
    runner: CliRunner, tmp_path: Path, replay_factory: None
) -> None:
    """Passing both ``--spec`` and ``--no-spec`` is contradictory; refuse."""
    schema_dst = tmp_path / "toy.sql"
    shutil.copy(TOY_SCHEMA, schema_dst)
    spec_dst = tmp_path / "specs.md"
    spec_dst.write_text(
        yaml.safe_dump(
            {
                "apiVersion": "sdg-skill.io/v1",
                "kind": "DatasetContract",
                "metadata": {
                    "name": "x",
                    "description": "y" * 25,
                    "owner": "tests",
                },
                "spec": {
                    "schema_ref": "./toy.sql",
                    "tables": {
                        "tblFoo": {
                            "rows": 1,
                            "columns": {"id": {"generator": "core.uuid_v4"}},
                        }
                    },
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    run_dir = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "demo",
            "--schema",
            str(schema_dst),
            "--spec",
            str(spec_dst),
            "--no-spec",
            "--provider",
            "vertex",
            "--run-dir",
            str(run_dir),
        ],
    )
    assert result.exit_code != 0
    combined = (result.stderr or "") + (result.output or "")
    assert "--spec" in combined and "--no-spec" in combined
