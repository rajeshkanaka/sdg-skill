"""Briefing acceptance: end-to-end happy path."""
from __future__ import annotations

from pathlib import Path

import pytest


def test_happy_path(page, schema_path: Path):
    page.goto("/")

    # Upload — set the file via the hidden input.
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)

    # Fill basics.
    page.fill('[data-testid="form-name"]', "delta-astra-seed")
    page.fill('[data-testid="form-owner"]', "rajesh@example.com")
    page.click('[data-testid="compliance-pii"]')
    page.select_option('[data-testid="form-locale"]', "en-IN")

    # Next → tables.
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]', timeout=5_000)

    # Tweak a row count on tblUserMaster (if present).
    user_input = page.locator('[data-testid="table-rows-tblUserMaster"]')
    if user_input.count() > 0:
        user_input.fill("1000")

    # Next → review.
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="review-summary"]', timeout=5_000)

    # Validate.
    page.click('[data-testid="validate-btn"]')
    page.wait_for_selector('[data-testid="valid-indicator"]', timeout=10_000)
    assert (
        "valid" in page.locator('[data-testid="valid-indicator"]').inner_text().lower()
    )

    # Save (triggers blob download in real browser; we just confirm button works).
    page.click('[data-testid="save-btn"]')

    # No console errors should have leaked.
    errs = getattr(page, "_sdg_console_errors", [])
    assert not errs, f"unexpected console errors: {errs[:5]}"
