import type {
  FormState,
  ParsedSchemaDTO,
  ValidateResponse,
} from "../types";

// Vite dev server proxies /api → 127.0.0.1:8000 (uvicorn). For e2e tests
// the same URL works because Playwright drives the preview server.
const BASE =
  ((import.meta as unknown as { env?: { VITE_API_BASE?: string } }).env
    ?.VITE_API_BASE) ?? "/api";

async function jsonOrThrow<T>(r: Response): Promise<T> {
  if (!r.ok) {
    const body = await r.text().catch(() => "");
    throw new Error(`${r.status} ${r.statusText}: ${body.slice(0, 200)}`);
  }
  return (await r.json()) as T;
}

export const api = {
  async health(): Promise<{ status: string; version: string }> {
    return jsonOrThrow(await fetch(`${BASE}/health`));
  },

  async getSchema(): Promise<unknown> {
    return jsonOrThrow(await fetch(`${BASE}/schema`));
  },

  async parseFile(file: File): Promise<ParsedSchemaDTO> {
    const fd = new FormData();
    fd.append("file", file);
    return jsonOrThrow(await fetch(`${BASE}/parse`, { method: "POST", body: fd }));
  },

  async parseDdl(ddl: string): Promise<ParsedSchemaDTO> {
    const fd = new FormData();
    fd.append("ddl", ddl);
    return jsonOrThrow(await fetch(`${BASE}/parse`, { method: "POST", body: fd }));
  },

  async compose(form: FormState): Promise<{ yaml_text: string }> {
    return jsonOrThrow(
      await fetch(`${BASE}/compose`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      })
    );
  },

  async validate(
    yaml_text: string,
    opts?: { raw_ddl?: string | null; ddl_flavor?: string | null }
  ): Promise<ValidateResponse> {
    return jsonOrThrow(
      await fetch(`${BASE}/validate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          yaml_text,
          raw_ddl: opts?.raw_ddl ?? null,
          ddl_flavor: opts?.ddl_flavor ?? null,
        }),
      })
    );
  },

  async load(yaml_text: string): Promise<{ form: FormState; issues: unknown[] }> {
    return jsonOrThrow(
      await fetch(`${BASE}/load`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ yaml_text }),
      })
    );
  },
};
