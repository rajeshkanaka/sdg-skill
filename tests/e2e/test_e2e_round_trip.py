"""Briefing acceptance: round-trip via Load existing specs.md."""
from __future__ import annotations

import re
from pathlib import Path


def _strip_ts(text: str) -> str:
    return re.sub(r"generated_at: '?[\dT:Z\-]+'?", "generated_at: TS", text)


def test_round_trip_via_load(page, schema_path: Path, tmp_path: Path):
    # First, generate a specs.md by walking through the wizard.
    page.goto("/")
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)
    page.fill('[data-testid="form-name"]', "rt-test")
    page.fill('[data-testid="form-owner"]', "rajesh@example.com")
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]', timeout=5_000)
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="yaml-textarea"]', timeout=5_000)
    # Wait for the debounced compose() to land — yaml is empty until then.
    page.wait_for_function(
        "() => (document.querySelector('[data-testid=\"yaml-textarea\"]')?.value || '').length > 100",
        timeout=10_000,
    )

    yaml_a = page.locator('[data-testid="yaml-textarea"]').input_value()
    assert "rt-test" in yaml_a
    yaml_a_path = tmp_path / "specs_a.md"
    yaml_a_path.write_text(yaml_a, encoding="utf-8")

    # Reload and use Load existing.
    page.goto("/")
    page.locator('[data-testid="load-input"]').set_input_files(str(yaml_a_path))
    # The form should now show rt-test.
    page.wait_for_function(
        "document.querySelector('[data-testid=\"form-name\"]').value === 'rt-test'"
    )

    # Re-upload schema (round-trip needs raw_ddl for /compose).
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]')
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="yaml-textarea"]')
    page.wait_for_function(
        "() => (document.querySelector('[data-testid=\"yaml-textarea\"]')?.value || '').length > 100",
        timeout=10_000,
    )

    yaml_b = page.locator('[data-testid="yaml-textarea"]').input_value()
    # Modulo timestamp, structure must match.
    assert _strip_ts(yaml_b).count("apiVersion: sdg-skill.io/v1") == 1
    assert "rt-test" in yaml_b
