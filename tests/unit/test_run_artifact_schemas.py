"""Run-artefact JSON Schemas (E1) — load + round-trip + meta-validate.

The three schemas under test live in ``specs/schemas/`` and are loaded by
the run-artefact writers (E5):

- ``validation-report.schema.json`` — gate outcomes per run.
- ``manifest.schema.json``           — physical artefact inventory.
- ``provenance.schema.json``         — execution context (recipe + cost).

Each schema is exercised in four ways:

1. **Load** — the file parses as JSON and exposes a ``$schema`` / ``$id`` /
   ``title`` triplet.
2. **Self-validate** — the schema itself validates against the JSON Schema
   meta-schema for Draft 2020-12. A typo in a keyword surfaces here.
3. **Positive fixture** — a hand-written valid sample passes
   ``Draft202012Validator.iter_errors``.
4. **Negative fixture** — a deliberately-broken sample (one constraint
   violated each) raises errors.

The fixtures live inline so changes to the schema and changes to the
sample land in the same diff.
"""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from jsonschema import Draft202012Validator

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = REPO_ROOT / "specs" / "schemas"

VALIDATION_REPORT_SCHEMA = SCHEMAS_DIR / "validation-report.schema.json"
MANIFEST_SCHEMA = SCHEMAS_DIR / "manifest.schema.json"
PROVENANCE_SCHEMA = SCHEMAS_DIR / "provenance.schema.json"

ALL_SCHEMAS = (VALIDATION_REPORT_SCHEMA, MANIFEST_SCHEMA, PROVENANCE_SCHEMA)

# ---------------------------------------------------------------------------
# Inline fixtures — positive samples that must validate
# ---------------------------------------------------------------------------

POSITIVE_VALIDATION_REPORT = {
    "run_id": "20260507-143022Z-a1b2c3d4",
    "passed": True,
    "started_at_utc": "2026-05-07T14:30:22Z",
    "finished_at_utc": "2026-05-07T14:31:05Z",
    "summary": {"pass": 9, "fail": 0, "skip": 1, "total": 10},
    "checks": [
        {
            "id": "G01",
            "name": "row_counts",
            "category": "counts",
            "status": "pass",
            "detail": "every table satisfied min/max row bounds",
            "metrics": {"per_table": {"users": 100, "orders": 250}},
        },
        {
            "id": "G02",
            "name": "fk_orphans",
            "category": "integrity",
            "status": "pass",
            "detail": "no orphaned foreign-key references",
            "metrics": {"orphan_count": 0},
        },
        {
            "id": "G05",
            "name": "xor_parent_constraint",
            "category": "integrity",
            "status": "skip",
            "detail": "no xor_parent relations declared in the contract",
            "metrics": {},
        },
        {
            "id": "G09",
            "name": "skill_well_formed",
            "category": "structure",
            "status": "pass",
            "detail": "skills.md parses cleanly and contains all six sections",
            "metrics": {},
        },
        {
            "id": "G10",
            "name": "content_safety",
            "category": "safety",
            "status": "pass",
            "detail": "no PII patterns or injection payloads found",
            "metrics": {"flagged_cells": 0},
        },
    ],
}

POSITIVE_MANIFEST = {
    "run_id": "20260507-143022Z-a1b2c3d4",
    "created_at_utc": "2026-05-07T14:31:05Z",
    "schema_version": 1,
    "source_hashes": {
        "schema_sha256": "0" * 64,
        "spec_sha256": "1" * 64,
        "skills_sha256": "2" * 64,
    },
    "row_counts": {"users": 100, "orders": 250},
    "artefacts": [
        {
            "kind": "skills",
            "name": "skills.md",
            "path": "skills.md",
            "sha256": "3" * 64,
            "bytes": 27289,
        },
        {
            "kind": "csv",
            "name": "users.csv",
            "path": "data/users.csv",
            "sha256": "4" * 64,
            "bytes": 12345,
        },
        {
            "kind": "validation_report",
            "name": "validation_report.json",
            "path": "validation_report.json",
            "sha256": "5" * 64,
            "bytes": 4096,
        },
    ],
}

