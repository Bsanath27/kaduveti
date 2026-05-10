# Architecture Research

**Domain:** Personal-scale geospatial analytics workbench — temporal Sentinel-2 ingest + composite agronomic metrics + static-HTML dashboard, no backend server, no DB
**Researched:** 2026-05-10
**Confidence:** HIGH (extends an already-mapped codebase; recommendations validated against existing patterns plus current S2 cloud-masking and browser-data-loading practice)

---

## Executive Summary

The existing codebase is already a textbook **file-system-as-message-bus linear ETL with self-contained static artefacts**. The three new axes (temporal ingest / UI unification / composite metrics) do **not** justify a new architecture — they justify *three precise extensions* of the existing one:

1. **Temporal Sentinel-2** is a **new fetch + analytics stage pair**, not a parallel pipeline. It slots in as `07b_fetch_temporal_s2.py` (extends the cache that `07_fetch_timeseries.py` already wrote) plus a new `10b_compute_temporal_metrics.py`. Cloud masking is SCL-band-first with optional `s2cloudless` upgrade; the cache key remains `YYYY-MM-DD.json` per scene rather than `YYYY-MM.json` per month-composite.
2. **Multi-date NDVI persistence** uses **per-scene JSON in `data/processed/scenes/` plus a single rolled-up Parquet (`data/processed/ndvi_temporal.parquet`)**. JSON is the durable cache (resumable, human-debuggable, fits the existing per-month cache convention); Parquet is the consumption format read by analytics scripts and shipped (subset) into the dashboard. **Not SQLite** — SQLite is OLTP-shaped, the workload is OLAP-shaped, and SQLite WASM in the browser would re-introduce load complexity that base64-embedded JSON solves for free at this scale.
3. **Composite metrics** are computed **server-side in Python**, baked into JSON, and embedded in the dashboard. JS at render-time only handles the drill-down view (showing inputs and which rules fired). This is the only choice consistent with `METRIC-04`'s unit-test requirement and the project's "every metric traces back to a rule" core value.

