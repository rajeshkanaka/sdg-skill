"""Per-run ``provenance.json`` writer.

Provenance answers *how the run was produced*: package version, prompt
template revision, source hashes, code (git commit / interpreter /
platform), the LLM identity and sampling parameters, token usage, USD
cost (approximate), per-stage timings, and a gate-results summary.

Shape is fixed by ``specs/schemas/provenance.schema.json``. The dict is
round-trip validated against that schema before any byte is written;
failures raise :class:`ProvenanceSchemaError` and abort the write so
partial files cannot land on disk.

USD cost is kept in :class:`decimal.Decimal` end-to-end. The only
conversion to a string happens at the JSON boundary; ``float`` is never
allowed to touch a cost field.

Every string crossing the boundary passes through
:func:`sdg_skill.io.redact.redact_str` (or, for nested mappings, through
:func:`sdg_skill.io.redact.redact`).
"""

from __future__ import annotations

import json
import os
import platform as _platform
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from sdg_skill.io.redact import redact, redact_str

__all__ = [
    "ProvenanceInputs",
    "ProvenanceSchemaError",
    "build_provenance",
    "current_git_commit",
    "current_python_version",
    "current_platform",
    "write_provenance",
]


_PROVENANCE_FILENAME = "provenance.json"
_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "schemas" / "provenance.schema.json"
)


class ProvenanceSchemaError(ValueError):
    """The assembled provenance dict failed schema validation."""


@dataclass(frozen=True)
class ProvenanceInputs:
    """Flat snapshot of every value the provenance writer needs.

    The dataclass is intentionally flat so callers do not have to know
    about the schema's ``code`` / ``llm`` nesting. :func:`build_provenance`
    reshapes the flat inputs into the nested layout the schema requires.

    ``llm`` is either ``None`` (no LLM call ran — e.g. a dry compose) or a
    fully populated dict matching ``provenance.schema.json``'s
    ``$defs.llm`` non-null branch.
    """

    run_id: str
    started_at_utc: str
    finished_at_utc: str
    package_version: str
    prompt_template_version: str
    schema_sha256: str
    spec_sha256: str
    skills_sha256: str
    git_commit: str
    python_version: str
    platform: str
    llm: dict[str, Any] | None
    timings_ms: Mapping[str, float]
    gate_results_summary: Mapping[str, int]


# ---------------------------------------------------------------------------
# Environment probes (best-effort, never raise)
# ---------------------------------------------------------------------------


def current_git_commit(repo_dir: Path) -> str:
    """Return the short git commit at ``repo_dir`` or ``""`` on failure.

    ``repo_dir`` is the directory inside which to invoke git, *not* the
    repo root: the helper accepts any subdirectory and lets git walk up.
    The function never raises — a missing toolchain, a non-repo directory,
    a permissions failure, or a sandboxed call all collapse to ``""``.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_dir),
            capture_output=True,
            check=True,
            text=True,
            timeout=2.0,
        )
    except (
        subprocess.CalledProcessError,
        FileNotFoundError,
        OSError,
        subprocess.TimeoutExpired,
    ):
        return ""
    return result.stdout.strip()


def current_python_version() -> str:
    """Return the running interpreter version as ``"X.Y.Z"``."""
    info = sys.version_info
    return f"{info.major}.{info.minor}.{info.micro}"


def current_platform() -> str:
    """Return :func:`platform.platform`'s description string."""
    return _platform.platform()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _strip_sha256_prefix(value: str) -> str:
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def _load_schema() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema


def _normalise_llm(llm: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ensure ``usd_cost`` is a string and every leaf string is redacted."""
    if llm is None:
        return None
    out: dict[str, Any] = dict(llm)
    cost = out.get("usd_cost")
    if isinstance(cost, Decimal):
        # Format with no exponent so callers never see scientific notation
        # at the JSON boundary. The schema accepts any string.
        out["usd_cost"] = format(cost, "f")
    elif isinstance(cost, float):
        # Floats violate the design rule. Reject loudly so the caller fixes
        # the call site rather than silently smuggling binary-float drift
        # into the artefact.
        raise ProvenanceSchemaError(
            "usd_cost must be Decimal or str; got float (use sdg_skill.generator.pricing.usd_cost)"
        )
    # redact_str on every leaf string.
    redacted: dict[str, Any] = redact(out)
    return redacted


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_provenance(inputs: ProvenanceInputs) -> dict[str, Any]:
    """Assemble the provenance dict from a :class:`ProvenanceInputs` snapshot.

    Reshapes the flat inputs into the nested ``code`` / ``llm`` layout
    the schema requires, runs every string through the redaction layer,
    then validates the dict before returning. The function does not
    mutate ``inputs``.

    Raises:
        ProvenanceSchemaError: The dict failed schema validation. The
            error message includes the schema path and reason.
    """
    payload: dict[str, Any] = {
        "run_id": redact_str(inputs.run_id),
        "started_at_utc": redact_str(inputs.started_at_utc),
        "finished_at_utc": redact_str(inputs.finished_at_utc),
        "package_version": redact_str(inputs.package_version),
        "prompt_template_version": redact_str(inputs.prompt_template_version),
        "schema_sha256": _strip_sha256_prefix(redact_str(inputs.schema_sha256)),
        "spec_sha256": _strip_sha256_prefix(redact_str(inputs.spec_sha256)),
        "skills_sha256": _strip_sha256_prefix(redact_str(inputs.skills_sha256)),
        "code": {
            "git_commit": redact_str(inputs.git_commit),
            "python_version": redact_str(inputs.python_version),
            "platform": redact_str(inputs.platform),
        },
        "llm": _normalise_llm(inputs.llm),
        "timings_ms": {str(k): float(v) for k, v in inputs.timings_ms.items()},
        "gate_results_summary": {
            "pass": int(inputs.gate_results_summary.get("pass", 0)),
            "fail": int(inputs.gate_results_summary.get("fail", 0)),
            "skip": int(inputs.gate_results_summary.get("skip", 0)),
            "total": int(inputs.gate_results_summary.get("total", 0)),
        },
    }

    validator = Draft202012Validator(_load_schema())
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        joined = "; ".join(f"{list(e.path)}: {e.message}" for e in errors)
        raise ProvenanceSchemaError(f"provenance failed schema validation: {joined}")
    return payload


def write_provenance(provenance_dict: dict[str, Any], run_dir: Path) -> Path:
    """Atomically write ``provenance.json`` into ``run_dir``.

    Callers should obtain ``provenance_dict`` from :func:`build_provenance`,
    which performs schema validation. Returns the resolved final path.
    """
    target = run_dir / _PROVENANCE_FILENAME
    tmp = target.with_suffix(".json.tmp")
    blob = json.dumps(provenance_dict, indent=2, sort_keys=True)
    fh = tmp.open("w", encoding="utf-8")
    try:
        fh.write(blob)
        fh.flush()
        os.fsync(fh.fileno())
    finally:
        fh.close()
    os.replace(tmp, target)
    return target
