"""CLI wizard for authoring `specs.md` from a `schema.sql`.

Two modes
---------
- Interactive (default): questionary-driven; asks name, owner, compliance,
  locale, then per-table row counts.
- Non-interactive: `--non-interactive answers.json` reads a JSON answer
  file. Same shape as the interactive prompts but with all defaults
  pre-filled. Used in tests and CI.

The wizard reuses the backend modules — no business logic duplicated.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from sdg_skill_authoring.composer import compose
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice
from sdg_skill_authoring.parser import parse_file
from sdg_skill_authoring.patterns import PatternMatcher
from sdg_skill_authoring.validator import validate_yaml

app = typer.Typer(add_completion=False, no_args_is_help=True, rich_markup_mode="rich")
console = Console()

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "contract-v1.schema.json"
PATTERNS_PATH = REPO_ROOT / "patterns" / "column_patterns.yml"


def _git_email_default() -> str:
    try:
        out = subprocess.check_output(
            ["git", "config", "user.email"], text=True, stderr=subprocess.DEVNULL
        )
        return out.strip() or "unowned"
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unowned"


def _interactive_prompts(default_owner: str) -> dict[str, Any]:
    """Wrap questionary with a friendly prompt sequence."""
    import questionary

    name = questionary.text(
        "Dataset name (lowercase, dashes ok):",
        default="my-dataset",
        validate=lambda v: bool(v) and all(ch.isalnum() or ch == "-" for ch in v),
    ).unsafe_ask()
    owner = questionary.text(
        "Owner (email or handle):", default=default_owner
    ).unsafe_ask()
    compliance = questionary.select(
        "Compliance level:",
        choices=["none", "pii", "pci", "hipaa"],
        default="none",
    ).unsafe_ask()
    locale = questionary.select(
        "Default locale:",
        choices=["en-IN", "en-US", "en-GB", "en-AU"],
        default="en-IN",
    ).unsafe_ask()
    return {
        "name": name,
        "owner": owner,
        "compliance": compliance,
        "locale": locale,
    }


def _build_form(parsed, answers: dict[str, Any], schema_path: str) -> FormState:
    matcher = PatternMatcher.from_yaml(PATTERNS_PATH)

    table_choices: list[TableChoice] = []
    table_overrides = {t["name"]: t for t in answers.get("tables", []) or []}
    for t in parsed.tables:
        override = table_overrides.get(t.name, {})
        cols: list[ColumnChoice] = []
        for c in t.columns:
            best = matcher.best(c)
            cols.append(
                ColumnChoice(
                    name=c.name,
                    generator=best.generator if best else None,
                    pii=bool(best and best.pii),
                )
            )
        table_choices.append(
            TableChoice(
                name=t.name,
                rows=int(override.get("rows") or 100),
                columns=cols,
                enabled=bool(override.get("enabled", True)),
            )
        )

    return FormState(
        name=str(answers.get("name", "untitled")),
        description=str(answers.get("description", "")),
        owner=str(answers.get("owner", "")),
        compliance=str(answers.get("compliance", "none")) or "none",
        locale=str(answers.get("locale", "en-IN")),
        schema_path=schema_path,
        schema_sha256=parsed.sha256,
        ddl_flavor=parsed.ddl_flavor,
        requires=dict(answers.get("requires", {"india": "^1.0.0"})),
        tables=table_choices,
        banned=list(answers.get("banned", [])),
    )


def _print_table_summary(parsed) -> None:
    tbl = Table(title="Detected tables", show_lines=False)
    tbl.add_column("Table")
    tbl.add_column("Cols", justify="right")
    tbl.add_column("FKs", justify="right")
    tbl.add_column("PK")
    for t in parsed.tables:
        fks = sum(1 for c in t.columns if c.fk_target is not None)
        pk = ", ".join(t.primary_key) if t.primary_key else "—"
        tbl.add_row(t.name, str(len(t.columns)), str(fks), pk)
    console.print(tbl)


@app.command()
def init(
    schema: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    output: Path = typer.Option(
        None,
        "--output",
        "-o",
        help="Where to write specs.md (default: <schema_dir>/specs.md).",
    ),
    non_interactive: Path = typer.Option(
        None,
        "--non-interactive",
        "-n",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Read answers from a JSON file instead of prompting.",
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Less output."),
) -> None:
    """Author a specs.md (DatasetContract) from a schema.sql."""
    parsed = parse_file(schema)
    if not quiet:
        console.print(
            f"[bold cyan]Parsed[/] {len(parsed.tables)} tables "
            f"({parsed.ddl_flavor}, sha256={parsed.sha256[:12]}…)"
        )
        if parsed.parse_warnings:
            console.print(
                f"[yellow]Warnings:[/] {len(parsed.parse_warnings)} parser hints"
            )
        _print_table_summary(parsed)

    if non_interactive is not None:
        answers = json.loads(non_interactive.read_text(encoding="utf-8"))
    else:
        answers = _interactive_prompts(default_owner=_git_email_default())

    out_path = output or (schema.parent / "specs.md")
    relative_schema = schema.name if schema.parent == out_path.parent else str(schema)

    form = _build_form(parsed, answers, schema_path=f"./{relative_schema}")
    yaml_text = compose(form, parsed)

    valid, issues = validate_yaml(yaml_text, SCHEMA_PATH)
    if not valid:
        console.print("[red]Composed YAML failed validation:[/]")
        for issue in issues[:10]:
            console.print(f"  - [yellow]{issue.path or '/'}[/]: {issue.message}")
        raise typer.Exit(code=2)

    out_path.write_text(yaml_text, encoding="utf-8")
    if not quiet:
        console.print(f"[bold green]✓[/] wrote {out_path} ({len(yaml_text):,} bytes)")
        console.print(f"[bold green]✓[/] schema-valid against {SCHEMA_PATH.name}")


@app.command()
def validate(
    yaml_path: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
) -> None:
    """Validate an existing specs.md against contract-v1.schema.json."""
    text = yaml_path.read_text(encoding="utf-8")
    valid, issues = validate_yaml(text, SCHEMA_PATH)
    if valid:
        console.print(f"[bold green]✓ valid[/] — {yaml_path}")
        raise typer.Exit(code=0)
    console.print(f"[bold red]✗ invalid[/] — {yaml_path}")
    for issue in issues:
        console.print(f"  - [yellow]{issue.path or '/'}[/]: {issue.message}")
    raise typer.Exit(code=2)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port", "-p"),
    reload: bool = typer.Option(False, "--reload"),
) -> None:
    """Start the FastAPI authoring server (uvicorn)."""
    import uvicorn

    uvicorn.run(
        "sdg_skill_authoring.api:app",
        host=host,
        port=port,
        reload=reload,
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
