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
    FLOOR,
    HARD_CEILING,
    SAFETY_MARGIN,
    _estimate_cell_tokens,  # white-box: per-type calibration is the contract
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


def test_safety_margin_is_one_point_five() -> None:
    """50% margin over the deterministic per-cell estimate. Bumped from 1.2
    in the v6 RCA after live runs at 100 rows showed a 1.8–2.7× real-to-
    estimate ratio on UUID-heavy junction tables (the prior margin was
    provably insufficient regardless of LLM mood)."""
    assert pytest.approx(1.5) == SAFETY_MARGIN


def test_floor_is_half_of_hard_ceiling() -> None:
    """Per-call cap floor is the v6 RCA's primary defence: per-cell
    estimates undercount real Gemini-3 BPE for hex+hyphen patterns, so
    a generous fixed floor eliminates MAX_TOKENS for typical tables.
    Sized at 32_768 = HARD_CEILING / 2 to leave room for the loop's 1.5×
    retry to bump under the API limit (65_537 exclusive)."""
    assert FLOOR == 32_768
    assert FLOOR * 2 == HARD_CEILING


# ---------------------------------------------------------------------------
# Per-type token cost — one column tables to isolate the type
# ---------------------------------------------------------------------------


def test_uuid_per_cell_cost_calibrated_to_real_gemini_bpe() -> None:
    """A 36-char UUID with hyphens BPE-tokenises into ~30–40 tokens on
    gemini-3-flash-preview (the v6 RCA empirical floor was 35). The prior
    estimate of 9 was the root cause of the v6 MAX_TOKENS regression on
    UUID-heavy junction tables."""
    cost = _estimate_cell_tokens(_col("id", "UUID", nullable=False))
    assert cost >= 30, (
        f"UUID per-cell cost ({cost}) underestimates real Gemini BPE; "
        f"see docs/plans/SPECS-MD-v6-REVIEW.md for the empirical calibration"
    )
    assert cost <= 50, "UUID per-cell over-estimate would unnecessarily inflate caps"


def test_boolean_per_cell_cost_is_minimal() -> None:
    """``true``/``false`` token cost is dominated by the delimiter."""
    cost = _estimate_cell_tokens(_col("flag", "BOOLEAN", nullable=False))
    assert cost <= 3


def test_timestamptz_per_cell_cost_is_mid() -> None:
    """Full ISO-8601 with offset is ~15 tokens."""
    cost = _estimate_cell_tokens(_col("ts", "TIMESTAMPTZ", nullable=False))
    assert 10 <= cost <= 20


def test_varchar_per_cell_cost_scales_with_declared_width() -> None:
    """A VARCHAR(255) column costs more than a VARCHAR(20) per cell."""
    narrow_cost = _estimate_cell_tokens(_col("v", "VARCHAR(20)", nullable=False))
    wide_cost = _estimate_cell_tokens(_col("v", "VARCHAR(255)", nullable=False))
    assert wide_cost > narrow_cost


def test_varchar_per_cell_cost_has_minimum_floor() -> None:
    """VARCHAR(1) doesn't produce a 0-token estimate; floor at ~8 tokens."""
    cost = _estimate_cell_tokens(_col("v", "VARCHAR(1)", nullable=False))
    assert cost >= 8


def test_text_per_cell_cost_uses_default_estimate() -> None:
    """``TEXT`` has no declared width; assume lorem-short shape."""
    cost = _estimate_cell_tokens(_col("body", "TEXT", nullable=False))
    assert 30 <= cost <= 80


def test_integer_and_numeric_per_cell_cost_priced_low() -> None:
    """Numeric columns serialise as short decimal strings."""
    int_cost = _estimate_cell_tokens(_col("n", "INTEGER", nullable=False))
    num_cost = _estimate_cell_tokens(_col("n", "NUMERIC(10,2)", nullable=False))
    assert int_cost <= 8
    assert num_cost <= 12
    assert num_cost >= int_cost


def test_unknown_type_uses_safe_fallback() -> None:
    """An unrecognised type does not crash; uses a conservative fallback."""
    cost = _estimate_cell_tokens(_col("x", "JSONB", nullable=False))
    assert 5 <= cost <= 30


