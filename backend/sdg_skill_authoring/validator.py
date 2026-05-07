"""Validate authored YAML against `schemas/contract-v1.schema.json`.

Surface
-------
- `validate_doc(doc, schema_path) -> list[ValidationIssue]` for parsed YAML.
- `validate_yaml(text, schema_path) -> (valid, issues)` for raw text.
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


def validate_doc(doc: dict[str, Any], schema_path: str | Path) -> list[ValidationIssue]:
    schema = _load_schema(schema_path)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    return [_format_issue(e) for e in errors]


def validate_yaml(
    text: str, schema_path: str | Path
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
    return (len(issues) == 0), issues
