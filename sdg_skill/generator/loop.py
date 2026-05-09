"""Per-table generator loop.

The composer builds a single, schema-wide ``skills.md`` prompt. The
generator loop fans that prompt out into one LLM call per table, in
topological order, and threads parent-id pools across calls so child
tables can draw FK values from their parents' freshly emitted rows.

Behaviour notes:

- The loop always walks the order returned by
  :meth:`ParsedSchema.topological_order_with_back_edges` so the same
  back-edge metadata is recorded in the result. Empty parent pools are
  passed through to the LLM untouched; the §4 quality bar in
  ``skills.md`` already tells the model how to bootstrap a cycle.
- The csv parser deliberately tolerates the absence of any column whose
  ``is_generated`` flag is true. The composer's §3 layout instructs the
  LLM to omit those columns from the csv header, so requiring them here
  would force every model into a contradiction.
- A single retry is attempted when the LLM emits text without the
  expected ``\\`\\`\\`csv table=<name>\\`\\`\\`` fence. The retry uses the
  same prompt and is the model's only chance to recover; a second
  failure raises :class:`MalformedCsvFenceError` with a truncated
  payload so the caller can debug without flooding logs.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sdg_skill.generator.llm_clients import (
    LLMClient,
    UsageMetadata,
)
from sdg_skill.generator.llm_clients.vertex import EmptyVertexResponseError
from sdg_skill.generator.token_budget import (
    HARD_CEILING,
    estimate_csv_output_tokens,
)
from sdg_skill.parser.serialize import to_dict as _parsed_to_dict
from sdg_skill.parser.types import ParsedSchema, Table

__all__ = [
    "GenerationResult",
    "HeaderMismatchError",
    "MalformedCsvFenceError",
    "TableEmission",
    "generate",
]

log = logging.getLogger(__name__)

_PAYLOAD_TRUNCATE = 500
_VOLUME_PATTERN = re.compile(r"\*\(rows:\s*(?P<n>\d+)\)\*")


class MalformedCsvFenceError(RuntimeError):
    """The LLM response is missing the expected csv fence for a table."""


class HeaderMismatchError(RuntimeError):
    """The csv header row does not match the table's column order."""


@dataclass(frozen=True)
class TableEmission:
    """One table's parsed result from a single LLM call."""

    table: str
    header: tuple[str, ...]
    rows: list[tuple[str, ...]]
    raw_fence: str
    usage: UsageMetadata
    model: str
    model_version: str
    latency_ms: int


@dataclass(frozen=True)
class GenerationResult:
    """Aggregate of every per-table emission for a single run."""

    skills_md_sha256: str
    parsed_schema_sha256: str
    emissions: list[TableEmission]
    parent_pools: dict[tuple[str, str], list[str]]
    back_edges: set[tuple[str, tuple[str, ...], str]]
    started_at_utc: str
    finished_at_utc: str
    cyclic_tables: set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def generate(
    *,
    skills_md: str,
    parsed: ParsedSchema,
    client: LLMClient,
    rows_per_table: int | None = None,
) -> GenerationResult:
    """Walk every table in dependency order and call ``client`` once each.

    Args:
        skills_md: The composed skill artifact. Carries §0–§6 and the per-table
            DDL summary the LLM uses as context.
        parsed: The :class:`ParsedSchema` whose tables drive the loop.
        client: Any :class:`LLMClient` implementation. The Vertex client is
            the production target; tests inject ``ReplayClient``.
        rows_per_table: Override the row volume parsed from ``skills.md`` §2.
            ``None`` means "trust the volume already encoded in skills.md".

    Returns:
        :class:`GenerationResult` with one :class:`TableEmission` per table,
        plus the parent-id pools accrued across the run.
    """
    started_at = datetime.now(UTC).isoformat()

    ordered, back_edges = parsed.topological_order_with_back_edges()
    cyclic_tables: set[str] = {child for child, _, _ in back_edges} | {
        parent for _, _, parent in back_edges
    }

    parent_pools: dict[tuple[str, str], list[str]] = {}
    emissions: list[TableEmission] = []

    for table in ordered:
        prompt = _build_table_prompt(
            skills_md=skills_md,
            table=table,
            parent_pools=parent_pools,
            rows_per_table=rows_per_table,
        )
        rows_for_table = _resolve_rows_for_table(
            skills_md=skills_md,
            table_name=table.name,
            override=rows_per_table,
        )
        emission = _emit_table(
            client=client,
            table=table,
            prompt=prompt,
            parent_pools=parent_pools,
            rows=rows_for_table,
        )
        emissions.append(emission)
        _accumulate_parent_pools(
            parent_pools=parent_pools,
            table=table,
            emission=emission,
        )

    finished_at = datetime.now(UTC).isoformat()
    return GenerationResult(
        skills_md_sha256=_sha256(skills_md),
        parsed_schema_sha256=_parsed_schema_fingerprint(parsed),
        emissions=emissions,
        parent_pools=parent_pools,
        back_edges=back_edges,
        started_at_utc=started_at,
        finished_at_utc=finished_at,
        cyclic_tables=cyclic_tables,
    )


