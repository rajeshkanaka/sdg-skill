# CONTRACT-v1 — Pivot to specs.md-as-input, skills.md-as-output

> Status: proposed · Owner: rajesh · Audience: principal architecture review · Drafted 2026-04-28
>
> The pivot inverts our IO contract. Today: `schema.sql → compose → specs.md (LLM prompt)`.
> Tomorrow: `schema.sql + specs.md (domain contract) + domain pack → compose → skills.md (LLM prompt)`.
> This document is the minimum-blast-radius plan, ordered by independently-mergeable PRs.

---

## 1. What survives unchanged

| Module | File | Why it stays |
|---|---|---|
| **DDL parser** | `sdg_skill/parser/schema_parser.py` | The pivot only adds an *orthogonal* input (the contract). Schema parsing is already dialect-isolated and returns frozen dataclasses. Zero touch. |
| **Parsed types** | `sdg_skill/parser/types.py` (lines 13–161) | `Column`, `Table`, `ParsedSchema` are the lingua franca for parser→composer. The contract layer wraps them, never replaces them. |
| **Cycle-aware topo** | `ParsedSchema.topological_order_with_back_edges()` (types.py:100–161) | This is our hardest-won correctness win. The contract is a *per-column* concept; FK ordering is a *graph* concept. Independent. Zero touch. |
| **Schema hash** | `sdg_skill/parser/schema_hash.py` | Stable, canonicalises whitespace/comments. Reused verbatim. |
| **Prompt sections §0/§1/§5/§6** | `prompts/base_template.md.j2:20–86, 194–222` | The role directive, the worked budget+csv example, the failure-recovery table, the emission protocol — all of these are LLM-behavioural primitives, not domain-coupled. They render identically whether the constraints came from DDL inference or from a contract. |
| **Markdown safety filter** | `sdg_skill/composer/safe_md.py` | The prompt-injection escape rules apply to every string we render, contract-sourced or DDL-sourced. |
| **G09 well-formed validator** | `sdg_skill/validator/g09_well_formed.py` | Validates frontmatter + heading shape. Pivot adds new frontmatter keys (additive); §0–§6 names are unchanged. Minor key-list extension only. |
| **Run-id, redact, IO** | `sdg_skill/io/{run_id,redact}.py` | Cross-cutting infra. No changes. |
| **Harvester concept** (designed, not yet built) | per STATE.md §2 | The pivot reinforces the case for a deterministic harvester. Reserved for Phase 1. |

**Bottom line:** the parser package, the topo algorithm, the §0/§1/§5/§6 prompt-engineering, the IO infra, and the validator chassis all survive. The pivot lives in **three new packages** plus **two modified files**.

---

## 2. What's added

### 2.1 `sdg_skill/contract/` — the new core

Single responsibility: *load + validate + merge a specs.md YAML contract; expose a typed `Contract` dataclass*.

```
sdg_skill/contract/
├── __init__.py             # re-exports Contract, load_contract, validate_contract
├── types.py                # frozen dataclasses
├── loader.py               # YAML parse + frontmatter extract
├── schema.py               # JSON Schema (draft 2020-12) + jsonschema validation
├── merge.py                # contract ⊕ pack defaults → effective Contract
└── directives.py           # named directive registry (e.g. faker.name, range, enum_pool)
```

Key signatures:

```python
# contract/types.py
@dataclass(frozen=True)
class ColumnDirective:
    column: str                          # FQN: "table.column"
    kind: Literal["range","enum","pattern","faker","distribution","unit","null_rate"]
    params: Mapping[str, Any]            # validated against directive schema
    rationale: str | None = None

@dataclass(frozen=True)
class TableContract:
    table: str
    rows: int                            # overrides composer default
    locale: str | None = None
    currency: str | None = None
    inter_column_rules: tuple[str, ...] = ()  # free-text rules → §4 bullets

@dataclass(frozen=True)
class Contract:
    version: int                         # contract schema version
    domain: str                          # e.g. "medical", "generic"
    pack_version: str | None             # resolved from domain pack
    locale: str
    currency: str | None
    tables: Mapping[str, TableContract]
    directives: tuple[ColumnDirective, ...]
    raw_yaml: str                        # for spec_hash provenance
```

