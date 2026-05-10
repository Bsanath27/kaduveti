<!-- refreshed: 2026-05-10 -->
# Architecture

**Analysis Date:** 2026-05-10

## System Overview

```text
┌─────────────────────────────────────────────────────────────┐
│                  External Data Sources                       │
│  Open-Meteo │ NASA POWER │ ISRIC SoilGrids │ Earth Search    │
│       (forecast, climate, soil, Sentinel-2 STAC)             │
└────────────────────────┬────────────────────────────────────┘
                         │ (HTTP fetch via urllib / pystac-client)
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              Layer 1 — Ingest & Validation                   │
│  `scripts/01_validate.py`  `scripts/ingest_editor_geojson.py`│
│  `scripts/validate_i18n.py`  `scripts/config.py`             │
│        in: data/raw/*.geojson, .env, i18n/*.json             │
│        out: outputs/validation_report.md                     │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│         Layer 2 — Geospatial Core (areas, maps, env)         │
│  `02_compute_areas.py` → data/processed/kaduveti_farm.geojson│
│  `03_make_folium_map.py` → outputs/kaduveti_map.html         │
│  `04_pixel_analysis.py`  → outputs/ndvi_*.png + ndvi_stats   │
│  `05_make_pdf_map.py`    → outputs/kaduveti_farm_map.pdf     │
│  `06_env_profile.py`     → outputs/env_profile.json + .md    │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│         Layer 3 — Time-Series & Analytics Fetchers           │
│  `07_fetch_timeseries.py` → data/processed/monthly/*.json    │
│                              data/rasters/thumbnails/*.png   │
│  `09_fetch_climate_daily.py` → data/climate/daily_YYYY.csv   │
│                                 data/climate/forecast_14d.json│
│  `10_compute_ndvi_analytics.py` → ndvi_analytics.json        │
│  `11_count_trees.py`            → trees.geojson + summary    │
│  `12_neighbor_benchmark.py`     → benchmark/*.json + summary │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│       Layer 4 — Rules Engine (decisions over JSON state)     │
│  `13_run_rules_engine.py`  +  `rules/*.yaml`                 │
│        reads all data/processed/*.json + climate forecast    │
│        out: data/processed/actions.json                      │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│         Layer 5 — Presentation (static artifacts)            │
│  `15_build_dashboard_v2.py` → outputs/dashboard.html (775 L) │
│  `14_generate_health_pdf.py` + `templates/health_card.html`  │
│        → outputs/health-cards/health_YYYY-MM-DD.pdf          │
│  `08_build_dashboard.py` (legacy v1, retained)               │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│        Layer 6 — Local Web Serve (read-only viewer)          │
│  `scripts/run_app.py` (stdlib http.server on :8090)          │
│        serves repo root; redirects / → /outputs/dashboard.html│
│        also exposes `dashboard/editor.html` (Leaflet editor) │
└─────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| Make orchestrator | Define pipeline phases (validate / core / analytics / rules / dashboard / report / build / serve) | `Makefile` |
| Config loader | Load `.env`, expose API base URLs, farm coords, defaults | `scripts/config.py` |
| GeoJSON validator | Topology, containment, overlap, area-consistency checks on raw layers | `scripts/01_validate.py` |
| i18n validator | Ensure `i18n/en.json` and `i18n/ta.json` have identical key paths | `scripts/validate_i18n.py` |
| Editor ingester | Pull editor-exported GeoJSON into `data/raw/crop_blocks.geojson`, recompute areas | `scripts/ingest_editor_geojson.py` |
| Area computer | Reproject to UTM (EPSG:32644), compute m²/ha/acres, emit unified GEE-ready GeoJSON | `scripts/02_compute_areas.py` |
| Folium mapper | Interactive Leaflet map with crop/feature layers and Esri imagery | `scripts/03_make_folium_map.py` |
| Pixel analyser | Per-block Sentinel-2 NDVI/NDWI heatmaps from STAC | `scripts/04_pixel_analysis.py` |
| PDF cartographer | A4 landscape 300 DPI map (matplotlib + contextily) | `scripts/05_make_pdf_map.py` |
| Env profiler | Snapshot weather/climate/soil JSON + Markdown report | `scripts/06_env_profile.py` |
| Sentinel-2 timeseries fetcher | 5-yr monthly NDVI/NDWI/RGB per block, cached per month | `scripts/07_fetch_timeseries.py` |
| Climate daily fetcher | 10-yr daily history (Open-Meteo Archive) + 14-day forecast | `scripts/09_fetch_climate_daily.py` |
| NDVI analytics | Phenology, anomalies, YoY, distributions over monthly cache | `scripts/10_compute_ndvi_analytics.py` |
| Tree counter | NDVI peak detection per block (scipy `maximum_filter` + `label`) | `scripts/11_count_trees.py` |
| Neighbour benchmark | Farm vs 2 km annulus NDVI comparison | `scripts/12_neighbor_benchmark.py` |
| Rules engine | YAML-driven advice generator → `actions.json` | `scripts/13_run_rules_engine.py` |
| Health-card renderer | Jinja2 + WeasyPrint bilingual one-page PDF, optional Gemini narrative | `scripts/14_generate_health_pdf.py` |
| Dashboard v2 builder | Single-file 8-page dashboard with embedded JSON + base64 thumbnails | `scripts/15_build_dashboard_v2.py` |
| Local server | stdlib `http.server` viewer for outputs and editor | `scripts/run_app.py` |
| Polygon editor | Browser-based Leaflet editor for crop blocks | `dashboard/editor.html` |

## Pattern Overview

**Overall:** Linear file-based ETL pipeline with static-HTML presentation layer.

**Key Characteristics:**
- **Numbered-script convention** (`01_…` → `15_…`) defines *both* dependency order and discoverability — earlier numbers must run before later ones.
- **File-system as message bus.** Scripts pass state via JSON / GeoJSON / CSV / PNG written to `data/processed/`, `data/rasters/thumbnails/`, `data/climate/`, and `outputs/`. No in-process imports between stage scripts.
- **Idempotent + cache-friendly.** `07_fetch_timeseries.py` caches per-month JSONs; reruns are near-instant. `08_build_dashboard.py` deliberately reads cached `monthly/*.json` "even mid-fetch".
- **Self-contained outputs.** `outputs/dashboard.html` and the health-card PDF inline all data and thumbnails as base64 so artifacts work from `file://` and can be emailed.
- **Static-first delivery.** No application server; `scripts/run_app.py` is a `SimpleHTTPRequestHandler` redirector only.
- **Bilingual end-to-end.** English + Tamil strings flow through `i18n/*.json`, `rules/*.yaml` (`narrative_en` / `narrative_ta`), and the dashboard `t()` helper.

## Layers

**Layer 1 — Ingest & Validation:**
- Purpose: Load `.env`, validate raw GeoJSON topology, validate i18n key parity, ingest editor-exported geometries.
- Location: `scripts/01_validate.py`, `scripts/validate_i18n.py`, `scripts/ingest_editor_geojson.py`, `scripts/config.py`
- Contains: shapely topology checks, dotenv loading, i18n key-set diffing.
- Depends on: `data/raw/*.geojson`, `i18n/*.json`, `.env`.
- Used by: every downstream stage that reads `data/raw/` or env-var config.

**Layer 2 — Geospatial Core:**
- Purpose: Derive canonical projected geometries, base maps, and a one-shot environmental profile.
- Location: `scripts/02_compute_areas.py` … `scripts/06_env_profile.py`
- Contains: geopandas reprojection (EPSG:4326 ↔ EPSG:32644), folium / matplotlib / contextily rendering, urllib REST calls.
- Depends on: Layer 1 outputs and external APIs (Open-Meteo, NASA POWER, ISRIC).
- Used by: Layers 3–5.

**Layer 3 — Time-Series & Analytics:**
- Purpose: Build the 5-year Sentinel-2 + 10-year climate history that powers analytics.
- Location: `scripts/07_fetch_timeseries.py`, `09_fetch_climate_daily.py`, `10_compute_ndvi_analytics.py`, `11_count_trees.py`, `12_neighbor_benchmark.py`
- Contains: pystac-client queries, rasterio windowed reads, NDVI/NDWI math, scipy peak detection, year/month aggregation.
- Depends on: Earth Search STAC, Open-Meteo Archive, processed farm geometry.
- Used by: Layers 4–5.

**Layer 4 — Rules Engine:**
- Purpose: Translate numeric state into prioritised, severity-tagged, bilingual actions.
- Location: `scripts/13_run_rules_engine.py`, `rules/*.yaml`
- Contains: YAML rule loader, condition matcher (`gt`/`lt`/`crop_is`), narrative templater.
- Depends on: every JSON in `data/processed/` and `data/climate/forecast_14d.json`.
- Used by: dashboard (`Today` page) and health PDF.

**Layer 5 — Presentation:**
- Purpose: Render the human-facing artefacts from accumulated state.
- Location: `scripts/15_build_dashboard_v2.py`, `scripts/14_generate_health_pdf.py`, `templates/health_card.html`, `templates/health_card.css`
- Contains: HTML/JS string assembly, Jinja2 rendering, base64 image embedding, optional Gemini call for narrative copy.
- Depends on: all preceding layers.
- Used by: end users via filesystem or Layer 6.

**Layer 6 — Local Serve:**
- Purpose: One-command read-only viewer for the static artefacts and the polygon editor.
- Location: `scripts/run_app.py`, `dashboard/editor.html`
- Contains: stdlib `socketserver.TCPServer` + `SimpleHTTPRequestHandler` rooted at repo root with a `/` → `/outputs/dashboard.html` redirect.
- Depends on: previously generated `outputs/`.
- Used by: humans.

## Data Flow

### Primary Build-and-Serve Path (`make all`)

1. `make validate` — `scripts/config.py` (`scripts/config.py:62`) prints config summary, then `scripts/validate_i18n.py` and `scripts/01_validate.py:36` confirm i18n parity and GeoJSON topology, writing `outputs/validation_report.md`.
2. `make core` — `scripts/02_compute_areas.py:21` produces `data/processed/kaduveti_farm.geojson`; `scripts/03_make_folium_map.py` writes `outputs/kaduveti_map.html`; `scripts/05_make_pdf_map.py` writes `outputs/kaduveti_farm_map.pdf`; `scripts/06_env_profile.py` writes `outputs/env_profile.json` and `outputs/env_report.md`.
3. `make analytics` — `scripts/09_fetch_climate_daily.py` fills `data/climate/daily_YYYY.csv` + `data/climate/forecast_14d.json` and `data/processed/climate_summary.json`; `scripts/10_compute_ndvi_analytics.py` reads `data/processed/monthly/*.json` (populated by `07_fetch_timeseries.py`) and writes `data/processed/ndvi_analytics.json`; `scripts/11_count_trees.py` writes `data/processed/trees.geojson` and `trees_summary.json`; `scripts/12_neighbor_benchmark.py` writes `data/processed/benchmark/*.json` and `benchmark.json`.
4. `make rules` — `scripts/13_run_rules_engine.py` loads every `rules/*.yaml`, walks the processed JSON state, and writes `data/processed/actions.json`.
5. `make dashboard` — `scripts/15_build_dashboard_v2.py` reads all processed JSON and embeds it (plus base64 thumbnails from `data/rasters/thumbnails/`) into `outputs/dashboard.html` (~775 lines).
6. `make report` — `scripts/14_generate_health_pdf.py` renders `templates/health_card.html` with WeasyPrint into `outputs/health-cards/health_YYYY-MM-DD.pdf` (`--lang both`, `--no-llm` keeps it offline).
7. `make serve` — `scripts/run_app.py:24` binds `127.0.0.1:8090`, redirects `/` to `/outputs/dashboard.html`, also exposes `dashboard/editor.html`.

### Polygon-Editing Loop

1. User opens `dashboard/editor.html` via `make serve`.
2. Editor exports a GeoJSON download.
3. Operator runs `python3 scripts/ingest_editor_geojson.py <path>` — recomputes UTM areas, overwrites `data/raw/crop_blocks.geojson`.
4. Re-run `make build` (or selected stages) to refresh outputs.

### Sentinel-2 Time-Series Fetch (manual stage, not in `make build`)

1. `scripts/07_fetch_timeseries.py` queries Earth Search STAC (`sentinel-2-l2a`, cloud ≤ 60), iterates months, and writes one cache file per month to `data/processed/monthly/YYYY-MM.json` plus a thumbnail to `data/rasters/thumbnails/YYYY-MM.png`.
2. Subsequent runs short-circuit on cached files; analytics scripts (10/11/12) consume the cache directly.

**State Management:**
- Persistent state lives entirely on the filesystem. No database, no in-memory shared state between scripts.
- "Latest" state is "whichever JSON is newest under `data/processed/`"; rules engine and dashboard simply re-read.

## Key Abstractions

**Numbered Pipeline Stage:**
- Purpose: A single Python script representing one ETL step; ordering is encoded in the leading two-digit prefix.
- Examples: `scripts/01_validate.py`, `scripts/07_fetch_timeseries.py`, `scripts/15_build_dashboard_v2.py`.
- Pattern: top-level `main()` (or module-level `build()`), absolute paths derived from `Path(__file__).parent.parent`, stdout-friendly progress prints, no shared module state.

**Processed JSON Artefact:**
- Purpose: The unit of inter-stage communication.
- Examples: `data/processed/ndvi_analytics.json`, `data/processed/actions.json`, `data/processed/benchmark.json`, `data/processed/trees_summary.json`, `outputs/env_profile.json`.
- Pattern: each stage owns its filename; downstream consumers `json.loads(path.read_text())` with `{}`/`[]` defaults if missing.

**Per-Month Cache Entry:**
- Purpose: Granular, resumable Sentinel-2 cache.
- Examples: `data/processed/monthly/2024-08.json`, `data/rasters/thumbnails/2024-08.png`, `data/processed/benchmark/2024-08.json`.
- Pattern: filename = `YYYY-MM`, JSON has `status: ok|skipped|error` so consumers filter with `m.get("status") == "ok"`.

**YAML Rule:**
- Purpose: Declarative advice with bilingual narrative + action + evidence keys.
- Examples: `rules/irrigation.yaml`, `rules/drought.yaml`, `rules/heat_stress.yaml`, `rules/pests.yaml`, `rules/sowing.yaml`, `rules/harvest.yaml`, `rules/anomaly.yaml`, `rules/benchmark.yaml`.
- Pattern: top-level `rules:` list; each entry has `id`, `priority`, `severity` (`info|advice|warn|alert`), `scope` (`farm|block`), `when` (dotted-key conditions), `narrative_en/ta`, `action_en/ta`, `evidence`.

**i18n Bundle:**
- Purpose: Mirror string trees consumed by the dashboard `t()` helper.
- Examples: `i18n/en.json`, `i18n/ta.json`.
- Pattern: nested dicts; key parity enforced by `scripts/validate_i18n.py`.

**Static Self-Contained Artifact:**
- Purpose: Output that needs zero runtime dependencies for the recipient.
- Examples: `outputs/dashboard.html` (inlined JSON + base64 PNGs), `outputs/health-cards/*.pdf`, `outputs/kaduveti_map.html`.
- Pattern: builder script base64-encodes images, embeds JSON via `<script>` blocks, only external deps are public CDNs (Chart.js, Leaflet).

## Entry Points

**`Makefile` (primary):**
- Location: `Makefile`
- Triggers: `make help`, `make validate`, `make core`, `make analytics`, `make rules`, `make dashboard`, `make report`, `make build`, `make serve`, `make all`, `make run`, `make clean`.
- Responsibilities: orchestrates the numbered scripts in correct order; `build` = `validate core analytics rules dashboard report`; `all` = `build serve`.

**`scripts/run_app.py`:**
- Location: `scripts/run_app.py:24`
- Triggers: `make serve` or direct `python3 scripts/run_app.py --host 127.0.0.1 --port 8090`.
- Responsibilities: serve the repo root over `http.server`; redirect `/` → `/outputs/dashboard.html`; expose `/dashboard/editor.html`.

**Direct script invocation:**
- Any `scripts/NN_*.py` is independently runnable (`python3 scripts/02_compute_areas.py`); each derives paths from `Path(__file__).parent.parent`.

**`scripts/ingest_editor_geojson.py`:**
- Out-of-band entry triggered after editing polygons in `dashboard/editor.html`; rewrites `data/raw/crop_blocks.geojson`.

## Architectural Constraints

- **Threading:** Single-process, synchronous Python per script. No threads/async. `scripts/run_app.py` uses `socketserver.TCPServer` (single-threaded).
- **Global state:** No module-level singletons. `scripts/config.py` runs `load_dotenv` at import time and exposes module constants — every consumer adds `sys.path.insert(0, str(Path(__file__).parent))` then `from config import …`. This is the only shared state.
- **Path convention:** Every script computes `ROOT = Path(__file__).parent.parent`, so scripts must remain inside `scripts/` and the working directory does not matter.
- **Coordinate reference systems:** `EPSG:4326` for all stored GeoJSON; `EPSG:32644` (UTM zone 44N) for area math; conversions are explicit in each script.
- **Pipeline ordering:** `make build` enforces validate → core → analytics → rules → dashboard → report. `07_fetch_timeseries.py` is intentionally not in `make build` — it is long-running and run manually.
- **Output naming is load-bearing:** The dashboard builder hard-codes filenames like `data/processed/ndvi_analytics.json`, `actions.json`, `trees_summary.json`, `benchmark.json`, `climate_summary.json`. Renaming a stage output silently breaks the dashboard.
- **External-API failure tolerance:** Network fetchers wrap calls in try/except and return `None` (`06_env_profile.py:21`) or skip months; downstream code treats missing data as `{}` defaults. Do not introduce hard failures on network errors.

## Anti-Patterns

### Reading processed JSON from another stage script

**What happens:** A new script imports `from scripts.NN_… import compute_x` to reuse logic.
**Why it's wrong:** Stages are designed as independent processes that communicate via files only; cross-imports re-introduce ordering bugs and break `make`'s single-stage runs.
**Do this instead:** Promote the helper to a small module in `scripts/` (like `scripts/config.py`) and import that, or read the upstream stage's JSON output (e.g. `data/processed/ndvi_analytics.json`).

### Loading external assets in `outputs/dashboard.html`

**What happens:** Adding `<img src="../data/rasters/thumbnails/2024-08.png">` instead of base64 embedding.
**Why it's wrong:** The artefact is meant to work from `file://` and to be emailed/zipped. Relative paths break outside the repo.
**Do this instead:** Follow the `b64_image()` pattern in `scripts/15_build_dashboard_v2.py:24` to inline thumbnails as `data:image/png;base64,…`.

### Adding English-only strings to rules or i18n

**What happens:** A new rule with only `narrative_en` / `action_en`, or a new key in `i18n/en.json` not mirrored in `ta.json`.
**Why it's wrong:** `scripts/validate_i18n.py` will fail; the dashboard `t()` helper will fall back to the key string for Tamil users.
**Do this instead:** Always provide the `_ta` counterpart. Run `python3 scripts/validate_i18n.py` after edits.

### Hard-failing in network fetchers

**What happens:** Letting `urllib`/`pystac` exceptions propagate up so the whole pipeline aborts.
**Why it's wrong:** The pipeline is designed to degrade gracefully — missing months are flagged `status: error/skipped`, missing climate years just don't appear. A hard failure stops every downstream stage.
**Do this instead:** Wrap network calls like `06_env_profile.py:21` (`fetch_json` returns `None` on error) and let downstream code apply `{}`/`[]` defaults.

### Mutating `data/raw/` from a pipeline script

**What happens:** A stage script overwrites `data/raw/crop_blocks.geojson` based on derived geometry.
**Why it's wrong:** `data/raw/` is the source of truth, edited only by humans (QGIS, the polygon editor) and the explicit `ingest_editor_geojson.py` step.
**Do this instead:** Write derived geometries to `data/processed/` (e.g. `kaduveti_farm.geojson`, `trees.geojson`).

## Error Handling

**Strategy:** Best-effort with graceful degradation; the pipeline must always reach `make dashboard` even on partial data.

**Patterns:**
- Network calls: try/except returning `None` or empty dict (`scripts/06_env_profile.py:21`).
- File reads: helper `load_json(path, default={})` pattern repeated across `08_build_dashboard.py`, `14_generate_health_pdf.py`, `15_build_dashboard_v2.py`.
- Per-month items carry `status: ok|skipped|error`; consumers filter with `m.get("status") == "ok"`.
- `make report` uses `|| true` so a missing PDF dependency does not break the meta-target.
- Validation script prints `✓` / `⚠` / `✗` lines and writes a Markdown report rather than raising.

## Cross-Cutting Concerns

**Logging:** stdout `print()` only, with `=` banner separators for stage start/end and `✓`/`⚠`/`✗` prefixes for status lines. No logging framework.

**Validation:** `scripts/01_validate.py` (geometry topology, containment, overlap, area consistency); `scripts/validate_i18n.py` (i18n key parity); `scripts/config.py:33` (`require()` for mandatory env vars).

**Authentication:** No user auth; `scripts/run_app.py` binds to `127.0.0.1` only. Outbound API auth limited to `GEMINI_API_KEY` (optional, masked via `_mask()` in `scripts/config.py:41`); all geospatial APIs are keyless.

**Internationalisation:** End-to-end English + Tamil. `i18n/en.json` and `i18n/ta.json` feed dashboard strings; `rules/*.yaml` carry `_en`/`_ta` narrative pairs; `templates/health_card.html` is rendered twice (`--lang both`).

**Configuration:** `.env` (loaded by `scripts/config.py`) supplies `GEMINI_API_KEY`, `GEMINI_MODEL`, API base URLs, `FARM_LAT`/`FARM_LON`, `BENCHMARK_RADIUS_M`, `LANG_DEFAULT`. All values have safe defaults so a missing `.env` still runs the geospatial stages.

---

*Architecture analysis: 2026-05-10*
