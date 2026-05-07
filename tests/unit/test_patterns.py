"""Acceptance tests for pattern matching against the Delta Astra schema."""
from __future__ import annotations

import pytest

from sdg_skill_authoring.models import ParsedColumn


def test_yaml_loads(pattern_matcher):
    assert len(pattern_matcher.entries) >= 25, "want at least 25 patterns in catalog"


@pytest.mark.parametrize(
    "name,physical,expected_generator,expected_pii",
    [
        ("strEmail", "VARCHAR(255)", "core.pii_email", True),
        ("strMobileNumber", "VARCHAR(20)", "india.phone", True),
        ("strFullName", "VARCHAR(100)", "core.full_name", True),
        ("strFirstName", "VARCHAR(50)", "core.first_name", True),
        ("strLastName", "VARCHAR(50)", "core.last_name", True),
        ("strCity", "VARCHAR(100)", "india.city", False),
        ("strPinCode", "VARCHAR(20)", "india.pin_code", False),
        ("strImageUrl", "TEXT", "core.url_image", False),
        ("dtCreatedDate", "TIMESTAMPTZ", "core.timestamp_recent", False),
        ("dtModifiedDate", "TIMESTAMPTZ", "core.timestamp_recent", False),
        ("bLogicalDelete", "BOOLEAN", "core.boolean_weighted", False),
        ("strFirebaseUid", "VARCHAR(64)", "core.firebase_uid", False),
    ],
)
def test_known_columns_match_expected(
    pattern_matcher, name, physical, expected_generator, expected_pii
):
    col = ParsedColumn(
        name=name,
        physical_type=physical,
        nullable=True,
        pk_member=False,
        fk_target=None,
    )
    suggestions = pattern_matcher.match(col)
    assert suggestions, f"{name}: no suggestions"
    top = suggestions[0]
    assert (
        top.generator == expected_generator
    ), f"{name}: expected {expected_generator}, got {top.generator}"
    assert top.pii is expected_pii


def test_pk_uuid_recognised(pattern_matcher):
    col = ParsedColumn(
        name="iPKRoleMasterId",
        physical_type="UUID",
        nullable=False,
        pk_member=True,
        fk_target=None,
    )
    top = pattern_matcher.best(col)
    assert top is not None
    assert top.generator == "core.uuid_v4"
    assert top.confidence >= 0.9


def test_fk_uuid_recognised(pattern_matcher):
    col = ParsedColumn(
        name="iFKUserMasterId",
        physical_type="UUID",
        nullable=True,
        pk_member=False,
        fk_target=("tblUserMaster", "iPKUserMasterId"),
    )
    top = pattern_matcher.best(col)
    assert top is not None
    assert top.generator == "core.fk_reference"


def test_unknown_column_no_match_or_low_confidence(pattern_matcher):
    col = ParsedColumn(
        name="strSomeWeirdField",
        physical_type="TEXT",
        nullable=True,
        pk_member=False,
        fk_target=None,
    )
    s = pattern_matcher.best(col)
    # We tolerate a low-confidence match (e.g., generic "name") OR no match.
    assert s is None or s.confidence < 0.7


def test_coverage_on_delta_astra(pattern_matcher, parsed_delta_astra):
    """Briefing acceptance: ≥75% of columns get high-confidence (≥0.7) match."""
    all_cols = [c for t in parsed_delta_astra.tables for c in t.columns]
    coverage = pattern_matcher.coverage(all_cols, threshold=0.7)
    # Print unmatched cols for human review (briefing requirement).
    unmatched = [
        f"{t.name}.{c.name}({c.physical_type})"
        for t in parsed_delta_astra.tables
        for c in t.columns
        if not any(s.confidence >= 0.7 for s in pattern_matcher.match(c))
    ]
    print(f"\n[patterns] coverage = {coverage:.0%} ({len(unmatched)} unmatched)")
    if unmatched:
        print("[patterns] unmatched:", unmatched[:30])
    assert coverage >= 0.75, f"coverage {coverage:.0%} below 75%"


def test_types_filter_works(pattern_matcher):
    """A pattern that requires `types: [bool]` should not match a TEXT column."""
    col = ParsedColumn(
        name="bLogicalDelete",
        physical_type="TEXT",  # wrong type
        nullable=True,
        pk_member=False,
        fk_target=None,
    )
    matches = [
        m for m in pattern_matcher.match(col) if m.generator == "core.boolean_weighted"
    ]
    assert not matches, "core.boolean_weighted should be type-gated to BOOLEAN"
