"""Frozen dataclasses for parsed PostgreSQL schemas.

These are the contract between the parser and every downstream component
(composer, validator, generator). Keep them dialect-agnostic in shape so
non-PostgreSQL dialects can be plugged in later without changing callers.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    nullable: bool
    default: str | None = None
    comment: str | None = None
    is_primary_key: bool = False
    is_unique: bool = False
    is_serial: bool = False
    is_identity: bool = False
    is_generated: bool = False
    enum_name: str | None = None
    references: tuple[str, str] | None = None  # (parent_table, parent_column)
    inline_check: str | None = None


@dataclass(frozen=True)
class ForeignKey:
    columns: tuple[str, ...]
    parent_table: str
    parent_columns: tuple[str, ...]
    name: str | None = None


@dataclass(frozen=True)
class UniqueConstraint:
    columns: tuple[str, ...]
    name: str | None = None


@dataclass(frozen=True)
class CheckConstraint:
    expression: str
    name: str | None = None


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...] = ()
    foreign_keys: tuple[ForeignKey, ...] = ()
    uniques: tuple[UniqueConstraint, ...] = ()
    checks: tuple[CheckConstraint, ...] = ()
    comment: str | None = None

    def column_by_name(self, name: str) -> Column | None:
        for col in self.columns:
            if col.name == name:
                return col
        return None


@dataclass(frozen=True)
class EnumType:
    name: str
    values: tuple[str, ...]


@dataclass
class ParsedSchema:
    tables: list[Table] = field(default_factory=list)
    enums: list[EnumType] = field(default_factory=list)

    def table_by_name(self, name: str) -> Table | None:
        for t in self.tables:
            if t.name == name:
                return t
        return None

    def enum_by_name(self, name: str) -> EnumType | None:
        for e in self.enums:
            if e.name == name:
                return e
        return None

    def topological_order(self) -> list[Table]:
        """Tables in FK dependency order: parents before children.

        Tables with cyclic FKs or self-references are emitted in their
        first-seen position; the cycle is broken arbitrarily but
        deterministically (alphabetical tiebreak).
        """
        names = {t.name for t in self.tables}
        deps: dict[str, set[str]] = {
            t.name: {
                fk.parent_table
                for fk in t.foreign_keys
                if fk.parent_table in names and fk.parent_table != t.name
            }
            for t in self.tables
        }
        ordered: list[str] = []
        remaining = dict(deps)
        while remaining:
            ready = sorted(name for name, parents in remaining.items() if not parents)
            if not ready:
                # Break cycles: pick the alphabetically-first remaining table.
                ready = [sorted(remaining)[0]]
            for name in ready:
                ordered.append(name)
                remaining.pop(name)
            for parents in remaining.values():
                parents.difference_update(ready)
        by_name = {t.name: t for t in self.tables}
        return [by_name[n] for n in ordered]
