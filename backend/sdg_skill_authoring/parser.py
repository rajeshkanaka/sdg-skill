"""DDL parser — wraps sqlglot, returns ParsedSchema.

Handles PostgreSQL primarily (the target dialect for the briefing) but
auto-detects flavor and accepts mysql / sqlserver / oracle when the
`CREATE TABLE` syntax is unambiguous.

Notes
-----
- Quoted identifiers ("tblFoo") are preserved verbatim; case is meaningful.
- Inline `REFERENCES tableX (colY)` is detected as FK.
- Table-level `FOREIGN KEY (col) REFERENCES other(c)` is also detected.
- Top-level `ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY (col) REFERENCES
  other(c)` is detected by a regex pre-pass and merged onto the matching
  ParsedColumn — needed for the circular-FK pattern (master tables whose
  ``iCreatedBy`` audit column references ``tblUserMaster`` which itself
  references the master tables).
- `UNIQUE` (column-level) and `UNIQUE (a, b)` (table-level) are captured.
- `CHECK ("col" IN (...))` raw text is kept on the column for downstream
  pattern-matching enum extraction; we do **not** evaluate it.
- ``CREATE EXTENSION``, ``CREATE OR REPLACE FUNCTION ... $$ ... $$``, and
  ``ALTER TABLE`` blocks are stripped from the DDL before sqlglot parses
  it, so its ``unsupported syntax`` warnings stay out of the logs. The
  SHA, however, is computed from the *full, unstripped* DDL — the
  contract pin must be insensitive to which sqlglot release we ship.
- We never raise on unknown types; we surface warnings in `parse_warnings`.
"""
from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

import sqlglot
from sqlglot import exp

from .models import DDLFlavor, ParsedColumn, ParsedSchema, ParsedTable

# sqlglot logs `unsupported syntax — falling back to Command` warnings on
# CREATE EXTENSION / ALTER TABLE / CREATE FUNCTION. We strip those before
# handing the DDL to sqlglot, but we still silence the logger as a
# belt-and-braces guard against future patterns.
logging.getLogger("sqlglot").setLevel(logging.ERROR)


# Regex helpers for the pre-strip + ALTER TABLE FK extraction pass.
# Identifiers may be PostgreSQL-style double-quoted ("foo") or bare (foo).
_IDENT = r'(?:"[^"]+"|[A-Za-z_][\w]*)'

# `ALTER TABLE x <body>;` — body anchored to a non-whitespace, non-``;``
# first char (so the greedy ``\s+`` after the table identifier doesn't
# overlap with the body class) then ``[^;]*`` to its terminator. Both
# halves are linear in input length and they don't compete: pre-fix
# used ``\s+...(.+?);`` with DOTALL which was *quadratic* when the
# terminator was missing because ``\s+`` and ``.+?`` could both
# backtrack across the same whitespace tail. ALTER TABLE bodies are
# statement-level and start with keywords (``ADD``, ``DROP``, ...) so
# leading-non-whitespace is sound.
_ALTER_TABLE_BLOCK = re.compile(
    rf"\bALTER\s+TABLE\s+(?P<table>{_IDENT})\s+(?P<body>[^\s;][^;]*);",
    re.IGNORECASE,
)

_FK_CLAUSE = re.compile(
    rf"\bADD\s+CONSTRAINT\s+{_IDENT}\s+"
    rf"FOREIGN\s+KEY\s*\(\s*(?P<col>{_IDENT})\s*\)\s*"
    rf"REFERENCES\s+(?P<ref_table>{_IDENT})\s*"
    rf"\(\s*(?P<ref_col>{_IDENT})\s*\)",
    re.IGNORECASE,
)

_CREATE_EXTENSION = re.compile(
    r"\bCREATE\s+EXTENSION\b[^;]*;",
    re.IGNORECASE,
)

