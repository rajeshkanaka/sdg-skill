import { useEffect, useRef } from "react";
import { useApp } from "../store";
import { api } from "../lib/api";

/**
 * Persistent right-pane YAML preview. Calls /compose whenever the form
 * changes (debounced 300ms). Read-only by default; supports manual edit
 * on the Review page via the `editable` prop.
 */
export function YamlPreview({ editable = false }: { editable?: boolean }) {
  const form = useApp((s) => s.form);
  const setYamlPreview = useApp((s) => s.setYamlPreview);
  const setToast = useApp((s) => s.setToast);
  const yamlPreview = useApp((s) => s.yamlPreview);
  const debounce = useRef<number | null>(null);

  useEffect(() => {
    if (!form.raw_ddl) return;
    if (debounce.current) window.clearTimeout(debounce.current);
    debounce.current = window.setTimeout(async () => {
      try {
        const res = await api.compose(form);
        setYamlPreview(res.yaml_text);
      } catch (err) {
        setToast({ kind: "bad", text: `compose failed: ${(err as Error).message}` });
      }
    }, 300);
    return () => {
      if (debounce.current) window.clearTimeout(debounce.current);
    };
    // We deliberately depend on the whole form — debounce smooths the cost.
  }, [form, setYamlPreview, setToast]);

  return (
    <div className="card flex flex-col h-full overflow-hidden" data-testid="yaml-preview">
      <div className="flex items-center justify-between border-b border-ink-100 px-3 py-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-400">
          specs.md preview
        </h3>
        <span className="text-xs text-ink-400 font-mono">
          {yamlPreview.length.toLocaleString()} bytes
        </span>
      </div>
      <textarea
        readOnly={!editable}
        aria-label="YAML preview"
        data-testid="yaml-textarea"
        value={yamlPreview}
        onChange={editable ? (e) => setYamlPreview(e.target.value) : undefined}
        className="flex-1 resize-none bg-ink-900 text-ok-400 font-mono text-xs leading-5 p-4 outline-none whitespace-pre overflow-auto"
        spellCheck={false}
      />
    </div>
  );
}
