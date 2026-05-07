import { useRef, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../store";

export function UploadPage() {
  const setParsed = useApp((s) => s.setParsed);
  const setRawDdl = useApp((s) => s.setRawDdl);
  const setForm = useApp((s) => s.setForm);
  const setPage = useApp((s) => s.setPage);
  const setToast = useApp((s) => s.setToast);
  const form = useApp((s) => s.form);
  const parsed = useApp((s) => s.parsed);

  const [busy, setBusy] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const loadInputRef = useRef<HTMLInputElement>(null);

  async function handleFile(file: File) {
    setBusy(true);
    try {
      const text = await file.text();
      setRawDdl(text);
      const dto = await api.parseDdl(text);
      setParsed(dto);
      setForm({ schema_path: `./${file.name}` });
      setToast({
        kind: "ok",
        text: `Parsed ${dto.tables.length} tables (${dto.ddl_flavor}).`,
      });
    } catch (err) {
      setToast({ kind: "bad", text: `Parse failed: ${(err as Error).message}` });
    } finally {
      setBusy(false);
    }
  }

  async function handleLoadExisting(file: File) {
    setBusy(true);
    try {
      const text = await file.text();
      const r = await api.load(text);
      setForm(r.form);
      setToast({ kind: "ok", text: `Loaded ${file.name}` });
    } catch (err) {
      setToast({ kind: "bad", text: `Load failed: ${(err as Error).message}` });
    } finally {
      setBusy(false);
    }
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault();
    const f = e.dataTransfer.files?.[0];
    if (f) void handleFile(f);
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 px-6 py-8 flex-1">
      <section aria-labelledby="upload-heading" className="space-y-6">
        <header>
          <h1 id="upload-heading" className="text-2xl font-bold text-ink-900">
            Author a <code className="font-mono text-accent-500">specs.md</code>
          </h1>
          <p className="mt-1 text-sm text-ink-400">
            Drop your <code className="font-mono">schema.sql</code>. We'll parse
            it, suggest generators per column, and walk you through the contract.
          </p>
        </header>

        <div
          role="button"
          tabIndex={0}
          aria-label="Drop schema.sql here or press Enter to choose a file"
          onDrop={handleDrop}
          onDragOver={(e) => e.preventDefault()}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className="card border-dashed border-2 border-ink-100 hover:border-accent-500 transition cursor-pointer p-10 text-center"
          data-testid="dropzone"
        >
          <p className="text-base font-medium text-ink-800">
            {parsed ? "Schema parsed ✓ — drop another to replace" : "Drop schema.sql here"}
          </p>
          <p className="mt-1 text-xs text-ink-400">or press Enter to browse</p>
          <input
            ref={fileInputRef}
            data-testid="file-input"
            type="file"
            accept=".sql,application/sql,text/plain"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleFile(f);
            }}
          />
        </div>

        {parsed && (
          <div data-testid="parse-summary" className="card p-4 space-y-2">
            <p className="text-sm">
              <span className="font-mono text-xs text-ink-400">
                {parsed.ddl_flavor}
              </span>{" "}
              · <strong>{parsed.tables.length}</strong> tables · sha256{" "}
              <code className="font-mono text-xs">
                {parsed.sha256.slice(0, 12)}…
              </code>
            </p>
            {parsed.parse_warnings.length > 0 && (
              <p className="text-xs text-amber-700">
                {parsed.parse_warnings.length} parser warnings (most are extension /
                trigger statements; safe to ignore).
              </p>
            )}
          </div>
        )}

        <div className="flex flex-wrap gap-3 pt-2">
          <button
            className="btn-secondary"
            onClick={() => loadInputRef.current?.click()}
            data-testid="load-existing-btn"
          >
            Load existing specs.md
          </button>
          <input
            ref={loadInputRef}
            data-testid="load-input"
            type="file"
            accept=".md,.yml,.yaml,text/plain"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleLoadExisting(f);
            }}
          />
        </div>
      </section>

      <section aria-labelledby="basics-heading" className="card p-6 space-y-4">
        <h2 id="basics-heading" className="text-lg font-semibold">
          Project basics
        </h2>

        <div>
          <label htmlFor="name" className="label">
            Name
          </label>
          <input
            id="name"
            data-testid="form-name"
            className="input"
            value={form.name}
            onChange={(e) => setForm({ name: e.target.value })}
          />
        </div>

        <div>
          <label htmlFor="owner" className="label">
            Owner email
          </label>
          <input
            id="owner"
            type="email"
            data-testid="form-owner"
            className="input"
            value={form.owner}
            onChange={(e) => setForm({ owner: e.target.value })}
          />
        </div>

        <fieldset>
          <legend className="label">Compliance</legend>
          <div className="flex gap-3 flex-wrap" role="radiogroup" aria-label="compliance">
            {(["none", "pii", "pci", "hipaa"] as const).map((c) => (
              <label
                key={c}
                data-testid={`compliance-${c}`}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === " " || e.key === "Enter") {
                    e.preventDefault();
                    setForm({ compliance: c });
                  }
                }}
                className={`pill cursor-pointer border ${
                  form.compliance === c
                    ? "bg-accent-500 text-white border-accent-500"
                    : "bg-white text-ink-800 border-ink-100"
                }`}
              >
                <input
                  type="radio"
                  name="compliance"
                  value={c}
                  checked={form.compliance === c}
                  onChange={() => setForm({ compliance: c })}
                  className="sr-only"
                />
                {c.toUpperCase()}
              </label>
            ))}
          </div>
        </fieldset>

        <div>
          <label htmlFor="locale" className="label">
            Default locale
          </label>
          <select
            id="locale"
            data-testid="form-locale"
            className="input"
            value={form.locale}
            onChange={(e) => setForm({ locale: e.target.value })}
          >
            <option value="en-IN">en-IN</option>
            <option value="en-US">en-US</option>
            <option value="en-GB">en-GB</option>
            <option value="en-AU">en-AU</option>
          </select>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            className="btn-primary"
            disabled={!parsed || busy}
            data-testid="next-tables-btn"
            onClick={() => setPage("tables")}
          >
            Next — tables →
          </button>
        </div>
      </section>
    </div>
  );
}
