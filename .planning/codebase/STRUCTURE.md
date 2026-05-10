# Codebase Structure

**Analysis Date:** 2026-05-10

## Directory Layout

```
kaduveti/
├── Makefile                              # Pipeline orchestrator (validate/core/analytics/rules/dashboard/report/build/serve)
├── README.md                             # Project overview
├── requirements.txt                      # Python deps (geopandas, rasterio, folium, weasyprint, …)
├── .env                                  # Local secrets / API config (NOT committed)
├── .gitignore
│
├── scripts/                              # All Python pipeline + helper scripts
│   ├── config.py                         # .env loader, exposes constants
│   ├── run_app.py                        # Local http.server viewer (port 8090)
│   ├── validate_i18n.py                  # i18n key-parity check
│   ├── ingest_editor_geojson.py          # Editor → data/raw/crop_blocks.geojson
│   ├── 01_validate.py                    # Topology / containment / overlap / area checks
│   ├── 02_compute_areas.py               # UTM area calc → data/processed/kaduveti_farm.geojson
│   ├── 03_make_folium_map.py             # outputs/kaduveti_map.html (Leaflet)
│   ├── 04_pixel_analysis.py              # Sentinel-2 NDVI/NDWI heatmaps + stats
│   ├── 05_make_pdf_map.py                # A4 300 DPI cartographic PDF
│   ├── 06_env_profile.py                 # Open-Meteo + NASA POWER + ISRIC snapshot
│   ├── 07_fetch_timeseries.py            # 5-yr monthly S2 cache (data/processed/monthly/, thumbnails/)
│   ├── 08_build_dashboard.py             # Legacy v1 dashboard builder (retained)
│   ├── 09_fetch_climate_daily.py         # 10-yr daily history + 14-day forecast
│   ├── 10_compute_ndvi_analytics.py      # Phenology / anomalies / YoY / distributions
│   ├── 11_count_trees.py                 # NDVI peak detection per block
│   ├── 12_neighbor_benchmark.py          # Farm vs 2 km annulus
│   ├── 13_run_rules_engine.py            # YAML rules → actions.json
│   ├── 14_generate_health_pdf.py         # Bilingual health-card PDF (Jinja2 + WeasyPrint)
│   ├── 15_build_dashboard_v2.py          # Single-file 8-page dashboard.html
│   └── __pycache__/
│
├── data/
│   ├── raw/                              # Source-of-truth GeoJSON (EPSG:4326)
│   │   ├── farm_boundary.geojson
│   │   ├── crop_blocks.geojson
│   │   └── features_point.geojson
│   ├── processed/                        # Pipeline-derived JSON / GeoJSON
│   │   ├── kaduveti_farm.geojson         # Unified, area-tagged, GEE-ready
│   │   ├── ndvi_timeseries.json
│   │   ├── ndvi_analytics.json
│   │   ├── trees.geojson
│   │   ├── trees_summary.json
│   │   ├── benchmark.json
│   │   ├── climate_summary.json
│   │   ├── actions.json                  # Rules-engine output
│   │   ├── monthly/                      # YYYY-MM.json — Sentinel-2 per-month cache
│   │   └── benchmark/                    # YYYY-MM.json — neighbour comparison cache
│   ├── climate/                          # Open-Meteo CSV + JSON
│   │   ├── daily_2015.csv … daily_2026.csv
│   │   └── forecast_14d.json
│   └── rasters/
│       └── thumbnails/                   # YYYY-MM.png — RGB previews embedded in dashboard
│
├── outputs/                              # Human-facing artefacts
│   ├── index.html                        # Showcase landing page (302 lines)
│   ├── dashboard.html                    # Single-file 8-page dashboard (775 lines)
│   ├── kaduveti_map.html                 # Folium interactive map
│   ├── kaduveti_farm_map.pdf             # A4 cartographic PDF
│   ├── validation_report.md
│   ├── env_report.md
│   ├── env_profile.json
│   ├── ndvi_stats.json
│   ├── ndvi_ndwi_heatmap.png
│   ├── block_ndvi_stats.png
│   └── health-cards/                     # health_YYYY-MM-DD.pdf
│
├── rules/                                # YAML decision rules (rules-engine input)
│   ├── irrigation.yaml
│   ├── drought.yaml
│   ├── heat_stress.yaml
│   ├── pests.yaml
│   ├── sowing.yaml
│   ├── harvest.yaml
│   ├── anomaly.yaml
│   └── benchmark.yaml
│
├── templates/                            # Jinja2 templates for health PDF
│   ├── health_card.html
│   └── health_card.css
│
├── i18n/                                 # English + Tamil string bundles
│   ├── en.json
│   └── ta.json
│
├── dashboard/                            # Hand-written HTML tools
│   └── editor.html                       # Leaflet polygon editor (read by run_app.py)
│
├── tickets/                              # Muon-style ticket markdowns (T-NNNNNN.md)
│   ├── last_ticket_id
│   └── T-000001.md … T-000017.md
│
├── muontickets/                          # Muon tickets system (vendored / submodule)
│
├── Kaduvetti.qgz                         # QGIS project file
├── kaduveti-vector.qmd                   # QGIS layer style
├── farm-area1.csv                        # Source farm-area inputs
├── farm-coordinates.xlsx
└── Book1.csv
```

