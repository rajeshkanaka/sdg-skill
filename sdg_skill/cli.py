"""sdg-skill CLI.

Phase-0 surface: ``sdg-skill compose`` is the only fully-implemented
subcommand. ``generate`` / ``demo`` are wired but defer to not-yet-
implemented modules and exit with code 64 ("usage error / not
implemented") and a clear message.

Output discipline: all human-readable output (rich tables, status
lines) goes to **stderr**. Only the generated skill artifact (legacy
Phase-0 filename: specs.md; canonical post-pivot filename: skills.md) or
JSON report goes to **stdout**, so callers can pipe
(``sdg-skill compose foo.sql --stdout | pbcopy``).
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
from sdg_skill.io.run_id import generate as generate_run_id
from sdg_skill.validator.g09_well_formed import check as check_well_formed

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

    table = Table(title="Compose summary", show_lines=False)
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("skill artifact", str(out_file.resolve()))
    table.add_row("compose_meta.json", str(meta_path.resolve()))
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
def generate() -> None:
    """[Phase 0+] Run an LLM provider against skills.md to produce CSVs."""
    err.print(
        "[yellow]generate is implemented in Phase 0 task T29/T30 — not yet available.[/yellow]"
    )
    raise typer.Exit(code=64)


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
