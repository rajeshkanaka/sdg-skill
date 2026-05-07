import { useEffect } from "react";
import { useApp } from "../store";

export function Toast() {
  const toast = useApp((s) => s.toast);
  const setToast = useApp((s) => s.setToast);

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(id);
  }, [toast, setToast]);

  if (!toast) return null;

  const kindClass =
    toast.kind === "ok"
      ? "border-ok-400 bg-ok-400/10 text-ok-500"
      : toast.kind === "warn"
      ? "border-warn-400 bg-warn-400/10 text-amber-700"
      : "border-bad-400 bg-bad-400/10 text-bad-400";

  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="toast"
      className={`fixed bottom-6 right-6 max-w-sm border rounded-md shadow-lg px-4 py-3 ${kindClass}`}
    >
      <p className="text-sm font-medium">{toast.text}</p>
    </div>
  );
}
