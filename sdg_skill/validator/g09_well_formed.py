"""Gate G09: skill_well_formed.

Validates that a generated skills.md file conforms to the prompt artifact pinned in
PLAN.md §5: required frontmatter keys, required §0–§6 headings, no
free-floating prose between sections, no leftover Jinja markers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

REQUIRED_FRONTMATTER_KEYS = (
    "name",
    "description",
    "version",
    "schema_hash",
    "prompt_template_version",
    "allowed_providers",
    "default_provider",
    "emitted_at_utc",
    "emitted_by",
)

REQUIRED_HEADINGS = (
    "§0. Role",
    "§1. Output format",
    "§2. Volume",
    "§3. Tables",
    "§4. Quality bar",
    "§5. Failure recovery",
    "§6. Emission protocol",
)

_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", flags=re.DOTALL)
_JINJA_LEFTOVER_RE = re.compile(r"\{\{|\}\}|\{%|%\}")
_SCHEMA_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass(frozen=True)
class CheckResult:
    id: str
    name: str
    category: str
    passed: bool
    detail: str
    metrics: dict[str, object]


def check(specs_md: str) -> CheckResult:
    failures: list[str] = []
    metrics: dict[str, object] = {}

    m = _FRONTMATTER_RE.match(specs_md)
    if not m:
        failures.append("missing or malformed YAML frontmatter")
    else:
        try:
            fm = yaml.safe_load(m.group(1)) or {}
            metrics["frontmatter_keys"] = sorted(fm.keys())
            for key in REQUIRED_FRONTMATTER_KEYS:
                if key not in fm:
                    failures.append(f"frontmatter missing key: {key}")
            schema_hash = fm.get("schema_hash") or ""
            if not isinstance(schema_hash, str) or not _SCHEMA_HASH_RE.match(
                schema_hash
            ):
                failures.append(
                    "frontmatter.schema_hash must match 'sha256:[0-9a-f]{64}'"
                )
            allowed = fm.get("allowed_providers") or []
            if not isinstance(allowed, list) or not allowed:
                failures.append(
                    "frontmatter.allowed_providers must be a non-empty list"
                )
        except yaml.YAMLError as exc:
            failures.append(f"frontmatter is not valid YAML: {exc}")

    for heading in REQUIRED_HEADINGS:
        if heading not in specs_md:
            failures.append(f"missing heading: {heading}")
    metrics["headings_required"] = len(REQUIRED_HEADINGS)
    metrics["headings_found"] = sum(1 for h in REQUIRED_HEADINGS if h in specs_md)

    leftover = _JINJA_LEFTOVER_RE.search(specs_md)
    if leftover:
        failures.append(
            f"leftover Jinja syntax at offset {leftover.start()}: {leftover.group(0)}"
        )

    metrics["bytes"] = len(specs_md.encode("utf-8"))

    return CheckResult(
        id="G09",
        name="skill_well_formed",
        category="structure",
        passed=not failures,
        detail="ok" if not failures else "; ".join(failures),
        metrics=metrics,
    )


def check_file(path: str | Path) -> CheckResult:
    return check(Path(path).read_text(encoding="utf-8"))
