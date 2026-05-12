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


def _bootstrap_global_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Set the four GOOGLE_* vars to a valid global-endpoint configuration.

    Shared helper for the env-var / centralization tests below. The fake
    ``key.json`` is a real readable file so ``_ensure_credentials_readable``
    passes; its contents are irrelevant because no network call is made
    during ``VertexClient.__init__``.
    """
    fake_creds = tmp_path / "key.json"
    fake_creds.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "1")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "global")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "adktalentpulse360")


def test_default_model_unchanged_when_env_unset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Demo-day safety: no env var → default stays gemini-3-flash-preview.

    The demo and every existing caller construct ``VertexClient()`` with
    no model kwarg. This test pins that path to the preview model so a
    drift in the default would fail loudly here before ever reaching
    a billed Vertex call.
    """
    monkeypatch.delenv("SDG_SKILL_VERTEX_MODEL", raising=False)
    _bootstrap_global_env(monkeypatch, tmp_path)

    client = VertexClient()

    assert client.model == "gemini-3-flash-preview"


def test_env_var_selects_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """``SDG_SKILL_VERTEX_MODEL`` is the single config knob the user flips."""
    monkeypatch.setenv("SDG_SKILL_VERTEX_MODEL", "gemini-3.1-pro-preview")
    _bootstrap_global_env(monkeypatch, tmp_path)

    client = VertexClient()

    assert client.model == "gemini-3.1-pro-preview"


def test_explicit_kwarg_beats_env_var(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Constructor kwarg always wins so library callers stay deterministic."""
    monkeypatch.setenv("SDG_SKILL_VERTEX_MODEL", "gemini-3.1-pro-preview")
    _bootstrap_global_env(monkeypatch, tmp_path)

    client = VertexClient(model="gemini-3-flash-preview")

    assert client.model == "gemini-3-flash-preview"


def test_empty_env_var_treated_as_unset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Stray ``export SDG_SKILL_VERTEX_MODEL=`` must not erase the default."""
    monkeypatch.setenv("SDG_SKILL_VERTEX_MODEL", "")
    _bootstrap_global_env(monkeypatch, tmp_path)

    client = VertexClient()

    assert client.model == "gemini-3-flash-preview"


def test_regional_location_rejected_for_gemini_3_1(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Regression: the location check must also catch gemini-3.1-* models.

    The previous ``startswith("gemini-3-")`` check was False for
    ``gemini-3.1-flash-lite`` (which starts with ``gemini-3.``) and would
    have let a regional-endpoint misconfiguration through, surfacing as a
    404 on the first call. The tuple-prefix check fixes that.
    """
    fake_creds = tmp_path / "key.json"
    fake_creds.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "1")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "adktalentpulse360")

    with pytest.raises(MissingVertexEnvError) as excinfo:
        VertexClient(model="gemini-3.1-flash-lite")

    msg = str(excinfo.value)
    assert "global" in msg
    assert "gemini-3.1-flash-lite" in msg


def test_regional_location_allowed_for_gemini_2_5(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """The location check must NOT block GA gemini-2.5-* models on regional endpoints."""
    fake_creds = tmp_path / "key.json"
    fake_creds.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "1")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "adktalentpulse360")

    client = VertexClient(model="gemini-2.5-pro")

    assert client.model == "gemini-2.5-pro"
