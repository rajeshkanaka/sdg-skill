import { useState } from "react";
import { api } from "../lib/api";
import { YamlPreview } from "../components/YamlPreview";
import { useApp } from "../store";

export function ReviewPage() {
  const yamlPreview = useApp((s) => s.yamlPreview);
  const issues = useApp((s) => s.issues);
  const setIssues = useApp((s) => s.setIssues);
  const form = useApp((s) => s.form);
  const setToast = useApp((s) => s.setToast);
  const setPage = useApp((s) => s.setPage);

  const [validating, setValidating] = useState(false);
  const [valid, setValid] = useState<null | boolean>(null);

  const tableCount = form.tables.filter((t) => t.enabled).length;
  const fkCount = form.tables.reduce(
    (acc, t) => acc + t.columns.filter((c) => c.generator === "core.fk_reference").length,
    0
  );
  const piiCount = form.tables.reduce(
    (acc, t) => acc + t.columns.filter((c) => c.pii).length,
    0
  );
  const totalRows = form.tables
    .filter((t) => t.enabled)
    .reduce((acc, t) => acc + (t.rows ?? 0), 0);

  async function runValidate() {
    setValidating(true);
    try {
      const r = await api.validate(yamlPreview, {
        raw_ddl: form.raw_ddl ?? null,
        ddl_flavor: form.ddl_flavor ?? null,
      });
      setIssues(r.issues);
      setValid(r.valid);
      setToast({
        kind: r.valid ? "ok" : "bad",
        text: r.valid ? "specs.md is valid ✓" : `${r.issues.length} validation issues`,
      });
    } catch (err) {
      setToast({ kind: "bad", text: `validate failed: ${(err as Error).message}` });
    } finally {
      setValidating(false);
    }
  }

  function downloadSpecs() {
    const blob = new Blob([yamlPreview], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "specs.md";
    a.click();
    URL.revokeObjectURL(url);
    setToast({ kind: "ok", text: "specs.md downloaded" });
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-6 px-6 py-6 flex-1 overflow-hidden">
      <section className="space-y-4 overflow-y-auto pr-1">
        <header>
          <h1 className="text-2xl font-bold">Review</h1>
          <p className="text-sm text-ink-400">
            Final check. Validate, then save.
          </p>
        </header>

        <ul className="card p-4 space-y-2 text-sm" data-testid="review-summary">
          <li>
            <span className="text-ink-400">tables enabled</span>{" "}
            <strong>{tableCount}</strong>
          </li>
          <li>
            <span className="text-ink-400">total rows planned</span>{" "}
            <strong>{totalRows.toLocaleString()}</strong>
          </li>
          <li>
            <span className="text-ink-400">FK columns</span>{" "}
            <strong>{fkCount}</strong>
          </li>
          <li>
            <span className="text-ink-400">PII columns</span>{" "}
            <strong>{piiCount}</strong>
          </li>
          <li>
            <span className="text-ink-400">compliance</span>{" "}
            <strong>{form.compliance}</strong>
          </li>
        </ul>

        <button
          className="btn-primary w-full"
          data-testid="validate-btn"
          onClick={runValidate}
          disabled={validating || !yamlPreview}
        >
          {validating ? "Validating…" : "Validate"}
        </button>

        {valid === true && (
          <p className="pill-ok" data-testid="valid-indicator">
            specs.md is valid ✓
          </p>
        )}

        {valid === false && (
          <ul
            className="space-y-2 text-xs"
            data-testid="issues-list"
            aria-label="validation issues"
          >
            {issues.slice(0, 20).map((iss, i) => (
              <li key={i} className="border-l-2 border-bad-400 pl-2">
                <code className="font-mono text-ink-400">{iss.path || "/"}</code>:{" "}
                <span className="text-ink-900">{iss.message}</span>
              </li>
            ))}
          </ul>
        )}

        <div className="flex flex-col gap-2 pt-2">
          <button
            className="btn-secondary"
            data-testid="save-btn"
            onClick={downloadSpecs}
            disabled={!yamlPreview}
          >
            Save to ./specs.md
          </button>
          <button className="btn-ghost" onClick={() => setPage("tables")}>
            ← Back to tables
          </button>
        </div>
      </section>

      <aside aria-label="YAML preview" className="overflow-hidden">
        <YamlPreview editable />
      </aside>
    </div>
  );
}
