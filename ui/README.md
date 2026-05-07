<div align="center">

# sdg-skill — authoring web UI

**Drop a `schema.sql`. Walk three pages. Walk away with a JSON-Schema-validated `specs.md`.**

React 18 + Vite + TypeScript + Tailwind + Zustand. The primary surface for authoring data contracts. Calls a FastAPI backend over `/api/*`; everything stays on `localhost`.

[![Tests](https://img.shields.io/badge/playwright-7%20scenarios-388e3c)](../tests/e2e)
[![Stack](https://img.shields.io/badge/React-18-1976d2)](./package.json)
[![Build](https://img.shields.io/badge/bundler-Vite-7b1fa2)](./vite.config.ts)
[![License](https://img.shields.io/badge/license-Proprietary-lightgrey)](../LICENSE)

</div>

---

## What it does

Most teams that need synthetic data hand-write a faker script per project. Those scripts couple data to code, drift away from the schema, and break the moment a foreign key changes.

This UI takes a different path. Drop a database schema, fill three short forms, and download a versioned, JSON-Schema-validated YAML contract. The contract pins the schema by SHA-256, captures null behaviour and language-model directives, and lists every foreign-key column the model must not invent. The same contract drives any supported language model.

A right-pane preview shows the YAML grow as the form is filled. A validate button confirms the file is publishable before save.

---

## What it can do

- **Parse a schema in the browser.** Drag-drop a `.sql` file (PostgreSQL, MySQL, SQL Server, Oracle, SQLite, or generic ANSI). The backend returns the table list plus a SHA-256 of the bytes; the contract carries that SHA forward.
- **Suggest column generators.** A pattern catalogue maps common column names to generators (email, full name, address, currency, foreign key, primary key, audit timestamps, India-specific identifiers, healthcare codes). Low-confidence matches surface a yellow “needs review” pill.
- **Author the missingness mechanism.** A three-radio control on the Tables page picks `MCAR`, `MAR`, or `MNAR`; a default null-rate input applies it across the dataset. A per-column slider in the Configure modal overrides for individual fields.
- **Author language-model directives.** A collapsible expander on the Review page captures preferred model, token budget per row, batch size, output format (`csv` / `json` / `jsonl` / `sql_insert`), realism target, and domain voice. Foreign-key columns are auto-listed under `do_not_invent[]` so the model never fabricates parent references.
- **Validate before save.** A click runs the JSON-Schema check plus a semantic SHA-mismatch check. Errors come back with a JSON-Pointer path the UI highlights.
- **Round-trip an existing contract.** “Load existing specs.md” rehydrates the form so further edits land cleanly.

---

## Run it — step by step

Prerequisites: Python 3.11+, Node 20+, [`uv`](https://github.com/astral-sh/uv), and [`pnpm`](https://pnpm.io). All commands run from the repository root unless stated.

### 1. Install once

```bash
make install        # backend deps via uv (creates .venv at the repo root)
make ui-install     # pnpm install in ui/
```

### 2. Start the backend (terminal 1)

```bash
PYTHONPATH=backend uv run uvicorn sdg_skill_authoring.api:app --reload --port 8000
```

Smoke-check it from another shell:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok","version":"0.1.0"}
```

### 3. Start the web UI (terminal 2)

```bash
make ui-dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000` so the UI needs no extra configuration.

### 4. Walk the three pages

#### Page 1 — Upload

| Action | What happens |
|---|---|
| Drag-drop a `.sql` file onto the dropzone (or press Enter to browse) | The backend parses the DDL and returns the table list, dialect, and a SHA-256 of the file contents. A small parse summary appears (e.g. *postgresql · 16 tables · sha256 6129bc099741…*). |
| Fill **Name** (lowercase + dashes) and **Owner email** | Lands in the contract metadata. |
| Pick a **Compliance** pill (`none` / `pii` / `pci` / `hipaa`) | Compliance other than `none` flips a default `pii_invention_policy: forbid` later in the YAML. |
| Choose a **Locale** | Drives the `defaults.locale` field (e.g. `en-IN`, `en-US`). |
| Click **Next — tables →** | Moves to page 2. The button stays disabled until the schema parses. |

A second button — **Load existing specs.md** — round-trips a previously authored YAML back into the form for edits.

#### Page 2 — Tables

| Action | What happens |
|---|---|
| Toggle a table off | The table disappears from the YAML and from later steps. |
| Adjust **rows** per table | Lands as `rows: <n>` in YAML. Master tables default to 10; transactional tables default to 100. |
| Click **MCAR / MAR / MNAR** in the **Null policy** card | A `spec.null_policy` block appears in the live preview with the chosen mechanism. |
| Type a value into **default null rate** (0.00–1.00) | Adds `default_null_rate` under the same block. |
| Click **Configure** on a row | Opens a modal listing every column with a generator dropdown, a PII checkbox, and a per-column **null rate** slider. |
| Move a slider | Adds a per-column entry to `null_policy.per_column[]`. A small **clear** link removes it. |
| Click **Next — review →** | Moves to page 3. |

The right-hand pane shows the live YAML; it auto-recomposes 300 ms after each edit.

#### Page 3 — Review

| Action | What happens |
|---|---|
| Open the **LLM directives** expander | Inputs for `preferred_model`, `token_budget_per_row`, `batch_size`, `output_format`, `realism_target`, and `domain_voice`. The annotation reports how many parsed FK columns will be auto-listed under `do_not_invent[]`. |
| Click **Validate** | The backend re-validates the YAML against the JSON Schema and runs a SHA-mismatch check. A green pill appears, or a list of issues with their JSON-Pointer paths. |
| Edit the YAML directly | The textarea is editable on this page; further edits stick. |
| Click **Save to ./specs.md** | Downloads the contract to disk. |

---

## What you put in, what you get back

| Input | Output |
|---|---|
| `schema.sql` containing one or more `CREATE TABLE` statements (any of six dialects) | `specs.md` — a JSON-Schema-validated YAML `DatasetContract`, pinned to the schema's SHA-256 |
| Optional: a previous `specs.md` (via **Load existing specs.md**) | The form is rehydrated; further edits round-trip cleanly |

### Sample input (`schema.sql`)

```sql
CREATE TABLE "tblUserMaster" (
  "iPKUserMasterId"  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  "strFirstName"     VARCHAR(80)  NOT NULL,
  "strLastName"      VARCHAR(80)  NOT NULL,
  "strEmail"         VARCHAR(120) UNIQUE,
  "iFKRoleMasterId"  UUID REFERENCES "tblRoleMaster"("iPKRoleMasterId"),
  "dtCreatedDate"    TIMESTAMPTZ  DEFAULT NOW()
);
```

### Sample output (`specs.md`, abbreviated)

```yaml
# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json
apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: delta-astra-seed
  description: Synthetic dataset contract authored by sdg-skill from ./schema.sql.
  owner: team@example.com
  labels:
    compliance: pii
    generated_at: '2026-05-07T08:23:20Z'
    generator: sdg-skill-authoring/0.1.0
spec:
  schema_reference:
    path: ./schema.sql
    sha256: 6129bc099741…    # 64-hex; full value in the file
    ddl_flavor: postgresql
  defaults:
    locale: en-IN
    pii_policy: synthetic
  null_policy:
    default_null_rate: 0.05
    mechanism: MAR
    per_column:
      - table: tblUserMaster
        column: strLastName
        rate: 0.4
  llm:
    token_budget_per_row: 250
    output_format: jsonl
    content_safety:
      pii_invention_policy: forbid
    do_not_invent:
      - tblUserMaster.iFKRoleMasterId
      # … one entry per FK column, lex-sorted
    prompt_hints:
      realism_target: high
  tables:
    tblUserMaster:
      rows: 100
      columns:
        iPKUserMasterId:
          generator: core.uuid_v4
        strFirstName:
          generator: core.full_name
          pii: { is_pii: true, policy: synthetic }
        # …
  relationships:
    - kind: rows_per_parent
      child: tblUserMaster
      parent: tblRoleMaster
      mean: 5
      distribution: poisson
```

If anything is wrong — invalid SHA, unknown enum, malformed key — the validator returns a JSON-Pointer path and a human-readable message. The UI highlights the offending field.

---

## Production-style preview

The end-to-end test harness builds a static bundle and serves it via Vite's preview server:

```bash
pnpm build      # emit dist/
pnpm preview    # http://127.0.0.1:4173
```

Useful when reproducing an issue against the same artefact CI publishes.

---

## Pages and architecture

| Page | URL state | Responsibility |
|---|---|---|
| Upload | `page = "upload"` | Drop or pick `schema.sql`; basic project fields; round-trip an existing contract. |
| Tables | `page = "tables"` | Per-table enable/row-count grid; null-policy authoring; FK summary; **Configure** modal. |
| Configure (modal) | overlay | Column-mapping table: name · type · generator · PII · per-column null-rate slider. FK columns auto-marked. |
| Review | `page = "review"` | Summary stats; LLM-directives expander; **Validate** + editable YAML preview; **Save**. |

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

| Path | Purpose |
|---|---|
| `package.json`                    | Dependencies (RJSF, Zustand, React 18) and dev tooling |
| `vite.config.ts`                  | Dev/preview server config; `/api` proxy → `127.0.0.1:8000` |
| `tsconfig.json`                   | Strict TypeScript, ES2022 target |
| `tailwind.config.js`              | IBM Plex Sans + JetBrains Mono; ink/accent/ok/warn/bad palette |
| `index.html`                      | Single-page entry; Google Fonts preconnects |
| `src/main.tsx`                    | React root; mounts `<App/>` |
| `src/App.tsx`                     | Page router (state-based) + chrome (header, stepper, toast) |
| `src/store/index.ts`              | Zustand store — `parsed`, `form`, `yamlPreview`, `issues`, `toast` |
| `src/lib/api.ts`                  | Typed `fetch` wrapper for `/parse`, `/compose`, `/validate`, `/load` |
| `src/types/index.ts`              | TS mirrors of the backend pydantic DTOs |
| `src/pages/Upload.tsx`            | Page 1 |
| `src/pages/Tables.tsx`            | Page 2 (with persistent YAML preview + Null-policy card) |
| `src/pages/ConfigureModal.tsx`    | Per-table column-mapping modal (with per-column null-rate slider) |
| `src/pages/Review.tsx`            | Page 3 (validate, edit YAML, save, LLM-directives expander) |
| `src/components/YamlPreview.tsx`  | Debounced `/compose` caller; persistent textarea |
| `src/components/Stepper.tsx`      | Three-step nav with keyboard reachability |
| `src/components/Toast.tsx`        | Auto-dismiss notification |
| `src/index.css`                   | Tailwind base + component classes (`btn-*`, `card`, `pill-*`) |

---

## Tests

End-to-end Playwright scenarios live in [`../tests/e2e/`](../tests/e2e):

```bash
cd ..
. .venv/bin/activate
python -m playwright install chromium                          # one-time
PYTHONPATH=backend:cli pytest tests/e2e --browser chromium     # 7 scenarios
```

The harness boots `uvicorn` and `vite preview` as session fixtures so every test runs against fresh, real processes — no mocks. Console errors and uncaught exceptions are captured and asserted.

| Scenario file                       | What it proves                                                       |
|-------------------------------------|----------------------------------------------------------------------|
| `test_e2e_happy_path.py`            | Upload → tables → review → validate → save without console errors.   |
| `test_e2e_pattern_suggestions.py`   | `core.pii_email`, `india.phone`, FK auto are pre-selected.           |
| `test_e2e_round_trip.py`            | Generated YAML reloads byte-stably (modulo timestamp).               |
| `test_e2e_validation_errors.py`     | Bad `apiVersion` injection surfaces error with JSON Pointer path.    |
| `test_e2e_keyboard_a11y.py`         | Every Upload-page field receives focus via keyboard.                 |
| `test_e2e_null_policy.py`           | MCAR/MAR/MNAR + per-column slider land in the YAML and validate.     |
| `test_e2e_llm_directives.py`        | LLM expander writes token budget + output format + auto FK list.     |

---

## Design choices

- **Why state-based pages, not React Router?** Three pages, no deep-linking requirement, simpler store. Adding URL routing later is a one-day diff.
- **Why Zustand and not Redux?** Single store, no middleware, no devtools dependency. The form state plus a few UI flags fit in 150 lines.
- **Why no `@rjsf/core` form rendering yet?** The package is installed and the schema endpoint exists, but the basic-project fields are hand-rolled for layout reasons. Wiring RJSF for an “advanced metadata” expander is tracked.
- **Why `vite preview` for e2e and not `vite` dev?** Dev mode adds HMR overhead and racy startup; preview serves a deterministic built bundle.

Full rationale in [`../docs/decisions.md`](../docs/decisions.md).

---

## Vocabulary

- **`FormState`** — single source of authoring truth; mirrored in `src/types/index.ts` from the backend pydantic model.
- **YAML preview** — the textarea bound to `store.yamlPreview`; auto-recomposed when `form` changes, manually editable on the Review page.
- **Toast** — short-lived notification at bottom-right; ARIA `role="status"` for screen readers.
- **Stepper** — three-button nav at the top; `aria-current="step"` on the active page.

---

## Licence

Proprietary. See [`../LICENSE`](../LICENSE).
