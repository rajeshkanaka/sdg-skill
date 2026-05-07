"""Internal helper: run compose -> generate -> validate against an injected client.

The CLI ``demo`` verb in :mod:`sdg_skill.cli` performs the same chain but
raises ``typer.Exit`` on every error path, which makes it impractical to
call from a programmatic loop. This module is a thin re-implementation
that returns plain values and propagates real exceptions, so the eval
runner can drive a fleet of schemas without spawning subprocesses.

The helper is package-private (leading underscore) and used only by
:mod:`sdg_skill.eval.runner`. It does not import anything from
``tests/``; tests inject a client via the runner's ``client_factory``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml as _yaml

from sdg_skill import __version__
from sdg_skill.composer.compose import compose_from_file
from sdg_skill.generator.llm_clients import LLMClient
from sdg_skill.generator.loop import GenerationResult
from sdg_skill.generator.loop import generate as run_generate
from sdg_skill.generator.pricing import UnknownPricingError, usd_cost
from sdg_skill.io.manifest import build_manifest, write_manifest
from sdg_skill.io.provenance import (
    ProvenanceInputs,
    build_provenance,
    current_git_commit,
    current_platform,
    current_python_version,
    write_provenance,
)
from sdg_skill.io.validation_report import (
    build_validation_report,
    write_validation_report,
)
from sdg_skill.parser.schema_parser import parse_schema as _parse_schema
from sdg_skill.parser.serialize import dump as dump_parsed_schema
from sdg_skill.validator.runner import ValidationReport
from sdg_skill.validator.runner import validate_run as _validate_run

__all__ = ["PipelineOutcome", "run_pipeline"]


@dataclass(frozen=True)
class PipelineOutcome:
    """The bundle returned by :func:`run_pipeline`.

    Carries the per-emission generation result (including ``latency_ms``
    per table), the validation report dict (already schema-validated),
    and the assembled ``llm`` provenance block. The eval runner's metric
    code reads from these three.
    """

    run_id: str
    run_dir: Path
    started_at_utc: str
    finished_at_utc: str
    generation: GenerationResult
    validation_report_dict: dict[str, Any]
    validation_report: ValidationReport
    llm_block: dict[str, object] | None
    rows_emitted: dict[str, int]


def run_pipeline(
    *,
    schema_path: Path,
    client: LLMClient,
    run_dir: Path,
    run_id: str,
    rows_per_table: int | None = None,
) -> PipelineOutcome:
    """Run compose -> generate -> validate in ``run_dir`` against ``client``.

    The directory layout produced is the same one ``sdg-skill demo``
    produces:

    * ``run_dir/skills.md``
    * ``run_dir/parsed_schema.json``
    * ``run_dir/specs.md``           (synthesised minimal contract)
    * ``run_dir/data/<table>.csv``
    * ``run_dir/manifest.json``
    * ``run_dir/provenance.json``
    * ``run_dir/validation_report.json``

    Args:
        schema_path: ``examples/schemas/<name>.sql`` to compose against.
        client: An :class:`LLMClient` implementation. Production code
            passes a Vertex client; offline tests pass a replay-style
            client via the runner's ``client_factory`` arg.
        run_dir: Directory to write artefacts into. Created if missing.
        run_id: A canonical run-id (``YYYYMMDD-HHMMSSZ-<8 hex>``). The
            caller is responsible for minting it so the runner and the
            artefact files share the same value.
        rows_per_table: Optional override for the per-table row volume.

    Returns:
        :class:`PipelineOutcome` with everything the eval-metric code
        needs.
    """
    started_at_utc = _utc_now_z()
    run_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Step 1 - compose.
    # ------------------------------------------------------------------
    raw_sql = schema_path.read_text(encoding="utf-8")
    parsed = _parse_schema(raw_sql)

    row_counts: dict[str, int] | None
    if rows_per_table is not None:
        row_counts = {t.name: rows_per_table for t in parsed.tables}
    else:
        row_counts = None

    skills_text, compose_meta = compose_from_file(
        schema_path,
        row_counts=row_counts,
        now=datetime.now(UTC),
    )

    skills_path = run_dir / "skills.md"
    skills_path.write_text(skills_text, encoding="utf-8")

    parsed_schema_path = run_dir / "parsed_schema.json"
    dump_parsed_schema(parsed, parsed_schema_path)

    compose_meta_path = run_dir / "compose_meta.json"
    compose_meta_path.write_text(
        json.dumps(compose_meta, indent=2, sort_keys=True), encoding="utf-8"
    )

    # The validator orchestrator wants a contract dict. Synthesise the
    # minimum shape: per-table row target plus an empty relationships
    # block plus an empty null_policy. Hand-authored contracts replace
    # this file in real demos.
    contract_dict = _synthesise_contract_from_parsed(
        parsed, rows_per_table or _default_rows_per_table(skills_text)
    )
    specs_path = run_dir / "specs.md"
    specs_path.write_text(
        _yaml.safe_dump(contract_dict, sort_keys=False), encoding="utf-8"
    )

    # ------------------------------------------------------------------
    # Step 2 - generate.
    # ------------------------------------------------------------------
    out_dir = run_dir / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    result = run_generate(
        skills_md=skills_text,
        parsed=parsed,
        client=client,
        rows_per_table=rows_per_table,
    )

    rows_emitted: dict[str, int] = {}
    for emission in result.emissions:
        csv_path = out_dir / f"{emission.table}.csv"
        body = _csv_body_from_fence(emission.raw_fence)
        csv_path.write_text(body, encoding="utf-8")
        rows_emitted[emission.table] = len(emission.rows)

    finished_at_utc = _utc_now_z()
    schema_sha256 = _sha256_lf_normalised(schema_path)
    skills_sha256 = hashlib.sha256(skills_text.encode("utf-8")).hexdigest()
    spec_sha256 = hashlib.sha256(
        specs_path.read_text(encoding="utf-8").encode("utf-8")
    ).hexdigest()

    llm_block = _build_llm_block(result)

    inputs = ProvenanceInputs(
        run_id=run_id,
        started_at_utc=started_at_utc,
        finished_at_utc=finished_at_utc,
        package_version=__version__,
        prompt_template_version=_read_prompt_template_version(skills_text),
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        git_commit=current_git_commit(run_dir),
        python_version=current_python_version(),
        platform=current_platform(),
        llm=llm_block,
        timings_ms={
            "compose": 0.0,
            "generate": float(sum(e.latency_ms for e in result.emissions)),
            "validate": 0.0,
            "total": float(sum(e.latency_ms for e in result.emissions)),
        },
        gate_results_summary={"pass": 0, "fail": 0, "skip": 0, "total": 0},
    )

    provenance_dict = build_provenance(inputs)
    write_provenance(provenance_dict, run_dir)

    manifest_dict = build_manifest(
        run_id=run_id,
        run_dir=run_dir,
        schema_sha256=schema_sha256,
        spec_sha256=spec_sha256,
        skills_sha256=skills_sha256,
        row_counts=rows_emitted,
    )
    write_manifest(manifest_dict, run_dir)

    # ------------------------------------------------------------------
    # Step 3 - validate.
    # ------------------------------------------------------------------
    report = _validate_run(
        run_dir=run_dir,
        parsed=parsed,
        contract=contract_dict,
        skills_md=skills_text,
        run_id=run_id,
    )
    payload = build_validation_report(report)
    write_validation_report(payload, run_dir)

    return PipelineOutcome(
        run_id=run_id,
        run_dir=run_dir,
        started_at_utc=started_at_utc,
        finished_at_utc=finished_at_utc,
        generation=result,
        validation_report_dict=payload,
        validation_report=report,
        llm_block=llm_block,
        rows_emitted=rows_emitted,
    )


# ---------------------------------------------------------------------------
# Internal helpers (mirrored from sdg_skill.cli without the typer wrapping).
# ---------------------------------------------------------------------------


def _utc_now_z() -> str:
    """ISO-8601 UTC timestamp ending in ``Z`` (seconds precision)."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _csv_body_from_fence(raw_fence: str) -> str:
    """Strip the `````csv ... ````` envelope, leaving the body."""
    lines = raw_fence.splitlines()
    if len(lines) < 2:
        return raw_fence
    body = "\n".join(lines[1:-1])
    if not body.endswith("\n"):
        body += "\n"
    return body


