"""Schema-reference tests for Increment 1 (C+ → B+).

The contract used to pin the DDL via a free-form `spec.schema_ref: "<path>"`
string. That throws away the integrity primitive — research §A's "always
pin sha256". The new shape:

    spec:
      schema_reference:
        path: ./schema.sql
        sha256: <64-hex>
        ddl_flavor: postgresql      # enum
        ddl_version: PostgreSQL 16  # optional
        pinned_at: 2026-05-07T...   # optional

These tests cover:
  - composer emission shape + correctness;
  - schema-level rejection of missing/malformed values;
  - legacy `schema_ref` strings still parse (no breaking change);
  - semantic SHA mismatch surfaces a typed issue.
"""
from __future__ import annotations

import re

from ruamel.yaml import YAML
from sdg_skill_authoring.composer import compose, form_from_yaml, load_yaml
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice
from sdg_skill_authoring.validator import (
    validate_doc,
    validate_yaml,
    verify_sha_match,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _form(parsed) -> FormState:
    return FormState(
        name="schema-ref-test",
        description="Test contract for schema_reference shape.",
        owner="rajesh@example.com",
        compliance="pii",
        locale="en-IN",
        schema_path="./schema.sql",
        schema_sha256=parsed.sha256,
        ddl_flavor=parsed.ddl_flavor,
        tables=[
            TableChoice(
                name=t.name,
                rows=10,
                columns=[ColumnChoice(name=c.name) for c in t.columns],
            )
            for t in parsed.tables
        ],
    )


def _minimum_valid_doc_new_shape() -> dict:
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "tiny-dataset",
            "description": "x" * 25,
            "owner": "rajesh@example.com",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": "a" * 64,
                "ddl_flavor": "postgresql",
            },
            "tables": {
                "tblFoo": {
                    "rows": 10,
                    "columns": {"id": {"generator": "core.uuid_v4"}},
                }
            },
        },
    }


# ---------------------------------------------------------------------------
# Composer emits the new shape
# ---------------------------------------------------------------------------


def test_compose_emits_schema_reference_object(parsed_delta_astra):
    text = compose(_form(parsed_delta_astra), parsed_delta_astra)
    assert "schema_reference:" in text
    # Legacy line MUST be gone — composer no longer emits the bare string.
    assert re.search(r"^\s*schema_ref:\s", text, re.MULTILINE) is None


def test_compose_emits_correct_sha256(parsed_delta_astra):
    text = compose(_form(parsed_delta_astra), parsed_delta_astra)
    expected = parsed_delta_astra.sha256
    assert f"sha256: {expected}" in text


def test_compose_emits_ddl_flavor(parsed_delta_astra):
    text = compose(_form(parsed_delta_astra), parsed_delta_astra)
    assert "ddl_flavor: postgresql" in text


def test_compose_schema_reference_passes_validation(
    parsed_delta_astra, contract_schema_path
):
    """Composer output is itself a valid contract under the new schema."""
    text = compose(_form(parsed_delta_astra), parsed_delta_astra)
    valid, issues = validate_yaml(text, contract_schema_path)
    assert valid, [(i.path, i.message) for i in issues[:5]]


def test_compose_emits_optional_pinned_at_when_set(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.schema_pinned_at = "2026-05-07T08:30:00Z"
    text = compose(form, parsed_delta_astra)
    assert "pinned_at:" in text
    assert "2026-05-07T08:30:00Z" in text


# ---------------------------------------------------------------------------
# Validator rejects malformed schema_reference
# ---------------------------------------------------------------------------


def test_validator_rejects_missing_sha256(contract_schema_path):
    doc = _minimum_valid_doc_new_shape()
    del doc["spec"]["schema_reference"]["sha256"]
    issues = validate_doc(doc, contract_schema_path)
    assert any("sha256" in i.message for i in issues), issues


def test_validator_rejects_bad_sha256_pattern(contract_schema_path):
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["sha256"] = "not-a-hash"
    issues = validate_doc(doc, contract_schema_path)
    assert any(
        "sha256" in i.path or "pattern" in i.code or "pattern" in i.message
        for i in issues
    ), issues


def test_validator_rejects_uppercase_sha256(contract_schema_path):
    """Pin must be lowercase 64-hex — research §A integrity rule."""
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["sha256"] = "A" * 64
    issues = validate_doc(doc, contract_schema_path)
    assert any("sha256" in i.path for i in issues)


def test_validator_rejects_invalid_ddl_flavor(contract_schema_path):
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["ddl_flavor"] = "cockroachdb"
    issues = validate_doc(doc, contract_schema_path)
    assert any("ddl_flavor" in i.path or "enum" in i.code for i in issues), issues


def test_validator_rejects_unknown_schema_reference_field(contract_schema_path):
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["random"] = "thing"
    issues = validate_doc(doc, contract_schema_path)
    assert any(
        "additionalProperties" in i.code or "random" in i.message for i in issues
    )


def test_validator_rejects_both_schema_ref_and_schema_reference(contract_schema_path):
    """oneOf: only one of the two keys must be present."""
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_ref"] = "./schema.sql"
    issues = validate_doc(doc, contract_schema_path)
    # oneOf failure surfaces as 'oneOf' or its sub-failures.
    assert issues, "expected oneOf violation when both keys present"


def test_validator_emits_typed_issue_for_both_keys_present(contract_schema_path):
    """The raw jsonschema oneOf message is opaque (it dumps the entire spec
    body). When BOTH ``schema_ref`` and ``schema_reference`` are present the
    validator emits an additional, pinpoint issue so the UI can render
    ``cannot set both ... pick one``. This is the single most-common
    "I copied an example contract" foot-gun."""
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_ref"] = "./schema.sql"
    issues = validate_doc(doc, contract_schema_path)
    typed = [i for i in issues if i.code == "schema_ref_conflict"]
    assert len(typed) == 1, f"expected one schema_ref_conflict issue, got {issues}"
    assert "both" in typed[0].message.lower()
    assert "schema_ref" in typed[0].message
    assert "schema_reference" in typed[0].message
    assert typed[0].path == "/spec"


# ---------------------------------------------------------------------------
# Legacy back-compat
# ---------------------------------------------------------------------------


def test_legacy_schema_ref_still_validates(contract_schema_path):
    """Files predating Increment 1 used `spec.schema_ref: "<path>"`. Still legal."""
    doc = {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "legacy-dataset",
            "description": "x" * 25,
            "owner": "owner@example.com",
        },
        "spec": {
            "schema_ref": "./schema.sql",
            "tables": {
                "tblFoo": {
                    "rows": 5,
                    "columns": {"id": {"generator": "core.uuid_v4"}},
                }
            },
        },
    }
    issues = validate_doc(doc, contract_schema_path)
    assert issues == [], issues


