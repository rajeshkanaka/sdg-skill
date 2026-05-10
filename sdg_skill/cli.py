"""sdg-skill CLI.

Phase-0 surface: every verb is wired end-to-end.

* ``compose <schema>``                 — schema.sql to skills.md (and
  parsed_schema.json + compose_meta.json sidecars).
* ``generate <skills_md> --provider vertex --parsed-schema <p> --out-dir <d>``
  — call the Vertex Gemini provider, emit one CSV per table, write
  manifest.json and provenance.json next to the data dir.
* ``validate <run_dir>``               — run gates G01–G10 over the
  generated CSVs, write validation_report.json, refresh manifest +
  provenance so the trio stays in sync. Exit 0 on pass, 2 on fail.
* ``demo --schema <s> --provider vertex`` — chain the three verbs in
  one run; emits a summary table with table count, row totals, gate
  summary, USD cost, and wall-clock seconds.

Output discipline: all human-readable output (rich tables, status
lines) goes to **stderr**. Only the generated skill artifact (legacy
Phase-0 filename: specs.md; canonical post-pivot filename: skills.md) or
JSON report goes to **stdout**, so callers can pipe
(``sdg-skill compose foo.sql --stdout | pbcopy``).

The ``generate`` and ``demo`` verbs only accept ``--provider vertex``
in Phase 0. Other provider names (anthropic, openai, ollama) are
reserved for Phase 1 and rejected up front with a typed error message;
the CLI deliberately ships no offline-mode toggle so an operator
cannot accidentally bill a "real" run that produced no data.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from sdg_skill import __version__
from sdg_skill.composer.compose import compose_from_file
from sdg_skill.composer.contract_loader import (
    ContractLoadError,
    LoadedContract,
    load_contract,
)
from sdg_skill.generator.llm_clients.vertex import (
    EmptyVertexResponseError,
    MissingVertexEnvError,
    VertexClient,
)
from sdg_skill.generator.loop import (
    HeaderMismatchError,
    MalformedCsvFenceError,
)
from sdg_skill.generator.loop import (
    generate as run_generate,
)
from sdg_skill.generator.pricing import UnknownPricingError, usd_cost
from sdg_skill.io.manifest import build_manifest, write_manifest
from sdg_skill.io.provenance import (
    ProvenanceInputs,
    build_provenance,
    current_git_commit,
    current_platform,
    current_python_version,
    write_provenance,
)
from sdg_skill.io.run_id import generate as generate_run_id
from sdg_skill.io.validation_report import (
    build_validation_report,
    write_validation_report,
)
from sdg_skill.parser.serialize import (
    ParsedSchemaVersionError,
)
from sdg_skill.parser.serialize import (
    dump as dump_parsed_schema,
)
from sdg_skill.parser.serialize import (
    load as load_parsed_schema,
)
from sdg_skill.validator.g09_well_formed import check as check_well_formed
from sdg_skill.validator.runner import (
    validate_run as _validate_run,
)

# Load .env at CLI import so SDG_SKILL_VERTEX_MODEL and the GOOGLE_*
# bootstrap vars are visible to every verb without per-call boilerplate.
# No-op when .env is absent. Existing shell exports always win.
load_dotenv()

# Phase-0 ships only the Vertex provider. The list below is the typed
# allow-list the ``generate`` verb compares against; the names that
# appear after "vertex" are Phase-1 reservations and are rejected with a
# clear message until the providers actually exist.
_SUPPORTED_PROVIDERS_PHASE_0: tuple[str, ...] = ("vertex",)
_RESERVED_PROVIDERS_PHASE_1: tuple[str, ...] = ("anthropic", "openai", "ollama")


def _print_empty_vertex_diagnostic(exc: EmptyVertexResponseError) -> None:
    """Render the structured diagnostic for an empty Vertex response.

    The CLI surfaces every field on the error so a future operator sees
    the cause in one read instead of running ``git log`` and rerunning.
    Each branch maps a documented ``finish_reason`` (or a populated
    ``block_reason``) to a concrete remediation hint.
    """
    err.print(f"[red]error:[/red] {exc}")

    if exc.safety_ratings:
        rendered = ", ".join(
            f"{r['category']}={r['probability']}" for r in exc.safety_ratings
        )
        err.print(f"  safety_ratings: {rendered}")

    hint = _empty_response_remediation_hint(
        finish_reason=exc.finish_reason,
        block_reason=exc.block_reason,
        output_tokens=exc.output_tokens,
    )
    err.print(f"  remediation: {hint}")


def _empty_response_remediation_hint(
    *,
    finish_reason: str | None,
    block_reason: str | None,
    output_tokens: int,
) -> str:
    """One-line remediation hint keyed on the documented finish_reason."""
    if finish_reason == "MAX_TOKENS":
        return (
            f"output_tokens={output_tokens} hit the per-call cap; lower "
            "--rows-per-table or report the (table, row count) pair so the "
            "estimator can be tuned"
        )
    if finish_reason in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}:
        return (
            "the model self-blocked the candidate; tune safety_settings "
            "in vertex.py or revise the prompt to avoid the harm category"
        )
    if finish_reason == "RECITATION":
        return (
            "the model approached training-data recitation; re-run with a "
            "higher temperature or reduce rows for this table"
        )
    if block_reason is not None:
        return (
            f"the prompt itself was blocked (block_reason={block_reason}); "
            "tune safety_settings or revise the prompt content"
        )
    if finish_reason in {None, "OTHER", "LANGUAGE"}:
        return (
            "transient or unclassified empty response; re-run once. If the "
            "failure persists, report the table name and parsed_schema."
        )
    return f"unrecognised finish_reason={finish_reason!r}; report this run."


app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=(
        "Read schema.sql plus authored specs.md, write a portable AI skill "
        "(skills.md). Any LLM follows the skill to produce constraint-valid seed data."
    ),
)

err = Console(stderr=True)


def _version_callback(value: bool) -> None:
    if value:
        print(f"sdg-skill {__version__}")
        raise typer.Exit()


@app.callback()
def _cb(
    _version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Print version and exit.",
    ),
) -> None:
    """sdg-skill — schema + specs.md → skills.md → any LLM produces data."""


@app.command()
def version() -> None:
    """Print the package version and exit."""
    print(f"sdg-skill {__version__}")


@app.command()
def compose(
    schema_path: Path = typer.Argument(
        ..., exists=True, dir_okay=False, readable=True, help="Path to schema.sql"
    ),
    out_path: str
    | None = typer.Option(
        None,
        "--out",
        "-o",
        help=(
            "Output path. Pass '-' or use --stdout to write to stdout. "
            "Defaults to runs/<run-id>/specs.md in the legacy Phase-0 CLI; "
            "post-pivot canonical filename is skills.md."
        ),
    ),
    spec_path: Path
    | None = typer.Option(
        None,
        "--spec",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help=(
            "Path to the authored specs.md DatasetContract YAML. When "
            "supplied, the contract is JSON-Schema-validated, its pinned "
            "schema_reference.sha256 is checked against the DDL, and its "
            "rich grammar (per-column generators, distributions, null_rate, "
            "PII tags, do_not_invent FK markers, llm directives, banned "
            "list) is folded into the rendered skills.md. The authored "
            "YAML is also copied into the run dir as specs.md so the "
            "validate verb later reads the team's contract — not a stub."
        ),
    ),
    use_stdout: bool = typer.Option(
        False,
        "--stdout",
        help="Write the generated skill artifact to stdout (suppresses summary table; equivalent to --out -).",
    ),
    skill_name: str
    | None = typer.Option(
        None, "--name", help="Skill name (defaults to schema filename stem)."
    ),
    description: str
    | None = typer.Option(
        None, "--description", help="One-line description folded into frontmatter."
    ),
    rows_per_table: int
    | None = typer.Option(None, "--rows", help="Override row volume for every table."),
    no_validate: bool = typer.Option(
        False, "--no-validate", help="Skip the G09 well-formed check after rendering."
    ),
) -> None:
    """Compose a generated skills.md prompt artifact from a PostgreSQL schema.sql.

    Sidecars written into the same directory as the skills.md output:

    - parsed_schema.json — the structured ParsedSchema (consumed later by
      `generate --parsed-schema` so generation stays deterministic).
    - compose_meta.json — schema_hash, spec_hash, contract_sha256 (when
      `--spec` is used), table count, byte size — the provenance breadcrumb.
    - specs.md — when `--spec` is supplied, the authored YAML is copied
      verbatim alongside the generated skills.md (unless `--out` is itself
      named specs.md, in which case the copy is skipped to avoid clobber).

    The default output destination when `--out` is omitted is
    `runs/<run-id>/specs.md` (Phase-0 path); this is the legacy filename.
    The post-pivot canonical artefact name is `skills.md` — pass
    `--out runs/<run-id>/skills.md` to land it there explicitly.
    """

    raw = schema_path.read_bytes()
    if b"\x00" in raw:
        err.print(
            f"[red]error:[/red] {schema_path} contains NUL bytes — refusing to parse."
        )
        raise typer.Exit(code=2)
    if len(raw) > 5 * 1024 * 1024:
        err.print(f"[red]error:[/red] {schema_path} > 5 MB — refusing to parse.")
        raise typer.Exit(code=2)

    to_stdout = use_stdout or out_path == "-"
    out_file: Path | None
    if to_stdout:
        out_file = None
    elif out_path is None:
        run_id = generate_run_id()
        out_file = Path("runs") / run_id / "specs.md"
    else:
        out_file = Path(out_path)

    if out_file is not None:
        out_file.parent.mkdir(parents=True, exist_ok=True)

    row_counts: dict[str, int] | None = None
    if rows_per_table is not None:
        from sdg_skill.parser.schema_parser import parse_schema

        try:
            parsed = parse_schema(schema_path.read_text(encoding="utf-8"))
        except Exception as exc:
            err.print(f"[red]error:[/red] could not parse {schema_path}: {exc}")
            raise typer.Exit(code=2) from exc
        row_counts = {t.name: rows_per_table for t in parsed.tables}

    loaded_contract: LoadedContract | None = None
    if spec_path is not None:
        try:
            loaded_contract = load_contract(
                spec_path, raw_sql=schema_path.read_text(encoding="utf-8")
            )
        except ContractLoadError as exc:
            err.print(f"[red]error:[/red] {exc}")
            raise typer.Exit(code=2) from exc
        if loaded_contract.schema_pin_verified:
            err.print(
                "[green]✓[/green] contract loaded; spec.schema_reference.sha256 "
                "matches the supplied DDL"
            )
        else:
            err.print(
                "[yellow]note:[/yellow] contract loaded; legacy spec.schema_ref "
                "form has no SHA pin to verify — DDL drift will not be caught"
            )

    try:
        text, meta = compose_from_file(
            schema_path,
            skill_name=skill_name,
            description=description,
            row_counts=row_counts,
            now=datetime.now(UTC),
            contract=loaded_contract.contract if loaded_contract else None,
            contract_sha256=(
                loaded_contract.contract_sha256 if loaded_contract else None
            ),
        )
    except Exception as exc:
        err.print(f"[red]error:[/red] compose failed: {exc}")
        raise typer.Exit(code=2) from exc

    if to_stdout:
        sys.stdout.write(text)
        return

    assert out_file is not None
    out_file.write_text(text, encoding="utf-8")
    meta_path = out_file.parent / "compose_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")

    # When the user supplied --spec, drop a copy of the authored contract
    # into the run dir alongside the rendered skill so the downstream
    # validate verb reads the team's contract (not a synthesised stub).
    # Skip when the rendered skill already lives in a file literally
    # called specs.md (legacy Phase-0 path); the run dir would then be
    # the rendered skill, not a sibling of it.
    if loaded_contract is not None and out_file.name != "specs.md":
        run_specs_path = out_file.parent / "specs.md"
        run_specs_path.write_text(
            loaded_contract.path.read_text(encoding="utf-8"), encoding="utf-8"
        )

    # Drop a parsed-schema sidecar next to compose_meta.json so the
    # ``generate`` verb can rehydrate the same ParsedSchema the composer
    # used, without re-parsing the SQL.
    from sdg_skill.parser.schema_parser import parse_schema as _parse_schema

    parsed_schema_path = out_file.parent / "parsed_schema.json"
    try:
        parsed_for_sidecar = _parse_schema(schema_path.read_text(encoding="utf-8"))
        dump_parsed_schema(parsed_for_sidecar, parsed_schema_path)
    except Exception as exc:  # noqa: BLE001 — sidecar is best-effort.
        err.print(
            f"[yellow]warning:[/yellow] could not write parsed_schema.json: {exc}"
        )
        parsed_schema_path = None  # type: ignore[assignment]

    table = Table(title="Compose summary", show_lines=False)
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("skill artifact", str(out_file.resolve()))
    table.add_row("compose_meta.json", str(meta_path.resolve()))
    if parsed_schema_path is not None:
        table.add_row("parsed_schema.json", str(parsed_schema_path.resolve()))
    table.add_row("schema_hash", meta["schema_hash"])
    table.add_row("spec_hash", meta["spec_hash"])
    table.add_row("tables", str(meta["table_count"]))
    table.add_row("enums", str(meta["enum_count"]))
    table.add_row("rows target (sum)", str(meta["total_rows_target"]))
    table.add_row("bytes", str(out_file.stat().st_size))
    err.print(table)

    if not no_validate:
        result = check_well_formed(text)
        if result.passed:
            err.print(
                f"[green]✓ G09 skill_well_formed: PASS[/green] "
                f"({result.metrics['headings_found']}/{result.metrics['headings_required']} "
                f"headings, {result.metrics['bytes']} bytes)"
            )
        else:
            err.print(f"[red]✗ G09 skill_well_formed: FAIL[/red] — {result.detail}")
            err.print(
                f"[dim](generated skill artifact is still on disk at {out_file} for debugging)[/dim]"
            )
            raise typer.Exit(code=2)


@app.command()
def generate(
    skills_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Path to the composed skills.md file.",
    ),
    parsed_schema_path: Path = typer.Option(
        ...,
        "--parsed-schema",
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Path to the parsed-schema JSON sidecar emitted by sdg-skill compose.",
    ),
    out_dir: Path = typer.Option(
        ...,
        "--out-dir",
        help=(
            "Directory to write per-table CSVs (created if missing). The run "
            "dir (where manifest.json + provenance.json land) is the parent "
            "directory when --out-dir is named 'data'; otherwise --out-dir "
            "doubles as the run dir."
        ),
    ),
    provider: str = typer.Option(
        "vertex",
        "--provider",
        help=(
            "LLM provider. Phase 0 ships only 'vertex'; anthropic, openai, ollama land in Phase 1."
        ),
    ),
    rows_per_table: int
    | None = typer.Option(
        None,
        "--rows-per-table",
        help=(
            "Override the per-table volume. Defaults to the value declared in skills.md §2."
        ),
    ),
    schema_path: Path
    | None = typer.Option(
        None,
        "--schema-path",
        exists=True,
        file_okay=True,
        dir_okay=False,
        help=(
            "Path to the input schema.sql, used to compute the schema_sha256 "
            "fingerprint for manifest + provenance. Falls back to "
            "<parsed-schema sidecar dir>/schema.sql when omitted."
        ),
    ),
    package_version_override: str
    | None = typer.Option(
        None,
        "--package-version",
        help=(
            "Override the recorded sdg-skill package version. Defaults to "
            "importlib.metadata.version('sdg-skill')."
        ),
    ),
    prompt_template_version_override: str
    | None = typer.Option(
        None,
        "--prompt-template-version",
        help=(
            "Override the prompt template revision tag. Defaults to the "
            "value embedded in skills.md frontmatter (or 'v1' if absent)."
        ),
    ),
) -> None:
    """Run an LLM provider against skills.md to produce per-table CSVs.

    The run directory receives the full run-artefact trio:
    ``manifest.json``, ``provenance.json``, plus the per-table CSVs.
    ``validation_report.json`` lands when ``sdg-skill validate`` runs.
    """
    started_at_utc = _utc_now_z()

    provider_normalised = provider.strip().lower()
    if provider_normalised not in _SUPPORTED_PROVIDERS_PHASE_0:
        err.print(
            f"[red]error:[/red] --provider {provider!r} is not supported. "
            "Phase 0 supports only 'vertex'; "
            "anthropic, openai, ollama land in Phase 1."
        )
        raise typer.Exit(code=64)

    try:
        parsed = load_parsed_schema(parsed_schema_path)
    except ParsedSchemaVersionError as exc:
        err.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    except Exception as exc:  # noqa: BLE001 — surface the load error verbatim.
        err.print(
            f"[red]error:[/red] could not load parsed schema from {parsed_schema_path}: {exc}"
        )
        raise typer.Exit(code=2) from exc

    skills_md = skills_path.read_text(encoding="utf-8")

    try:
        client = VertexClient()
    except MissingVertexEnvError as exc:
        err.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    try:
        result = run_generate(
            skills_md=skills_md,
            parsed=parsed,
            client=client,
            rows_per_table=rows_per_table,
        )
    except EmptyVertexResponseError as exc:
        _print_empty_vertex_diagnostic(exc)
        raise typer.Exit(code=2) from exc
    except (MalformedCsvFenceError, HeaderMismatchError) as exc:
        err.print(f"[red]error:[/red] generation failed: {exc}")
        raise typer.Exit(code=2) from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    row_counts: dict[str, int] = {}
    for emission in result.emissions:
        csv_path = out_dir / f"{emission.table}.csv"
        body = _csv_body_from_fence(emission.raw_fence)
        csv_path.write_text(body, encoding="utf-8")
        row_counts[emission.table] = len(emission.rows)
        # Plain stderr write — Rich highlighting on numbers would corrupt
        # the integer tokens that downstream callers might grep on.
        sys.stderr.write(
            f"{emission.table}: {len(emission.rows)} rows, "
            f"{emission.usage.input_tokens}+{emission.usage.output_tokens} tokens, "
            f"{emission.latency_ms}ms\n"
        )

    finished_at_utc = _utc_now_z()
    run_dir = _resolve_run_dir(out_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    run_id = _resolve_run_id(run_dir)

    schema_for_hash = _resolve_schema_path(schema_path, parsed_schema_path)
    schema_sha256 = (
        _sha256_lf_normalised(schema_for_hash) if schema_for_hash else "0" * 64
    )
    skills_sha256 = hashlib.sha256(skills_md.encode("utf-8")).hexdigest()
    spec_sha256 = _resolve_spec_sha256(skills_path, skills_sha256)

    package_version = package_version_override or __version__
    prompt_template_version = (
        prompt_template_version_override or _read_prompt_template_version(skills_md)
    )

    llm_block = _build_llm_block(result)

    inputs = ProvenanceInputs(
        run_id=run_id,
        started_at_utc=started_at_utc,
        finished_at_utc=finished_at_utc,
        package_version=package_version,
        prompt_template_version=prompt_template_version,
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        git_commit=current_git_commit(run_dir),
        python_version=current_python_version(),
        platform=current_platform(),
        llm=llm_block,
        timings_ms={
            "compose": 0.0,  # compose runs in a separate verb.
            "generate": float(sum(e.latency_ms for e in result.emissions)),
            "validate": 0.0,  # validate runs in a separate verb.
            "total": float(sum(e.latency_ms for e in result.emissions)),
        },
        gate_results_summary={"pass": 0, "fail": 0, "skip": 0, "total": 0},
    )

    provenance_dict = build_provenance(inputs)
    provenance_path = write_provenance(provenance_dict, run_dir)

    manifest_dict = build_manifest(
        run_id=run_id,
        run_dir=run_dir,
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        row_counts=row_counts,
    )
    manifest_path = write_manifest(manifest_dict, run_dir)

    cost_str = llm_block["usd_cost"] if llm_block is not None else "n/a"
    sys.stderr.write(
        f"wrote provenance.json ({provenance_path.stat().st_size} bytes), "
        f"manifest.json ({manifest_path.stat().st_size} bytes); "
        f"usd_cost ~ ${cost_str}\n"
    )


def _csv_body_from_fence(raw_fence: str) -> str:
    """Strip the ```` ```csv table=... ```` envelope, leaving just the csv body."""
    lines = raw_fence.splitlines()
    # First line is the opening fence, last line is ``` — slice both off.
    if len(lines) < 2:
        return raw_fence
    body = "\n".join(lines[1:-1])
    if not body.endswith("\n"):
        body += "\n"
    return body


