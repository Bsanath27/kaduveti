# External Integrations

**Analysis Date:** 2026-05-10

## APIs & External Services

**Weather & Climate (free, no key):**
- Open-Meteo Forecast API - Current conditions and 7-day daily forecast.
  - Endpoint: `https://api.open-meteo.com/v1/forecast`
  - SDK/Client: plain `requests` / `urllib.request`.
  - Auth: none (unauthenticated public API).
  - Configured via env: `OPEN_METEO_BASE` (default `https://api.open-meteo.com/v1`) in `scripts/config.py:18`.
  - Used in: `scripts/06_env_profile.py:34` (current weather), `scripts/06_env_profile.py:45` (7-day forecast), `scripts/09_fetch_climate_daily.py`.
  - Query parameters include `latitude`, `longitude`, `current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,uv_index`, `daily=temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration`, `timezone=Asia/Kolkata`.
- Open-Meteo Archive API - Historical daily climate (used by daily climate fetch / NDVI alignment).
  - Endpoint: `https://archive-api.open-meteo.com/v1/archive`
  - Auth: none.
  - Configured via env: `OPEN_METEO_ARCHIVE` in `scripts/config.py:19`.
  - Used in: `scripts/09_fetch_climate_daily.py`.
- NASA POWER (Prediction Of Worldwide Energy Resources) - Long-term climate normals (precipitation, ET₀, temperature climatology).
  - Endpoint: `https://power.larc.nasa.gov/api/temporal/climatology/point`
  - SDK/Client: plain `requests`.
  - Auth: none.
  - Configured via env: `NASA_POWER_BASE` in `scripts/config.py:20`.
  - Used in: `scripts/06_env_profile.py:57`.
  - Reliability: README notes intermittent failures; the script falls back to hardcoded Tamil Nadu climatology.

**Soil:**
- ISRIC SoilGrids v2.0 - Per-point soil property profile (clay, sand, organic carbon, pH, etc.).
  - Endpoint: `https://rest.isric.org/soilgrids/v2.0/properties/query`
  - SDK/Client: plain `requests`.
  - Auth: none.
  - Configured via env: `ISRIC_BASE` in `scripts/config.py:21`.
  - Used in: `scripts/06_env_profile.py:79`.
  - Reliability: README notes intermittent failures; static fallback values are merged into the env profile.

**Satellite Imagery (STAC catalog):**
- Element 84 Earth Search - STAC index for Sentinel-2 L2A (`sentinel-2-l2a` collection) hosted on AWS Open Data.
  - Endpoint: `https://earth-search.aws.element84.com/v1`
  - SDK/Client: `pystac-client` (`from pystac_client import Client; Client.open(STAC_URL)`).
  - Auth: none. Underlying COG assets fetched directly from AWS S3 over HTTPS via `rasterio` (`MemoryFile`, range reads).
  - Configured via env: `STAC_URL` in `scripts/config.py:22`.
  - Used in: `scripts/04_pixel_analysis.py:39` (single-scene NDVI/NDWI pixel analysis) and `scripts/10_compute_ndvi_analytics.py:28` (5-year monthly time series with cloud filter `CLOUD_MAX = 15`).

**Basemap Tiles (no key):**
- Esri ArcGIS Online World Imagery - Satellite basemap raster tiles.
  - Endpoint: `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`
  - Used in: `scripts/03_make_folium_map.py` (Folium tile layer), `scripts/05_make_pdf_map.py` via `contextily`, `dashboard/editor.html:243`, and embedded into `outputs/kaduveti_map.html`.
- OpenStreetMap standard tiles - Secondary basemap option.
  - Endpoint: `https://tile.openstreetmap.org/{z}/{x}/{y}.png`
  - Used in: Folium-generated `outputs/kaduveti_map.html`.

**LLM:**
- Google Gemini (Generative Language API).
  - SDK/Client: `google-generativeai` ≥ 0.8.0.
  - Default model: `gemini-2.5-flash` (override via `GEMINI_MODEL`, `scripts/config.py:15`).
  - Auth: API key in env var `GEMINI_API_KEY` (`scripts/config.py:14`).
  - Used in: `scripts/14_generate_health_pdf.py:78-89` (`call_llm`) — generates a bilingual EN/TA agronomy narrative, requested with `response_mime_type="application/json"` and a 20-second request timeout.
  - Failure mode: `RuntimeError("No GEMINI_API_KEY")` when key is missing; CLI flag `--no-llm` (used by `make report`) routes to `fallback_narrative()` and silently degrades.

