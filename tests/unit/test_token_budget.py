"""Unit tests for ``sdg_skill.generator.token_budget``.

The module sizes the per-table ``max_output_tokens`` cap that the
generator loop passes to the LLM client. The size is derived from the
parsed schema (column types) and the contract row count, which makes
the cap deterministic from project inputs rather than a hand-tuned
global default.

These tests pin:

* per-cell token estimates per SQL type family,
* CSV delimiter and header overhead,
* the 1.2× safety margin on the row-aggregate estimate,
* the hard ceiling at 65,536 so a runaway row count cannot request a
  multi-million-token output.

They are pure functions over frozen dataclasses; no I/O, no SDK mocks.
"""

from __future__ import annotations

import pytest

from sdg_skill.generator.token_budget import (
    HARD_CEILING,
    SAFETY_MARGIN,
    estimate_csv_output_tokens,
)
from sdg_skill.parser.types import Column, Table


def _table(name: str, columns: tuple[Column, ...]) -> Table:
    return Table(name=name, columns=columns)


def _col(name: str, sql_type: str, nullable: bool = True) -> Column:
    return Column(name=name, sql_type=sql_type, nullable=nullable)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


def test_hard_ceiling_is_65536() -> None:
    """Cap is sized so a wide schema cannot request a runaway output."""
    assert HARD_CEILING == 65_536


def test_safety_margin_is_one_point_two() -> None:
    """20% margin over the deterministic per-cell estimate."""
    assert pytest.approx(1.2) == SAFETY_MARGIN


# ---------------------------------------------------------------------------
# Per-type token cost — one column tables to isolate the type
# ---------------------------------------------------------------------------


