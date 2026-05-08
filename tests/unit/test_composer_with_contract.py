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
                        "created_at": {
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


def _extract_contract_hints_block(rendered: str, table: str) -> list[str]:
    """Return the raw physical lines of the Contract hints table for ``table``.

    The table is identified by the ``### <table>`` heading and the
    immediately-following ``**Contract hints**`` marker. We slice from the
    header row of the table through the line before the next blank line
    or section break — so the caller can count physical lines and assert
    one row per column.
    """
    lines = rendered.splitlines()
    in_table = False
    seen_hints = False
    block: list[str] = []
    for line in lines:
        if line.startswith(f"### {table}"):
            in_table = True
            continue
        if not in_table:
            continue
        if line.startswith("### "):
            break
        if line.startswith("**Contract hints**"):
            seen_hints = True
            continue
        if not seen_hints:
            continue
        if line.startswith("| Column |") or line.startswith("|--------"):
            block.append(line)
            continue
        if line.startswith("| `"):
            block.append(line)
            continue
        if block and not line.strip():
            break
    return block


def test_contract_hints_table_renders_one_row_per_column(schema_toy: Path) -> None:
    """Regression for v5 review F1: every per-column hint row must land on its
    own physical line. Before the fix, the Jinja `{%- ... -%}` chain in the
    hints loop consumed both the divider's trailing newline and each row's
    trailing newline, so 3 columns × 3 rows would render as one wall-of-pipe
    line and the LLM would not see a renderable table."""
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)

    # ``authors`` declares 3 column specs in the toy contract: id, name,
    # joined_on. After header + divider, we expect 3 data rows on their own
    # lines — five physical lines total.
    block = _extract_contract_hints_block(text, "authors")
    assert block, "Contract hints block for tblFoo not found in render"
    assert block[0].startswith("| Column |"), block[0]
    assert block[1].startswith("|--------"), block[1]
    data_rows = block[2:]
    assert len(data_rows) == 3, (
        f"Expected one row per declared column (3 for `authors`); "
        f"got {len(data_rows)} physical line(s). This is the v5 F1 newline "
        f"regression — every row collapsed onto one line.\nBlock: {block!r}"
    )
    for row in data_rows:
        # Each row must look like a single Markdown table row, not a
        # concatenation. We check there is no embedded `||` (which would
        # mean two rows fused at the boundary).
        assert "||" not in row, f"Row contains embedded `||` — rows are fused: {row!r}"

    # ``posts`` declares 4 column specs: id, author_id, title, status.
    posts_block = _extract_contract_hints_block(text, "posts")
    posts_rows = posts_block[2:]
    assert len(posts_rows) == 4, (
        f"Expected 4 rows for `posts`; got {len(posts_rows)}. "
        f"Block: {posts_block!r}"
    )


def test_contract_hints_columns_carry_distribution_null_rate_pii(
    schema_toy: Path,
) -> None:
    """v5 review F3: prove the renderer surfaces distribution / null_rate / PII
    columns when the contract declares them. Before this test the only fields
    exercised end-to-end were generator + do_not_invent — the others were
    template branches with no pinning coverage."""
    raw_sql = schema_toy.read_text(encoding="utf-8")
    parsed = parse_schema(raw_sql)
    contract = _toy_contract(raw_sql)
    text, _meta = compose(parsed, raw_sql, contract=contract)

    block = _extract_contract_hints_block(text, "authors")
    plain_block = [_unescape(line) for line in block]
    # Columns: | Column | Generator | Distribution | Null rate | PII | Other |
    name_row = next(r for r in plain_block if "`name`" in r)
    joined_row = next(r for r in plain_block if "`created_at`" in r)

    # name: pii synthetic, null_rate 0.05, no distribution, no other.
    name_cells = [c.strip() for c in name_row.split("|")]
    # split on '|' yields ['', ' `name` ', ' `core.full_name` ', ' — ',
    #                     ' 0.05 ', ' is_pii=true, policy=`synthetic` ',
    #                     ' — ', '']
    assert "core.full_name" in name_cells[2]
    assert name_cells[3] == "—", (
        f"Distribution column should be em-dash (no distribution declared "
        f"on authors.name); got {name_cells[3]!r} in row {name_row!r}"
    )
    assert name_cells[4] == "0.05", (
        f"Null rate cell should be 0.05; got {name_cells[4]!r} " f"in row {name_row!r}"
    )
    assert "is_pii=true" in name_cells[5]
    assert "synthetic" in name_cells[5]

    # joined_on: distribution.kind=uniform, no null_rate, no pii.
    joined_cells = [c.strip() for c in joined_row.split("|")]
    assert joined_cells[3] == "uniform", (
        f"Distribution column should carry the kind; got {joined_cells[3]!r} "
        f"in row {joined_row!r}"
    )
    assert (
        joined_cells[4] == "—"
    ), f"Null rate column should be em-dash; got {joined_cells[4]!r}"
    assert (
        joined_cells[5] == "—"
    ), f"PII column should be em-dash; got {joined_cells[5]!r}"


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