POSITIVE_PROVENANCE = {
    "run_id": "20260507-143022Z-a1b2c3d4",
    "started_at_utc": "2026-05-07T14:30:22Z",
    "finished_at_utc": "2026-05-07T14:31:05Z",
    "package_version": "0.1.0",
    "prompt_template_version": "v1",
    "schema_sha256": "0" * 64,
    "spec_sha256": "1" * 64,
    "skills_sha256": "2" * 64,
    "code": {
        "git_commit": "abc1234",
        "python_version": "3.12.7",
        "platform": "Darwin-25.5.0-arm64",
    },
    "llm": {
        "provider": "vertex",
        "model": "gemini-3-flash-preview",
        "model_version": "gemini-3-flash-preview-0428",
        "temperature": 0.0,
        "top_p": 0.95,
        "seed": None,
        "usage": {
            "input_tokens": 4321,
            "output_tokens": 1234,
            "total_tokens": 5555,
        },
        "usd_cost": "0.0123",
        "usd_cost_approximate": True,
    },
    "timings_ms": {
        "compose": 412,
        "generate": 84210,
        "validate": 1820,
        "total": 86442,
    },
    "gate_results_summary": {"pass": 9, "fail": 0, "skip": 1, "total": 10},
}

POSITIVE_BY_NAME = {
    "validation-report": POSITIVE_VALIDATION_REPORT,
    "manifest": POSITIVE_MANIFEST,
    "provenance": POSITIVE_PROVENANCE,
}

PATH_BY_NAME = {
    "validation-report": VALIDATION_REPORT_SCHEMA,
    "manifest": MANIFEST_SCHEMA,
    "provenance": PROVENANCE_SCHEMA,
}

# ---------------------------------------------------------------------------
# Negative fixtures — each violates exactly one constraint
# ---------------------------------------------------------------------------


def _broken_validation_report() -> dict:
    """Run id has the wrong shape; that alone must trip validation."""
    bad = json.loads(json.dumps(POSITIVE_VALIDATION_REPORT))
    bad["run_id"] = "not-a-valid-run-id"
    return bad


def _broken_manifest() -> dict:
    """SHA-256 hash with non-hex chars; sibling pattern in the schema rejects it."""
    bad = json.loads(json.dumps(POSITIVE_MANIFEST))
    bad["artefacts"][0]["sha256"] = "ZZZZ" + "0" * 60
    return bad


def _broken_provenance() -> dict:
    """``llm.usage.input_tokens`` violates the non-negative integer constraint."""
    bad = json.loads(json.dumps(POSITIVE_PROVENANCE))
    bad["llm"]["usage"]["input_tokens"] = -1
    return bad


NEGATIVE_BY_NAME = {
    "validation-report": _broken_validation_report,
    "manifest": _broken_manifest,
    "provenance": _broken_provenance,
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve(schema: dict, node: dict) -> dict:
    """Dereference a single ``$ref`` against the same document.

    Schemas keep their per-item shapes under ``$defs``; tests that walk
    into ``items`` therefore see ``{"$ref": "#/$defs/foo"}``. Tests that
    care about the underlying structure call this to follow one hop.
    """
    if "$ref" not in node:
        return node
    ref = node["$ref"]
    assert ref.startswith("#/"), f"only intra-doc refs are supported: {ref}"
    out: dict = schema
    for part in ref[2:].split("/"):
        out = out[part]
    return out


# ---------------------------------------------------------------------------
# 1 — Load
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(PATH_BY_NAME))
def test_schema_file_exists_and_loads_as_json(name: str) -> None:
    """The schema file must exist and parse cleanly as JSON."""
    path = PATH_BY_NAME[name]
    assert path.exists(), f"missing schema file: {path}"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(doc, dict), f"{name} schema must be a JSON object"
    assert (
        doc.get("$schema") == "https://json-schema.org/draft/2020-12/schema"
    ), f"{name} must declare Draft 2020-12 in $schema"
    assert "$id" in doc, f"{name} must declare $id"
    assert "title" in doc, f"{name} must declare title"


