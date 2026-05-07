"""Regression tests for the parser's regex pre-pass against pathological
inputs that triggered backtracking blow-up before the C2 fix.

The earlier ``_ALTER_TABLE_BLOCK = ALTER\\s+TABLE\\s+...\\s+(.+?);`` and
``_CREATE_FUNCTION = CREATE\\s+FUNCTION...[^$]*?\\$\\$.*?\\$\\$;`` patterns
are quadratic in input length when the terminator is missing or
positioned far from the start. The fix uses linear-time alternatives
(``[^;]+;`` for ALTER TABLE bodies and a manually-unrolled $$-bounded
match for function bodies). The 2 MB hard cap above this layer is the
defence-in-depth bound; these tests verify the regex itself is fast
within a generous wall-clock budget on realistic adversarial input.
"""
from __future__ import annotations

import time

from sdg_skill_authoring.parser import parse_ddl

# Allow a generous budget so this remains stable across CI nodes; on a
# 2024 laptop the linear regex completes in ~5 ms even on the
# pathological inputs below.
_BUDGET_SECONDS = 1.0


def test_alter_table_with_no_terminator_completes_quickly():
    """1 MB of whitespace after ``ALTER TABLE x`` with no semicolon used to
    drive the regex into multi-second backtracking."""
    payload = 'CREATE TABLE "x" ("id" UUID PRIMARY KEY);\n' 'ALTER TABLE "x" ' + (
        " " * (1 * 1024 * 1024)
    )
    t0 = time.monotonic()
    parsed = parse_ddl(payload)
    elapsed = time.monotonic() - t0
    assert (
        elapsed < _BUDGET_SECONDS
    ), f"parse_ddl ran {elapsed:.2f}s on adversarial input"
    # The ALTER TABLE without ; doesn't yield any FKs — that's fine.
    assert any(t.name == "x" for t in parsed.tables)


def test_create_function_unterminated_completes_quickly():
    """An open ``$$`` body without close used to slow the function regex."""
    payload = (
        'CREATE TABLE "x" ("id" UUID PRIMARY KEY);\n'
        "CREATE OR REPLACE FUNCTION fn() RETURNS TRIGGER AS $$"
        + ("a" * (1 * 1024 * 1024))  # 1 MB body, no closing $$
    )
    t0 = time.monotonic()
    parse_ddl(payload)
    elapsed = time.monotonic() - t0
    assert (
        elapsed < _BUDGET_SECONDS
    ), f"parse_ddl ran {elapsed:.2f}s on adversarial input"


def test_many_alter_table_statements_scale_linearly():
    """100 well-formed ALTER TABLE statements should scale linearly, not
    quadratically. Old quadratic behavior would push this past budget."""
    head = 'CREATE TABLE "u" ("id" UUID PRIMARY KEY);\n'
    head += 'CREATE TABLE "x" ("id" UUID PRIMARY KEY, "uid" UUID);\n'
    statements = head + "\n".join(
        f'ALTER TABLE "x" ADD CONSTRAINT "fk{i}" '
        f'FOREIGN KEY ("uid") REFERENCES "u"("id");'
        for i in range(100)
    )
    t0 = time.monotonic()
    parse_ddl(statements)
    elapsed = time.monotonic() - t0
    assert (
        elapsed < _BUDGET_SECONDS
    ), f"parse_ddl ran {elapsed:.2f}s on 100 ALTER TABLEs"
