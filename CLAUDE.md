<!-- GSD:project-start source:PROJECT.md -->
## Project

**Kaduveti Farm — Geospatial Analytics & Decision Support**

A geospatial analytics workbench for a single 26-acre family farm in Sirkazhi, Tamil Nadu. It ingests satellite imagery, weather, soil and rule-based agronomy logic, runs a 15-step Python pipeline, and renders interactive maps, dashboards, and printable health-card PDFs in Tamil and English for the farm owner and visiting agronomists. Static-HTML output is the deploy target — no backend server beyond cron-runnable Python scripts.

**Core Value:** Turn raw satellite, weather, and soil signals into **explainable agronomic decisions** for one specific farm — every metric on the dashboard must trace back to a rule the owner or agronomist can read in plain language.

### Constraints

- **Tech stack**: Python 3 (pandas, geopandas, folium, matplotlib, requests, pyyaml — see `requirements.txt`); plain HTML + Leaflet 1.9.4 + Chart.js 4.4.4 for dashboard; IBM Plex Sans/Mono + Noto Sans Tamil for typography. **Reason:** existing code uses these; rewrite cost is high and existing scripts work.
- **Deploy**: Static HTML only (no Node, no SSR, no API server). **Reason:** explicit user preference; rural deploy targets and predictable costs.
- **External APIs**: Free-tier only (Open-Meteo, NASA POWER, ISRIC SoilGrids; Google Earth Engine via free researcher access). **Reason:** project is personal / non-commercial, no API key budget.
- **Languages**: Tamil + English required at parity. **Reason:** primary user reads Tamil-first.
- **Performance budget**: Dashboard must render usably on a 4G phone connection in rural Tamil Nadu (≤ 3s to first map tile, ≤ 2 MB initial JS+CSS). **Reason:** real-world end-user network conditions.
- **Single-farm scope**: All hardcoded farm coordinates and 26-acre boundary — no abstraction for multi-farm. **Reason:** YAGNI; abstraction would dilute focus.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->
## Technology Stack

