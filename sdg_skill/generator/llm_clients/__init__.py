"""Typed boundary every concrete LLM provider must implement.

This module defines the small set of dataclasses and the
:class:`LLMClient` Protocol that the generator loop in E2 will call. It
is intentionally narrow:

* :class:`UsageMetadata` carries the token counts that pricing and
  provenance need.
* :class:`CompletionResult` is the value returned by every provider on
  every successful call.
* :class:`LLMClient` is the Protocol that every concrete provider
  implements via duck typing.

Concrete production providers live as siblings of this module. In Phase
0 only :mod:`sdg_skill.generator.llm_clients.vertex` exists. A
test-only ``ReplayClient`` lives under ``tests/_fixtures/`` and is
wired into the test rig by E2; it is never importable from
:mod:`sdg_skill`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = [
    "UsageMetadata",
    "CompletionResult",
    "LLMClient",
]


@dataclass(frozen=True)
class UsageMetadata:
    """Token counts for a single completion.

    The ``output_tokens`` field is the sum of *visible* candidate tokens
    and any *hidden* thinking tokens billed as output by Gemini 2.5+.
    For providers that do not surface a thinking-token concept,
    ``thinking_tokens`` defaults to ``0`` and ``output_tokens`` equals
    the visible candidate count.
    """

    input_tokens: int
    output_tokens: int
    total_tokens: int
    thinking_tokens: int = 0


@dataclass(frozen=True)
class CompletionResult:
    """Successful completion returned by any concrete provider."""

    text: str
    model: str
    model_version: str
    usage: UsageMetadata
    latency_ms: int


@runtime_checkable
class LLMClient(Protocol):
    """The contract every concrete provider must satisfy.

    The generator loop calls :meth:`complete` once per row. The
    ``parent_pools`` mapping carries the FK parent values the provider
    is allowed to draw from; concrete providers that bake parents into
    the prompt string upstream may ignore the argument.
    """

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
    ) -> CompletionResult:
        ...