# `CREATE OR REPLACE FUNCTION ... AS $$ <body> $$ [LANGUAGE x] ;` — the
# `$$ ... $$` dollar-quoted block can contain semicolons, so we cannot
# split-by-`;`. The header is matched with a class that excludes ``$``
# (so it can't backtrack across the body); the body is matched with the
# manual unrolling ``[^$]*(?:\$[^$][^$]*)*`` which is linear: every step
# consumes at least one character. Pre-fix used ``[^$]*?\$\$.*?\$\$``
# which has two adjacent lazy quantifiers — pathological on inputs
# missing the closing ``$$``.
_CREATE_FUNCTION = re.compile(
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\b"
    r"[^$;]*"
    r"\$\$"
    r"[^$]*(?:\$[^$][^$]*)*"
    r"\$\$"
    r"\s*(?:LANGUAGE\s+\w+\s*)?;",
    re.IGNORECASE,
)


def _unquote(ident: str) -> str:
    """Strip surrounding double-quotes from a PostgreSQL identifier."""
    return (
        ident[1:-1]
        if len(ident) >= 2 and ident[0] == '"' and ident[-1] == '"'
        else ident
    )


def _extract_alter_table_fks(ddl: str) -> dict[str, dict[str, tuple[str, str]]]:
    """Return ``{table_name: {column_name: (ref_table, ref_col)}}`` for every
    ``ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY`` clause in ``ddl``.

    Multiple comma-separated ``ADD CONSTRAINT`` clauses inside one
    ``ALTER TABLE`` statement are all captured.
    """
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for m in _ALTER_TABLE_BLOCK.finditer(ddl):
        table = _unquote(m.group("table"))
        body = m.group("body")
        for fk in _FK_CLAUSE.finditer(body):
            col = _unquote(fk.group("col"))
            ref_table = _unquote(fk.group("ref_table"))
            ref_col = _unquote(fk.group("ref_col"))
            out.setdefault(table, {})[col] = (ref_table, ref_col)
    return out


def _strip_unsupported(ddl: str) -> str:
    """Remove the statements sqlglot cannot fully model. Their FK info
    (the only piece our pipeline cares about) was extracted upstream of
    this call; the rest is non-load-bearing for synthetic-data generation.
    """
    for pattern in (_CREATE_EXTENSION, _CREATE_FUNCTION, _ALTER_TABLE_BLOCK):
        ddl = pattern.sub("", ddl)
    return ddl


# Heuristic flavor detection — small, explicit, no LLM.
_FLAVOR_HINTS: dict[DDLFlavor, tuple[str, ...]] = {
    "postgresql": (
        "TIMESTAMPTZ",
        "SERIAL",
        "UUID",
        "gen_random_uuid",
        "pgcrypto",
        "::",
    ),
    "mysql": ("AUTO_INCREMENT", "ENGINE=", "UNSIGNED", "TINYINT", "DATETIME"),
    "sqlserver": ("IDENTITY", "NVARCHAR", "UNIQUEIDENTIFIER", "[dbo]"),
    "oracle": ("NUMBER(", "VARCHAR2", "NVARCHAR2", "SYSDATE"),
    "sqlite": ("AUTOINCREMENT", "INTEGER PRIMARY KEY"),
}


def detect_flavor(ddl: str) -> DDLFlavor:
    """Cheap dialect detection — first hint wins; unknown if none."""
    upper = ddl.upper()
    for flavor, hints in _FLAVOR_HINTS.items():
        if any(h.upper() in upper for h in hints):
            return flavor
    return "unknown"


def sha256_hex(text: str | bytes) -> str:
    if isinstance(text, str):
        text = text.encode("utf-8")
    return hashlib.sha256(text).hexdigest()


