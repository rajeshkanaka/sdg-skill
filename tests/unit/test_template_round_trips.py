"""Gate test: docs/specs-template.md must round-trip through the JSON Schema.

Why this exists
---------------
The template is the public-facing fill-in document. If it drifts away from
the canonical contract grammar (`schemas/contract-v1.schema.json`), a fresh
reader copies it and fails validation on day one. The Phase-E review on
2026-05-07 found eight specific drift points; this gate prevents recurrence.

How it works
------------
1. Read the largest ```yaml ... ``` block from `docs/specs-template.md`.
2. Replace placeholders (`<...>`) with concrete samples that exercise every
   structural shape the template documents.
3. Validate the resulting document against `schemas/contract-v1.schema.json`.
4. Fail loudly if the schema rejects any field — the rejection IS the test.

If the contract grammar grows (e.g. severity tiers ship), update both the
schema and the template; this test will go green when they agree.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from ruamel.yaml import YAML

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "docs" / "specs-template.md"
SCHEMA_PATH = REPO_ROOT / "schemas" / "contract-v1.schema.json"


# ---------------------------------------------------------------------------
# Placeholder fills — kept in one table so the substitution is auditable.
#
# Every <something> token in the template's YAML block is mapped to a value
# that exercises the same shape under the JSON Schema. Tokens that already
# appear inline as concrete values (e.g. `id: 8c5a9e3a-...`) are left alone.
# ---------------------------------------------------------------------------

_PLACEHOLDER_FILLS: dict[str, str] = {
    "<dataset-name>": "tiny-template-test",
    "<team-or-user-handle>": "owner@example.com",
    "<project-id>": "proj-x",
    "<hipaa|pci|sox|none>": "none",
    "<pack-name>": "india",
    "<en-IN|en-US|...>": "en-IN",
    "<INR|USD|EUR|...>": "INR",
    "<tblYourTable>": "tblFoo",
    "<int>": "10",
    "<col_name>": "id",
    "<date_col>": "dt",
    "<namespace.name>": "core.uuid_v4",
    "<num|date>": "0",
    "<normal|log_normal|uniform|poisson|weighted|bernoulli>": "uniform",
    "<YYYY-MM-DD>": "2024-01-01",
    "<weekday-skewed|uniform>": "uniform",
    "<other_col>": "id",
    "<days|hours|paise|m|...>": "days",
    "<reference_data_name>": "fileFormatSet",
    "<v1>": "a",
    "<v2>": "b",
    "<regex>": "^[a-z]+$",
    "<set_name>": "fileFormatSet",
    "<enum|calendar>": "enum",
    "<pack.base_set_name>": "india.cities",
    "<col>": "id",
    "<op>": "eq",
    "<value>": "x",
    "<tblChild>": "tblChild",
    "<tblParent>": "tblFoo",
    "<number>": "5",
    "<poisson|bernoulli|uniform>": "poisson",
    "<key>": "k",
    "<tblOrders.iFKCustomerId>": "tblFoo.id",
    "<tblOrders.strStatus>": "tblFoo.id",
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def filled_template_yaml() -> str:
    text = TEMPLATE_PATH.read_text(encoding="utf-8")
    blocks = re.findall(r"```yaml\n(.*?)\n```", text, re.DOTALL)
    if not blocks:
        raise AssertionError(f"No yaml block in {TEMPLATE_PATH}")
    yaml_text = max(blocks, key=len)
    for placeholder, replacement in _PLACEHOLDER_FILLS.items():
        yaml_text = yaml_text.replace(placeholder, replacement)
    return yaml_text


# ---------------------------------------------------------------------------
# The gate test
# ---------------------------------------------------------------------------


def test_template_yaml_block_validates(schema, filled_template_yaml):
    """The largest YAML block in docs/specs-template.md, with placeholders
    filled in, MUST validate against the canonical contract schema.

    A failure here means the template documents a field the schema does not
    accept, or vice versa. Either ship the schema feature or strip the
    template field — the two must agree."""
    yaml_loader = YAML(typ="safe")
    doc = yaml_loader.load(filled_template_yaml)
    assert doc is not None, "template YAML block parsed to None"

    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(doc),
        key=lambda e: list(e.absolute_path),
    )
    if errors:
        formatted = "\n".join(
            f"  /{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:120]}"
            for e in errors[:10]
        )
        raise AssertionError(
            f"docs/specs-template.md drifts from schemas/contract-v1.schema.json — "
            f"{len(errors)} error(s):\n{formatted}\n\n"
            "Either extend the schema for the missing field, or strip the "
            "template until they agree."
        )


def test_template_apiversion_pinned(filled_template_yaml):
    """Belt-and-braces — the template never invents a v2 apiVersion."""
    assert "apiVersion: sdg-skill.io/v1" in filled_template_yaml


def test_template_kind_pinned(filled_template_yaml):
    """Same for kind."""
    assert "kind: DatasetContract" in filled_template_yaml
