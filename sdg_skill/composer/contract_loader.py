"""Load and validate the authored ``specs.md`` DatasetContract at runtime.

The investigation in ``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``
documents the original disconnect: the runtime composer never read the
authored contract that the project team produced via the authoring tool.
This module is the runtime entry point that closes that gap.

Responsibilities
----------------
1. Read the YAML at ``path``.
2. Validate against ``schemas/contract-v1.schema.json`` (closed grammar,
   ``additionalProperties: false`` everywhere).
3. When the contract pins ``spec.schema_reference.sha256``, verify it
   against the LF-normalised SHA of the supplied DDL bytes. A mismatch
   is fatal — the contract is stale and the run would generate against
   a divergent schema.
4. The legacy ``spec.schema_ref: ./schema.sql`` (string) form has no SHA
   to verify. The shipped example uses it; the loader accepts it and
   returns ``schema_pin_verified=False`` so callers can decide whether
   to warn.
5. Return both the parsed dict and the hex SHA-256 of the authored YAML
   bytes — the latter feeds ``provenance.spec_sha256`` so the skill
   identity tuple finally captures what the team authored.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import (  # type: ignore[import-untyped]
    Draft202012Validator,
    ValidationError,
)

__all__ = [
    "ContractLoadError",
    "ContractShaMismatchError",
    "LoadedContract",
    "load_contract",
]

_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "schemas" / "contract-v1.schema.json"
)


class ContractLoadError(Exception):
    """The supplied YAML is not a valid DatasetContract.

    Covers YAML parse errors, missing required keys, unknown keys, and
    type mismatches surfaced by the JSON Schema validator.
    """


class ContractShaMismatchError(ContractLoadError):
    """``spec.schema_reference.sha256`` disagrees with the supplied DDL.

    Either the DDL has changed since the contract was authored, or the
    pin is wrong. Either way, generating against the divergent schema
    is unsafe — fail loud.
    """


@dataclass(frozen=True)
class LoadedContract:
    """Result of a successful load.

    Attributes
    ----------
    contract:
        The parsed YAML mapping. Schema-validated.
    contract_sha256:
        Bare hex SHA-256 of the authored YAML bytes (UTF-8 encoded after
        a single read). Feeds provenance.spec_sha256.
    path:
        The path the contract was read from. Useful for error messages.
    schema_pin_verified:
        True when ``spec.schema_reference.sha256`` was present AND
        matched the supplied DDL. False when the legacy ``schema_ref``
        was used (no pin to verify).
    """

    contract: dict[str, Any]
    contract_sha256: str
    path: Path
    schema_pin_verified: bool


def _load_schema() -> dict[str, Any]:
    data: Any = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ContractLoadError(f"contract schema {_SCHEMA_PATH} is not a JSON object")
    return data


def _format_validation_error(err: ValidationError) -> str:
    parts = [str(p) for p in err.absolute_path] or ["<root>"]
    pointer = "/" + "/".join(parts)
    return f"{pointer}: {err.message}"


def _lf_normalised_sha256(text: str) -> str:
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def _verify_schema_pin(contract: dict[str, Any], raw_sql: str, *, path: Path) -> bool:
    """Return True when a SHA pin was present AND matched.

    Returns False only for the legacy ``spec.schema_ref`` (string) form
    that has no SHA to compare. Raises ``ContractShaMismatchError`` when
    a pin is present and disagrees.
    """
    spec = contract.get("spec") or {}
    ref = spec.get("schema_reference")
    if not isinstance(ref, dict):
        return False  # legacy spec.schema_ref string; no pin to verify
    pinned = str(ref.get("sha256") or "").lower()
    if not pinned:
        return False
    actual = _lf_normalised_sha256(raw_sql)
    if pinned != actual:
        raise ContractShaMismatchError(
            f"{path}: spec.schema_reference.sha256 disagrees with the "
            f"supplied DDL. Pinned {pinned[:12]}…, actual {actual[:12]}…. "
            "Either the DDL has changed since the contract was authored "
            "(re-author or refresh the pin via `sha256sum schema.sql`), "
            "or the pin was copied from a different schema."
        )
    return True


def _check_schema_ref_conflict(contract: dict[str, Any], *, path: Path) -> None:
    """Both legacy and rich pin present → ambiguous; fail loud."""
    spec = contract.get("spec") or {}
    if "schema_ref" in spec and "schema_reference" in spec:
        raise ContractLoadError(
            f"{path}: spec carries both `schema_ref` (legacy) and "
            "`schema_reference` (current). Pick one — the rich form is "
            "preferred for new files; the legacy form is kept only for "
            "backward compatibility."
        )


def load_contract(path: Path, *, raw_sql: str) -> LoadedContract:
    """Load and validate the authored contract at ``path``.

    Parameters
    ----------
    path:
        Path to the authored ``specs.md`` YAML file.
    raw_sql:
        The DDL bytes (as a string). Used to verify the contract's
        pinned ``spec.schema_reference.sha256`` when present.

    Raises
    ------
    ContractLoadError:
        YAML parse error, schema-validation failure, or unknown-key
        rejection.
    ContractShaMismatchError:
        ``spec.schema_reference.sha256`` is present and disagrees with
        ``raw_sql``.
    """
    if not path.is_file():
        raise ContractLoadError(f"contract path does not exist: {path}")

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContractLoadError(f"could not read {path}: {exc}") from exc

    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ContractLoadError(f"{path}: YAML parse error: {exc}") from exc

    if loaded is None:
        raise ContractLoadError(f"{path}: empty document")
    if not isinstance(loaded, dict):
        raise ContractLoadError(
            f"{path}: top-level YAML must be a mapping, got " f"{type(loaded).__name__}"
        )

    _check_schema_ref_conflict(loaded, path=path)

    schema = _load_schema()
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(loaded), key=lambda e: list(e.absolute_path))
    if errors:
        rendered = "; ".join(_format_validation_error(e) for e in errors[:6])
        suffix = "" if len(errors) <= 6 else f" (… and {len(errors) - 6} more)"
        raise ContractLoadError(f"{path}: schema validation failed: {rendered}{suffix}")

    pin_verified = _verify_schema_pin(loaded, raw_sql, path=path)

    contract_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return LoadedContract(
        contract=loaded,
        contract_sha256=contract_sha,
        path=path,
        schema_pin_verified=pin_verified,
    )