## Directory Purposes

**`scripts/`:**
- Purpose: Every executable Python lives here — pipeline stages, the local web server, and helpers.
- Contains: 15 numbered pipeline scripts + 4 unnumbered helpers (`config.py`, `run_app.py`, `validate_i18n.py`, `ingest_editor_geojson.py`).
- Key files: `scripts/config.py`, `scripts/run_app.py`, `scripts/15_build_dashboard_v2.py`, `scripts/13_run_rules_engine.py`.

**`data/raw/`:**
- Purpose: Source-of-truth GeoJSON, edited only by humans (QGIS, the polygon editor, or `ingest_editor_geojson.py`).
- Contains: `farm_boundary.geojson`, `crop_blocks.geojson`, `features_point.geojson` — all in EPSG:4326.
- Key files: `data/raw/crop_blocks.geojson` (the most-edited layer).

**`data/processed/`:**
- Purpose: Pipeline-derived state. Free to delete and regenerate.
- Contains: top-level JSON/GeoJSON aggregates plus `monthly/` and `benchmark/` per-month caches.
- Key files: `data/processed/kaduveti_farm.geojson`, `data/processed/actions.json`, `data/processed/ndvi_analytics.json`, `data/processed/monthly/YYYY-MM.json`.

**`data/climate/`:**
- Purpose: Open-Meteo daily history + 14-day forecast cache.
- Contains: one CSV per year (`daily_YYYY.csv`, 2015–2026) and `forecast_14d.json`.
- Key files: `data/climate/forecast_14d.json` (consumed by rules engine).

**`data/rasters/thumbnails/`:**
- Purpose: PNG RGB previews per month for the dashboard "history" strip.
- Contains: `YYYY-MM.png` files (one per Sentinel-2 month).
- Key files: latest months are inlined as base64 into `outputs/dashboard.html`.

**`outputs/`:**
- Purpose: Final, shareable artefacts. Each is self-contained.
- Contains: HTML dashboards, PDF maps, Markdown reports, JSON snapshots, and `health-cards/` PDFs.
- Key files: `outputs/dashboard.html` (775 lines), `outputs/index.html`, `outputs/kaduveti_farm_map.pdf`.

**`rules/`:**
- Purpose: Declarative agronomic rules consumed by `13_run_rules_engine.py`.
- Contains: One YAML per rule family (irrigation, drought, heat_stress, pests, sowing, harvest, anomaly, benchmark).
- Key files: `rules/irrigation.yaml` is the canonical example of the schema documented at `scripts/13_run_rules_engine.py:1`.

**`templates/`:**
- Purpose: Jinja2 + CSS for the health-card PDF.
- Contains: `health_card.html` (template), `health_card.css` (styles inlined into the rendered HTML).
- Key files: `templates/health_card.html`.

**`i18n/`:**
- Purpose: English + Tamil string bundles for the dashboard.
- Contains: `en.json`, `ta.json` — must have identical key paths (`scripts/validate_i18n.py`).
- Key files: both files; neither is canonical, both are required.

