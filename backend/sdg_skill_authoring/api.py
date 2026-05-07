"""FastAPI surface for the authoring tool.

Endpoints
---------
- `POST /parse` — multipart upload of a .sql file → ParsedSchemaDTO + suggestions.
- `POST /compose` — FormState → YAML text.
- `POST /validate` — YAML text → list of issues.
- `POST /load` — YAML text → FormState (best-effort, no parsed schema needed).
- `GET /schema` — returns the JSON Schema (for the frontend RJSF form).
- `GET /patterns` — returns the loaded pattern catalog (for debug/inspection).

Parse caching
-------------
The UI debounces `/compose` per keystroke. Each request used to re-parse
the entire DDL with sqlglot (~150 ms for a 16-table schema). The
``_parse_cached`` helper memoizes ``parse_ddl(raw_ddl, flavor)`` keyed on
``(sha256(normalized_ddl), flavor)``. Capacity defaults to 32 entries
with LRU eviction; the lock guards the OrderedDict so the FastAPI
threadpool can hammer it safely.

CORS is permissive (local-only tool). Uvicorn is started by `make dev` or
the Playwright e2e fixture.
"""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .composer import compose, form_from_yaml
from .models import (
    ColumnSuggestion,
    ComposeResponse,
    DDLFlavor,
    FormState,
    LoadRequest,
    LoadResponse,
    ParsedSchemaDTO,
    SuggestionDTO,
    TableSummary,
    ValidateRequest,
    ValidateResponse,
)
from .parser import ParsedSchema, parse_ddl, sha256_hex
from .patterns import PatternMatcher
from .validator import validate_yaml


# ---------------------------------------------------------------------------
# Parse cache — see module docstring.
# ---------------------------------------------------------------------------

_PARSE_CACHE: "OrderedDict[tuple[str, DDLFlavor | None], ParsedSchema]" = OrderedDict()
_PARSE_CACHE_LOCK = threading.Lock()
_PARSE_CACHE_MAX = 32


def _parse_cached(raw_ddl: str, flavor: DDLFlavor | None = None) -> ParsedSchema:
    """Memoized ``parse_ddl``. Key: ``(sha256(LF-normalized_ddl), flavor)``.

    Newline normalization in the cache key matches ``parse_ddl``'s
    behavior: a multipart upload (browser CRLF-normalized) and a raw JSON
    POST of the same DDL collapse to the same cache slot — and to the
    same SHA in the contract pin.

    Thread-safe via double-checked locking. Concurrent first-time misses
    on the same key may all run ``parse_ddl`` (independent work), but the
    first one to complete the post-parse lock acquisition wins; the
    others see its result and return it, discarding their own. So every
    caller for the same ``(sha, flavor)`` ends up with the same
    ``ParsedSchema`` object.
    """
    normalized = raw_ddl.replace("\r\n", "\n").replace("\r", "\n")
    key = (sha256_hex(normalized), flavor)
    with _PARSE_CACHE_LOCK:
        cached = _PARSE_CACHE.get(key)
        if cached is not None:
            _PARSE_CACHE.move_to_end(key)
            return cached
    # Cache miss — parse outside the lock so concurrent misses on
    # different keys don't serialize on a slow parse.
    parsed = parse_ddl(raw_ddl, flavor)
    with _PARSE_CACHE_LOCK:
        # Another thread may have populated the cache while we parsed.
        winner = _PARSE_CACHE.get(key)
        if winner is not None:
            _PARSE_CACHE.move_to_end(key)
            return winner
        _PARSE_CACHE[key] = parsed
        _PARSE_CACHE.move_to_end(key)
        while len(_PARSE_CACHE) > _PARSE_CACHE_MAX:
            _PARSE_CACHE.popitem(last=False)
    return parsed


# Repo-root locations.
_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent.parent
_SCHEMA_PATH = _REPO_ROOT / "schemas" / "contract-v1.schema.json"
_PATTERNS_PATH = _REPO_ROOT / "patterns" / "column_patterns.yml"


def _load_schema() -> dict[str, Any]:
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def _load_matcher() -> PatternMatcher:
    return PatternMatcher.from_yaml(_PATTERNS_PATH)


