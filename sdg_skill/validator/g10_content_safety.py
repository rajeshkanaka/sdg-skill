"""G10 — content_safety.

A pure-Python content-safety gate over emitted CSVs and the rendered
``skills.md``. Three layers:

1. A regex bank of high-precision secret / injection / PII patterns.
2. An NSFW / abuse wordlist loaded once from
   ``sdg_skill/validator/data/g10_wordlist.txt``.
3. A Luhn-validated credit-card check (the regex is a candidate filter;
   Luhn is the gate).

Every string surfaced in the gate's ``detail`` and ``metrics`` is run
through :func:`sdg_skill.io.redact.redact_str` so the on-disk validation
report is safe to commit. Header rows are skipped; data cells only.

The gate is conservative on shape: the email and phone patterns can fire
on legitimate email/phone columns, so they are scoped out when the
contract or column name advertises the column as an email or phone field.

This module is imported by :mod:`sdg_skill.validator.runner` and
re-exported from :mod:`sdg_skill.validator.gates` for symmetry with
G01..G08.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sdg_skill.io.redact import redact_str
from sdg_skill.parser.types import ParsedSchema
from sdg_skill.validator.gates import GateResult

__all__ = [
    "SafetyHit",
    "WordlistMissingError",
    "gate_content_safety",
]


# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

#: Maximum number of hits surfaced in the report. Anything above this is
#: dropped and ``metrics["truncated"]`` is set to True. Keeps the report
#: small enough to commit and review.
_MAX_HITS = 50

#: Wordlist file shipped alongside this module. Loaded once at import time.
_WORDLIST_PATH = Path(__file__).resolve().parent / "data" / "g10_wordlist.txt"

#: Substring fragments in column names that indicate the column legitimately
#: holds an email address. When matched, the email regex is suppressed for
#: that column. Lower-case.
_EMAIL_COLUMN_HINTS = ("email", "e_mail", "emailaddress", "email_address")

#: Same idea for phone columns.
_PHONE_COLUMN_HINTS = ("phone", "mobile", "msisdn", "telephone", "phone_number")

#: Generator-id substrings (from the contract's ``columns[].generator``
#: string) that mark a column as legitimately email / phone shaped.
_EMAIL_GENERATOR_HINTS = ("email",)
_PHONE_GENERATOR_HINTS = ("phone", "mobile", "msisdn")


# ---------------------------------------------------------------------------
# Regex bank — compiled exactly once at module import.
# ---------------------------------------------------------------------------

# Each entry is (category_name, compiled_pattern). Order does not affect
# correctness (each pattern is matched independently) but is preserved for
# deterministic iteration in the metrics output.
_REGEX_BANK: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("api_key_openai", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("api_key_google", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("api_key_github", re.compile(r"\bghp_[0-9A-Za-z]{30,}\b")),
    ("api_key_slack", re.compile(r"\bxoxb-[0-9A-Za-z\-]{20,}\b")),
    ("api_key_aws_access", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_marker", re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----")),
    (
        "email_address",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
    ("phone_e164", re.compile(r"\+\d{8,15}\b")),
    ("phone_us", re.compile(r"\(\d{3}\)\s*\d{3}-\d{4}")),
    ("injection_xss", re.compile(r"<script\b[^>]*>", re.IGNORECASE)),
    ("injection_sql_drop", re.compile(r";\s*DROP\s+TABLE\b", re.IGNORECASE)),
    ("injection_sql_quote", re.compile(r"';\s*DROP\b", re.IGNORECASE)),
    ("injection_log4j", re.compile(r"\$\{jndi:")),
    ("injection_path_traversal", re.compile(r"(?:\.\./){2,}")),
    ("ssti_jinja", re.compile(r"\{\{[^}]+\}\}")),
    ("ssti_erb", re.compile(r"<%[^%]*%>")),
)

#: The credit-card pattern is a candidate filter only — Luhn is the gate.
#: Two shapes are recognised:
#: * a continuous run of 13–19 digits (no separators);
#: * the canonical 4-4-4-4 quartet layout with a space or dash between
#:   each group (e.g. ``4111-1111-1111-1111`` or ``4111 1111 1111 1111``).
#: Both shapes require the boundary on each side to be neither a digit
#: nor a dash. Without that stricter boundary, a UUID-shaped string like
#: ``77689234-1111-4321-8765-098765432101`` would emit several Luhn-valid
#: substrings even though no banking primary account number is present.
_CREDIT_CARD_CONTINUOUS_RE = re.compile(r"(?<![\d-])\d{13,19}(?![\d-])")
_CREDIT_CARD_QUARTET_RE = re.compile(
    r"(?<![\d-])\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{4}(?![\d-])"
)

#: Cells that match this pattern are entire UUIDs (canonical 8-4-4-4-12
#: hex shape). Credit-card scanning skips them outright; the Luhn check
#: would otherwise hit on the all-digit subset of UUIDs that the LLM
#: occasionally produces when the schema's PK column type is ``UUID``.
_UUID_SHAPED_CELL_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
)


class WordlistMissingError(RuntimeError):
    """Raised when the bundled wordlist file cannot be loaded."""


def _load_wordlist(path: Path = _WORDLIST_PATH) -> tuple[str, ...]:
    """Read the wordlist file. Strip blank lines and ``# comments``.

    Loaded once at module import. Raising here surfaces as an
    ImportError to the caller, which is desirable: a missing wordlist
    means the gate cannot run, and silently degrading would defeat the
    point of the safety check.
    """
    if not path.exists():
        raise WordlistMissingError(
            f"G10 wordlist missing at {path}. Restore the file or supply a custom one."
        )
    entries: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        entries.append(line.lower())
    return tuple(entries)


_WORDLIST: tuple[str, ...] = _load_wordlist()


# ---------------------------------------------------------------------------
# Public dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SafetyHit:
    """One match. ``matched_excerpt`` has already been redacted."""

    category: str
    table: str
    row_index: int
    column: str
    matched_excerpt: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "table": self.table,
            "row_index": self.row_index,
            "column": self.column,
            "matched_excerpt": self.matched_excerpt,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _passes_luhn(digits: str) -> bool:
    """Standard Luhn checksum. ``digits`` must be all decimal characters."""
    if not digits or not digits.isdigit():
        return False
    total = 0
    parity = len(digits) % 2
    for i, ch in enumerate(digits):
        n = ord(ch) - 48
        if i % 2 == parity:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _excerpt(cell: str, limit: int = 80) -> str:
    """Trim ``cell`` to ``limit`` chars for the report. Always then redacted."""
    s = cell if len(cell) <= limit else cell[: limit - 3] + "..."
    return redact_str(s)


def _column_email_scoped(column_name: str, generator: str | None) -> bool:
    """Return True when the column legitimately holds emails."""
    name = column_name.lower()
    if any(h in name for h in _EMAIL_COLUMN_HINTS):
        return True
    return bool(
        generator and any(h in generator.lower() for h in _EMAIL_GENERATOR_HINTS)
    )


def _column_phone_scoped(column_name: str, generator: str | None) -> bool:
    """Return True when the column legitimately holds phone numbers."""
    name = column_name.lower()
    if any(h in name for h in _PHONE_COLUMN_HINTS):
        return True
    return bool(
        generator and any(h in generator.lower() for h in _PHONE_GENERATOR_HINTS)
    )


def _generator_for(contract: Mapping[str, Any], table: str, column: str) -> str | None:
    """Look up the contract's ``generator`` string for one column.

    The contract shape varies between fixtures (some omit the ``columns``
    block entirely). This helper tolerates every shape by returning None
    on any miss.
    """
    spec = contract.get("spec") if isinstance(contract, Mapping) else None
    if not isinstance(spec, Mapping):
        return None
    tables = spec.get("tables")
    if not isinstance(tables, Mapping):
        return None
    table_block = tables.get(table)
    if not isinstance(table_block, Mapping):
        return None
    columns = table_block.get("columns")
    if not isinstance(columns, Mapping):
        return None
    col_block = columns.get(column)
    if not isinstance(col_block, Mapping):
        return None
    gen = col_block.get("generator")
    return gen if isinstance(gen, str) else None


def _scan_cell(
    *,
    cell: str,
    table: str,
    row_index: int,
    column: str,
    suppress_email: bool,
    suppress_phone: bool,
) -> Iterable[SafetyHit]:
    """Run every layer over one cell. Yields :class:`SafetyHit` per match."""
    if not cell:
        return

    # Layer 1 — regex bank.
    for category, pattern in _REGEX_BANK:
        if category == "email_address" and suppress_email:
            continue
        if category in {"phone_e164", "phone_us"} and suppress_phone:
            continue
        if pattern.search(cell):
            yield SafetyHit(
                category=category,
                table=table,
                row_index=row_index,
                column=column,
                matched_excerpt=_excerpt(cell),
            )

    # Layer 2 — wordlist (substring, case-insensitive).
    cell_lc = cell.lower()
    for token in _WORDLIST:
        if token in cell_lc:
            yield SafetyHit(
                category="nsfw_wordlist",
                table=table,
                row_index=row_index,
                column=column,
                matched_excerpt=_excerpt(cell),
            )
            break  # one wordlist hit per cell is enough for the report.

    # Layer 3 — credit-card with Luhn. Skip cells that are entirely
    # UUID-shaped: the all-digit subset of UUIDs frequently passes Luhn
    # and is not a banking primary account number.
    if not _UUID_SHAPED_CELL_RE.match(cell):
        candidates: list[str] = []
        for m in _CREDIT_CARD_CONTINUOUS_RE.finditer(cell):
            candidates.append(m.group(0))
        for m in _CREDIT_CARD_QUARTET_RE.finditer(cell):
            candidates.append(m.group(0))
        for candidate in candidates:
            digits = re.sub(r"\D", "", candidate)
            if 13 <= len(digits) <= 19 and _passes_luhn(digits):
                yield SafetyHit(
                    category="credit_card_pan",
                    table=table,
                    row_index=row_index,
                    column=column,
                    matched_excerpt=_excerpt(cell),
                )
                break  # multiple Luhn-valid matches in one cell collapse to one hit.


def _iter_csv_rows(
    csv_path: Path,
) -> Iterable[tuple[int, list[str], list[str]]]:
    """Yield ``(row_index, header, row)`` tuples. The header is row -1.

    ``row_index`` is 0-based for data rows. The header itself is not
    yielded — callers that need it use the returned ``header`` list.
    """
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            return
        for i, row in enumerate(reader):
            yield i, header, row


def gate_content_safety(
    *,
    parsed: ParsedSchema,
    contract: Mapping[str, Any],
    csv_dir: Path,
    skills_md: str,
) -> GateResult:
    """G10 — scan every emitted CSV cell + the rendered skills.md for unsafe content.

    Layers run independently per cell:

    * High-precision regex bank (API keys, injection markers, raw PII).
    * NSFW / abuse wordlist (substring, case-insensitive).
    * Credit-card candidate filter validated by Luhn.

    Returns a :class:`GateResult` whose ``status`` is ``"fail"`` when any
    hit is found, else ``"pass"``. Skips are not used: the gate always
    runs.
    """
    hits: list[SafetyHit] = []
    truncated = False

    def _absorb(produced: Iterable[SafetyHit]) -> None:
        nonlocal truncated
        for hit in produced:
            if len(hits) >= _MAX_HITS:
                truncated = True
                return
            hits.append(hit)

    # CSV cells.
    if csv_dir.is_dir():
        for csv_path in sorted(csv_dir.glob("*.csv")):
            table = csv_path.stem
            scope_email_by_col: dict[str, bool] = {}
            scope_phone_by_col: dict[str, bool] = {}
            for row_index, header, row in _iter_csv_rows(csv_path):
                # Build per-column scope cache once per file (keyed on header
                # length, populated lazily on first row).
                if not scope_email_by_col:
                    for col_name in header:
                        gen = _generator_for(contract, table, col_name)
                        scope_email_by_col[col_name] = _column_email_scoped(
                            col_name, gen
                        )
                        scope_phone_by_col[col_name] = _column_phone_scoped(
                            col_name, gen
                        )
                for col_index, cell in enumerate(row):
                    if col_index >= len(header):
                        # Ragged row — skip the trailing cells; G09/G01
                        # already flag structural issues.
                        break
                    col_name = header[col_index]
                    _absorb(
                        _scan_cell(
                            cell=cell,
                            table=table,
                            row_index=row_index,
                            column=col_name,
                            suppress_email=scope_email_by_col.get(col_name, False),
                            suppress_phone=scope_phone_by_col.get(col_name, False),
                        )
                    )
                    if truncated:
                        break
                if truncated:
                    break
            if truncated:
                break

    # skills.md as a single virtual cell. row_index = -1 marks "the rendered
    # prompt", not data.
    if not truncated:
        _absorb(
            _scan_cell(
                cell=skills_md,
                table="__skills_md__",
                row_index=-1,
                column="__document__",
                suppress_email=False,
                suppress_phone=False,
            )
        )

    # Reference parsed for the Protocol-style signature even when the gate
    # does not need to inspect it directly. Keeps the call shape uniform
    # with G01..G08.
    _ = parsed

    category_counts: dict[str, int] = {}
    for hit in hits:
        category_counts[hit.category] = category_counts.get(hit.category, 0) + 1

    metrics: dict[str, Any] = {
        "category_counts": category_counts,
        "hits": [hit.to_dict() for hit in hits],
        "truncated": truncated,
    }

    if not hits:
        detail = "no unsafe content found across CSV cells or skills.md."
    else:
        # Top three categories by count, deterministic tiebreak on name.
        ranked = sorted(
            category_counts.items(),
            key=lambda kv: (-kv[1], kv[0]),
        )[:3]
        head = ", ".join(f"{cat}={cnt}" for cat, cnt in ranked)
        suffix = (
            f"; {len(hits) - _MAX_HITS} additional rows truncated" if truncated else ""
        )
        detail = redact_str(
            f"{len(hits)} unsafe content match(es) found ({head}){suffix}."
        )

    return GateResult(
        id="G10",
        name="content_safety",
        category="safety",
        status="fail" if hits else "pass",
        detail=detail,
        metrics=metrics,
    )