**Frontend CDNs (libraries fetched at runtime by static HTML):**
- `unpkg.com` - Leaflet 1.9.4, leaflet-draw 1.0.4, `@turf/turf` 7.0.0.
- `cdn.jsdelivr.net` - Leaflet 1.9.3, Bootstrap 5.2.2, Font Awesome 6.2.0, Chart.js 4.4.4, leaflet-measure 2.1.7, Folium rotate CSS.
- `cdnjs.cloudflare.com` - Leaflet.awesome-markers 2.0.2.
- `code.jquery.com` - jQuery 3.7.1 (Folium dependency).
- `netdna.bootstrapcdn.com` - Bootstrap 3 glyphicons CSS (Folium dependency).
- `fonts.googleapis.com` / `fonts.gstatic.com` - IBM Plex Sans + IBM Plex Mono (`outputs/dashboard.html:6-9`, `dashboard/editor.html:7-9`).

## Data Storage

**Databases:**
- None. The project is filesystem-only.

**File Storage:**
- Local filesystem only.
  - `data/raw/` - Hand-authored GeoJSON inputs.
  - `data/processed/` - Pipeline outputs (`kaduveti_farm.geojson`, `actions.json`, `benchmark.json`, `ndvi_analytics.json`, `trees_summary.json`, `trees.geojson`, `climate_summary.json`).
  - `data/climate/` - Cached daily climate pulls (gitignored: `.gitignore:3`).
  - `data/rasters/cache/` - Cached Sentinel-2 raster tiles/thumbnails (gitignored: `.gitignore:4`).
  - `outputs/` - HTML dashboards, Markdown reports, PNGs, PDFs.
  - `outputs/health-cards/*.pdf` - Generated PDFs (gitignored: `.gitignore:5`).

**Caching:**
- Filesystem-based caches under `data/climate/` and `data/rasters/cache/`. Per-month STAC + raster results in `scripts/10_compute_ndvi_analytics.py` (per the inline comment "Results cached per month"). No Redis/Memcached.

## Authentication & Identity

**Auth Provider:**
- None. There are no end-user accounts, sessions, login pages, or identity providers. All external APIs except Gemini are unauthenticated. Gemini access uses a static API key loaded from `.env` via `python-dotenv`.

## Monitoring & Observability

**Error Tracking:**
- None. No Sentry / Rollbar / Bugsnag / Datadog SDK present.

**Logs:**
- Plain `print()` statements throughout the pipeline (e.g. `scripts/04_pixel_analysis.py`, `scripts/10_compute_ndvi_analytics.py`, `scripts/run_app.py:33-37`). No structured logger, no log files written.

## CI/CD & Deployment

**Hosting:**
- None configured. Outputs are static and intended to be opened locally or served via `python3 scripts/run_app.py` (`Makefile:51-52`).

**CI Pipeline:**
- None. No `.github/workflows/`, `.gitlab-ci.yml`, `circleci/`, `azure-pipelines.yml`, or pre-commit configuration detected.

## Environment Configuration

**Required env vars:**
- `GEMINI_API_KEY` - Required only when generating the LLM-narrated farm-health PDF without `--no-llm`. All other variables have working defaults.

**Optional env vars (all defaulted in `scripts/config.py`):**
- `GEMINI_MODEL` (default `gemini-2.5-flash`).
- `OPEN_METEO_BASE`, `OPEN_METEO_ARCHIVE`, `NASA_POWER_BASE`, `ISRIC_BASE`, `STAC_URL` - Override API base URLs (e.g. for proxying or pinning a mirror).
- `FARM_LAT`, `FARM_LON` (default `11.317`, `79.888`) - Farm centroid used by climate, soil, and STAC searches.
- `BENCHMARK_RADIUS_M` (default `2000`) - Neighbour benchmark buffer in `scripts/12_neighbor_benchmark.py`.
- `LANG_DEFAULT` (default `ta`) - Default UI/PDF language (Tamil).

**Secrets location:**
- `.env` at project root (gitignored). No secret manager, no vault, no platform secret store. README references a missing `.env.example` template (`README.md:51-53`); the template file itself is not currently committed.

## Webhooks & Callbacks

**Incoming:**
- None. The local dev server `scripts/run_app.py` only serves static files and a single `/` → `/outputs/dashboard.html` redirect; it has no API surface.

**Outgoing:**
- None. The project does not POST to or trigger third-party webhooks.

---

*Integration audit: 2026-05-10*
