"""JSON sidecar for ParsedSchema.

The compose verb produces a portable skills.md plus a small JSON sidecar
that lets downstream verbs (``generate``, ``validate``) recover the exact
parsed schema the composer used. The sidecar is intentionally minimal:
field-for-field mirror of the dataclasses in ``sdg_skill.parser.types``.

The sidecar is *not* a public stable contract. It exists so the local
``compose -> generate`` pipeline does not have to re-parse SQL and risk
divergence. Cross-version compatibility is checked via the
``schema_version`` field; bumping the parser dataclasses bumps this
constant, and an older sidecar is rejected with a typed error.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sdg_skill.parser.types import (
    CheckConstraint,
    Column,
    EnumType,
    ForeignKey,
    ParsedSchema,
    Table,
    UniqueConstraint,
)

__all__ = [
    "PARSED_SCHEMA_VERSION",
    "ParsedSchemaVersionError",
    "to_dict",
    "from_dict",
    "dump",
    "load",
]


PARSED_SCHEMA_VERSION = 1


class ParsedSchemaVersionError(RuntimeError):
    """The sidecar was emitted by an incompatible parser version."""


def _column_to_dict(col: Column) -> dict[str, Any]:
    return {
        "name": col.name,
        "sql_type": col.sql_type,
        "nullable": col.nullable,
        "default": col.default,
        "comment": col.comment,
        "is_primary_key": col.is_primary_key,
        "is_unique": col.is_unique,
        "is_serial": col.is_serial,
        "is_identity": col.is_identity,
        "is_generated": col.is_generated,
        "enum_name": col.enum_name,
        "references": list(col.references) if col.references is not None else None,
        "inline_check": col.inline_check,
    }


def _column_from_dict(payload: dict[str, Any]) -> Column:
    refs = payload.get("references")
    references: tuple[str, str] | None = None
    if refs is not None:
        if not (isinstance(refs, list) and len(refs) == 2):
            raise ValueError(f"column.references must be a 2-list, got {refs!r}")
        references = (str(refs[0]), str(refs[1]))
    return Column(
        name=str(payload["name"]),
        sql_type=str(payload["sql_type"]),
        nullable=bool(payload["nullable"]),
        default=payload.get("default"),
        comment=payload.get("comment"),
        is_primary_key=bool(payload.get("is_primary_key", False)),
        is_unique=bool(payload.get("is_unique", False)),
        is_serial=bool(payload.get("is_serial", False)),
        is_identity=bool(payload.get("is_identity", False)),
        is_generated=bool(payload.get("is_generated", False)),
        enum_name=payload.get("enum_name"),
        references=references,
        inline_check=payload.get("inline_check"),
    )


def _fk_to_dict(fk: ForeignKey) -> dict[str, Any]:
    return {
        "columns": list(fk.columns),
        "parent_table": fk.parent_table,
        "parent_columns": list(fk.parent_columns),
        "name": fk.name,
    }


def _fk_from_dict(payload: dict[str, Any]) -> ForeignKey:
    return ForeignKey(
        columns=tuple(str(c) for c in payload["columns"]),
        parent_table=str(payload["parent_table"]),
        parent_columns=tuple(str(c) for c in payload["parent_columns"]),
        name=payload.get("name"),
    )


def _table_to_dict(table: Table) -> dict[str, Any]:
    return {
        "name": table.name,
        "columns": [_column_to_dict(c) for c in table.columns],
        "primary_key": list(table.primary_key),
        "foreign_keys": [_fk_to_dict(fk) for fk in table.foreign_keys],
        "uniques": [
            {"columns": list(u.columns), "name": u.name} for u in table.uniques
        ],
        "checks": [{"expression": c.expression, "name": c.name} for c in table.checks],
        "comment": table.comment,
    }


def _table_from_dict(payload: dict[str, Any]) -> Table:
    return Table(
        name=str(payload["name"]),
        columns=tuple(_column_from_dict(c) for c in payload["columns"]),
        primary_key=tuple(str(c) for c in payload.get("primary_key", [])),
        foreign_keys=tuple(_fk_from_dict(f) for f in payload.get("foreign_keys", [])),
        uniques=tuple(
            UniqueConstraint(
                columns=tuple(str(c) for c in u["columns"]),
                name=u.get("name"),
            )
            for u in payload.get("uniques", [])
        ),
        checks=tuple(
            CheckConstraint(expression=str(c["expression"]), name=c.get("name"))
            for c in payload.get("checks", [])
        ),
        comment=payload.get("comment"),
    )


def to_dict(schema: ParsedSchema) -> dict[str, Any]:
    """Serialise a :class:`ParsedSchema` to a JSON-safe dict."""
    return {
        "schema_version": PARSED_SCHEMA_VERSION,
        "tables": [_table_to_dict(t) for t in schema.tables],
        "enums": [{"name": e.name, "values": list(e.values)} for e in schema.enums],
    }


def from_dict(payload: dict[str, Any]) -> ParsedSchema:
    """Rehydrate a :class:`ParsedSchema` from :func:`to_dict` output."""
    version = payload.get("schema_version")
    if version != PARSED_SCHEMA_VERSION:
        raise ParsedSchemaVersionError(
            f"parsed-schema sidecar version {version!r} does not match "
            f"the current version {PARSED_SCHEMA_VERSION!r}; re-run "
            "sdg-skill compose to refresh the sidecar."
        )
    schema = ParsedSchema()
    schema.tables = [_table_from_dict(t) for t in payload.get("tables", [])]
    schema.enums = [
        EnumType(name=str(e["name"]), values=tuple(str(v) for v in e["values"]))
        for e in payload.get("enums", [])
    ]
    return schema


def dump(schema: ParsedSchema, path: Path) -> None:
    """Write the JSON sidecar to ``path`` (UTF-8, indented, sorted)."""
    path.write_text(
        json.dumps(to_dict(schema), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def load(path: Path) -> ParsedSchema:
    """Read the JSON sidecar at ``path`` and rehydrate the schema."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(
            f"parsed-schema sidecar at {path} must be a JSON object, "
            f"got {type(payload).__name__}"
        )
    return from_dict(payload)
