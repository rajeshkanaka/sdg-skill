"""Null-policy tests for Increment 2 (C+ → B+).

Reportcard §8 was D — schema mentioned a null_rate scalar; nothing surfaced
the missingness *mechanism* (MCAR/MAR/MNAR, Rubin 1976) which research §C
calls "the single most-overlooked control."

These tests cover:
  - composer omits the block when nothing is set (zero noise);
  - emits default + mechanism when the form supplies them;
  - emits per_column[] entries for every column with a null_rate;
  - validator accepts a full block;
  - validator rejects unknown mechanism or rate>1 / rate<0;
  - form_from_yaml round-trips the whole block (default, mechanism, per_column).
"""
from __future__ import annotations

from sdg_skill_authoring.composer import compose, form_from_yaml, load_yaml
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice
from sdg_skill_authoring.validator import validate_doc, validate_yaml


def _form(parsed) -> FormState:
    return FormState(
        name="np-test",
        description="Null-policy round-trip test contract.",
        owner="rajesh@example.com",
        compliance="none",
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


# ---------------------------------------------------------------------------
# Composer emission
# ---------------------------------------------------------------------------


def test_compose_omits_block_when_no_settings(parsed_delta_astra):
    """No mechanism, no default rate, no per-column rates → no null_policy key."""
    form = _form(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    assert "null_policy:" not in text


def test_compose_emits_default_and_mechanism(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.null_policy_default = 0.05
    form.null_policy_mechanism = "MAR"
    text = compose(form, parsed_delta_astra)
    assert "null_policy:" in text
    assert "default_null_rate: 0.05" in text
    assert "mechanism: MAR" in text


def test_compose_emits_per_column_entries(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    # Pick the first non-FK column on the first table.
    first_table = form.tables[0]
    target_col = first_table.columns[0]
    target_col.null_rate = 0.4
    text = compose(form, parsed_delta_astra)
    assert "null_policy:" in text
    assert "per_column:" in text
    assert f"table: {first_table.name}" in text
    assert f"column: {target_col.name}" in text
    assert "rate: 0.4" in text


def test_compose_emits_block_for_per_column_only(parsed_delta_astra):
    """Block must surface even without default/mechanism, as long as one column has a rate."""
    form = _form(parsed_delta_astra)
    form.tables[0].columns[0].null_rate = 0.1
    text = compose(form, parsed_delta_astra)
    assert "null_policy:" in text
    assert "default_null_rate" not in text  # default not set
    assert "mechanism:" not in text
    assert "per_column:" in text


def test_compose_null_policy_passes_validation(
    parsed_delta_astra, contract_schema_path
):
    form = _form(parsed_delta_astra)
    form.null_policy_default = 0.1
    form.null_policy_mechanism = "MNAR"
    form.tables[0].columns[0].null_rate = 0.5
    text = compose(form, parsed_delta_astra)
    valid, issues = validate_yaml(text, contract_schema_path)
    assert valid, [(i.path, i.message) for i in issues]


# ---------------------------------------------------------------------------
# Schema-level rejections
# ---------------------------------------------------------------------------


def _doc_with_null_policy(np: dict) -> dict:
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "np-fixture",
            "description": "x" * 25,
            "owner": "owner@example.com",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": "a" * 64,
                "ddl_flavor": "postgresql",
            },
            "null_policy": np,
            "tables": {
                "tblFoo": {
                    "rows": 10,
                    "columns": {"id": {"generator": "core.uuid_v4"}},
                }
            },
        },
    }


def test_validator_accepts_full_block(contract_schema_path):
    np = {
        "default_null_rate": 0.05,
        "mechanism": "MAR",
        "per_column": [
            {"table": "tblFoo", "column": "id", "rate": 0.3, "mechanism": "MNAR"},
        ],
    }
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert issues == [], issues


def test_validator_rejects_unknown_mechanism(contract_schema_path):
    np = {"mechanism": "OTHER"}
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert any("mechanism" in i.path or "enum" in i.code for i in issues), issues


def test_validator_rejects_rate_above_one(contract_schema_path):
    np = {"default_null_rate": 1.5}
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert any(
        "default_null_rate" in i.path or "maximum" in i.code for i in issues
    ), issues


def test_validator_rejects_negative_rate(contract_schema_path):
    np = {"default_null_rate": -0.1}
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert any(
        "default_null_rate" in i.path or "minimum" in i.code for i in issues
    ), issues


def test_validator_rejects_per_column_missing_rate(contract_schema_path):
    np = {"per_column": [{"table": "tblFoo", "column": "id"}]}
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert any("rate" in i.message for i in issues), issues


def test_validator_rejects_unknown_field(contract_schema_path):
    np = {"foo": "bar"}
    issues = validate_doc(_doc_with_null_policy(np), contract_schema_path)
    assert any("additionalProperties" in i.code or "foo" in i.message for i in issues)


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_form_from_yaml_recovers_null_policy_round_trip(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.null_policy_default = 0.07
    form.null_policy_mechanism = "MNAR"
    target_table = form.tables[0]
    target_col = target_table.columns[0]
    target_col.null_rate = 0.25

    text = compose(form, parsed_delta_astra)
    recovered = form_from_yaml(text, parsed=parsed_delta_astra)
    assert recovered.null_policy_default == 0.07
    assert recovered.null_policy_mechanism == "MNAR"
    # Check the per-column rate landed on the matching ColumnChoice.
    rt = next((t for t in recovered.tables if t.name == target_table.name), None)
    assert rt is not None
    rc = next((c for c in rt.columns if c.name == target_col.name), None)
    assert rc is not None
    assert rc.null_rate == 0.25


def test_compose_yaml_load_shape(parsed_delta_astra):
    """Sanity: the YAML round-trip preserves the per-column entry shape."""
    form = _form(parsed_delta_astra)
    form.null_policy_default = 0.02
    form.null_policy_mechanism = "MCAR"
    form.tables[0].columns[0].null_rate = 0.9
    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    np = doc["spec"]["null_policy"]
    assert np["default_null_rate"] == 0.02
    assert np["mechanism"] == "MCAR"
    assert isinstance(np["per_column"], list)
    assert np["per_column"][0]["rate"] == 0.9
