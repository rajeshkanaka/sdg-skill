from __future__ import annotations

from sdg_skill.composer.compose import compose_from_file
from sdg_skill.validator.g09_well_formed import check, check_file


def test_real_compose_output_passes(schema_toy, tmp_path):
    text, _ = compose_from_file(schema_toy)
    out = tmp_path / "specs.md"
    out.write_text(text, encoding="utf-8")
    result = check_file(out)
    assert result.passed, result.detail
    assert result.id == "G09"
    assert result.name == "skill_well_formed"
    assert result.category == "structure"
    assert result.metrics["headings_found"] == result.metrics["headings_required"]


def test_missing_frontmatter_fails():
    bad = "# Skill: foo\n\n## §0. Role\n"
    result = check(bad)
    assert not result.passed
    assert "frontmatter" in result.detail.lower()


def test_missing_heading_fails(schema_toy):
    text, _ = compose_from_file(schema_toy)
    mangled = text.replace("## §4. Quality bar", "## QQQ")
    result = check(mangled)
    assert not result.passed
    assert "§4" in result.detail


def test_jinja_leftover_fails():
    bad = (
        "---\n"
        "name: x\n"
        "description: x\n"
        "version: 1\n"
        "schema_hash: sha256:" + "a" * 64 + "\n"
        "prompt_template_version: 1\n"
        "allowed_providers: [vertex]\n"
        "default_provider: vertex\n"
        "emitted_at_utc: 2026-04-28T12:00:00+00:00\n"
        "emitted_by: sdg-skill@0.1.0\n"
        "---\n\n"
        "## §0. Role\n## §1. Output format\n## §2. Volume\n"
        "## §3. Tables\n## §4. Quality bar\n## §5. Negative constraints\n"
        "## §6. Pre-emit ritual\n\n"
        "Whoops {{ unrendered }}\n"
    )
    result = check(bad)
    assert not result.passed
    assert "Jinja" in result.detail


def test_bad_schema_hash_format_fails():
    bad = (
        "---\n"
        "name: x\n"
        "description: x\n"
        "version: 1\n"
        "schema_hash: nopenotahash\n"
        "prompt_template_version: 1\n"
        "allowed_providers: [vertex]\n"
        "default_provider: vertex\n"
        "emitted_at_utc: 2026-04-28T12:00:00+00:00\n"
        "emitted_by: sdg-skill@0.1.0\n"
        "---\n\n"
        "## §0. Role\n## §1. Output format\n## §2. Volume\n"
        "## §3. Tables\n## §4. Quality bar\n## §5. Negative constraints\n"
        "## §6. Pre-emit ritual\n"
    )
    result = check(bad)
    assert not result.passed
    assert "schema_hash" in result.detail
