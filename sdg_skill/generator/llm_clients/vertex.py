"""Vertex Gemini provider.

This module exposes :class:`VertexClient`, the only production
:class:`~sdg_skill.generator.llm_clients.LLMClient` shipped in Phase 0.

Bootstrap contract
------------------

The constructor reads four environment variables and raises
:class:`MissingVertexEnvError` if any are unset or empty. The error
message reproduces the bootstrap snippet a fresh contributor needs:

* ``GOOGLE_APPLICATION_CREDENTIALS`` — path to the service-account JSON.
* ``GOOGLE_GENAI_USE_VERTEXAI`` — must be ``1``; tells ``google-genai``
  to route requests to Vertex rather than the generative-language API.
* ``GOOGLE_CLOUD_LOCATION`` — Vertex region. Must be ``global`` for the
  Phase-0 default model ``gemini-3-flash-preview`` (the preview model
  is only published to the global endpoint; a regional location such as
  ``us-central1`` returns 404). See ADR-014.
* ``GOOGLE_CLOUD_PROJECT`` — Google Cloud project id.

Defaults
--------

The defaults map to ADR-014: ``gemini-3-flash-preview`` with
``temperature=0.0`` and ``top_p=0.95``. The preview model is published
to the global endpoint only; the bootstrap snippet pins
``GOOGLE_CLOUD_LOCATION="global"`` for that reason. Override via the
constructor only when an explicit experiment requires a different
model id; the campaign target remains ``gemini-3-flash-preview``.

Retry policy
------------

The client retries ``429`` and ``503`` responses up to ``max_retries``
times with exponential backoff plus jitter. After the cap is reached
the underlying SDK error is re-raised so the caller can decide whether
to fail the run. Per-call wall-clock is bounded by ``timeout_seconds``
via ``HttpOptions``.

Logging
-------

Neither the prompt nor the raw API response is logged. Any user-facing
error string passes through :func:`sdg_skill.io.redact.redact_str`
before being raised so that a stray credential in a stack trace cannot
escape the redaction layer.
"""

from __future__ import annotations

import logging
import os
import random
import time
from collections.abc import Mapping
from pathlib import Path

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from sdg_skill.generator.llm_clients import (
    CompletionResult,
    LLMClient,
    UsageMetadata,
)
from sdg_skill.io.redact import redact_str

__all__ = ["MissingVertexEnvError", "VertexClient"]

log = logging.getLogger(__name__)

_REQUIRED_ENV_VARS: tuple[str, ...] = (
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_CLOUD_LOCATION",
    "GOOGLE_CLOUD_PROJECT",
)

_BOOTSTRAP_SNIPPET = (
    'export GOOGLE_APPLICATION_CREDENTIALS="$(pwd)/key.json"\n'
    "export GOOGLE_GENAI_USE_VERTEXAI=1\n"
    'export GOOGLE_CLOUD_LOCATION="global"\n'
    'export GOOGLE_CLOUD_PROJECT="adktalentpulse360"'
)

_RETRYABLE_STATUS = frozenset({429, 503, 504})


class MissingVertexEnvError(RuntimeError):
    """The Vertex environment is not bootstrapped.

    The error message reproduces the four ``export`` lines a fresh
    contributor must run before the client can be constructed.
    """


def _missing_env(var_names: tuple[str, ...]) -> list[str]:
    """Return the subset of ``var_names`` that are unset or empty."""
    return [name for name in var_names if not os.environ.get(name)]


def _ensure_env() -> None:
    """Raise :class:`MissingVertexEnvError` if the bootstrap is incomplete."""
    missing = _missing_env(_REQUIRED_ENV_VARS)
    if missing:
        raise MissingVertexEnvError(
            "Vertex bootstrap incomplete. Missing environment variables: "
            f"{', '.join(missing)}. Run from the repo root:\n\n"
            f"{_BOOTSTRAP_SNIPPET}\n"
        )