**`dashboard/`:**
- Purpose: Hand-authored HTML tools that the dashboard build does not regenerate.
- Contains: `editor.html` — a Leaflet-based polygon editor exposed via `scripts/run_app.py`.
- Key files: `dashboard/editor.html`.

**`tickets/`:**
- Purpose: Muon-style ticket history for the project (one Markdown per task, frontmatter + acceptance criteria).
- Contains: `T-000001.md` … `T-000017.md` and `last_ticket_id`.
- Key files: `tickets/last_ticket_id` (must be incremented on new ticket creation).

**`muontickets/`:**
- Purpose: Muon tickets tooling (vendored alongside the project).
- Contains: external utility, not part of the data pipeline.

## Key File Locations

**Entry Points:**
- `Makefile`: every common workflow (`make build`, `make serve`, `make all`).
- `scripts/run_app.py`: local web viewer (`make serve`).
- `scripts/01_validate.py` … `scripts/15_build_dashboard_v2.py`: individually runnable pipeline stages.

**Configuration:**
- `.env`: secrets and API base overrides (not committed; loaded by `scripts/config.py`).
- `scripts/config.py`: canonical config surface (`FARM_LAT`, `FARM_LON`, `BENCHMARK_RADIUS_M`, `OPEN_METEO_BASE`, `STAC_URL`, `GEMINI_API_KEY`, …).
- `requirements.txt`: pinned-floor Python dependencies.
- `Kaduvetti.qgz`, `kaduveti-vector.qmd`: QGIS project / styling for human GIS work.

**Core Logic:**
- `scripts/02_compute_areas.py`: canonical geometry → `data/processed/kaduveti_farm.geojson`.
- `scripts/13_run_rules_engine.py` + `rules/*.yaml`: state → bilingual actions.
- `scripts/15_build_dashboard_v2.py`: state → `outputs/dashboard.html`.
- `scripts/14_generate_health_pdf.py` + `templates/health_card.*`: state → bilingual PDF.

**Testing:**
- No test framework configured. Validation is enforced by `scripts/01_validate.py` (geometry) and `scripts/validate_i18n.py` (string parity). `outputs/validation_report.md` is the test artefact.

## Naming Conventions

**Files:**
- Pipeline scripts: `NN_snake_case.py` where `NN` is a zero-padded execution-order index (01–15). Example: `scripts/07_fetch_timeseries.py`.
- Non-pipeline scripts: `snake_case.py` with no number prefix. Example: `scripts/run_app.py`, `scripts/ingest_editor_geojson.py`, `scripts/validate_i18n.py`, `scripts/config.py`.
- Per-month cache files: `YYYY-MM.json` / `YYYY-MM.png`. Example: `data/processed/monthly/2024-08.json`.
- Per-year climate files: `daily_YYYY.csv`. Example: `data/climate/daily_2024.csv`.
- Health PDFs: `health_YYYY-MM-DD.pdf`. Example: `outputs/health-cards/health_2026-05-06.pdf`.
- Tickets: `T-NNNNNN.md` (six-digit, zero-padded). Example: `tickets/T-000017.md`.

**Directories:**
- All-lowercase, single word where possible (`scripts/`, `data/`, `outputs/`, `rules/`, `templates/`, `i18n/`, `dashboard/`, `tickets/`).
- Two-tier data: `data/<stage>/` then optional per-month subdir (`data/processed/monthly/`, `data/processed/benchmark/`, `data/rasters/thumbnails/`).

**Other:**
- YAML rule IDs: `snake_case` matching the agronomic concept (`paddy_irrigation_deficit`, `mango_water_stress`, `skip_irrigation_wet`).
- i18n keys: dotted nested (`nav.today`, `metrics.ndvi.label`); lowercase camelCase or snake_case discouraged — follow existing keys in `i18n/en.json`.

## Where to Add New Code