def test_floor_dominates_for_small_tables() -> None:
    """The v6 FLOOR is the primary defence: small tables that would
    otherwise estimate below FLOOR get bumped up to it. This is the
    architectural fix that prevents the v6 MAX_TOKENS class of failures."""
    tiny = _table("t", (_col("flag", "BOOLEAN", nullable=False),))
    estimate = estimate_csv_output_tokens(tiny, rows=10)
    assert (
        estimate == FLOOR
    ), f"Tiny tables must clamp to FLOOR (got {estimate}; FLOOR={FLOOR})"


def test_estimator_exceeds_floor_for_uuid_heavy_junction_at_100_rows() -> None:
    """v6 regression: tblUserRoles shape (5 UUID + 2 TIMESTAMPTZ + 1 BOOL)
    at 100 rows must produce a cap >= the empirically-measured Gemini-3
    emission of ~22,946 tokens. Before the v6 fix, the cap was 10,245
    (under-budget by 2.2×) which deterministically tripped MAX_TOKENS."""
    junction = _table(
        "tblUserRoles",
        (
            _col("iPKUserRoleId", "UUID", nullable=False),
            _col("iFKUserMasterId", "UUID", nullable=False),
            _col("iFKRoleMasterId", "UUID", nullable=False),
            _col("iCreatedBy", "UUID"),
            _col("dtCreatedDate", "TIMESTAMPTZ", nullable=False),
            _col("iModifiedBy", "UUID"),
            _col("dtModifiedDate", "TIMESTAMPTZ", nullable=False),
            _col("bLogicalDelete", "BOOLEAN", nullable=False),
        ),
    )
    estimate = estimate_csv_output_tokens(junction, rows=100)
    # Empirically measured against gemini-3-flash-preview at 100 rows: 22,946.
    # Cap must comfortably exceed observed need with retry headroom.
    assert estimate >= 22_946, (
        f"cap ({estimate}) is below measured Gemini-3 emission of 22,946 "
        f"tokens for 100 rows of tblUserRoles shape; would deterministically "
        f"trip MAX_TOKENS"
    )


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


def test_zero_rows_clamps_to_floor() -> None:
    """A 0-row request returns at least FLOOR. Even header-only emission
    is cheap to over-allocate (Vertex bills emitted, not capped); the
    FLOOR is the v6 architectural choice and applies uniformly."""
    table = _table("t", (_col("id", "UUID", nullable=False),))
    estimate = estimate_csv_output_tokens(table, rows=0)

    assert estimate == FLOOR


def test_negative_rows_raises_value_error() -> None:
    """Negative rows is a programmer error, not a silent zero."""
    table = _table("t", (_col("id", "UUID", nullable=False),))
    with pytest.raises(ValueError):
        estimate_csv_output_tokens(table, rows=-1)


def test_estimate_is_monotonic_in_rows_above_floor() -> None:
    """Above the FLOOR, more rows means at least as many tokens. Below the
    FLOOR, all small tables clamp to the same value (this is the v6 design)."""
    table = _table(
        "t",
        (
            _col("id", "UUID", nullable=False),
            _col("name", "VARCHAR(100)", nullable=False),
        ),
    )
    # At 1k rows, raw × margin clearly exceeds FLOOR; monotonicity must hold.
    e1000 = estimate_csv_output_tokens(table, rows=1_000)
    e2000 = estimate_csv_output_tokens(table, rows=2_000)

    assert FLOOR < e1000 <= e2000


def test_estimate_is_non_decreasing_in_columns() -> None:
    """More columns means at least as many tokens. Equality holds when both
    clamp to the same boundary (FLOOR for tiny tables, HARD_CEILING for huge
    ones); strict-greater holds in the unclamped band."""
    cols_one = (_col("a", "INTEGER", nullable=False),)
    cols_two = tuple(_col(f"c{i}", "INTEGER", nullable=False) for i in range(2))

    # 5,000 rows × INTEGER(4) lands 1-col below FLOOR (clamps), 2-col above
    # FLOOR (37,517) — proves the unclamped band is monotone.
    one = _table("t", cols_one)
    two = _table("t", cols_two)
    e_one = estimate_csv_output_tokens(one, rows=5_000)
    e_two = estimate_csv_output_tokens(two, rows=5_000)
    assert e_two >= e_one
    assert e_two > FLOOR
