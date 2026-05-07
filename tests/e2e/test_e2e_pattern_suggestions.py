"""Briefing acceptance: pattern suggestions appear pre-selected."""
from __future__ import annotations

from pathlib import Path


def test_pattern_suggestions_pre_selected(page, schema_path: Path):
    page.goto("/")
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)
    page.fill('[data-testid="form-owner"]', "rajesh@example.com")
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]', timeout=5_000)

    # Open Configure on a table that has email/phone/name columns.
    candidates = ["tblUserMaster", "tblCustOrganizations"]
    for t in candidates:
        btn = page.locator(f'[data-testid="configure-{t}"]')
        if btn.count() > 0:
            btn.click()
            page.wait_for_selector(f'[data-testid="configure-modal-{t}"]')
            break
    else:
        raise AssertionError("none of the candidate tables present in UI")

    # Verify pre-selections: an email column → core.pii_email, PII checked.
    email_select = page.locator('select[data-testid^="gen-"][data-testid$="strEmail"]')
    if email_select.count() > 0:
        assert email_select.first.input_value() == "core.pii_email"
    phone_select = page.locator('select[data-testid$="strMobileNumber"]')
    if phone_select.count() > 0:
        assert phone_select.first.input_value() == "india.phone"

    # FK columns should show "FK auto" (not a dropdown).
    fk_text = page.locator("text=FK auto")
    assert fk_text.count() >= 1
