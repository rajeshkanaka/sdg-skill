<div align="center">

# sdg-skill — authoring web UI

**React 18 + Vite + TypeScript + Tailwind + Zustand. The primary surface for authoring `specs.md` files.**

A four-page wizard: drop `schema.sql`, walk through detected tables, configure column-to-generator mappings, validate the resulting YAML, save. Persistent right-pane preview shows the live YAML as you edit.

[![Status](https://img.shields.io/badge/status-tests%20green-success)](../docs/BUILD_REPORT.md)
[![Tests](https://img.shields.io/badge/playwright-5%20scenarios-388e3c)](../tests/e2e)
[![Stack](https://img.shields.io/badge/React-18-1976d2)](./package.json)
[![Build](https://img.shields.io/badge/bundler-Vite-7b1fa2)](./vite.config.ts)
[![License](https://img.shields.io/badge/license-Proprietary-lightgrey)](../LICENSE)

</div>

This package is one of three components that make up the authoring tool. It talks to the FastAPI server in [`../backend/`](../backend); the two are decoupled by an HTTP contract. The CLI in [`../cli/`](../cli) is an alternative surface over the same backend.

---

## Highlights

- **Four-page wizard.** Upload → Tables → Configure (modal) → Review. State is held in a single Zustand store; routing is page-state, not a router.
- **Live YAML preview.** A persistent right-pane textarea calls `POST /compose` on a 300 ms debounce as the form mutates, then `POST /validate` on demand.
- **Pattern-driven defaults.** Column dropdowns are pre-selected from the backend's regex catalog (`../patterns/column_patterns.yml`); low-confidence matches surface a yellow "needs review" pill.
- **Round-trip "Load existing".** A YAML doc on disk can be re-imported via `POST /load`; form state repopulates exactly.
- **Distinctive typography.** IBM Plex Sans + JetBrains Mono. Avoids generic AI-product aesthetics.
- **WCAG 2.1 AA.** Keyboard-traversable, labeled inputs, visible focus rings, sufficient contrast. Tested by `tests/e2e/test_e2e_keyboard_a11y.py`.

---

## Quick start

```bash
# 1. Install
pnpm install                                 # one-time, ~20 s

# 2. Run dev server (auto-reload)
pnpm dev                                     # http://127.0.0.1:5173

# 3. In another terminal, run the backend
cd ..
. .venv/bin/activate
PYTHONPATH=backend uvicorn sdg_skill_authoring.api:app --reload --port 8000
```

Vite proxies `/api/*` → `http://127.0.0.1:8000/*`, so the UI does not need any host configuration.

**Production-style preview** (matches what the e2e tests use):

```bash
pnpm build                                   # emit dist/
pnpm preview                                 # http://127.0.0.1:4173
```

---

## Pages

| Page                  | URL state          | Responsibility                                                                                        |
|-----------------------|--------------------|-------------------------------------------------------------------------------------------------------|
| Upload                | `page = "upload"`  | Drop or pick `schema.sql`; set name, owner, compliance, locale; "Load existing specs.md" round-trip.  |
| Tables                | `page = "tables"`  | Per-table enable/row-count grid; FK summary annotations; "Configure" modal trigger.                   |
| Configure (modal)     | overlay            | Column-mapping table: Name · Type · Generator · PII · Note. FK columns auto-marked.                   |
| Review                | `page = "review"`  | Summary stats; Validate button; editable YAML preview; Save (download blob).                          |

A persistent right-pane preview is mounted on the Tables and Review pages so authors can see the YAML grow as they fill the form.

---

## Architecture

```mermaid
flowchart LR
    A["App.tsx"]:::root --> B["Stepper"]:::ui
    A --> C["Pages"]:::ui
    A --> D["Toast"]:::ui
    C --> E["Upload"]:::page
    C --> F["Tables"]:::page
    C --> G["Review"]:::page
    F --> H["ConfigureModal"]:::page
    F --> I["YamlPreview"]:::ui
    G --> I
    E -.-> S["useApp<br/><i>Zustand store</i>"]:::store
    F -.-> S
    G -.-> S
    H -.-> S
    I -.-> S
    S -.-> X["lib/api.ts<br/><i>fetch /api/*</i>"]:::process
    X -.-> Y["FastAPI backend"]:::external

    classDef root fill:#fff3e0,stroke:#f57c00,color:#e65100
    classDef ui fill:#e8f5e9,stroke:#388e3c,color:#1b5e20
    classDef page fill:#e3f2fd,stroke:#1976d2,color:#0d47a1
    classDef store fill:#f3e5f5,stroke:#7b1fa2,color:#4a148c
    classDef process fill:#f3e5f5,stroke:#7b1fa2,color:#4a148c
    classDef external fill:#fce4ec,stroke:#c2185b,color:#880e4f
```

State lives in `src/store/index.ts`. Pages are presentational and read state via `useApp(selector)`. Side effects (API calls) live in `src/lib/api.ts`. Components do not call `fetch` directly.

---

## Project structure

| Path                              | Purpose                                                              |
|-----------------------------------|----------------------------------------------------------------------|
| `package.json`                    | Dependencies (RJSF, Zustand, React 18) and dev tooling               |
| `vite.config.ts`                  | Dev/preview server config; `/api` proxy → `127.0.0.1:8000`           |
| `tsconfig.json`                   | Strict TypeScript, ES2022 target                                     |
| `tailwind.config.js`              | IBM Plex Sans + JetBrains Mono; ink/accent/ok/warn/bad palette        |
| `index.html`                      | Single-page entry; Google Fonts preconnects                          |
| `src/main.tsx`                    | React root; mounts `<App/>`                                          |
| `src/App.tsx`                     | Page router (state-based) + chrome (header, stepper, toast)          |
| `src/store/index.ts`              | Zustand store — `parsed`, `form`, `yamlPreview`, `issues`, `toast`   |
| `src/lib/api.ts`                  | Typed `fetch` wrapper for `/parse`, `/compose`, `/validate`, `/load` |
| `src/types/index.ts`              | TS mirrors of backend pydantic DTOs                                  |
| `src/pages/Upload.tsx`            | Page 1                                                               |
| `src/pages/Tables.tsx`            | Page 2 (with persistent YAML preview)                                |
| `src/pages/ConfigureModal.tsx`    | Per-table column-mapping modal                                       |
| `src/pages/Review.tsx`            | Page 3 (validate, edit YAML, save)                                   |
| `src/components/YamlPreview.tsx`  | Debounced `/compose` caller; persistent textarea                     |
| `src/components/Stepper.tsx`      | Three-step nav with keyboard reachability                            |
| `src/components/Toast.tsx`        | Auto-dismiss notification                                            |
| `src/index.css`                   | Tailwind base + component classes (`btn-*`, `card`, `pill-*`)         |

---

## Tests

End-to-end Playwright scenarios live in [`../tests/e2e/`](../tests/e2e):

```bash
cd ..
. .venv/bin/activate
python -m playwright install chromium                            # one-time
PYTHONPATH=backend:cli pytest tests/e2e --browser chromium       # 5 scenarios
```

The e2e harness boots `uvicorn` and `vite preview` as session fixtures so every test runs against fresh, real processes — no mocks. Console errors and uncaught exceptions are captured and asserted.

| Scenario file                       | What it proves                                                      |
|-------------------------------------|---------------------------------------------------------------------|
| `test_e2e_happy_path.py`            | Upload → tables → review → validate → save without console errors.  |
| `test_e2e_pattern_suggestions.py`   | `core.pii_email`, `india.phone`, FK auto are pre-selected.          |
| `test_e2e_round_trip.py`            | Generated YAML reloads byte-stably (modulo timestamp).              |
| `test_e2e_validation_errors.py`     | Bad `apiVersion` injection surfaces error with JSON Pointer path.   |
| `test_e2e_keyboard_a11y.py`         | Every Upload-page field receives focus via keyboard.                |

---

## Design choices

- **Why state-based pages, not React Router?** Three pages, no deep-linking requirement, simpler store. Adding URL routing later is a one-day diff if it becomes useful.
- **Why Zustand and not Redux?** Single store, no middleware needed, no devtools dependency. The form state plus a few UI flags fit in 150 lines.
- **Why no `@rjsf/core` form rendering yet?** The package is installed and the schema endpoint exists, but the basic-project fields (4 inputs) are hand-rolled for layout reasons. Wiring RJSF for an "advanced metadata" expander is a tracked future task — see [`../docs/BUILD_REPORT.md`](../docs/BUILD_REPORT.md) §"Known limitations".
- **Why `vite preview` for e2e and not `vite` dev?** Dev mode adds HMR overhead and racy startup; preview serves a deterministic built bundle.

Full rationale in [`../docs/DECISIONS.md`](../docs/DECISIONS.md).

---

## Vocabulary

- **`FormState`** — single source of authoring truth; mirrored in `src/types/index.ts` from the backend pydantic model.
- **YAML preview** — the textarea bound to `store.yamlPreview`; auto-recomposed when `form` changes, manually editable on the Review page.
- **Toast** — short-lived notification at bottom-right; ARIA `role="status"` for screen readers.
- **Stepper** — three-button nav at the top; aria-current="step" on the active page.

---

## Licence

Proprietary. See [`../LICENSE`](../LICENSE).
