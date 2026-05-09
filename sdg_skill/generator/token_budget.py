"""Per-table output-token budgeting.

The generator loop derives the LLM's ``max_output_tokens`` cap from the
parsed schema and the contract row count rather than a hand-tuned
global default. This makes the cap deterministic from the project's
own inputs:

* the SQL types in :class:`sdg_skill.parser.types.Table.columns`,
* the row count carried in the rendered ``skills.md`` (or supplied
  explicitly by the loop).

Estimates are intentionally conservative — a 1.2× safety margin is
applied to the deterministic per-cell sum so that a slightly verbose
LLM response does not trip ``MAX_TOKENS``. A hard ceiling of
:data:`HARD_CEILING` (65,536) prevents a runaway row count from
requesting a multi-million-token output.

The module is pure: no I/O, no SDK calls, no dependency on the LLM
client. It is unit-tested in isolation under
``tests/unit/test_token_budget.py``.
"""

from __future__ import annotations

import re

from sdg_skill.parser.types import Column, Table

__all__ = [
    "HARD_CEILING",
    "SAFETY_MARGIN",
    "estimate_csv_output_tokens",
]

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------

#: Upper bound on any single per-table cap. Sized to comfortably cover the
#: widest table at a realistic row count without leaving room for a runaway
#: prompt regression to spend a multi-million-token output.
HARD_CEILING: int = 65_536

#: Multiplicative margin applied to the deterministic per-cell sum so that a
#: slightly verbose LLM response (e.g. extra whitespace, longer strings) does
#: not trip ``MAX_TOKENS`` exactly at the boundary.
SAFETY_MARGIN: float = 1.2

# ---------------------------------------------------------------------------
# Per-type token cost
# ---------------------------------------------------------------------------

# Estimates are calibrated for Gemini's BPE-style tokenizer. Numbers err on
# the side of "slightly too high" — undercounting causes MAX_TOKENS in
# production; overcounting just widens the cap (the SDK only charges for
# emitted tokens).
_UUID_TOKENS: int = 9  # 36-char UUID in BPE tokenises to ~9 tokens.
_BOOLEAN_TOKENS: int = 2  # "true" / "false".
_TIMESTAMPTZ_TOKENS: int = 15  # ISO-8601 with timezone offset.
_INTEGER_TOKENS: int = 4  # signed decimal up to ~10 digits.
_NUMERIC_TOKENS: int = 7  # decimal with fractional part.
_TEXT_TOKENS: int = 50  # unbounded TEXT — assume lorem-short shape.
_VARCHAR_FLOOR_TOKENS: int = 8  # VARCHAR(N) with tiny N still costs at least this.
_FALLBACK_TOKENS: int = 16  # JSONB / unrecognised types — safe-ish midpoint.

# CSV mechanics
_DELIMITER_TOKENS_PER_CELL: int = 1  # comma + occasional quote.
_HEADER_BASE_TOKENS: int = 5  # ```csv table=<name>``` opening fence + closing.
_HEADER_TOKENS_PER_COLUMN: int = 4  # column name + comma.
_FLOOR_TOKENS: int = 32  # absolute minimum cap; even an empty CSV pays this.

# ---------------------------------------------------------------------------
# SQL-type recognisers
# ---------------------------------------------------------------------------

_VARCHAR_RE = re.compile(r"^VARCHAR\s*\(\s*(\d+)\s*\)\s*$", re.IGNORECASE)
_NUMERIC_RE = re.compile(r"^(NUMERIC|DECIMAL)\s*(\(.*\))?\s*$", re.IGNORECASE)
_INTEGER_TYPES = frozenset(
    {
        "INTEGER",
        "INT",
        "INT2",
        "INT4",
        "INT8",
        "BIGINT",
        "SMALLINT",
        "SERIAL",
        "BIGSERIAL",
        "SMALLSERIAL",
    }
)


def _estimate_cell_tokens(column: Column) -> int:
    """Per-row token cost for one column's emitted value.

    The lookup is keyed on ``column.sql_type`` (case-insensitive). Every
    branch returns a positive integer; an unrecognised SQL type falls
    through to :data:`_FALLBACK_TOKENS` rather than raising, so adding a
    new dialect type does not crash the generator on its first run.
    """
    sql_type = (column.sql_type or "").strip().upper()

    if sql_type == "UUID":
        return _UUID_TOKENS
    if sql_type == "BOOLEAN" or sql_type == "BOOL":
        return _BOOLEAN_TOKENS
    if sql_type in {"TIMESTAMPTZ", "TIMESTAMP", "TIMESTAMP WITH TIME ZONE"}:
        return _TIMESTAMPTZ_TOKENS
    if sql_type in {"DATE", "TIME"}:
        return 8
    if sql_type in _INTEGER_TYPES:
        return _INTEGER_TOKENS
    if _NUMERIC_RE.match(sql_type):
        return _NUMERIC_TOKENS
    if sql_type in {"REAL", "DOUBLE PRECISION", "FLOAT", "FLOAT4", "FLOAT8"}:
        return _NUMERIC_TOKENS

    match = _VARCHAR_RE.match(sql_type)
    if match:
        declared = int(match.group(1))
        # Roughly one token per 4 characters (BPE), but never below the
        # floor — even VARCHAR(1) pays the per-cell delimiter overhead and
        # whatever the tokenizer charges for tiny strings.
        return max(declared // 4, _VARCHAR_FLOOR_TOKENS)
    if (
        sql_type == "TEXT"
        or sql_type.startswith("CHAR(")
        or sql_type.startswith("CHARACTER")
    ):
        return _TEXT_TOKENS

    return _FALLBACK_TOKENS


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def estimate_csv_output_tokens(table: Table, rows: int) -> int:
    """Per-table cap on ``max_output_tokens`` for a CSV emission.

    Args:
        table: Parsed table — column types and arity are read from
            ``table.columns``.
        rows: Number of rows the contract asks for. Must be ``>= 0``.

    Returns:
        A token count, rounded up, capped at :data:`HARD_CEILING`.

    Raises:
        ValueError: ``rows`` is negative.
    """
    if rows < 0:
        raise ValueError(f"rows must be >= 0, got {rows}")

    columns = table.columns
    per_row_cells = sum(_estimate_cell_tokens(c) for c in columns)
    per_row_delimiters = len(columns) * _DELIMITER_TOKENS_PER_CELL
    per_row = per_row_cells + per_row_delimiters

    header = _HEADER_BASE_TOKENS + len(columns) * _HEADER_TOKENS_PER_COLUMN

    raw = rows * per_row + header
    with_margin = int(raw * SAFETY_MARGIN) + 1  # ceil bias; never lose a token

    return max(_FLOOR_TOKENS, min(with_margin, HARD_CEILING))
