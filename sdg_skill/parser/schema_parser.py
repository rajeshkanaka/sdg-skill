"""PostgreSQL DDL → ParsedSchema, via sqlglot.

The parser handles the subset of PostgreSQL needed by the eval set:
``CREATE TABLE`` (column + table-level constraints), ``CREATE TYPE … AS
ENUM``, ``COMMENT ON TABLE``, ``COMMENT ON COLUMN``, and inline
``REFERENCES`` / ``CHECK`` / ``UNIQUE`` / ``DEFAULT`` modifiers.

Robustness over completeness: if a statement type is unrecognised, we log
a warning and skip rather than abort. The composer downstream will warn
again if a referenced table is missing.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import sqlglot
from sqlglot import expressions as exp

from sdg_skill.parser.types import (
    CheckConstraint,
    Column,
    EnumType,
    ForeignKey,
    ParsedSchema,
    Table,
    UniqueConstraint,
)

log = logging.getLogger(__name__)

# sqlglot warns to its own logger when it falls back to a Command for
# unsupported syntax — for PostgreSQL that includes CREATE EXTENSION,
# CREATE OR REPLACE FUNCTION, CREATE TYPE … AS ENUM, and ALTER TABLE …
# ADD CONSTRAINT FOREIGN KEY. We *intentionally* handle the last two
# via regex fallbacks. Suppress the noisy warnings so they don't pollute
# CLI output; bump our own logger to INFO if you want visibility.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

_DIALECT = "postgres"

_ENUM_DEFINITION_RE = re.compile(
    r"CREATE\s+TYPE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"']?(\w+)[\"']?\s+AS\s+ENUM\s*\(\s*(.*?)\s*\)\s*;",
    flags=re.IGNORECASE | re.DOTALL,
)

_ALTER_FK_RE = re.compile(
    r"""ALTER\s+TABLE\s+(?:ONLY\s+)?[\"']?([\w.]+)[\"']?\s+
        ADD\s+CONSTRAINT\s+[\"']?([\w\-]+)[\"']?\s+
        FOREIGN\s+KEY\s*\(\s*([^)]+?)\s*\)\s*
        REFERENCES\s+[\"']?([\w.]+)[\"']?\s*\(\s*([^)]+?)\s*\)""",
    flags=re.IGNORECASE | re.VERBOSE,
)


def _split_quoted_cols(raw: str) -> tuple[str, ...]:
    return tuple(
        re.sub(r'^["\']|["\']$', "", c.strip()) for c in raw.split(",") if c.strip()
    )


_UNIQUE_COLS_RE = re.compile(
    r"UNIQUE\s*\(\s*(.*?)\s*\)", flags=re.IGNORECASE | re.DOTALL
)


def _extract_unique_cols(node: exp.Expression) -> tuple[str, ...]:
    """Pull column names out of a UNIQUE constraint node regardless of
    the shape sqlglot returns. Tries (in order): ``node.this.expressions``,
    ``node.expressions``, an Identifier walk, and finally a regex on the
    rendered SQL. Returns ``()`` only if every approach yields nothing —
    callers should skip empty UNIQUE constraints.
    """
    candidates: list[exp.Expression] = []
    inner = getattr(node, "this", None)
    if inner is not None and hasattr(inner, "expressions") and inner.expressions:
        candidates.extend(inner.expressions)
    if not candidates and getattr(node, "expressions", None):
        candidates.extend(node.expressions)
    cols = tuple(_named(c) for c in candidates if hasattr(c, "name") and c.name)
    if cols:
        return cols
    ident_names = tuple(i.name for i in node.find_all(exp.Identifier) if i.name)
    if ident_names:
        return ident_names
    rendered = node.sql(dialect=_DIALECT)
    m = _UNIQUE_COLS_RE.search(rendered)
    if m:
        return _split_quoted_cols(m.group(1))
    return ()


def _strip_schema_qualifier(name: str) -> str:
    """``public.users`` → ``users``. We track the unqualified name only."""
    return name.rsplit(".", 1)[-1]


def _extract_alter_fks(sql: str) -> dict[str, list[ForeignKey]]:
    """ALTER TABLE … ADD CONSTRAINT FOREIGN KEY is not parsed by sqlglot's
    PostgreSQL dialect, so we pick up the most common shape via regex."""
    by_table: dict[str, list[ForeignKey]] = {}
    for m in _ALTER_FK_RE.finditer(sql):
        (
            table_name,
            constraint_name,
            cols_raw,
            parent_table,
            parent_cols_raw,
        ) = m.groups()
        fk = ForeignKey(
            columns=_split_quoted_cols(cols_raw),
            parent_table=_strip_schema_qualifier(parent_table),
            parent_columns=_split_quoted_cols(parent_cols_raw),
            name=constraint_name,
        )
        by_table.setdefault(_strip_schema_qualifier(table_name), []).append(fk)
    return by_table


def _extract_enums_via_regex(sql: str) -> list[EnumType]:
    """sqlglot 30.x falls back to ``Command`` for ``CREATE TYPE ... AS ENUM``.
    A small regex pass picks them up reliably."""
    found: list[EnumType] = []
    for m in _ENUM_DEFINITION_RE.finditer(sql):
        name = m.group(1)
        raw = m.group(2)
        values = tuple(
            re.sub(r"^['\"]|['\"]$", "", v.strip())
            for v in re.split(r"\s*,\s*", raw)
            if v.strip()
        )
        found.append(EnumType(name=name, values=values))
    return found


def parse_schema(sql: str) -> ParsedSchema:
    schema = ParsedSchema()
    schema.enums.extend(_extract_enums_via_regex(sql))
    statements = sqlglot.parse(sql, dialect=_DIALECT)
    table_comments: dict[str, str] = {}
    column_comments: dict[tuple[str, str], str] = {}

    for stmt in statements:
        if stmt is None:
            continue
        if isinstance(stmt, exp.Create):
            kind = (stmt.args.get("kind") or "").upper()
            if kind == "TABLE":
                table = _parse_create_table(stmt, schema)
                if table is not None:
                    schema.tables.append(table)
            elif kind == "TYPE":
                enum = _parse_create_type(stmt)
                if enum is not None:
                    schema.enums.append(enum)
        elif isinstance(stmt, exp.Comment):
            _parse_comment(stmt, table_comments, column_comments)
        else:
            log.debug("skipping unhandled top-level statement: %s", type(stmt).__name__)

    alter_fks = _extract_alter_fks(sql)
    schema.tables = [_merge_alter_fks(t, alter_fks) for t in schema.tables]
    schema.tables = [
        _attach_comments(t, table_comments, column_comments) for t in schema.tables
    ]
    schema.tables = [_resolve_enum_columns(t, schema) for t in schema.tables]
    return schema


def _merge_alter_fks(table: Table, alter_fks: dict[str, list[ForeignKey]]) -> Table:
    extra = alter_fks.get(table.name, [])
    if not extra:
        return table
    seen = {(fk.columns, fk.parent_table) for fk in table.foreign_keys}
    merged = list(table.foreign_keys) + [
        fk for fk in extra if (fk.columns, fk.parent_table) not in seen
    ]
    return Table(
        name=table.name,
        columns=table.columns,
        primary_key=table.primary_key,
        foreign_keys=tuple(merged),
        uniques=table.uniques,
        checks=table.checks,
        comment=table.comment,
    )


def parse_schema_file(path: str | Path) -> ParsedSchema:
    return parse_schema(Path(path).read_text(encoding="utf-8"))


def _table_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Table):
        return node.name
    target = node.args.get("this") if isinstance(node, exp.Create) else None
    if isinstance(target, exp.Schema):
        target = target.this
    if isinstance(target, exp.Table):
        return target.name
    return str(target.name) if target is not None else ""