def _ensure_location_matches_model(model: str) -> None:
    """Surface an early, typed error when the location/model pair is incompatible.

    The Gemini-3 preview models are published only to the global Vertex
    endpoint. Constructing a client with ``model="gemini-3-flash-preview"``
    while ``GOOGLE_CLOUD_LOCATION`` points at a regional endpoint such as
    ``us-central1`` would otherwise produce a 404 on the first call,
    long after the run started. Catch the misconfiguration up front.
    """
    if not model.startswith("gemini-3-"):
        return
    location = (os.environ.get("GOOGLE_CLOUD_LOCATION") or "").strip()
    if location.lower() != "global":
        raise MissingVertexEnvError(
            f"Model {model!r} is published to the global Vertex endpoint only, "
            f"but GOOGLE_CLOUD_LOCATION={location!r}. Re-bootstrap with:\n\n"
            f"{_BOOTSTRAP_SNIPPET}\n"
        )


def _ensure_credentials_readable() -> None:
    """Raise :class:`MissingVertexEnvError` if ``key.json`` cannot be read.

    The file existence check protects against a stale env var pointing
    at a path that has been deleted or rotated.
    """
    creds_path = Path(os.environ["GOOGLE_APPLICATION_CREDENTIALS"]).expanduser()
    if not creds_path.is_file():
        raise MissingVertexEnvError(
            "GOOGLE_APPLICATION_CREDENTIALS points at "
            f"{redact_str(str(creds_path))!r} but the file does not exist. "
            "Re-bootstrap from the repo root:\n\n"
            f"{_BOOTSTRAP_SNIPPET}\n"
        )
    if not os.access(creds_path, os.R_OK):
        raise MissingVertexEnvError(
            "GOOGLE_APPLICATION_CREDENTIALS points at "
            f"{redact_str(str(creds_path))!r} but the file is not readable. "
            "Re-bootstrap from the repo root:\n\n"
            f"{_BOOTSTRAP_SNIPPET}\n"
        )


