"""Validate every JSON Schema under specs/schemas/ against the Draft 2020-12 metaschema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema


def main() -> int:
    schema_dir = Path(__file__).resolve().parent.parent / "specs" / "schemas"
    if not schema_dir.exists():
        print(f"no schemas yet at {schema_dir} — skipping", file=sys.stderr)
        return 0
    failures: list[tuple[Path, str]] = []
    for path in sorted(schema_dir.glob("*.json")):
        try:
            schema = json.loads(path.read_text())
            jsonschema.Draft202012Validator.check_schema(schema)
            print(f"ok: {path}")
        except Exception as e:
            failures.append((path, str(e)))
    if failures:
        for path, msg in failures:
            print(f"FAIL {path}: {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