def parse_ddl(ddl: str, flavor: DDLFlavor | None = None) -> ParsedSchema:
    """Parse a DDL string. Returns a frozen ParsedSchema.

    Never raises on a single bad statement — parser warnings collect on
    the result.

    Newlines are normalized to LF before the SHA is computed so that the
    `/parse` (multipart, browser-CRLF-normalized) and `/validate`
    (raw JSON) endpoints agree on the canonical pin.
    """
    # Canonical newline form — see docstring.
    ddl = ddl.replace("\r\n", "\n").replace("\r", "\n")
    detected = flavor or detect_flavor(ddl)
    dialect = detected if detected not in {"unknown"} else "postgres"
    if dialect == "postgresql":
        dialect = "postgres"
    if dialect == "sqlserver":
        dialect = "tsql"

    # Pull ALTER TABLE FKs and CREATE-FUNCTION/EXTENSION blocks OUT of
    # the DDL before sqlglot sees it. The SHA is still computed from the
    # full, unstripped form — the contract pin must not depend on which
    # statement classes we choose to filter.
    alter_table_fks = _extract_alter_table_fks(ddl)
    stripped = _strip_unsupported(ddl)

    warnings: list[str] = []
    tables: list[ParsedTable] = []

    try:
        statements = sqlglot.parse(stripped, read=dialect)
    except sqlglot.errors.SqlglotError as exc:
        # ParseError, TokenError, etc. — catch the whole family so a
        # pathological body (e.g. unterminated $$) doesn't crash the
        # endpoint after the strip-pass already pulled the FK info we
        # care about.
        warnings.append(f"top-level parse error: {exc}")
        statements = []

    for stmt in statements:
        if stmt is None:
            continue
        if not isinstance(stmt, exp.Create):
            continue
        if (stmt.args.get("kind") or "").upper() != "TABLE":
            continue
        try:
            tables.append(_parse_create_table(stmt, warnings))
        except Exception as exc:  # never let one table kill the parse
            warnings.append(f"failed to parse table: {exc}")

    enriched = tuple(_merge_alter_table_fks(t, alter_table_fks) for t in tables)

    return ParsedSchema(
        ddl_flavor=detected,
        sha256=sha256_hex(ddl),
        tables=enriched,
        parse_warnings=tuple(warnings),
    )


def _merge_alter_table_fks(
    table: ParsedTable,
    alter_table_fks: dict[str, dict[str, tuple[str, str]]],
) -> ParsedTable:
    """Stamp ALTER TABLE FK targets onto matching ParsedColumn entries.

    Inline ``REFERENCES`` always wins — those carry the same target as
    the ALTER TABLE shape would, and inline declarations are the canonical
    form when both are present. We only fill in ``fk_target`` when the
    column has none yet.
    """
    fks = alter_table_fks.get(table.name)
    if not fks:
        return table
    new_columns = tuple(
        replace(c, fk_target=fks[c.name])
        if (c.fk_target is None and c.name in fks)
        else c
        for c in table.columns
    )
    return replace(table, columns=new_columns)