class VertexClient:
    """Concrete :class:`LLMClient` for Vertex AI Gemini.

    The constructor validates the bootstrap, reads credentials, and
    caches a single :class:`google.genai.Client` instance for the
    lifetime of the object. Each call to :meth:`complete` builds a
    fresh :class:`~google.genai.types.GenerateContentConfig` (cheap)
    and reuses the cached client.
    """

    def __init__(
        self,
        *,
        model: str = "gemini-3-flash-preview",
        temperature: float = 0.0,
        top_p: float = 0.95,
        max_output_tokens: int = 16384,
        timeout_seconds: int = 180,
        max_retries: int = 3,
        thinking_budget: int = 0,
    ) -> None:
        _ensure_env()
        _ensure_credentials_readable()
        _ensure_location_matches_model(model)

        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")

        self.model = model
        self.temperature = temperature
        self.top_p = top_p
        self.max_output_tokens = max_output_tokens
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.thinking_budget = thinking_budget

        # ``google-genai`` reads the four GOOGLE_* env vars on its own.
        # The constructor call here just caches a single client object.
        self._client = genai.Client()

    # ------------------------------------------------------------------
    # LLMClient protocol
    # ------------------------------------------------------------------

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
    ) -> CompletionResult:
        """Issue one ``generate_content`` call against Vertex.

        ``parent_pools`` is part of the :class:`LLMClient` contract for
        future providers that need it at call time. The Vertex client
        bakes parent values into the prompt string upstream (the
        generator loop in E2 owns that step), so the argument is
        accepted and ignored here.
        """
        _ = parent_pools  # Reserved for future per-call parent injection.
        _ = table  # The composer prefixes the prompt with the table name.

        config = genai_types.GenerateContentConfig(
            temperature=self.temperature,
            top_p=self.top_p,
            max_output_tokens=self.max_output_tokens,
            thinking_config=genai_types.ThinkingConfig(
                thinking_budget=self.thinking_budget,
            ),
            http_options=genai_types.HttpOptions(timeout=self.timeout_seconds * 1000),
        )

        response = self._call_with_retry(prompt=prompt, config=config)
        latency_ms, raw = response

        usage = _usage_from_response(raw)
        text = _text_from_response(raw)
        model_version = getattr(raw, "model_version", None) or self.model

        return CompletionResult(
            text=text,
            model=self.model,
            model_version=model_version,
            usage=usage,
            latency_ms=latency_ms,
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _call_with_retry(
        self,
        *,
        prompt: str,
        config: genai_types.GenerateContentConfig,
    ) -> tuple[int, genai_types.GenerateContentResponse]:
        """Run the SDK call with bounded exponential-backoff retries.

        Returns ``(latency_ms, raw_response)``. The latency is measured
        on the *successful* attempt only; retries do not pollute the
        per-call wall-clock recorded in provenance.
        """
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start = time.monotonic()
            try:
                raw = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config,
                )
            except (genai_errors.ClientError, genai_errors.ServerError) as exc:
                # ServerError covers 5xx (502/503/504); ClientError covers 4xx
                # and includes 429 (rate-limit). The retryable set is the
                # subset both classes can produce that the SDK signals as
                # transient.
                code = getattr(exc, "code", None) or 0
                if code in _RETRYABLE_STATUS and attempt < self.max_retries:
                    delay = 0.5 * (2**attempt) + random.uniform(0, 0.5)
                    log.warning(
                        "vertex retryable error code=%s attempt=%s/%s sleep=%.2fs",
                        code,
                        attempt + 1,
                        self.max_retries,
                        delay,
                    )
                    time.sleep(delay)
                    last_exc = exc
                    continue
                raise RuntimeError(
                    redact_str(
                        f"Vertex call failed (code={code}, attempts={attempt + 1}): "
                        f"{getattr(exc, 'message', None) or getattr(exc, 'status', None) or 'unknown'}"
                    )
                ) from exc
            except Exception as exc:  # noqa: BLE001 — re-raise after redaction.
                raise RuntimeError(
                    redact_str(f"Vertex call failed: {exc.__class__.__name__}: {exc}")
                ) from exc
            latency_ms = int((time.monotonic() - start) * 1000)
            return latency_ms, raw

        # Loop exited without returning: every attempt was a retryable
        # error and the cap was reached.
        assert last_exc is not None  # nosec — guarded by loop bounds.
        raise RuntimeError(
            redact_str(
                f"Vertex call failed after {self.max_retries + 1} attempts: "
                f"{getattr(last_exc, 'message', None) or str(last_exc)}"
            )
        ) from last_exc


# ---------------------------------------------------------------------------
# Response parsing helpers (module-level for testability)
# ---------------------------------------------------------------------------


def _usage_from_response(raw: genai_types.GenerateContentResponse) -> UsageMetadata:
    """Extract token counts from a Gemini response.

    Output tokens are reported as the visible candidate count plus the
    hidden thinking tokens, because Gemini 2.5+ bills both lines as
    output. The pricing module relies on this contract.
    """
    meta = raw.usage_metadata
    if meta is None:
        # The SDK should always populate usage_metadata; treat absence
        # as a zero row rather than crashing the caller.
        return UsageMetadata(input_tokens=0, output_tokens=0, total_tokens=0)

    prompt_tokens = int(meta.prompt_token_count or 0)
    candidate_tokens = int(meta.candidates_token_count or 0)
    thinking_tokens = int(meta.thoughts_token_count or 0)
    total_tokens = int(meta.total_token_count or 0)

    return UsageMetadata(
        input_tokens=prompt_tokens,
        output_tokens=candidate_tokens + thinking_tokens,
        total_tokens=total_tokens,
        thinking_tokens=thinking_tokens,
    )


def _text_from_response(raw: genai_types.GenerateContentResponse) -> str:
    """Return the response text, falling back to the empty string.

    The SDK exposes a ``text`` shortcut on the response object. When a
    safety filter triggers there may be no text part; return ``""`` so
    the caller decides whether to treat that as a row failure.
    """
    text = getattr(raw, "text", None)
    return text or ""


# VertexClient satisfies LLMClient by duck typing; no runtime check.
# Imported above so type-checkers can confirm the contract via TYPE_CHECKING
# tooling without paying the cost of a runtime instance.
_ = LLMClient
