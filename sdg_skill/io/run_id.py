"""Run-id generation and parsing.

Format: ``YYYYMMDD-HHMMSSZ-<8 hex>``. UTC always. The hex suffix is a
``secrets.token_hex(4)`` so two runs starting in the same wall-clock second
do not collide.
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime

_RUN_ID_RE = re.compile(r"^(\d{8})-(\d{6})Z-([0-9a-f]{8})$")


def generate(now: datetime | None = None) -> str:
    """Return a fresh run-id.

    ``now`` is for tests; when omitted, uses current UTC time.
    """
    when = (now or datetime.now(UTC)).astimezone(UTC)
    suffix = secrets.token_hex(4)
    return f"{when:%Y%m%d-%H%M%S}Z-{suffix}"


def is_valid(run_id: str) -> bool:
    return _RUN_ID_RE.match(run_id) is not None


def parse(run_id: str) -> tuple[datetime, str]:
    """Inverse of :func:`generate`. Raises ``ValueError`` on bad input."""
    m = _RUN_ID_RE.match(run_id)
    if not m:
        raise ValueError(f"not a valid run-id: {run_id!r}")
    date_part, time_part, suffix = m.groups()
    when = datetime.strptime(f"{date_part}{time_part}", "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    return when, suffix
