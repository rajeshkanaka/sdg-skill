"""Shared pytest fixtures for sdg-skill tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = REPO_ROOT / "examples" / "schemas"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def schema_dir() -> Path:
    return SCHEMA_DIR


@pytest.fixture(scope="session")
def schema_toy() -> Path:
    return SCHEMA_DIR / "toy_2tables.sql"


@pytest.fixture(scope="session")
def schema_library() -> Path:
    return SCHEMA_DIR / "library.sql"


@pytest.fixture(scope="session")
def schema_delta_astra() -> Path:
    return SCHEMA_DIR / "delta_astra.sql"


@pytest.fixture
def fixed_now() -> datetime:
    """A deterministic UTC instant for tests that want reproducible run-ids."""
    return datetime(2026, 4, 28, 12, 30, 45, tzinfo=UTC)


@pytest.fixture
def tmp_run_dir(tmp_path: Path) -> Iterator[Path]:
    run = tmp_path / "run"
    run.mkdir()
    (run / "data").mkdir()
    yield run
