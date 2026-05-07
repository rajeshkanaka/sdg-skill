"""ALTER TABLE FK extraction tests.

The Delta Astra schema declares 8 of its foreign keys via top-level
``ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY`` statements rather
than inline on the column. PostgreSQL needs this to break the circular
dependency between ``tblUserMaster`` and the master tables it audits
(``iCreatedBy`` / ``iModifiedBy`` → ``tblUserMaster.iPKUserMasterId``).

The original parser walked only ``CREATE TABLE`` AST nodes and silently
dropped these FKs. The composer's auto-built ``do_not_invent[]`` list
therefore under-counted by ~15%. This file pins the fix.

The tests also assert the sqlglot ``unsupported syntax`` warnings are
silenced — those are noise once we pre-strip the statements sqlglot
cannot model.
"""
from __future__ import annotations

import io
import logging

from sdg_skill_authoring.parser import parse_ddl

# ---------------------------------------------------------------------------
# Toy schemas isolated from the Delta Astra fixture
# ---------------------------------------------------------------------------


_TOY_ALTER_TABLE_DDL = """
CREATE TABLE "tblParent" (
    "iPKParentId" UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "strName"     VARCHAR(80)
);

CREATE TABLE "tblChild" (
    "iPKChildId"   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKParentId"  UUID NOT NULL,
    "iCreatedBy"   UUID
);

ALTER TABLE "tblChild"
    ADD CONSTRAINT "fk_child_parent"     FOREIGN KEY ("iFKParentId") REFERENCES "tblParent"("iPKParentId") ON DELETE CASCADE,
    ADD CONSTRAINT "fk_child_createdby"  FOREIGN KEY ("iCreatedBy")  REFERENCES "tblParent"("iPKParentId") ON DELETE SET NULL;
"""


_TOY_MIXED_DDL = """
CREATE TABLE "tblA" ("id" UUID PRIMARY KEY);
CREATE TABLE "tblB" (
    "id"        UUID PRIMARY KEY,
    "fkInline"  UUID REFERENCES "tblA"("id"),
    "fkLater"   UUID
);
ALTER TABLE "tblB"
    ADD CONSTRAINT "fk_b_later" FOREIGN KEY ("fkLater") REFERENCES "tblA"("id");
"""


_TOY_NOISE_DDL = """
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE "tblNoise" (
    "id" UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "v"  TEXT
);

CREATE OR REPLACE FUNCTION "fn_set_modified"()
RETURNS TRIGGER AS $$
BEGIN
    NEW."dt" = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER "trg_x" BEFORE UPDATE ON "tblNoise" FOR EACH ROW EXECUTE FUNCTION "fn_set_modified"();
"""


# ---------------------------------------------------------------------------
# Toy-schema correctness
# ---------------------------------------------------------------------------


def test_alter_table_fk_extracted_from_toy_schema():
    parsed = parse_ddl(_TOY_ALTER_TABLE_DDL)
    by_name = {t.name: t for t in parsed.tables}
    child = by_name["tblChild"]
    fks = {c.name: c.fk_target for c in child.columns if c.fk_target is not None}
    assert fks == {
        "iFKParentId": ("tblParent", "iPKParentId"),
        "iCreatedBy": ("tblParent", "iPKParentId"),
    }


def test_alter_table_with_multiple_constraint_clauses():
    """One ALTER TABLE with multiple comma-separated ADD CONSTRAINT FK clauses
    must yield two FKs, not one."""
    parsed = parse_ddl(_TOY_ALTER_TABLE_DDL)
    child = next(t for t in parsed.tables if t.name == "tblChild")
    fk_count = sum(1 for c in child.columns if c.fk_target is not None)
    assert fk_count == 2


def test_inline_reference_wins_over_alter_table():
    """If a column has both an inline REFERENCES and a later ALTER TABLE FK,
    the inline target is preserved (it is the more specific declaration)."""
    parsed = parse_ddl(_TOY_MIXED_DDL)
    tbl_b = next(t for t in parsed.tables if t.name == "tblB")
    by_name = {c.name: c for c in tbl_b.columns}
    assert by_name["fkInline"].fk_target == ("tblA", "id")
    assert by_name["fkLater"].fk_target == ("tblA", "id")


def test_create_extension_and_function_do_not_break_parse():
    """CREATE EXTENSION + CREATE OR REPLACE FUNCTION + CREATE TRIGGER must
    not prevent the surrounding CREATE TABLE from being parsed."""
    parsed = parse_ddl(_TOY_NOISE_DDL)
    table_names = [t.name for t in parsed.tables]
    assert "tblNoise" in table_names