def _parse_create_table(stmt: exp.Create, schema: ParsedSchema) -> Table | None:
    name = _table_name(stmt)
    if not name:
        return None

    schema_node = stmt.args.get("this")
    expressions: list[exp.Expression] = []
    if isinstance(schema_node, exp.Schema):
        expressions = list(schema_node.expressions)

    columns: list[Column] = []
    primary_key: tuple[str, ...] = ()
    foreign_keys: list[ForeignKey] = []
    uniques: list[UniqueConstraint] = []
    checks: list[CheckConstraint] = []

    for expr in expressions:
        if isinstance(expr, exp.ColumnDef):
            col = _parse_column_def(expr)
            columns.append(col)
            if col.is_primary_key:
                primary_key = (col.name,)
            if col.references is not None:
                foreign_keys.append(
                    ForeignKey(
                        columns=(col.name,),
                        parent_table=col.references[0],
                        parent_columns=(col.references[1],)
                        if col.references[1]
                        else (),
                    )
                )
        elif isinstance(expr, exp.PrimaryKey):
            primary_key = tuple(_named(e) for e in expr.expressions)
        elif isinstance(expr, exp.UniqueColumnConstraint):
            cols = _extract_unique_cols(expr)
            if cols:
                uniques.append(UniqueConstraint(columns=cols))
        elif isinstance(expr, exp.ForeignKey):
            fk = _parse_table_foreign_key(expr)
            if fk is not None:
                foreign_keys.append(fk)
        elif isinstance(expr, exp.CheckColumnConstraint):
            checks.append(CheckConstraint(expression=expr.this.sql(dialect=_DIALECT)))
        elif isinstance(expr, exp.Constraint):
            for inner in expr.expressions or []:
                _absorb_table_constraint(
                    inner,
                    expr.name,
                    primary_key_out=primary_key,
                    foreign_keys=foreign_keys,
                    uniques=uniques,
                    checks=checks,
                )
                if isinstance(inner, exp.PrimaryKey):
                    primary_key = tuple(_named(e) for e in inner.expressions)
        else:
            log.debug(
                "skipping unknown table-level expression: %s", type(expr).__name__
            )

    return Table(
        name=name,
        columns=tuple(columns),
        primary_key=primary_key,
        foreign_keys=tuple(foreign_keys),
        uniques=tuple(uniques),
        checks=tuple(checks),
    )


