import { Stepper } from "./components/Stepper";
import { Toast } from "./components/Toast";
import { UploadPage } from "./pages/Upload";
import { TablesPage } from "./pages/Tables";
import { ReviewPage } from "./pages/Review";
import { useApp } from "./store";

export default function App() {
  const page = useApp((s) => s.page);

  return (
    <main className="flex flex-col min-h-screen">
      <header className="px-6 py-3 border-b border-ink-100 bg-white flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="size-7 grid place-items-center rounded-md bg-accent-500 text-white font-bold text-sm">
            sd
          </span>
          <h1 className="text-base font-semibold tracking-tight">
            sdg-skill — author{" "}
            <code className="font-mono text-accent-500">specs.md</code>
          </h1>
        </div>
        <p className="text-xs text-ink-400">local · zero-auth</p>
      </header>

      <Stepper />

      <div className="flex-1 flex flex-col overflow-hidden">
        {page === "upload" && <UploadPage />}
        {page === "tables" && <TablesPage />}
        {page === "review" && <ReviewPage />}
      </div>

      <Toast />
    </main>
  );
}
