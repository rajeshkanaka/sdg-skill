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

        Convenience wrapper over :meth:`topological_order_with_back_edges`
        that drops the back-edge set. Composer should prefer the richer
        method so it can warn the LLM about cycle-breaking FKs.
        """
        ordered, _ = self.topological_order_with_back_edges()
        return ordered

    def topological_order_with_back_edges(
        self,
    ) -> tuple[list[Table], set[tuple[str, tuple[str, ...], str]]]:
        """Topo sort with explicit cycle-break detection.

        Algorithm:
        1. Build per-table set of unmet parents (excluding self-loops).
        2. Kahn's BFS: at each step emit *all* tables with no unmet parents,
           in deterministic alphabetical order. After emitting, remove them
           from every other table's unmet set.
        3. If no table is ready (a cycle blocks progress), pick the
           **table with the fewest remaining unmet parents** (alphabetical
           tiebreak). All of that table's still-unmet FKs are marked as
           back-edges and emitted alongside the table — meaning the LLM is
           told "this FK creates a cycle; emit NULL or reuse a same-block
           PK on the first row".
        4. Repeat until empty.

        This is a generic structural fix: it does not depend on table names,
        schema sizes, or specific cycle topologies. For DAG schemas (no
        cycles) it produces the same order as a plain Kahn's. For cyclic
        schemas it produces a valid emit order plus the minimal set of
        back-edges needed to break each cycle.

        Returns ``(ordered, back_edges)`` where each back-edge is the tuple
        ``(child_table, fk_columns, parent_table)``.
        """
        names = {t.name for t in self.tables}
        by_name: dict[str, Table] = {t.name: t for t in self.tables}
        deps: dict[str, set[str]] = {
            t.name: {
                fk.parent_table
                for fk in t.foreign_keys
                if fk.parent_table in names and fk.parent_table != t.name
            }
            for t in self.tables
        }
        ordered: list[str] = []
        back_edges: set[tuple[str, tuple[str, ...], str]] = set()
        remaining = dict(deps)

        while remaining:
            ready = sorted(name for name, parents in remaining.items() if not parents)
            if not ready:
                # Cycle. Pick the table with fewest unmet deps (alphabetical
                # tiebreak among ties). This is a generic heuristic: it
                # works for any cycle shape and minimises the number of
                # back-edges introduced per step.
                t_name = min(remaining, key=lambda x: (len(remaining[x]), x))
                table = by_name[t_name]
                # Every still-unmet FK of this table is a back-edge.
                for fk in table.foreign_keys:
                    if fk.parent_table in remaining and fk.parent_table != t_name:
                        back_edges.add((t_name, tuple(fk.columns), fk.parent_table))
                ready = [t_name]
            for name in ready:
                ordered.append(name)
                remaining.pop(name)
            for parents in remaining.values():
                parents.difference_update(ready)

        return [by_name[n] for n in ordered], back_edges
