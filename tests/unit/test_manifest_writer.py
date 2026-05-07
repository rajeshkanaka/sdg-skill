"""Unit tests for ``sdg_skill.io.manifest`` (E5).

The writer answers three questions, and one test class covers each:

1. *Does it inventory the right files with the right hashes?* —
   :class:`TestBuildManifest`.
2. *Does it write atomically?* — :class:`TestAtomicWrite`.
3. *Does it refuse to persist a malformed manifest?* —
   :class:`TestSchemaValidation`.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from sdg_skill.io.manifest import (
    ManifestSchemaError,
    build_manifest,
    write_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_SCHEMA_PATH = REPO_ROOT / "specs" / "schemas" / "manifest.schema.json"

VALID_RUN_ID = "20260507-143022Z-a1b2c3d4"


def _populate_run_dir(run_dir: Path) -> dict[str, bytes]:
    """Stage a realistic run dir and return the byte content for sha checks."""
    (run_dir / "data").mkdir(parents=True, exist_ok=True)
    payloads = {
        "skills.md": b"# skill artifact\n",
        "data/authors.csv": b"id,name\n1,Alice\n2,Bob\n",
        "data/posts.csv": b"id,author_id,title\n1,1,first\n2,2,second\n",
    }
    for rel, content in payloads.items():
        target = run_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return payloads


def _load_schema() -> dict[str, Any]:
    return json.loads(MANIFEST_SCHEMA_PATH.read_text(encoding="utf-8"))


class TestBuildManifest:
    def test_inventories_every_classified_file(self, tmp_path: Path) -> None:
        payloads = _populate_run_dir(tmp_path)
        manifest = build_manifest(
            run_id=VALID_RUN_ID,
            run_dir=tmp_path,
            schema_sha256="0" * 64,
            spec_sha256="1" * 64,
            skills_sha256="2" * 64,
            row_counts={"authors": 2, "posts": 2},
        )

        names = {a["name"] for a in manifest["artefacts"]}
        assert names == {"skills.md", "authors.csv", "posts.csv"}

        for artefact in manifest["artefacts"]:
            content = payloads[artefact["path"]]
            expected_sha = hashlib.sha256(content).hexdigest()
            assert (
                artefact["sha256"] == expected_sha
            ), f"sha256 mismatch for {artefact['path']!r}"
            assert artefact["bytes"] == len(content)

    def test_accepts_legacy_sha256_prefix(self, tmp_path: Path) -> None:
        _populate_run_dir(tmp_path)
        manifest = build_manifest(
            run_id=VALID_RUN_ID,
            run_dir=tmp_path,
            schema_sha256="sha256:" + ("0" * 64),
            spec_sha256="1" * 64,
            skills_sha256="sha256:" + ("2" * 64),
            row_counts={},
        )
        assert manifest["source_hashes"]["schema_sha256"] == "0" * 64
        assert manifest["source_hashes"]["skills_sha256"] == "2" * 64

    def test_validates_against_schema(self, tmp_path: Path) -> None:
        _populate_run_dir(tmp_path)
        manifest = build_manifest(
            run_id=VALID_RUN_ID,
            run_dir=tmp_path,
            schema_sha256="0" * 64,
            spec_sha256="1" * 64,
            skills_sha256="2" * 64,
            row_counts={"authors": 2, "posts": 2},
        )
        jsonschema.validate(manifest, _load_schema())

    def test_excludes_manifest_self(self, tmp_path: Path) -> None:
        # A previous-run manifest sitting on disk must not show up in the
        # newly-built manifest's artefacts list (would create a circular
        # sha256 reference).
        _populate_run_dir(tmp_path)
        (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
        manifest = build_manifest(
            run_id=VALID_RUN_ID,
            run_dir=tmp_path,
            schema_sha256="0" * 64,
            spec_sha256="1" * 64,
            skills_sha256="2" * 64,
            row_counts={},
        )
        names = {a["name"] for a in manifest["artefacts"]}
        assert "manifest.json" not in names


class TestAtomicWrite:
    def test_uses_fsync_and_replace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _populate_run_dir(tmp_path)
        manifest = build_manifest(
            run_id=VALID_RUN_ID,
            run_dir=tmp_path,
            schema_sha256="0" * 64,
            spec_sha256="1" * 64,
            skills_sha256="2" * 64,
            row_counts={},
        )

        fsync_calls: list[int] = []
        original_fsync = os.fsync

        def _spy_fsync(fd: int) -> None:
            fsync_calls.append(fd)
            original_fsync(fd)

        monkeypatch.setattr(os, "fsync", _spy_fsync)

        target = write_manifest(manifest, tmp_path)
        assert target == tmp_path / "manifest.json"
        assert target.is_file()
        assert fsync_calls, "expected at least one os.fsync call before os.replace"
        # The temp file must not linger after the rename.
        assert not (tmp_path / "manifest.json.tmp").exists()


class TestSchemaValidation:
    def test_invalid_run_id_is_rejected(self, tmp_path: Path) -> None:
        _populate_run_dir(tmp_path)
        with pytest.raises(ManifestSchemaError) as excinfo:
            build_manifest(
                run_id="not-a-run-id",
                run_dir=tmp_path,
                schema_sha256="0" * 64,
                spec_sha256="1" * 64,
                skills_sha256="2" * 64,
                row_counts={},
            )
        assert "run_id" in str(excinfo.value).lower()

    def test_malformed_artefact_sha_is_rejected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _populate_run_dir(tmp_path)

        # Force one artefact's sha to non-hex to simulate a downstream
        # corruption (the writer's own walker always produces valid hex,
        # so we patch it to inject a deliberately broken value).
        from sdg_skill.io import manifest as manifest_module

        broken = manifest_module.ManifestArtefact(
            kind="skills",
            name="skills.md",
            path="skills.md",
            sha256="ZZZZ" + "0" * 60,
            bytes=4,
        )
        monkeypatch.setattr(
            manifest_module, "_walk_artefacts", lambda _run_dir: [broken]
        )

        with pytest.raises(ManifestSchemaError):
            build_manifest(
                run_id=VALID_RUN_ID,
                run_dir=tmp_path,
                schema_sha256="0" * 64,
                spec_sha256="1" * 64,
                skills_sha256="2" * 64,
                row_counts={},
            )
