"""Unit tests for the per-completion USD cost helper.

These tests exercise :mod:`sdg_skill.generator.pricing` against the
hand-calculated reference values for Gemini 2.5 Flash on Vertex. The
cost values are stored as :class:`decimal.Decimal` because USD must
never round-trip through binary float at the provenance layer.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sdg_skill.generator.llm_clients import UsageMetadata
from sdg_skill.generator.pricing import UnknownPricingError, usd_cost


def _usage(
    input_tokens: int, output_tokens: int, *, thinking_tokens: int = 0
) -> UsageMetadata:
    """Build a :class:`UsageMetadata` instance for a hand-checked test row."""
    total = input_tokens + output_tokens
    return UsageMetadata(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total,
        thinking_tokens=thinking_tokens,
    )


def test_usd_cost_against_hand_calculation() -> None:
    """Reference row: 1000 input + 500 output on gemini-3-flash-preview.

    Hand calc against the May-2026 published rate ($0.50 / 1M input,
    $3.00 / 1M output): ``0.00050 * 1.0 + 0.00300 * 0.5 = 0.002000``.
    Quantized to six decimal places.
    """
    usage = _usage(input_tokens=1000, output_tokens=500)

    cost = usd_cost(usage, model="gemini-3-flash-preview")

    assert cost == Decimal("0.002000")


def test_usd_cost_zero_tokens_is_zero() -> None:
    """A zero-token usage row produces a zero-cost row, exact at six dp."""
    usage = _usage(input_tokens=0, output_tokens=0)

    cost = usd_cost(usage, model="gemini-3-flash-preview")

    assert cost == Decimal("0.000000")


def test_usd_cost_known_for_2_5_flash_fallback() -> None:
    """gemini-2.5-flash remains in PRICING as a documented fallback."""
    usage = _usage(input_tokens=1000, output_tokens=500)

    cost = usd_cost(usage, model="gemini-2.5-flash")

    assert cost == Decimal("0.001550")


def test_usd_cost_unknown_model_raises_typed_error() -> None:
    """An unknown model name fails loud with a typed error, not a default."""
    usage = _usage(input_tokens=10, output_tokens=10)

    with pytest.raises(UnknownPricingError):
        usd_cost(usage, model="not-a-model")


# Every model selectable via SDG_SKILL_VERTEX_MODEL must have a pricing
# entry, otherwise the cost-summary step in `sdg-skill demo` crashes with
# UnknownPricingError on the first emission. Adding a model = one entry
# in PRICING + one line in this list. Acceptance: positive cost.
@pytest.mark.parametrize(
    "model",
    [
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite",
        "gemini-3.1-pro-preview",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
    ],
)
def test_every_supported_model_has_pricing(model: str) -> None:
    usage = _usage(input_tokens=1000, output_tokens=500)

    cost = usd_cost(usage, model=model)

    assert cost > Decimal("0"), f"pricing missing for {model!r}"
