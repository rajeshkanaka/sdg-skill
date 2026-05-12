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

__all__ = [
    "EmptyVertexResponseError",
    "MissingVertexEnvError",
    "VertexClient",
]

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

#: Documented :class:`google.genai.types.FinishReason` values that signal a
#: deterministic rejection — retrying with the same prompt re-trips the
#: same filter. The loop classifies these and skips the retry.
#:
#: Source: ``/googleapis/python-genai`` SDK docs (``docs/genai.html``).
_DETERMINISTIC_FINISH_REASONS: frozenset[str] = frozenset(
    {
        "SAFETY",
        "RECITATION",
        "PROHIBITED_CONTENT",
        "BLOCKLIST",
        "SPII",
    }
)


class EmptyVertexResponseError(RuntimeError):
    """Vertex returned a response with no text content.

    Carries every diagnostic field the SDK exposes so the caller (the
    generator loop or the CLI verb) can attribute the cause without a
    second call:

    * ``finish_reason`` — value of ``raw.candidates[0].finish_reason``
      when at least one candidate was produced. ``None`` when the prompt
      was rejected before any candidate was generated.
    * ``block_reason`` — value of ``raw.prompt_feedback.block_reason``
      when the prompt itself was blocked. ``None`` otherwise.
    * ``safety_ratings`` — list of ``{"category", "probability"}`` dicts
      drawn from either the candidate or the prompt feedback, whichever
      is populated. Empty list when neither side surfaced ratings.
    * ``output_tokens`` — ``raw.usage_metadata.candidates_token_count``.
      Useful for distinguishing ``MAX_TOKENS`` (non-zero output before
      the cap was hit) from a hard refusal (zero output).
    * ``table`` — name of the table the call was for. Carried so the
      generator loop can surface "which table" without bookkeeping.

    Source of truth for the documented enum values: Google Gen AI Python
    SDK (``/googleapis/python-genai``, ``docs/genai.html``) — values
    include ``STOP``, ``MAX_TOKENS``, ``SAFETY``, ``RECITATION``,
    ``LANGUAGE``, ``OTHER``, ``BLOCKLIST``, ``PROHIBITED_CONTENT``,
    ``SPII``, ``MALFORMED_FUNCTION_CALL``, ``IMAGE_*``.
    """

    def __init__(
        self,
        *,
        table: str,
        finish_reason: str | None,
        block_reason: str | None,
        safety_ratings: list[dict[str, str]],
        output_tokens: int,
        prompt_tokens: int,
    ) -> None:
        self.table = table
        self.finish_reason = finish_reason
        self.block_reason = block_reason
        self.safety_ratings = safety_ratings
        self.output_tokens = output_tokens
        self.prompt_tokens = prompt_tokens
        super().__init__(self._format())

    def _format(self) -> str:
        cause = (
            f"finish_reason={self.finish_reason}"
            if self.finish_reason is not None
            else f"block_reason={self.block_reason}"
        )
        return (
            f"empty Vertex response for table={self.table!r}: "
            f"{cause}, output_tokens={self.output_tokens}, "
            f"prompt_tokens={self.prompt_tokens}"
        )

    @property
    def is_deterministic(self) -> bool:
        """Retrying with the same prompt would re-trip the same filter.

        True for ``finish_reason`` values in
        :data:`_DETERMINISTIC_FINISH_REASONS` and for any populated
        ``block_reason`` (prompt-side blocks always re-trip).
        """
        if self.finish_reason in _DETERMINISTIC_FINISH_REASONS:
            return True
        return self.block_reason is not None

    @property
    def is_max_tokens(self) -> bool:
        """The model ran out of output tokens before the fence closed."""
        return self.finish_reason == "MAX_TOKENS"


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


#: Default model used when neither the constructor kwarg nor the env var
#: ``SDG_SKILL_VERTEX_MODEL`` selects one. Kept stable to preserve
#: demo-day behavior; flip via .env / env var, not by editing this line.
DEFAULT_MODEL = "gemini-3-flash-preview"

# Model-name prefixes that require GOOGLE_CLOUD_LOCATION="global". Any
# Gemini-3 family member (3, 3.1, 3.2, ...) is published to the global
# Vertex endpoint only; a regional location like ``us-central1`` returns
# 404 on the first call. The tuple form lets ``str.startswith`` cover
# both ``gemini-3-flash-preview`` and ``gemini-3.1-flash-lite`` without
# falsely matching the GA ``gemini-2.5-*`` family.
_GLOBAL_ONLY_PREFIXES: tuple[str, ...] = ("gemini-3-", "gemini-3.")


