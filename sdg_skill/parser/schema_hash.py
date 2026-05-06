"""Canonical schema hash.

We want two `schema.sql` files that differ only in whitespace, comments,
or trailing semicolons to hash to the same value. This is the identity
that gets baked into skills.md frontmatter as ``schema_hash``.
"""

from __future__ import annotations

import hashlib
import re

_SQL_LINE_COMMENT = re.compile(r"--[^\n]*")
_SQL_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", flags=re.DOTALL)
_WHITESPACE = re.compile(r"\s+")
_SPACE_AROUND_PUNCT = re.compile(r"\s*([(),;])\s*")


def canonicalise(sql: str) -> str:
    out = _SQL_BLOCK_COMMENT.sub(" ", sql)
    out = _SQL_LINE_COMMENT.sub(" ", out)
    out = _WHITESPACE.sub(" ", out)
    out = _SPACE_AROUND_PUNCT.sub(r" \1 ", out)
    out = _WHITESPACE.sub(" ", out)
    return out.strip().lower()


def schema_hash(sql: str) -> str:
    """Return ``sha256:<64 hex>`` for the canonicalised SQL."""
    digest = hashlib.sha256(canonicalise(sql).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
