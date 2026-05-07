import { useEffect } from "react";
import { useApp } from "../store";

export function ConfigureModal() {
  const tableName = useApp((s) => s.configureModalTable);
  const setTable = useApp((s) => s.setConfigureModalTable);
  const parsed = useApp((s) => s.parsed);
  const tables = useApp((s) => s.form.tables);
  const setColumnChoice = useApp((s) => s.setColumnChoice);

  useEffect(() => {
    if (!tableName) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setTable(null);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tableName, setTable]);

  if (!tableName || !parsed) return null;
  const parsedTable = parsed.tables.find((t) => t.name === tableName);
  const choice = tables.find((t) => t.name === tableName);
  if (!parsedTable || !choice) return null;

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-ink-900/40 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="configure-heading"
      data-testid={`configure-modal-${tableName}`}
      onClick={(e) => {
        if (e.currentTarget === e.target) setTable(null);
      }}
    >
      <div className="card max-w-4xl w-[95vw] max-h-[85vh] flex flex-col">
        <header className="flex items-center justify-between px-5 py-3 border-b border-ink-100">
          <h2 id="configure-heading" className="font-semibold font-mono">
            {tableName}
          </h2>
          <button
            className="btn-ghost"
            data-testid="modal-close"
            onClick={() => setTable(null)}
            aria-label="Close"
          >
            ✕
          </button>
        </header>

        <div className="overflow-auto">
          <table className="w-full text-sm">
            <thead className="bg-ink-100/50 sticky top-0">
              <tr className="text-left">
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Type</th>
                <th className="px-4 py-2 font-medium">Generator</th>
                <th className="px-4 py-2 font-medium text-center">PII</th>
                <th className="px-4 py-2 font-medium">Null rate</th>
                <th className="px-4 py-2 font-medium">Note</th>
              </tr>
            </thead>
            <tbody>
              {parsedTable.columns.map((c) => {
                const cc = choice.columns.find((cx) => cx.name === c.column);
                const top = c.suggestions[0];
                const lowConfidence = !top || top.confidence < 0.7;
                const candidates = c.suggestions.length
                  ? c.suggestions
                  : [{ generator: "core.lorem_short", confidence: 0.5, pii: false, reason: "fallback" }];
                return (
                  <tr
                    key={c.column}
                    data-testid={`col-row-${tableName}-${c.column}`}
                    className="border-t border-ink-100"
                  >
                    <td className="px-4 py-2 font-mono">{c.column}</td>
                    <td className="px-4 py-2 font-mono text-ink-400 text-xs">
                      {c.physical_type}
                      {c.pk_member ? " · PK" : ""}
                      {c.fk_target ? ` · FK→${c.fk_target[0]}` : ""}
                    </td>
                    <td className="px-4 py-2">
                      {c.fk_target ? (
                        <span className="font-mono text-xs text-ink-400">
                          core.fk_reference (auto)
                        </span>
                      ) : (
                        <select
                          className="input"
                          data-testid={`gen-${tableName}-${c.column}`}
                          value={cc?.generator ?? ""}
                          onChange={(e) =>
                            setColumnChoice(tableName, c.column, {
                              generator: e.target.value || null,
                            })
                          }
                        >
                          {[...new Set(candidates.map((s) => s.generator))].map((g) => (
                            <option key={g} value={g}>
                              {g}
                            </option>
                          ))}
                        </select>
                      )}
                    </td>
                    <td className="px-4 py-2 text-center">
                      <input
                        type="checkbox"
                        data-testid={`pii-${tableName}-${c.column}`}
                        checked={cc?.pii ?? false}
                        disabled={!!c.fk_target}
                        onChange={(e) =>
                          setColumnChoice(tableName, c.column, {
                            pii: e.target.checked,
                          })
                        }
                        className="size-4 accent-accent-500"
                      />
                    </td>
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-2">
                        <input
                          type="range"
                          min={0}
                          max={1}
                          step={0.01}
                          value={cc?.null_rate ?? 0}
                          data-testid={`null-rate-${tableName}-${c.column}`}
                          aria-label={`null rate for ${tableName}.${c.column}`}
                          onChange={(e) =>
                            setColumnChoice(tableName, c.column, {
                              null_rate: Number(e.target.value),
                            })
                          }
                          className="w-24 accent-accent-500"
                        />
                        <span className="font-mono text-xs text-ink-400 w-10 text-right">
                          {(cc?.null_rate ?? 0).toFixed(2)}
                        </span>
                        {(cc?.null_rate ?? 0) > 0 && (
                          <button
                            type="button"
                            className="text-xs text-ink-400 underline"
                            onClick={() =>
                              setColumnChoice(tableName, c.column, {
                                null_rate: null,
                              })
                            }
                            aria-label={`clear null rate for ${c.column}`}
                          >
                            clear
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-2">
                      {c.fk_target ? (
                        <span className="pill-ok">FK auto</span>
                      ) : lowConfidence ? (
                        <span className="pill-warn" data-testid={`needs-review-${c.column}`}>
                          needs review
                        </span>
                      ) : (
                        <span className="text-xs text-ink-400">{top.reason}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <footer className="flex justify-end px-5 py-3 border-t border-ink-100">
          <button className="btn-primary" onClick={() => setTable(null)}>
            Done
          </button>
        </footer>
      </div>
    </div>
  );
}
