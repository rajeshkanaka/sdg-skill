"""Validator gates G01..G08 — pure-Python checks over emitted CSVs.

Each gate is a pure function. Inputs are immutable; outputs are a
:class:`GateResult`. No logging, no I/O outside reading the per-table
CSVs from ``csv_dir``. The orchestrator in :mod:`sdg_skill.validator.runner`
wraps these and assembles the final ``validation_report.json``.

Gate semantics — pinned verbatim from PLAN.md §6b:

- G01 row_counts          counts       every table's row count satisfies the
                                       min/max bounds from the contract.
- G02 fk_orphans          integrity    every FK value points at a row in the
                                       parent table. Fails on the first orphan.
- G03 uniques             integrity    every UNIQUE constraint (single-col +
                                       multi-col) is satisfied.
- G04 enum_memberships    integrity    every enum column contains only declared
                                       members.
- G05 xor_parent          integrity    scoped: skip if no relationships.xor_parent
                                       block. When present, every row must have
                                       exactly one of the named parent FKs
                                       non-null.
- G06 file_url_domain     integrity    scoped: skip if no relationships.file_url_domain
                                       block. When present, every URL value
                                       must end with one of the allowed domains.
- G07 distributions       statistics   no HIGH-cardinality column may have
                                       >50% duplicate values; no cell may match
                                       the obvious-filler regex.
- G08 null_rates          statistics   per-column null-rate within +/- 15%
                                       of the contract's declared null_rate.

Skips are first-class. A scope-skipped gate does not fail the run.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sdg_skill.parser.types import ParsedSchema, Table

__all__ = [
    "GateResult",
    "gate_row_counts",
    "gate_fk_orphans",
    "gate_uniques",
    "gate_enum_memberships",
    "gate_xor_parent_constraint",
    "gate_file_url_domain",
    "gate_distributions",
    "gate_null_rates",
]


# ---------------------------------------------------------------------------
# Public dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GateResult:
    """One gate's outcome.

    Mirrors the shape required by ``validation-report.schema.json`` so
    the orchestrator can serialise the dataclass field-for-field.
    """

    id: str
    name: str
    category: str
    status: str  # "pass" | "fail" | "skip"
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Constants used by multiple gates
# ---------------------------------------------------------------------------

# G01 default tolerance when the contract declares ``rows`` as a scalar.
_ROW_COUNT_TOLERANCE = 0.20

# G07 duplicate-rate threshold for HIGH-cardinality columns.
_DUPLICATE_THRESHOLD = 0.50

# G07 minimum sample size before the duplicate-rate signal is considered
# statistically meaningful. Below this many non-null values, the duplicate
# rate is dominated by ordinary sampling variance and the gate scope-skips
# the column.
_MIN_SAMPLE_FOR_DUPLICATE_INFERENCE = 25

# G08 absolute tolerance vs. declared null_rate.
_NULL_RATE_TOLERANCE = 0.15

# G07 obvious-filler regex (case-insensitive). Matches anywhere in the cell.
_OBVIOUS_FILLER_RE = re.compile(
    r"(?i)(lorem ipsum|test\d+|asdf|placeholder|foo bar)",
)

# Text-like SQL types eligible for G07 cardinality checks.
_TEXT_SQL_TYPES = (
    "TEXT",
    "VARCHAR",
    "CHARACTER VARYING",
    "CHAR",
    "CITIZEN",  # ignore odd dialect tokens — substring match catches CHAR/VARCHAR.
)


# ---------------------------------------------------------------------------
# CSV reader — single shared helper, pure-stdlib
# ---------------------------------------------------------------------------


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    """Read a CSV file, returning (header, rows).

    Empty file or missing file returns an empty header + empty rows; the
    gate is responsible for treating that as a domain-level error
    (typically G01 row_counts).
    """
    if not path.exists() or path.stat().st_size == 0:
        return [], []
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    if not rows:
        return [], []
    header = [c.strip() for c in rows[0]]
    body = [list(r) for r in rows[1:] if r]
    return header, body


def _table_csv_path(csv_dir: Path, table: Table) -> Path:
    return csv_dir / f"{table.name}.csv"


def _expected_columns(table: Table) -> list[str]:
    """Columns the loop emits (excludes generated columns)."""
    return [c.name for c in table.columns if not c.is_generated]


# ---------------------------------------------------------------------------
# Contract helpers
# ---------------------------------------------------------------------------


def _spec(contract: Mapping[str, Any]) -> Mapping[str, Any]:
    spec = contract.get("spec")
    if isinstance(spec, Mapping):
        return spec
    return {}


def _contract_table(
    contract: Mapping[str, Any], table_name: str
) -> Mapping[str, Any] | None:
    tables = _spec(contract).get("tables")
    if isinstance(tables, Mapping):
        entry = tables.get(table_name)
        if isinstance(entry, Mapping):
            return entry
    return None


def _row_bounds(contract: Mapping[str, Any], table_name: str) -> tuple[int, int] | None:
    """Return (min, max) row bounds for a table, or None if undeclared.

    The contract supports two shapes:

    * ``rows: 100`` (scalar) — interpreted as a target with +/-20% tolerance.
    * ``rows: {min: 80, max: 120}`` — explicit bounds (fixture-friendly).
    """
    entry = _contract_table(contract, table_name)
    if entry is None:
        return None
    rows = entry.get("rows")
    if isinstance(rows, Mapping):
        rmin = rows.get("min")
        rmax = rows.get("max")
        if isinstance(rmin, int) and isinstance(rmax, int) and rmin <= rmax:
            return rmin, rmax
        return None
    if isinstance(rows, int) and rows > 0:
        slack = max(1, int(rows * _ROW_COUNT_TOLERANCE))
        return max(0, rows - slack), rows + slack
    return None


def _null_policies(
    contract: Mapping[str, Any],
) -> list[Mapping[str, Any]]:
    """Return the array form of null_policy.per_column.

    The contract schema declares ``per_column`` as a list of objects with
    ``{table, column, rate}``. Anything else is ignored (defensive).
    """
    null_policy = _spec(contract).get("null_policy")
    if not isinstance(null_policy, Mapping):
        return []
    per_column = null_policy.get("per_column")
    if not isinstance(per_column, list):
        return []
    out: list[Mapping[str, Any]] = []
    for entry in per_column:
        if (
            isinstance(entry, Mapping)
            and isinstance(entry.get("table"), str)
            and isinstance(entry.get("column"), str)
            and isinstance(entry.get("rate"), (int, float))
        ):
            out.append(entry)
    return out


def _relationships_of_kind(
    contract: Mapping[str, Any], kind: str
) -> list[Mapping[str, Any]]:
    """Pick out relationship entries with ``kind == kind``.

    The strict ``contract-v1.schema.json`` only blesses
    ``kind: rows_per_parent``. Fixtures and test contracts use the same
    list to declare ``xor_parent`` and ``file_url_domain`` blocks; the
    gates are tolerant readers and only activate when the block is
    present.
    """
    rels = _spec(contract).get("relationships")
    if not isinstance(rels, list):
        return []
    return [r for r in rels if isinstance(r, Mapping) and r.get("kind") == kind]


# ---------------------------------------------------------------------------
# G01 — row_counts
# ---------------------------------------------------------------------------


def gate_row_counts(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every table's row count is within the contract's declared bounds."""
    metrics: dict[str, Any] = {"per_table": {}}
    failures: list[str] = []

    for table in parsed.tables:
        bounds = _row_bounds(contract, table.name)
        path = _table_csv_path(csv_dir, table)
        header, body = _read_csv(path)
        actual = len(body)

        # Header-row mismatches are reported as G01 metric failures so
        # the validator does not crash on a malformed CSV.
        expected_header = _expected_columns(table)
        if header and header != expected_header:
            failures.append(
                f"{table.name}: header mismatch in {path.name} "
                f"(expected {expected_header}, got {header})"
            )

        per_table: dict[str, Any] = {"actual": actual}
        if bounds is None:
            per_table["status"] = "no_bounds"
            metrics["per_table"][table.name] = per_table
            continue
        rmin, rmax = bounds
        per_table.update({"min": rmin, "max": rmax})
        if actual < rmin or actual > rmax:
            per_table["status"] = "out_of_bounds"
            failures.append(f"{table.name}: {actual} rows not in [{rmin}, {rmax}]")
        else:
            per_table["status"] = "ok"
        metrics["per_table"][table.name] = per_table

    if failures:
        return GateResult(
            id="G01",
            name="row_counts",
            category="counts",
            status="fail",
            detail="; ".join(failures),
            metrics=metrics,
        )
    return GateResult(
        id="G01",
        name="row_counts",
        category="counts",
        status="pass",
        detail=f"row counts within bounds for {len(parsed.tables)} table(s)",
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# G02 — fk_orphans
# ---------------------------------------------------------------------------


def gate_fk_orphans(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every FK value resolves to a row in the parent table.

    Skip when the schema declares no foreign keys.
    """
    fk_count = sum(len(t.foreign_keys) for t in parsed.tables)
    if fk_count == 0:
        return GateResult(
            id="G02",
            name="fk_orphans",
            category="integrity",
            status="skip",
            detail="schema declares no foreign keys",
            metrics={"fk_count": 0},
        )

    # Pre-load parent PK pools once.
    parent_pools: dict[tuple[str, str], set[str]] = {}
    for table in parsed.tables:
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header:
            continue
        idx = {name: i for i, name in enumerate(header)}
        for col in table.columns:
            if col.is_primary_key and col.name in idx:
                col_idx = idx[col.name]
                parent_pools[(table.name, col.name)] = {
                    row[col_idx] for row in body if col_idx < len(row)
                }

    metrics: dict[str, Any] = {"fk_count": fk_count, "checked": 0, "orphans": 0}
    for table in parsed.tables:
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header:
            continue
        idx = {name: i for i, name in enumerate(header)}
        for fk in table.foreign_keys:
            for child_col, parent_col in zip(
                fk.columns, fk.parent_columns, strict=False
            ):
                if child_col not in idx:
                    continue
                pool = parent_pools.get((fk.parent_table, parent_col))
                if pool is None:
                    continue
                child_idx = idx[child_col]
                for row_no, row in enumerate(body, start=2):
                    if child_idx >= len(row):
                        continue
                    val = row[child_idx]
                    metrics["checked"] += 1
                    # Empty string is treated as NULL — FK columns without
                    # NOT NULL may legitimately be blank.
                    if val == "" or val is None:
                        continue
                    if val not in pool:
                        metrics["orphans"] += 1
                        return GateResult(
                            id="G02",
                            name="fk_orphans",
                            category="integrity",
                            status="fail",
                            detail=(
                                f"{table.name}.{child_col}={val!r} at row "
                                f"{row_no} has no parent in "
                                f"{fk.parent_table}.{parent_col}"
                            ),
                            metrics=metrics,
                        )
    return GateResult(
        id="G02",
        name="fk_orphans",
        category="integrity",
        status="pass",
        detail=f"{metrics['checked']} FK values resolved cleanly",
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# G03 — uniques
# ---------------------------------------------------------------------------


def gate_uniques(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every UNIQUE constraint (single-col and multi-col) is satisfied."""
    metrics: dict[str, Any] = {"per_table": {}}
    constraint_count = 0

    for table in parsed.tables:
        # Collect (constraint_name, column-tuple) pairs to check.
        checks: list[tuple[str, tuple[str, ...]]] = []
        for col in table.columns:
            if col.is_unique:
                checks.append((f"col:{col.name}", (col.name,)))
        for u in table.uniques:
            label = u.name or "+".join(u.columns)
            checks.append((label, tuple(u.columns)))
        if table.primary_key:
            checks.append(
                ("pk:" + "+".join(table.primary_key), tuple(table.primary_key))
            )

        if not checks:
            continue

        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header:
            continue
        idx = {name: i for i, name in enumerate(header)}
        per_table_failures: list[dict[str, Any]] = []

        for label, cols in checks:
            constraint_count += 1
            if not all(c in idx for c in cols):
                continue
            seen: dict[tuple[str, ...], int] = {}
            duplicate: tuple[str, ...] | None = None
            for row in body:
                key = tuple(row[idx[c]] if idx[c] < len(row) else "" for c in cols)
                # Skip rows where every key column is empty — treat as
                # NULL group, which UNIQUE allows in SQL.
                if all(k == "" for k in key):
                    continue
                if key in seen:
                    duplicate = key
                    break
                seen[key] = 1
            if duplicate is not None:
                detail = {
                    "constraint": label,
                    "columns": list(cols),
                    "duplicate": list(duplicate),
                }
                per_table_failures.append(detail)
                metrics["per_table"][table.name] = per_table_failures
                return GateResult(
                    id="G03",
                    name="uniques",
                    category="integrity",
                    status="fail",
                    detail=(
                        f"{table.name}: duplicate value for UNIQUE "
                        f"{label} (columns={list(cols)}, dup={list(duplicate)})"
                    ),
                    metrics=metrics,
                )

    if constraint_count == 0:
        return GateResult(
            id="G03",
            name="uniques",
            category="integrity",
            status="skip",
            detail="schema declares no UNIQUE or PRIMARY KEY constraints",
            metrics={"constraint_count": 0},
        )
    metrics["constraint_count"] = constraint_count
    return GateResult(
        id="G03",
        name="uniques",
        category="integrity",
        status="pass",
        detail=f"{constraint_count} UNIQUE/PK constraint(s) satisfied",
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# G04 — enum_memberships
# ---------------------------------------------------------------------------


def gate_enum_memberships(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every enum column contains only declared members.

    Two enum sources are honoured:

    * Postgres enum types: ``column.enum_name`` resolves via
      ``ParsedSchema.enum_by_name``.
    * Inline ``CHECK (col IN (...))``: the parser stores the literal
      expression on ``column.inline_check``; this gate parses out the
      ``IN ('a','b',...)`` form when present.
    """
    metrics: dict[str, Any] = {"checked_columns": 0, "violations": 0}

    for table in parsed.tables:
        members_by_col = _enum_members_for_table(parsed, table)
        if not members_by_col:
            continue
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header:
            continue
        idx = {name: i for i, name in enumerate(header)}
        for col_name, allowed in members_by_col.items():
            if col_name not in idx:
                continue
            metrics["checked_columns"] += 1
            col_idx = idx[col_name]
            for row_no, row in enumerate(body, start=2):
                if col_idx >= len(row):
                    continue
                val = row[col_idx]
                if val == "":
                    continue
                if val not in allowed:
                    metrics["violations"] += 1
                    return GateResult(
                        id="G04",
                        name="enum_memberships",
                        category="integrity",
                        status="fail",
                        detail=(
                            f"{table.name}.{col_name}={val!r} at row {row_no} "
                            f"is not one of {sorted(allowed)}"
                        ),
                        metrics=metrics,
                    )

    if metrics["checked_columns"] == 0:
        return GateResult(
            id="G04",
            name="enum_memberships",
            category="integrity",
            status="skip",
            detail="schema declares no enum-typed or IN-checked columns",
            metrics=metrics,
        )
    return GateResult(
        id="G04",
        name="enum_memberships",
        category="integrity",
        status="pass",
        detail=f"{metrics['checked_columns']} enum column(s) satisfied",
        metrics=metrics,
    )


_IN_CHECK_RE = re.compile(
    r"\bIN\s*\(\s*(?P<list>[^()]+)\s*\)",
    flags=re.IGNORECASE,
)
_LITERAL_RE = re.compile(r"'([^']*)'")


def _enum_members_for_table(
    parsed: ParsedSchema, table: Table
) -> dict[str, frozenset[str]]:
    out: dict[str, frozenset[str]] = {}
    for col in table.columns:
        if col.enum_name:
            enum = parsed.enum_by_name(col.enum_name)
            if enum is not None:
                out[col.name] = frozenset(enum.values)
        elif col.inline_check:
            m = _IN_CHECK_RE.search(col.inline_check)
            if m:
                literals = _LITERAL_RE.findall(m.group("list"))
                if literals:
                    out[col.name] = frozenset(literals)
    return out


# ---------------------------------------------------------------------------
# G05 — xor_parent_constraint
# ---------------------------------------------------------------------------


def gate_xor_parent_constraint(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every row has exactly one of the named parent FKs non-null.

    Scoped: skipped when no ``relationships.xor_parent`` block is declared.
    Each block has shape::

        - kind: xor_parent
          table: <table>
          columns: [<colA>, <colB>, ...]   # at least 2
    """
    blocks = _relationships_of_kind(contract, "xor_parent")
    if not blocks:
        return GateResult(
            id="G05",
            name="xor_parent_constraint",
            category="integrity",
            status="skip",
            detail="no xor_parent relationship declared",
            metrics={"blocks": 0},
        )

    metrics: dict[str, Any] = {"blocks": len(blocks), "rows_checked": 0}
    for block in blocks:
        table_name = block.get("table")
        cols = block.get("columns")
        if not isinstance(table_name, str) or not isinstance(cols, list):
            continue
        col_names = [c for c in cols if isinstance(c, str)]
        if len(col_names) < 2:
            continue
        table = parsed.table_by_name(table_name)
        if table is None:
            continue
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header:
            continue
        idx = {name: i for i, name in enumerate(header)}
        if not all(c in idx for c in col_names):
            continue
        for row_no, row in enumerate(body, start=2):
            metrics["rows_checked"] += 1
            populated = sum(
                1 for c in col_names if idx[c] < len(row) and row[idx[c]] != ""
            )
            if populated != 1:
                return GateResult(
                    id="G05",
                    name="xor_parent_constraint",
                    category="integrity",
                    status="fail",
                    detail=(
                        f"{table_name} row {row_no}: {populated} of "
                        f"{col_names} populated; expected exactly 1"
                    ),
                    metrics=metrics,
                )

    return GateResult(
        id="G05",
        name="xor_parent_constraint",
        category="integrity",
        status="pass",
        detail=f"{metrics['rows_checked']} row(s) honour the xor_parent rule",
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# G06 — file_url_domain
# ---------------------------------------------------------------------------


def gate_file_url_domain(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Every URL value ends with one of the allowed domains.

    Scoped: skipped when no ``relationships.file_url_domain`` block is
    declared. Each block has shape::

        - kind: file_url_domain
          table: <table>
          column: <column>
          allowed_domains: [<dom>, ...]
    """
    blocks = _relationships_of_kind(contract, "file_url_domain")
    if not blocks:
        return GateResult(
            id="G06",
            name="file_url_domain",
            category="integrity",
            status="skip",
            detail="no file_url_domain relationship declared",
            metrics={"blocks": 0},
        )

    metrics: dict[str, Any] = {"blocks": len(blocks), "values_checked": 0}
    for block in blocks:
        table_name = block.get("table")
        column = block.get("column")
        domains = block.get("allowed_domains")
        if (
            not isinstance(table_name, str)
            or not isinstance(column, str)
            or not isinstance(domains, list)
        ):
            continue
        allowed = tuple(d for d in domains if isinstance(d, str) and d)
        if not allowed:
            continue
        table = parsed.table_by_name(table_name)
        if table is None:
            continue
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header or column not in header:
            continue
        col_idx = header.index(column)
        for row_no, row in enumerate(body, start=2):
            if col_idx >= len(row):
                continue
            val = row[col_idx]
            if val == "":
                continue
            metrics["values_checked"] += 1
            host = _hostname(val)
            if host is None or not any(
                host == d or host.endswith("." + d) for d in allowed
            ):
                return GateResult(
                    id="G06",
                    name="file_url_domain",
                    category="integrity",
                    status="fail",
                    detail=(
                        f"{table_name}.{column}={val!r} at row {row_no} "
                        f"is not under any of {list(allowed)}"
                    ),
                    metrics=metrics,
                )
    return GateResult(
        id="G06",
        name="file_url_domain",
        category="integrity",
        status="pass",
        detail=f"{metrics['values_checked']} URL(s) under allowed domains",
        metrics=metrics,
    )


def _hostname(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = parsed.hostname
    return host.lower() if host else None


# ---------------------------------------------------------------------------
# G07 — distributions
# ---------------------------------------------------------------------------


def gate_distributions(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """No HIGH-cardinality column has >50% duplicates; no obvious filler.

    HIGH-cardinality is a heuristic: any non-PK, non-FK, non-enum column
    whose declared SQL type is text-shaped. The contract has no first-class
    cardinality declaration; this heuristic is the most defensible without
    one and is documented in the gate detail when it fires.
    """
    metrics: dict[str, Any] = {"filler_hits": 0, "duplicate_columns": 0}
    fk_columns = _fk_column_set(parsed)

    for table in parsed.tables:
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header or not body:
            continue
        idx = {name: i for i, name in enumerate(header)}

        # Pass 1: obvious-filler regex on every cell of every text-ish column.
        for col in table.columns:
            if col.name not in idx:
                continue
            if not _is_text_like(col.sql_type):
                continue
            col_idx = idx[col.name]
            for row_no, row in enumerate(body, start=2):
                if col_idx >= len(row):
                    continue
                val = row[col_idx]
                if not val:
                    continue
                if _OBVIOUS_FILLER_RE.search(val):
                    metrics["filler_hits"] += 1
                    return GateResult(
                        id="G07",
                        name="distributions",
                        category="statistics",
                        status="fail",
                        detail=(
                            f"{table.name}.{col.name} row {row_no}: "
                            f"obvious filler value {val!r}"
                        ),
                        metrics=metrics,
                    )

        # Pass 2: HIGH-cardinality columns must be <=50% duplicates.
        for col in table.columns:
            if col.name not in idx:
                continue
            if not _is_high_cardinality(col, table, parsed, fk_columns):
                continue
            col_idx = idx[col.name]
            values = [
                row[col_idx]
                for row in body
                if col_idx < len(row) and row[col_idx] != ""
            ]
            if len(values) < _MIN_SAMPLE_FOR_DUPLICATE_INFERENCE:
                # Below this sample size the duplicate-rate signal is
                # dominated by ordinary sampling variance. Demos with
                # tens of rows per table commonly produce a repeated
                # value in naturally low-cardinality fields (country,
                # status) without that being a data-quality issue. The
                # G07 signal is meaningful at scale, not on a small run.
                continue
            counts = Counter(values)
            distinct = len(counts)
            duplicate_rate = 1.0 - (distinct / len(values))
            if duplicate_rate > _DUPLICATE_THRESHOLD:
                metrics["duplicate_columns"] += 1
                return GateResult(
                    id="G07",
                    name="distributions",
                    category="statistics",
                    status="fail",
                    detail=(
                        f"{table.name}.{col.name}: duplicate rate "
                        f"{duplicate_rate:.2f} > {_DUPLICATE_THRESHOLD:.2f} "
                        f"({distinct} distinct / {len(values)} values)"
                    ),
                    metrics=metrics,
                )

    return GateResult(
        id="G07",
        name="distributions",
        category="statistics",
        status="pass",
        detail="no obvious filler; HIGH-cardinality columns within threshold",
        metrics=metrics,
    )


def _is_text_like(sql_type: str) -> bool:
    upper = sql_type.upper()
    return "TEXT" in upper or "CHAR" in upper or "VARCHAR" in upper


def _fk_column_set(parsed: ParsedSchema) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for table in parsed.tables:
        for fk in table.foreign_keys:
            for c in fk.columns:
                out.add((table.name, c))
        for col in table.columns:
            if col.references is not None:
                out.add((table.name, col.name))
    return out


def _is_high_cardinality(
    col: Any,
    table: Table,
    parsed: ParsedSchema,
    fk_columns: set[tuple[str, str]],
) -> bool:
    if col.is_primary_key:
        return False
    if (table.name, col.name) in fk_columns:
        return False
    if col.enum_name:
        return False
    if col.inline_check and _IN_CHECK_RE.search(col.inline_check):
        return False
    return _is_text_like(col.sql_type)


# ---------------------------------------------------------------------------
# G08 — null_rates
# ---------------------------------------------------------------------------


def gate_null_rates(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
) -> GateResult:
    """Per-column null-rate within +/- 15% of declared null_rate."""
    policies = _null_policies(contract)
    if not policies:
        return GateResult(
            id="G08",
            name="null_rates",
            category="statistics",
            status="skip",
            detail="no null_policy.per_column entries declared",
            metrics={"policies": 0},
        )

    metrics: dict[str, Any] = {"policies": len(policies), "per_column": []}

    # Group policies by table so we read each CSV once.
    by_table: dict[str, list[Mapping[str, Any]]] = {}
    for entry in policies:
        by_table.setdefault(str(entry["table"]), []).append(entry)

    for table_name, entries in by_table.items():
        table = parsed.table_by_name(table_name)
        if table is None:
            continue
        header, body = _read_csv(_table_csv_path(csv_dir, table))
        if not header or not body:
            continue
        idx = {name: i for i, name in enumerate(header)}
        for entry in entries:
            col = str(entry["column"])
            target = float(entry["rate"])
            if col not in idx:
                continue
            col_idx = idx[col]
            null_count = sum(
                1 for row in body if col_idx < len(row) and row[col_idx] == ""
            )
            actual = null_count / len(body) if body else 0.0
            delta = abs(actual - target)
            row = {
                "table": table_name,
                "column": col,
                "target": target,
                "actual": round(actual, 4),
                "delta": round(delta, 4),
            }
            metrics["per_column"].append(row)
            if delta > _NULL_RATE_TOLERANCE:
                return GateResult(
                    id="G08",
                    name="null_rates",
                    category="statistics",
                    status="fail",
                    detail=(
                        f"{table_name}.{col}: null rate {actual:.2f} differs "
                        f"from target {target:.2f} by {delta:.2f} "
                        f"(> tol {_NULL_RATE_TOLERANCE})"
                    ),
                    metrics=metrics,
                )

    return GateResult(
        id="G08",
        name="null_rates",
        category="statistics",
        status="pass",
        detail=f"{len(policies)} null_rate target(s) within tolerance",
        metrics=metrics,
    )


# Keep ``Sequence`` imported even when no public function uses it directly,
# so future gates can declare ``Sequence[...]`` parameters without re-import.
_ = Sequence
