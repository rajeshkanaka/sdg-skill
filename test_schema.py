#!/usr/bin/env python3
"""Validate the specs.md DatasetContract schema against good/bad YAMLs.

Top-level smoke check, runnable from any checkout. Loads the canonical
schema (``schemas/contract-v1.schema.json``) and validates the canonical
filled example (``examples/delta-astra/expected-specs.md``). The fuller
test suite lives under ``tests/``.
"""

from __future__ import annotations

import copy
import json
import pathlib
import re

import yaml
from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "schemas" / "contract-v1.schema.json"
CANONICAL_FILLED_MD = ROOT / "examples" / "delta-astra" / "expected-specs.md"

schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

# Schema must itself be valid Draft 2020-12.
Draft202012Validator.check_schema(schema)
print("PASS  schema is itself valid against Draft 2020-12")

validator = Draft202012Validator(schema)


def extract_yaml_from_md(md_path: pathlib.Path) -> str:
    """Return the largest ```yaml ...``` fenced block, or the whole file
    if it has no fence (CLI-emitted golden contracts are bare YAML)."""
    text = md_path.read_text(encoding="utf-8")
    blocks = re.findall(r"```yaml\n(.*?)\n```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len)
    return text


def validate(label: str, doc: object, expect_valid: bool) -> None:
    errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    is_valid = not errors
    status = "PASS" if is_valid == expect_valid else "FAIL"
    expectation = "valid" if expect_valid else "invalid"
    print(
        f"{status}  {label} "
        f"(expected {expectation}; got {'valid' if is_valid else f'{len(errors)} error(s)'})"
    )
    if status == "FAIL":
        for e in errors[:5]:
            path = "/".join(str(p) for p in e.absolute_path) or "<root>"
            print(f"        - {path}: {e.message}")
        raise SystemExit(1)


# --- Positive: the canonical CLI-emitted contract validates ---
yaml_text = extract_yaml_from_md(CANONICAL_FILLED_MD)
contract = yaml.safe_load(yaml_text)
validate("Delta Astra canonical filled contract", contract, expect_valid=True)


# --- Negative tests: each should be rejected ---

bad1 = copy.deepcopy(contract)
bad1["apiVersion"] = "sdg-skill.io/v2"
validate("rejects unknown apiVersion", bad1, expect_valid=False)

bad2 = copy.deepcopy(contract)
bad2["secrets"] = {"api_key": "foo"}
validate("rejects unknown top-level key", bad2, expect_valid=False)

bad3 = copy.deepcopy(contract)
first_table = next(iter(bad3["spec"]["tables"]))
first_col = next(iter(bad3["spec"]["tables"][first_table]["columns"]))
bad3["spec"]["tables"][first_table]["columns"][first_col][
    "generator"
] = "marvel.captain_america"
validate("rejects unknown generator namespace", bad3, expect_valid=False)

bad4 = copy.deepcopy(contract)
if "defaults" not in bad4["spec"]:
    bad4["spec"]["defaults"] = {}
bad4["spec"]["defaults"]["pii_policy"] = "kinda-fake"
validate("rejects unknown pii_policy value", bad4, expect_valid=False)

bad5 = copy.deepcopy(contract)
bad5["requires"]["india"] = "latest"
validate("rejects non-semver pin in requires", bad5, expect_valid=False)

print("\nAll tests complete.")
