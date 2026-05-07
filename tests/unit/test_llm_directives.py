"""LLM directives tests for Increment 3 (C+ → B+).

Reportcard §10 was the worst-graded section (F). The shipped grammar had
nothing to say about the data-generating LLM beyond a `banned[]` list.

The new spec.llm block (research §C, §D row 10) lets the contract pin
preferred model, token budget, output format, refusal handling, content
safety, and a FK-derived `do_not_invent[]` list. The composer auto-lifts
every FK column into top-level `do_not_invent` so the LLM gets the most
important contract-as-code primitive: "these values come from the parent
row, never invent them."
"""
from __future__ import annotations

from sdg_skill_authoring.composer import compose, form_from_yaml, load_yaml
from sdg_skill_authoring.models import ColumnChoice, FormState, TableChoice
from sdg_skill_authoring.parser import parse_ddl
from sdg_skill_authoring.validator import validate_doc, validate_yaml


def _form(parsed) -> FormState:
    return FormState(
        name="llm-test",
        description="LLM-directives round-trip test contract.",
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


# ---------------------------------------------------------------------------
# Auto-FK lifting
# ---------------------------------------------------------------------------


def test_compose_emits_do_not_invent_for_all_fk_columns_on_delta_astra(
    parsed_delta_astra,
):
    text = compose(_form(parsed_delta_astra), parsed_delta_astra)
    doc = load_yaml(text)
    dni = doc["spec"]["llm"]["do_not_invent"]
    # Every FK column must appear, in 'table.column' form.
    fk_pairs = [
        (t.name, c.name)
        for t in parsed_delta_astra.tables
        for c in t.columns
        if c.fk_target is not None
    ]
    expected = sorted(f"{t}.{c}" for t, c in fk_pairs)
    assert list(dni) == expected
    # Sanity: Delta Astra has many FK columns.
    assert len(expected) >= 5


def test_compose_omits_llm_block_when_no_fields_set_and_no_fk():
    """Toy schema with zero FKs and no user inputs → no llm block."""
    ddl = (
        'CREATE TABLE "tblFoo" ('
        '  "id" UUID PRIMARY KEY DEFAULT gen_random_uuid(), '
        '  "name" VARCHAR(80)'
        ");\n"
    )
    parsed = parse_ddl(ddl)
    form = FormState(
        name="toy",
        description="Toy contract with no FK and no LLM hints.",
        owner="owner@example.com",
        compliance="none",  # no auto pii_invention_policy
        schema_path="./toy.sql",
        schema_sha256=parsed.sha256,
        ddl_flavor=parsed.ddl_flavor,
        tables=[
            TableChoice(
                name=t.name,
                rows=5,
                columns=[ColumnChoice(name=c.name) for c in t.columns],
            )
            for t in parsed.tables
        ],
    )
    text = compose(form, parsed)
    assert "llm:" not in text


def test_compose_auto_sets_pii_invention_forbid_when_compliance_pii(
    parsed_delta_astra,
):
    form = _form(parsed_delta_astra)
    assert form.compliance == "pii"
    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    cs = doc["spec"]["llm"]["content_safety"]
    assert cs["pii_invention_policy"] == "forbid"


def test_compose_no_content_safety_when_compliance_none():
    """Toy schema with FK but compliance none → llm has do_not_invent only."""
    ddl = (
        'CREATE TABLE "tblParent" ("id" UUID PRIMARY KEY);\n'
        'CREATE TABLE "tblChild" ("id" UUID PRIMARY KEY, "parent" UUID REFERENCES "tblParent"("id"));\n'
    )
    parsed = parse_ddl(ddl)
    form = FormState(
        name="toy-fk",
        description="Toy schema with FK but compliance=none.",
        owner="owner@example.com",
        compliance="none",
        schema_path="./toy.sql",
        schema_sha256=parsed.sha256,
        ddl_flavor=parsed.ddl_flavor,
        tables=[
            TableChoice(
                name=t.name,
                rows=5,
                columns=[ColumnChoice(name=c.name) for c in t.columns],
            )
            for t in parsed.tables
        ],
    )
    text = compose(form, parsed)
    doc = load_yaml(text)
    llm = doc["spec"]["llm"]
    assert "do_not_invent" in llm
    assert "content_safety" not in llm


# ---------------------------------------------------------------------------
# User-set fields
# ---------------------------------------------------------------------------


def test_compose_emits_token_budget_when_set(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_token_budget_per_row = 250
    text = compose(form, parsed_delta_astra)
    assert "token_budget_per_row: 250" in text


def test_compose_emits_output_format_jsonl(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_output_format = "jsonl"
    text = compose(form, parsed_delta_astra)
    assert "output_format: jsonl" in text


def test_compose_emits_realism_target_in_prompt_hints(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_realism_target = "high"
    text = compose(form, parsed_delta_astra)
    assert "prompt_hints:" in text
    assert "realism_target: high" in text


def test_compose_emits_preferred_model(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_preferred_model = "claude-sonnet-4-6"
    text = compose(form, parsed_delta_astra)
    assert "preferred_model: claude-sonnet-4-6" in text


# ---------------------------------------------------------------------------
# Schema-level rejections
# ---------------------------------------------------------------------------


def _doc_with_llm(llm: dict) -> dict:
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "llm-fixture",
            "description": "x" * 25,
            "owner": "owner@example.com",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": "a" * 64,
                "ddl_flavor": "postgresql",
            },
            "llm": llm,
            "tables": {
                "tblFoo": {
                    "rows": 10,
                    "columns": {"id": {"generator": "core.uuid_v4"}},
                }
            },
        },
    }


def test_validator_accepts_full_llm_block(contract_schema_path):
    full = {
        "preferred_model": "claude-sonnet-4-6",
        "token_budget_per_row": 250,
        "batch_size": 32,
        "output_format": "jsonl",
        "refusal_handling": {"on_refusal": "skip_and_log", "max_retries": 2},
        "content_safety": {
            "block_categories": ["violence", "self_harm"],
            "pii_invention_policy": "forbid",
        },
        "do_not_invent": ["tblFoo.id"],
        "prompt_hints": {
            "realism_target": "high",
            "domain_voice": "matter-of-fact",
            "avoid_phrases": ["lorem", "ipsum"],
        },
    }
    issues = validate_doc(_doc_with_llm(full), contract_schema_path)
    assert issues == [], issues


def test_validator_rejects_unknown_output_format(contract_schema_path):
    issues = validate_doc(_doc_with_llm({"output_format": "xml"}), contract_schema_path)
    assert any("output_format" in i.path or "enum" in i.code for i in issues), issues


def test_validator_rejects_negative_token_budget(contract_schema_path):
    issues = validate_doc(
        _doc_with_llm({"token_budget_per_row": -10}), contract_schema_path
    )
    assert any(
        "token_budget_per_row" in i.path or "minimum" in i.code for i in issues
    ), issues


def test_validator_rejects_unknown_refusal(contract_schema_path):
    issues = validate_doc(
        _doc_with_llm({"refusal_handling": {"on_refusal": "ignore"}}),
        contract_schema_path,
    )
    assert any("on_refusal" in i.path or "enum" in i.code for i in issues)


def test_validator_rejects_unknown_realism_target(contract_schema_path):
    issues = validate_doc(
        _doc_with_llm({"prompt_hints": {"realism_target": "extreme"}}),
        contract_schema_path,
    )
    assert any("realism_target" in i.path or "enum" in i.code for i in issues)


def test_validator_rejects_unknown_block_category(contract_schema_path):
    issues = validate_doc(
        _doc_with_llm({"content_safety": {"block_categories": ["doping"]}}),
        contract_schema_path,
    )
    assert any("block_categories" in i.path or "enum" in i.code for i in issues)


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_form_from_yaml_round_trip_llm_block(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_preferred_model = "claude-sonnet-4-6"
    form.llm_token_budget_per_row = 250
    form.llm_batch_size = 32
    form.llm_output_format = "jsonl"
    form.llm_realism_target = "high"
    form.llm_domain_voice = "matter-of-fact"

    text = compose(form, parsed_delta_astra)
    valid, issues = validate_yaml(text, contract_schema_path_from_fixtures())
    assert valid, [(i.path, i.message) for i in issues]

    recovered = form_from_yaml(text, parsed=parsed_delta_astra)
    assert recovered.llm_preferred_model == "claude-sonnet-4-6"
    assert recovered.llm_token_budget_per_row == 250
    assert recovered.llm_batch_size == 32
    assert recovered.llm_output_format == "jsonl"
    assert recovered.llm_realism_target == "high"
    assert recovered.llm_domain_voice == "matter-of-fact"


def contract_schema_path_from_fixtures():
    """Helper for tests that don't have the fixture wired in."""
    from pathlib import Path

    return Path(__file__).resolve().parents[2] / "schemas" / "contract-v1.schema.json"


def test_compose_yaml_load_shape(parsed_delta_astra):
    form = _form(parsed_delta_astra)
    form.llm_token_budget_per_row = 200
    form.llm_output_format = "json"
    text = compose(form, parsed_delta_astra)
    doc = load_yaml(text)
    llm = doc["spec"]["llm"]
    assert llm["token_budget_per_row"] == 200
    assert llm["output_format"] == "json"
    # Auto FK list must be present + sorted lex
    dni = list(llm["do_not_invent"])
    assert dni == sorted(dni)