def parse_file(path: str | Path) -> ParsedSchema:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return parse_ddl(text)


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _parse_create_table(stmt: exp.Create, warnings: list[str]) -> ParsedTable:
    """Convert a sqlglot CREATE TABLE node to a ParsedTable."""
    table_name = _extract_table_name(stmt)
    schema_node = (
        stmt.this
    )  # exp.Schema(this=Table, expressions=[ColumnDef|Constraint])

    columns: list[ParsedColumn] = []
    table_pk: list[str] = []
    table_uniques: list[tuple[str, ...]] = []
    table_fks: dict[str, tuple[str, str]] = {}

    if not isinstance(schema_node, exp.Schema):
        warnings.append(f"{table_name}: missing column list")
        return ParsedTable(name=table_name, columns=(), primary_key=())

    # First pass: collect table-level constraints so we can fold FK/PK info
    # back into the per-column ParsedColumn entries.
    for entry in schema_node.expressions:
        if isinstance(entry, exp.PrimaryKey):
            table_pk.extend(_unwrap_identifier_list(entry.expressions))
        elif isinstance(entry, exp.UniqueColumnConstraint):
            cols = _extract_unique_columns(entry)
            if cols:
                table_uniques.append(cols)
        elif isinstance(entry, exp.Constraint):
            for kind in entry.find_all(exp.PrimaryKey):
                table_pk.extend(_unwrap_identifier_list(kind.expressions))
            for kind in entry.find_all(exp.UniqueColumnConstraint):
                cols = _extract_unique_columns(kind)
                if cols:
                    table_uniques.append(cols)
            fk_map = _extract_table_level_fk(entry)
            for col, target in fk_map.items():
                table_fks[col] = target
        elif isinstance(entry, exp.ForeignKey):
            fk_map = _extract_foreign_key_node(entry)
            for col, target in fk_map.items():
                table_fks[col] = target

    # Second pass: per-column.
    for entry in schema_node.expressions:
        if not isinstance(entry, exp.ColumnDef):
            continue
        col = _parse_column_def(entry)
        # Fold table-level FK → column.
        if col.fk_target is None and col.name in table_fks:
            col = ParsedColumn(
                name=col.name,
                physical_type=col.physical_type,
                nullable=col.nullable,
                pk_member=col.pk_member,
                fk_target=table_fks[col.name],
                default=col.default,
                unique=col.unique,
                check=col.check,
            )
        if col.name in table_pk and not col.pk_member:
            col = ParsedColumn(
                name=col.name,
                physical_type=col.physical_type,
                nullable=False,  # PK is implicitly NOT NULL
                pk_member=True,
                fk_target=col.fk_target,
                default=col.default,
                unique=col.unique,
                check=col.check,
            )
        columns.append(col)

    primary_key = tuple(c.name for c in columns if c.pk_member) or tuple(table_pk)

    return ParsedTable(
        name=table_name,
        columns=tuple(columns),
        primary_key=primary_key,
        unique_groups=tuple(table_uniques),
    )


def _extract_table_name(stmt: exp.Create) -> str:
    schema_node = stmt.this
    target = schema_node.this if isinstance(schema_node, exp.Schema) else schema_node
    if isinstance(target, exp.Table):
        ident = target.this
        if isinstance(ident, exp.Identifier):
            return ident.name  # preserves quoted identifier as-written
        return str(target.name)
    return str(target)


def _parse_column_def(node: exp.ColumnDef) -> ParsedColumn:
    name = node.name
    physical_type = _stringify_type(node.args.get("kind"))

    nullable = True
    pk_member = False
    fk_target: tuple[str, str] | None = None
    default = None
    unique = False
    check = None

    constraints = node.args.get("constraints") or []
    for c in constraints:
        kind = c.kind if isinstance(c, exp.ColumnConstraint) else c
        if isinstance(kind, exp.NotNullColumnConstraint):
            nullable = False
        elif isinstance(kind, exp.PrimaryKeyColumnConstraint):
            pk_member = True
            nullable = False
        elif isinstance(kind, exp.UniqueColumnConstraint):
            unique = True
        elif isinstance(kind, exp.DefaultColumnConstraint):
            default = _safe_sql(kind.this)
        elif isinstance(kind, exp.CheckColumnConstraint):
            check = _safe_sql(kind.this)
        elif isinstance(kind, (exp.Reference, exp.ForeignKey)):
            fk_target = _extract_inline_reference(kind) or fk_target

    return ParsedColumn(
        name=name,
        physical_type=physical_type or "UNKNOWN",
        nullable=nullable,
        pk_member=pk_member,
        fk_target=fk_target,
        default=default,
        unique=unique,
        check=check,
    )


def _stringify_type(node) -> str:  # noqa: ANN001 - sqlglot's untyped node tree
    if node is None:
        return "UNKNOWN"
    if isinstance(node, exp.DataType):
        return node.sql(dialect="postgres")
    return _safe_sql(node)