**New pipeline stage:**
- Pick the next free `NN_` prefix (current max is 15) and add `scripts/16_<verb>_<noun>.py`.
- Read inputs from `data/processed/` and/or `data/raw/`; write outputs to `data/processed/<new_artifact>.json`.
- Add a `make`-target line in `Makefile` and chain it into the appropriate meta-target (`analytics` or `rules` or `dashboard`).
- Update `scripts/15_build_dashboard_v2.py` if the new artefact should surface in the UI.

**New rule:**
- Add an entry to an existing thematic file in `rules/` if it fits (e.g. `rules/irrigation.yaml`), otherwise create `rules/<theme>.yaml` with a top-level `rules:` list.
- Mandatory keys: `id`, `priority`, `severity`, `scope`, `when`, `narrative_en`, `narrative_ta`, `action_en`, `action_ta`, `evidence`.
- Re-run `make rules` to regenerate `data/processed/actions.json`.

**New i18n string:**
- Add the key to **both** `i18n/en.json` and `i18n/ta.json`.
- Run `python3 scripts/validate_i18n.py` to confirm key parity.
- Reference via the dashboard `t()` helper inside `scripts/15_build_dashboard_v2.py`.

**New external API integration:**
- Add base URL to `scripts/config.py` with an `os.getenv("…", "<default>")` line.
- Wrap calls in try/except returning `None`/`{}` (pattern from `scripts/06_env_profile.py:21`).
- Place fetch + caching code in a numbered fetcher (e.g. a new `09b_…` if augmenting climate, or a new `NN_` stage).

**New dashboard page:**
- Edit `scripts/15_build_dashboard_v2.py` — the file owns the entire HTML template assembly.
- Add the page key to `nav` in both `i18n/en.json` and `i18n/ta.json`.
- If the page needs a new metric, add a glossary entry to `i18n/*.json` so the `ⓘ` modal works.

**New static report / artefact:**
- Write to `outputs/<artifact>.{html,pdf,md,json}`. Match the self-contained convention (inline assets, only CDN externals).
- Link from `outputs/index.html` if it should appear in the showcase landing page.

**New raw layer:**
- Add the GeoJSON to `data/raw/<name>.geojson` (EPSG:4326).
- `scripts/02_compute_areas.py` auto-discovers via `glob(str(RAW_DIR / "*.geojson"))`, so it will be merged into `data/processed/kaduveti_farm.geojson` automatically.
- Update `scripts/01_validate.py` if topology rules differ for the new layer.

**New ticket:**
- Read `tickets/last_ticket_id`, increment, create `tickets/T-NNNNNN.md` with the standard frontmatter (see `tickets/T-000017.md` for the canonical shape), then bump `last_ticket_id`.

## Special Directories

**`data/processed/`:**
- Purpose: Pipeline-derived state.
- Generated: Yes — by stages 02, 07, 09, 10, 11, 12, 13.
- Committed: Currently committed (artefacts present in working tree); safe to delete via `make clean`.

**`data/rasters/thumbnails/`:**
- Purpose: Per-month RGB previews from Sentinel-2.
- Generated: Yes — by `scripts/07_fetch_timeseries.py`.
- Committed: Yes (kept so dashboard rebuilds work without re-fetching).

**`data/climate/`:**
- Purpose: Open-Meteo daily history + 14-day forecast cache.
- Generated: Yes — by `scripts/09_fetch_climate_daily.py`.
- Committed: Yes (CSV per year is small and avoids re-hitting the API).

**`outputs/`:**
- Purpose: Final shareable artefacts.
- Generated: Yes — by `make build` (and `make report`).
- Committed: Yes — `outputs/dashboard.html`, `outputs/kaduveti_map.html`, the PDF, and reports are checked in so the project is browsable from GitHub without running anything.

**`muontickets/`:**
- Purpose: Vendored Muon tickets system.
- Generated: No.
- Committed: Yes (vendored alongside the project; not part of the data pipeline).

**`__pycache__/`:**
- Purpose: Python bytecode cache.
- Generated: Yes (by Python).
- Committed: Should be ignored (verify `.gitignore`).

**`.venv/`:**
- Purpose: Local Python virtualenv.
- Generated: Yes (by the user).
- Committed: No (ignored).

---

*Structure analysis: 2026-05-10*
