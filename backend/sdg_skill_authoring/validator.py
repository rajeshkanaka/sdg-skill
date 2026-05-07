"""Validate authored YAML against `schemas/contract-v1.schema.json`.

Surface
-------
- `validate_doc(doc, schema_path) -> list[ValidationIssue]` for parsed YAML.
- `validate_yaml(text, schema_path, parsed=None) -> (valid, issues)` for raw text.
- `verify_sha_match(doc, parsed) -> ValidationIssue | None` — surfaces a
  semantic issue when the YAML's pinned schema_reference.sha256 disagrees
  with the parsed-DDL sha256. Schema-level validation cannot catch this
  because the SHA is opaque to JSON Schema.
- Pretty error paths (JSON Pointer) so the UI can highlight the offending field.

Note: ruamel.yaml types (CommentedMap, CommentedSeq) are subclasses of
dict/list and pass jsonschema's type checks unchanged.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
from jsonschema import Draft202012Validator
from ruamel.yaml import YAML

from .models import ValidationIssue


def _load_schema(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _to_pointer(path) -> str:  # noqa: ANN001 - jsonschema's deque
    parts = []
    for p in path:
        if isinstance(p, int):
            parts.append(str(p))
        else:
            parts.append(str(p).replace("~", "~0").replace("/", "~1"))
    return "/" + "/".join(parts) if parts else ""


def _format_issue(err: jsonschema.ValidationError) -> ValidationIssue:
    code = err.validator if isinstance(err.validator, str) else "unknown"
    return ValidationIssue(
        path=_to_pointer(err.absolute_path),
        message=err.message,
        code=code,
    )


def _check_schema_ref_conflict(doc: dict[str, Any]) -> ValidationIssue | None:
    """Both ``spec.schema_ref`` (legacy) and ``spec.schema_reference`` (new)
    present is a oneOf violation, but jsonschema's stock message dumps the
    whole spec body — useless for the UI. Emit a pinpoint, typed issue.
    Common cause: copying an example contract and only partially updating
    it.
    """
    spec = (doc or {}).get("spec")
    if not isinstance(spec, dict):
        return None
    if "schema_ref" in spec and "schema_reference" in spec:
        return ValidationIssue(
            path="/spec",
            message=(
                "cannot set both `schema_ref` (legacy) and `schema_reference`; "
                "pick one — `schema_reference` is the current shape, "
                "`schema_ref` is kept only for backward compatibility."
            ),
            code="schema_ref_conflict",
        )
    return None


def validate_doc(doc: dict[str, Any], schema_path: str | Path) -> list[ValidationIssue]:
    schema = _load_schema(schema_path)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    issues = [_format_issue(e) for e in errors]
    conflict = _check_schema_ref_conflict(doc)
    if conflict is not None:
        issues.append(conflict)
    return issues


def verify_sha_match(doc: dict[str, Any], parsed: Any) -> ValidationIssue | None:
    """Return an issue if `spec.schema_reference.sha256` disagrees with `parsed.sha256`.

    Returns None when:
      - `parsed` is None (caller did not provide DDL parse output);
      - the YAML uses the legacy `spec.schema_ref` string (no SHA pinned);
      - the SHAs match exactly (case-insensitive lowercase compare).
    """
    if parsed is None:
        return None
    spec = (doc or {}).get("spec") or {}
    ref = spec.get("schema_reference")
    if not isinstance(ref, dict):
        return None  # legacy schema_ref or absent — schema layer has flagged it
    pinned = str(ref.get("sha256") or "").lower()
    actual = str(getattr(parsed, "sha256", "") or "").lower()
    if not pinned or not actual:
        return None
    if pinned == actual:
        return None
    return ValidationIssue(
        path="/spec/schema_reference/sha256",
        message=(
            f"pinned sha256 {pinned[:12]}… disagrees with parsed DDL sha256 "
            f"{actual[:12]}…; the DDL has changed since the contract was "
            f"authored, or the pin is wrong."
        ),
        code="sha_mismatch",
    )


def validate_yaml(
    text: str, schema_path: str | Path, parsed: Any | None = None
) -> tuple[bool, list[ValidationIssue]]:
    yaml_loader = YAML(typ="safe")
    try:
        doc = yaml_loader.load(text)
    except Exception as exc:  # parse error before schema check
        return False, [
            ValidationIssue(
                path="", message=f"YAML parse error: {exc}", code="yaml_parse"
            )
        ]
    if doc is None:
        return False, [
            ValidationIssue(path="", message="empty document", code="empty_document")
        ]
    issues = validate_doc(doc, schema_path)
    sha_issue = verify_sha_match(doc, parsed)
    if sha_issue is not None:
        issues.append(sha_issue)
    return (len(issues) == 0), issues