def _safe_sql(node) -> str:  # noqa: ANN001
    try:
        return node.sql(dialect="postgres")
    except Exception:
        return str(node)


def _unwrap_identifier_list(nodes: Iterable) -> list[str]:  # noqa: ANN001
    out: list[str] = []
    for n in nodes or []:
        if isinstance(n, exp.Ordered):
            n = n.this
        if isinstance(n, exp.Column):
            ident = n.this
            out.append(ident.name if isinstance(ident, exp.Identifier) else str(ident))
        elif isinstance(n, exp.Identifier):
            out.append(n.name)
        else:
            out.append(_safe_sql(n).strip('"'))
    return out


def _extract_unique_columns(node: exp.UniqueColumnConstraint) -> tuple[str, ...]:
    """Get column names from a UNIQUE constraint, handling the 4 cases sqlglot exposes.

    sqlglot puts the columns in different shapes depending on table-level vs
    column-level UNIQUE. We try them in order and skip empty groups.
    """
    inner = node.this
    if inner is None:
        return ()
    # Case 1: Schema(expressions=[Column, ...])
    if isinstance(inner, exp.Schema):
        return tuple(_unwrap_identifier_list(inner.expressions))
    # Case 2: list of expressions
    if isinstance(inner, (list, tuple)):
        return tuple(_unwrap_identifier_list(inner))
    # Case 3: single Column
    if isinstance(inner, exp.Column):
        return tuple(_unwrap_identifier_list([inner]))
    # Case 4: bare Identifier or anything else — fall back to string parse
    return ()


def _extract_inline_reference(node) -> tuple[str, str] | None:  # noqa: ANN001
    """`REFERENCES other(c)` on a column."""
    ref_table = None
    ref_col = None
    target = getattr(node, "this", None)
    if isinstance(target, exp.Table):
        ident = target.this
        ref_table = ident.name if isinstance(ident, exp.Identifier) else str(ident)
    if isinstance(target, exp.Schema):
        # table + columns
        tbl = target.this
        if isinstance(tbl, exp.Table):
            ident = tbl.this
            ref_table = ident.name if isinstance(ident, exp.Identifier) else str(ident)
        cols = _unwrap_identifier_list(target.expressions)
        if cols:
            ref_col = cols[0]
    expressions = getattr(node, "expressions", None)
    if not ref_col and expressions:
        cols = _unwrap_identifier_list(expressions)
        if cols:
            ref_col = cols[0]
    if ref_table:
        return (ref_table, ref_col or "")
    return None


def _extract_foreign_key_node(node: exp.ForeignKey) -> dict[str, tuple[str, str]]:
    """Standalone `FOREIGN KEY (col) REFERENCES other(c)` table-level node."""
    cols = _unwrap_identifier_list(node.expressions or [])
    target = node.args.get("reference")
    if target is None:
        for child in node.iter_expressions():
            if isinstance(child, exp.Reference):
                target = child
                break
    if target is None:
        return {}
    ref = _extract_inline_reference(target)
    if not ref or not cols:
        return {}
    # All `cols` reference the same target table; if multiple, pair by index.
    out: dict[str, tuple[str, str]] = {}
    target_cols: list[str] = []
    inner = getattr(target, "this", None)
    if isinstance(inner, exp.Schema):
        target_cols = _unwrap_identifier_list(inner.expressions)
    if not target_cols and ref[1]:
        target_cols = [ref[1]]
    for i, c in enumerate(cols):
        tcol = (
            target_cols[i]
            if i < len(target_cols)
            else (target_cols[0] if target_cols else "")
        )
        out[c] = (ref[0], tcol)
    return out


def _extract_table_level_fk(constraint: exp.Constraint) -> dict[str, tuple[str, str]]:
    fks: dict[str, tuple[str, str]] = {}
    for fk in constraint.find_all(exp.ForeignKey):
        fks.update(_extract_foreign_key_node(fk))
    return fks
