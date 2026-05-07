"""Integration tests for the FastAPI surface.

Exercises every endpoint with the Delta Astra DDL and asserts the response
shape matches the pydantic models.
"""
from __future__ import annotations

import json
from pathlib import Path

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
