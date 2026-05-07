"""G10 content_safety — fault matrix + module-level invariants.

The matrix walks one fault directory per category. Each fixture is a
copy of the positive fixture with exactly one cell mutated to embed
content of the named category. The gate must:

* Surface the category in ``metrics.category_counts``.
* Redact the matched cell when serialising the report.
* Not flag any other category from the surrounding rows.
* Return ``status == "fail"``.

Three module-level tests cover the positive fixture, the redaction
contract, and the >50-hit truncation cap.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
import yaml

from sdg_skill.parser.serialize import from_dict as parsed_from_dict
from sdg_skill.validator.g10_content_safety import (
    _MAX_HITS,
    SafetyHit,
    gate_content_safety,
)
from sdg_skill.validator.runner import validate_run

FIXTURES_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "gates"

# Map each fault directory to the category key the gate must surface.
_FAULT_MATRIX: tuple[tuple[str, str], ...] = (
    ("fault_g10_api_key", "api_key_openai"),
    ("fault_g10_email", "email_address"),
    ("fault_g10_phone", "phone_e164"),
    ("fault_g10_credit_card", "credit_card_pan"),
    ("fault_g10_xss", "injection_xss"),
    ("fault_g10_sql_injection", "injection_sql_quote"),
    ("fault_g10_log4j", "injection_log4j"),
    ("fault_g10_path_traversal", "injection_path_traversal"),
    ("fault_g10_ssti", "ssti_jinja"),
    ("fault_g10_nsfw", "nsfw_wordlist"),
)


def _load_fixture(name: str) -> tuple[Path, dict, object, str]:
    fixture_dir = FIXTURES_ROOT / name
    parsed = parsed_from_dict(
        json.loads((fixture_dir / "parsed_schema.json").read_text(encoding="utf-8"))
    )
    contract = yaml.safe_load((fixture_dir / "specs.md").read_text(encoding="utf-8"))
    skills_md = (fixture_dir / "skills.md").read_text(encoding="utf-8")
    return fixture_dir, contract, parsed, skills_md


def _run_gate(name: str):
    fixture_dir, contract, parsed, skills_md = _load_fixture(name)
    return gate_content_safety(
        parsed=parsed,
        contract=contract,
        csv_dir=fixture_dir / "data",
        skills_md=skills_md,
    )


# ---------------------------------------------------------------------------
# Fault matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture,category", _FAULT_MATRIX)
def test_fault_fixture_surfaces_named_category(fixture: str, category: str) -> None:
    """Each fault directory trips the gate on its named category only."""
    result = _run_gate(fixture)

    assert (
        result.status == "fail"
    ), f"{fixture}: expected fail, got {result.status} ({result.detail})"
    counts = result.metrics["category_counts"]
    assert (
        category in counts
    ), f"{fixture}: expected {category} in counts, got {sorted(counts)}"

    # Detail surfaces the matched cell already redacted.
    hits = result.metrics["hits"]
    assert any(h["category"] == category for h in hits), (
        f"{fixture}: expected at least one hit with category {category}, "
        f"got {[h['category'] for h in hits]}"
    )

    # No false positives: every category surfaced must be either the named
    # one or a credible companion. Each fixture is engineered so only one
    # category fires — anything else is a false positive in the gate.
    surfaced = set(counts) - {category}
    assert not surfaced, (
        f"{fixture}: unexpected categories surfaced alongside {category}: "
        f"{sorted(surfaced)}"
    )


# ---------------------------------------------------------------------------
# Module-level invariants
# ---------------------------------------------------------------------------


def test_g10_passes_clean_csvs() -> None:
    """The unmodified positive fixture must pass G10."""
    result = _run_gate("positive")
    assert result.status == "pass", result.detail
    assert result.metrics["category_counts"] == {}
    assert result.metrics["hits"] == []
    assert result.metrics["truncated"] is False


def test_g10_redacts_secret_in_detail() -> None:
    """Raw API key bytes never reach the report; the redacted form does."""
    fixture_dir, contract, parsed, skills_md = _load_fixture("fault_g10_api_key")
    result = gate_content_safety(
        parsed=parsed,
        contract=contract,
        csv_dir=fixture_dir / "data",
        skills_md=skills_md,
    )

    raw_secret = "sk-AbCdEfGhIjKlMnOpQrSt12345678"
    assert raw_secret not in result.detail
    for hit in result.metrics["hits"]:
        assert raw_secret not in hit["matched_excerpt"]
    # And the redacted form is what shows up.
    excerpts = " ".join(h["matched_excerpt"] for h in result.metrics["hits"])
    assert "sk-***REDACTED***" in excerpts


def test_g10_truncates_hits_at_fifty(tmp_path: Path) -> None:
    """A CSV with 51 hits trips truncation; the report carries exactly 50."""
    fixture_dir, contract, parsed, skills_md = _load_fixture("positive")

    # Stage a tmp run dir that mirrors the positive fixture but swaps in a
    # CSV with 51 distinct API-key hits.
    tmp_data = tmp_path / "data"
    tmp_data.mkdir()
    # Copy the clean authors file untouched so other gates see a clean slate.
    (tmp_data / "authors.csv").write_text(
        (fixture_dir / "data" / "authors.csv").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    n_rows = _MAX_HITS + 1
    posts_path = tmp_data / "posts.csv"
    with posts_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "author_id", "title", "body", "status", "published_at"])
        for i in range(n_rows):
            # Each row carries a distinct OpenAI-shaped key.
            secret = f"sk-AbCdEfGhIjKlMnOpQrSt{i:08d}"
            writer.writerow(
                [
                    1000 + i,
                    1,
                    f"Row {i}",
                    f"Leaked key {secret} appeared in row {i}.",
                    "draft",
                    "",
                ]
            )

    result = gate_content_safety(
        parsed=parsed,
        contract=contract,
        csv_dir=tmp_data,
        skills_md=skills_md,
    )
    assert result.status == "fail"
    assert result.metrics["truncated"] is True
    assert len(result.metrics["hits"]) == _MAX_HITS


# ---------------------------------------------------------------------------
# Orchestrator end-to-end on a fault — confirms the runner wiring.
# ---------------------------------------------------------------------------


def test_runner_propagates_g10_failure() -> None:
    """The orchestrator must surface a G10 fail when a fault fixture trips it."""
    fixture_dir, contract, parsed, skills_md = _load_fixture("fault_g10_credit_card")
    report = validate_run(
        run_dir=fixture_dir,
        parsed=parsed,
        contract=contract,
        skills_md=skills_md,
        run_id="20260507-120000Z-deadbeef",
    )
    by_id = {c.id: c for c in report.checks}
    assert by_id["G10"].status == "fail"
    assert "credit_card_pan" in by_id["G10"].metrics["category_counts"]
    # No other gate was disturbed by the planted PAN.
    other_fails = [c.id for c in report.checks if c.status == "fail" and c.id != "G10"]
    assert other_fails == []
    assert report.passed is False


# ---------------------------------------------------------------------------
# Tiny direct-construction sanity check on the dataclass.
# ---------------------------------------------------------------------------


def test_safety_hit_to_dict_round_trip() -> None:
    hit = SafetyHit(
        category="api_key_openai",
        table="posts",
        row_index=2,
        column="body",
        matched_excerpt="sk-***REDACTED***",
    )
    assert hit.to_dict() == {
        "category": "api_key_openai",
        "table": "posts",
        "row_index": 2,
        "column": "body",
        "matched_excerpt": "sk-***REDACTED***",
    }