def _absorb_table_constraint(
    inner: exp.Expression,
    constraint_name: str | None,
    *,
    primary_key_out: tuple[str, ...],
    foreign_keys: list[ForeignKey],
    uniques: list[UniqueConstraint],
    checks: list[CheckConstraint],
) -> None:
    if isinstance(inner, exp.ForeignKey):
        fk = _parse_table_foreign_key(inner, name=constraint_name)
        if fk is not None:
            foreign_keys.append(fk)
    elif isinstance(inner, exp.UniqueColumnConstraint):
        cols = _extract_unique_cols(inner)
        if cols:
            uniques.append(UniqueConstraint(columns=cols, name=constraint_name))
    elif isinstance(inner, exp.CheckColumnConstraint):
        checks.append(
            CheckConstraint(
                expression=inner.this.sql(dialect=_DIALECT), name=constraint_name
            )
        )


def _parse_column_def(node: exp.ColumnDef) -> Column:
    name = node.name
    type_node = node.args.get("kind")
    sql_type = type_node.sql(dialect=_DIALECT) if type_node is not None else ""
    sql_type_upper = sql_type.upper().strip("\"' ")
    nullable = True
    default: str | None = None
    is_pk = False
    is_unique = False
    inline_check: str | None = None
    references: tuple[str, str] | None = None
    is_serial = sql_type_upper in {"SERIAL", "BIGSERIAL", "SMALLSERIAL"}
    is_identity = False
    is_generated = False
    if is_serial:
        nullable = False

    raw_def = node.sql(dialect=_DIALECT).upper()
    if (
        "GENERATED ALWAYS AS IDENTITY" in raw_def
        or "GENERATED BY DEFAULT AS IDENTITY" in raw_def
    ):
        is_identity = True
        nullable = False
    elif re.search(r"GENERATED\s+ALWAYS\s+AS\s*\(", raw_def):
        is_generated = True

    for c in node.constraints or []:
        kind = c.args.get("kind") if hasattr(c, "args") else None
        if isinstance(c, exp.ColumnConstraint):
            if isinstance(kind, exp.NotNullColumnConstraint):
                nullable = False
            elif isinstance(kind, exp.PrimaryKeyColumnConstraint):
                is_pk = True
                nullable = False
            elif isinstance(kind, exp.UniqueColumnConstraint):
                is_unique = True
            elif isinstance(kind, exp.DefaultColumnConstraint):
                default_expr = kind.args.get("this") or kind.this
                if default_expr is not None:
                    default = default_expr.sql(dialect=_DIALECT)
            elif isinstance(kind, exp.CheckColumnConstraint):
                inline_check = kind.this.sql(dialect=_DIALECT)
            elif isinstance(kind, exp.Reference):
                references = _parse_inline_reference(kind)
            elif isinstance(kind, exp.GeneratedAsIdentityColumnConstraint):
                is_identity = True
                nullable = False
    return Column(
        name=name,
        sql_type=sql_type,
        nullable=nullable,
        default=default,
        is_primary_key=is_pk,
        is_unique=is_unique,
        is_serial=is_serial,
        is_identity=is_identity,
        is_generated=is_generated,
        inline_check=inline_check,
        references=references,
    )