# ---------------------------------------------------------------------------
# Run-artefact helpers (E5)
# ---------------------------------------------------------------------------


def _utc_now_z() -> str:
    """ISO-8601 UTC timestamp ending in ``Z`` (seconds precision)."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _resolve_run_dir(out_dir: Path) -> Path:
    """Treat ``out_dir`` as the run dir, or its parent if named ``data``.

    The composer + generator convention is ``runs/<run_id>/data/<table>.csv``.
    Older callers passed ``--out-dir`` as a sibling of the run dir; the
    fallback handles that without forcing them to migrate.
    """
    if out_dir.name == "data":
        return out_dir.parent.resolve()
    return out_dir.resolve()


def _resolve_run_id(run_dir: Path) -> str:
    """Use ``run_dir.name`` as the run id when it matches the canonical
    pattern; otherwise mint a fresh one. The two writers and the CLI summary
    all key off this single value so the trio stays internally consistent.
    """
    from sdg_skill.io.run_id import is_valid as _is_valid_run_id

    if _is_valid_run_id(run_dir.name):
        return run_dir.name
    return generate_run_id()


def _resolve_schema_path(
    explicit: Path | None, parsed_schema_path: Path
) -> Path | None:
    """Pick the path used to compute the ``schema_sha256`` source hash.

    Precedence: explicit ``--schema-path`` > sidecar-relative
    ``schema.sql``. Returning ``None`` is allowed; the caller falls back
    to a zero hash and warns on stderr.
    """
    if explicit is not None:
        return explicit
    candidate = parsed_schema_path.parent / "schema.sql"
    if candidate.is_file():
        return candidate
    return None


def _sha256_lf_normalised(path: Path) -> str:
    """Return bare-hex sha256 of ``path`` with CRLF/CR collapsed to LF."""
    raw = path.read_bytes()
    normalised = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(normalised).hexdigest()


def _resolve_spec_sha256(skills_path: Path, skills_sha256: str) -> str:
    """Return the hash of the authored ``specs.md`` contract YAML.

    The contract pivot is still in flight: today the same path conventionally
    holds either the authored YAML (post-pivot) or the rendered skill
    (legacy). Prefer a sibling ``specs.md`` over the rendered skill; fall
    back to ``skills_sha256`` so the manifest field is always populated.
    """
    sibling = skills_path.parent / "specs.md"
    if sibling.is_file() and sibling != skills_path:
        return _sha256_lf_normalised(sibling)
    return skills_sha256


def _read_prompt_template_version(skills_md: str) -> str:
    """Pull ``prompt_template_version`` out of skills.md frontmatter.

    Best-effort: returns ``"v1"`` when the field is absent or unparsable.
    Frontmatter is the YAML block bracketed by ``---`` lines at the top of
    the document.
    """
    if not skills_md.startswith("---"):
        return "v1"
    end = skills_md.find("\n---", 3)
    if end == -1:
        return "v1"
    block = skills_md[3:end]
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        if key.strip() == "prompt_template_version":
            cleaned = value.strip().strip('"').strip("'")
            if cleaned:
                return cleaned
    return "v1"


def _build_llm_block(result: object) -> dict[str, object] | None:
    """Aggregate per-emission usage into the schema's ``llm`` shape.

    Returns ``None`` when no emission ran or when the model has no
    pricing entry — provenance refuses to fabricate a zero cost. The
    model is pulled from the first emission; the loop guarantees every
    emission in a single run uses the same client and therefore the
    same model.
    """
    emissions = getattr(result, "emissions", None) or []
    if not emissions:
        return None
    first = emissions[0]
    total_in = sum(e.usage.input_tokens for e in emissions)
    total_out = sum(e.usage.output_tokens for e in emissions)
    total = sum(e.usage.total_tokens for e in emissions)
    aggregate_usage = first.usage.__class__(
        input_tokens=total_in,
        output_tokens=total_out,
        total_tokens=total,
    )

    try:
        cost = usd_cost(aggregate_usage, first.model)
    except UnknownPricingError:
        # No pricing entry means a test stub or an unreleased model.
        # Honest provenance demands llm=None rather than a fabricated
        # zero-cost figure.
        return None

    return {
        "provider": "vertex",
        "model": first.model,
        "model_version": first.model_version,
        "temperature": 0.0,
        "top_p": 0.95,
        "seed": None,
        "usage": {
            "input_tokens": total_in,
            "output_tokens": total_out,
            "total_tokens": total,
        },
        "usd_cost": format(cost, "f"),
        "usd_cost_approximate": True,
    }


def _refresh_trio_after_validate(run_dir: Path, summary: dict[str, int]) -> None:
    """After ``validation_report.json`` lands, sync manifest + provenance.

    The manifest's artefact list now includes the freshly-written report;
    provenance's ``gate_results_summary`` reflects the run's gate
    outcomes. Both files are rewritten only when they already exist:
    validating a run dir that never went through generate does not
    fabricate a manifest or provenance.
    """
    manifest_path = run_dir / "manifest.json"
    provenance_path = run_dir / "provenance.json"
    if manifest_path.exists():
        try:
            existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            new_manifest = build_manifest(
                run_id=existing_manifest["run_id"],
                run_dir=run_dir,
                schema_sha256=existing_manifest["source_hashes"]["schema_sha256"],
                spec_sha256=existing_manifest["source_hashes"]["spec_sha256"],
                skills_sha256=existing_manifest["source_hashes"]["skills_sha256"],
                row_counts=existing_manifest.get("row_counts", {}),
            )
            write_manifest(new_manifest, run_dir)
        except (OSError, KeyError, json.JSONDecodeError) as exc:
            err.print(
                f"[yellow]warning:[/yellow] could not refresh manifest.json: {exc}"
            )

    if provenance_path.exists():
        try:
            doc = json.loads(provenance_path.read_text(encoding="utf-8"))
            doc["gate_results_summary"] = {
                "pass": int(summary.get("pass", 0)),
                "fail": int(summary.get("fail", 0)),
                "skip": int(summary.get("skip", 0)),
                "total": int(summary.get("total", 0)),
            }
            from jsonschema import (  # type: ignore[import-untyped]
                Draft202012Validator,
            )

            schema = json.loads(
                (
                    Path(__file__).resolve().parents[1]
                    / "specs"
                    / "schemas"
                    / "provenance.schema.json"
                ).read_text(encoding="utf-8")
            )
            Draft202012Validator(schema).validate(doc)
            write_provenance(doc, run_dir)
        except (OSError, json.JSONDecodeError) as exc:
            err.print(
                f"[yellow]warning:[/yellow] could not refresh provenance.json: {exc}"
            )


@app.command()
def validate(  # noqa: A001 — shadows builtin intentionally; this is a CLI verb.
    run_dir: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Run directory containing parsed_schema.json, specs.md, skills.md, and data/.",
    ),
) -> None:
    """Run gates G01–G10 on a run directory and emit validation_report.json.

    Reads three artefacts from ``run_dir``:

    * ``parsed_schema.json`` — emitted by ``sdg-skill compose``.
    * ``specs.md``           — the authored contract YAML.
    * ``skills.md``          — the composed skill artifact.

    Writes ``validation_report.json`` next to those three. When manifest
    + provenance already exist (i.e. the run came from ``generate``),
    both files are also refreshed so the trio stays in sync. Exit code
    0 on pass, 2 on any gate failure.
    """
    import yaml as _yaml

    parsed_path = run_dir / "parsed_schema.json"
    contract_path = run_dir / "specs.md"
    skills_path = run_dir / "skills.md"

    missing: list[str] = []
    if not parsed_path.exists():
        missing.append("parsed_schema.json")
    if not contract_path.exists():
        missing.append("specs.md")
    if not skills_path.exists():
        missing.append("skills.md")
    if missing:
        err.print(
            f"[red]error:[/red] {run_dir} is missing required artefact(s): "
            f"{', '.join(missing)}. Run `sdg-skill compose` and `sdg-skill generate` first."
        )
        raise typer.Exit(code=2)

    try:
        parsed = load_parsed_schema(parsed_path)
    except ParsedSchemaVersionError as exc:
        err.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    except Exception as exc:  # noqa: BLE001 — surface load error verbatim.
        err.print(f"[red]error:[/red] could not load {parsed_path}: {exc}")
        raise typer.Exit(code=2) from exc

    try:
        contract = _yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    except _yaml.YAMLError as exc:
        err.print(f"[red]error:[/red] could not parse {contract_path} as YAML: {exc}")
        raise typer.Exit(code=2) from exc
    if not isinstance(contract, dict):
        err.print(
            f"[red]error:[/red] {contract_path} did not parse to a YAML mapping; "
            "ensure it is the authored DatasetContract, not the skill artifact."
        )
        raise typer.Exit(code=2)

    skills_md = skills_path.read_text(encoding="utf-8")

    # The validation-report schema pins run_id to YYYYMMDD-HHMMSSZ-<8 hex>.
    # The run_dir is conventionally named that way; the offline replay
    # path keeps human-readable directory names like
    # ``2026-05-07-delta-astra/``, so when the directory name does not
    # match the pattern the run_id is read from the existing manifest
    # instead. If neither source produces a valid id, fail loud rather
    # than fabricate one that would not survive the schema check.
    from sdg_skill.io.run_id import is_valid as _is_valid_run_id

    run_id = run_dir.resolve().name
    if not _is_valid_run_id(run_id):
        manifest_file = run_dir / "manifest.json"
        if manifest_file.exists():
            try:
                manifest_doc = json.loads(manifest_file.read_text(encoding="utf-8"))
                run_id_candidate = manifest_doc.get("run_id", "")
                if _is_valid_run_id(run_id_candidate):
                    run_id = run_id_candidate
            except json.JSONDecodeError:
                pass
        if not _is_valid_run_id(run_id):
            err.print(
                f"[red]error:[/red] cannot derive a valid run id from "
                f"{run_dir.resolve().name!r} or {manifest_file.name}. "
                "Either rename the directory to YYYYMMDD-HHMMSSZ-<8 hex> "
                "or restore the manifest.json that holds it."
            )
            raise typer.Exit(code=2)

    report = _validate_run(
        run_dir=run_dir,
        parsed=parsed,
        contract=contract,
        skills_md=skills_md,
        run_id=run_id,
    )
    payload = build_validation_report(report)
    write_validation_report(payload, run_dir)

    # Resync the rest of the trio when generate has already populated it.
    _refresh_trio_after_validate(run_dir, payload["summary"])

    # One stderr line per gate. Plain writes — Rich highlighting on
    # short status tokens has been known to confuse downstream greppers.
    for c in payload["checks"]:
        sys.stderr.write(f"{c['id']} {c['name']}: {c['status']} — {c['detail']}\n")
    sys.stderr.write(
        f"summary: pass={payload['summary']['pass']} "
        f"fail={payload['summary']['fail']} "
        f"skip={payload['summary']['skip']} "
        f"total={payload['summary']['total']}\n"
    )

    if not report.passed:
        raise typer.Exit(code=2)


@app.command()
def demo(
    schema_path: Path = typer.Option(
        ...,
        "--schema",
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Path to schema.sql.",
    ),
    spec_path: Path
    | None = typer.Option(
        None,
        "--spec",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help=(
            "Path to the authored specs.md DatasetContract YAML. "
            "Default: a sibling specs.md next to the schema is auto-loaded "
            "when present. When neither --spec nor a sibling is found, "
            "the verb fails — opt into the placeholder fallback with "
            "--no-spec. The chosen contract is folded into skills.md and "
            "copied into the run dir so validate downstream reads it."
        ),
    ),
    no_spec: bool = typer.Option(
        False,
        "--no-spec",
        help=(
            "Run against a synthesised placeholder contract instead of "
            "an authored specs.md. Emits a WARN line; G05 / G06 / G08 "
            "scope-skip because the placeholder declares none of their "
            "inputs (relationships.xor_parent, relationships.file_url_domain, "
            "null_policy.per_column). For unauthored smoke tests only."
        ),
    ),
    provider: str = typer.Option(
        "vertex",
        "--provider",
        help=(
            "LLM provider. Phase 0 ships only 'vertex'; anthropic, openai, ollama land in Phase 1."
        ),
    ),
    rows_per_table: int
    | None = typer.Option(
        None,
        "--rows-per-table",
        help="Override per-table volume. Defaults to the value declared in skills.md §2.",
    ),
    run_dir_override: Path
    | None = typer.Option(
        None,
        "--run-dir",
        help="Override the run directory path. Defaults to runs/<run_id>/.",
    ),
) -> None:
    """End-to-end compose → generate → validate against an LLM provider.

    The verb chains the three production verbs into one run:

    1. ``compose`` writes ``skills.md`` plus ``parsed_schema.json`` plus
       a derived minimal ``specs.md`` (the contract YAML) into the run
       directory.
    2. ``generate`` calls the LLM provider to emit one CSV per table,
       and writes ``manifest.json`` + ``provenance.json``.
    3. ``validate`` runs gates G01–G10 over the generated CSVs and
       writes ``validation_report.json``; the manifest and provenance
       are refreshed afterwards so the trio stays in sync.

    The demo exits 0 when every applicable gate passes (or scope-skips)
    and 2 when any gate fails. Live runs require the four ``GOOGLE_*``
    env vars from ADR-014 to be exported.
    """
    import time

    import yaml as _yaml

    started_wall = time.monotonic()
    started_at_utc = _utc_now_z()

    provider_normalised = provider.strip().lower()
    if provider_normalised not in _SUPPORTED_PROVIDERS_PHASE_0:
        err.print(
            f"[red]error:[/red] --provider {provider!r} is not supported. "
            "Phase 0 supports only 'vertex'; "
            "anthropic, openai, ollama land in Phase 1."
        )
        raise typer.Exit(code=64)

    if spec_path is not None and no_spec:
        err.print(
            "[red]error:[/red] --spec and --no-spec are mutually exclusive. "
            "Pass --spec <path> to use an authored contract; pass --no-spec "
            "alone to opt into the placeholder fallback."
        )
        raise typer.Exit(code=64)

    run_id = generate_run_id()
    run_dir = run_dir_override if run_dir_override else Path("runs") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Step 1 — compose.
    # ------------------------------------------------------------------

    from sdg_skill.parser.schema_parser import parse_schema as _parse_schema

    raw_sql = schema_path.read_text(encoding="utf-8")
    try:
        parsed = _parse_schema(raw_sql)
    except Exception as exc:
        err.print(f"[red]error:[/red] could not parse {schema_path}: {exc}")
        raise typer.Exit(code=2) from exc

    # Resolve the contract to use, in this precedence order:
    #   1. Explicit --spec <path>.
    #   2. Sibling <schema_dir>/specs.md (auto-discovery).
    #   3. --no-spec opt-in → placeholder synthesis (with WARN).
    # No path matches → fail loud with a clear remediation hint.
    loaded_contract: LoadedContract | None = None
    chosen_spec_path: Path | None = None
    if spec_path is not None:
        chosen_spec_path = spec_path
    elif not no_spec:
        candidate = schema_path.parent / "specs.md"
        if candidate.is_file():
            chosen_spec_path = candidate

    if chosen_spec_path is not None:
        try:
            loaded_contract = load_contract(chosen_spec_path, raw_sql=raw_sql)
        except ContractLoadError as exc:
            err.print(f"[red]error:[/red] {exc}")
            raise typer.Exit(code=2) from exc
        if loaded_contract.schema_pin_verified:
            err.print(
                f"[bold green]contract:[/bold green] loaded "
                f"{loaded_contract.contract['metadata'].get('name', '<unnamed>')} "
                f"from {chosen_spec_path} (schema pin verified)"
            )
        else:
            err.print(
                f"[bold green]contract:[/bold green] loaded "
                f"{loaded_contract.contract['metadata'].get('name', '<unnamed>')} "
                f"from {chosen_spec_path} (legacy schema_ref form; no SHA pin)"
            )
    elif no_spec:
        err.print(
            "[bold yellow]WARN: running without authored contract; "
            "G05 / G06 / G08 will scope-skip; output is schema-aware only.[/bold yellow]"
        )
    else:
        err.print(
            "[red]error:[/red] no authored specs.md found alongside "
            f"{schema_path}. Run `sdg-skill init` to author one, pass "
            "`--spec <path>` to point at one, or pass `--no-spec` to opt "
            "into the placeholder synthesis (G05/G06/G08 will scope-skip)."
        )
        raise typer.Exit(code=2)

    row_counts: dict[str, int] | None
    if rows_per_table is not None:
        row_counts = {t.name: rows_per_table for t in parsed.tables}
    else:
        row_counts = None

    try:
        skills_text, compose_meta = compose_from_file(
            schema_path,
            row_counts=row_counts,
            now=datetime.now(UTC),
            contract=loaded_contract.contract if loaded_contract else None,
            contract_sha256=(
                loaded_contract.contract_sha256 if loaded_contract else None
            ),
        )
    except Exception as exc:
        err.print(f"[red]error:[/red] compose failed: {exc}")
        raise typer.Exit(code=2) from exc

    skills_path = run_dir / "skills.md"
    skills_path.write_text(skills_text, encoding="utf-8")

    parsed_schema_path = run_dir / "parsed_schema.json"
    dump_parsed_schema(parsed, parsed_schema_path)

    compose_meta_path = run_dir / "compose_meta.json"
    compose_meta_path.write_text(
        json.dumps(compose_meta, indent=2, sort_keys=True), encoding="utf-8"
    )

    # Determine which contract goes into the run dir AND which dict the
    # validator sees. Three branches mirror the resolution above:
    #   - authored contract → write the authored YAML bytes verbatim;
    #     pass the parsed dict to the validator.
    #   - --no-spec → synthesise the minimal placeholder; the user
    #     opted into G05/G06/G08 scope-skips.
    if loaded_contract is not None:
        contract_dict = loaded_contract.contract
        specs_path = run_dir / "specs.md"
        # Copy the AUTHORED bytes — never re-serialise via yaml.safe_dump,
        # which would lose comments and field ordering.
        specs_path.write_text(
            loaded_contract.path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    else:
        contract_dict = _synthesise_contract_from_parsed(
            parsed, rows_per_table or _default_rows_per_table(skills_text)
        )
        specs_path = run_dir / "specs.md"
        specs_path.write_text(
            _yaml.safe_dump(contract_dict, sort_keys=False), encoding="utf-8"
        )

    err.print(
        f"[bold]compose[/bold] → wrote {skills_path.name}, {parsed_schema_path.name}, "
        f"{specs_path.name}, {compose_meta_path.name} into {run_dir}"
    )

    # ------------------------------------------------------------------
    # Step 2 — generate.
    # ------------------------------------------------------------------

    try:
        client = VertexClient()
    except MissingVertexEnvError as exc:
        err.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    out_dir = run_dir / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        result = run_generate(
            skills_md=skills_text,
            parsed=parsed,
            client=client,
            rows_per_table=rows_per_table,
        )
    except EmptyVertexResponseError as exc:
        _print_empty_vertex_diagnostic(exc)
        raise typer.Exit(code=2) from exc
    except (MalformedCsvFenceError, HeaderMismatchError) as exc:
        err.print(f"[red]error:[/red] generation failed: {exc}")
        raise typer.Exit(code=2) from exc

    rows_emitted: dict[str, int] = {}
    for emission in result.emissions:
        csv_path = out_dir / f"{emission.table}.csv"
        body = _csv_body_from_fence(emission.raw_fence)
        csv_path.write_text(body, encoding="utf-8")
        rows_emitted[emission.table] = len(emission.rows)
        sys.stderr.write(
            f"  {emission.table}: {len(emission.rows)} rows, "
            f"{emission.usage.input_tokens}+{emission.usage.output_tokens} tokens, "
            f"{emission.latency_ms}ms\n"
        )

    finished_at_utc = _utc_now_z()
    schema_sha256 = _sha256_lf_normalised(schema_path) or "0" * 64
    skills_sha256 = hashlib.sha256(skills_text.encode("utf-8")).hexdigest()
    # When an authored contract was loaded, hash the AUTHORED bytes —
    # that is what the skill identity tuple `(schema_hash, spec_hash,
    # skills_hash)` was meant to capture all along. Falling back to the
    # placeholder bytes here is the bug the investigation flagged.
    if loaded_contract is not None:
        spec_sha256 = loaded_contract.contract_sha256
    else:
        spec_sha256 = hashlib.sha256(
            specs_path.read_text(encoding="utf-8").encode("utf-8")
        ).hexdigest()

    llm_block = _build_llm_block(result)

    inputs = ProvenanceInputs(
        run_id=run_id,
        started_at_utc=started_at_utc,
        finished_at_utc=finished_at_utc,
        package_version=__version__,
        prompt_template_version=_read_prompt_template_version(skills_text),
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        git_commit=current_git_commit(run_dir),
        python_version=current_python_version(),
        platform=current_platform(),
        llm=llm_block,
        timings_ms={
            "compose": 0.0,
            "generate": float(sum(e.latency_ms for e in result.emissions)),
            "validate": 0.0,
            "total": float(sum(e.latency_ms for e in result.emissions)),
        },
        gate_results_summary={"pass": 0, "fail": 0, "skip": 0, "total": 0},
    )

    provenance_dict = build_provenance(inputs)
    write_provenance(provenance_dict, run_dir)

    manifest_dict = build_manifest(
        run_id=run_id,
        run_dir=run_dir,
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        row_counts=rows_emitted,
    )
    write_manifest(manifest_dict, run_dir)

    err.print(
        f"[bold]generate[/bold] → wrote {len(rows_emitted)} CSVs, manifest.json, provenance.json"
    )

    # ------------------------------------------------------------------
    # Step 3 — validate.
    # ------------------------------------------------------------------

    report = _validate_run(
        run_dir=run_dir,
        parsed=parsed,
        contract=contract_dict,
        skills_md=skills_text,
        run_id=run_id,
    )
    payload = build_validation_report(report)
    write_validation_report(payload, run_dir)

    # Refresh the trio so manifest carries the validation_report and
    # provenance.gate_results_summary reflects the run.
    _refresh_trio_after_validate(run_dir, payload["summary"])

    # Append one row to evals/history.jsonl + regenerate
    # docs/eval-report.md when the schema is a member of the eval fleet
    # (toy_2tables / library / delta_astra). Out-of-fleet schemas skip
    # the append because the eval-report schema pins the schema enum.
    schema_stem = schema_path.stem
    fleet_schemas = ("toy_2tables", "library", "delta_astra")
    if schema_stem in fleet_schemas:
        from sdg_skill.eval._pipeline import PipelineOutcome
        from sdg_skill.eval.runner import (
            append_row_from_outcome as _append_eval_row,
        )

        outcome = PipelineOutcome(
            run_id=run_id,
            run_dir=run_dir,
            started_at_utc=started_at_utc,
            finished_at_utc=finished_at_utc,
            generation=result,
            validation_report_dict=payload,
            validation_report=report,
            llm_block=llm_block,
            rows_emitted=rows_emitted,
        )
        try:
            _append_eval_row(
                schema=schema_stem,
                provider=provider_normalised,
                workspace=Path.cwd(),
                outcome=outcome,
            )
        except Exception as exc:  # noqa: BLE001 — eval append is best-effort.
            err.print(f"[yellow]warning:[/yellow] could not append eval row: {exc}")

    elapsed_seconds = time.monotonic() - started_wall

    summary_table = Table(title=f"demo summary — {run_id}", show_lines=False)
    summary_table.add_column("Field", style="bold")
    summary_table.add_column("Value")
    summary_table.add_row("run dir", str(run_dir.resolve()))
    summary_table.add_row("schema", str(schema_path.resolve()))
    summary_table.add_row("provider", provider_normalised)
    summary_table.add_row("tables", str(len(rows_emitted)))
    summary_table.add_row("total rows", str(sum(rows_emitted.values())))
    summary_table.add_row(
        "gate summary",
        f"pass={payload['summary']['pass']} fail={payload['summary']['fail']} "
        f"skip={payload['summary']['skip']} total={payload['summary']['total']}",
    )
    cost_str = llm_block["usd_cost"] if llm_block is not None else "n/a"
    summary_table.add_row("usd_cost", f"${cost_str}")
    summary_table.add_row("wall_clock", f"{elapsed_seconds:.1f}s")
    err.print(summary_table)

    if not report.passed:
        raise typer.Exit(code=2)


def _synthesise_contract_from_parsed(
    parsed: Any,
    rows_target: int,
) -> dict[str, Any]:
    """Build a minimal DatasetContract dict from a parsed schema.

    The dict carries only the fields the gate orchestrator strictly
    needs: per-table row target, empty relationships block, empty
    null_policy. Richer policies are authored by hand and replace the
    written ``specs.md`` file.
    """
    return {
        "name": "demo-run",
        "spec": {
            "tables": [{"name": t.name, "rows": rows_target} for t in parsed.tables],
        },
        "relationships": {},
        "null_policy": {"per_column": {}},
    }


def _default_rows_per_table(skills_md: str) -> int:
    """Read the per-table volume from skills.md §2, defaulting to 25."""
    import re

    match = re.search(r"\b(\d+)\s+rows?\s+per\s+table\b", skills_md, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return 25


def main() -> None:
    app()


if __name__ == "__main__":
    main()
    sys.exit(0)
