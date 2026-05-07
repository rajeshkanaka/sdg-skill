import { useApp, type Page } from "../store";

const STEPS: { key: Page; title: string }[] = [
  { key: "upload", title: "Upload" },
  { key: "tables", title: "Tables" },
  { key: "review", title: "Review" },
];

export function Stepper() {
  const page = useApp((s) => s.page);
  const setPage = useApp((s) => s.setPage);
  const parsed = useApp((s) => s.parsed);
  const idx = STEPS.findIndex((s) => s.key === page);

  return (
    <nav
      aria-label="Progress"
      className="flex items-center gap-1 px-6 py-3 border-b border-ink-100 bg-white"
    >
      {STEPS.map((step, i) => {
        const reachable = i === 0 || (parsed !== null && i <= idx + 1);
        const active = step.key === page;
        return (
          <button
            key={step.key}
            onClick={() => reachable && setPage(step.key)}
            disabled={!reachable}
            aria-current={active ? "step" : undefined}
            className={`px-3 py-1.5 rounded-md text-sm font-medium transition ${
              active
                ? "bg-accent-500 text-white"
                : reachable
                ? "text-ink-800 hover:bg-ink-100"
                : "text-ink-400 cursor-not-allowed"
            }`}
            data-testid={`stepper-${step.key}`}
          >
            <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-white/20 mr-2 text-xs">
              {i + 1}
            </span>
            {step.title}
          </button>
        );
      })}
    </nav>
  );
}
