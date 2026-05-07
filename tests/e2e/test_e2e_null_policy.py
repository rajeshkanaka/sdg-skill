"""End-to-end: author null_policy via the UI and confirm it lands in YAML.

Walks Upload → Tables → ConfigureModal → Review, exercising the new
controls added in Increment 2 (C+ → B+).
"""
from __future__ import annotations

from pathlib import Path


def test_null_policy_round_trip(page, schema_path: Path):
    page.goto("/")

    # Upload Delta Astra DDL
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)

    # Basics
    page.fill('[data-testid="form-name"]', "np-delta-astra")
    page.fill('[data-testid="form-owner"]', "rajesh@example.com")
    page.click('[data-testid="compliance-pii"]')

    # Tables page
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]', timeout=5_000)

    # Click MAR, set default rate.
    page.click('[data-testid="null-mechanism-MAR"]')
    page.fill('[data-testid="null-default-rate"]', "0.05")

    # Open Configure on tblUserMaster, set a per-column null_rate via slider.
    page.click('[data-testid="configure-tblUserMaster"]')
    page.wait_for_selector(
        '[data-testid="configure-modal-tblUserMaster"]', timeout=5_000
    )

    # Find any non-FK column row inside the modal and set its null_rate.
    # `strLastName` is a known column on Delta Astra's tblUserMaster.
    slider = page.locator('[data-testid="null-rate-tblUserMaster-strLastName"]')
    slider.fill("0.3")  # type=range supports fill()

    page.click('[data-testid="modal-close"]')

    # Review page
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="yaml-textarea"]', timeout=5_000)
    # Compose is debounced 300ms; wait until the textarea actually has content.
    page.wait_for_function(
        "() => (document.querySelector('[data-testid=\"yaml-textarea\"]')?.value || '').includes('null_policy:')",
        timeout=10_000,
    )
    yaml_text = page.locator('[data-testid="yaml-textarea"]').input_value()
    assert "null_policy:" in yaml_text
    assert "mechanism: MAR" in yaml_text
    assert "default_null_rate: 0.05" in yaml_text
    assert "per_column:" in yaml_text
    assert "table: tblUserMaster" in yaml_text
    assert "column: strLastName" in yaml_text
    assert "rate: 0.3" in yaml_text

    # Validate (positive)
    page.click('[data-testid="validate-btn"]')
    page.wait_for_selector('[data-testid="valid-indicator"]', timeout=10_000)

    errs = getattr(page, "_sdg_console_errors", [])
    assert not errs, f"unexpected console errors: {errs[:5]}"
