"""Tests for the eval runner.

The runner drives compose -> generate -> validate against an injected
:class:`LLMClient`. These tests inject the test-only ``ReplayClient`` so
no network or Vertex credentials are needed; they pin the metric shape,
the schema-validation contract, and the markdown rendering.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from sdg_skill.eval.runner import (
    EvalRow,
    UnknownProviderError,
    run_eval,
)
from tests._fixtures.replay_client import ReplayClient

REPO_ROOT = Path(__file__).resolve().parents[2]
TOY_SCHEMA = REPO_ROOT / "examples" / "schemas" / "toy_2tables.sql"
EVAL_REPORT_SCHEMA = (
    REPO_ROOT / "specs" / "schemas" / "eval-report.schema.json"
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def workspace(tmp_path: Path) -> Iterator[Path]:
    """Build a minimal workspace: just ``examples/schemas/toy_2tables.sql``.

    The runner creates the ``evals/``, ``docs/``, and ``runs/`` siblings
    on the fly, so the fixture only seeds the input schema.
    """
    examples_dir = tmp_path / "examples" / "schemas"
    examples_dir.mkdir(parents=True)
    shutil.copy(TOY_SCHEMA, examples_dir / "toy_2tables.sql")
    yield tmp_path


@pytest.fixture
def replay_factory() -> Callable[[], ReplayClient]:
    """Return a zero-arg ReplayClient factory using the default canned dir."""

    def _factory() -> ReplayClient:
        return ReplayClient()

    return _factory


# ---------------------------------------------------------------------------
# Happy-path: drive run_eval against the toy schema fleet of size 1
# ---------------------------------------------------------------------------


def test_run_eval_returns_one_row_per_schema(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    result = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )

    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.schema == "toy_2tables"
    assert row.provider == "vertex"
    assert row.model == "replay-client"
    assert row.model_version == "tests-only"


def test_run_eval_writes_history_jsonl(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    result = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )

    assert result.history_path.is_file()
    contents = result.history_path.read_text(encoding="utf-8").strip()
    assert contents, "history.jsonl should carry the freshly-written row"
    line = json.loads(contents)
    row = result.rows[0]
    assert line["run_id"] == row.run_id
    assert line["schema"] == row.schema
    assert line["provider"] == row.provider
    assert line["metrics"] == row.metrics
    assert line["validation_summary"] == row.validation_summary


def test_run_eval_writes_markdown_report(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    result = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )

    assert result.report_md_path.is_file()
    text = result.report_md_path.read_text(encoding="utf-8")
    assert text.startswith("# sdg-skill eval report")
    assert "started_at_utc" in text
    assert "toy_2tables" in text


def test_run_eval_appends_history_on_subsequent_call(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    """Calling the runner twice produces two history lines, both rendered into the report."""
    first = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )
    second = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )

    history_lines = [
        line
        for line in second.history_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(history_lines) == 2

    record_run_ids = {json.loads(raw)["run_id"] for raw in history_lines}
    assert first.rows[0].run_id in record_run_ids
    assert second.rows[0].run_id in record_run_ids

    text = second.report_md_path.read_text(encoding="utf-8")
    data_rows = [
        line
        for line in text.splitlines()
        if line.startswith("| 20") or line.startswith("| 19")
    ]
    assert len(data_rows) == 2


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------


def test_history_row_validates_against_eval_report_schema(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    schema = json.loads(EVAL_REPORT_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)

    result = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )
    payload = json.loads(result.history_path.read_text(encoding="utf-8").strip())
    validator.validate(payload)


def test_handcrafted_evalrow_validates_against_schema() -> None:
    """A hand-built EvalRow rendered as a dict passes schema validation."""
    schema = json.loads(EVAL_REPORT_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)

    row = EvalRow(
        run_id="20260507-205345Z-3fa1be3b",
        schema="toy_2tables",
        provider="vertex",
        model="gemini-3-flash-preview",
        model_version="2026-04-15",
        started_at_utc="2026-05-07T20:53:45Z",
        finished_at_utc="2026-05-07T20:53:51Z",
        metrics={
            "gate_pass_rate": 1.0,
            "skill_coverage": 1.0,
            "fk_orphan_count": 0,
            "unique_violations": 0,
            "check_violations": 0,
            "content_safety_flags": 0,
            "latency_ms_p50": 3100.0,
            "latency_ms_p95": 3100.0,
            "usd_cost": "0.003078",
        },
        validation_summary={"pass": 7, "fail": 0, "skip": 3, "total": 10},
    )

    payload = {
        "run_id": row.run_id,
        "schema": row.schema,
        "provider": row.provider,
        "model": row.model,
        "model_version": row.model_version,
        "started_at_utc": row.started_at_utc,
        "finished_at_utc": row.finished_at_utc,
        "metrics": dict(row.metrics),
        "validation_summary": dict(row.validation_summary),
    }
    validator.validate(payload)


# ---------------------------------------------------------------------------
# Metric semantics
# ---------------------------------------------------------------------------


def test_metrics_are_well_formed(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    result = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspace,
        client_factory=replay_factory,
    )
    metrics = result.rows[0].metrics

    rate = float(metrics["gate_pass_rate"])  # type: ignore[arg-type]
    assert 0.0 <= rate <= 1.0

    coverage = float(metrics["skill_coverage"])  # type: ignore[arg-type]
    assert coverage == pytest.approx(1.0)

    cost_value = Decimal(str(metrics["usd_cost"]))
    assert cost_value >= Decimal("0")

    p50 = float(metrics["latency_ms_p50"])  # type: ignore[arg-type]
    p95 = float(metrics["latency_ms_p95"])  # type: ignore[arg-type]
    assert p50 >= 0.0
    assert p95 >= p50


# ---------------------------------------------------------------------------
# Provider rejection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["anthropic", "openai", "ollama"])
def test_run_eval_rejects_phase_1_provider(
    name: str,
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    with pytest.raises(UnknownProviderError) as exc_info:
        run_eval(
            provider=name,
            schemas=["toy_2tables"],
            workspace=workspace,
            client_factory=replay_factory,
        )
    assert "Phase 1" in str(exc_info.value)


def test_run_eval_rejects_unknown_provider(
    workspace: Path,
    replay_factory: Callable[[], ReplayClient],
) -> None:
    with pytest.raises(UnknownProviderError):
        run_eval(
            provider="not-a-real-provider",
            schemas=["toy_2tables"],
            workspace=workspace,
            client_factory=replay_factory,
        )


# ---------------------------------------------------------------------------
# Byte-determinism with the replay client
# ---------------------------------------------------------------------------


def test_run_eval_byte_deterministic_with_replay_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two replay-client invocations produce byte-equal history content
    once the run-id and timestamp helpers are pinned.

    The runner's run-id source is :func:`sdg_skill.io.run_id.generate`,
    bound at import time as ``runner.generate_run_id``. The pipeline's
    timestamp helper is :func:`sdg_skill.eval._pipeline._utc_now_z`.
    Patching both yields a stable byte stream.
    """
    workspaces = []
    for tag in ("a", "b"):
        ws = tmp_path / tag
        examples_dir = ws / "examples" / "schemas"
        examples_dir.mkdir(parents=True)
        shutil.copy(TOY_SCHEMA, examples_dir / "toy_2tables.sql")
        workspaces.append(ws)

    pinned_run_id = "20260507-210000Z-cafef00d"
    pinned_ts = "2026-05-07T21:00:00Z"

    monkeypatch.setattr(
        "sdg_skill.eval.runner.generate_run_id",
        lambda: pinned_run_id,
    )
    monkeypatch.setattr(
        "sdg_skill.eval._pipeline._utc_now_z",
        lambda: pinned_ts,
    )

    first = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspaces[0],
        client_factory=lambda: ReplayClient(),
    )
    second = run_eval(
        provider="vertex",
        schemas=["toy_2tables"],
        workspace=workspaces[1],
        client_factory=lambda: ReplayClient(),
    )

    first_blob = first.history_path.read_bytes()
    second_blob = second.history_path.read_bytes()
    assert first_blob == second_blob
