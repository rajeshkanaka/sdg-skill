// Mirrors backend pydantic models. Kept in sync by hand; the GET /schema
// endpoint feeds RJSF directly so most validation lives there.

export type DDLFlavor =
  | "postgresql"
  | "mysql"
  | "sqlserver"
  | "oracle"
  | "sqlite"
  | "unknown";

export type Compliance = "none" | "pii" | "pci" | "hipaa";

export type NullMechanism = "MCAR" | "MAR" | "MNAR";

export type LLMOutputFormat = "csv" | "json" | "jsonl" | "sql_insert";

export type RealismTarget = "low" | "medium" | "high";

export interface Suggestion {
  generator: string;
  pii: boolean;
  confidence: number;
  reason: string;
}

export interface ColumnSuggestion {
  column: string;
  physical_type: string;
  nullable: boolean;
  pk_member: boolean;
  fk_target: [string, string] | null;
  suggestions: Suggestion[];
}

export interface TableSummary {
  name: string;
  columns: ColumnSuggestion[];
  primary_key: string[];
  fk_count: number;
}

export interface ParsedSchemaDTO {
  ddl_flavor: DDLFlavor;
  sha256: string;
  tables: TableSummary[];
  parse_warnings: string[];
}

export interface ColumnChoice {
  name: string;
  generator?: string | null;
  pii: boolean;
  null_rate?: number | null;
  distribution?: Record<string, unknown> | null;
}

export interface TableChoice {
  name: string;
  rows?: number | null;
  columns: ColumnChoice[];
  enabled: boolean;
}

export interface FormState {
  name: string;
  description: string;
  owner: string;
  compliance: Compliance;
  locale: string;
  schema_path: string;
  schema_sha256: string;
  ddl_flavor: DDLFlavor;
  schema_pinned_at?: string | null;
  schema_ddl_version?: string | null;
  null_policy_default?: number | null;
  null_policy_mechanism?: NullMechanism | null;
  llm_preferred_model?: string | null;
  llm_token_budget_per_row?: number | null;
  llm_batch_size?: number | null;
  llm_output_format?: LLMOutputFormat | null;
  llm_realism_target?: RealismTarget | null;
  llm_domain_voice?: string | null;
  requires: Record<string, string>;
  tables: TableChoice[];
  banned: string[];
  raw_ddl?: string | null;
}

export interface ValidationIssue {
  path: string;
  message: string;
  code: string;
}

export interface ValidateResponse {
  valid: boolean;
  issues: ValidationIssue[];
}