```python
# contract/loader.py
def load_contract(path: Path) -> Contract: ...
def load_contract_text(yaml_text: str) -> Contract: ...

# contract/schema.py
CONTRACT_SCHEMA: dict                    # JSON Schema dict, also written to specs/schemas/
def validate_contract(data: dict) -> list[str]: ...  # returns error list

# contract/merge.py
def merge_with_pack(contract: Contract, pack: DomainPack) -> Contract: ...
```

### 2.2 `sdg_skill/domains/` — versioned domain packs

```
sdg_skill/domains/
├── __init__.py                          # registry: name → DomainPack
├── base.py                              # DomainPack ABC + load_pack(name)
├── generic/
│   ├── pack.yaml                        # zero-config defaults (pivot Phase A)
│   └── pack.py                          # no-op validators
└── medical/                             # reference pack (Phase A)
    ├── pack.yaml                        # ICD-10 enums, dosage ranges, locale=en-US
    ├── pack.py                          # G_MED_01 ICD code shape, G_MED_02 PHI shape
    └── fixtures/
        ├── schema.sql
        ├── specs.md
        └── expected_skills.md           # snapshot for regression
```

Key signatures:

```python
# domains/base.py
@dataclass(frozen=True)
class DomainPack:
    name: str
    version: str                                  # SemVer
    defaults: Mapping[str, Any]                   # YAML-loaded
    directives: Mapping[str, Callable[..., str]]  # named directive → renderer
    validators: tuple[DomainValidator, ...]       # see §7

def load_pack(name: str) -> DomainPack: ...
def list_packs() -> list[str]: ...
```

### 2.3 `sdg_skill/scaffold/` — `init` command implementation

Single responsibility: *given a schema.sql, write a starter specs.md the dev can fill in*.

```
sdg_skill/scaffold/
├── __init__.py
├── starter.py                           # ParsedSchema + DomainPack → starter YAML text
└── templates/
    └── starter.md.j2                    # YAML frontmatter + per-table stub
```

Signature: `def render_starter(schema: ParsedSchema, pack: DomainPack) -> str`.

### 2.4 New CLI verbs (in existing `sdg_skill/cli.py`)

- `sdg-skill init <schema.sql> [--domain medical] [--out specs.md]` — uses scaffold.
- `sdg-skill validate-spec <specs.md> [--schema schema.sql]` — uses contract.loader + contract.schema; if `--schema` given, also cross-checks every directive's column FQN against parsed schema.
- `compose` gains `--spec specs.md` and `--domain <name>` flags (additive).

### 2.5 `specs/schemas/contract.schema.json`

The JSON Schema for the authored `specs.md` YAML envelope/body. Lives next to `validation-report.schema.json` etc. so CI's existing JSON-Schema lint covers it.

---

## 3. What's modified

### 3.1 `sdg_skill/composer/compose.py` (~165 LOC today)

Diff sketch:

```diff
- def compose(schema: ParsedSchema, raw_sql: str, *, skill_name=None, ..., row_counts=None) -> tuple[str, dict]:
+ def compose(
+     schema: ParsedSchema,
+     raw_sql: str,
+     *,
+     contract: Contract | None = None,        # NEW. None ⇒ generic-zero-config (back-compat)
+     pack: DomainPack | None = None,          # NEW. resolved from contract.domain or "generic"
+     skill_name=None, description=None, version=1, now=None,
+     row_counts: dict[str,int] | None = None, # honoured only if contract is None
+ ) -> tuple[str, dict]:
```

- Lines 94 (`counts = row_counts or _default_row_counts(schema)`) → if `contract` provided, take per-table rows from `contract.tables[name].rows`, fall back to `_default_row_counts` only for tables the contract omits.
- New step before `template.render(...)`: build `compiled_directives: dict[str, list[str]]` keyed by `(table, column)` → list of human-readable bullets the template renders into a new **§3a Per-column directives** subsection of each table.
- New step: `domain_rules: list[str]` from `pack.defaults["domain_rules"]` and `contract.tables[*].inter_column_rules`, rendered into §4 as additional bullets after rule 10.
- `meta` dict gains: `spec_hash` (now hash of *input* specs.md, not output), `skills_hash` (sha256 of rendered output), `pack_name`, `pack_version`, `contract_version`.

### 3.2 `prompts/base_template.md.j2` (222 lines today)

