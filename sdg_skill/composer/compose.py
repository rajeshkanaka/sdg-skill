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


#: Hard cap on the FK-shape-derived row count. Keeps demo wall-clock and
#: cost bounded for parents with many children, and stays well under any
#: realistic ``max_output_tokens`` cap when the per-table sizer in
#: :mod:`sdg_skill.generator.token_budget` is in play. The authored
#: ``specs.md`` ``rows`` field and the CLI ``--rows`` flag both bypass this
#: cap when an explicit higher value is requested.
DEFAULT_ROW_CAP: int = 40


def _default_row_counts(schema: ParsedSchema) -> dict[str, int]:
    """FK-shape-aware default per-table row count, capped at ``DEFAULT_ROW_CAP``.

    Buckets:

    * Tiny lookup tables (no FKs and ≤ 4 columns) → ``5``. Enough to give
      validators something to score without wasting tokens.
    * Parents of one or more child tables → ``max(20, 10 × child_count)``,
      then capped at :data:`DEFAULT_ROW_CAP`. The cap stops a parent of ten
      children from billing four-figure row counts; FK fan-out variety is
      preserved up to the cap.
    * Body tables → ``25``. Comfortably above the statistical-noise floor
      for the distribution gate (G07) and the null-rate gate (G08).

    Anything above the cap is opted-in explicitly via the contract's
    ``rows`` field or the CLI ``--rows`` / ``--rows-per-table`` flag.
    """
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
            counts[table.name] = min(
                max(20, 10 * children[table.name]),
                DEFAULT_ROW_CAP,
            )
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


def _contract_table_specs(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return ``{table_name: TableSpec mapping}`` from a contract.

    Tolerant: returns ``{}`` for any contract shape that is missing the
    expected keys. The contract is JSON-Schema-validated upstream; this
    function is the safe last-mile lookup helper used by the template
    render context.
    """
    if not isinstance(contract, dict):
        return {}
    spec = contract.get("spec")
    if not isinstance(spec, dict):
        return {}
    tables = spec.get("tables")
    if not isinstance(tables, dict):
        return {}
    return {name: spec for name, spec in tables.items() if isinstance(spec, dict)}


def _contract_row_counts(contract: dict[str, Any] | None) -> dict[str, int]:
    """Pull per-table ``rows`` targets from the authored contract."""
    out: dict[str, int] = {}
    for tname, tspec in _contract_table_specs(contract).items():
        rows = tspec.get("rows")
        if isinstance(rows, int) and rows > 0:
            out[tname] = rows
    return out


def _contract_column_specs(
    contract: dict[str, Any] | None, table_name: str
) -> dict[str, dict[str, Any]]:
    """Return ``{column_name: ColumnSpec mapping}`` for one table."""
    table_spec = _contract_table_specs(contract).get(table_name) or {}
    cols = table_spec.get("columns")
    if not isinstance(cols, dict):
        return {}
    return {name: spec for name, spec in cols.items() if isinstance(spec, dict)}


def _contract_llm_directives(
    contract: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Pull the optional ``spec.llm`` directives block."""
    if not isinstance(contract, dict):
        return None
    spec = contract.get("spec")
    if not isinstance(spec, dict):
        return None
    llm = spec.get("llm")
    if not isinstance(llm, dict):
        return None
    return llm


def _contract_banned(contract: dict[str, Any] | None) -> list[str]:
    """Pull the optional ``spec.banned`` English bullet list."""
    if not isinstance(contract, dict):
        return []
    spec = contract.get("spec")
    if not isinstance(spec, dict):
        return []
    banned = spec.get("banned")
    if not isinstance(banned, list):
        return []
    return [b for b in banned if isinstance(b, str)]


def compose(
    schema: ParsedSchema,
    raw_sql: str,
    *,
    skill_name: str | None = None,
    description: str | None = None,
    row_counts: dict[str, int] | None = None,
    version: int = 1,
    now: datetime | None = None,
    contract: dict[str, Any] | None = None,
    contract_sha256: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Render a skills.md prompt artifact for ``schema``.

    Returns ``(skills_md_text, meta)`` where ``meta`` carries the
    schema/spec hashes, table count, row totals — to be folded into
    provenance.json by the caller.

    When ``contract`` is supplied (the authored ``specs.md`` already
    JSON-Schema-validated by ``contract_loader.load_contract``), the
    rendered skill carries per-column generator/distribution/null-rate/
    PII hints, FK ``do_not_invent`` markers, the ``llm`` directives
    block, and the ``banned`` list — all the rich grammar the
    investigation in ``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``
    flagged as ignored on the runtime path.
    """
    name = skill_name or "synthetic-data-skill"
    desc = (
        description
        or f"Generate seed data for {len(schema.tables)} tables, {len(schema.enums)} enums."
    )
    # Precedence: explicit row_counts kwarg (CLI --rows override) > authored
    # contract per-table rows > heuristic default. The CLI override wins
    # because it is the user's most-recent declaration of intent.
    if row_counts is not None:
        counts = row_counts
    else:
        from_contract = _contract_row_counts(contract)
        if from_contract:
            heuristic = _default_row_counts(schema)
            counts = {**heuristic, **from_contract}
        else:
            counts = _default_row_counts(schema)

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

    column_specs_by_table: dict[str, dict[str, dict[str, Any]]] = {
        t.name: _contract_column_specs(contract, t.name) for t in ordered
    }
    llm_directives = _contract_llm_directives(contract)
    banned_bullets = _contract_banned(contract)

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
        contract_present=bool(contract),
        column_specs_by_table=column_specs_by_table,
        llm_directives=llm_directives,
        banned_bullets=banned_bullets,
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
        "contract_sha256": contract_sha256,
        "contract_present": bool(contract),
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
