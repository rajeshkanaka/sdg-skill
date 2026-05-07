"""sdg-skill CLI.

Phase-0 surface: ``sdg-skill compose`` and ``sdg-skill generate`` are
wired through to their implementations. ``demo`` is still a stub that
exits with code 64 ("usage error / not implemented").

Output discipline: all human-readable output (rich tables, status
lines) goes to **stderr**. Only the generated skill artifact (legacy
Phase-0 filename: specs.md; canonical post-pivot filename: skills.md) or
JSON report goes to **stdout**, so callers can pipe
(``sdg-skill compose foo.sql --stdout | pbcopy``).

The ``generate`` verb only accepts ``--provider vertex`` in Phase 0.
Other provider names (anthropic, openai, ollama) are reserved for
Phase 1 and rejected up front with a typed error message; the CLI
deliberately ships no offline-mode toggle so an operator cannot
accidentally bill a "real" run that produced no data.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from sdg_skill import __version__
from sdg_skill.composer.compose import compose_from_file
from sdg_skill.generator.llm_clients.vertex import (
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
from sdg_skill.io.run_id import generate as generate_run_id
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

# Phase-0 ships only the Vertex provider. The list below is the typed
# allow-list the ``generate`` verb compares against; the names that
# appear after "vertex" are Phase-1 reservations and are rejected with a
# clear message until the providers actually exist.
_SUPPORTED_PROVIDERS_PHASE_0: tuple[str, ...] = ("vertex",)
_RESERVED_PROVIDERS_PHASE_1: tuple[str, ...] = ("anthropic", "openai", "ollama")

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
    """Compose a generated skills.md prompt artifact from a PostgreSQL schema.sql."""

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

    try:
        text, meta = compose_from_file(
            schema_path,
            skill_name=skill_name,
            description=description,
            row_counts=row_counts,
            now=datetime.now(UTC),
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
        help="Directory to write per-table CSVs (created if missing).",
    ),
    provider: str = typer.Option(
        "vertex",
        "--provider",
        help=(
            "LLM provider. Phase 0 ships only 'vertex'; "
            "anthropic, openai, ollama land in Phase 1."
        ),
    ),
    rows_per_table: int
    | None = typer.Option(
        None,
        "--rows-per-table",
        help=(
            "Override the per-table volume. Defaults to the value declared "
            "in skills.md §2."
        ),
    ),
) -> None:
    """Run an LLM provider against skills.md to produce per-table CSVs."""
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
            f"[red]error:[/red] could not load parsed schema "
            f"from {parsed_schema_path}: {exc}"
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
    except (MalformedCsvFenceError, HeaderMismatchError) as exc:
        err.print(f"[red]error:[/red] generation failed: {exc}")
        raise typer.Exit(code=2) from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    for emission in result.emissions:
        csv_path = out_dir / f"{emission.table}.csv"
        body = _csv_body_from_fence(emission.raw_fence)
        csv_path.write_text(body, encoding="utf-8")
        # Plain stderr write — Rich highlighting on numbers would corrupt
        # the integer tokens that downstream callers might grep on.
        sys.stderr.write(
            f"{emission.table}: {len(emission.rows)} rows, "
            f"{emission.usage.input_tokens}+{emission.usage.output_tokens} tokens, "
            f"{emission.latency_ms}ms\n"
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


@app.command()
def validate(  # noqa: A001 — shadows builtin intentionally; this is a CLI verb.
    run_dir: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Run directory containing the generated skill artifact and data/",
    ),
) -> None:
    """[Phase 0+] Run gates G01–G10 on a run directory."""
    specs = run_dir / "specs.md"
    if not specs.exists():
        err.print(f"[red]no specs.md at {specs}[/red]")
        raise typer.Exit(code=2)
    result = check_well_formed(specs.read_text(encoding="utf-8"))
    payload = {
        "run_dir": str(run_dir),
        "checks": [
            {
                "id": result.id,
                "name": result.name,
                "category": result.category,
                "passed": result.passed,
                "detail": result.detail,
                "metrics": result.metrics,
            }
        ],
        "passed": result.passed,
    }
    report_path = run_dir / "validation_report.json"
    report_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    if not result.passed:
        raise typer.Exit(code=2)


@app.command()
def demo() -> None:
    """[Phase 0+] End-to-end compose → generate → validate against an eval schema."""
    err.print(
        "[yellow]demo is implemented in Phase 0 task T36/T37 — not yet available.[/yellow]"
    )
    raise typer.Exit(code=64)


def main() -> None:
    app()


if __name__ == "__main__":
    sys.exit(main() or 0)
