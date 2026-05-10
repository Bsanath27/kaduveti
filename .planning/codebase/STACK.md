# Technology Stack

**Analysis Date:** 2026-05-10

## Languages

**Primary:**
- Python 3.12+ - All analysis pipeline scripts under `scripts/` (15 numbered stages plus helpers). The `.venv/` is built on Python 3.12 / 3.14; `requirements.txt` does not pin a specific Python version, but f-strings, `from __future__ import annotations`, and `int | None` style syntax (e.g. `scripts/14_generate_health_pdf.py`) require Python 3.10+.
- HTML / vanilla JavaScript - Static dashboards rendered in the browser: `outputs/dashboard.html`, `outputs/index.html`, `outputs/kaduveti_map.html`, and the polygon editor at `dashboard/editor.html`. No build step, no framework — scripts are inlined or loaded from CDNs.

**Secondary:**
- YAML - Rule definitions consumed by the rules engine: `rules/anomaly.yaml`, `rules/benchmark.yaml`, `rules/drought.yaml`, `rules/harvest.yaml`, `rules/heat_stress.yaml`, `rules/irrigation.yaml`, `rules/pests.yaml`, `rules/sowing.yaml`.
- JSON - i18n strings (`i18n/en.json`, `i18n/ta.json`), processed analytics outputs under `data/processed/`, and `outputs/env_profile.json`.
- GeoJSON - Vector farm geometry under `data/raw/` and `data/processed/kaduveti_farm.geojson`.
- CSS / Jinja2 - Health-card PDF template at `templates/health_card.html` and `templates/health_card.css`.
- Markdown - Generated reports (`outputs/validation_report.md`, `outputs/env_report.md`) and ticket specs under `tickets/`.
- QGIS project files - `Kaduvetti.qgz`, `kaduveti-vector.qmd` (desktop GIS, not part of the runtime).

## Runtime

**Environment:**
- CPython 3.12 (local `.venv/` resolves `python3.12` and `python3.14`).
- Static HTML opened directly in a browser, or served by Python's `http.server` via `scripts/run_app.py` (default `127.0.0.1:8090` from the Makefile, code default `8080`).

**Package Manager:**
- pip with `requirements.txt` (no Poetry/uv/Pipenv).
- Installation entry point: `make setup` → `python3 -m pip install -r requirements.txt` (`Makefile:20-21`).
- Lockfile: missing. `requirements.txt` uses lower-bound `>=` pins only.

## Frameworks

**Core (Python — geospatial):**
- `geopandas>=0.14` - Vector GIS dataframe operations across `01_validate.py`, `02_compute_areas.py`, `03_make_folium_map.py`, `05_make_pdf_map.py`.
- `shapely>=2.0` - Geometry validity, `make_valid`, `Point`, `box`, `mapping`, `shape`. Used in validation, NDVI rasterization, tree counting.
- `pyproj>=3.6` - UTM reprojection (`Transformer`) for accurate area computation in `02_compute_areas.py`.
- `rasterio>=1.3` - Raster I/O for Sentinel-2 scenes (`rasterio.io.MemoryFile`, `rasterio.mask`, `rasterio.windows`, `rasterio.features.rasterize`) in `04_pixel_analysis.py`, `10_compute_ndvi_analytics.py`, `11_count_trees.py`.
- `pystac-client>=0.7` - STAC catalog queries against Element 84 Earth Search in `04_pixel_analysis.py` and `10_compute_ndvi_analytics.py`.
- `contextily>=1.6` - Basemap tiles for static PDF maps in `05_make_pdf_map.py`.

**Core (Python — visualization & docs):**
- `folium>=0.16` - Interactive Leaflet map authoring (`folium.plugins`, layer control, measure tool) in `03_make_folium_map.py`.
- `matplotlib>=3.8` - Static plots and PDF cartography (`pyplot`, `cm`, `colors`, `patches.FancyBboxPatch`, `FancyArrowPatch`, `Patch`).
- `pillow>=10.0` - Image manipulation for thumbnails and PDF inserts.
- `scikit-image>=0.24` - Image-processing primitives (used alongside scipy for tree detection in `11_count_trees.py`).
- `scipy>=1.13` - `scipy.ndimage.maximum_filter` and `label` for tree-canopy peak detection.
- `numpy>=1.26` - Array math underlying NDVI / NDWI / pixel statistics.
- `weasyprint>=62.0` - HTML+CSS → PDF for bilingual health cards (`scripts/14_generate_health_pdf.py:175`); requires system Pango/Cairo libraries.
- `jinja2>=3.1` - Template rendering for `templates/health_card.html` in `14_generate_health_pdf.py`.
- `tabulate>=0.9` - Markdown tables in validation and env reports.

**Core (Python — utilities):**
- `requests>=2.32` - HTTP calls to Open-Meteo, NASA POWER, ISRIC SoilGrids.
- `pyyaml>=6.0` - Loads `rules/*.yaml` in `13_run_rules_engine.py`.
- `python-dotenv>=1.0.0` - `.env` loader invoked by `scripts/config.py:11`.
- `google-generativeai>=0.8.0` - Gemini SDK for the LLM-narrated health card (`scripts/14_generate_health_pdf.py:81`).

**Frontend (browser, CDN-loaded — no bundler):**
- Leaflet 1.9.3 and 1.9.4 (`unpkg.com`, `cdn.jsdelivr.net`) - Slippy-map base for `outputs/kaduveti_map.html`, `outputs/dashboard.html`, `dashboard/editor.html`.
- Leaflet plugins:
  - `leaflet-measure@2.1.7` (jsdelivr/gh) - Distance/area tool inside Folium output.
  - `leaflet-draw@1.0.4` (unpkg) - Polygon drawing in `dashboard/editor.html`.
  - `Leaflet.awesome-markers@2.0.2` (cdnjs) - Themed markers in Folium output.