The dashboard becomes a **single-shell HTML** with a route-key URL (`#today`, `#temporal`, `#blocks/<id>`, `#health/<metric>`) reading from a single embedded `state` JSON object. The design system lives as a **plain CSS file at `assets/css/tokens.css`** — included literally by both `outputs/dashboard.html` (via `<link>` or build-time inline) and `templates/health_card.html` (via Jinja `{% include %}` of the file's contents). No Node, no PostCSS — Python's `Path.read_text()` is the build tool.

**The hard architectural rules are unchanged:** numbered scripts, JSON between stages, base64-inlined images, graceful degradation on network failure, bilingual end-to-end. The new layers extend; they do not replace.

---

## Standard Architecture (Target State)

### System Overview

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Layer 0 — External Data Sources                      │
│  Earth Search STAC │ Open-Meteo │ NASA POWER │ ISRIC │ (s2cloudless)  │
└────────────────────────────────┬─────────────────────────────────────┘
                                 │ HTTP / pystac-client
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│              Layer 1 — Ingest & Validation (UNCHANGED)                │
│  01_validate.py · validate_i18n.py · ingest_editor_geojson.py         │
└────────────────────────────────┬─────────────────────────────────────┘
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│              Layer 2 — Geospatial Core (UNCHANGED)                    │
│  02_compute_areas · 03_make_folium_map · 04_pixel_analysis ·          │
│  05_make_pdf_map · 06_env_profile                                     │
└────────────────────────────────┬─────────────────────────────────────┘
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│      Layer 3 — Time-Series & Analytics (EXTENDED, two new scripts)    │
│  07_fetch_timeseries.py        → data/processed/monthly/YYYY-MM.json  │
│  ┌─ NEW ────────────────────────────────────────────────────────┐    │
│  │ 07b_fetch_temporal_s2.py    → data/processed/scenes/YYYY-MM-DD.json│
│  │                              data/processed/ndvi_temporal.parquet │
│  │                              (cloud-masked per-scene NDVI/NDWI)   │
│  └────────────────────────────────────────────────────────────────┘  │
│  09_fetch_climate_daily.py     → data/climate/daily_YYYY.csv          │
│  10_compute_ndvi_analytics.py  → ndvi_analytics.json (LEGACY KEPT)    │
│  ┌─ NEW ────────────────────────────────────────────────────────┐    │
│  │ 10b_compute_temporal_metrics.py → trajectories.json,          │    │
│  │     anomalies.json, neighbor_temporal.json                    │    │
│  └────────────────────────────────────────────────────────────────┘  │
│  11_count_trees.py · 12_neighbor_benchmark.py                         │
└────────────────────────────────┬─────────────────────────────────────┘
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│      Layer 4 — Rules + Composite Metrics (RULES UNCHANGED, NEW LAYER) │
│  13_run_rules_engine.py + rules/*.yaml → actions.json                 │
│  ┌─ NEW ────────────────────────────────────────────────────────┐    │
│  │ 13b_compute_composite_metrics.py + metrics/*.yaml             │    │
│  │     → composite_metrics.json (PHI, Water Status, Yield Outlook)│    │
│  │     each block: { score, inputs, rules_fired, formula_id }    │    │
│  └────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────┬─────────────────────────────────────┘
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│      Layer 5 — Presentation (UNIFIED SHELL, SHARED TOKENS)            │
│  ┌─ Shared design system ──────────────────────────────────────┐     │
│  │ assets/css/tokens.css   — :root vars, font @font-face        │     │
│  │ assets/css/components.css — card, badge, score, drill-down  │     │
│  │ assets/i18n/{en,ta}.json (mirror of i18n/, copied at build) │     │
│  └──────────────────────────────────────────────────────────────┘     │
│  15_build_dashboard_v3.py → outputs/dashboard.html (single shell)     │
│       routes: #today · #temporal · #blocks/<id> · #health/<metric>    │
│       state:  embedded JSON (actions, composite, trajectories)         │
│  14_generate_health_pdf.py + templates/health_card.{html,css}         │
│       includes assets/css/tokens.css inline at render time            │
└────────────────────────────────┬─────────────────────────────────────┘
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│      Layer 6 — Local Serve (UNCHANGED)                                │
│  scripts/run_app.py — http.server :8090                                │
└──────────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Implementation |
|-----------|----------------|----------------|
| `07b_fetch_temporal_s2.py` | Pull every cloud-acceptable Sentinel-2 scene over the growing season, run SCL mask, compute per-block NDVI/NDWI per scene, cache as JSON, roll up to Parquet | pystac-client (Earth Search STAC) + rasterio windowed reads + numpy SCL masking + pyarrow.parquet |
| `10b_compute_temporal_metrics.py` | Build per-block trajectories, run anomaly detection, harmonic gap-fill, compare against neighbour annulus over time | pandas + scipy (`signal`, `interpolate`) reading `ndvi_temporal.parquet` |
| `13b_compute_composite_metrics.py` | Apply formula YAMLs (`metrics/*.yaml`) to combine NDVI, NDWI, anomaly count, soil, rainfall, ET, neighbour delta into PHI / Water Status / Yield Outlook with explainable input list and fired rule IDs | Python; reuses rule-engine YAML loader; emits JSON keyed by block_id and metric_id |
| `assets/css/tokens.css` | Single source of truth for `:root` design tokens (colors, spacing, typography scale, status colors) — used by dashboard *and* health-card PDF | Hand-written CSS, no preprocessor |
| `assets/css/components.css` | Reusable component classes: `.score-card`, `.score-badge`, `.drilldown-panel`, `.lang-toggle`, `.route-link[aria-current]` | Hand-written CSS |
| `15_build_dashboard_v3.py` | Assemble unified shell; route stub renders all panes hidden; embed state JSON; inline `tokens.css` + `components.css` (or `<link>` if hosting allows); inline base64 thumbnails | Python string assembly (consistent with v2's pattern at `scripts/15_build_dashboard_v2.py:24`) |
| Dashboard runtime JS | Hash-route handler, `t(key)` i18n lookup, lang toggle (mutates `<html lang>` and re-renders), drill-down opener (no metric *computation* — only presentation of pre-computed inputs/rules) | Plain JS, no framework, no build step |
| `templates/health_card.html` | Renders the same composite scores into an A4-portrait WeasyPrint PDF; pulls colors from the same `tokens.css` via Jinja `{% include 'tokens.css' %}` block in the `<style>` head | Jinja2 + WeasyPrint (already in stack) |

---

## Where Temporal Sentinel-2 Slots Into the 15-Script Pipeline

**Answer: a new stage in Layer 3, NOT a parallel branch, NOT an extension of `07_fetch_timeseries.py`.**

Three reasons against the alternatives:

| Option | Why rejected |
|--------|--------------|
| Extend `07_fetch_timeseries.py` to do per-scene fetches | `07_` is monthly-composite shaped; per-scene cache key is `YYYY-MM-DD`, not `YYYY-MM`. Mixing the two schemas inside one cache directory breaks the consumer filter `m.get("status") == "ok"` documented in `.planning/codebase/ARCHITECTURE.md`. Keep `07_` for monthly composites (still useful for the dashboard "history strip"); add `07b_` for scene-grain. |
| Parallel branch outside the numbered convention | Violates the load-bearing "numbered execution-order index" convention from `STRUCTURE.md`. New developers (and `make`) lose the dependency-order guarantee. |
| New top-level pipeline (`temporal/`) | YAGNI. Same data sources (Earth Search STAC), same downstream consumer (rules engine + dashboard). One pipeline, two stages. |

**Numbering scheme:** Use `NNb_` (e.g. `07b_`, `10b_`, `13b_`) to mark "additive sibling of stage NN". This is honest about ordering — `07b` runs after `07` but before `08+` — without forcing a renumber that would break every existing import path and `make` target.

**Make integration:**

```makefile
analytics: validate core
	python3 scripts/07b_fetch_temporal_s2.py
	python3 scripts/09_fetch_climate_daily.py
	python3 scripts/10_compute_ndvi_analytics.py
	python3 scripts/10b_compute_temporal_metrics.py
	python3 scripts/11_count_trees.py
	python3 scripts/12_neighbor_benchmark.py

# 07b is intentionally run by `make analytics` (not `make build`) for the same reason
# 07 is excluded from `make build`: it is long-running and network-heavy. A new
# `make temporal-fetch` alias makes the intent explicit:
temporal-fetch:
	python3 scripts/07b_fetch_temporal_s2.py --start 2025-10 --end 2026-04
```

**Cloud masking strategy (locked):**

- **Primary:** SCL-band mask. Drop SCL ∈ {3 (cloud shadow), 8 (cloud medium), 9 (cloud high), 10 (cirrus)}. Optionally also drop {1 (saturated), 11 (snow)}. This is built into every Sentinel-2 L2A scene Earth Search returns — no extra dependency.
- **Fallback / upgrade path:** `s2cloudless` cloud-probability raster, available as a STAC asset on Earth Search. Use `cloud_prob > 40` as a secondary mask only if SCL-only masking leaves visible cloud artefacts in the per-block NDVI plots (judged visually during TEMPO-05 fixture month).
- **Per-scene QA flag:** Each per-scene JSON has `cloud_pct` (% of farm area masked) and `status: ok|partial|skipped` (skipped if `cloud_pct > 60`). Downstream consumers filter with `s.get("status") in ("ok","partial")` — same pattern as the existing monthly cache.
- **Gap-fill at the *trajectory* level, not the *scene* level.** Don't fabricate data into the per-scene cache. Trajectories are produced by `10b_compute_temporal_metrics.py` using harmonic interpolation (sin/cos fit per block) to handle missing scenes — a published-best-practice approach for cloud-affected temporal NDVI. The interpolated trajectory is a derived artefact (`trajectories.json`), clearly distinct from observed scenes.

---

## Multi-Date NDVI Persistence — Format Decision

**Decision: per-scene JSON for the durable cache + Parquet for the analytical roll-up. Not SQLite.**

| Format | Role | Why |
|--------|------|-----|
| `data/processed/scenes/YYYY-MM-DD.json` | Durable per-scene cache (one file per Sentinel-2 acquisition, ~20–30 KB each) | Matches existing per-month cache idiom; resumable; human-debuggable with `cat`; partial corruption stays local to one scene; git-friendly diffs |
| `data/processed/ndvi_temporal.parquet` | Single columnar roll-up: rows = (scene_date, block_id), columns = NDVI, NDWI, cloud_pct, status, n_pixels | Compact (10× smaller than equivalent JSON), column-pruning is free in pandas, schema is enforced (catches drift early), pyarrow already a transitive dep of geopandas |
| `data/processed/trajectories.json` | Per-block harmonic-fit + observed values, ready to ship to the dashboard | Small enough to embed; matches existing dashboard data-shape conventions |

**Why not SQLite:**
- **OLAP not OLTP.** The workload is "scan all scene-block rows, compute aggregates, join to climate". That's columnar/Parquet territory. SQLite is row-oriented, optimized for transactional reads; using it here is a square-peg fit.
- **Browser side adds 400 KB WASM** ([sql.js](https://sql.js.org/)) just to query data we're already shipping inlined. Net negative for the perf budget (≤ 2 MB initial JS+CSS).
- **Concurrency we don't have.** SQLite's value is concurrent reader/writer correctness via WAL. The pipeline is single-process, single-writer. Zero benefit.
- **Diffs are unreadable.** A binary SQLite file makes "what did this commit change?" impossible. Parquet has the same issue but Parquet is a derived artefact (regeneratable), whereas SQLite would tempt becoming the source of truth.

**Why not all-JSON:**
- A 5-year temporal Sentinel-2 series at scene granularity = ~250 scenes × 7 blocks × ~10 numeric fields = ~17 K rows. JSON for the analytical roll-up balloons to ~3–5 MB and pandas reads it ~20× slower than Parquet. JSON for *individual scenes* (one file each) is fine because each file stays small.
- The dashboard never loads `ndvi_temporal.parquet` directly — `10b_` projects out a small `trajectories.json` containing only what the UI needs. Parquet is a staging format, JSON remains the wire format to the browser.

**Schema (locked):**

```python
# data/processed/ndvi_temporal.parquet
# Written by 07b_fetch_temporal_s2.py, read by 10b_compute_temporal_metrics.py

scene_date:    timestamp[ns]   # UTC acquisition time (from STAC)
block_id:      string          # matches kaduveti_farm.geojson block ids
ndvi_mean:     float32
ndvi_p10:      float32         # 10th percentile (drought tail)
ndvi_p90:      float32
ndwi_mean:     float32
cloud_pct:     float32         # % of block masked
n_valid_pixels:int32
status:        string          # ok | partial | skipped
scl_distribution: string       # JSON-encoded {scl_class: pct}
```

**Why include `scl_distribution`:** explainability. When a composite score drops, the agronomist can drill all the way to "block A had 23% of pixels classified SCL=8 (cloud medium) on 2026-04-12 — this scene was excluded from the Plant Health Index". This satisfies the "every metric traces back to a rule" core value down to the pixel-classification level.

---

## Dashboard Time-Series Loading — Bundled JSON, Not Fetch

**Decision: bundled JSON (the existing v2 pattern), with one new aggregation.**

The existing `15_build_dashboard_v2.py` embeds JSON via `<script>` blocks. For temporal data, **continue this pattern**. Three reasons:

1. **`file://` works.** The artefact is meant to be emailed and opened from a USB stick. `fetch('./trajectories.json')` fails on `file://` in Chrome (CORS). Bundled JSON works everywhere.
2. **Perf budget protected.** Bundled = single GET = single TLS handshake. Fetching 4 separate JSON files on page load on a 4G rural connection adds ~600ms just in network latency.
3. **No build complexity.** The existing pattern is already proven; introducing a fetch flow means writing a fallback (file:// can't fetch) which means we need bundled anyway. Pick one.

**Pre-computed aggregates, not raw history:**

The dashboard does NOT need every scene-day-block row (~17 K rows = ~500 KB JSON). It needs three pre-computed shapes:

| Shape | Size | Used by |
|-------|------|---------|
| `summary.json` — block × {latest, 30d_avg, season_avg, trend_slope} | ~3 KB | Today page, score cards |
| `trajectories.json` — block × {dates: [], ndvi: [], ndwi: [], anomalies: []} downsampled to weekly | ~30 KB | Temporal page (Chart.js line plots) |
| `composite_metrics.json` — block × metric × {score, inputs, rules_fired} | ~10 KB | Health page, drill-down |

These three add ~45 KB to the existing dashboard payload — well inside budget.

**One escape hatch for "I need the full history":** ship `outputs/data/ndvi_temporal.parquet` as a sibling artefact (already in the repo at `data/processed/`, just symlink or copy). Power users can fetch it from a notebook. The dashboard never references it.

---

## Composite Metrics — Python, Not JS

**Decision: Python pipeline computes scores; JS only renders. Drill-down inputs are pre-baked into JSON.**

| Compute location | Pros | Cons | Verdict |
|------------------|------|------|---------|
| **Python (server-side, baked into JSON)** | Unit-testable (`METRIC-04` requirement); reproducible; reuses existing YAML loader; same formulas drive both dashboard and health-card PDF | None at this scale | ✅ Chosen |
| JS at render-time | "Live recompute" if user tweaks a slider | No way to unit-test in Python; PDF would need a separate JS or duplicate Python; formulas drift between dashboard and PDF; no slider exists in the requirements | ❌ |
| Hybrid (JS recompute, Python primary) | Power-user demo | Doubles formula maintenance; the "explainable" promise is undermined when JS and Python disagree | ❌ |

**Explainability tradeoff articulated:**

The argument *for* JS-side computation is "users see the formula live, change inputs, see scores update". The argument *against* in this project: the user is a **non-technical Tamil-first farm owner** + **visiting agronomists who trust the math, not the slider**. The drill-down requirement (`METRIC-05`) is about *traceability*, not interactivity — "show me the inputs and which rules fired", not "let me edit the inputs". This is satisfied by pre-baked JSON containing every input value and every fired rule ID.

**Schema for `composite_metrics.json`:**

```json
{
  "computed_at": "2026-05-10T03:14:22Z",
  "formula_versions": {
    "plant_health_index": "phi_v1",
    "water_status": "ws_v1",
    "yield_outlook": "yo_v1"
  },
  "blocks": {
    "block_a": {
      "plant_health_index": {
        "score": 78,
        "band": "good",
        "formula_id": "phi_v1",
        "inputs": {
          "ndvi_30d_mean": 0.71,
          "ndwi_30d_mean": 0.42,
          "anomaly_count_30d": 1
        },
        "rules_fired": ["paddy_healthy_canopy"],
        "narrative_en": "Canopy strong, single mild anomaly on 2026-04-22.",
        "narrative_ta": "..."
      },
      "water_status": { "...": "..." },
      "yield_outlook": { "...": "..." }
    }
  }
}
```

**Formula source: YAML, not code:**

Formulas live in `metrics/*.yaml` (sibling to `rules/*.yaml`). This mirrors the rules-engine pattern — declarative, bilingual, version-pinned. Example:

```yaml
# metrics/plant_health_index.yaml
id: plant_health_index
version: phi_v1
formula:
  - { weight: 0.50, source: ndvi_30d_mean,    normalise: { min: 0.2, max: 0.85 } }
  - { weight: 0.30, source: ndwi_30d_mean,    normalise: { min: 0.0, max: 0.6  } }
  - { weight: 0.20, source: anomaly_count_30d, normalise: { invert: true, max: 5 } }
bands:
  - { min: 0,  max: 39,  key: poor,   color: --color-status-bad }
  - { min: 40, max: 69,  key: ok,     color: --color-status-warn }
  - { min: 70, max: 100, key: good,   color: --color-status-good }
narrative_en: "Composite of canopy vigour, water reflectance, and anomaly rate over 30 days."
narrative_ta: "..."
linked_rules: [paddy_healthy_canopy, paddy_anomaly_detected]
```

**Critical constraint (`METRIC-04`):** every formula YAML ships with a `tests/test_metrics.py` case that pins `phi_v1(ndvi=0.71, ndwi=0.42, anomalies=1) == 78`. Bumping a weight = bumping the version (`phi_v1` → `phi_v2`) so old health-card PDFs remain reproducible.

---

## Design System + i18n — Buildable Without Node

**Decision: `assets/css/tokens.css` + `assets/css/components.css` as plain CSS files; Python concatenates/inlines at build time. No PostCSS, no Tailwind, no Node.**

### Layout

```
assets/                          # NEW — committed, hand-written, not generated
├── css/
│   ├── tokens.css               # :root vars, font @font-face, color/spacing/type scale
│   ├── components.css           # .score-card, .drilldown, .lang-toggle, .route-link
│   └── print.css                # @media print overrides for the health card
├── fonts/                       # Self-hosted IBM Plex + Noto Sans Tamil (UI-05)
│   ├── IBMPlexSans-Regular.woff2
│   ├── IBMPlexSans-Medium.woff2
│   ├── IBMPlexMono-Regular.woff2
│   └── NotoSansTamil-Regular.woff2
└── js/
    ├── i18n.js                  # t(key) helper, lang toggle, hash-route i18n re-render
    ├── router.js                # window.onhashchange dispatcher
    └── drilldown.js             # opens the detail panel, populates from embedded state
```

### Build-time inlining (Python, no Node)

`scripts/15_build_dashboard_v3.py` reads each CSS/JS file as text and inlines:

```python
TOKENS_CSS     = (ROOT / "assets/css/tokens.css").read_text()
COMPONENTS_CSS = (ROOT / "assets/css/components.css").read_text()
PRINT_CSS      = (ROOT / "assets/css/print.css").read_text()
ROUTER_JS      = (ROOT / "assets/js/router.js").read_text()
I18N_JS        = (ROOT / "assets/js/i18n.js").read_text()
DRILLDOWN_JS   = (ROOT / "assets/js/drilldown.js").read_text()

html = f"""<!doctype html>
<html lang="en">
<head>
  <style>{TOKENS_CSS}\n{COMPONENTS_CSS}\n{PRINT_CSS}</style>
  ...
</head>
<body>
  ...
  <script>window.__STATE__ = {state_json};</script>
  <script>{I18N_JS}\n{ROUTER_JS}\n{DRILLDOWN_JS}</script>
</body>
</html>"""
```

This keeps `outputs/dashboard.html` self-contained (existing constraint) while letting the source-of-truth CSS live as **real CSS files** that an editor lints, an LLM understands, and a designer can edit without touching Python.

### Health-card PDF reuse

`templates/health_card.html` uses Jinja and WeasyPrint. Approach:

```jinja2
<style>
{% include 'assets/css/tokens.css' %}
{% include 'assets/css/print.css' %}
/* health-card-specific overrides */
.h1 { font-size: 24pt; }
</style>
```

Both the dashboard build script AND the WeasyPrint Jinja loader resolve `assets/css/tokens.css` to the same file on disk. The token contract (color named `--color-status-warn`) is identical between screen and print. Update one place, both artefacts update on next `make build`.

**Why not separate CSS files for screen vs print:**
- The whole point of a design system is single source of truth.
- Print-specific *overrides* live in `print.css`, but tokens (colors, fonts, scale) are shared.

### i18n runtime

The existing `i18n/en.json` and `i18n/ta.json` are already well-shaped. The build copies them to `assets/i18n/` (or the script inlines both into the dashboard's `__STATE__` block).

`assets/js/i18n.js` provides:
```javascript
function t(key) {
  const lang = document.documentElement.lang || 'en';
  return key.split('.').reduce((o,k) => o?.[k], window.__I18N__[lang]) ?? key;
}
function setLang(lang) {
  document.documentElement.lang = lang;
  localStorage.setItem('lang', lang);
  document.dispatchEvent(new CustomEvent('langchanged'));
}
```

Components listen for `langchanged` and re-render their text nodes. No framework needed — the entire dashboard is on the order of 10 components.

**Validation gate:** `scripts/validate_i18n.py` is already in the codebase. It blocks builds where keys diverge. Extend it to also validate `metrics/*.yaml` carries `narrative_ta` and `linked_rules` (parity with rules engine).

---

## Data-Flow Contract: Rules Engine YAMLs ↔ UI Drill-Down (METRIC-05)

This is the trickiest contract because it spans three layers (YAML → JSON → JS).

### Contract definition

When the user clicks a composite-metric score on the dashboard, the drill-down panel must show:

1. **Inputs** — every numeric value that fed the formula (with units, source, timestamp)
2. **Formula** — human-readable: "PHI = 0.5·NDVI + 0.3·NDWI + 0.2·(1 − anomalies/5)"
3. **Rules fired** — each rule's `id`, `severity`, `narrative_{lang}`, `evidence`, `priority`
4. **Lineage** — which scene dates contributed (links into the temporal trajectory chart)

### Wire format

`composite_metrics.json` (already shown above) contains everything except (4). Add a `lineage` field:

```json
"plant_health_index": {
  "score": 78,
  "inputs": { "ndvi_30d_mean": 0.71, "ndvi_30d_mean.source": "ndvi_temporal.parquet#blocks/block_a" },
  "rules_fired": ["paddy_healthy_canopy"],
  "lineage": {
    "scene_dates": ["2026-04-08", "2026-04-12", "2026-04-22", "2026-04-29"],
    "rules_evaluated": ["paddy_healthy_canopy", "paddy_drought_stress"],
    "formula_id": "phi_v1"
  }
}
```

### Build-order dependency

`13b_compute_composite_metrics.py` MUST run **after** `13_run_rules_engine.py` because it cross-references which rules fired for which block. Concretely:

1. `13_run_rules_engine.py` writes `data/processed/actions.json` (existing).
2. `13b_compute_composite_metrics.py` reads `actions.json` AND `trajectories.json` AND `metrics/*.yaml`, then writes `composite_metrics.json` with the `rules_fired` field cross-linked to action IDs.
3. `15_build_dashboard_v3.py` embeds both `actions.json` and `composite_metrics.json` into `__STATE__`.

### JS drill-down logic

```javascript
// assets/js/drilldown.js — pure presentation, zero math
function openDrilldown(block_id, metric_id) {
  const m = window.__STATE__.composite_metrics.blocks[block_id][metric_id];
  const formula = window.__STATE__.formulas[m.formula_id]; // also embedded
  const fired = m.rules_fired.map(rid =>
    window.__STATE__.actions.find(a => a.rule_id === rid)
  );
  renderInputs(m.inputs);
  renderFormula(formula);  // formula.narrative_{lang}
  renderRulesFired(fired); // bilingual
  renderTrajectoryLink(m.lineage.scene_dates);
}
```

The drill-down JS does not compute scores; it does not interpret YAML; it does not re-derive rules. It picks objects out of `__STATE__` and renders them. **The contract is "everything the UI needs lives in `composite_metrics.json`".**

---

## Recommended Project Structure (delta from current)

```
kaduveti/
├── scripts/
│   ├── 07_fetch_timeseries.py        (UNCHANGED — monthly composites stay)
│   ├── 07b_fetch_temporal_s2.py      (NEW — per-scene fetcher with SCL mask)
│   ├── 10_compute_ndvi_analytics.py  (UNCHANGED — legacy analytics)
│   ├── 10b_compute_temporal_metrics.py (NEW — trajectories, anomalies)
│   ├── 13_run_rules_engine.py        (UNCHANGED)
│   ├── 13b_compute_composite_metrics.py (NEW — PHI, Water Status, Yield Outlook)
│   ├── 15_build_dashboard_v2.py      (DEPRECATED — kept until v3 ships)
│   └── 15_build_dashboard_v3.py      (NEW — unified shell with hash routes)
├── metrics/                          (NEW — sibling to rules/)
│   ├── plant_health_index.yaml
│   ├── water_status.yaml
│   └── yield_outlook.yaml
├── tests/                            (NEW — closes the TESTING.md gap)
│   ├── test_metrics.py               (METRIC-04 — pinned input→score cases)
│   ├── test_temporal_mask.py         (TEMPO-05 — frozen fixture month)
│   └── fixtures/
│       └── 2025-11/                  (frozen Sentinel-2 SCL + B04 + B08 cube)
├── assets/                           (NEW — design system, hand-written)
│   ├── css/{tokens,components,print}.css
│   ├── fonts/                        (UI-05 — self-hosted IBM Plex + Noto Tamil)
│   └── js/{i18n,router,drilldown}.js
├── data/processed/
│   ├── scenes/YYYY-MM-DD.json        (NEW — per-scene cache)
│   ├── ndvi_temporal.parquet         (NEW — analytical roll-up)
│   ├── trajectories.json             (NEW — dashboard-ready)
│   ├── composite_metrics.json        (NEW — score + drill-down state)
│   └── monthly/, benchmark/, …       (UNCHANGED)
└── outputs/
    ├── dashboard.html                (REWRITTEN — single shell, replaces index.html + dashboard.html)
    ├── index.html                    (DELETED — collapsed into dashboard.html)
    └── health-cards/                 (UNCHANGED)
```

### Structure rationale

- **`scripts/NNb_*.py` for additive siblings:** preserves the load-bearing numbered-execution-order convention (see `STRUCTURE.md`) without renumbering existing files (which would break every import path).
- **`metrics/` parallel to `rules/`:** declarative formulas mirror declarative rules; bilingual + versioned + same loader pattern.
- **`tests/` at repo root:** matches Python convention; `pytest` discovers without config; closes the gap flagged in `.planning/codebase/TESTING.md`.
- **`assets/` separate from `outputs/`:** assets are *source*, outputs are *generated*. Source files are committed and editable; outputs are regenerated by `make build`.
- **`data/processed/scenes/`:** matches existing per-month cache idiom (`monthly/`, `benchmark/`); per-scene granularity gets its own subdir.

---

## Build-Order Dependencies (explicit)

This is the order phases of the new milestone should be tackled, with rationale:

| Order | Phase | Depends on | Why this order |
|-------|-------|------------|----------------|
| 1 | **TEMPO-01..02** (temporal fetch + cache) | — | Everything else (anomaly detection, composite metrics, temporal benchmark, drill-down lineage) reads `ndvi_temporal.parquet`. Build the data layer first. |
| 2 | **TEMPO-05** (fixture month + tests) | TEMPO-01..02 | Lock the SCL mask behaviour with frozen test data BEFORE building consumers. Catches regressions when masking logic evolves. |
| 3 | **UI-02** (design tokens) + **UI-05** (self-hosted fonts) | — | Drill-down (METRIC-05), score cards, language toggle ALL consume tokens. Build the design system before the consumers. **Parallelisable with phase 1** if researchers + UI work can split. |
| 4 | **UI-01** (unified shell) + **UI-03** (i18n toggle) | UI-02 | Shell is the container that hosts every other UI feature. i18n is wired into the shell's lang toggle. |
| 5 | **TEMPO-03..04** (anomaly + temporal benchmark) | TEMPO-01..02 | Anomaly detection needs the full per-scene cache. Temporal benchmark needs both farm + neighbour-annulus trajectories. |
| 6 | **METRIC-01..04** (composite scores + tests) | TEMPO-03..04, UI-02 | Scores read trajectories+anomalies. Score cards consume design tokens. Tests pin the formulas. |
| 7 | **METRIC-05** (drill-down UI) | METRIC-01..04, UI-01 | Drill-down panel renders `composite_metrics.json` inside the unified shell. Last in the chain. |
| 8 | **PERF-01..02** + **TEST-01** (Playwright smoke) | All UI work complete | Performance + integration testing happen against the finished shell — measuring earlier wastes effort. |

**Anti-order to avoid:** building the unified shell (UI-01) before tokens (UI-02). The shell would hard-code colors and the token migration becomes a refactor rather than a build. Always tokens → components → shell.

---

## Architectural Patterns (project-specific)

### Pattern 1: Sibling-Numbered Stage (`NNb_`)

**What:** When extending the pipeline with logic that conceptually belongs to an existing stage but has a different cache shape or run cadence, name it `NNb_*.py` rather than appending to `NN_*.py` or shifting all numbers.
**When to use:** Adding per-scene fetch alongside per-month (07b), composite metrics alongside rules (13b), v3 builder alongside v2 (15_v3 — though here we just append `_v3` to the filename for editor sort).
**Trade-offs:** + Preserves the "numbered = ordered" guarantee. + No import-path churn. − Slightly less obvious than monotonic numbering. **Net positive for a stable codebase with downstream consumers.**

### Pattern 2: JSON-on-Disk as Browser-Inline State

**What:** Pipeline writes a JSON file. Build script reads it as text and inlines into HTML via `<script>window.__STATE__ = {…};</script>`. Browser code reads `window.__STATE__`, not `fetch()`.
**When to use:** Default for every dashboard data shape. Only break the pattern if the payload exceeds ~2 MB (where parsing latency starts hurting first paint).
**Trade-offs:** + Works on `file://`, on flaky networks, in emails. + Single GET. + Obvious lineage. − Locks data to dashboard rebuild cadence (acceptable: the data only changes when the pipeline runs anyway).

### Pattern 3: YAML-as-Code for Domain Logic

**What:** Rules engine and composite metrics both load YAML, both walk JSON state, both emit JSON results. Domain logic lives as data, not Python branches.
**When to use:** Anywhere the domain needs to be inspectable by a non-engineer (agronomist reads `metrics/plant_health_index.yaml` and understands the formula). Always for things the user must trust.
**Trade-offs:** + Bilingual narrative co-located with logic. + Diff-friendly. + Testable with pinned cases. − YAML can't express conditional logic well — keep formulas linear-additive; if branching is needed, fall back to Python with a documented `formula_id`.

### Pattern 4: Tokens-as-Plain-CSS, Inlined-by-Python

**What:** Hand-written CSS files in `assets/css/`. Python `Path.read_text()` at build time concatenates them into `<style>` blocks of the dashboard and (via Jinja `{% include %}`) into the health-card PDF.
**When to use:** This project specifically — no Node tolerated, design system must be editable by humans, two output targets (HTML + PDF) need shared tokens.
**Trade-offs:** + Zero build-tool dependency. + Designers can edit. + WeasyPrint and the browser see the *same* CSS. − No nested rules / preprocessing — but plain CSS now has variables, `:has()`, container queries, `color-mix()`. We don't need a preprocessor.

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| **1 farm, 7 blocks, 5 yrs daily-S2** (current target) | Current architecture; embedded JSON; per-scene cache files. **No changes needed.** |
| **5 farms, ~50 blocks, 5 yrs** (hypothetical multi-farm extension) | Move from per-scene JSON to one DuckDB file per farm; dashboard fetches a small per-farm summary JSON; full history queryable from a notebook. **Out of scope** per `PROJECT.md` — flagged here only to confirm the architecture has a graceful exit. |
| **>50 farms** | Real backend. Architectural break — accept that the static-site contract was the right choice for personal-scale and would not have scaled regardless. |

### First bottleneck: dashboard payload size

At ~250 scenes × 7 blocks the embedded state stays under 100 KB. The first thing to break would be the **temporal trajectory plot** if Chart.js receives raw per-scene points (~1750 dots × 2 series × 2 axes). Mitigation: downsample to weekly in `10b_compute_temporal_metrics.py` *before* embedding; ship raw to Parquet only.

### Second bottleneck: thumbnail base64

Already embedded as base64 PNG. Rural 4G renders fine because total < 500 KB. If we add full-resolution per-scene thumbnails (250 of them) the dashboard balloons to 50+ MB. **Mitigation:** keep monthly thumbnails embedded; per-scene thumbnails live as separate files referenced by URL only when the user is on a real network (detected via `navigator.onLine` — graceful fallback to "image unavailable" on `file://`).

---

## Anti-Patterns (project-specific, avoid in this milestone)

### Anti-Pattern 1: Adding a backend "just for the temporal data"

**What people do:** Hit a wall trying to embed years of per-scene NDVI; reach for FastAPI + SQLite.
**Why it's wrong:** Hard constraint. Operations cost incompatible with single-farm tool. Once a server exists, every other feature creeps onto it.
**Do this instead:** Pre-aggregate in Python, ship the small projection. Power users who want raw data get the Parquet file as a sibling artefact.

### Anti-Pattern 2: Computing composite metrics in JS

**What people do:** "Make it interactive" by porting the formula to JS so users can tweak weights with sliders.
**Why it's wrong:** Formulas drift between Python (PDF) and JS (dashboard). Unit tests cover only one. Trust in scores collapses when the two disagree. The audience does not want sliders — they want one trustworthy number.
**Do this instead:** Compute once in Python, version the formula, embed score + inputs + rule lineage. JS renders. If interactivity is ever requested, build a "what-if" *page* that runs the same Python via a separately-cached precomputed grid — never live JS math.

### Anti-Pattern 3: Two CSS files for screen vs print

**What people do:** `dashboard.css` for the web dashboard, `health_card.css` for the PDF, both with hand-copied colors.
**Why it's wrong:** Token drift. Owner sees one green on the dashboard, a different green on the printed health card. The "explainable agronomy" promise erodes through visual inconsistency.
**Do this instead:** `tokens.css` shared. `print.css` overrides only what print needs (page size, font fallback, page-break rules).

### Anti-Pattern 4: Storing temporal Sentinel-2 in SQLite "for queryability"

**What people do:** Reach for SQLite because "it's a single file and queryable".
**Why it's wrong:** OLTP store for an OLAP workload. Bigger WASM in the browser. Binary diff. The actual queries (group-by-block, window-aggregate, join-to-climate) are columnar and run faster on Parquet via pandas/pyarrow than on SQLite.
**Do this instead:** Per-scene JSON for durability + Parquet for analytics. The dashboard never queries either — it consumes a small projection.

### Anti-Pattern 5: Renumbering scripts to slot temporal in "logically"

**What people do:** Rename `08_build_dashboard.py` → `09_build_dashboard.py` to make room for new temporal stages.
**Why it's wrong:** Every Make target, every doc cross-reference, every git blame breaks. The number is an identifier, not a sort key.
**Do this instead:** Use `NNb_*.py` siblings. Numbers are forever.

### Anti-Pattern 6: Fetching JSON over `fetch()` from the dashboard

**What people do:** "Modernise" by having the dashboard load `trajectories.json` via `fetch()`.
**Why it's wrong:** Breaks `file://` (Chrome blocks `fetch()` of local files). Breaks emailability. Adds a second round-trip on slow networks.
**Do this instead:** Continue inlining via `<script>window.__STATE__ = {…};</script>`. The dashboard is a self-contained artefact, not a web app.

---

## Integration Points

### External Services (UNCHANGED from existing architecture, with one addition)

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Earth Search STAC | `pystac-client` query → asset URLs → `rasterio.open()` windowed read | Already in `07_fetch_timeseries.py`; `07b` reuses the same client + auth (none) |
| s2cloudless (optional) | STAC asset on Earth Search Sentinel-2 L2A items | Add only if SCL-only masking is insufficient on the fixture month |
| Open-Meteo / NASA POWER / ISRIC | `urllib` + try/except → `None` | Established graceful-degradation pattern |
| Gemini (optional, narrative copy) | `scripts/14_generate_health_pdf.py` already integrated; `13b_compute_composite_metrics.py` MAY use it for human-readable narrative — `--no-llm` flag must work | Output must remain reproducible without the LLM |

### Internal Boundaries (the contracts)

| Boundary | Communication | Notes |
|----------|---------------|-------|
| `07b_` ↔ `10b_` | `data/processed/scenes/*.json` + `ndvi_temporal.parquet` | 07b writes both; 10b reads parquet only. JSON is for humans/debug. |
| `10b_` ↔ `13b_` | `data/processed/trajectories.json`, `anomalies.json` | Pre-aggregated, dashboard-ready shapes |
| `13_` ↔ `13b_` | `data/processed/actions.json` | 13b reads to cross-link `rules_fired` field |
| `metrics/*.yaml` ↔ `13b_` | YAML loader (reuses rules-engine pattern) | Same loader semantics — bilingual narrative, version field, linked_rules |
| `13b_` ↔ `15_v3` | `data/processed/composite_metrics.json` | Embedded into `__STATE__` |
| `assets/css/tokens.css` ↔ `15_v3` | `Path.read_text()` at build time | Inlined into `<style>` |
| `assets/css/tokens.css` ↔ `templates/health_card.html` | Jinja `{% include %}` | Same file resolved by both pipelines |
| `i18n/*.json` ↔ `15_v3` | Embedded into `__STATE__.i18n` | Same files used by `templates/health_card.html` and rules engine |

---

## Quality Gate Self-Check

- [x] **No suggestion that requires a backend server** — every recommendation respects the static-HTML constraint; alternative servers are explicitly listed as anti-patterns.
- [x] **Persistence format named explicitly** — per-scene JSON for durability + Parquet for analytical roll-up; SQLite explicitly rejected with reasoning (OLAP/OLTP mismatch, WASM bundle size, diff opacity).
- [x] **Build-order dependencies explicit** — eight-step ordered table in "Build-Order Dependencies" section; tokens before shell, fixture before consumers, rules before composite metrics.
- [x] **Trade-off articulated for "compute metric in Python vs JS"** — three-row decision table plus dedicated subsection; chosen because of `METRIC-04` unit-test requirement, single-source-of-truth between dashboard and PDF, audience profile (non-technical Tamil-first owner does not want sliders).

---

## Sources

- [Best Sentinel-2 Cloud Mask: SCL vs s2cloudless vs FMask — ClearSKY Knowledge](https://clearsky.vision/knowledge/best-sentinel-2-cloud-mask-scl-vs-s2cloudless-vs-fmask) (HIGH — independent comparison; informs SCL-primary + s2cloudless-fallback decision)
- [Dealing with Clouds in Sentinel-2 Data — Off-Nadir Delta](https://offnadir-delta.com/blog/sentinel-2-cloud-masking-techniques) (MEDIUM — practical guide; informs harmonic gap-fill at trajectory level)
- [Sentinel-2 Cloud Masking with s2cloudless — Google Earth Engine docs](https://developers.google.com/earth-engine/tutorials/community/sentinel-2-s2cloudless) (HIGH — official; informs cloud_prob threshold)
- [Cloud Masks — Sentinel Hub docs](https://docs.sentinel-hub.com/api/latest/user-guides/cloud-masks/) (HIGH — official; SCL class semantics)
- [PySTAC Decoded: A Step-by-Step Tutorial — Geodose](https://www.geodose.com/2024/02/pystac-decoded-step-by-step-tutorial.html) (MEDIUM — pystac-client patterns; consistent with existing `07_fetch_timeseries.py`)
- [Why parquet files are my preferred API for bulk open data — Robin Linacre](https://www.robinlinacre.com/parquet_api/) (MEDIUM — informs Parquet as analytical roll-up format)
- [The Best In-Browser Data Processing Framework is SQL — Quasilinear Musings](https://www.timlrx.com/blog/the-best-in-browser-data-processing-framework-is-sql/) (MEDIUM — sql.js vs DuckDB-WASM bundle-size comparison; informs decision against in-browser SQL)
- Existing project context: `.planning/codebase/ARCHITECTURE.md`, `.planning/codebase/STRUCTURE.md`, `.planning/PROJECT.md`, `.planning/INTENT.md` (HIGH — primary truth for current architecture)

---

*Architecture research for: temporal Sentinel-2 + composite-metric layer + UI unification, atop a 15-script Python pipeline + static-HTML dashboard*
*Researched: 2026-05-10*