def _ensure_location_matches_model(model: str) -> None:
    """Surface an early, typed error when the location/model pair is incompatible.

    The Gemini-3 / 3.1 preview models are published only to the global
    Vertex endpoint. Catch the misconfiguration up front so a 404 long
    after the run starts becomes a typed error at construction time.
    """
    if not model.startswith(_GLOBAL_ONLY_PREFIXES):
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
        model: str | None = None,
        temperature: float = 0.0,
        top_p: float = 0.95,
        max_output_tokens: int = 32768,
        timeout_seconds: int = 180,
        max_retries: int = 3,
        thinking_budget: int = 0,
    ) -> None:
        # Resolution: explicit kwarg > SDG_SKILL_VERTEX_MODEL env var
        # (set in shell or .env loaded by the CLI) > DEFAULT_MODEL.
        # Empty env values are treated as unset so a stray export does
        # not silently override the default.
        if model is None:
            model = (
                os.environ.get("SDG_SKILL_VERTEX_MODEL") or ""
            ).strip() or DEFAULT_MODEL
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
        max_output_tokens: int | None = None,
    ) -> CompletionResult:
        """Issue one ``generate_content`` call against Vertex.

        ``parent_pools`` is part of the :class:`LLMClient` contract for
        future providers that need it at call time. The Vertex client
        bakes parent values into the prompt string upstream (the
        generator loop in E2 owns that step), so the argument is
        accepted and ignored here.

        ``max_output_tokens``, when supplied, overrides the instance
        default for this single call only — the loop sizes the cap from
        the parsed schema and contract row count via
        :mod:`sdg_skill.generator.token_budget`. ``None`` falls back to
        the constructor default.

        Raises:
            EmptyVertexResponseError: the SDK returned a response with no
                text content. The error carries ``finish_reason``,
                ``block_reason``, ``safety_ratings``, and the token
                counts from ``usage_metadata`` so the caller can attribute
                the cause without a second call.
        """
        _ = parent_pools  # Reserved for future per-call parent injection.

        effective_max_output = (
            max_output_tokens
            if max_output_tokens is not None
            else self.max_output_tokens
        )

        config = genai_types.GenerateContentConfig(
            temperature=self.temperature,
            top_p=self.top_p,
            max_output_tokens=effective_max_output,
            thinking_config=genai_types.ThinkingConfig(
                thinking_budget=self.thinking_budget,
            ),
            http_options=genai_types.HttpOptions(timeout=self.timeout_seconds * 1000),
        )

        response = self._call_with_retry(prompt=prompt, config=config)
        latency_ms, raw = response

        usage = _usage_from_response(raw)
        text = _text_from_response(raw)
        if not text:
            raise _diagnose_empty_response(raw=raw, table=table, usage=usage)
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

    The SDK exposes a ``text`` shortcut on the response object. When the
    response has no text part — safety filter, ``MAX_TOKENS`` at the
    boundary, prompt-side block — this returns ``""``. The caller
    (:meth:`VertexClient.complete`) inspects the same response via
    :func:`_diagnose_empty_response` to decide whether to raise
    :class:`EmptyVertexResponseError`.
    """
    text = getattr(raw, "text", None)
    return text or ""


def _diagnose_empty_response(
    *,
    raw: genai_types.GenerateContentResponse,
    table: str,
    usage: UsageMetadata,
) -> EmptyVertexResponseError:
    """Build an :class:`EmptyVertexResponseError` from a no-text response.

    Reads ``raw.candidates[0].finish_reason`` and ``safety_ratings`` when
    a candidate exists; falls back to ``raw.prompt_feedback.block_reason``
    when the prompt itself was blocked (no candidates). Either path
    produces an error instance the caller can ``raise``.
    """
    finish_reason: str | None = None
    candidate_safety: list[dict[str, str]] = []

    candidates = getattr(raw, "candidates", None) or []
    if candidates:
        first = candidates[0]
        finish_reason = _enum_value(getattr(first, "finish_reason", None))
        candidate_safety = _safety_ratings_to_dicts(
            getattr(first, "safety_ratings", None)
        )

    block_reason: str | None = None
    prompt_safety: list[dict[str, str]] = []
    feedback = getattr(raw, "prompt_feedback", None)
    if feedback is not None:
        block_reason = _enum_value(getattr(feedback, "block_reason", None))
        prompt_safety = _safety_ratings_to_dicts(
            getattr(feedback, "safety_ratings", None)
        )

    safety_ratings = candidate_safety or prompt_safety

    return EmptyVertexResponseError(
        table=table,
        finish_reason=finish_reason,
        block_reason=block_reason,
        safety_ratings=safety_ratings,
        output_tokens=usage.output_tokens,
        prompt_tokens=usage.input_tokens,
    )


def _enum_value(value: object) -> str | None:
    """Coerce an SDK enum (or string) to its string name; ``None`` stays None."""
    if value is None:
        return None
    name = getattr(value, "name", None)
    if isinstance(name, str) and name:
        return name
    return str(value)


def _safety_ratings_to_dicts(ratings: object) -> list[dict[str, str]]:
    """Normalise an SDK safety-ratings list into JSON-friendly dicts."""
    if not ratings:
        return []
    out: list[dict[str, str]] = []
    for rating in ratings:  # type: ignore[attr-defined]
        category = _enum_value(getattr(rating, "category", None)) or ""
        probability = _enum_value(getattr(rating, "probability", None)) or ""
        if category or probability:
            out.append({"category": category, "probability": probability})
    return out


# VertexClient satisfies LLMClient by duck typing; no runtime check.
# Imported above so type-checkers can confirm the contract via TYPE_CHECKING
# tooling without paying the cost of a runtime instance.
_ = LLMClient