def create_app() -> FastAPI:
    app = FastAPI(
        title="sdg-skill authoring API",
        version=__version__,
        description="Schema-aware specs.md (DatasetContract) authoring backend.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # local-only tool
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    schema_cache = _load_schema()
    matcher_cache = _load_matcher()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/schema")
    def get_schema() -> JSONResponse:
        return JSONResponse(schema_cache)

    @app.get("/patterns")
    def get_patterns() -> dict[str, Any]:
        return {
            "count": len(matcher_cache.entries),
            "patterns": [
                {
                    "name": e.name,
                    "generator": e.generator,
                    "pii": e.pii,
                    "confidence": e.confidence,
                    "reason": e.reason,
                }
                for e in matcher_cache.entries
            ],
        }

    @app.post("/parse", response_model=ParsedSchemaDTO)
    async def parse_endpoint(
        file: UploadFile | None = File(default=None),
        ddl: str | None = Form(default=None),
    ) -> ParsedSchemaDTO:
        """Parse a DDL file (multipart) or raw DDL text (form field)."""
        if file is not None:
            raw = (await file.read()).decode("utf-8", errors="replace")
        elif ddl:
            raw = ddl
        else:
            raise HTTPException(status_code=400, detail="provide `file` or `ddl`")
        parsed = _parse_cached(raw)
        return _build_parsed_dto(parsed, matcher_cache)

    @app.post("/compose", response_model=ComposeResponse)
    def compose_endpoint(form: FormState) -> ComposeResponse:
        if not form.raw_ddl:
            raise HTTPException(
                status_code=400,
                detail="form.raw_ddl is required for compose; pass the original DDL.",
            )
        parsed = _parse_cached(form.raw_ddl, form.ddl_flavor)
        text = compose(form, parsed)
        return ComposeResponse(yaml_text=text)

    @app.post("/validate", response_model=ValidateResponse)
    def validate_endpoint(req: ValidateRequest) -> ValidateResponse:
        parsed = None
        if req.raw_ddl:
            try:
                parsed = _parse_cached(req.raw_ddl, req.ddl_flavor)
            except Exception:
                # Parser failures shouldn't mask schema-level issues. The UI
                # already surfaces parser warnings on /parse; here we just
                # skip the semantic SHA check.
                parsed = None
        valid, issues = validate_yaml(req.yaml_text, _SCHEMA_PATH, parsed=parsed)
        return ValidateResponse(valid=valid, issues=issues)

    @app.post("/load", response_model=LoadResponse)
    def load_endpoint(req: LoadRequest) -> LoadResponse:
        form = form_from_yaml(req.yaml_text)
        # Run validation but don't fail; surface issues for the UI.
        _, issues = validate_yaml(req.yaml_text, _SCHEMA_PATH)
        return LoadResponse(form=form, issues=issues)

    return app


def _build_parsed_dto(parsed, matcher: PatternMatcher) -> ParsedSchemaDTO:
    table_summaries: list[TableSummary] = []
    for t in parsed.tables:
        cols: list[ColumnSuggestion] = []
        for c in t.columns:
            suggestions = [
                SuggestionDTO(
                    generator=s.generator,
                    pii=s.pii,
                    confidence=s.confidence,
                    reason=s.reason,
                )
                for s in matcher.match(c)
            ]
            cols.append(
                ColumnSuggestion(
                    column=c.name,
                    physical_type=c.physical_type,
                    nullable=c.nullable,
                    pk_member=c.pk_member,
                    fk_target=c.fk_target,
                    suggestions=suggestions,
                )
            )
        fk_count = sum(1 for c in t.columns if c.fk_target is not None)
        table_summaries.append(
            TableSummary(
                name=t.name,
                columns=cols,
                primary_key=list(t.primary_key),
                fk_count=fk_count,
            )
        )
    return ParsedSchemaDTO(
        ddl_flavor=parsed.ddl_flavor,
        sha256=parsed.sha256,
        tables=table_summaries,
        parse_warnings=list(parsed.parse_warnings),
    )


# Module-level app for `uvicorn sdg_skill_authoring.api:app`.
app = create_app()