# ---------------------------------------------------------------------------
# Prompt assembly
# ---------------------------------------------------------------------------


def _build_table_prompt(
    *,
    skills_md: str,
    table: Table,
    parent_pools: Mapping[tuple[str, str], list[str]],
    rows_per_table: int | None,
) -> str:
    """Compose the per-table prompt: skills.md plus a focused directive."""
    expected_columns = _expected_columns(table)
    header_csv = ",".join(expected_columns)

    directive_lines = [
        "## Per-table directive",
        f"Emit ONLY the ```csv table={table.name}``` fence. Do not emit any",
        "other table. Do not preface or follow the fence with prose.",
        "The csv header must list these columns in this exact order:",
        header_csv,
    ]

    if rows_per_table is not None:
        directive_lines.append(
            f"Override §2 volume: emit exactly {rows_per_table} data rows."
        )

    pool_block = _render_parent_pools(table=table, parent_pools=parent_pools)
    if pool_block is not None:
        directive_lines.append("")
        directive_lines.append(pool_block)

    return skills_md.rstrip() + "\n\n" + "\n".join(directive_lines) + "\n"


def _expected_columns(table: Table) -> tuple[str, ...]:
    """Return the columns the csv header must list, in order.

    Generated columns (``is_generated=True``) are excluded because the
    composer instructs the LLM to omit them from emitted csv blocks.
    """
    return tuple(c.name for c in table.columns if not c.is_generated)


def _render_parent_pools(
    *,
    table: Table,
    parent_pools: Mapping[tuple[str, str], list[str]],
) -> str | None:
    """Render the ``Parent ID pools`` directive for this table.

    Returns ``None`` when no FK column has a non-empty pool. Empty pools
    are skipped silently — the §4 cycle-FK bootstrap rule in
    ``skills.md`` already tells the LLM how to act when no parent values
    are available.
    """
    lines: list[str] = []
    for fk in table.foreign_keys:
        for child_col, parent_col in zip(fk.columns, fk.parent_columns, strict=False):
            pool = parent_pools.get((fk.parent_table, parent_col)) or []
            if not pool:
                continue
            preview = ", ".join(pool)
            lines.append(
                f"- {table.name}.{child_col} from "
                f"{fk.parent_table}.{parent_col}: [{preview}]"
            )

    if not lines:
        return None

    return "## Parent ID pools (use these values for FK columns)\n" + "\n".join(lines)


# ---------------------------------------------------------------------------
# Per-table call + parsing
# ---------------------------------------------------------------------------


def _resolve_rows_for_table(
    *,
    skills_md: str,
    table_name: str,
    override: int | None,
) -> int:
    """Return the row count the LLM is asked to emit for ``table_name``.

    Resolution order:

    1. ``override`` when not ``None`` — the CLI's ``--rows-per-table`` flag
       takes precedence over what ``skills.md`` says for every table.
    2. The ``*(rows: N)*`` marker on the table's section header inside
       ``skills.md`` (rendered by the composer from the contract's row count).
    3. Conservative fallback (``50``) when neither source is available —
       still produces a non-zero token-budget estimate.
    """
    if override is not None:
        return override
    pattern = re.compile(
        rf"###\s+{re.escape(table_name)}\b.*?\*\(rows:\s*(?P<n>\d+)\)\*",
        re.DOTALL,
    )
    match = pattern.search(skills_md)
    if match:
        return int(match.group("n"))
    return 50


