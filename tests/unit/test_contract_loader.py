"""Unit tests for ``sdg_skill.composer.contract_loader``.

The loader is the runtime entry point for the authored ``specs.md``
DatasetContract. It must:

1. Read YAML and validate it against ``schemas/contract-v1.schema.json``.
2. Reject unknown keys (the schema is closed; ``additionalProperties: false``).
3. Verify ``spec.schema_reference.sha256`` matches the LF-normalised SHA
   of the supplied DDL bytes when the rich pin is present.
4. Accept the legacy ``spec.schema_ref`` (string) without SHA verification
   so the shipped example contract continues to load.
5. Return both the parsed contract dict and the hex SHA-256 of the
   authored YAML bytes — the latter feeds provenance.spec_sha256.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from sdg_skill.composer.contract_loader import (
    ContractLoadError,
    ContractShaMismatchError,
    load_contract,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DELTA_ASTRA_SPECS = REPO_ROOT / "examples" / "delta-astra" / "expected-specs.md"
DELTA_ASTRA_SCHEMA = REPO_ROOT / "examples" / "delta-astra" / "schema.sql"


def _hex_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _minimal_contract(schema_sha256: str) -> dict:
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "test-contract",
            "description": "x" * 25,
            "owner": "tests",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": schema_sha256,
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


def test_load_valid_contract_returns_dict_and_sha(tmp_path: Path) -> None:
    """Happy path: a schema-valid contract loads cleanly."""
    raw_sql = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    schema_sha = _hex_sha256(raw_sql)
    contract = _minimal_contract(schema_sha)
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    loaded = load_contract(spec_path, raw_sql=raw_sql)

    assert loaded.contract["metadata"]["name"] == "test-contract"
    assert loaded.contract_sha256 == _hex_sha256(spec_path.read_text(encoding="utf-8"))
    assert loaded.path == spec_path
    assert loaded.schema_pin_verified is True


def test_load_rejects_unknown_keys(tmp_path: Path) -> None:
    """The schema is closed — invented keys must be flagged."""
    raw_sql = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    contract = _minimal_contract(_hex_sha256(raw_sql))
    contract["metadata"]["fictional_field"] = "nope"
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractLoadError) as exc:
        load_contract(spec_path, raw_sql=raw_sql)
    assert "fictional_field" in str(exc.value)


def test_load_rejects_missing_required_metadata(tmp_path: Path) -> None:
    raw_sql = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    contract = _minimal_contract(_hex_sha256(raw_sql))
    del contract["metadata"]["owner"]
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractLoadError) as exc:
        load_contract(spec_path, raw_sql=raw_sql)
    assert "owner" in str(exc.value)


def test_load_rejects_sha_mismatch(tmp_path: Path) -> None:
    """A pinned schema SHA that disagrees with the supplied DDL is fatal."""
    raw_sql = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    contract = _minimal_contract("0" * 64)  # bogus pin
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractShaMismatchError) as exc:
        load_contract(spec_path, raw_sql=raw_sql)
    msg = str(exc.value)
    assert "sha256" in msg.lower()
    # The error must name both halves so a human can reconcile.
    assert "0000" in msg or _hex_sha256(raw_sql)[:8] in msg


def test_load_lf_normalises_dll_for_sha_compare(tmp_path: Path) -> None:
    """CRLF DDL must hash the same as LF DDL so Windows checkouts work."""
    raw_lf = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    raw_crlf = raw_lf.replace("\n", "\r\n")
    schema_sha_lf = _hex_sha256(raw_lf)

    contract = _minimal_contract(schema_sha_lf)
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    loaded = load_contract(spec_path, raw_sql=raw_crlf)
    assert loaded.schema_pin_verified is True


def test_load_accepts_legacy_schema_ref_string(tmp_path: Path) -> None:
    """Legacy ``spec.schema_ref: ./schema.sql`` form must load (no SHA pin)."""
    raw_sql = "CREATE TABLE tblFoo (id UUID PRIMARY KEY);\n"
    contract = {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "legacy-pin-test",
            "description": "x" * 25,
            "owner": "tests",
        },
        "spec": {
            "schema_ref": "./schema.sql",
            "tables": {
                "tblFoo": {
                    "rows": 10,
                    "columns": {"id": {"generator": "core.uuid_v4"}},
                }
            },
        },
    }
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")

    loaded = load_contract(spec_path, raw_sql=raw_sql)
    # Legacy form has no SHA to verify, so the flag flips false.
    assert loaded.schema_pin_verified is False
    assert loaded.contract["spec"]["schema_ref"] == "./schema.sql"


def test_load_rejects_yaml_parse_error(tmp_path: Path) -> None:
    spec_path = tmp_path / "specs.md"
    spec_path.write_text(
        "apiVersion: sdg-skill.io/v1\nkind: DatasetContract\nmetadata: {",
        encoding="utf-8",
    )
    with pytest.raises(ContractLoadError) as exc:
        load_contract(spec_path, raw_sql="CREATE TABLE t (id INT);\n")
    assert "yaml" in str(exc.value).lower()


def test_load_rejects_non_mapping_root(tmp_path: Path) -> None:
    spec_path = tmp_path / "specs.md"
    spec_path.write_text("- not: a mapping\n", encoding="utf-8")
    with pytest.raises(ContractLoadError):
        load_contract(spec_path, raw_sql="CREATE TABLE t (id INT);\n")


def test_load_shipped_delta_astra_example() -> None:
    """The shipped example contract must load — it is the regression
    fixture that proves the loader handles real-world authored YAML."""
    if not DELTA_ASTRA_SPECS.is_file() or not DELTA_ASTRA_SCHEMA.is_file():
        pytest.skip("delta-astra example assets not present in this checkout")
    raw_sql = DELTA_ASTRA_SCHEMA.read_text(encoding="utf-8")
    loaded = load_contract(DELTA_ASTRA_SPECS, raw_sql=raw_sql)
    assert loaded.contract["metadata"]["name"] == "delta-astra-seed"
    # The shipped example uses the legacy schema_ref form; SHA pin
    # verification is skipped, but the contract must still load.
    assert loaded.contract["spec"].get("schema_ref") == "./schema.sql"