## Languages
- Python 3.12+ - All analysis pipeline scripts under `scripts/` (15 numbered stages plus helpers). The `.venv/` is built on Python 3.12 / 3.14; `requirements.txt` does not pin a specific Python version, but f-strings, `from __future__ import annotations`, and `int | None` style syntax (e.g. `scripts/14_generate_health_pdf.py`) require Python 3.10+.
- HTML / vanilla JavaScript - Static dashboards rendered in the browser: `outputs/dashboard.html`, `outputs/index.html`, `outputs/kaduveti_map.html`, and the polygon editor at `dashboard/editor.html`. No build step, no framework — scripts are inlined or loaded from CDNs.
- YAML - Rule definitions consumed by the rules engine: `rules/anomaly.yaml`, `rules/benchmark.yaml`, `rules/drought.yaml`, `rules/harvest.yaml`, `rules/heat_stress.yaml`, `rules/irrigation.yaml`, `rules/pests.yaml`, `rules/sowing.yaml`.
- JSON - i18n strings (`i18n/en.json`, `i18n/ta.json`), processed analytics outputs under `data/processed/`, and `outputs/env_profile.json`.
- GeoJSON - Vector farm geometry under `data/raw/` and `data/processed/kaduveti_farm.geojson`.
- CSS / Jinja2 - Health-card PDF template at `templates/health_card.html` and `templates/health_card.css`.
- Markdown - Generated reports (`outputs/validation_report.md`, `outputs/env_report.md`) and ticket specs under `tickets/`.
- QGIS project files - `Kaduvetti.qgz`, `kaduveti-vector.qmd` (desktop GIS, not part of the runtime).
## Runtime
- CPython 3.12 (local `.venv/` resolves `python3.12` and `python3.14`).
- Static HTML opened directly in a browser, or served by Python's `http.server` via `scripts/run_app.py` (default `127.0.0.1:8090` from the Makefile, code default `8080`).
- pip with `requirements.txt` (no Poetry/uv/Pipenv).
- Installation entry point: `make setup` → `python3 -m pip install -r requirements.txt` (`Makefile:20-21`).
- Lockfile: missing. `requirements.txt` uses lower-bound `>=` pins only.
## Frameworks
- `geopandas>=0.14` - Vector GIS dataframe operations across `01_validate.py`, `02_compute_areas.py`, `03_make_folium_map.py`, `05_make_pdf_map.py`.
- `shapely>=2.0` - Geometry validity, `make_valid`, `Point`, `box`, `mapping`, `shape`. Used in validation, NDVI rasterization, tree counting.
- `pyproj>=3.6` - UTM reprojection (`Transformer`) for accurate area computation in `02_compute_areas.py`.
- `rasterio>=1.3` - Raster I/O for Sentinel-2 scenes (`rasterio.io.MemoryFile`, `rasterio.mask`, `rasterio.windows`, `rasterio.features.rasterize`) in `04_pixel_analysis.py`, `10_compute_ndvi_analytics.py`, `11_count_trees.py`.
- `pystac-client>=0.7` - STAC catalog queries against Element 84 Earth Search in `04_pixel_analysis.py` and `10_compute_ndvi_analytics.py`.
- `contextily>=1.6` - Basemap tiles for static PDF maps in `05_make_pdf_map.py`.
- `folium>=0.16` - Interactive Leaflet map authoring (`folium.plugins`, layer control, measure tool) in `03_make_folium_map.py`.
- `matplotlib>=3.8` - Static plots and PDF cartography (`pyplot`, `cm`, `colors`, `patches.FancyBboxPatch`, `FancyArrowPatch`, `Patch`).
- `pillow>=10.0` - Image manipulation for thumbnails and PDF inserts.
- `scikit-image>=0.24` - Image-processing primitives (used alongside scipy for tree detection in `11_count_trees.py`).
- `scipy>=1.13` - `scipy.ndimage.maximum_filter` and `label` for tree-canopy peak detection.
- `numpy>=1.26` - Array math underlying NDVI / NDWI / pixel statistics.
- `weasyprint>=62.0` - HTML+CSS → PDF for bilingual health cards (`scripts/14_generate_health_pdf.py:175`); requires system Pango/Cairo libraries.
- `jinja2>=3.1` - Template rendering for `templates/health_card.html` in `14_generate_health_pdf.py`.
- `tabulate>=0.9` - Markdown tables in validation and env reports.
- `requests>=2.32` - HTTP calls to Open-Meteo, NASA POWER, ISRIC SoilGrids.
- `pyyaml>=6.0` - Loads `rules/*.yaml` in `13_run_rules_engine.py`.
- `python-dotenv>=1.0.0` - `.env` loader invoked by `scripts/config.py:11`.
- `google-generativeai>=0.8.0` - Gemini SDK for the LLM-narrated health card (`scripts/14_generate_health_pdf.py:81`).
- Leaflet 1.9.3 and 1.9.4 (`unpkg.com`, `cdn.jsdelivr.net`) - Slippy-map base for `outputs/kaduveti_map.html`, `outputs/dashboard.html`, `dashboard/editor.html`.
- Leaflet plugins:
- `@turf/turf@7.0.0` (unpkg) - Client-side geospatial ops in `dashboard/editor.html:227`.
- `chart.js@4.4.4` (jsdelivr) - Charts on `outputs/dashboard.html`.
- `bootstrap@5.2.2` + Bootstrap 3 glyphicons (jsdelivr, netdna) - Folium-injected styling.
- `@fortawesome/fontawesome-free@6.2.0` (jsdelivr) - Icons in Folium output.
- `jquery@3.7.1` (code.jquery.com) - Folium output dependency.
- Google Fonts: `IBM Plex Sans` and `IBM Plex Mono` (`fonts.googleapis.com`, `fonts.gstatic.com`) - Dashboard typography (`outputs/dashboard.html:6-9`).
- Not detected. No `pytest`, `unittest` files, `tests/` directory, or test runner config. Validation is performed by `scripts/01_validate.py`, `scripts/config.py` (env summary), and `scripts/validate_i18n.py` invoked via `make validate` (`Makefile:23-26`).
- GNU `make` - Pipeline orchestration (`Makefile`): `setup`, `validate`, `core`, `analytics`, `rules`, `dashboard`, `report`, `build`, `serve`, `all`, `run`, `clean`.
- Python `http.server` + `socketserver` - Local dev server (`scripts/run_app.py`) redirecting `/` → `/outputs/dashboard.html`.
- QGIS - Authoring of `Kaduvetti.qgz` and source `farm-coordinates.xlsx` / `farm-area1.csv` (manual, not automated).
## Key Dependencies
- `geopandas>=0.14` - Every geometry-aware script depends on this.
- `rasterio>=1.3` + `pystac-client>=0.7` - Required for Sentinel-2 ingestion in stages 04 and 10.
- `folium>=0.16` - Interactive map output (`outputs/kaduveti_map.html`).
- `weasyprint>=62.0` - Health-card PDF generation; failure mode is graceful (`make report` uses `|| true` in `Makefile:47`), but degrades the deliverable.
- `google-generativeai>=0.8.0` + `GEMINI_API_KEY` - LLM narrative; `scripts/14_generate_health_pdf.py:78-89` raises `RuntimeError("No GEMINI_API_KEY")` when missing, but `--no-llm` falls back to the canned narrative in `fallback_narrative()`.
- `python-dotenv>=1.0.0` - Loads `.env` for API base URLs and the Gemini key (`scripts/config.py`).
- `pyyaml>=6.0` - Rules engine consumes `rules/*.yaml`.
- `jinja2>=3.1` - Required by `14_generate_health_pdf.py` and ad-hoc HTML rendering in `15_build_dashboard_v2.py`.
## Configuration
- `.env` at project root (present, 23 lines, gitignored via `.gitignore:1`). Contents not read.
- Loader and constants live in `scripts/config.py`. All env vars have safe public defaults except `GEMINI_API_KEY`.
- Recognized variables (defaults shown):
- Helper `require()` and `summary()` in `scripts/config.py:33-59` provide masked-key reporting; running `python3 scripts/config.py` prints a JSON summary.
- `Makefile` - Sole build/runner manifest.
- `requirements.txt` - Python deps.
- `.gitignore` - Excludes `.env`, `.firecrawl/`, `data/climate/`, `data/rasters/cache/`, `outputs/health-cards/*.pdf`.
- No `tsconfig.json`, `.eslintrc`, `.prettierrc`, `package.json`, `pyproject.toml`, `setup.cfg`, or container files.
## Platform Requirements
- macOS / Linux with Python 3.12+ available as `python3` (Makefile uses `PYTHON ?= python3`).
- System libraries for WeasyPrint (Pango, Cairo, GDK-PixBuf, libffi) — surfaced as a runtime error at `scripts/14_generate_health_pdf.py:177-178` if missing.
- GDAL/PROJ stack required by `geopandas` / `rasterio` / `pyproj` (typically pulled in via wheels).
- Outbound HTTPS to Open-Meteo, NASA POWER, ISRIC, AWS Element 84 (Earth Search), Esri ArcGIS Online tiles, and several CDNs (`unpkg.com`, `cdn.jsdelivr.net`, `cdnjs.cloudflare.com`, `code.jquery.com`, `fonts.googleapis.com`, `fonts.gstatic.com`).
- Optional: outbound HTTPS to `generativelanguage.googleapis.com` (Gemini).
- No deployment target configured. Outputs are static HTML/PDF/Markdown intended to be opened locally, hand-shared, or hosted on any static-file server. `make serve` runs `python3 scripts/run_app.py --host 127.0.0.1 --port 8090` for local viewing.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

