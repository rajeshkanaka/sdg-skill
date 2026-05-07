import { create } from "zustand";
import type {
  ColumnChoice,
  FormState,
  ParsedSchemaDTO,
  TableChoice,
  ValidationIssue,
} from "../types";

export type Page = "upload" | "tables" | "review";

interface AppState {
  page: Page;
  setPage: (p: Page) => void;

  parsed: ParsedSchemaDTO | null;
  setParsed: (p: ParsedSchemaDTO | null) => void;

  rawDdl: string | null;
  setRawDdl: (s: string | null) => void;

  form: FormState;
  setForm: (patch: Partial<FormState>) => void;
  setTableChoice: (name: string, patch: Partial<TableChoice>) => void;
  setColumnChoice: (
    table: string,
    column: string,
    patch: Partial<ColumnChoice>
  ) => void;

  yamlPreview: string;
  setYamlPreview: (s: string) => void;

  issues: ValidationIssue[];
  setIssues: (issues: ValidationIssue[]) => void;

  configureModalTable: string | null;
  setConfigureModalTable: (n: string | null) => void;

  toast: { kind: "ok" | "warn" | "bad"; text: string } | null;
  setToast: (t: { kind: "ok" | "warn" | "bad"; text: string } | null) => void;

  reset: () => void;
}

const emptyForm = (): FormState => ({
  name: "my-dataset",
  description: "",
  owner: "",
  compliance: "none",
  locale: "en-IN",
  schema_path: "./schema.sql",
  schema_sha256: "",
  ddl_flavor: "postgresql",
  schema_pinned_at: null,
  schema_ddl_version: null,
  null_policy_default: null,
  null_policy_mechanism: null,
  llm_preferred_model: null,
  llm_token_budget_per_row: null,
  llm_batch_size: null,
  llm_output_format: null,
  llm_realism_target: null,
  llm_domain_voice: null,
  requires: { india: "^1.0.0" },
  tables: [],
  banned: [],
  raw_ddl: null,
});

export const useApp = create<AppState>((set, get) => ({
  page: "upload",
  setPage: (page) => set({ page }),

  parsed: null,
  setParsed: (parsed) => {
    if (parsed) {
      const tables: TableChoice[] = parsed.tables.map((t) => ({
        name: t.name,
        rows: t.name.toLowerCase().includes("master") ? 10 : 100,
        enabled: true,
        columns: t.columns.map<ColumnChoice>((c) => {
          const top = c.suggestions[0];
          return {
            name: c.column,
            generator: top?.generator ?? null,
            pii: !!top?.pii,
          };
        }),
      }));
      set({
        parsed,
        form: {
          ...get().form,
          schema_sha256: parsed.sha256,
          ddl_flavor: parsed.ddl_flavor,
          tables,
        },
      });
    } else {
      set({ parsed: null });
    }
  },

  rawDdl: null,
  setRawDdl: (rawDdl) => {
    set({ rawDdl });
    set((s) => ({ form: { ...s.form, raw_ddl: rawDdl } }));
  },

  form: emptyForm(),
  setForm: (patch) => set((s) => ({ form: { ...s.form, ...patch } })),
  setTableChoice: (name, patch) =>
    set((s) => ({
      form: {
        ...s.form,
        tables: s.form.tables.map((t) => (t.name === name ? { ...t, ...patch } : t)),
      },
    })),
  setColumnChoice: (table, column, patch) =>
    set((s) => ({
      form: {
        ...s.form,
        tables: s.form.tables.map((t) =>
          t.name === table
            ? {
                ...t,
                columns: t.columns.map((c) =>
                  c.name === column ? { ...c, ...patch } : c
                ),
              }
            : t
        ),
      },
    })),

  yamlPreview: "",
  setYamlPreview: (s) => set({ yamlPreview: s }),

  issues: [],
  setIssues: (issues) => set({ issues }),

  configureModalTable: null,
  setConfigureModalTable: (n) => set({ configureModalTable: n }),

  toast: null,
  setToast: (t) => set({ toast: t }),

  reset: () =>
    set({
      page: "upload",
      parsed: null,
      rawDdl: null,
      form: emptyForm(),
      yamlPreview: "",
      issues: [],
      configureModalTable: null,
      toast: null,
    }),
}));
