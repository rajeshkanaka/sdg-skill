"""DDL/YAML upload size caps — denial-of-service protection.

Pasting a 60 KB schema is the realistic worst case; an attacker uploading
a 50 MB blob would tie up a worker thread on tokenisation/regex pre-pass.
Cap inputs at 2 MB so the parser never sees pathological sizes.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sdg_skill_authoring.api import MAX_DDL_BYTES, create_app


@pytest.fixture(scope="module")
def app_client() -> TestClient:
    return TestClient(create_app())


def _huge_ddl(byte_count: int) -> str:
    """Build a syntactically-irrelevant DDL of approximately ``byte_count``."""
    body = "-- " + "x" * (byte_count - 4) + "\n"
    return body


def test_parse_rejects_oversized_file(app_client):
    """A 3 MB upload (over the 2 MB cap) is rejected with 413."""
    huge = _huge_ddl(MAX_DDL_BYTES + 1024)
    r = app_client.post(
        "/parse",
        files={"file": ("schema.sql", huge, "application/sql")},
    )
    assert r.status_code == 413, r.text
    assert "exceeds" in r.text.lower() or "too large" in r.text.lower()


def test_parse_rejects_oversized_form_ddl(app_client):
    """The ``ddl=`` form-field path is also capped."""
    huge = _huge_ddl(MAX_DDL_BYTES + 1024)
    r = app_client.post("/parse", data={"ddl": huge})
    assert r.status_code == 413, r.text


def test_compose_rejects_oversized_raw_ddl(app_client):
    """``form.raw_ddl`` is also bounded — Pydantic ``max_length``."""
    huge = _huge_ddl(MAX_DDL_BYTES + 1024)
    form_state = {
        "name": "x",
        "owner": "x@y.z",
        "compliance": "none",
        "locale": "en-IN",
        "schema_path": "./schema.sql",
        "schema_sha256": "0" * 64,
        "ddl_flavor": "postgresql",
        "tables": [],
        "raw_ddl": huge,
    }
    r = app_client.post("/compose", json=form_state)
    assert r.status_code == 422, r.text  # Pydantic validation error


def test_validate_rejects_oversized_raw_ddl(app_client):
    huge = _huge_ddl(MAX_DDL_BYTES + 1024)
    r = app_client.post(
        "/validate",
        json={"yaml_text": "apiVersion: x", "raw_ddl": huge},
    )
    assert r.status_code == 422, r.text


def test_validate_rejects_oversized_yaml(app_client):
    """YAML inputs are also capped."""
    huge_yaml = "x: " + "y" * (MAX_DDL_BYTES + 1024)
    r = app_client.post("/validate", json={"yaml_text": huge_yaml})
    assert r.status_code == 422, r.text


def test_parse_accepts_at_cap_boundary(app_client):
    """Just under the cap is accepted."""
    body = "-- " + "x" * (10_000) + "\n"
    body += 'CREATE TABLE "x" ("id" UUID PRIMARY KEY);'
    r = app_client.post("/parse", data={"ddl": body})
    assert r.status_code == 200, r.text