def _emit_table(
    *,
    client: LLMClient,
    table: Table,
    prompt: str,
    parent_pools: Mapping[tuple[str, str], list[str]],
    rows: int,
) -> TableEmission:
    """Call the client and parse the result.

    Sizes ``max_output_tokens`` per-table from the parsed schema and the
    contract's row count via :func:`estimate_csv_output_tokens`. Retry
    behaviour is split by failure mode:

    * :class:`MalformedCsvFenceError` — text was returned but the parser
      could not find the fenced csv block. Retried once with the same
      prompt and cap (the existing Phase-0 contract).
    * :class:`EmptyVertexResponseError` — the SDK returned no text.
      Classified by ``finish_reason``:

      - **deterministic** (``SAFETY`` / ``RECITATION`` /
        ``PROHIBITED_CONTENT`` / ``BLOCKLIST`` / ``SPII``) or any prompt-
        side block: re-raise without retry. Retrying with the same prompt
        re-trips the same filter; surfacing the diagnostic immediately is
        what the caller actually needs.
      - **MAX_TOKENS**: retry once with the cap raised by 50% (clamped at
        :data:`HARD_CEILING`). Most production callers picked a cap that
        was just under the threshold; one bumped retry usually wins.
      - **other** (``OTHER`` / ``LANGUAGE`` / unknown): retry once with
        the same cap.
    """
    expected_columns = _expected_columns(table)
    pool_view = _flatten_parent_pools(parent_pools)
    cap = estimate_csv_output_tokens(table, rows=rows)

    try:
        result = client.complete(
            prompt,
            table=table.name,
            parent_pools=pool_view,
            max_output_tokens=cap,
        )
        header, rows_out, raw_fence = _parse_csv_fence(
            text=result.text,
            expected_table=table.name,
            expected_columns=expected_columns,
        )
    except EmptyVertexResponseError as empty_exc:
        if empty_exc.is_deterministic:
            # Same prompt + same filter = same outcome. Surface immediately.
            raise
        next_cap = min(int(cap * 1.5), HARD_CEILING) if empty_exc.is_max_tokens else cap
        log.warning(
            "empty response for table=%s on attempt 1 (finish_reason=%s, "
            "block_reason=%s, output_tokens=%s); retrying once with cap=%s",
            table.name,
            empty_exc.finish_reason,
            empty_exc.block_reason,
            empty_exc.output_tokens,
            next_cap,
        )
        result = client.complete(
            prompt,
            table=table.name,
            parent_pools=pool_view,
            max_output_tokens=next_cap,
        )
        header, rows_out, raw_fence = _parse_csv_fence(
            text=result.text,
            expected_table=table.name,
            expected_columns=expected_columns,
        )
    except MalformedCsvFenceError:
        log.warning(
            "missing csv fence for table=%s on attempt 1; retrying once",
            table.name,
        )
        result = client.complete(
            prompt,
            table=table.name,
            parent_pools=pool_view,
            max_output_tokens=cap,
        )
        header, rows_out, raw_fence = _parse_csv_fence(
            text=result.text,
            expected_table=table.name,
            expected_columns=expected_columns,
        )

    return TableEmission(
        table=table.name,
        header=header,
        rows=rows_out,
        raw_fence=raw_fence,
        usage=result.usage,
        model=result.model,
        model_version=result.model_version,
        latency_ms=result.latency_ms,
    )


def _flatten_parent_pools(
    parent_pools: Mapping[tuple[str, str], list[str]],
) -> Mapping[str, list[str]]:
    """Collapse ``(table, column) -> values`` into the wire shape the
    :class:`LLMClient` Protocol declares.

    The Protocol documents ``parent_pools`` as ``Mapping[str, list[str]]``
    so concrete providers do not have to import the loop's tuple key.
    The flattening uses ``"<table>.<column>"`` so the information is
    still recoverable client-side if a future provider chooses to
    consume it.
    """
    flat: dict[str, list[str]] = {}
    for (parent_table, parent_col), values in parent_pools.items():
        flat[f"{parent_table}.{parent_col}"] = list(values)
    return flat


