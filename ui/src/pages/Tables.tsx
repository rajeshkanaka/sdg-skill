import { useApp } from "../store";
import { YamlPreview } from "../components/YamlPreview";
import { ConfigureModal } from "./ConfigureModal";

export function TablesPage() {
  const parsed = useApp((s) => s.parsed);
  const tables = useApp((s) => s.form.tables);
  const setTableChoice = useApp((s) => s.setTableChoice);
  const setPage = useApp((s) => s.setPage);
  const setConfigureModalTable = useApp((s) => s.setConfigureModalTable);

  if (!parsed) {
    return (
      <div className="p-6">
        <p>No schema parsed. Go back to Upload.</p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[1fr_minmax(0,520px)] gap-6 px-6 py-6 flex-1 overflow-hidden">
      <section aria-labelledby="tables-heading" className="overflow-y-auto pr-1">
        <header className="mb-4">
          <h1 id="tables-heading" className="text-2xl font-bold">
            Detected tables
          </h1>
          <p className="text-sm text-ink-400">
            Toggle which tables to generate. Click <em>Configure</em> to map columns
            to generators.
          </p>
        </header>

        <ul className="space-y-3" data-testid="table-list">
          {parsed.tables.map((t) => {
            const choice = tables.find((x) => x.name === t.name);
            const enabled = choice?.enabled ?? true;
            return (
              <li
                key={t.name}
                data-testid={`table-row-${t.name}`}
                className={`card p-4 ${enabled ? "" : "opacity-60"}`}
              >
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div className="flex items-center gap-3">
                    <input
                      id={`enabled-${t.name}`}
                      type="checkbox"
                      checked={enabled}
                      data-testid={`table-enabled-${t.name}`}
                      onChange={(e) =>
                        setTableChoice(t.name, { enabled: e.target.checked })
                      }
                      className="size-4 accent-accent-500"
                    />
                    <label
                      htmlFor={`enabled-${t.name}`}
                      className="font-mono font-semibold text-ink-900"
                    >
                      {t.name}
                    </label>
                    <span className="pill bg-ink-100 text-ink-800">
                      {t.columns.length} cols
                    </span>
                    {t.fk_count > 0 && (
                      <span className="pill bg-amber-100 text-amber-800 border border-amber-300">
                        {t.fk_count} FK
                      </span>
                    )}
                    {t.columns.some((c) => c.suggestions[0]?.pii) && (
                      <span className="pill-pii">PII detected</span>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <label className="text-xs text-ink-400">rows</label>
                    <input
                      type="number"
                      min={1}
                      max={1_000_000}
                      data-testid={`table-rows-${t.name}`}
                      value={choice?.rows ?? 100}
                      onChange={(e) =>
                        setTableChoice(t.name, {
                          rows: parseInt(e.target.value || "0", 10) || 0,
                        })
                      }
                      className="input w-24 text-right"
                    />
                    <button
                      className="btn-secondary"
                      data-testid={`configure-${t.name}`}
                      onClick={() => setConfigureModalTable(t.name)}
                    >
                      Configure
                    </button>
                  </div>
                </div>

                {t.fk_count > 0 && (
                  <p className="mt-2 text-xs text-ink-400" data-testid={`fk-summary-${t.name}`}>
                    →{" "}
                    {t.columns
                      .filter((c) => c.fk_target)
                      .map((c) => `${c.column}→${c.fk_target?.[0]}`)
                      .slice(0, 4)
                      .join(", ")}
                    {t.fk_count > 4 ? ` (+${t.fk_count - 4} more)` : ""}
                  </p>
                )}
              </li>
            );
          })}
        </ul>

        <div className="mt-6 flex justify-between">
          <button className="btn-ghost" onClick={() => setPage("upload")}>
            ← Back
          </button>
          <button
            className="btn-primary"
            data-testid="next-review-btn"
            onClick={() => setPage("review")}
          >
            Next — review →
          </button>
        </div>
      </section>

      <aside className="hidden lg:block" aria-label="YAML preview">
        <YamlPreview />
      </aside>

      <ConfigureModal />
    </div>
  );
}