- Frontmatter (lines 1–11): add `domain`, `pack_version`, `contract_version`, `spec_hash`, `skills_hash` (skills_hash is a placeholder that compose.py post-substitutes after rendering, since the hash depends on the rendered text).
- §3 (line 87+): inside the per-table loop, after the columns table, render a new sub-block `**Generation directives:**` listing `compiled_directives[(table, col)]` bullets. If empty, skip (back-compat with generic zero-config).
- §4 (line 155+): after rule 10, render `{% for rule in domain_rules %}- {{ rule | safe_md }}\n{% endfor %}`.
- §0 wording (line 22): replace "schema in §3" with "schema and contract in §3" — one-line change.

Every other section (§1, §2, §5, §6) is byte-identical.

### 3.3 `sdg_skill/cli.py`

- `compose` adds `--spec PATH` and `--domain TEXT` options. When `--spec` absent, behaviour is exactly today's (loads `domain="generic"` pack with empty directives — output is byte-identical to current specs.md modulo new frontmatter keys, which is why we add a `--legacy-output-name` flag in Phase A).
- `compose` writes to `out/skills.md` by default in Phase B; in Phase A keeps writing `specs.md` for back-compat (see §4).
- New commands: `init`, `validate-spec`. Stub-then-implement so `--help` shows them as Phase A lands.
- `compose_meta.json` schema gains `pack_name`, `pack_version`, `contract_version`, `skills_hash`. Existing keys preserved.

### 3.4 `sdg_skill/validator/g09_well_formed.py`

- Extend `REQUIRED_FRONTMATTER_KEYS` (lines 16–26) to add `domain`, `pack_version`, `contract_version`, `spec_hash`, `skills_hash` — but **gate behind `prompt_template_version >= 2`** so today's specs.md (template v1) still validates. Two-line conditional in `check()`.
- No heading changes. §0–§6 names unchanged.

---

## 4. Phase A / B / C task breakdown

Continuing from T34+ (last live ID per TASKS.md is T48, but T34a–T48 are Phase 1/2 placeholders untouched by this pivot).

### Phase A — additive, ships first, zero breakage (target: 4–5 days, 1 engineer)

| ID | Task | Files | Acceptance | Deps |
|---|---|---|---|---|
| **T49** | Tests for `sdg_skill/contract/loader.py` (load valid YAML, reject malformed, surface line-numbered errors) | `tests/test_contract_loader.py` | 8 tests; pytest green | — |
| **T50** | Implement `contract/types.py` + `contract/loader.py` | new files | T49 green | T49 |
| **T51** | Author `specs/schemas/contract.schema.json` (Draft 2020-12); CI's existing schema-lint covers it | `specs/schemas/contract.schema.json` | `python -c "import json; json.load(...)"` exits 0; positive sample validates | — |
| **T52** | Tests for `contract/schema.py` (validate against JSON Schema; column FQN cross-check) | `tests/test_contract_schema.py` | 6 tests | T50, T51 |
| **T53** | Implement `contract/schema.py` + `contract/merge.py` | new files | T52 green | T52 |
| **T54** | Tests + impl `domains/base.py` + `domains/generic/` (zero-config pack, no directives, no validators) | `sdg_skill/domains/`, `tests/test_domains.py` | `load_pack("generic")` returns valid pack; pack version recorded | T53 |
| **T55** | Modify `composer/compose.py` to accept optional `Contract` + `DomainPack`. **When both are None, output is byte-identical to T34 (regression-locked)** | `compose.py`, `tests/test_composer.py` (lock golden) | All 65 existing tests still green; new `test_compose_with_contract` adds ≥ 5 cases | T54 |
| **T56** | Modify `prompts/base_template.md.j2` to render directives (only when present) and pack rules (only when present) | `base_template.md.j2`, `tests/test_composer.py` | Empty contract ⇒ no `**Generation directives:**` block; populated contract ⇒ block appears with bullets | T55 |
| **T57** | Extend G09 with `prompt_template_version >= 2` gated keys | `g09_well_formed.py`, `tests/test_g09_well_formed.py` | Old fixtures pass; new v2 fixtures require new keys | T55 |
| **T58** | Add CLI `--spec` + `--domain` flags to `compose`; preserve current default behaviour (no spec → generic pack, no directives, output filename unchanged) | `cli.py`, `tests/test_cli.py` | `sdg-skill compose schema.sql` (no flags) still emits `specs.md` byte-equivalent to T34 | T55–T57 |
| **T59** | Implement `sdg_skill/scaffold/starter.py` + `sdg-skill init` CLI command | new package, `cli.py`, `tests/test_scaffold.py` | `sdg-skill init schema.sql --out specs.md` writes a YAML stub; round-trip: `compose schema.sql --spec specs.md` succeeds | T58 |
| **T60** | Implement `sdg-skill validate-spec` CLI command | `cli.py`, `tests/test_validate_spec.py` | Returns exit 0 on valid, exit 2 on invalid with line numbers; cross-checks column FQNs when `--schema` given | T58 |
| **T61** | Build `domains/medical/` end-to-end reference pack: pack.yaml + pack.py + 1 schema fixture + 1 specs.md fixture + expected_skills.md snapshot test | `sdg_skill/domains/medical/`, `tests/test_domain_medical.py` | `compose --domain medical --spec medical_specs.md medical_schema.sql` produces snapshot-equivalent skills.md | T59, T60 |
| **T62** | Update STATE.md + TASKS.md + docs/decisions.md (ADR-004 contract pivot, ADR-005 domain pack mechanism) | governance docs | Files updated; commit `T49–T62: contract pivot Phase A` | T49–T61 |