def _sha256_lf_normalised(path: Path) -> str:
    """Return bare-hex sha256 of ``path`` with CRLF/CR collapsed to LF."""
    raw = path.read_bytes()
    normalised = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(normalised).hexdigest()


def _read_prompt_template_version(skills_md: str) -> str:
    """Pull ``prompt_template_version`` out of skills.md frontmatter.

    Best-effort: returns ``"v1"`` when the field is absent or unparsable.
    """
    if not skills_md.startswith("---"):
        return "v1"
    end = skills_md.find("\n---", 3)
    if end == -1:
        return "v1"
    block = skills_md[3:end]
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        if key.strip() == "prompt_template_version":
            cleaned = value.strip().strip('"').strip("'")
            if cleaned:
                return cleaned
    return "v1"


def _build_llm_block(result: GenerationResult) -> dict[str, object] | None:
    """Aggregate per-emission usage into the schema's ``llm`` shape.

    Returns ``None`` when no emission ran or when the model has no
    pricing entry. The runner translates ``None`` into ``"0.000000"`` for
    its own ``usd_cost`` metric so the row still validates against the
    eval-report schema, which requires a non-empty string.
    """
    emissions = result.emissions
    if not emissions:
        return None
    first = emissions[0]
    total_in = sum(e.usage.input_tokens for e in emissions)
    total_out = sum(e.usage.output_tokens for e in emissions)
    total = sum(e.usage.total_tokens for e in emissions)
    aggregate_usage = first.usage.__class__(
        input_tokens=total_in,
        output_tokens=total_out,
        total_tokens=total,
    )

    try:
        cost = usd_cost(aggregate_usage, first.model)
    except UnknownPricingError:
        return None

    return {
        "provider": "vertex",
        "model": first.model,
        "model_version": first.model_version,
        "temperature": 0.0,
        "top_p": 0.95,
        "seed": None,
        "usage": {
            "input_tokens": total_in,
            "output_tokens": total_out,
            "total_tokens": total,
        },
        "usd_cost": format(cost, "f"),
        "usd_cost_approximate": True,
    }


def _synthesise_contract_from_parsed(parsed: Any, rows_target: int) -> dict[str, Any]:
    """Build a minimal DatasetContract dict from a parsed schema."""
    return {
        "name": "eval-run",
        "spec": {
            "tables": [{"name": t.name, "rows": rows_target} for t in parsed.tables],
        },
        "relationships": {},
        "null_policy": {"per_column": {}},
    }


def _default_rows_per_table(skills_md: str) -> int:
    """Read the per-table volume from skills.md §2, defaulting to 25."""
    import re

    match = re.search(r"\b(\d+)\s+rows?\s+per\s+table\b", skills_md, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return 25


# Keep the Mapping import even if unused below, so future helpers can
# annotate parameters with it without re-importing.
_ = Mapping
