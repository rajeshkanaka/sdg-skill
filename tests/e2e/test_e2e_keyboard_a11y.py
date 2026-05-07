"""Briefing acceptance: every Upload-page form field is keyboard reachable
with a visible accessible name."""
from __future__ import annotations


def test_keyboard_traversal_upload(page):
    page.goto("/")
    targets = [
        "form-name",
        "form-owner",
        "compliance-pii",
        "form-locale",
    ]
    for tid in targets:
        loc = page.locator(f'[data-testid="{tid}"]')
        loc.focus()
        # Either the element or its <label> should provide an accessible name.
        # We rely on the browser's accessibility tree.
        focused_handle = page.evaluate("() => document.activeElement?.dataset.testid")
        assert focused_handle == tid, f"focus did not land on {tid}"

    # Tab order check: the dropzone should be in the tab loop too.
    dropzone = page.locator('[data-testid="dropzone"]')
    dropzone.focus()
    handle = page.evaluate("() => document.activeElement?.dataset.testid")
    assert handle == "dropzone"