## Overview
## Naming Patterns
### Script Files (the dominant convention)
- Two-digit zero-padded prefix (`01_`, `02_`, …, `15_`) — defines pipeline order, mirrored in `Makefile` targets.
- Verb-led action name (`compute_`, `make_`, `fetch_`, `build_`, `run_`, `count_`, `generate_`).
- Snake_case throughout (`compute_ndvi_analytics`, not `computeNDVIAnalytics`).
- When iterating on a script, append `_v2` rather than mutating the original (see `08_build_dashboard.py` vs `15_build_dashboard_v2.py`).
### Non-numbered Helper Scripts
- `scripts/config.py` — runtime config loader
- `scripts/run_app.py` — local web server entry point
- `scripts/validate_i18n.py` — i18n bundle checker
- `scripts/ingest_editor_geojson.py` — manual ingest helper
### Functions and Variables
- **Functions:** snake_case, verb-led (`load_geojson`, `check_validity`, `fetch_year`, `compute_block_stats`, `make_rgb_thumbnail`).
- **Module-level constants:** UPPER_SNAKE_CASE (`STAC_URL`, `CLOUD_MAX`, `START_YEAR`, `RAW_DIR`, `DAILY_VARS`, `SUM_VARS`).
- **Path constants** are computed at module top from `Path(__file__).parent.parent` and end in `_DIR` (`RAW_DIR`, `OUTPUT_DIR`, `PROCESSED_DIR`, `MONTHLY_DIR`, `THUMB_DIR`, `CLIMATE_DIR`).
- **Local variables:** snake_case, often very short for tight numeric loops (`y`, `m`, `r`, `g`, `b`, `idx`, `gdf`, `prof`, `aoi_bbox`).
- **Private helpers:** leading underscore (`_mask` in `scripts/config.py:41`).
### Type Hints
## Code Style
### Formatting
- **No formatter configured** — no `pyproject.toml`, no `.editorconfig`, no `black`/`ruff` config files.
- De-facto: 4-space indent, ~100-char soft line limit (some lines run longer where readable), double-quoted strings throughout.
- Aligned assignments appear in some scripts for visual clarity (e.g. `scripts/07_fetch_timeseries.py:28-34` aligns the `STAC_URL`/`COLLECTION`/`CLOUD_MAX` block by `=`).
### Linting
- **No linter configured.** No `.flake8`, no `ruff.toml`, no `mypy.ini`.
- PEP 8 is followed loosely: snake_case, UPPER_SNAKE constants, module docstrings, two blank lines between top-level defs (mostly).
### File Header Convention
#!/usr/bin/env python3
## Import Organization
#!/usr/bin/env python3
## How `scripts/config.py` is Used
- `scripts/07_fetch_timeseries.py:28` hardcodes `STAC_URL` instead of importing from `config.py`. New scripts should not copy this pattern.
## Error Handling
### Validation scripts — **fail loud, exit non-zero**
### Fetch scripts — **fall back to cache, never crash mid-pipeline**
### Per-feature loops — **swallow, continue**
### Anti-pattern to avoid
### Standard exit conventions
- All scripts end with `if __name__ == "__main__": main()` or `raise SystemExit(main())`.
- Newer scripts return `int` from `main()` and use `raise SystemExit(main())`; older scripts call `main()` directly and `sys.exit(...)` inside.
- Exit code `0` = success, `1` = warnings/failure. Non-zero exits propagate through `make build` to fail CI-style invocations.
## Logging
### `print()` Conventions
- `✓` = success line
- `⚠` = warning (non-fatal)
- `✗` = error / failure
- `="*70` (70-char `=` rule) = section header banner
- `-"*70` (70-char `-` rule) = subsection separator
- `[N] Section Name` = numbered phases inside a script (`scripts/01_validate.py:56,69,80,96`)
## Comments
- Module docstrings are mandatory (one-liner or block — see "File Header Convention" above).
- Function docstrings are short (one line) and present on most public helpers (`load_geojson`, `check_validity`, `require`, `summary`, `make_rgb_thumbnail`).
- Inline `# comments` explain non-obvious geo/sci choices (e.g. `# > 1 m² is significant` at `scripts/01_validate.py:88`, `# generous — monsoon months get cloudy` at `scripts/07_fetch_timeseries.py:30`).
- No JSDoc/Sphinx-style structured docstrings; no `:param:`/`:return:` blocks.
## Function Design
- **Size:** helpers stay under ~40 lines; `main()` functions are the long ones (50–250 lines) and act as procedural drivers.
- **Parameters:** positional, named when there are more than 2–3. Defaults used for tunable knobs (`def make_rgb_thumbnail(r, g, b, out_path, size=(320, 320))`).
- **Returns:** prefer `dict` payloads with stable keys (`{"month": ..., "status": ..., "farm_ndvi": ...}`) — these are persisted directly as JSON cache, so key names are de-facto schema. Don't rename them casually.
- **Side effects:** scripts freely write to `data/processed/`, `data/climate/`, `data/rasters/thumbnails/`, and `outputs/`. Output paths are always derived from `ROOT = Path(__file__).parent.parent`, never hardcoded relative.
## Module Design
- **No package structure.** `scripts/` is a flat directory; `sys.path.insert` makes `from config import …` work.
- **No `__init__.py`** anywhere in the project (verified via `find`).
- **No barrel files / re-exports.** Each script is standalone and runnable directly via `python scripts/NN_name.py`.
- Pipeline composition lives in `Makefile` targets (`validate`, `core`, `analytics`, `rules`, `dashboard`, `report`, `build`), not in Python.
## i18n Approach
- `i18n/en.json` (435 lines)
- `i18n/ta.json` (435 lines, Tamil — the default per `LANG_DEFAULT=ta`)
## Dashboard CSS Conventions (`outputs/dashboard.html`)
### Design tokens via CSS custom properties
- Always use `var(--token)` in component styles. Hex literals appear only inside `:root` and a small handful of overrides (`#fef5ea` actions tint at line 153).
- Tamil rendering is supported by listing `"Noto Sans Tamil"` in `--sans` — do not remove it.
- Status colors (`--ok`/`--warn`/`--danger`) are reused for chart strokes, badges, and KPI accents — keep semantics consistent.
### Layout primitives
- Class-based, BEM-lite naming: `.card`, `.kpi`, `.kpi .value`, `.kpi .label`, `.metric`, `.tile`, `.tile img`, `.tile .meta`, `.forecast .day`, `.compare-controls`.
- Grid utilities: `.grid`, `.grid-2`, `.grid-3`, `.grid-4` (fixed-column variants); responsive grids use `repeat(auto-fit, minmax(120px, 1fr))`.
- Pill buttons: `border-radius: 999px` on `nav button`, `.primary`, `.ghost`.
- Cards have a standard chrome: `background: var(--paper); border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);` plus a subtle `fadeUp` keyframe entrance animation.
### Typography
- `font-family: var(--sans)` on `body`, `var(--mono)` on `.badge` and code-like values.
- Uppercase + letter-spacing for labels: `text-transform: uppercase; letter-spacing: 0.08em;` on `.kpi .label`, nav buttons.
- Negative letter-spacing on display values: `letter-spacing: -0.02em;` on `.brand` and `.kpi .value`.
### External dependencies (CDN-loaded)
- Google Fonts: `IBM Plex Sans`, `IBM Plex Mono`.
- `leaflet@1.9.4` (CSS + JS) for maps.
- `chart.js@4.4.4` for charts.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

