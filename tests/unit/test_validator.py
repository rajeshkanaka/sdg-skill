"""Validator tests against contract-v1.schema.json."""
from __future__ import annotations

import json

import pytest
from ruamel.yaml import YAML

from sdg_skill_authoring.composer import compose
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice
from sdg_skill_authoring.validator import validate_doc, validate_yaml


def _minimum_valid_doc(schema_path) -> dict:
    """A minimal doc that should pass schema (new schema_reference shape)."""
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
                    "columns": {
                        "id": {"generator": "core.uuid_v4"},
                    },
                }
            },
        },
    }


def test_minimum_valid_doc_passes(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    issues = validate_doc(doc, contract_schema_path)
    assert issues == [], issues


def test_unknown_top_level_key_rejected(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    doc["weirdKey"] = 42
    issues = validate_doc(doc, contract_schema_path)
    assert any(
        "weirdKey" in i.message or "additionalProperties" in i.code for i in issues
    )


def test_missing_required_metadata_rejected(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    del doc["metadata"]["owner"]
    issues = validate_doc(doc, contract_schema_path)
    assert any("owner" in i.message for i in issues)


def test_bad_apiversion_rejected(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    doc["apiVersion"] = "wrong"
    issues = validate_doc(doc, contract_schema_path)
    assert any(i.path == "/apiVersion" or "apiVersion" in i.message for i in issues)


def test_bad_locale_rejected(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    doc["spec"]["defaults"] = {"locale": "INVALID-LOCALE-CODE"}
    issues = validate_doc(doc, contract_schema_path)
    assert issues, "expected locale pattern violation"


def test_validate_yaml_passes_for_minimum(contract_schema_path):
    doc = _minimum_valid_doc(contract_schema_path)
    yaml_loader = YAML(typ="safe")
    import io

    buf = io.StringIO()
    yaml_loader.dump(doc, buf)
    text = buf.getvalue()
    valid, issues = validate_yaml(text, contract_schema_path)
    assert valid, [(i.path, i.message) for i in issues]


def test_validate_yaml_parse_error_reported(contract_schema_path):
    valid, issues = validate_yaml("[: not yaml", contract_schema_path)
    assert not valid
    assert issues
    assert issues[0].code == "yaml_parse"


def test_composed_doc_passes_validation(parsed_delta_astra, contract_schema_path):
    """End-to-end: compose() output for Delta Astra must validate."""
    form = FormState(
        name="delta-astra-seed",
        description="Delta Astra synthetic data contract authored via test.",
        owner="rajesh@example.com",
        compliance="pii",
        locale="en-IN",
        schema_path="./schema.sql",
        schema_sha256=parsed_delta_astra.sha256,
        ddl_flavor=parsed_delta_astra.ddl_flavor,
        tables=[
            TableChoice(
                name=t.name,
                rows=10,
                columns=[ColumnChoice(name=c.name) for c in t.columns],
            )
            for t in parsed_delta_astra.tables
        ],
    )
    text = compose(form, parsed_delta_astra)
    valid, issues = validate_yaml(text, contract_schema_path)
    assert valid, [(i.path, i.message) for i in issues[:5]]