def _parse_csv_fence(
    *,
    text: str,
    expected_table: str,
    expected_columns: tuple[str, ...],
) -> tuple[tuple[str, ...], list[tuple[str, ...]], str]:
    """Pull the matching csv fence out of ``text`` and parse its body.

    Raises:
        MalformedCsvFenceError: no fence for ``expected_table`` was found.
        HeaderMismatchError: the header row disagrees with
            ``expected_columns`` (allowing generated columns to be absent
            since the composer asks the LLM to skip them).
    """
    fence_pattern = re.compile(
        r"```csv\s+table=" + re.escape(expected_table) + r"\b[^\n]*\n"
        r"(?P<body>.*?)\n```",
        flags=re.DOTALL,
    )
    match = fence_pattern.search(text)
    if match is None:
        raise MalformedCsvFenceError(
            f"no csv fence for table={expected_table!r} in response. "
            f"payload[:{_PAYLOAD_TRUNCATE}]={text[:_PAYLOAD_TRUNCATE]!r}"
        )

    body = match.group("body")
    raw_fence = match.group(0)

    reader = csv.reader(io.StringIO(body))
    rows_iter = list(reader)
    if not rows_iter:
        raise MalformedCsvFenceError(
            f"csv fence for table={expected_table!r} is empty. "
            f"payload[:{_PAYLOAD_TRUNCATE}]={text[:_PAYLOAD_TRUNCATE]!r}"
        )

    header = tuple(rows_iter[0])
    rows = [tuple(row) for row in rows_iter[1:] if row]

    _validate_header(
        header=header,
        expected_columns=expected_columns,
        expected_table=expected_table,
    )
    return header, rows, raw_fence


def _validate_header(
    *,
    header: tuple[str, ...],
    expected_columns: tuple[str, ...],
    expected_table: str,
) -> None:
    """Compare the emitted header against the table's column order.

    Equal-length comparison is strict. The header is allowed to be a
    *prefix subsequence* of the expected order to account for generated
    columns the composer told the LLM to omit; in practice the loop
    already excludes those from ``expected_columns`` so the equality
    branch handles the common case. When the LLM emits an unexpected
    column count the loop fails fast.
    """
    if header == expected_columns:
        return
    raise HeaderMismatchError(
        f"csv header for table={expected_table!r} does not match the "
        f"expected column order. expected={list(expected_columns)} "
        f"got={list(header)}"
    )


# ---------------------------------------------------------------------------
# Parent-pool accumulation
# ---------------------------------------------------------------------------


def _accumulate_parent_pools(
    *,
    parent_pools: dict[tuple[str, str], list[str]],
    table: Table,
    emission: TableEmission,
) -> None:
    """Fold the emission's PK columns into the cumulative parent pools.

    Every primary-key column becomes a future child's source pool. Empty
    rows are ignored. Values are stored as raw strings; the loop never
    coerces types because gate G02 in E3 owns type validation.
    """
    pk_columns = _resolve_primary_key_columns(table)
    if not pk_columns:
        return

    header_index = {name: idx for idx, name in enumerate(emission.header)}
    for pk_name in pk_columns:
        idx = header_index.get(pk_name)
        if idx is None:
            # The LLM omitted a PK column from its header. The loop does
            # not synthesise PKs; skip and let G02 catch it later.
            log.warning(
                "table=%s: primary-key column %r missing from emitted header; "
                "no parent pool recorded",
                table.name,
                pk_name,
            )
            continue
        values = [row[idx] for row in emission.rows if idx < len(row)]
        if not values:
            continue
        parent_pools.setdefault((table.name, pk_name), []).extend(values)


def _resolve_primary_key_columns(table: Table) -> tuple[str, ...]:
    """Return the table's primary-key column names.

    Falls back to the per-column ``is_primary_key`` flag when no
    table-level ``primary_key`` tuple is set, so single-column inline PKs
    declared on the column definition are not lost.
    """
    if table.primary_key:
        return table.primary_key
    return tuple(c.name for c in table.columns if c.is_primary_key)


# ---------------------------------------------------------------------------
# Hashing helpers
# ---------------------------------------------------------------------------


def _sha256(text: str) -> str:
    """Return ``sha256:<64 hex>`` for ``text`` encoded as UTF-8."""
    return f"sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def _parsed_schema_fingerprint(parsed: ParsedSchema) -> str:
    """Stable hash for a :class:`ParsedSchema`.

    Computed against the JSON-sortable rendering used by the sidecar so
    two ``ParsedSchema`` instances with identical structural content
    hash the same regardless of construction order.
    """
    payload = _parsed_to_dict(parsed)
    blob = _stable_json(payload)
    return _sha256(blob)


def _stable_json(payload: object) -> str:
    """JSON dump with sorted keys and stable separators."""
    import json as _json

    return _json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


# Keep the volume regex importable for tests and for any future helper
# that wants to inspect §2 volumes from the composed skills.md.
_ = _VOLUME_PATTERN