**Phase A success criterion:** today's `sdg-skill compose schema.sql --out specs.md` flow is **byte-identical** to T34. The new flow `sdg-skill compose schema.sql --spec specs.md --domain medical` works end-to-end with the medical pack. The milestone demo tomorrow ships untouched.

### Phase B — rename specs.md→skills.md, deprecate alias (1 day, +1 week after Phase A)

| ID | Task | Risk |
|---|---|---|
| **T63** | Default output filename in `compose` becomes `skills.md`. Add `--legacy-output-name` flag for one release; emit `[deprecated]` warn if used | low — flag-gated |
| **T64** | Rename internal var `specs_md_text` → `skills_md_text` in compose.py + tests; no behavioural change | trivial |
| **T65** | Update README, STATE.md, PLAN.md, docs/decisions.md (ADR-006: skills.md is the canonical artefact name) | docs only |
| **T66** | Bump `prompt_template_version` to 2; G09 enforces the new frontmatter keys for v2 | low — back-compat for v1 retained |

### Phase C — additional packs (rolling, Phase 1 timeline)

| ID | Pack | Reference fixture |
|---|---|---|
| **T67** | `trading/` — instrument/ticker enums, price ranges, ISO 4217 currencies | `examples/schemas/trading_book.sql` |
| **T68** | `banking/` — IBAN/SWIFT shapes, account-type enums, AML status | `examples/schemas/banking_core.sql` |
| **T69** | `real-estate/` — postcode locales, sqft/m² units, listing-status enums | `examples/schemas/real_estate.sql` |
| **T70** | `image/` — MIME types, dimension ranges, EXIF directive set | `examples/schemas/image_catalog.sql` |

Each pack is one PR, ~150–250 LOC + fixtures. Independently mergeable.

---

## 5. Risk matrix

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| **R1** | Phase A composer change subtly breaks today's byte-identical output → milestone demo breaks | medium | critical | T55 acceptance gate is a **golden-file regression** of the current `specs.md` output for all 3 example schemas (toy/library/delta_astra). PR cannot merge if the golden diff is non-empty when `contract=None, pack=generic`. CI enforces. |
| **R2** | JSON Schema for specs.md is over-prescribed → blocks legitimate domain use cases | medium | high | Start with a *permissive* base schema (`additionalProperties: true` for directive `params`, free-form string for `inter_column_rules`). Tighten only after 2+ domain packs ship. |
| **R3** | Domain pack registry collides with G09 et al. validator naming (G_MED_01 vs G09) | low | medium | See §7. Domain validators live under `sdg_skill/domains/<pack>/pack.py` with prefix `G_<PACK>_<NN>`. Top-level `validator/` keeps G01–G10. The two namespaces never overlap. |
| **R4** | One-engineer team, 4–5 days for Phase A is tight | high | high | Phase A is **strictly additive**. If T59/T60 (init/validate-spec CLI) slip, T55–T58 alone are shippable as "spec is loadable, composer accepts it" — init/validate-spec land in a follow-up PR. The medical pack (T61) can also slip; without it, the contract is real but unproven. |
| **R5** | Provenance hash chain confuses users (schema_hash vs spec_hash vs skills_hash) | medium | low | Document explicitly in skills.md frontmatter comments + `compose_meta.json` schema. Add one-paragraph note to README. (See §7.) |