def test_uuid_column_is_priced_low() -> None:
    """UUIDs are 36-char strings that tokenise into ~9 BPE tokens."""
    table = _table("t", (_col("id", "UUID", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=100)

    # 100 rows * (~9 tokens for UUID + 1 delimiter + small header overhead)
    # The exact number depends on the safety margin; pin a sensible band.
    assert 1_000 <= estimate <= 1_500


def test_boolean_column_is_priced_lowest() -> None:
    """``true``/``false`` token-cost is dominated by the delimiter."""
    table = _table("t", (_col("flag", "BOOLEAN", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=100)

    assert 250 <= estimate <= 600


def test_timestamptz_column_is_priced_mid() -> None:
    """Full ISO-8601 with offset is ~15 tokens; pin the range."""
    table = _table("t", (_col("ts", "TIMESTAMPTZ", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=100)

    assert 1_700 <= estimate <= 2_400


def test_varchar_estimate_scales_with_declared_width() -> None:
    """A VARCHAR(255) column outweighs a VARCHAR(20) at the same row count."""
    narrow = _table("t", (_col("v", "VARCHAR(20)", nullable=False),))
    wide = _table("t", (_col("v", "VARCHAR(255)", nullable=False),))

    narrow_est = estimate_csv_output_tokens(narrow, rows=100)
    wide_est = estimate_csv_output_tokens(wide, rows=100)

    assert wide_est > narrow_est, (
        f"VARCHAR(255) should cost more than VARCHAR(20) "
        f"(narrow={narrow_est}, wide={wide_est})"
    )


def test_varchar_has_minimum_floor() -> None:
    """VARCHAR(1) does not produce a 0-token estimate; floor at ~8 tokens."""
    table = _table("t", (_col("v", "VARCHAR(1)", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=100)

    # 100 rows * (>= 8 tokens) * 1.2 safety + header overhead — well above 100
    assert estimate >= 1_000


def test_text_column_uses_default_estimate() -> None:
    """``TEXT`` has no declared width; assume ~50 tokens (lorem-short shape)."""
    table = _table("t", (_col("body", "TEXT", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=100)

    assert 5_500 <= estimate <= 7_500


def test_integer_and_numeric_priced_low() -> None:
    """Numeric columns serialise as short decimal strings."""
    int_t = _table("t", (_col("n", "INTEGER", nullable=False),))
    num_t = _table("t", (_col("n", "NUMERIC(10,2)", nullable=False),))

    int_est = estimate_csv_output_tokens(int_t, rows=100)
    num_est = estimate_csv_output_tokens(num_t, rows=100)

    assert 400 <= int_est <= 900
    assert 600 <= num_est <= 1_300


def test_unknown_type_uses_safe_fallback() -> None:
    """An unrecognised type does not crash; uses a conservative fallback."""
    table = _table("t", (_col("x", "JSONB", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=10)

    # Fallback should produce a non-trivial estimate (> ~100 tokens for 10
    # rows) and stay well under the hard ceiling.
    assert 100 < estimate < HARD_CEILING


# ---------------------------------------------------------------------------
# Aggregation, overhead, ceiling
# ---------------------------------------------------------------------------


def test_full_table_includes_csv_overhead_and_safety_margin() -> None:
    """Estimate exceeds raw column-sum by at least the 1.2× safety margin."""
    table = _table(
        "tblProjects",
        (
            _col("iPKProjectId", "UUID", nullable=False),
            _col("iFKCustOrganizationId", "UUID", nullable=False),
            _col("strName", "VARCHAR(255)", nullable=False),
            _col("strDescription", "TEXT"),
            _col("strSiteAddressLine1", "VARCHAR(255)"),
            _col("strSiteAddressLine2", "VARCHAR(255)"),
            _col("strCity", "VARCHAR(100)"),
            _col("strCountry", "VARCHAR(100)"),
            _col("strPinCode", "VARCHAR(20)"),
            _col("strStatus", "VARCHAR(20)", nullable=False),
            _col("iCreatedBy", "UUID"),
            _col("dtCreatedDate", "TIMESTAMPTZ", nullable=False),
            _col("iModifiedBy", "UUID"),
            _col("dtModifiedDate", "TIMESTAMPTZ", nullable=False),
            _col("bLogicalDelete", "BOOLEAN", nullable=False),
        ),
    )

    estimate = estimate_csv_output_tokens(table, rows=100)

    # The live failure on Delta Astra at default 16,384 cap is the
    # canary. Confirm the per-table estimator would have asked for more.
    assert estimate > 16_384, (
        f"per-table estimate ({estimate}) should exceed the legacy 16,384 "
        f"static default; this is the bug Phase G fixes"
    )
    assert estimate <= HARD_CEILING


def test_estimate_caps_at_hard_ceiling() -> None:
    """A 10K-row run on a wide table cannot request a multi-million cap."""
    table = _table(
        "wide",
        tuple(_col(f"c{i}", "TEXT") for i in range(20)),
    )
    estimate = estimate_csv_output_tokens(table, rows=10_000)

    assert estimate == HARD_CEILING


def test_zero_rows_returns_minimum_viable_cap() -> None:
    """A 0-row request still pays for header + a small floor."""
    table = _table("t", (_col("id", "UUID", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=0)

    # Must be small but non-zero — the model still emits the header line.
    assert 0 < estimate < 200


def test_negative_rows_raises_value_error() -> None:
    """Negative rows is a programmer error, not a silent zero."""
    table = _table("t", (_col("id", "UUID", nullable=False),))
    with pytest.raises(ValueError):
        estimate_csv_output_tokens(table, rows=-1)


def test_estimate_is_monotonic_in_rows() -> None:
    """More rows means at least as many tokens, never fewer."""
    table = _table(
        "t",
        (
            _col("id", "UUID", nullable=False),
            _col("name", "VARCHAR(100)", nullable=False),
        ),
    )
    e10 = estimate_csv_output_tokens(table, rows=10)
    e100 = estimate_csv_output_tokens(table, rows=100)
    e1000 = estimate_csv_output_tokens(table, rows=1_000)

    assert e10 < e100 < e1000


def test_estimate_is_monotonic_in_columns() -> None:
    """More columns means at least as many tokens."""
    one_col = _table("t", (_col("a", "VARCHAR(50)"),))
    two_cols = _table(
        "t",
        (_col("a", "VARCHAR(50)"), _col("b", "VARCHAR(50)")),
    )

    assert estimate_csv_output_tokens(two_cols, rows=100) > estimate_csv_output_tokens(
        one_col, rows=100
    )