## System Overview
```text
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
- **Numbered-script convention** (`01_…` → `15_…`) defines *both* dependency order and discoverability — earlier numbers must run before later ones.
- **File-system as message bus.** Scripts pass state via JSON / GeoJSON / CSV / PNG written to `data/processed/`, `data/rasters/thumbnails/`, `data/climate/`, and `outputs/`. No in-process imports between stage scripts.
- **Idempotent + cache-friendly.** `07_fetch_timeseries.py` caches per-month JSONs; reruns are near-instant. `08_build_dashboard.py` deliberately reads cached `monthly/*.json` "even mid-fetch".
- **Self-contained outputs.** `outputs/dashboard.html` and the health-card PDF inline all data and thumbnails as base64 so artifacts work from `file://` and can be emailed.
- **Static-first delivery.** No application server; `scripts/run_app.py` is a `SimpleHTTPRequestHandler` redirector only.
- **Bilingual end-to-end.** English + Tamil strings flow through `i18n/*.json`, `rules/*.yaml` (`narrative_en` / `narrative_ta`), and the dashboard `t()` helper.
## Layers
- Purpose: Load `.env`, validate raw GeoJSON topology, validate i18n key parity, ingest editor-exported geometries.
- Location: `scripts/01_validate.py`, `scripts/validate_i18n.py`, `scripts/ingest_editor_geojson.py`, `scripts/config.py`
- Contains: shapely topology checks, dotenv loading, i18n key-set diffing.
- Depends on: `data/raw/*.geojson`, `i18n/*.json`, `.env`.
- Used by: every downstream stage that reads `data/raw/` or env-var config.
- Purpose: Derive canonical projected geometries, base maps, and a one-shot environmental profile.
- Location: `scripts/02_compute_areas.py` … `scripts/06_env_profile.py`
- Contains: geopandas reprojection (EPSG:4326 ↔ EPSG:32644), folium / matplotlib / contextily rendering, urllib REST calls.
- Depends on: Layer 1 outputs and external APIs (Open-Meteo, NASA POWER, ISRIC).
- Used by: Layers 3–5.
- Purpose: Build the 5-year Sentinel-2 + 10-year climate history that powers analytics.
- Location: `scripts/07_fetch_timeseries.py`, `09_fetch_climate_daily.py`, `10_compute_ndvi_analytics.py`, `11_count_trees.py`, `12_neighbor_benchmark.py`
- Contains: pystac-client queries, rasterio windowed reads, NDVI/NDWI math, scipy peak detection, year/month aggregation.
- Depends on: Earth Search STAC, Open-Meteo Archive, processed farm geometry.
- Used by: Layers 4–5.
- Purpose: Translate numeric state into prioritised, severity-tagged, bilingual actions.
- Location: `scripts/13_run_rules_engine.py`, `rules/*.yaml`
- Contains: YAML rule loader, condition matcher (`gt`/`lt`/`crop_is`), narrative templater.
- Depends on: every JSON in `data/processed/` and `data/climate/forecast_14d.json`.
- Used by: dashboard (`Today` page) and health PDF.
- Purpose: Render the human-facing artefacts from accumulated state.
- Location: `scripts/15_build_dashboard_v2.py`, `scripts/14_generate_health_pdf.py`, `templates/health_card.html`, `templates/health_card.css`
- Contains: HTML/JS string assembly, Jinja2 rendering, base64 image embedding, optional Gemini call for narrative copy.
- Depends on: all preceding layers.
- Used by: end users via filesystem or Layer 6.
- Purpose: One-command read-only viewer for the static artefacts and the polygon editor.
- Location: `scripts/run_app.py`, `dashboard/editor.html`
- Contains: stdlib `socketserver.TCPServer` + `SimpleHTTPRequestHandler` rooted at repo root with a `/` → `/outputs/dashboard.html` redirect.
- Depends on: previously generated `outputs/`.
- Used by: humans.
## Data Flow
### Primary Build-and-Serve Path (`make all`)
### Polygon-Editing Loop
### Sentinel-2 Time-Series Fetch (manual stage, not in `make build`)
- Persistent state lives entirely on the filesystem. No database, no in-memory shared state between scripts.
- "Latest" state is "whichever JSON is newest under `data/processed/`"; rules engine and dashboard simply re-read.
## Key Abstractions
- Purpose: A single Python script representing one ETL step; ordering is encoded in the leading two-digit prefix.
- Examples: `scripts/01_validate.py`, `scripts/07_fetch_timeseries.py`, `scripts/15_build_dashboard_v2.py`.
- Pattern: top-level `main()` (or module-level `build()`), absolute paths derived from `Path(__file__).parent.parent`, stdout-friendly progress prints, no shared module state.
- Purpose: The unit of inter-stage communication.
- Examples: `data/processed/ndvi_analytics.json`, `data/processed/actions.json`, `data/processed/benchmark.json`, `data/processed/trees_summary.json`, `outputs/env_profile.json`.
- Pattern: each stage owns its filename; downstream consumers `json.loads(path.read_text())` with `{}`/`[]` defaults if missing.
- Purpose: Granular, resumable Sentinel-2 cache.
- Examples: `data/processed/monthly/2024-08.json`, `data/rasters/thumbnails/2024-08.png`, `data/processed/benchmark/2024-08.json`.
- Pattern: filename = `YYYY-MM`, JSON has `status: ok|skipped|error` so consumers filter with `m.get("status") == "ok"`.
- Purpose: Declarative advice with bilingual narrative + action + evidence keys.
- Examples: `rules/irrigation.yaml`, `rules/drought.yaml`, `rules/heat_stress.yaml`, `rules/pests.yaml`, `rules/sowing.yaml`, `rules/harvest.yaml`, `rules/anomaly.yaml`, `rules/benchmark.yaml`.
- Pattern: top-level `rules:` list; each entry has `id`, `priority`, `severity` (`info|advice|warn|alert`), `scope` (`farm|block`), `when` (dotted-key conditions), `narrative_en/ta`, `action_en/ta`, `evidence`.
- Purpose: Mirror string trees consumed by the dashboard `t()` helper.
- Examples: `i18n/en.json`, `i18n/ta.json`.
- Pattern: nested dicts; key parity enforced by `scripts/validate_i18n.py`.
- Purpose: Output that needs zero runtime dependencies for the recipient.
- Examples: `outputs/dashboard.html` (inlined JSON + base64 PNGs), `outputs/health-cards/*.pdf`, `outputs/kaduveti_map.html`.
- Pattern: builder script base64-encodes images, embeds JSON via `<script>` blocks, only external deps are public CDNs (Chart.js, Leaflet).
## Entry Points
- Location: `Makefile`
- Triggers: `make help`, `make validate`, `make core`, `make analytics`, `make rules`, `make dashboard`, `make report`, `make build`, `make serve`, `make all`, `make run`, `make clean`.
- Responsibilities: orchestrates the numbered scripts in correct order; `build` = `validate core analytics rules dashboard report`; `all` = `build serve`.
- Location: `scripts/run_app.py:24`
- Triggers: `make serve` or direct `python3 scripts/run_app.py --host 127.0.0.1 --port 8090`.
- Responsibilities: serve the repo root over `http.server`; redirect `/` → `/outputs/dashboard.html`; expose `/dashboard/editor.html`.
- Any `scripts/NN_*.py` is independently runnable (`python3 scripts/02_compute_areas.py`); each derives paths from `Path(__file__).parent.parent`.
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
### Loading external assets in `outputs/dashboard.html`
### Adding English-only strings to rules or i18n
### Hard-failing in network fetchers
### Mutating `data/raw/` from a pipeline script
## Error Handling
- Network calls: try/except returning `None` or empty dict (`scripts/06_env_profile.py:21`).
- File reads: helper `load_json(path, default={})` pattern repeated across `08_build_dashboard.py`, `14_generate_health_pdf.py`, `15_build_dashboard_v2.py`.
- Per-month items carry `status: ok|skipped|error`; consumers filter with `m.get("status") == "ok"`.
- `make report` uses `|| true` so a missing PDF dependency does not break the meta-target.
- Validation script prints `✓` / `⚠` / `✗` lines and writes a Markdown report rather than raising.
## Cross-Cutting Concerns
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
