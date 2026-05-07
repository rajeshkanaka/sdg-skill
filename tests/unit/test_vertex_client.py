"""Tests for the Vertex Gemini provider client.

Three tests live here:

* ``test_vertex_client_completes_a_short_prompt`` is a live network probe
  against ``gemini-3-flash-preview`` on Vertex. It is gated by
  ``SDG_SKILL_RUN_NETWORK_TESTS=1`` because it costs a fraction of a cent
  per invocation and depends on outbound network plus a working service
  account in ``key.json``. The probe expects ``GOOGLE_CLOUD_LOCATION``
  to be ``global`` because the preview model is not published to the
  regional endpoints.

* ``test_vertex_client_raises_on_missing_env`` is offline. It removes the
  four ``GOOGLE_*`` environment variables and asserts that constructing
  the client surfaces the typed ``MissingVertexEnvError`` whose message
  reproduces the bootstrap snippet a fresh contributor needs.

* ``test_vertex_client_rejects_regional_location_for_gemini_3`` is offline
  and pins the location/model defence-in-depth check: building a client
  for ``gemini-3-flash-preview`` while ``GOOGLE_CLOUD_LOCATION`` points
  at a regional endpoint must fail loud with a typed error rather than
  surface a 404 on the first call.
"""

from __future__ import annotations

import os

import pytest

from sdg_skill.generator.llm_clients.vertex import (
    MissingVertexEnvError,
    VertexClient,
)

_NETWORK_FLAG = "SDG_SKILL_RUN_NETWORK_TESTS"


@pytest.mark.skipif(
    os.environ.get(_NETWORK_FLAG) != "1",
    reason="live network test; opt in with SDG_SKILL_RUN_NETWORK_TESTS=1",
)
def test_vertex_client_completes_a_short_prompt() -> None:
    """A round-trip against Vertex returns text + populated usage metadata."""
    client = VertexClient()

    result = client.complete(
        "Reply with the single word: ready",
        table="_probe",
        parent_pools={},
    )

    assert result.text, "expected non-empty completion text"
    assert result.model == "gemini-3-flash-preview"
    assert result.model_version, "expected non-empty model_version"
    assert result.usage.input_tokens > 0
    assert result.usage.output_tokens > 0
    assert result.usage.total_tokens > 0
    assert 0 < result.latency_ms < 30_000


def test_vertex_client_raises_on_missing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing required env vars surface a typed error with bootstrap help."""
    for var in (
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_GENAI_USE_VERTEXAI",
        "GOOGLE_CLOUD_LOCATION",
        "GOOGLE_CLOUD_PROJECT",
    ):
        monkeypatch.delenv(var, raising=False)

    with pytest.raises(MissingVertexEnvError) as excinfo:
        VertexClient()

    assert "key.json" in str(excinfo.value), (
        "the error message must contain the bootstrap snippet so a fresh "
        "contributor can copy-paste it directly"
    )


def test_vertex_client_rejects_regional_location_for_gemini_3(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Building a Gemini-3 client at a regional endpoint must fail loud.

    The preview model is published to the global Vertex endpoint only.
    A regional location such as ``us-central1`` would surface the gating
    fact as a 404 on the first call. The defence-in-depth check raises
    a typed error at construction so the misconfiguration cannot eat a
    Vertex quota slot or pollute a half-built run directory.
    """
    fake_creds = tmp_path / "key.json"
    fake_creds.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "1")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "adktalentpulse360")

    with pytest.raises(MissingVertexEnvError) as excinfo:
        VertexClient(model="gemini-3-flash-preview")

    msg = str(excinfo.value)
    assert (
        "global" in msg
    ), "error must direct the reader to GOOGLE_CLOUD_LOCATION=global"
    assert "gemini-3-flash-preview" in msg, "error must name the offending model"
