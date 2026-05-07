"""Shared data models for the authoring backend.

Pydantic models for API requests/responses; plain dataclasses (frozen) for
internal parser output. Frontend TypeScript types are derived from the
JSON Schema (`schemas/contract-v1.schema.json`) plus an OpenAPI dump of
this file.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

DDLFlavor = Literal["postgresql", "mysql", "sqlserver", "oracle", "sqlite", "unknown"]

# 2 MB cap on user-supplied DDL/YAML strings. Delta Astra is ~60 KB, so
# this is 30× the realistic max — but it bounds the regex pre-pass and
# sqlglot parse so a worker thread can't be tied up on a pathological
# blob (worst-case backtracking is a function of input length).
MAX_DDL_BYTES = 2 * 1024 * 1024


# ---------------------------------------------------------------------------
# Internal parser output
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ParsedColumn:
    """One column from a CREATE TABLE statement."""

    name: str
    physical_type: str
    nullable: bool
    pk_member: bool
    fk_target: tuple[str, str] | None  # (referenced_table, referenced_column)
    default: str | None = None
    unique: bool = False
    check: str | None = None  # raw CHECK expression text (untrusted)


@dataclass(frozen=True)
class ParsedTable:
    name: str
    columns: tuple[ParsedColumn, ...]
    primary_key: tuple[str, ...]  # column names; multi-column composite pk supported
    unique_groups: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class ParsedSchema:
    ddl_flavor: DDLFlavor
    sha256: str
    tables: tuple[ParsedTable, ...]
    parse_warnings: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Pattern-matcher output
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Suggestion:
    generator: str
    pii: bool
    confidence: float
    reason: str


# ---------------------------------------------------------------------------
# API DTOs (pydantic)
# ---------------------------------------------------------------------------


class ColumnSuggestion(BaseModel):
    """Per-column suggestions surfaced to the UI."""

    column: str
    physical_type: str
    nullable: bool
    pk_member: bool
    fk_target: tuple[str, str] | None = None
    suggestions: list[SuggestionDTO] = Field(default_factory=list)


class SuggestionDTO(BaseModel):
    generator: str
    pii: bool
    confidence: float
    reason: str


class TableSummary(BaseModel):
    name: str
    columns: list[ColumnSuggestion]
    primary_key: list[str]
    fk_count: int


class ParsedSchemaDTO(BaseModel):
    ddl_flavor: DDLFlavor
    sha256: str
    tables: list[TableSummary]
    parse_warnings: list[str] = Field(default_factory=list)


class ColumnChoice(BaseModel):
    """User-selected mapping for one column (Configure modal)."""

    name: str
    generator: str | None = None
    pii: bool = False
    null_rate: float | None = None
    distribution: dict | None = None  # opaque; passed through to YAML


class TableChoice(BaseModel):
    name: str
    rows: int | None = None
    columns: list[ColumnChoice] = Field(default_factory=list)
    enabled: bool = True


NullMechanism = Literal["MCAR", "MAR", "MNAR"]
LLMOutputFormat = Literal["csv", "json", "jsonl", "sql_insert"]
RealismTarget = Literal["low", "medium", "high"]


class FormState(BaseModel):
    """Whole-form snapshot from the UI / wizard. Composer turns this into YAML."""

    name: str
    description: str = ""
    owner: str = ""
    compliance: Literal["none", "pii", "pci", "hipaa"] = "none"
    locale: str = "en-IN"
    schema_path: str = "./schema.sql"
    schema_sha256: str
    ddl_flavor: DDLFlavor = "postgresql"
    schema_pinned_at: str | None = None
    schema_ddl_version: str | None = None
    null_policy_default: float | None = None
    null_policy_mechanism: NullMechanism | None = None
    llm_preferred_model: str | None = None
    llm_token_budget_per_row: int | None = None
    llm_batch_size: int | None = None
    llm_output_format: LLMOutputFormat | None = None
    llm_realism_target: RealismTarget | None = None
    llm_domain_voice: str | None = None
    requires: dict[str, str] = Field(default_factory=lambda: {"india": "^1.0.0"})
    tables: list[TableChoice] = Field(default_factory=list)
    banned: list[str] = Field(default_factory=list)
    raw_ddl: str | None = Field(default=None, max_length=MAX_DDL_BYTES)
    """Optional; used by /compose when re-parsing. Capped to MAX_DDL_BYTES."""


class ValidationIssue(BaseModel):
    path: str  # JSON Pointer
    message: str
    code: str  # validator-defined identifier (e.g. "additionalProperties")


class ValidateRequest(BaseModel):
    yaml_text: str = Field(max_length=MAX_DDL_BYTES)
    raw_ddl: str | None = Field(default=None, max_length=MAX_DDL_BYTES)
    """Optional — enables semantic SHA-mismatch check. Capped to MAX_DDL_BYTES."""
    ddl_flavor: DDLFlavor | None = None


class ValidateResponse(BaseModel):
    valid: bool
    issues: list[ValidationIssue]


class ComposeResponse(BaseModel):
    yaml_text: str


class LoadRequest(BaseModel):
    yaml_text: str = Field(max_length=MAX_DDL_BYTES)


class LoadResponse(BaseModel):
    form: FormState
    issues: list[ValidationIssue] = Field(default_factory=list)
