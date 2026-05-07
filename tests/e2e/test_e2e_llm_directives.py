"""End-to-end: author spec.llm directives via the UI and confirm round-trip.

Walks Upload → Tables → Review → opens the LLM directives <details>, sets
token budget, output format, realism target, and asserts the YAML carries
those plus the auto-FK do_not_invent[] list (Delta Astra has many FKs).
"""
from __future__ import annotations

from pathlib import Path


def test_llm_directives_round_trip(page, schema_path: Path):
    page.goto("/")

    # Upload
    page.locator('[data-testid="file-input"]').set_input_files(str(schema_path))
    page.wait_for_selector('[data-testid="parse-summary"]', timeout=10_000)

    # Basics
    page.fill('[data-testid="form-name"]', "llm-delta-astra")
    page.fill('[data-testid="form-owner"]', "rajesh@example.com")
    page.click('[data-testid="compliance-pii"]')

    # Tables
    page.click('[data-testid="next-tables-btn"]')
    page.wait_for_selector('[data-testid="table-list"]', timeout=5_000)

    # Review
    page.click('[data-testid="next-review-btn"]')
    page.wait_for_selector('[data-testid="yaml-textarea"]', timeout=5_000)

    # Open LLM expander, fill fields.
    expander = page.locator('[data-testid="llm-directives-expander"]')
    # <details> needs to be opened — clicking summary works.
    page.evaluate(
        "document.querySelector('[data-testid=\"llm-directives-expander\"]').open = true"
    )
    page.fill('[data-testid="llm-token-budget"]', "250")
    page.select_option('[data-testid="llm-output-format"]', "jsonl")
    page.select_option('[data-testid="llm-realism-target"]', "high")

    # Wait for compose debounce + null_policy or llm to land.
    page.wait_for_function(
        "() => {"
        "const v = (document.querySelector('[data-testid=\"yaml-textarea\"]')?.value || '');"
        "return v.includes('llm:') && v.includes('output_format: jsonl');"
        "}",
        timeout=10_000,
    )
    yaml_text = page.locator('[data-testid="yaml-textarea"]').input_value()
    assert "llm:" in yaml_text
    assert "token_budget_per_row: 250" in yaml_text
    assert "output_format: jsonl" in yaml_text
    assert "realism_target: high" in yaml_text
    assert "do_not_invent:" in yaml_text
    # Delta Astra: 44 inline FKs + 8 audit FKs added via ALTER TABLE.
    # The 8 audit FKs (iCreatedBy/iModifiedBy on the four master tables)
    # used to silently disappear; the parser now recovers them via a
    # regex pre-pass. See ``tests/unit/test_parser_alter_table_fks.py``.
    # Range allows benign schema renames not to break this test.
    do_not_invent_section = yaml_text.split("do_not_invent:", 1)[1].split(
        "prompt_hints", 1
    )[0]
    fk_lines = [
        line
        for line in do_not_invent_section.splitlines()
        if line.strip().startswith("-")
    ]
    assert 50 <= len(fk_lines) <= 60, (
        f"FK extraction regressed: expected 50–60 entries, got {len(fk_lines)}: "
        f"{fk_lines[:5]}…"
    )
    # tblUserMaster is referenced by every audit FK; absence means the
    # ALTER TABLE FK pre-pass regressed.
    assert any(
        "tblUserMaster" in line for line in fk_lines
    ), "ALTER TABLE FK extraction regressed: no tblUserMaster references"
    # pii compliance auto-sets pii_invention_policy: forbid
    assert "pii_invention_policy: forbid" in yaml_text

    # Validate
    page.click('[data-testid="validate-btn"]')
    page.wait_for_selector('[data-testid="valid-indicator"]', timeout=10_000)

    # Sanity: the FK count annotation surfaced in the UI agrees with the
    # do_not_invent[] entries we just counted from the YAML.
    fk_count_text = page.locator('[data-testid="llm-fk-count"]').inner_text().strip()
    assert int(fk_count_text) == len(fk_lines)
    assert 50 <= int(fk_count_text) <= 60

    # Console: app-code errors are unacceptable.
    errs = getattr(page, "_sdg_console_errors", [])
    # Filter out the harmless Chrome extension noise we saw in chromium e2e.
    app_errs = [e for e in errs if "message channel closed" not in e]
    assert not app_errs, f"unexpected console errors: {app_errs[:5]}"
    # Avoid lint warning about unused locator fixture.
    _ = expander
