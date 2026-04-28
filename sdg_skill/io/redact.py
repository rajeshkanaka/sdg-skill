"""Secret-redaction layer.

Every log/provenance write goes through :func:`redact`. The kill-switch
``SDG_SKILL_DISABLE_REDACTION=1`` is dev-only and emits a single WARN line
to stderr the first time a process imports this module with it set.
"""

from __future__ import annotations

import os
import re
import sys
from typing import Any

# Patterns that look like real secrets. Order: most specific first so that
# a matched-and-replaced string does not double-match.
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{20,}"), "sk-***REDACTED***"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "AIza***REDACTED***"),
    (re.compile(r"ghp_[0-9A-Za-z]{30,}"), "ghp_***REDACTED***"),
    (re.compile(r"xoxb-[0-9A-Za-z\-]{20,}"), "xoxb-***REDACTED***"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AKIA***REDACTED***"),
    (
        re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----"),
        "***PRIVATE_KEY_REDACTED***",
    ),
]

# Mapping/dict keys that should have their *value* redacted regardless of
# value content. Substring match, case-insensitive.
_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "secret",
    "token",
    "password",
    "auth",
    "credential",
)

_DISABLE_ENV = "SDG_SKILL_DISABLE_REDACTION"
_warned = False


def _check_disabled() -> bool:
    global _warned
    disabled = os.environ.get(_DISABLE_ENV) == "1"
    if disabled and not _warned:
        print(
            f"WARN: {_DISABLE_ENV}=1 — redaction is DISABLED. Dev only; never set in CI/prod.",
            file=sys.stderr,
        )
        _warned = True
    return disabled


def redact_str(value: str) -> str:
    if _check_disabled():
        return value
    out = value
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def _value_for_key(key: str, value: Any) -> Any:
    if _check_disabled():
        return redact(value)
    key_lc = key.lower()
    if any(frag in key_lc for frag in _KEY_FRAGMENTS) and isinstance(value, str) and value:
        return "***REDACTED***"
    return redact(value)


def redact(value: Any) -> Any:
    """Recursively redact secrets from any JSON-serialisable value."""
    if isinstance(value, str):
        return redact_str(value)
    if isinstance(value, dict):
        return {k: _value_for_key(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(redact(v) for v in value)
    return value
