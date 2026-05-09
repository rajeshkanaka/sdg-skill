"""TEST-ONLY ReplayClient.

This module exists so the offline test suite can exercise the generator
loop without a network call, a Vertex quota, or a billing event. It is
not importable from the production sdg_skill.* package (the package has
no Phase-0 dependency on tests/). Adding such an import is a regression
that must be caught in code review.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from sdg_skill.generator.llm_clients import CompletionResult, UsageMetadata

__all__ = ["ReplayClient", "ReplayFixtureMissingError"]

_DEFAULT_CANNED_DIR = Path(__file__).resolve().parent / "canned"
_DEFAULT_USAGE = UsageMetadata(input_tokens=0, output_tokens=0, total_tokens=0)


class ReplayFixtureMissingError(FileNotFoundError):
    """No canned csv was found for the requested table."""


class ReplayClient:
    """Deterministic LLMClient backed by canned csvs on disk.

    The constructor accepts a directory of ``<table>.csv`` files. On each
    call the matching file is read and wrapped in a
    ``\\`\\`\\`csv table=<table>\\n...\\n\\`\\`\\`` fence so the response
    is byte-identical to the contract the production Vertex client emits.
    Sentinel ``model``/``model_version``/``usage``/``latency_ms`` values
    keep provenance writers happy without leaking pricing concerns into
    the test suite.
    """

    def __init__(
        self,
        canned_dir: Path | None = None,
        *,
        default_usage: UsageMetadata | None = None,
    ) -> None:
        self._canned_dir = (canned_dir or _DEFAULT_CANNED_DIR).resolve()
        self._default_usage = default_usage or _DEFAULT_USAGE

    @property
    def canned_dir(self) -> Path:
        """Resolve canned directory; useful for diagnostic assertions."""
        return self._canned_dir

    def complete(
        self,
        prompt: str,
        *,
        table: str,
        parent_pools: Mapping[str, list[str]],
        max_output_tokens: int | None = None,
    ) -> CompletionResult:
        """Return the canned csv for ``table`` wrapped in a csv fence."""
        _ = prompt  # The replay client does not consult the prompt.
        _ = parent_pools  # The replay client does not consult parent pools.
        _ = max_output_tokens  # Replay never hits a token cap.

        path = self._canned_dir / f"{table}.csv"
        if not path.is_file():
            raise ReplayFixtureMissingError(
                f"no canned csv for table={table!r} at {path}"
            )

        body = path.read_text(encoding="utf-8").rstrip("\n")
        text = f"```csv table={table}\n{body}\n```\n"
        return CompletionResult(
            text=text,
            model="replay-client",
            model_version="tests-only",
            usage=self._default_usage,
            latency_ms=0,
        )
