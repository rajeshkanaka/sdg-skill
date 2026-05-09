"""Tests for the per-table generator loop.

The loop is the spine of the Phase-0 ``generate`` verb. These tests pin:

* the happy path against the toy 2-table schema,
* the malformed-fence error path,
* parent-pool accumulation across emissions, and
* a cycle-FK pathway driven by a hand-built ParsedSchema so back-edge
  handling is exercised without needing a cyclic SQL fixture.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from sdg_skill.composer.compose import compose_from_file
from sdg_skill.generator.llm_clients import CompletionResult, UsageMetadata
from sdg_skill.generator.loop import (
    HeaderMismatchError,
    MalformedCsvFenceError,
    generate,
)
from sdg_skill.parser.schema_parser import parse_schema
from sdg_skill.parser.types import (
    Column,
    ForeignKey,
    ParsedSchema,
    Table,
)
from tests._fixtures.replay_client import ReplayClient

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TOY_SCHEMA = REPO_ROOT / "examples" / "schemas" / "toy_2tables.sql"
CANNED_DIR = REPO_ROOT / "tests" / "_fixtures" / "canned"


def _compose_toy_skills() -> tuple[str, ParsedSchema]:
    text, _meta = compose_from_file(TOY_SCHEMA)
    parsed = parse_schema(TOY_SCHEMA.read_text(encoding="utf-8"))
    return text, parsed


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_generate_against_toy_with_replay_client() -> None:
    skills_md, parsed = _compose_toy_skills()
    client = ReplayClient(CANNED_DIR)

    result = generate(skills_md=skills_md, parsed=parsed, client=client)

    assert [e.table for e in result.emissions] == ["authors", "posts"]
    assert len(result.emissions[0].rows) == 5
    assert len(result.emissions[1].rows) == 8
    assert result.parent_pools[("authors", "id")] == ["1", "2", "3", "4", "5"]
    assert result.back_edges == set()
    assert result.cyclic_tables == set()

    for emission in result.emissions:
        assert emission.usage == UsageMetadata(
            input_tokens=0, output_tokens=0, total_tokens=0
        )
        assert emission.model == "replay-client"
        assert emission.model_version == "tests-only"
        assert emission.latency_ms == 0
        assert emission.raw_fence.startswith(f"```csv table={emission.table}")

    assert result.skills_md_sha256.startswith("sha256:")
    assert result.parsed_schema_sha256.startswith("sha256:")


# ---------------------------------------------------------------------------
# Malformed fence
# ---------------------------------------------------------------------------


class _NoFenceClient:
    """Returns text without a csv fence to force the retry-then-fail path."""

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
        max_output_tokens: int | None = None,
    ) -> CompletionResult:
        _ = prompt, table, parent_pools, max_output_tokens
        self.calls += 1
        return CompletionResult(
            text="(no fence at all)",
            model="no-fence",
            model_version="tests",
            usage=UsageMetadata(input_tokens=0, output_tokens=0, total_tokens=0),
            latency_ms=0,
        )


def test_generate_raises_on_missing_csv_fence() -> None:
    skills_md, parsed = _compose_toy_skills()
    client = _NoFenceClient()

    with pytest.raises(MalformedCsvFenceError):
        generate(skills_md=skills_md, parsed=parsed, client=client)

    # Loop attempts the call, then retries once on the same table.
    assert client.calls == 2


# ---------------------------------------------------------------------------
# Header validation
# ---------------------------------------------------------------------------


class _BadHeaderClient:
    """Emits a fence with the wrong column order to trip header validation."""

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
        max_output_tokens: int | None = None,
    ) -> CompletionResult:
        _ = prompt, parent_pools, max_output_tokens
        body = "name,id,email,created_at\nAuthor,1,a@example.com,2024-01-01T00:00:00Z"
        text = f"```csv table={table}\n{body}\n```\n"
        return CompletionResult(
            text=text,
            model="bad-header",
            model_version="tests",
            usage=UsageMetadata(input_tokens=0, output_tokens=0, total_tokens=0),
            latency_ms=0,
        )


def test_generate_raises_on_header_mismatch() -> None:
    skills_md, parsed = _compose_toy_skills()
    with pytest.raises(HeaderMismatchError):
        generate(skills_md=skills_md, parsed=parsed, client=_BadHeaderClient())


# ---------------------------------------------------------------------------
# Cycle-FK pathway via a hand-built ParsedSchema
# ---------------------------------------------------------------------------


def _build_two_table_cycle() -> ParsedSchema:
    """Construct a 2-table mutual cycle: a.b_id -> b.id and b.a_id -> a.id.

    Using a hand-built ``ParsedSchema`` keeps the test independent of the
    SQL parser. ``topological_order_with_back_edges`` excludes self-loops
    from the back-edge set, so a real mutual cycle is required.
    """
    a = Table(
        name="a",
        columns=(
            Column(name="id", sql_type="integer", nullable=False, is_primary_key=True),
            Column(name="b_id", sql_type="integer", nullable=True),
        ),
        primary_key=("id",),
        foreign_keys=(
            ForeignKey(columns=("b_id",), parent_table="b", parent_columns=("id",)),
        ),
    )
    b = Table(
        name="b",
        columns=(
            Column(name="id", sql_type="integer", nullable=False, is_primary_key=True),
            Column(name="a_id", sql_type="integer", nullable=True),
        ),
        primary_key=("id",),
        foreign_keys=(
            ForeignKey(columns=("a_id",), parent_table="a", parent_columns=("id",)),
        ),
    )
    schema = ParsedSchema()
    schema.tables = [a, b]
    return schema


class _CyclePromptInspector:
    """Captures the per-table prompt so the test can assert pool injection."""

    def __init__(self) -> None:
        self.prompts: dict[str, str] = {}

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
        max_output_tokens: int | None = None,
    ) -> CompletionResult:
        _ = parent_pools, max_output_tokens
        self.prompts[table] = prompt
        body = f"id,{'b_id' if table == 'a' else 'a_id'}\n1,\n2,\n"
        text = f"```csv table={table}\n{body}\n```\n"
        return CompletionResult(
            text=text,
            model="cycle-inspector",
            model_version="tests",
            usage=UsageMetadata(input_tokens=0, output_tokens=0, total_tokens=0),
            latency_ms=0,
        )


def test_generate_handles_cycle_fk_seed_table_without_pool() -> None:
    parsed = _build_two_table_cycle()
    ordered, back_edges = parsed.topological_order_with_back_edges()
    assert back_edges, "fixture must produce a back edge to be meaningful"

    inspector = _CyclePromptInspector()
    skills_md = "# placeholder skills.md\n"
    result = generate(skills_md=skills_md, parsed=parsed, client=inspector)

    seed_table = ordered[0].name
    follow_table = ordered[1].name

    seed_prompt = inspector.prompts[seed_table]
    follow_prompt = inspector.prompts[follow_table]

    # Seed table runs with no prior parent pool, so the directive omits the
    # "Parent ID pools" section entirely.
    assert "Parent ID pools" not in seed_prompt

    # The follower sees the seed table's PK as its parent pool because the
    # loop accrues pools across emissions.
    assert "Parent ID pools" in follow_prompt
    assert f"{seed_table}.id" in follow_prompt
    assert (seed_table, "id") in result.parent_pools
