"""Per-run ``manifest.json`` writer.

The manifest answers *what was produced*. It is one of three run-artefact
files emitted by every full pipeline invocation:

* ``manifest.json`` — physical artefact inventory (this module).
* ``provenance.json`` — execution context: model, cost, timings.
* ``validation_report.json`` — gate G01..G10 outcomes.

The shape produced here matches ``specs/schemas/manifest.schema.json``
exactly. The output is round-trip validated against that schema before a
single byte hits disk: a failure raises :class:`ManifestSchemaError` and
the temp file is removed, so partial writes are impossible.

Atomicity: every write goes ``write_text(tmp)`` → ``fsync`` →
``os.replace(tmp, target)``. A reader that opens the manifest mid-write
sees either the previous version or the new version, never half of each.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from sdg_skill.io.redact import redact

__all__ = [
    "ManifestArtefact",
    "ManifestSchemaError",
    "build_manifest",
    "write_manifest",
]


_SCHEMA_VERSION = 1
_MANIFEST_FILENAME = "manifest.json"
_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "schemas" / "manifest.schema.json"
)


class ManifestSchemaError(ValueError):
    """The assembled manifest failed schema validation; the write was aborted."""


@dataclass(frozen=True)
class ManifestArtefact:
    """One physical artefact recorded in a manifest.

    ``path`` is always relative to ``run_dir`` so a manifest stays valid
    when the run directory is moved or zipped.
    """

    kind: str  # one of: skills, csv, manifest, provenance, validation_report, eval
    name: str
    path: str
    sha256: str
    bytes: int


# Map from on-disk filename or directory hint -> manifest artefact kind.
# Order matters only for documentation; the lookup is exact-match.
_NAME_TO_KIND: dict[str, str] = {
    "skills.md": "skills",
    "specs.md": "skills",  # legacy filename for the composed skill
    "manifest.json": "manifest",
    "provenance.json": "provenance",
    "validation_report.json": "validation_report",
}


def _classify(rel_path: Path) -> str | None:
    """Return the manifest artefact ``kind`` for ``rel_path`` or ``None``.

    Returning ``None`` means the file is intentionally omitted from the
    inventory: sidecars like ``compose_meta.json`` or ``parsed_schema.json``
    are not run-output artefacts in the schema's enumeration.
    """
    name = rel_path.name
    if name in _NAME_TO_KIND:
        return _NAME_TO_KIND[name]
    # Eval outputs (E8) park under eval/. Reserved here so the writer is
    # forward-compatible with that subsystem; today the directory is empty.
    if rel_path.parts[:1] == ("eval",):
        return "eval"
    # Per-table CSVs. Conventionally parked under data/, but accept a
    # flat layout too — older callers passed --out-dir as a sibling of
    # the run dir, and the manifest still ought to inventory those.
    if rel_path.suffix.lower() == ".csv":
        return "csv"
    return None


def _sha256_of_file(path: Path) -> str:
    """Return the bare-hex sha256 of ``path``'s bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _walk_artefacts(run_dir: Path) -> list[ManifestArtefact]:
    """Inventory every classified file under ``run_dir`` (recursive).

    The manifest itself is excluded — including it would create a
    self-referential sha256 dependency. The walk is deterministic:
    artefacts are sorted by relative path so two runs that produced the
    same files always serialise the same manifest.
    """
    out: list[ManifestArtefact] = []
    for path in sorted(run_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(run_dir)
        if rel.name == _MANIFEST_FILENAME:
            continue
        kind = _classify(rel)
        if kind is None:
            continue
        out.append(
            ManifestArtefact(
                kind=kind,
                name=rel.name,
                path=rel.as_posix(),
                sha256=_sha256_of_file(path),
                bytes=path.stat().st_size,
            )
        )
    return out


def _now_z() -> str:
    """ISO-8601 UTC timestamp ending in ``Z`` (seconds precision)."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _strip_sha256_prefix(value: str) -> str:
    """Accept ``sha256:<hex>`` (legacy) or bare ``<hex>``; return bare hex."""
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def _load_schema() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema


def build_manifest(
    *,
    run_id: str,
    run_dir: Path,
    schema_sha256: str,
    spec_sha256: str,
    skills_sha256: str,
    row_counts: Mapping[str, int],
) -> dict[str, Any]:
    """Assemble the manifest dict for a completed run.

    The dict mirrors ``manifest.schema.json`` field-for-field. Source
    hashes accept either bare 64-hex or ``sha256:<hex>`` (the prefix is
    stripped); the schema requires bare hex on disk.

    Raises:
        ManifestSchemaError: The assembled dict failed schema validation
            (e.g. ``run_id`` does not match the expected pattern).
    """
    artefacts = _walk_artefacts(run_dir)

    payload: dict[str, Any] = {
        "run_id": run_id,
        "created_at_utc": _now_z(),
        "schema_version": _SCHEMA_VERSION,
        "source_hashes": {
            "schema_sha256": _strip_sha256_prefix(schema_sha256),
            "spec_sha256": _strip_sha256_prefix(spec_sha256),
            "skills_sha256": _strip_sha256_prefix(skills_sha256),
        },
        "row_counts": {str(k): int(v) for k, v in row_counts.items()},
        "artefacts": [
            {
                "kind": a.kind,
                "name": a.name,
                "path": a.path,
                "sha256": a.sha256,
                "bytes": a.bytes,
            }
            for a in artefacts
        ],
    }

    # Push every string through the redaction layer. The manifest never
    # carries secrets in the happy path, but a stray file name produced
    # by a misconfigured client could; redacting at the boundary keeps
    # the invariant in one place.
    payload = redact(payload)

    validator = Draft202012Validator(_load_schema())
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        joined = "; ".join(f"{list(e.path)}: {e.message}" for e in errors)
        raise ManifestSchemaError(f"manifest failed schema validation: {joined}")
    return payload


def write_manifest(manifest_dict: dict[str, Any], run_dir: Path) -> Path:
    """Atomically write ``manifest.json`` into ``run_dir``.

    The dict must already have passed schema validation (callers should
    use :func:`build_manifest`, which validates as its last step).
    Returns the resolved final path.
    """
    target = run_dir / _MANIFEST_FILENAME
    tmp = target.with_suffix(".json.tmp")
    blob = json.dumps(manifest_dict, indent=2, sort_keys=True)
    fh = tmp.open("w", encoding="utf-8")
    try:
        fh.write(blob)
        fh.flush()
        os.fsync(fh.fileno())
    finally:
        fh.close()
    os.replace(tmp, target)
    return target
