"""Tests for the test-only ReplayClient.

The fixture lives under ``tests/_fixtures`` so it cannot leak into the
production ``sdg_skill.*`` package. These tests pin the contract the
generator-loop suite depends on: deterministic byte output, typed
errors, and Protocol conformance.
"""

from __future__ import annotations

import csv
import io
import re

import pytest

from sdg_skill.generator.llm_clients import CompletionResult, LLMClient
from tests._fixtures.replay_client import ReplayClient, ReplayFixtureMissingError


def test_replay_client_returns_canned_csv() -> None:
    client = ReplayClient()
    result = client.complete("ignored prompt", table="authors", parent_pools={})

    fence = re.search(r"```csv table=authors\n(.+?)\n```", result.text, flags=re.DOTALL)
    assert fence is not None, result.text

    rows = list(csv.reader(io.StringIO(fence.group(1))))
    assert tuple(rows[0]) == ("id", "name", "email", "created_at")
    assert len(rows) == 6  # 1 header + 5 data rows


def test_replay_client_returns_byte_deterministic_results() -> None:
    client = ReplayClient()
    first = client.complete("p", table="posts", parent_pools={})
    second = client.complete("p", table="posts", parent_pools={})
    assert first.text == second.text


def test_replay_client_raises_on_missing_fixture() -> None:
    client = ReplayClient()
    with pytest.raises(ReplayFixtureMissingError):
        client.complete("p", table="no_such_table", parent_pools={})


def test_replay_client_satisfies_llm_client_protocol() -> None:
    client = ReplayClient()
    assert isinstance(client, LLMClient)

    result = client.complete("p", table="authors", parent_pools={})
    assert isinstance(result, CompletionResult)
    assert result.model == "replay-client"
    assert result.model_version == "tests-only"
    assert result.latency_ms == 0
    assert result.usage.input_tokens == 0
    assert result.usage.output_tokens == 0
