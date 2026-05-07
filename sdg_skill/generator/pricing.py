"""Per-completion USD cost helper.

The constants below cover the Phase-0 default model
``gemini-3-flash-preview`` and the GA fallback ``gemini-2.5-flash``.

Per-1k-token rates:

* ``gemini-3-flash-preview`` — preview model. The published price is not
  yet surfaced on the public Vertex pricing page; the rates below mirror
  ``gemini-2.5-flash`` so :func:`usd_cost` produces a credible estimate
  for provenance during the preview window. The figure is explicitly
  approximate and is replaced when Google publishes the official rate.
* ``gemini-2.5-flash`` — input ``$0.30`` per 1M tokens, output ``$2.50``
  per 1M tokens (output bills thinking tokens together with visible
  candidates).

The Google Cloud invoice is the authoritative ledger for billed amounts.
The result of :func:`usd_cost` is therefore explicitly *approximate* and
is written into provenance as a best-effort estimate. The function
never blocks a run.

USD values are kept in :class:`decimal.Decimal` end-to-end; the
generator and provenance writer must serialise them as strings when
crossing JSON boundaries to avoid the binary-float drift that would
otherwise hide pennies.
"""

from __future__ import annotations

from decimal import Decimal

from sdg_skill.generator.llm_clients import UsageMetadata

__all__ = ["PRICING", "UnknownPricingError", "usd_cost"]


# Per-1k-token USD costs. Approximate; the Google Cloud invoice is the
# authoritative ledger. This module produces a best-effort cost for
# provenance and never blocks a run.
#
# gemini-3-flash-preview is in preview at the time of writing; its public
# rate is unannounced. The placeholder below mirrors gemini-2.5-flash and
# is marked approximate in provenance via usd_cost_approximate=True.
PRICING: dict[str, dict[str, Decimal]] = {
    "gemini-3-flash-preview": {
        "input_per_1k_usd": Decimal("0.00030"),
        "output_per_1k_usd": Decimal("0.00250"),
    },
    "gemini-2.5-flash": {
        "input_per_1k_usd": Decimal("0.00030"),
        "output_per_1k_usd": Decimal("0.00250"),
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
            f"no pricing entry for model {model!r}; "
            f"known models: {sorted(PRICING.keys())}"
        )

    input_cost = (Decimal(usage.input_tokens) / _PER_1K) * rates["input_per_1k_usd"]
    output_cost = (Decimal(usage.output_tokens) / _PER_1K) * rates["output_per_1k_usd"]
    total = input_cost + output_cost
    return total.quantize(_QUANTIZE)