def _parse_inline_reference(ref: exp.Reference) -> tuple[str, str] | None:
    target = ref.this
    if isinstance(target, exp.Schema):
        parent_table = (
            target.this.name if isinstance(target.this, exp.Table) else target.name
        )
        parent_cols = [_named(e) for e in target.expressions]
        parent_col = parent_cols[0] if parent_cols else "id"
        return (parent_table, parent_col)
    if isinstance(target, exp.Table):
        return (target.name, "id")
    return None


def _parse_table_foreign_key(
    node: exp.ForeignKey, name: str | None = None
) -> ForeignKey | None:
    cols: list[str] = [_named(e) for e in node.expressions]
    ref = node.args.get("reference")
    if isinstance(ref, exp.Reference):
        target = ref.this
        if isinstance(target, exp.Schema):
            parent_table = (
                target.this.name if isinstance(target.this, exp.Table) else target.name
            )
            parent_cols = tuple(_named(e) for e in target.expressions)
        elif isinstance(target, exp.Table):
            parent_table = target.name
            parent_cols = ()
        else:
            return None
        return ForeignKey(
            columns=tuple(cols),
            parent_table=parent_table,
            parent_columns=parent_cols,
            name=name,
        )
    return None


def _parse_create_type(stmt: exp.Create) -> EnumType | None:
    target = stmt.args.get("this")
    if not target:
        return None
    name = target.name if hasattr(target, "name") else str(target)
    sql = stmt.sql(dialect=_DIALECT)
    m = re.search(r"AS\s+ENUM\s*\((.*)\)", sql, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    raw_values = [v.strip() for v in re.split(r"\s*,\s*", m.group(1)) if v.strip()]
    values = tuple(re.sub(r"^['\"]|['\"]$", "", v) for v in raw_values)
    return EnumType(name=name, values=values)


def _parse_comment(
    stmt: exp.Comment,
    table_comments: dict[str, str],
    column_comments: dict[tuple[str, str], str],
) -> None:
    target = stmt.args.get("this")
    kind = (stmt.args.get("kind") or "").upper()
    expression = stmt.args.get("expression")
    text = expression.this if isinstance(expression, exp.Literal) else None
    if not text:
        return
    if kind == "TABLE" and isinstance(target, exp.Table):
        table_comments[target.name] = str(text)
    elif kind == "COLUMN" and isinstance(target, exp.Column):
        table_part = target.args.get("table")
        if isinstance(table_part, exp.Identifier):
            table_name: str = table_part.name
        elif table_part is not None and hasattr(table_part, "name"):
            table_name = str(getattr(table_part, "name", ""))
        else:
            table_name = ""
        column_comments[(str(table_name), target.name)] = str(text)


def _attach_comments(
    table: Table,
    table_comments: dict[str, str],
    column_comments: dict[tuple[str, str], str],
) -> Table:
    new_cols = tuple(
        Column(
            name=c.name,
            sql_type=c.sql_type,
            nullable=c.nullable,
            default=c.default,
            comment=column_comments.get((table.name, c.name), c.comment),
            is_primary_key=c.is_primary_key,
            is_unique=c.is_unique,
            is_serial=c.is_serial,
            is_identity=c.is_identity,
            is_generated=c.is_generated,
            enum_name=c.enum_name,
            references=c.references,
            inline_check=c.inline_check,
        )
        for c in table.columns
    )
    return Table(
        name=table.name,
        columns=new_cols,
        primary_key=table.primary_key,
        foreign_keys=table.foreign_keys,
        uniques=table.uniques,
        checks=table.checks,
        comment=table_comments.get(table.name, table.comment),
    )


def _resolve_enum_columns(table: Table, schema: ParsedSchema) -> Table:
    enum_names = {e.name for e in schema.enums}
    new_cols = tuple(
        (
            Column(
                name=c.name,
                sql_type=c.sql_type,
                nullable=c.nullable,
                default=c.default,
                comment=c.comment,
                is_primary_key=c.is_primary_key,
                is_unique=c.is_unique,
                is_serial=c.is_serial,
                is_identity=c.is_identity,
                is_generated=c.is_generated,
                enum_name=c.sql_type if c.sql_type in enum_names else c.enum_name,
                references=c.references,
                inline_check=c.inline_check,
            )
            if c.sql_type in enum_names
            else c
        )
        for c in table.columns
    )
    return Table(
        name=table.name,
        columns=new_cols,
        primary_key=table.primary_key,
        foreign_keys=table.foreign_keys,
        uniques=table.uniques,
        checks=table.checks,
        comment=table.comment,
    )


def _named(node: exp.Expression) -> str:
    return node.name if hasattr(node, "name") else str(node)