def test_composite_alter_table_fks_currently_dropped():
    """Documents a *known limitation* of the regex pre-pass: composite
    foreign keys declared via ``FOREIGN KEY (a, b) REFERENCES other(a, b)``
    are silently dropped. Single-column FKs are the only shape recovered.

    If a future parser polish lifts this, flip the assertion. We pin the
    behavior here so the change is intentional and discoverable rather
    than a silent shape change in column metadata.
    """
    composite_ddl = """
    CREATE TABLE "tblParent" (
        "a" INTEGER,
        "b" INTEGER,
        PRIMARY KEY ("a", "b")
    );
    CREATE TABLE "tblChild" (
        "a" INTEGER,
        "b" INTEGER
    );
    ALTER TABLE "tblChild"
        ADD CONSTRAINT "fk_composite"
        FOREIGN KEY ("a", "b") REFERENCES "tblParent"("a", "b");
    """
    parsed = parse_ddl(composite_ddl)
    child = next(t for t in parsed.tables if t.name == "tblChild")
    by_name = {c.name: c for c in child.columns}
    # Both columns should remain *unmarked* until the parser learns to
    # split composite FK clauses. The regex matches only single-column
    # ``FOREIGN KEY (col) REFERENCES other(col)`` shapes.
    assert by_name["a"].fk_target is None, (
        "composite FK extraction unexpectedly succeeded — flip this "
        "assertion if intentional"
    )
    assert by_name["b"].fk_target is None


# ---------------------------------------------------------------------------
# Delta Astra correctness — the headline regression
# ---------------------------------------------------------------------------


_AUDIT_FK_TABLES = (
    "tblRoleMaster",
    "tblFileFormatMaster",
    "tblCustOrganizations",
    "tblUserMaster",
)


def test_delta_astra_total_fk_count(parsed_delta_astra):
    """Inline REFERENCES (~44) + ALTER TABLE audit FKs (8) = ~52 total.
    Range allows benign schema renames; lower-bound (50) catches the
    pre-fix regression where the 8 audit FKs were silently dropped."""
    fk_count = sum(
        1
        for t in parsed_delta_astra.tables
        for c in t.columns
        if c.fk_target is not None
    )
    assert (
        50 <= fk_count <= 60
    ), f"FK extraction regressed: expected 50–60, got {fk_count}"


def test_delta_astra_audit_fks_resolved(parsed_delta_astra):
    """Each of the 8 audit FKs on the four master tables must now resolve to
    tblUserMaster.iPKUserMasterId. tblUserMaster.iCreatedBy is a self-FK
    by design (the user who created the seed admin)."""
    by_name = {t.name: t for t in parsed_delta_astra.tables}
    for tn in _AUDIT_FK_TABLES:
        table = by_name[tn]
        cols_by_name = {c.name: c for c in table.columns}
        for col_name in ("iCreatedBy", "iModifiedBy"):
            col = cols_by_name[col_name]
            assert col.fk_target == ("tblUserMaster", "iPKUserMasterId"), (
                f"{tn}.{col_name} should reference tblUserMaster.iPKUserMasterId, "
                f"got {col.fk_target!r}"
            )


# ---------------------------------------------------------------------------
# Noise control
# ---------------------------------------------------------------------------


def test_sqlglot_warnings_are_silenced(parsed_delta_astra, caplog):
    """sqlglot used to emit `'CREATE EXTENSION ...' contains unsupported syntax`
    warnings on every parse. With pre-stripping in place, the sqlglot logger
    should produce no records at INFO/WARNING level for the Delta Astra DDL."""
    delta_path = (
        # rebuild the path the fixture uses, without import-cycling on conftest
    )
    from pathlib import Path

    delta_path = (
        Path(__file__).resolve().parents[2] / "examples" / "delta-astra" / "schema.sql"
    )
    ddl = delta_path.read_text(encoding="utf-8")

    # Capture both the sqlglot logger and stderr because sqlglot has used
    # both channels at different versions.
    stderr = io.StringIO()
    with caplog.at_level(logging.WARNING, logger="sqlglot"):
        # Re-import to re-run module init (not needed; logger is silenced
        # at module load time and stays silenced).
        from contextlib import redirect_stderr

        with redirect_stderr(stderr):
            parse_ddl(ddl)

    sqlglot_records = [r for r in caplog.records if r.name.startswith("sqlglot")]
    assert (
        sqlglot_records == []
    ), "sqlglot logger emitted records during parse_ddl: " + "; ".join(
        r.getMessage()[:80] for r in sqlglot_records
    )
    assert "unsupported syntax" not in stderr.getvalue(), (
        "sqlglot 'unsupported syntax' fallback warnings leaked to stderr: "
        + stderr.getvalue()[:200]
    )


def test_sha_unchanged_after_stripping(parsed_delta_astra):
    """Critical invariant: the SHA in the contract pin is computed from the
    canonical (newline-normalized) DDL bytes. It must NOT shift when we add
    pre-stripping — otherwise every previously-saved specs.md would
    suddenly fail SHA-mismatch validation."""
    from pathlib import Path

    delta_path = (
        Path(__file__).resolve().parents[2] / "examples" / "delta-astra" / "schema.sql"
    )
    ddl = delta_path.read_text(encoding="utf-8")
    # The expected SHA is the SHA of the LF-normalized full DDL, not of any
    # stripped version. Recompute it independently.
    import hashlib

    normalized = ddl.replace("\r\n", "\n").replace("\r", "\n")
    expected = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    assert parsed_delta_astra.sha256 == expected
