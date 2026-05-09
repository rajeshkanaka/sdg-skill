"""Empty-response diagnostics for ``VertexClient.complete``.

When the SDK returns a ``GenerateContentResponse`` whose ``text``
shortcut is empty, the production code historically coerced it to ``""``
and let downstream parsing raise ``MalformedCsvFenceError`` with no
attribution. The Phase-G change replaces that silent coercion with an
``EmptyVertexResponseError`` that carries every diagnostic field the SDK
exposes — ``finish_reason``, ``block_reason``, ``safety_ratings``,
``output_tokens``, and the ``table`` name — so the next failure is
attributable in one read.

Source of truth for the documented enum values: Google Gen AI Python
SDK (``/googleapis/python-genai``) — ``FinishReason`` and
``BlockedReason`` quoted in the PR description.

These tests establish the SDK mock pattern for the codebase. They patch
``genai.Client`` at import-resolution time so that ``VertexClient.__init__``
caches a controlled fake instead of authenticating with Vertex; tests
then drive ``fake.models.generate_content.return_value`` to one of the
documented empty-text shapes per case.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import sdg_skill.generator.llm_clients.vertex as vertex_mod
from sdg_skill.generator.llm_clients.vertex import (
    EmptyVertexResponseError,
    VertexClient,
)

# ---------------------------------------------------------------------------
# Fixtures — env + a controllable fake genai.Client
# ---------------------------------------------------------------------------


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Iterator[None]:
    """Set the four ``GOOGLE_*`` env vars and a readable fake key.json.

    All bootstrap checks (``_ensure_env``, ``_ensure_credentials_readable``,
    ``_ensure_location_matches_model``) pass with this fixture so the
    construction path in ``VertexClient.__init__`` reaches the
    ``genai.Client()`` line — which the next fixture patches.
    """
    fake_creds = tmp_path / "key.json"
    fake_creds.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "1")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "global")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "sdg-skill-tests")
    yield


@pytest.fixture
def fake_genai(monkeypatch: pytest.MonkeyPatch, env: None) -> Iterator[MagicMock]:
    """Replace ``vertex.genai.Client`` with a MagicMock factory.

    Yields the mock client instance so each test can configure
    ``fake.models.generate_content.return_value`` (or ``side_effect``).
    """
    fake_client = MagicMock(name="FakeGenaiClient")
    monkeypatch.setattr(vertex_mod.genai, "Client", lambda: fake_client)
    yield fake_client


@pytest.fixture
def vertex_client(fake_genai: MagicMock) -> VertexClient:
    """A VertexClient whose SDK calls land on ``fake_genai``."""
    return VertexClient()


# ---------------------------------------------------------------------------
# Synthetic response builders
# ---------------------------------------------------------------------------


def _usage(
    prompt: int = 100, candidates: int = 0, thoughts: int = 0
) -> SimpleNamespace:
    return SimpleNamespace(
        prompt_token_count=prompt,
        candidates_token_count=candidates,
        thoughts_token_count=thoughts,
        total_token_count=prompt + candidates + thoughts,
    )


def _safety_rating(category: str, probability: str) -> SimpleNamespace:
    return SimpleNamespace(category=category, probability=probability)


def _empty_response(
    *,
    finish_reason: str | None,
    safety_ratings: list[SimpleNamespace] | None = None,
    block_reason: str | None = None,
    candidates_token_count: int = 0,
) -> SimpleNamespace:
    """Build a fake GenerateContentResponse with empty ``text``.

    - ``finish_reason`` populated → behaves like a candidate that returned
      no text (e.g. SAFETY, MAX_TOKENS).
    - ``block_reason`` populated → behaves like a prompt-side block
      (no candidates).
    """
    candidates: list[SimpleNamespace] = []
    if finish_reason is not None:
        candidates.append(
            SimpleNamespace(
                finish_reason=finish_reason,
                safety_ratings=list(safety_ratings or []),
            )
        )
    return SimpleNamespace(
        text=None,
        candidates=candidates,
        prompt_feedback=SimpleNamespace(
            block_reason=block_reason,
            safety_ratings=list(safety_ratings or []),
        ),
        usage_metadata=_usage(prompt=100, candidates=candidates_token_count),
        model_version="gemini-3-flash-preview-001",
    )


def _good_response(text: str = "```csv table=t\nid\n1\n```") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        candidates=[
            SimpleNamespace(
                finish_reason="STOP",
                safety_ratings=[
                    _safety_rating("HARM_CATEGORY_DANGEROUS_CONTENT", "NEGLIGIBLE"),
                ],
            )
        ],
        prompt_feedback=SimpleNamespace(block_reason=None, safety_ratings=[]),
        usage_metadata=_usage(prompt=120, candidates=42),
        model_version="gemini-3-flash-preview-001",
    )


# ---------------------------------------------------------------------------
# Empty-response cases — finish_reason populated, no text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "finish_reason",
    ["SAFETY", "MAX_TOKENS", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST"],
)
def test_complete_raises_empty_response_with_finish_reason(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
    finish_reason: str,
) -> None:
    """Each documented empty-text finish_reason flows into the typed error."""
    fake_genai.models.generate_content.return_value = _empty_response(
        finish_reason=finish_reason,
        safety_ratings=[
            _safety_rating("HARM_CATEGORY_DANGEROUS_CONTENT", "HIGH"),
        ],
        candidates_token_count=8 if finish_reason == "MAX_TOKENS" else 0,
    )

    with pytest.raises(EmptyVertexResponseError) as excinfo:
        vertex_client.complete("ignored prompt", table="tblProjects", parent_pools={})

    err = excinfo.value
    assert err.table == "tblProjects"
    assert err.finish_reason == finish_reason
    assert err.block_reason is None
    assert err.safety_ratings, "safety_ratings should be carried verbatim"
    if finish_reason == "MAX_TOKENS":
        assert err.output_tokens == 8


def test_complete_raises_when_prompt_was_blocked(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
) -> None:
    """Prompt-side blocks have no candidates; block_reason carries the cause."""
    fake_genai.models.generate_content.return_value = _empty_response(
        finish_reason=None,  # no candidates
        block_reason="SAFETY",
        safety_ratings=[
            _safety_rating("HARM_CATEGORY_HATE_SPEECH", "HIGH"),
        ],
    )

    with pytest.raises(EmptyVertexResponseError) as excinfo:
        vertex_client.complete("ignored", table="tblComments", parent_pools={})

    err = excinfo.value
    assert err.table == "tblComments"
    assert err.finish_reason is None
    assert err.block_reason == "SAFETY"
    assert err.output_tokens == 0


def test_empty_response_error_repr_includes_remediation_signals(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
) -> None:
    """The error's string carries enough to attribute the cause."""
    fake_genai.models.generate_content.return_value = _empty_response(
        finish_reason="MAX_TOKENS",
        candidates_token_count=16384,
    )

    with pytest.raises(EmptyVertexResponseError) as excinfo:
        vertex_client.complete("p", table="tblProjects", parent_pools={})

    msg = str(excinfo.value)
    assert "tblProjects" in msg
    assert "MAX_TOKENS" in msg
    assert "16384" in msg


