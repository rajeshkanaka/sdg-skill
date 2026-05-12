"""Per-completion USD cost helper.

Covers every model the runtime can select via ``SDG_SKILL_VERTEX_MODEL``
or the ``VertexClient`` ``model=`` kwarg. Rates are per-1k-token USD,
text-input tier (the only tier this project bills against — the prompt
is text, the response is text), Standard pricing (not Batch / Priority).

Source: https://ai.google.dev/gemini-api/docs/pricing (verified
2026-05-10). For the two ``gemini-2.5-pro`` and ``gemini-3.1-pro-preview``
models that publish tiered prices (≤200k vs >200k context), the entry
uses the cheaper ≤200k tier; runs that exceed 200k tokens will under-
report cost slightly. ``gemini-2.5-flash`` is kept for the existing
``preferred_model: gemini-2.5-flash`` references in tests / contracts.

The Google Cloud invoice remains the authoritative ledger; this module
produces a best-effort estimate for provenance. ``usd_cost`` never
blocks a run.

USD values are kept in :class:`decimal.Decimal` end-to-end; the
generator and provenance writer serialise them as strings when crossing
JSON boundaries to avoid binary-float drift.
"""

from __future__ import annotations

from decimal import Decimal

from sdg_skill.generator.llm_clients import UsageMetadata

__all__ = ["PRICING", "UnknownPricingError", "usd_cost"]


# Per-1k-token USD rates. Adding a model = one entry below + one entry
# in the parametrize list of tests/unit/test_pricing.py. Tiered models
# use the ≤200k-tokens tier (the demo never exceeds it; runs that do
# will under-report by ≤2x).
PRICING: dict[str, dict[str, Decimal]] = {
    # Gemini 3 family — global endpoint, preview but officially priced.
    "gemini-3-flash-preview": {
        "input_per_1k_usd": Decimal("0.00050"),
        "output_per_1k_usd": Decimal("0.00300"),
    },
    "gemini-3.1-flash-lite": {
        "input_per_1k_usd": Decimal("0.00025"),
        "output_per_1k_usd": Decimal("0.00150"),
    },
    "gemini-3.1-pro-preview": {
        "input_per_1k_usd": Decimal("0.00200"),  # ≤200k context tier
        "output_per_1k_usd": Decimal("0.01200"),
    },
    # Gemini 2.5 family — regional endpoints (e.g. us-central1).
    "gemini-2.5-flash": {
        "input_per_1k_usd": Decimal("0.00030"),
        "output_per_1k_usd": Decimal("0.00250"),
    },
    "gemini-2.5-pro": {
        "input_per_1k_usd": Decimal("0.00125"),  # ≤200k context tier
        "output_per_1k_usd": Decimal("0.01000"),
    },
    "gemini-2.5-flash-lite": {
        "input_per_1k_usd": Decimal("0.00010"),
        "output_per_1k_usd": Decimal("0.00040"),
    },
}

# Quantization step for the returned cost: six decimal places of USD
# (i.e. micro-dollar resolution). Six is enough headroom to keep the
# cents column meaningful even on tiny prompts.
_QUANTIZE = Decimal("0.000001")
_PER_1K = Decimal("1000")


class UnknownPricingError(LookupError):
    """Raised when the model name has no entry in :data:`PRICING`.

    The function fails loud rather than defaulting to zero so a typo in
    a model identifier never silently produces a free-looking run.
    """


def usd_cost(usage: UsageMetadata, model: str) -> Decimal:
    """Return the USD cost (Decimal, six decimal places) for one completion.

    The cost is computed as
    ``input_tokens / 1000 * input_per_1k + output_tokens / 1000 * output_per_1k``
    and then quantized to micro-dollar resolution. ``output_tokens`` is
    expected to already include any thinking tokens (per the
    :class:`UsageMetadata` contract).
    """
    rates = PRICING.get(model)
    if rates is None:
        raise UnknownPricingError(
            f"no pricing entry for model {model!r}; known models: {sorted(PRICING.keys())}"
        )

    input_cost = (Decimal(usage.input_tokens) / _PER_1K) * rates["input_per_1k_usd"]
    output_cost = (Decimal(usage.output_tokens) / _PER_1K) * rates["output_per_1k_usd"]
    total = input_cost + output_cost
    return total.quantize(_QUANTIZE)
