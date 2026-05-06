"""ParsedSchema → skills.md via Jinja2.

The deliverable. Everything else in this repo exists to make this function
produce a portable AI skill from any PostgreSQL schema and, after the
contract pivot, an authored specs.md DatasetContract.

Default row volumes follow a simple rule of thumb: small lookup-shaped
tables (no FKs, ≤ 4 columns) get 5 rows; mid-tier tables get 50; tables
that have other tables pointing at them get more (so children have FK
pool to draw from). Override via the ``row_counts`` argument.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from sdg_skill import __version__
from sdg_skill.composer.safe_md import safe_md, safe_md_list
from sdg_skill.parser.schema_hash import schema_hash as compute_schema_hash
from sdg_skill.parser.types import ParsedSchema

PROMPT_TEMPLATE_VERSION = 1

_PROMPT_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"


def _build_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(_PROMPT_DIR),
        undefined=StrictUndefined,
        autoescape=select_autoescape(default=False, default_for_string=False),
        keep_trailing_newline=True,
        trim_blocks=False,
        lstrip_blocks=False,
    )
    env.filters["safe_md"] = safe_md
    env.filters["safe_md_list"] = safe_md_list
    return env


def _default_row_counts(schema: ParsedSchema) -> dict[str, int]:
    children: dict[str, int] = {t.name: 0 for t in schema.tables}
    for t in schema.tables:
        for fk in t.foreign_keys:
            if fk.parent_table in children:
                children[fk.parent_table] += 1
    counts: dict[str, int] = {}
    for table in schema.tables:
        if not table.foreign_keys and len(table.columns) <= 4:
            counts[table.name] = 5
        elif children.get(table.name, 0) >= 1:
            counts[table.name] = max(20, 10 * children[table.name])
        else:
            counts[table.name] = 25
    return counts


def _slugify(name: str) -> str:
    out = "".join(ch.lower() if ch.isalnum() else "-" for ch in name)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-") or "schema"


def _spec_hash(content: str) -> str:
    return f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"


def compose(
    schema: ParsedSchema,
    raw_sql: str,
    *,
    skill_name: str | None = None,
    description: str | None = None,
    row_counts: dict[str, int] | None = None,
    version: int = 1,
    now: datetime | None = None,
) -> tuple[str, dict[str, Any]]:
    """Render a skills.md prompt artifact for ``schema``.

    Returns ``(skills_md_text, meta)`` where ``meta`` carries the
    schema/spec hashes, table count, row totals — to be folded into
    provenance.json by the caller.
    """
    name = skill_name or "synthetic-data-skill"
    desc = (
        description
        or f"Generate seed data for {len(schema.tables)} tables, {len(schema.enums)} enums."
    )
    counts = row_counts or _default_row_counts(schema)

    ordered, back_edges_set = schema.topological_order_with_back_edges()

    # Index back-edges by (child_table, fk_columns_tuple, parent_table) for
    # O(1) lookup from the template. Also build a per-table flag so the
    # composer can highlight cyclic-dependent tables in their headings.
    back_edge_index: dict[tuple[str, tuple[str, ...], str], bool] = {
        triple: True for triple in back_edges_set
    }
    cyclic_tables: set[str] = {child for child, _, _ in back_edges_set} | {
        parent for _, _, parent in back_edges_set
    }

    env = _build_env()
    template = env.get_template("base_template.md.j2")

    emitted_at = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
    schema_h = compute_schema_hash(raw_sql)

    today = (now or datetime.now(UTC)).date()
    data_date_min = today.replace(year=today.year - 5).isoformat()
    data_date_max = today.isoformat()

    rendered = template.render(
        skill_name=_slugify(name),
        description=desc,
        version=version,
        schema_hash=schema_h,
        prompt_template_version=PROMPT_TEMPLATE_VERSION,
        emitted_at_utc=emitted_at,
        package_version=__version__,
        enums=schema.enums,
        tables=ordered,
        row_counts={t.name: counts.get(t.name, 25) for t in ordered},
        data_date_min=data_date_min,
        data_date_max=data_date_max,
        back_edges=back_edge_index,
        cyclic_tables=cyclic_tables,
        has_cycles=bool(back_edges_set),
    )

    meta = {
        "schema_hash": schema_h,
        "spec_hash": _spec_hash(rendered),
        "prompt_template_version": PROMPT_TEMPLATE_VERSION,
        "table_count": len(schema.tables),
        "enum_count": len(schema.enums),
        "total_rows_target": sum(counts.values()),
        "emitted_at_utc": emitted_at,
        "back_edge_count": len(back_edges_set),
        "back_edges": [
            {"child": child, "columns": list(cols), "parent": parent}
            for child, cols, parent in sorted(back_edges_set)
        ],
    }
    return rendered, meta


def compose_from_file(
    path: str | Path,
    **kwargs: Any,
) -> tuple[str, dict[str, Any]]:
    from sdg_skill.parser.schema_parser import parse_schema

    raw = Path(path).read_text(encoding="utf-8")
    schema = parse_schema(raw)
    if "skill_name" not in kwargs or kwargs["skill_name"] is None:
        kwargs["skill_name"] = Path(path).stem
    return compose(schema, raw, **kwargs)
