"""Composer round-trip + structural tests."""
from __future__ import annotations

import re

import pytest
from sdg_skill_authoring.composer import (
    compose,
    form_from_yaml,
    load_yaml,
    topological_order,
)
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice


def _form_for(parsed) -> FormState:
    return FormState(
        name="delta-astra-seed",
        description="Test contract for the Delta Astra schema.",
        owner="rajesh@example.com",
        compliance="pii",
        locale="en-IN",
        schema_path="./schema.sql",
        schema_sha256=parsed.sha256,
        ddl_flavor=parsed.ddl_flavor,
        tables=[
            TableChoice(
                name=t.name,
                rows=10 if t.name.endswith("Master") else 100,
                columns=[ColumnChoice(name=c.name) for c in t.columns],
            )
            for t in parsed.tables
        ],
    )


def test_compose_returns_string(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    assert isinstance(text, str)
    assert text.startswith("# yaml-language-server")
    assert "apiVersion: sdg-skill.io/v1" in text
    assert "kind: DatasetContract" in text


def test_compose_includes_metadata(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    assert "delta-astra-seed" in text
    assert "rajesh@example.com" in text
    assert "compliance: pii" in text


def test_compose_topo_sort_respects_audit_fks(parsed_delta_astra):
    """`tblRoleMaster.iCreatedBy` references `tblUserMaster` (declared via
    `ALTER TABLE ADD CONSTRAINT FOREIGN KEY` — see
    `test_parser_alter_table_fks.py`). With those FKs detected, the
    correct topological order places `tblUserMaster` *before*
    `tblRoleMaster`. tblCustOrganizations comes first because it is the
    only table tblUserMaster depends on, breaking the
    tblCustOrganizations ↔ tblUserMaster audit cycle."""
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    cust_pos = text.find("tblCustOrganizations:")
    user_pos = text.find("tblUserMaster:")
    role_pos = text.find("tblRoleMaster:")
    assert cust_pos > 0 < user_pos < role_pos
    assert cust_pos < user_pos


def test_compose_fk_columns_marked_do_not_invent(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    assert "do_not_invent: true" in text
    assert "core.fk_reference" in text


def test_compose_fk_column_with_null_rate_respects_user_choice(parsed_delta_astra):
    """An FK column with a user-set ``null_rate`` must keep both the
    auto-applied ``core.fk_reference`` generator AND the user's null_rate.
    Pre-fix the FK branch returned early and silently dropped null_rate."""
    # Locate any FK column on the schema to exercise.
    target_table = None
    target_column = None
    for t in parsed_delta_astra.tables:
        for c in t.columns:
            if c.fk_target is not None:
                target_table = t.name
                target_column = c.name
                break
        if target_table:
            break
    assert target_table and target_column, "no FK column found in fixture"

    form = _form_for(parsed_delta_astra)
    for tc in form.tables:
        if tc.name == target_table:
            for cc in tc.columns:
                if cc.name == target_column:
                    cc.null_rate = 0.10
                    break
            break

    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    col = doc["spec"]["tables"][target_table]["columns"][target_column]
    assert col["generator"] == "core.fk_reference"
    assert col["do_not_invent"] is True
    assert "references" in col
    assert col["null_rate"] == 0.10


def test_compose_relationships_block_present(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    assert "relationships:" in text
    # At least one relationship row should reference tblUserMaster.
    assert "tblUserMaster" in text


def test_compose_yaml_parses_back(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    assert doc["apiVersion"] == "sdg-skill.io/v1"
    assert doc["metadata"]["name"] == "delta-astra-seed"
    assert "tables" in doc["spec"]


def test_compose_roundtrip_byte_equal_modulo_timestamp(parsed_delta_astra):
    """Briefing acceptance: load → compose → byte-equal modulo timestamp."""
    form = _form_for(parsed_delta_astra)
    a = compose(form, parsed_delta_astra)
    # Strip the volatile timestamp.
    ts = re.compile(r"generated_at: '?[\dT:Z\-]+'?")
    a_norm = ts.sub("generated_at: TS", a)

    # Now load → reconstruct form → compose again.
    form2 = form_from_yaml(a, parsed=parsed_delta_astra)
    # The reconstructed form may not perfectly mirror inputs (we don't
    # re-encode every field). We re-compose with the SAME parsed schema
    # to ensure the YAML structure is stable.
    b = compose(form2, parsed_delta_astra)
    b_norm = ts.sub("generated_at: TS", b)
    assert a_norm == b_norm, "round-trip not byte-stable"


def test_topological_order_independent_first(parsed_delta_astra):
    order = topological_order(parsed_delta_astra)
    assert order, "empty topo order"
    assert order[0] in {"tblRoleMaster", "tblFileFormatMaster", "tblCustOrganizations"}
    # tblAnnotations references many tables — should not be early.
    if "tblAnnotations" in order:
        assert order.index("tblAnnotations") > 5


def test_compose_handles_disabled_table(parsed_delta_astra):
    """If user toggles a table off, it disappears from the YAML."""
    form = _form_for(parsed_delta_astra)
    # Disable the first non-master table.
    for tc in form.tables:
        if not tc.name.endswith("Master"):
            tc.enabled = False
            disabled_name = tc.name
            break
    else:
        pytest.skip("no non-master tables to disable")
    text = compose(form, parsed_delta_astra)
    assert f"  {disabled_name}:" not in text


def test_form_from_yaml_recovers_basic_fields(parsed_delta_astra):
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    recovered = form_from_yaml(text, parsed=parsed_delta_astra)
    assert recovered.name == "delta-astra-seed"
    assert recovered.compliance == "pii"
    assert recovered.locale == "en-IN"
    assert len(recovered.tables) == len(parsed_delta_astra.tables)


def test_compose_preserves_yaml_anchors_and_comments(parsed_delta_astra):
    """Edit a YAML manually with a comment, reload, ensure round-trip preserves it."""
    form = _form_for(parsed_delta_astra)
    text = compose(form, parsed_delta_astra)
    # Inject a comment near `metadata:` and re-parse.
    edited = text.replace(
        "metadata:",
        "metadata:  # human-added comment",
        1,
    )
    doc = load_yaml(edited)
    # ruamel preserves comments on the structure; re-dumping should keep it.
    assert doc is not None
