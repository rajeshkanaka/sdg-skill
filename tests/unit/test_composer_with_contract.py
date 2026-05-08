"""Composer must fold the authored contract into the rendered ``skills.md``.

The investigation in ``docs/plans/INVESTIGATION-spec-runtime-disconnect.md``
documented that the runtime composer ignored every rich grammar field
from the authored contract — per-column generators, distributions,
null_rates, PII tags, do_not_invent FK markers, and the LLM directives
block. These tests pin the wiring: the rendered skill artefact must
carry hints derived from the contract, otherwise the LLM emits
schema-aware (but contract-unaware) data.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

from sdg_skill.composer.compose import compose, compose_from_file
from sdg_skill.parser.schema_parser import parse_schema


def _sha_lf(text: str) -> str:
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def _toy_contract(raw_sql: str) -> dict:
    return {
        "apiVersion": "sdg-skill.io/v1",
        "kind": "DatasetContract",
        "metadata": {
            "name": "toy-contract",
            "description": "Toy contract used to pin composer wiring.",
            "owner": "tests",
        },
        "spec": {
            "schema_reference": {
                "path": "./schema.sql",
                "sha256": _sha_lf(raw_sql),
                "ddl_flavor": "postgresql",
            },
            "llm": {
                "preferred_model": "gemini-3-flash-preview",
                "refusal_handling": {
                    "on_refusal": "retry_with_safer_prompt",
                    "max_retries": 1,
                },
                "prompt_hints": {
                    "realism_target": "high",
                    "domain_voice": "indian-english-tech-startup",
                    "avoid_phrases": ["foo bar", "lorem ipsum"],
                },
                "content_safety": {
                    "block_categories": ["violence", "self_harm"],
                    "pii_invention_policy": "allow_for_obvious_synthetic_only",
                },
            },
            "tables": {
                "authors": {
                    "rows": 7,
                    "columns": {
                        "id": {"generator": "core.uuid_v4"},
                        "name": {
                            "generator": "core.full_name",
                            "pii": {"is_pii": True, "policy": "synthetic"},
                            "null_rate": 0.05,
                        },
                        "joined_on": {
                            "generator": "core.timestamp_recent",
                            "distribution": {
                                "kind": "uniform",
                            },
                        },
                    },
                },
                "posts": {
                    "rows": 11,
                    "columns": {
                        "id": {"generator": "core.uuid_v4"},
                        "author_id": {
                            "generator": "core.fk_reference",
                            "do_not_invent": True,
                            "references": "authors.id",
                        },
                        "title": {"generator": "core.lorem_short"},
                        "status": {"generator": "core.enum_from_check"},
                    },
                },
            },
            "banned": [
                "real authors from public datasets",
                "any name that resolves on a search engine",
            ],
        },
    }


def _unescape(text: str) -> str:
    """Strip ``safe_md`` markdown escapes for substring assertions.

    The composer pipes contract-derived strings through ``safe_md``,
    which prefixes a backslash before underscores, dots, etc. That is
    correct defence-in-depth but makes literal-substring tests
    brittle. Tests assert against the unescaped form.
    """
    return text.replace("\\_", "_").replace("\\.", ".").replace("\\-", "-")


def test_compose_renders_per_column_generator_hints(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(
        parsed,
        raw_sql,
        contract=contract,
        contract_sha256="deadbeef" * 8,
    )
    # The per-column generator names from the authored contract must
    # appear verbatim in the rendered §3 — that is what makes the LLM
    # contract-aware rather than just schema-aware.
    plain = _unescape(text)
    assert "core.uuid_v4" in plain
    assert "core.full_name" in plain
    assert "core.fk_reference" in plain


def test_compose_marks_do_not_invent_fk_columns(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)
    plain = _unescape(text)
    # The author asked the LLM to reuse FK values from the parent pool
    # rather than synthesise — surface that as a do_not_invent hint.
    assert "do_not_invent" in plain
    assert "authors.id" in plain


def test_compose_renders_pii_policy_and_null_rate(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)
    plain = _unescape(text)
    assert re.search(r"pii.*synthetic", plain, flags=re.IGNORECASE)
    assert "0.05" in plain  # the null_rate target on authors.name


def test_compose_renders_llm_directives_block(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)
    plain = _unescape(text)
    # The LLM directives block lands near the top so the model picks it
    # up before §3 — preferred model name, refusal handling, voice.
    assert "gemini-3-flash-preview" in plain
    assert "retry_with_safer_prompt" in plain
    assert "indian-english-tech-startup" in plain
    # The avoid_phrases list is surfaced verbatim.
    assert "lorem ipsum" in plain.lower()


def test_compose_uses_contract_row_counts_when_supplied(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)
    # The contract pins authors:7 and posts:11 — the rendered skill must
    # use those rather than the composer's default heuristic.
    assert re.search(r"authors\b.*\(rows: 7\)", text)
    assert re.search(r"posts\b.*\(rows: 11\)", text)


def test_compose_meta_carries_contract_sha256(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    fake_sha = "a" * 64
    _text, meta = compose(parsed, raw_sql, contract=contract, contract_sha256=fake_sha)
    # spec_hash keeps its existing semantics (sha of the rendered skill).
    # contract_sha256 is the new key — sha of the AUTHORED contract.
    assert meta["contract_sha256"] == fake_sha
    assert meta["spec_hash"].startswith("sha256:")
    assert meta["spec_hash"] != fake_sha


def test_compose_renders_banned_list(schema_toy: Path) -> None:
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)
    # The author's hard "do not invent" English bullets surface verbatim.
    assert "real authors from public datasets" in text


def test_compose_without_contract_is_unchanged(schema_toy: Path) -> None:
    """Backwards-compat: with no contract the composer behaves exactly
    as before (the placeholder/schema-only path stays intact)."""
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    text, meta = compose(parsed, raw_sql)
    # No directives section, no per-column generator hints injected.
    assert "Contract directives" not in text
    assert "core.uuid_v4" not in text
    assert "do_not_invent" not in text
    # Meta has a contract_sha256 key set to None (or absent), but never
    # a fake string — and spec_hash stays the rendered-skill hash.
    assert meta.get("contract_sha256") in (None, "")


def test_compose_from_file_with_contract_smoke(schema_toy: Path) -> None:
    """compose_from_file must accept a contract pass-through kwarg."""
    raw_sql = schema_toy.read_text(encoding="utf-8")
    contract = _toy_contract(raw_sql)
    text, meta = compose_from_file(
        schema_toy, contract=contract, contract_sha256="b" * 64
    )
    assert "core.uuid_v4" in _unescape(text)
    assert meta["contract_sha256"] == "b" * 64
    # Round-trip the rendered frontmatter to confirm we did not break it.
    fm = yaml.safe_load(re.match(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL).group(1))
    # _slugify turns the schema filename stem into kebab-case.
    assert fm["name"] == "toy-2tables"
