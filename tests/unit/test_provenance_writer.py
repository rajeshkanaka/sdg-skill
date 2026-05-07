"""Unit tests for ``sdg_skill.io.provenance`` (E5).

The writer answers three questions, and one test class covers each:

1. *Does the dict round-trip through the schema?* —
   :class:`TestBuildProvenance`.
2. *Does the redaction layer scrub secrets?* —
   :class:`TestRedaction`.
3. *Does the writer abort on malformed input rather than persisting it?* —
   :class:`TestSchemaValidation`.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from sdg_skill.io.provenance import (
    ProvenanceInputs,
    ProvenanceSchemaError,
    build_provenance,
    write_provenance,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PROVENANCE_SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "provenance.schema.json"

VALID_RUN_ID = "20260507-143022Z-a1b2c3d4"


def _load_schema() -> dict[str, Any]:
    return json.loads(PROVENANCE_SCHEMA_PATH.read_text(encoding="utf-8"))


def _baseline_inputs(**overrides: Any) -> ProvenanceInputs:
    """Return a happy-path :class:`ProvenanceInputs` with overrides applied."""
    base = ProvenanceInputs(
        run_id=VALID_RUN_ID,
        started_at_utc="2026-05-07T14:30:22Z",
        finished_at_utc="2026-05-07T14:31:05Z",
        package_version="0.1.0",
        prompt_template_version="v1",
        schema_sha256="0" * 64,
        spec_sha256="1" * 64,
        skills_sha256="2" * 64,
        git_commit="abc1234",
        python_version="3.12.7",
        platform="Darwin-25.5.0-arm64",
        llm={
            "provider": "vertex",
            "model": "gemini-3-flash-preview",
            "model_version": "gemini-3-flash-preview-0428",
            "temperature": 0.0,
            "top_p": 0.95,
            "seed": None,
            "usage": {
                "input_tokens": 4321,
                "output_tokens": 1234,
                "total_tokens": 5555,
            },
            "usd_cost": Decimal("0.001234"),
            "usd_cost_approximate": True,
        },
        timings_ms={
            "compose": 412.0,
            "generate": 84210.0,
            "validate": 1820.0,
            "total": 86442.0,
        },
        gate_results_summary={"pass": 9, "fail": 0, "skip": 1, "total": 10},
    )
    return ProvenanceInputs(
        **{**base.__dict__, **overrides},
    )


class TestBuildProvenance:
    def test_round_trip_through_schema(self, tmp_path: Path) -> None:
        inputs = _baseline_inputs()
        payload = build_provenance(inputs)

        # Must validate against the canonical schema.
        jsonschema.validate(payload, _load_schema())

        # USD cost lands as a string (not a Decimal, not a float).
        assert isinstance(payload["llm"]["usd_cost"], str)
        # Decimal('0.001234') -> '0.001234' (six decimal places preserved).
        assert payload["llm"]["usd_cost"] == "0.001234"

        # Round-trip through write + read; nothing changes.
        write_path = write_provenance(payload, tmp_path)
        assert write_path.is_file()
        from_disk = json.loads(write_path.read_text(encoding="utf-8"))
        assert from_disk == payload

    def test_llm_none_is_accepted(self, tmp_path: Path) -> None:
        # Provenance with no LLM call (e.g. a pure-compose run that never
        # billed anything) is a valid happy path.
        inputs = _baseline_inputs(llm=None)
        payload = build_provenance(inputs)
        assert payload["llm"] is None
        jsonschema.validate(payload, _load_schema())

    def test_input_dict_is_not_mutated(self) -> None:
        inputs = _baseline_inputs()
        original_llm = dict(inputs.llm) if inputs.llm else None
        build_provenance(inputs)
        # Dataclass is frozen, but the inner dict is mutable; confirm no
        # writer side-effect leaks back to the caller's reference.
        assert (dict(inputs.llm) if inputs.llm else None) == original_llm

    def test_strips_sha256_prefix(self) -> None:
        inputs = _baseline_inputs(
            schema_sha256="sha256:" + ("0" * 64),
            spec_sha256="sha256:" + ("1" * 64),
            skills_sha256="sha256:" + ("2" * 64),
        )
        payload = build_provenance(inputs)
        assert payload["schema_sha256"] == "0" * 64
        assert payload["spec_sha256"] == "1" * 64
        assert payload["skills_sha256"] == "2" * 64


class TestRedaction:
    def test_strips_secret_token_from_model_field(self, tmp_path: Path) -> None:
        # Fake OpenAI-shaped key sneaking into the model name. The
        # redaction layer recognises the sk- prefix and replaces it.
        secret = "sk-AbCdEfGhIjKlMnOpQrSt12345678"
        inputs = _baseline_inputs(
            llm={
                "provider": "vertex",
                "model": f"shadowed-by-{secret}",
                "model_version": "x",
                "temperature": 0.0,
                "top_p": 0.95,
                "seed": None,
                "usage": {
                    "input_tokens": 1,
                    "output_tokens": 1,
                    "total_tokens": 2,
                },
                "usd_cost": Decimal("0.000001"),
                "usd_cost_approximate": True,
            },
        )
        payload = build_provenance(inputs)
        write_path = write_provenance(payload, tmp_path)
        on_disk = write_path.read_text(encoding="utf-8")
        assert secret not in on_disk
        assert "REDACTED" in on_disk


class TestSchemaValidation:
    def test_negative_token_count_is_rejected(self) -> None:
        inputs = _baseline_inputs(
            llm={
                "provider": "vertex",
                "model": "gemini-3-flash-preview",
                "model_version": "x",
                "temperature": 0.0,
                "top_p": 0.95,
                "seed": None,
                "usage": {
                    "input_tokens": -1,
                    "output_tokens": 1,
                    "total_tokens": 0,
                },
                "usd_cost": Decimal("0.000001"),
                "usd_cost_approximate": True,
            },
        )
        with pytest.raises(ProvenanceSchemaError):
            build_provenance(inputs)

    def test_float_usd_cost_is_rejected(self) -> None:
        # Floats are forbidden because binary-float drift hides pennies.
        inputs = _baseline_inputs(
            llm={
                "provider": "vertex",
                "model": "gemini-3-flash-preview",
                "model_version": "x",
                "temperature": 0.0,
                "top_p": 0.95,
                "seed": None,
                "usage": {
                    "input_tokens": 1,
                    "output_tokens": 1,
                    "total_tokens": 2,
                },
                "usd_cost": 0.001234,  # type: ignore[arg-type]
                "usd_cost_approximate": True,
            },
        )
        with pytest.raises(ProvenanceSchemaError):
            build_provenance(inputs)