# ---------------------------------------------------------------------------
# 2 — Self-validate against Draft 2020-12 meta-schema
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(PATH_BY_NAME))
def test_schema_self_validates_against_draft_2020_12(name: str) -> None:
    """A typo in a keyword would surface as an unknown-keyword diagnostic here."""
    path = PATH_BY_NAME[name]
    doc = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(doc)


# ---------------------------------------------------------------------------
# 3 — Positive fixture validates
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(POSITIVE_BY_NAME))
def test_positive_fixture_validates(name: str) -> None:
    """The hand-written positive sample must validate without errors."""
    path = PATH_BY_NAME[name]
    schema = json.loads(path.read_text(encoding="utf-8"))
    sample = POSITIVE_BY_NAME[name]
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(sample), key=lambda e: e.path)
    assert errors == [], f"{name} positive fixture failed validation:\n" + "\n".join(
        f"  - {list(e.path)}: {e.message}" for e in errors
    )


# ---------------------------------------------------------------------------
# 4 — Negative fixture trips validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(NEGATIVE_BY_NAME))
def test_negative_fixture_fails_validation(name: str) -> None:
    """A deliberately-broken sample must raise at least one validation error."""
    path = PATH_BY_NAME[name]
    schema = json.loads(path.read_text(encoding="utf-8"))
    bad = NEGATIVE_BY_NAME[name]()
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema, cls=Draft202012Validator)


# ---------------------------------------------------------------------------
# 5 — Schema-specific structural invariants
# ---------------------------------------------------------------------------


def test_validation_report_lists_all_ten_gate_ids() -> None:
    """Per PLAN §6b the gate IDs G01..G10 are stable. The schema must enumerate all ten."""
    schema = json.loads(VALIDATION_REPORT_SCHEMA.read_text(encoding="utf-8"))
    item_schema = _resolve(schema, schema["properties"]["checks"]["items"])
    id_enum = item_schema["properties"]["id"]["enum"]
    assert id_enum == [f"G{n:02d}" for n in range(1, 11)]


def test_validation_report_categories_match_plan_section_6b() -> None:
    """The five gate categories must match PLAN §6b: counts, integrity, statistics, structure, safety."""
    schema = json.loads(VALIDATION_REPORT_SCHEMA.read_text(encoding="utf-8"))
    item_schema = _resolve(schema, schema["properties"]["checks"]["items"])
    cat_enum = sorted(item_schema["properties"]["category"]["enum"])
    assert cat_enum == sorted(
        ["counts", "integrity", "statistics", "structure", "safety"]
    )


def test_provenance_carries_every_plan_section_10_field() -> None:
    """PLAN §10 names the fields that fingerprint a run. The schema must accept them all."""
    schema = json.loads(PROVENANCE_SCHEMA.read_text(encoding="utf-8"))
    top = set(schema["properties"].keys())
    required_top_or_nested = {
        "run_id",
        "started_at_utc",
        "finished_at_utc",
        "package_version",
        "prompt_template_version",
        "schema_sha256",
        "spec_sha256",
        "skills_sha256",
        "code",
        "llm",
        "timings_ms",
        "gate_results_summary",
    }
    missing = required_top_or_nested - top
    assert (
        not missing
    ), f"provenance schema is missing top-level fields: {sorted(missing)}"


def test_manifest_artefact_kinds_cover_the_run_outputs() -> None:
    """A manifest must classify every produced artefact under one of the run-output kinds."""
    schema = json.loads(MANIFEST_SCHEMA.read_text(encoding="utf-8"))
    item = _resolve(schema, schema["properties"]["artefacts"]["items"])
    kinds = set(item["properties"]["kind"]["enum"])
    expected = {"skills", "csv", "manifest", "provenance", "validation_report", "eval"}
    missing = expected - kinds
    assert not missing, f"manifest artefact-kind enum is missing: {sorted(missing)}"
