"""Briefing acceptance: invalid YAML edits show error messages."""
from __future__ import annotations

from pathlib import Path


def test_validation_errors_surface(page, schema_path: Path):
    page.goto("/")
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)
    page.fill('[data-testid="form-owner"]', "x@y.com")
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]')
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="yaml-textarea"]')
    page.wait_for_function(
        "() => (document.querySelector('[data-testid=\"yaml-textarea\"]')?.value || '').length > 100",
        timeout=10_000,
    )

    # Manually edit the YAML to inject a bad apiVersion.
    textarea = page.locator('[data-testid="yaml-textarea"]')
    current = textarea.input_value()
    bad = current.replace(
        "apiVersion: sdg-skill.io/v1", "apiVersion: sdg-skill.io/v9999"
    )
    textarea.fill(bad)

    page.click('[data-testid="validate-btn"]')
    page.wait_for_selector('[data-testid="issues-list"]', timeout=10_000)
    issues_text = page.locator('[data-testid="issues-list"]').inner_text().lower()
    assert "apiversion" in issues_text or "/apiversion" in issues_text
