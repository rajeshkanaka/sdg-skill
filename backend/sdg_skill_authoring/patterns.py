"""Column-name → generator pattern matcher.

Loads `patterns/column_patterns.yml` once at construction time. Given a
ParsedColumn, returns a list of `Suggestion` ranked by confidence.

Design
------
- Patterns are data, not code (briefing non-negotiable #5).
- Matching is regex on the column name (case-insensitive). Optional
  `types: [varchar, ...]` filter further restricts a pattern to specific
  physical types (substring match, lowercased).
- The matcher is dumb: load YAML, run regex, sort by confidence, return.
- Highest-confidence wins; ties broken by file order (preserved via list).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .models import ParsedColumn, Suggestion


@dataclass(frozen=True)
class _PatternEntry:
    name: str
    pattern: re.Pattern[str]
    generator: str
    pii: bool
    confidence: float
    types: tuple[str, ...]
    reason: str


class PatternMatcher:
    """Regex-driven matcher. Built from a YAML file at construction."""

    def __init__(self, entries: list[_PatternEntry]):
        self._entries = entries

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PatternMatcher":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "patterns" not in raw:
            raise ValueError(f"{path}: missing top-level 'patterns:' key")
        entries: list[_PatternEntry] = []
        for i, entry in enumerate(raw["patterns"] or []):
            try:
                entries.append(
                    _PatternEntry(
                        name=str(entry["name"]),
                        pattern=re.compile(str(entry["pattern"]), re.IGNORECASE),
                        generator=str(entry["generator"]),
                        pii=bool(entry.get("pii", False)),
                        confidence=float(entry["confidence"]),
                        types=tuple(str(t).lower() for t in (entry.get("types") or [])),
                        reason=str(entry.get("reason", entry["name"])),
                    )
                )
            except KeyError as exc:
                raise ValueError(f"{path}[{i}]: missing required field {exc}") from exc
            except re.error as exc:
                raise ValueError(
                    f"{path}[{i}] '{entry.get('name')}': bad regex: {exc}"
                ) from exc
        return cls(entries)

    @property
    def entries(self) -> list[_PatternEntry]:
        return list(self._entries)

    def match(self, column: ParsedColumn) -> list[Suggestion]:
        """Return ranked suggestions for a column. Empty list if nothing matches."""
        matches: list[Suggestion] = []
        physical_lower = column.physical_type.lower()
        for entry in self._entries:
            if entry.types and not any(t in physical_lower for t in entry.types):
                continue
            if entry.pattern.search(column.name):
                matches.append(
                    Suggestion(
                        generator=entry.generator,
                        pii=entry.pii,
                        confidence=entry.confidence,
                        reason=entry.reason,
                    )
                )
        # Stable sort by descending confidence; preserve insertion order on ties.
        matches.sort(key=lambda s: -s.confidence)
        return matches

    def best(self, column: ParsedColumn) -> Suggestion | None:
        m = self.match(column)
        return m[0] if m else None

    def coverage(self, columns: list[ParsedColumn], threshold: float = 0.7) -> float:
        """Fraction of columns with at least one suggestion ≥ threshold."""
        if not columns:
            return 0.0
        hit = sum(
            1 for c in columns if any(s.confidence >= threshold for s in self.match(c))
        )
        return hit / len(columns)