---

## 6. Test plan

### Per-phase additions

**Phase A** (target: ≥ 35 new tests, all green; existing 65 untouched):

- `tests/test_contract_loader.py` — 8 tests: valid YAML, missing version, malformed YAML, unknown directive kind, column FQN with bad table, pack-defaulted fields populate, raw_yaml round-trip, locale fallback.
- `tests/test_contract_schema.py` — 6 tests: positive sample, missing required key, additional property warning, directive params type-check, version drift, schema lint via jsonschema.
- `tests/test_domains.py` — 5 tests: load generic, load medical, version present, validators discoverable, unknown pack raises.
- `tests/test_composer.py` (additions) — 5+ tests: contract-driven row count, directives render in §3, pack rules render in §4, generic-zero-config golden lock, medical pack snapshot.
- `tests/test_g09_well_formed.py` (additions) — 3 tests: v1 fixture (no new keys) passes, v2 fixture (with new keys) passes, v2 fixture missing `pack_version` fails.
- `tests/test_cli.py` (additions) — 5 tests: `compose --spec --domain`, `init`, `validate-spec` valid, `validate-spec` invalid, back-compat `compose schema.sql`.
- `tests/test_scaffold.py` — 4 tests: starter renders, round-trip `init` then `compose --spec`, FK columns get `references` directive stub, enum columns get `enum_pool` directive stub.
- `tests/test_domain_medical.py` — 3 tests: pack loads, snapshot match against `expected_skills.md`, G_MED_01 ICD-shape validator catches invalid input.

**Phase B**: 4 tests for filename rename + deprecation warning + v2 frontmatter enforcement.

**Phase C**: each pack adds 3–5 tests (pack loads, snapshot, validators).

### Fixture pattern for domain packs

```
sdg_skill/domains/<pack>/fixtures/
├── schema.sql              # canonical schema for the domain
├── specs.md                # filled-in contract example
└── expected_skills.md      # snapshot — the rendered skills.md
```

Test pattern (one assertion per pack):

```python
def test_pack_snapshot(<pack>_fixtures):
    schema_sql = (<pack>_fixtures / "schema.sql").read_text()
    spec = load_contract(<pack>_fixtures / "specs.md")
    pack = load_pack("<pack>")
    parsed = parse_schema(schema_sql)
    actual, _ = compose(parsed, schema_sql, contract=spec, pack=pack, now=FROZEN)
    expected = (<pack>_fixtures / "expected_skills.md").read_text()
    assert actual == expected   # byte-equal; refresh via REGEN=1 env var
```

A `REGEN=1 pytest tests/test_domain_<pack>.py` hatch lets the engineer regenerate the snapshot when they intentionally evolve the prompt template. Without that env, snapshot mismatches fail the build.

---

## 7. Provenance flow

Every field, where it's computed, where it's serialised:

| Field | Computed in | Serialised to | Notes |
|---|---|---|---|
| `schema_hash` | `parser/schema_hash.py:schema_hash(raw_sql)` | skills.md frontmatter, compose_meta.json | unchanged from today |
| `spec_hash` | `contract/loader.py` after YAML normalisation: `sha256(canonical_yaml_bytes)` | skills.md frontmatter, compose_meta.json | **new semantics** — was hash of *output*, now hash of *input contract* |
| `skills_hash` | `composer/compose.py` two-pass: render with placeholder `__SKILLS_HASH__`, sha256 the result, str-replace placeholder | skills.md frontmatter, compose_meta.json | **new** — replaces the old `spec_hash` self-hash. Computed last because it depends on every other frontmatter value. |
| `pack_name` + `pack_version` | `domains/base.py:DomainPack.{name,version}` | skills.md frontmatter, compose_meta.json | from `pack.yaml` |
| `contract_version` | `contract/types.py:Contract.version` | skills.md frontmatter, compose_meta.json | from specs.md frontmatter |
| `model` | the LLM client at generate-time (Phase 1, T30) | provenance.json | unchanged from today |
| `run_id` | `io/run_id.py:generate()` at CLI entry | runs/<run_id>/ directory + provenance.json | unchanged from today |