# ---------------------------------------------------------------------------
# Control case — non-empty text returns normally, no error raised
# ---------------------------------------------------------------------------


def test_complete_returns_normally_on_non_empty_text(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
) -> None:
    """A populated text field flows through unchanged; no diagnostic error."""
    fake_genai.models.generate_content.return_value = _good_response()

    result = vertex_client.complete("p", table="tblFoo", parent_pools={})

    assert result.text.startswith("```csv")
    assert result.usage.input_tokens == 120
    assert result.usage.output_tokens == 42
    assert result.model_version == "gemini-3-flash-preview-001"


# ---------------------------------------------------------------------------
# Per-call max_output_tokens override
# ---------------------------------------------------------------------------


def test_complete_honours_per_call_max_output_tokens_override(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
) -> None:
    """An explicit kwarg overrides the instance default for that call only."""
    fake_genai.models.generate_content.return_value = _good_response()

    vertex_client.complete("p", table="t", parent_pools={}, max_output_tokens=2048)

    # The SDK call receives a config object whose max_output_tokens reflects
    # the override. Inspect the captured call.
    args, kwargs = fake_genai.models.generate_content.call_args
    config = kwargs.get("config") or (args[2] if len(args) > 2 else None)
    assert config is not None, "config kwarg should be passed to generate_content"
    assert config.max_output_tokens == 2048

    # The instance default is unchanged after the call.
    assert vertex_client.max_output_tokens != 2048


def test_complete_falls_back_to_instance_default_when_no_override(
    vertex_client: VertexClient,
    fake_genai: MagicMock,
) -> None:
    """No override → the constructor's max_output_tokens travels."""
    fake_genai.models.generate_content.return_value = _good_response()

    vertex_client.complete("p", table="t", parent_pools={})

    _args, kwargs = fake_genai.models.generate_content.call_args
    config = kwargs["config"]
    assert config.max_output_tokens == vertex_client.max_output_tokens
