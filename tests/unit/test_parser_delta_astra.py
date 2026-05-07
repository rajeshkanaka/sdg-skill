"""Parser acceptance test against the Delta Astra schema.

Numbers (table count, FK count) are encoded after the first successful parse;
they form a regression baseline. Adjust if the schema legitimately changes.
"""
from __future__ import annotations

import pytest


def test_parser_returns_nonempty_schema(parsed_delta_astra):
    assert parsed_delta_astra.ddl_flavor == "postgresql"
    assert len(parsed_delta_astra.sha256) == 64
    assert len(parsed_delta_astra.tables) > 0


def test_parser_table_count_is_in_expected_range(parsed_delta_astra):
    # Delta Astra v8 has ~13-30 tables. Accept any count >= 10 and <= 60 to
    # tolerate minor edits while still catching regressions like 0 / 200.
    n = len(parsed_delta_astra.tables)
    assert 10 <= n <= 60, f"unexpected table count: {n}"


def test_every_column_has_a_physical_type(parsed_delta_astra):
    bad: list[str] = []
    for t in parsed_delta_astra.tables:
        for c in t.columns:
            if not c.physical_type or c.physical_type == "UNKNOWN":
                bad.append(f"{t.name}.{c.name}")
    assert not bad, f"columns with no physical_type: {bad[:10]}"


def test_at_least_five_foreign_keys_detected(parsed_delta_astra):
    fk_count = sum(
        1
        for t in parsed_delta_astra.tables
        for c in t.columns
        if c.fk_target is not None
    )
    assert fk_count >= 5, f"expected ≥5 FKs, got {fk_count}"


def test_primary_keys_present(parsed_delta_astra):
    tables_with_pk = [t for t in parsed_delta_astra.tables if t.primary_key]
    # Most master tables have a single-column PK. Allow a few PK-less
    # link tables, but the majority must have one.
    ratio = len(tables_with_pk) / max(1, len(parsed_delta_astra.tables))
    assert ratio >= 0.7, f"too few tables with PK: {ratio:.0%}"


def test_first_table_is_role_master(parsed_delta_astra):
    """Smoke test: the first CREATE TABLE in the schema is tblRoleMaster."""
    assert parsed_delta_astra.tables[0].name == "tblRoleMaster"


def test_user_master_has_firebase_uid_column(parsed_delta_astra):
    user = next(
        (t for t in parsed_delta_astra.tables if t.name == "tblUserMaster"), None
    )
    if user is None:
        pytest.skip("tblUserMaster not present in this version of the schema")
    cols = {c.name for c in user.columns}
    assert "strFirebaseUid" in cols, f"missing strFirebaseUid; have {sorted(cols)[:8]}…"


def test_no_parse_warnings_on_clean_input(parsed_delta_astra):
    # We allow a couple of soft warnings (e.g., from extension statements)
    # but not parser bombs.
    assert len(parsed_delta_astra.parse_warnings) < 5, parsed_delta_astra.parse_warnings


def test_sha256_is_deterministic(delta_astra_ddl):
    from sdg_skill_authoring.parser import parse_ddl

    a = parse_ddl(delta_astra_ddl)
    b = parse_ddl(delta_astra_ddl)
    assert a.sha256 == b.sha256


def test_flavor_detection_postgresql(delta_astra_ddl):
    from sdg_skill_authoring.parser import detect_flavor

    assert detect_flavor(delta_astra_ddl) == "postgresql"


def test_flavor_detection_mysql():
    from sdg_skill_authoring.parser import detect_flavor

    ddl = """
    CREATE TABLE t (
      id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
      created_at DATETIME
    ) ENGINE=InnoDB;
    """
    assert detect_flavor(ddl) == "mysql"