**Two-pass `skills_hash` rationale**: the hash is a self-reference and must be deterministic. The Jinja template emits `skills_hash: __SKILLS_HASH__`; compose.py computes `sha256` of the rendered text, then `out.replace("__SKILLS_HASH__", actual_hash)`. Atomic, deterministic, no cycles.

---

## 8. Open questions to escalate

1. **Per-column directive vocabulary lock.** The eight kinds (`range`, `enum`, `pattern`, `faker`, `distribution`, `unit`, `null_rate`, plus a future `references_pool`) need sign-off on naming and parameter shapes before Phase A T49 lands. Renaming after a domain pack ships is expensive.

2. **Inter-column rules format.** Free-text strings rendered as §4 bullets is the simplest cut. A structured DSL (e.g. `{when: "amount > 1000", then: "approved_by IS NOT NULL"}`) is principled but doubles the JSON Schema complexity. **Recommendation**: ship free-text in Phase A, add structured DSL in Phase C if user demand emerges.

3. **Domain validator registration mechanism.** Two options:
   - (a) Entry-point-style: each pack's `pack.py` exposes `VALIDATORS = (...)`, loaded eagerly when pack registers.
   - (b) Decorator + module scan: `@register_validator("G_MED_01")` decorators on functions, scan at `load_pack`.
   **Recommendation**: (a). Explicit beats implicit, no import-side-effects, easy to test.

4. **Contract-pack precedence on conflicts.** If both contract and pack define a directive for `patients.dob`, which wins? **Recommendation**: contract overrides pack (user-authored beats pack-default). Document in ADR-005.

5. **Backward-compat horizon for `specs.md`-as-output.** STATE.md says "one week". Phase B (T63–T66) renames in week +1, deprecates in week +2, removes in week +4. Confirm whether `--legacy-output-name` should survive longer.

6. **Should `init` introspect the schema for FK pools?** A starter specs.md could pre-populate `references_pool` directives for FK columns. Higher onboarding magic, but couples scaffold to parser internals more tightly. **Recommendation**: yes for FKs and enums (already in ParsedSchema), no for everything else (no inference).

7. **Excalidraw diagram.** STATE.md notes the flow diagram is mid-iteration. The pivot adds a "Contract" zone left of the parser and renames the right-hand "specs.md HERO" to "skills.md HERO". Update once Phase A T55 lands.

---

## Appendix A — File inventory delta

| Path | Status | LOC est. |
|---|---|---|
| `sdg_skill/contract/__init__.py` | NEW | 10 |
| `sdg_skill/contract/types.py` | NEW | 60 |
| `sdg_skill/contract/loader.py` | NEW | 90 |
| `sdg_skill/contract/schema.py` | NEW | 70 |
| `sdg_skill/contract/merge.py` | NEW | 60 |
| `sdg_skill/contract/directives.py` | NEW | 120 |
| `sdg_skill/domains/__init__.py` | NEW | 20 |
| `sdg_skill/domains/base.py` | NEW | 80 |
| `sdg_skill/domains/generic/{pack.yaml,pack.py}` | NEW | 30 |
| `sdg_skill/domains/medical/{pack.yaml,pack.py,fixtures/*}` | NEW | 250 |
| `sdg_skill/scaffold/{starter.py,templates/starter.md.j2}` | NEW | 140 |
| `specs/schemas/contract.schema.json` | NEW | 200 |
| `sdg_skill/composer/compose.py` | MODIFIED | +60 |
| `prompts/base_template.md.j2` | MODIFIED | +30 |
| `sdg_skill/validator/g09_well_formed.py` | MODIFIED | +15 |
| `sdg_skill/cli.py` | MODIFIED | +120 |
| `tests/test_contract_*.py` + `tests/test_domain_*.py` + `tests/test_scaffold.py` | NEW | 600 |

**Total Phase A delta: ~2155 LOC across ~15 files. Phase B: ~50 LOC. Each Phase C pack: ~250 LOC.**
