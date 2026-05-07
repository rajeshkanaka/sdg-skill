"""Compose `specs.md` (DatasetContract YAML) from a FormState + ParsedSchema.

Round-trip safe: uses `ruamel.yaml` (typ='rt') so comments and key order
survive a load → edit → save cycle.

Public surface
--------------
- `compose(form, parsed) -> str` — returns the YAML text of specs.md.
- `load_yaml(text) -> dict` — parse a YAML doc preserving structure.
- `form_from_yaml(text, parsed=None) -> FormState` — best-effort reverse
  to repopulate the UI state. Unrecognised keys are kept verbatim and
  surfaced via `LoadResponse.issues` if they fail validation later.
- `topological_order(parsed) -> list[str]` — returns table names in
  dependency-respecting order; cycle-tolerant via Kahn's BFS with
  min-unmet-deps tiebreak.

Design choices
--------------
- We never invent fields not present in `schemas/contract-v1.schema.json`.
  Adding a generator means: update the schema's `Generator` enum first.
- FK columns get `do_not_invent: true` in the YAML automatically — they
  must reference an existing parent row.
- `relationships[]` is built from FK metadata; the form may add/override
  but the auto-built minimum set ships always.
- The header banner includes the schema reference's `sha256` so a YAML
  reload knows which DDL it was authored against.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import UTC, datetime

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .models import (
    ColumnChoice,
    FormState,
    ParsedColumn,
    ParsedSchema,
    ParsedTable,
    TableChoice,
)

YAML_HEADER = "# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json\n"

# DDL flavors the SchemaReference enum accepts. "sqlite" and "unknown" — both
# tracked by the parser/UI for completeness — fall back to "ansi" in the
# pinned reference so the contract still validates.
_SCHEMA_REF_FLAVORS = {"postgresql", "mysql", "sqlserver", "oracle", "ansi"}


def _ref_flavor(parser_flavor: str) -> str:
    return parser_flavor if parser_flavor in _SCHEMA_REF_FLAVORS else "ansi"


def _yaml() -> YAML:
    y = YAML(typ="rt")
    y.indent(mapping=2, sequence=4, offset=2)
    y.width = 120
    y.preserve_quotes = True
    return y


def topological_order(parsed: ParsedSchema) -> list[str]:
    """Return table names in dependency-respecting order.

    Uses Kahn's BFS. On a cycle (a column FK pointing into a back-edge),
    falls back to "minimum unmet dependencies" tiebreak so emission still
    finishes deterministically.
    """
    table_names = [t.name for t in parsed.tables]
    deps: dict[str, set[str]] = {n: set() for n in table_names}
    for t in parsed.tables:
        for c in t.columns:
            if (
                c.fk_target is not None
                and c.fk_target[0] in deps
                and c.fk_target[0] != t.name  # ignore self-FK for ordering
            ):
                deps[t.name].add(c.fk_target[0])

    remaining = dict(deps)
    out: list[str] = []
    while remaining:
        ready = [n for n, ds in remaining.items() if not ds]
        if ready:
            ready.sort()  # deterministic
            chosen = ready[0]
        else:
            # Cycle: pick the table with fewest unmet deps, ties → lex.
            chosen = min(remaining, key=lambda n: (len(remaining[n]), n))
        out.append(chosen)
        del remaining[chosen]
        for ds in remaining.values():
            ds.discard(chosen)
    return out


# ---------------------------------------------------------------------------
# Compose
# ---------------------------------------------------------------------------


@dataclass
class _ComposeContext:
    form: FormState
    parsed: ParsedSchema
    table_index: dict[str, ParsedTable]
    column_choice_index: dict[tuple[str, str], ColumnChoice]
    table_choice_index: dict[str, TableChoice]


def compose(form: FormState, parsed: ParsedSchema | None = None) -> str:
    """Render `specs.md` text from form state + (optional) parsed schema.

    `parsed` is needed for FK metadata and column lists. When the API call
    flow is `parse → compose`, the caller already has it; when the CLI
    is invoked, it's parsed on the spot.
    """
    if parsed is None:
        from .parser import parse_ddl

        if form.raw_ddl is None:
            raise ValueError(
                "compose() needs either a ParsedSchema or form.raw_ddl set"
            )
        parsed = parse_ddl(form.raw_ddl, form.ddl_flavor)

    ctx = _ComposeContext(
        form=form,
        parsed=parsed,
        table_index={t.name: t for t in parsed.tables},
        column_choice_index={
            (tc.name, cc.name): cc for tc in form.tables for cc in tc.columns
        },
        table_choice_index={tc.name: tc for tc in form.tables},
    )

    doc = _build_root(ctx)
    buf = io.StringIO()
    buf.write(YAML_HEADER)
    _yaml().dump(doc, buf)
    return buf.getvalue()


def _build_root(ctx: _ComposeContext) -> CommentedMap:
    root = CommentedMap()
    root["apiVersion"] = "sdg-skill.io/v1"
    root["kind"] = "DatasetContract"
    root["metadata"] = _build_metadata(ctx)
    if ctx.form.requires:
        root["requires"] = CommentedMap(ctx.form.requires.items())
    root["spec"] = _build_spec(ctx)
    return root


def _build_metadata(ctx: _ComposeContext) -> CommentedMap:
    md = CommentedMap()
    md["name"] = ctx.form.name
    md["description"] = (
        ctx.form.description
        or f"Synthetic dataset contract authored by sdg-skill from {ctx.form.schema_path}."
    )
    md["owner"] = ctx.form.owner or "unowned"
    labels = CommentedMap()
    labels["compliance"] = ctx.form.compliance
    labels["generated_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    labels["generator"] = "sdg-skill-authoring/0.1.0"
    md["labels"] = labels
    return md


def _build_spec(ctx: _ComposeContext) -> CommentedMap:
    spec = CommentedMap()
    spec["schema_reference"] = _build_schema_reference(ctx)
    spec["defaults"] = _build_defaults(ctx)
    null_policy = _build_null_policy(ctx)
    if null_policy is not None:
        spec["null_policy"] = null_policy
    llm = _build_llm(ctx)
    if llm is not None:
        spec["llm"] = llm
    spec["tables"] = _build_tables(ctx)
    rels = _build_relationships(ctx)
    if rels:
        spec["relationships"] = rels
    if ctx.form.banned:
        spec["banned"] = CommentedSeq(ctx.form.banned)
    return spec


def _fk_dot_paths(parsed: ParsedSchema) -> list[str]:
    """Return 'tableName.columnName' for every FK column, lex-sorted for
    determinism. Used by _build_llm to auto-populate do_not_invent."""
    out: list[str] = []
    for t in parsed.tables:
        for c in t.columns:
            if c.fk_target is not None:
                out.append(f"{t.name}.{c.name}")
    return sorted(out)


def _build_llm(ctx: _ComposeContext) -> CommentedMap | None:
    """Build the spec.llm directives block.

    Always emits `do_not_invent[]` when the parsed schema has any FK
    column — those rows MUST come from the parent, never be synthesized.
    User-set fields layer on top. When `compliance != none`, the
    composer also defaults `content_safety.pii_invention_policy` to
    `forbid` so the LLM doesn't leak invented identities.

    Returns None when nothing is set AND no FK columns exist (toy
    schemas).
    """
    fk_paths = _fk_dot_paths(ctx.parsed)
    user_set_any = any(
        v is not None
        for v in (
            ctx.form.llm_preferred_model,
            ctx.form.llm_token_budget_per_row,
            ctx.form.llm_batch_size,
            ctx.form.llm_output_format,
            ctx.form.llm_realism_target,
            ctx.form.llm_domain_voice,
        )
    )
    if not fk_paths and not user_set_any and ctx.form.compliance == "none":
        return None

    llm = CommentedMap()
    if ctx.form.llm_preferred_model:
        llm["preferred_model"] = ctx.form.llm_preferred_model
    if ctx.form.llm_token_budget_per_row is not None:
        llm["token_budget_per_row"] = int(ctx.form.llm_token_budget_per_row)
    if ctx.form.llm_batch_size is not None:
        llm["batch_size"] = int(ctx.form.llm_batch_size)
    if ctx.form.llm_output_format:
        llm["output_format"] = ctx.form.llm_output_format

    if ctx.form.compliance != "none":
        cs = CommentedMap()
        cs["pii_invention_policy"] = "forbid"
        llm["content_safety"] = cs

    if fk_paths:
        llm["do_not_invent"] = CommentedSeq(fk_paths)

    if ctx.form.llm_realism_target or ctx.form.llm_domain_voice:
        ph = CommentedMap()
        if ctx.form.llm_realism_target:
            ph["realism_target"] = ctx.form.llm_realism_target
        if ctx.form.llm_domain_voice:
            ph["domain_voice"] = ctx.form.llm_domain_voice
        llm["prompt_hints"] = ph

    return llm if len(llm) > 0 else None


def _build_null_policy(ctx: _ComposeContext) -> CommentedMap | None:
    """Emit `spec.null_policy` when the user has set a default mechanism, a
    default rate, or any per-column null_rate. Returns None when nothing is
    set so the YAML stays minimal.

    Research §C, Rubin 1976: stating MCAR/MAR/MNAR alongside the rate is the
    single most-overlooked statistical control.
    """
    per_column = []
    for tc in ctx.form.tables:
        for cc in tc.columns:
            if cc.null_rate is None:
                continue
            entry = CommentedMap()
            entry["table"] = tc.name
            entry["column"] = cc.name
            entry["rate"] = float(cc.null_rate)
            per_column.append(entry)

    has_default = (
        ctx.form.null_policy_default is not None
        or ctx.form.null_policy_mechanism is not None
    )
    if not has_default and not per_column:
        return None

    np = CommentedMap()
    if ctx.form.null_policy_default is not None:
        np["default_null_rate"] = float(ctx.form.null_policy_default)
    if ctx.form.null_policy_mechanism is not None:
        np["mechanism"] = ctx.form.null_policy_mechanism
    if per_column:
        seq = CommentedSeq(per_column)
        np["per_column"] = seq
    return np


def _build_schema_reference(ctx: _ComposeContext) -> CommentedMap:
    sr = CommentedMap()
    sr["path"] = ctx.form.schema_path
    sr["sha256"] = ctx.form.schema_sha256 or ctx.parsed.sha256
    sr["ddl_flavor"] = _ref_flavor(ctx.form.ddl_flavor or ctx.parsed.ddl_flavor)
    if ctx.form.schema_ddl_version:
        sr["ddl_version"] = ctx.form.schema_ddl_version
    if ctx.form.schema_pinned_at:
        sr["pinned_at"] = ctx.form.schema_pinned_at
    return sr


def _build_defaults(ctx: _ComposeContext) -> CommentedMap:
    d = CommentedMap()
    d["locale"] = ctx.form.locale
    if ctx.form.compliance == "pii" or ctx.form.compliance in {"hipaa", "pci"}:
        d["pii_policy"] = "synthetic"
    return d


def _build_tables(ctx: _ComposeContext) -> CommentedMap:
    tables = CommentedMap()
    order = topological_order(ctx.parsed)
    for name in order:
        if name not in ctx.table_index:
            continue
        table_choice = ctx.table_choice_index.get(name)
        if table_choice and not table_choice.enabled:
            continue
        tables[name] = _build_table(ctx, ctx.table_index[name], table_choice)
    return tables


def _build_table(
    ctx: _ComposeContext, parsed_table: ParsedTable, choice: TableChoice | None
) -> CommentedMap:
    tbl = CommentedMap()
    rows = (choice.rows if choice and choice.rows is not None else None) or 100
    tbl["rows"] = rows
    cols_map = CommentedMap()
    for c in parsed_table.columns:
        col_choice = ctx.column_choice_index.get((parsed_table.name, c.name))
        cols_map[c.name] = _build_column(c, col_choice)
    tbl["columns"] = cols_map
    return tbl


def _build_column(
    parsed_col: ParsedColumn, choice: ColumnChoice | None
) -> CommentedMap:
    col = CommentedMap()
    if parsed_col.fk_target is not None:
        col["generator"] = "core.fk_reference"
        col["do_not_invent"] = True
        col["references"] = f"{parsed_col.fk_target[0]}.{parsed_col.fk_target[1]}"
        # FK columns can still carry user-supplied null_rate / pii — the
        # FK generator handles existence, the user's null_rate handles
        # density. Pre-fix the FK branch returned early and silently
        # dropped these fields.
        if choice and choice.null_rate is not None:
            col["null_rate"] = float(choice.null_rate)
        if choice and choice.pii:
            col["pii"] = CommentedMap({"is_pii": True, "policy": "synthetic"})
        return col
    if choice and choice.generator:
        col["generator"] = choice.generator
    if choice and choice.distribution:
        col["distribution"] = CommentedMap(choice.distribution.items())
    if choice and choice.null_rate is not None:
        col["null_rate"] = float(choice.null_rate)
    if choice and choice.pii:
        col["pii"] = CommentedMap({"is_pii": True, "policy": "synthetic"})
    if "generator" not in col:
        # No user input at all (or only null_rate / pii). Schema requires
        # `generator`, so leave a safe fallback. ``core.lorem_short`` is
        # the right default for non-FK columns; FK columns are handled
        # by the early-return branch above and never reach here.
        col["generator"] = "core.lorem_short"
    # Move generator to the top so the YAML reads naturally.
    if list(col.keys())[0] != "generator":
        col.move_to_end("generator", last=False)
    return col


def _build_relationships(ctx: _ComposeContext) -> CommentedSeq:
    """Build the schema-compliant `rows_per_parent` relationship list.

    The contract schema (`#/$defs/Relationship`) requires exactly:
      kind=rows_per_parent, child, parent, mean (>0), distribution (enum).
    We synthesize one entry per (child_table, parent_table) FK edge, with
    a default poisson(mean=5) per-parent fan-out — the user can override
    in the UI later.
    """
    rels = CommentedSeq()
    seen: set[tuple[str, str]] = set()
    for t in ctx.parsed.tables:
        for c in t.columns:
            if c.fk_target is None:
                continue
            parent = c.fk_target[0]
            if parent == t.name:  # self-FK: skip
                continue
            key = (t.name, parent)
            if key in seen:
                continue
            seen.add(key)
            r = CommentedMap()
            r["kind"] = "rows_per_parent"
            r["child"] = t.name
            r["parent"] = parent
            r["mean"] = 5
            r["distribution"] = "poisson"
            rels.append(r)
    return rels


# ---------------------------------------------------------------------------
# Load (round-trip)
# ---------------------------------------------------------------------------


def load_yaml(text: str) -> CommentedMap:
    if text.startswith("# yaml-language-server"):
        # ruamel keeps the comment, but we strip it for an internal parse pass.
        pass
    return _yaml().load(text)


def form_from_yaml(text: str, parsed: ParsedSchema | None = None) -> FormState:
    """Reverse of compose(): repopulate a FormState from an existing YAML.

    Best-effort. Unknown keys are silently dropped on the FormState; they
    survive the round-trip because the next compose() rebuilds from
    parsed schema, and validation on the YAML round-trip happens via
    `validator.validate_yaml`.
    """
    doc = load_yaml(text) or {}
    metadata = doc.get("metadata") or {}
    spec = doc.get("spec") or {}
    defaults = spec.get("defaults") or {}
    labels = metadata.get("labels") or {}
    requires = doc.get("requires") or {}

    tables_in = spec.get("tables") or {}
    tables: list[TableChoice] = []
    if isinstance(tables_in, dict):
        for tname, tdef in tables_in.items():
            tdef = tdef or {}
            cols_in = (tdef.get("columns") or {}) if isinstance(tdef, dict) else {}
            col_choices = []
            for cname, cdef in cols_in.items():
                cdef = cdef or {}
                gen = cdef.get("generator") if isinstance(cdef, dict) else None
                pii_block = cdef.get("pii") if isinstance(cdef, dict) else None
                pii = bool(
                    pii_block.get("is_pii")
                    if isinstance(pii_block, dict)
                    else pii_block
                )
                col_choices.append(
                    ColumnChoice(
                        name=str(cname),
                        generator=str(gen) if gen else None,
                        pii=pii,
                        null_rate=cdef.get("null_rate")
                        if isinstance(cdef, dict)
                        else None,
                        distribution=(
                            dict(cdef.get("distribution"))
                            if isinstance(cdef.get("distribution"), dict)
                            else None
                        ),
                    )
                )
            tables.append(
                TableChoice(
                    name=str(tname),
                    rows=tdef.get("rows") if isinstance(tdef, dict) else None,
                    columns=col_choices,
                    enabled=True,
                )
            )

    # Read pinned reference; fall back to legacy `schema_ref` string.
    schema_reference = spec.get("schema_reference")
    if isinstance(schema_reference, dict):
        schema_path = str(schema_reference.get("path") or "./schema.sql")
        ref_sha256 = str(schema_reference.get("sha256") or "")
        ref_flavor = str(schema_reference.get("ddl_flavor") or "")
        ddl_version = schema_reference.get("ddl_version")
        pinned_at = schema_reference.get("pinned_at")
    else:
        schema_path = str(spec.get("schema_ref") or "./schema.sql")
        ref_sha256 = ""
        ref_flavor = ""
        ddl_version = None
        pinned_at = None

    sha256 = ref_sha256 or (parsed.sha256 if parsed else "")
    flavor = ref_flavor or (parsed.ddl_flavor if parsed else "postgresql")

    # Read null_policy block back onto FormState + each ColumnChoice.
    null_policy = spec.get("null_policy") or {}
    np_default = (
        null_policy.get("default_null_rate") if isinstance(null_policy, dict) else None
    )
    np_mech = null_policy.get("mechanism") if isinstance(null_policy, dict) else None
    per_column = (
        null_policy.get("per_column") if isinstance(null_policy, dict) else None
    ) or []
    if isinstance(per_column, list):
        # Build a lookup so we can stamp null_rate back onto the matching column.
        index: dict[tuple[str, str], float] = {}
        for entry in per_column:
            if not isinstance(entry, dict):
                continue
            t = entry.get("table")
            c = entry.get("column")
            r = entry.get("rate")
            if (
                isinstance(t, str)
                and isinstance(c, str)
                and isinstance(r, (int, float))
            ):
                index[(t, c)] = float(r)
        for tc in tables:
            for cc in tc.columns:
                key = (tc.name, cc.name)
                if key in index and cc.null_rate is None:
                    cc.null_rate = index[key]

    # Read spec.llm fields back onto FormState (best-effort; do_not_invent
    # is always re-derived from FK on next compose so we don't store it).
    llm = spec.get("llm") or {}
    if not isinstance(llm, dict):
        llm = {}
    llm_preferred_model = llm.get("preferred_model")
    llm_token_budget = llm.get("token_budget_per_row")
    llm_batch_size = llm.get("batch_size")
    llm_output_format = llm.get("output_format")
    llm_prompt_hints = llm.get("prompt_hints") or {}
    if not isinstance(llm_prompt_hints, dict):
        llm_prompt_hints = {}
    llm_realism = llm_prompt_hints.get("realism_target")
    llm_voice = llm_prompt_hints.get("domain_voice")

    return FormState(
        name=str(metadata.get("name", "untitled")),
        description=str(metadata.get("description", "")),
        owner=str(metadata.get("owner", "")),
        compliance=str(labels.get("compliance", "none")) or "none",
        locale=str(defaults.get("locale", "en-IN")),
        schema_path=schema_path,
        schema_sha256=sha256,
        ddl_flavor=flavor,
        schema_pinned_at=str(pinned_at) if pinned_at else None,
        schema_ddl_version=str(ddl_version) if ddl_version else None,
        null_policy_default=float(np_default) if np_default is not None else None,
        null_policy_mechanism=np_mech if np_mech in {"MCAR", "MAR", "MNAR"} else None,
        llm_preferred_model=str(llm_preferred_model) if llm_preferred_model else None,
        llm_token_budget_per_row=int(llm_token_budget)
        if isinstance(llm_token_budget, (int, float))
        else None,
        llm_batch_size=int(llm_batch_size)
        if isinstance(llm_batch_size, (int, float))
        else None,
        llm_output_format=llm_output_format
        if llm_output_format in {"csv", "json", "jsonl", "sql_insert"}
        else None,
        llm_realism_target=llm_realism
        if llm_realism in {"low", "medium", "high"}
        else None,
        llm_domain_voice=str(llm_voice) if llm_voice else None,
        requires={k: str(v) for k, v in dict(requires).items()},
        tables=tables,
        banned=list(spec.get("banned") or []),
    )
