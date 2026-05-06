#!/usr/bin/env python3
"""Validate the specs.md DatasetContract schema against good/bad YAMLs.

Uses only files in this repository so the check is runnable from any checkout.
The authored YAML contract/template is canonically called ``specs.md``.
"""

from __future__ import annotations

import copy
import json
import pathlib
import re

import yaml
from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "schema" / "contract-v1.schema.json"
FILLED_CONTRACT_YAML = ROOT / "docs" / "specs-astra-filled.yaml"
FILLED_CONTRACT_MD = ROOT / "docs" / "specs-astra-filled-example.md"

schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

# Schema must itself be valid Draft 2020-12.
Draft202012Validator.check_schema(schema)
print("PASS  schema is itself valid against Draft 2020-12")

validator = Draft202012Validator(schema)


def extract_yaml_from_md(md_path: pathlib.Path) -> str:
    text = md_path.read_text(encoding="utf-8")
    blocks = re.findall(r"```yaml\n(.*?)\n```", text, re.DOTALL)
    if not blocks:
        raise SystemExit(f"no yaml block in {md_path}")
    # Use the largest block (the actual contract, not snippets in the prose).
    return max(blocks, key=len)


def validate(label: str, doc: object, expect_valid: bool) -> None:
    errors = sorted(validator.iter_errors(doc), key=lambda e: e.path)
    is_valid = not errors
    status = "PASS" if is_valid == expect_valid else "FAIL"
    expectation = "valid" if expect_valid else "invalid"
    print(
        f"{status}  {label} "
        f"(expected {expectation}; got {'valid' if is_valid else f'{len(errors)} error(s)'})"
    )
    if status == "FAIL":
        for e in errors[:5]:
            print(f"        - {'/'.join(map(str, e.path)) or '<root>'}: {e.message}")
        raise SystemExit(1)


# --- Test 1: the standalone specs.md YAML contract should validate ---
contract = yaml.safe_load(FILLED_CONTRACT_YAML.read_text(encoding="utf-8"))
validate("Delta Astra specs.md YAML", contract, expect_valid=True)


# --- Test 2: the markdown-wrapped specs.md example should also validate ---
yaml_text_a = extract_yaml_from_md(FILLED_CONTRACT_MD)
contract_a = yaml.safe_load(yaml_text_a)
validate("Delta Astra specs.md markdown example", contract_a, expect_valid=True)

# --- Negative tests: each should be rejected ---

# Wrong apiVersion
bad1 = copy.deepcopy(contract)
bad1["apiVersion"] = "sdg-skill.io/v2"
validate("rejects unknown apiVersion", bad1, expect_valid=False)

# Inventing a top-level key
bad2 = copy.deepcopy(contract)
bad2["secrets"] = {"api_key": "foo"}
validate("rejects unknown top-level key", bad2, expect_valid=False)

# Unknown generator namespace
bad3 = copy.deepcopy(contract)
bad3["spec"]["tables"]["tblCustOrganizations"]["columns"]["strCustName"][
    "generator"
] = "marvel.captain_america"
validate("rejects unknown generator namespace", bad3, expect_valid=False)

# Unknown distribution kind
bad4 = copy.deepcopy(contract)
bad4["spec"]["tables"]["tblDroneFlights"]["columns"]["fMaxAltitude"]["distribution"][
    "kind"
] = "telepathic"
validate("rejects unknown distribution kind", bad4, expect_valid=False)

# Unknown predicate operator inside cross_column_rules
bad5 = copy.deepcopy(contract)
bad5["spec"]["tables"]["tblDroneFlightRequests"]["cross_column_rules"][0]["when"] = {
    "column": "strStatus",
    "vibes_with": "Cancelled",
}
validate("rejects unknown predicate operator", bad5, expect_valid=False)

# IST timezone (not IANA) — this is one of the bugs we caught earlier
bad6 = copy.deepcopy(contract)
bad6["spec"]["tables"]["tblInvitationTokens"]["columns"]["dtExpiresAt"]["window"][
    "timezone"
] = "IST"
# IANA strings have a slash; "IST" is just a 3-letter abbreviation — but JSON Schema
# only enforces that timezone is a string. We document the IANA convention as a
# runtime check, not a JSON Schema check. So this should still validate.
# (If we wanted strict, we'd add a pattern requiring "/" — but legitimate cases
#  exist like "UTC", "GMT" — so we leave it as a runtime check.)
validate(
    "accepts string timezone (IANA enforcement is a runtime check)",
    bad6,
    expect_valid=True,
)

# Bad semver in requires
bad7 = copy.deepcopy(contract_a)
bad7["requires"]["india"] = "latest"
validate("rejects non-semver pin in requires", bad7, expect_valid=False)

# pii_policy outside enum
bad8 = copy.deepcopy(contract)
bad8["spec"]["defaults"]["pii_policy"] = "kinda-fake"
validate("rejects unknown pii_policy value", bad8, expect_valid=False)

# Malformed predicate (missing column)
bad9 = copy.deepcopy(contract)
bad9["spec"]["tables"]["tblDroneFlightRequests"]["cross_column_rules"][0]["when"] = {
    "eq": "Cancelled"
}
validate("rejects predicate without column", bad9, expect_valid=False)

# Window tuple with three dates (should be exactly 2)
bad10 = copy.deepcopy(contract)
bad10["spec"]["tables"]["tblDroneFlightRequests"]["columns"]["dtScheduledDate"][
    "window"
] = ["2024-06-01", "2025-12-31", "2099-01-01"]
validate("rejects window tuple with !=2 items", bad10, expect_valid=False)

print("\nAll tests complete.")
