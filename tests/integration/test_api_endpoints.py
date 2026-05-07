"""Integration tests for the FastAPI surface.

Exercises every endpoint with the Delta Astra DDL and asserts the response
shape matches the pydantic models.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def app_client():
    from sdg_skill_authoring.api import create_app

    return TestClient(create_app())


def test_health(app_client):
    r = app_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_get_schema(app_client):
    r = app_client.get("/schema")
    assert r.status_code == 200
    body = r.json()
    assert body["title"].startswith("sdg-skill")
    assert "ColumnSpec" in body["$defs"]


def test_get_patterns(app_client):
    r = app_client.get("/patterns")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 25
    names = {p["name"] for p in body["patterns"]}
    assert {"email", "pk_uuid", "fk_uuid"} <= names


def test_post_parse_with_file(app_client, delta_astra_ddl):
    r = app_client.post(
        "/parse",
        files={"file": ("schema.sql", delta_astra_ddl, "application/sql")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ddl_flavor"] == "postgresql"
    assert len(body["sha256"]) == 64
    assert len(body["tables"]) >= 10
    # First table's columns should each have suggestions or empty list.
    t0 = body["tables"][0]
    assert "columns" in t0


def test_post_parse_with_ddl_field(app_client):
    ddl = 'CREATE TABLE "x" ("id" UUID PRIMARY KEY DEFAULT gen_random_uuid());'
    r = app_client.post("/parse", data={"ddl": ddl})
    assert r.status_code == 200
    body = r.json()
    assert body["tables"][0]["name"] == "x"


def test_post_parse_missing_input_400(app_client):
    r = app_client.post("/parse")
    assert r.status_code == 400


def test_post_compose_returns_valid_yaml(
    app_client, delta_astra_ddl, parsed_delta_astra
):
    form_state = {
        "name": "delta-astra-seed",
        "description": "",
        "owner": "rajesh@example.com",
        "compliance": "pii",
        "locale": "en-IN",
        "schema_path": "./schema.sql",
        "schema_sha256": parsed_delta_astra.sha256,
        "ddl_flavor": "postgresql",
        "requires": {"india": "^1.0.0"},
        "tables": [
            {
                "name": t.name,
                "rows": 5,
                "columns": [{"name": c.name} for c in t.columns],
                "enabled": True,
            }
            for t in parsed_delta_astra.tables[:3]  # 3 tables for speed
        ],
        "banned": [],
        "raw_ddl": delta_astra_ddl,
    }
    r = app_client.post("/compose", json=form_state)
    assert r.status_code == 200, r.text
    yaml_text = r.json()["yaml_text"]
    assert "apiVersion: sdg-skill.io/v1" in yaml_text
    # Round-trip via /validate.
    rv = app_client.post("/validate", json={"yaml_text": yaml_text})
    assert rv.status_code == 200, rv.text
    assert rv.json()["valid"] is True, rv.json()


def test_post_validate_rejects_bad_yaml(app_client):
    bad = "apiVersion: wrong\nkind: NotAContract\n"
    r = app_client.post("/validate", json={"yaml_text": bad})
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is False
    assert body["issues"]


def test_validate_surfaces_parse_warning_when_ddl_unparseable(app_client):
    """If the attached DDL fails to parse, the SHA pin can't be cross-checked.
    The endpoint must surface a typed ``parse_warning`` issue so the UI
    doesn't render a falsely-green ``valid`` indicator. Pre-fix the
    exception was silently swallowed."""
    from unittest.mock import patch

    from sdg_skill_authoring import api as api_module

    valid_yaml = (
        "apiVersion: sdg-skill.io/v1\n"
        "kind: DatasetContract\n"
        "metadata:\n"
        "  name: demo-x\n"
        "  description: A perfectly fine description with enough characters.\n"
        "  owner: rajesh@example.com\n"
        "spec:\n"
        "  schema_reference:\n"
        "    path: ./schema.sql\n"
        "    sha256: " + ("a" * 64) + "\n"
        "    ddl_flavor: postgresql\n"
        "  defaults:\n"
        "    rows: 10\n"
        "    locale: en-IN\n"
        "  tables:\n"
        "    tblFoo:\n"
        "      rows: 10\n"
        "      columns:\n"
        "        id:\n"
        "          generator: core.uuid_v4\n"
    )

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated parser blow-up")

    with patch.object(api_module, "_parse_cached", side_effect=_boom):
        r = app_client.post(
            "/validate",
            json={
                "yaml_text": valid_yaml,
                "raw_ddl": 'CREATE TABLE "x" ("id" UUID PRIMARY KEY);',
                "ddl_flavor": "postgresql",
            },
        )
    assert r.status_code == 200, r.text
    body = r.json()
    parse_warnings = [i for i in body["issues"] if i["code"] == "parse_warning"]
    assert len(parse_warnings) == 1, body
    assert "could not parse" in parse_warnings[0]["message"].lower()
    # ``valid`` is computed by validate_yaml from issues — appending the
    # parse_warning AFTER it forces False.
    assert body["valid"] is False


def test_post_load_round_trip(app_client, delta_astra_ddl, parsed_delta_astra):
    form_state = {
        "name": "rt-test",
        "owner": "rajesh@example.com",
        "compliance": "none",
        "locale": "en-IN",
        "schema_path": "./schema.sql",
        "schema_sha256": parsed_delta_astra.sha256,
        "ddl_flavor": "postgresql",
        "tables": [
            {"name": t.name, "rows": 5, "columns": []}
            for t in parsed_delta_astra.tables[:2]
        ],
        "raw_ddl": delta_astra_ddl,
    }
    r = app_client.post("/compose", json=form_state)
    assert r.status_code == 200, r.text
    yaml_text = r.json()["yaml_text"]
    rl = app_client.post("/load", json={"yaml_text": yaml_text})
    assert rl.status_code == 200
    body = rl.json()
    assert body["form"]["name"] == "rt-test"
    assert body["form"]["compliance"] == "none"
    assert len(body["form"]["tables"]) >= 2


def test_post_validate_yaml_parse_error(app_client):
    r = app_client.post("/validate", json={"yaml_text": "[: not valid"})
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is False
    assert body["issues"][0]["code"] == "yaml_parse"