def test_legacy_schema_ref_loads_into_form(parsed_delta_astra):
    """form_from_yaml accepts a legacy doc and populates schema_path."""
    legacy_yaml = (
        "apiVersion: sdg-skill.io/v1\n"
        "kind: DatasetContract\n"
        "metadata:\n"
        "  name: legacy-doc\n"
        "  description: legacy contract round-trip test ___ pad\n"
        "  owner: owner@example.com\n"
        "spec:\n"
        "  schema_ref: ./old-schema.sql\n"
        "  tables:\n"
        "    tblFoo:\n"
        "      rows: 5\n"
        "      columns:\n"
        "        id:\n"
        "          generator: core.uuid_v4\n"
    )
    form = form_from_yaml(legacy_yaml, parsed=parsed_delta_astra)
    assert form.schema_path == "./old-schema.sql"
    # No pinned sha came in via the legacy shape; we fall back to parsed sha.
    assert form.schema_sha256 == parsed_delta_astra.sha256


# ---------------------------------------------------------------------------
# Semantic SHA-mismatch verification
# ---------------------------------------------------------------------------


def test_sha_mismatch_surfaces_issue(parsed_delta_astra):
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["sha256"] = "0" * 64
    issue = verify_sha_match(doc, parsed_delta_astra)
    assert issue is not None
    assert issue.code == "sha_mismatch"
    assert issue.path == "/spec/schema_reference/sha256"


def test_sha_match_returns_none(parsed_delta_astra):
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["sha256"] = parsed_delta_astra.sha256
    assert verify_sha_match(doc, parsed_delta_astra) is None


def test_sha_check_skipped_for_legacy_schema_ref(parsed_delta_astra):
    """No sha to check on a legacy doc — verify_sha_match must not fabricate one."""
    doc = {"spec": {"schema_ref": "./schema.sql"}}
    assert verify_sha_match(doc, parsed_delta_astra) is None


def test_validate_yaml_with_parsed_runs_sha_check(
    parsed_delta_astra, contract_schema_path
):
    """The high-level validate_yaml() wires verify_sha_match in when parsed is given."""
    doc = _minimum_valid_doc_new_shape()
    doc["spec"]["schema_reference"]["sha256"] = "f" * 64  # deliberately wrong
    yaml_loader = YAML(typ="safe")
    import io

    buf = io.StringIO()
    yaml_loader.dump(doc, buf)
    text = buf.getvalue()
    valid, issues = validate_yaml(text, contract_schema_path, parsed=parsed_delta_astra)
    assert not valid
    assert any(i.code == "sha_mismatch" for i in issues)


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_form_from_yaml_round_trip_schema_reference(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.schema_pinned_at = "2026-05-07T09:00:00Z"
    form.schema_ddl_version = "PostgreSQL 16.1"
    text = compose(form, parsed_delta_astra)
    recovered = form_from_yaml(text, parsed=parsed_delta_astra)
    assert recovered.schema_path == "./schema.sql"
    assert recovered.schema_sha256 == parsed_delta_astra.sha256
    assert recovered.ddl_flavor == "postgresql"
    assert recovered.schema_pinned_at == "2026-05-07T09:00:00Z"
    assert recovered.schema_ddl_version == "PostgreSQL 16.1"


def test_compose_normalizes_unknown_flavor_to_ansi(parsed_delta_astra):
    """The backend supports flavors (sqlite, unknown) the schema enum doesn't.
    Composer falls back to 'ansi' so the contract still validates."""
    form = _form(parsed_delta_astra)
    form.ddl_flavor = "sqlite"
    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    assert doc["spec"]["schema_reference"]["ddl_flavor"] == "ansi"


def test_parse_ddl_sha_is_newline_invariant():
    """Bug fix: browsers CRLF-normalize multipart text fields; raw JSON does not.
    parse_ddl normalizes to LF before hashing so the two endpoints agree."""
    from sdg_skill_authoring.parser import parse_ddl

    ddl_lf = 'CREATE TABLE "tblA" ("id" UUID PRIMARY KEY);\n'
    ddl_crlf = 'CREATE TABLE "tblA" ("id" UUID PRIMARY KEY);\r\n'
    assert parse_ddl(ddl_lf).sha256 == parse_ddl(ddl_crlf).sha256
