from __future__ import annotations

from datetime import UTC

import pytest

from sdg_skill.io.run_id import generate, is_valid, parse


def test_generate_matches_pattern():
    rid = generate()
    assert is_valid(rid)


def test_generate_with_fixed_time(fixed_now):
    rid = generate(now=fixed_now)
    assert rid.startswith("20260428-123045Z-")
    assert is_valid(rid)


def test_generate_unique_within_same_second(fixed_now):
    rid_a = generate(now=fixed_now)
    rid_b = generate(now=fixed_now)
    assert rid_a != rid_b


def test_parse_round_trips(fixed_now):
    rid = generate(now=fixed_now)
    when, suffix = parse(rid)
    assert when == fixed_now.astimezone(UTC)
    assert len(suffix) == 8


def test_parse_rejects_garbage():
    with pytest.raises(ValueError):
        parse("not-a-run-id")


def test_is_valid_rejects_wrong_suffix_length():
    assert not is_valid("20260428-123045Z-abc")
    assert not is_valid("20260428-123045Z-deadbeefdeadbeef")