- `@turf/turf@7.0.0` (unpkg) - Client-side geospatial ops in `dashboard/editor.html:227`.
- `chart.js@4.4.4` (jsdelivr) - Charts on `outputs/dashboard.html`.
- `bootstrap@5.2.2` + Bootstrap 3 glyphicons (jsdelivr, netdna) - Folium-injected styling.
- `@fortawesome/fontawesome-free@6.2.0` (jsdelivr) - Icons in Folium output.
- `jquery@3.7.1` (code.jquery.com) - Folium output dependency.
- Google Fonts: `IBM Plex Sans` and `IBM Plex Mono` (`fonts.googleapis.com`, `fonts.gstatic.com`) - Dashboard typography (`outputs/dashboard.html:6-9`).

**Testing:**
- Not detected. No `pytest`, `unittest` files, `tests/` directory, or test runner config. Validation is performed by `scripts/01_validate.py`, `scripts/config.py` (env summary), and `scripts/validate_i18n.py` invoked via `make validate` (`Makefile:23-26`).

**Build/Dev:**
- GNU `make` - Pipeline orchestration (`Makefile`): `setup`, `validate`, `core`, `analytics`, `rules`, `dashboard`, `report`, `build`, `serve`, `all`, `run`, `clean`.
- Python `http.server` + `socketserver` - Local dev server (`scripts/run_app.py`) redirecting `/` → `/outputs/dashboard.html`.
- QGIS - Authoring of `Kaduvetti.qgz` and source `farm-coordinates.xlsx` / `farm-area1.csv` (manual, not automated).

## Key Dependencies

**Critical (pipeline cannot run without these):**
- `geopandas>=0.14` - Every geometry-aware script depends on this.
- `rasterio>=1.3` + `pystac-client>=0.7` - Required for Sentinel-2 ingestion in stages 04 and 10.
- `folium>=0.16` - Interactive map output (`outputs/kaduveti_map.html`).
- `weasyprint>=62.0` - Health-card PDF generation; failure mode is graceful (`make report` uses `|| true` in `Makefile:47`), but degrades the deliverable.
- `google-generativeai>=0.8.0` + `GEMINI_API_KEY` - LLM narrative; `scripts/14_generate_health_pdf.py:78-89` raises `RuntimeError("No GEMINI_API_KEY")` when missing, but `--no-llm` falls back to the canned narrative in `fallback_narrative()`.

**Infrastructure:**
- `python-dotenv>=1.0.0` - Loads `.env` for API base URLs and the Gemini key (`scripts/config.py`).
- `pyyaml>=6.0` - Rules engine consumes `rules/*.yaml`.
- `jinja2>=3.1` - Required by `14_generate_health_pdf.py` and ad-hoc HTML rendering in `15_build_dashboard_v2.py`.

## Configuration

**Environment:**
- `.env` at project root (present, 23 lines, gitignored via `.gitignore:1`). Contents not read.
- Loader and constants live in `scripts/config.py`. All env vars have safe public defaults except `GEMINI_API_KEY`.
- Recognized variables (defaults shown):
  - `GEMINI_API_KEY` (required only for LLM-narrated PDF).
  - `GEMINI_MODEL` (default `gemini-2.5-flash`).
  - `OPEN_METEO_BASE` (default `https://api.open-meteo.com/v1`).
  - `OPEN_METEO_ARCHIVE` (default `https://archive-api.open-meteo.com/v1/archive`).
  - `NASA_POWER_BASE` (default `https://power.larc.nasa.gov/api`).
  - `ISRIC_BASE` (default `https://rest.isric.org/soilgrids/v2.0`).
  - `STAC_URL` (default `https://earth-search.aws.element84.com/v1`).
  - `FARM_LAT` (default `11.317`), `FARM_LON` (default `79.888`).
  - `BENCHMARK_RADIUS_M` (default `2000`).
  - `LANG_DEFAULT` (default `ta`).
- Helper `require()` and `summary()` in `scripts/config.py:33-59` provide masked-key reporting; running `python3 scripts/config.py` prints a JSON summary.

**Build:**
- `Makefile` - Sole build/runner manifest.
- `requirements.txt` - Python deps.
- `.gitignore` - Excludes `.env`, `.firecrawl/`, `data/climate/`, `data/rasters/cache/`, `outputs/health-cards/*.pdf`.
- No `tsconfig.json`, `.eslintrc`, `.prettierrc`, `package.json`, `pyproject.toml`, `setup.cfg`, or container files.

## Platform Requirements

**Development:**
- macOS / Linux with Python 3.12+ available as `python3` (Makefile uses `PYTHON ?= python3`).
- System libraries for WeasyPrint (Pango, Cairo, GDK-PixBuf, libffi) — surfaced as a runtime error at `scripts/14_generate_health_pdf.py:177-178` if missing.
- GDAL/PROJ stack required by `geopandas` / `rasterio` / `pyproj` (typically pulled in via wheels).
- Outbound HTTPS to Open-Meteo, NASA POWER, ISRIC, AWS Element 84 (Earth Search), Esri ArcGIS Online tiles, and several CDNs (`unpkg.com`, `cdn.jsdelivr.net`, `cdnjs.cloudflare.com`, `code.jquery.com`, `fonts.googleapis.com`, `fonts.gstatic.com`).
- Optional: outbound HTTPS to `generativelanguage.googleapis.com` (Gemini).

**Production:**
- No deployment target configured. Outputs are static HTML/PDF/Markdown intended to be opened locally, hand-shared, or hosted on any static-file server. `make serve` runs `python3 scripts/run_app.py --host 127.0.0.1 --port 8090` for local viewing.

---

*Stack analysis: 2026-05-10*
