# Codebase Concerns

**Analysis Date:** 2026-05-10

## Tech Debt

**Two parallel dashboard builders:**
- Issue: Two complete, divergent dashboard generators ship in the repo. `scripts/08_build_dashboard.py` (950 LOC, builds Inter-fonted dashboard) and `scripts/15_build_dashboard_v2.py` (882 LOC, builds the IBM Plex–fonted "v2" dashboard) both produce HTML to `outputs/`. The Makefile `dashboard` target invokes only `15_build_dashboard_v2.py`, but `08_build_dashboard.py` still references the legacy `kaduveti_farm.geojson` card list and is not pruned.
- Files: `scripts/08_build_dashboard.py`, `scripts/15_build_dashboard_v2.py`, `Makefile` (`dashboard:` target line ~38)
- Impact: Maintenance burden doubles; bug fixes in one builder silently miss the other; ~1,800 LOC of HTML/CSS/JS templating logic to keep in sync.
- Fix approach: Delete `scripts/08_build_dashboard.py` (and any cross-references in tickets/README). Treat `15_build_dashboard_v2.py` as canonical and rename to `08_build_dashboard.py` once the legacy file is gone.

**Three landing pages with duplicated HTML/CSS:**
- Issue: `outputs/index.html` (302 lines, purple-gradient "project outputs" landing), `outputs/dashboard.html` (775 logical lines, IBM Plex farm dashboard), and `dashboard/editor.html` (polygon editor) each ship their own inline `<style>` block. Design tokens (`--ink`, `--muted`, `--line`, `--accent`, `--bg`, IBM Plex font stack) are redeclared independently in `dashboard/editor.html` (lines 13–22) and inside the `CSS` string of `scripts/15_build_dashboard_v2.py` (lines 89–102). `outputs/index.html` uses an entirely different palette (`#667eea`/`#764ba2` purple gradient) with no shared tokens at all.
- Files: `outputs/index.html` (lines 7–141 inline style), `outputs/dashboard.html` (generated; tokens defined at top of `<style>`), `dashboard/editor.html` (lines 12–95 inline style), `scripts/15_build_dashboard_v2.py` (`CSS = """..."""` at line 88)
- Impact: Brand drift between editor and dashboard; any token change requires editing two source-of-truth strings (the static `editor.html` and the Python CSS literal); landing page (`index.html`) is visually disconnected from the rest of the product.
- Fix approach: Extract a single `dashboard/tokens.css` (or `assets/tokens.css`); have both `editor.html` and the v2 builder `<link>` it. Regenerate `outputs/index.html` from the same builder so it shares the palette, or retire it entirely (the `run_app.py` server already redirects `/` directly to `dashboard.html`, so `index.html` is unreferenced from the served route).

**Ticket-numbered script naming with implicit ordering:**
- Issue: Scripts are numbered `01_validate.py` … `15_build_dashboard_v2.py`. The numbering encodes pipeline order (Makefile depends on it: `core` → `analytics` → `rules` → `dashboard`) but is not enforced or documented as a contract. `04_pixel_analysis.py` is a snapshot prototype superseded by `07_fetch_timeseries.py`/`10_compute_ndvi_analytics.py`; `06_env_profile.py` and `09_fetch_climate_daily.py` both fetch climate but only one writes the file `13_run_rules_engine.py` consumes (`data/climate/forecast_14d.json`). Renumbering anything breaks tickets and the Makefile.
- Files: `scripts/01_validate.py` through `scripts/15_build_dashboard_v2.py`, `Makefile` (all phony targets)
- Impact: Cannot insert a new step without renaming everything downstream; new contributors have to read every script to figure out which number is "live" vs. legacy.
- Fix approach: Rename to descriptive verbs (`validate.py`, `compute_areas.py`, `fetch_timeseries.py`, `compute_ndvi_analytics.py`, `run_rules.py`, `build_dashboard.py`). Either keep numeric prefixes only at the Makefile level, or use a typed `pipeline.py` driver that imports each step.

**No automated tests:**
- Issue: Zero `test_*.py` / `*_test.py` files in the project (the embedded `muontickets/` git submodule has tests, but those belong to a different project). `scripts/13_run_rules_engine.py` ships an in-script `--dry-run` (line 289) with hardcoded fake context — that's the only "test" surface.
- Files: entire `scripts/` directory; no `tests/` folder exists at the repo root.
- Impact: Refactors of the rules engine, NDVI analytics, or the dashboard builder cannot be verified safely. Silent regressions are likely (e.g. an `eval_condition` change can easily flip rule firing in `scripts/13_run_rules_engine.py` lines 64–84 without warning).
- Fix approach: Add `tests/` with `pytest`. Start with: rule-engine fixtures (golden `actions.json` for synthetic context), GeoJSON validation round-trip, NDVI analytics rolling/baseline math (`scripts/10_compute_ndvi_analytics.py`), i18n key parity (already covered by `scripts/validate_i18n.py` but not run in CI).

**Stray repo-root artefacts unrelated to project:**
- Issue: Top-level repo contains directories and binary artefacts that look like they were imported by mistake during the initial `git init`: `Arnis Kodakkaranmulai/`, `Arnis World 1/` (Minecraft worlds with `level.dat`, `behavior_packs/`, `region/`), `muontickets/` (a separate git repo with its own `.git`), `Book1.csv` (52 bytes, dummy), `Kaduvetti.qgz` (QGIS project), `farm-coordinates.xlsx`, `kaduveti-vector.qmd`.
- Files: `/Arnis Kodakkaranmulai/`, `/Arnis World 1/`, `/muontickets/` (nested git repo — `muontickets/.git` is a gitfile pointing elsewhere), `/Book1.csv`, `/farm-area1.csv`, `/farm-coordinates.xlsx`, `/Kaduvetti.qgz`, `/kaduveti-vector.qmd`
- Impact: Confuses new contributors, bloats clones, embeds someone else's repo as a submodule-by-accident. The `Kaduvetti.qgz` and `farm-coordinates.xlsx` files are arguably the upstream source-of-truth for the GeoJSON in `data/raw/` — leaving them in the repo root with no README link is fragile.
- Fix approach: Move `Kaduvetti.qgz`, `farm-coordinates.xlsx`, `kaduveti-vector.qmd` into a `source/` or `qgis/` directory documented in `README.md`. Delete or move the `Arnis*` Minecraft worlds. Decide whether `muontickets/` belongs as a git submodule or should be removed; never ship a nested `.git` reference unintentionally.

**Inline 26 MB dashboard HTML:**
- Issue: `outputs/dashboard.html` is 26 MB (775 logical lines but the JS literal `FARM_DATA = {...}` on line 286 inlines all NDVI analytics, climate, benchmark, GeoJSON, and base64-encoded PNG thumbnails in one giant payload). The thumbnail directory `data/rasters/thumbnails/` alone is 9.8 MB across 60 PNGs (~165 KB each), all of which are base64-encoded into `dashboard.html` via `b64_image()` in `scripts/15_build_dashboard_v2.py` line 27.
- Files: `outputs/dashboard.html` (line 286 single JS literal), `scripts/15_build_dashboard_v2.py` (lines 27–30, 79)
- Impact: Page weight is ~26 MB on first load before any rendering; base64 inflates 9.8 MB of PNG to ~13 MB plus JSON overhead; browser JSON.parse of the inlined `FARM_DATA` blocks the main thread; impossible to cache thumbnails individually.
- Fix approach: Reference `data/rasters/thumbnails/*.png` by relative path from `dashboard.html` (the `run_app.py` server already serves the whole repo). Lazy-load NDVI analytics / climate JSON via `fetch()` from `data/processed/*.json`. Reserve inlined data for items genuinely needed at first paint.

**`scripts/04_pixel_analysis.py` is a 504-line snapshot tool kept around but not in the build:**
- Issue: Not invoked by any Makefile target. Its outputs (`outputs/ndvi_ndwi_heatmap.png`, `outputs/block_ndvi_stats.png`, `outputs/ndvi_stats.json`) are stale, snapshot-only, and superseded by the time-series pipeline (`07_fetch_timeseries.py` + `10_compute_ndvi_analytics.py`).
- Files: `scripts/04_pixel_analysis.py`
- Impact: Reads as live code to anyone scanning `scripts/`; uses different cloud thresholds (`CLOUD_MAX = 15` vs. the time-series script's `60`), different date windows hard-coded (`DATE_START = "2025-11-01"`), and different farm coordinates (also hardcoded).
- Fix approach: Move to `scripts/legacy/` or delete. If retained, gate behind an explicit Make target and document its purpose.

## Known Bugs

**No `TODO`/`FIXME`/`HACK`/`XXX` comments found in `scripts/`, `dashboard/`, `rules/`, `templates/`** (grep returned zero hits). The risks below come from code reading, not author-flagged debt.

**Forecast file naming convention is undocumented:**
- Symptoms: `scripts/13_run_rules_engine.py` line 131 reads `data/climate/forecast_14d.json` but `data/climate/` is in `.gitignore` so a fresh clone has nothing for the rules engine to evaluate. `scripts/09_fetch_climate_daily.py` is the producer; if a user runs `make rules` before `make analytics`, every rule with a `forecast.*` predicate silently evaluates to `None` and no rules fire.
- Files: `scripts/13_run_rules_engine.py` (line 131, line 140 `forecast.get("daily", {})`), `scripts/09_fetch_climate_daily.py`, `.gitignore` (line 3)
- Trigger: `make rules` on a fresh clone, or after `make clean` (which removes `data/processed/*.json` but not `data/climate/`).
- Workaround: Always run `make build` (full pipeline) instead of subtargets.

**`data/processed/benchmark/2021-06.json` … `2025-12.json` are 57-byte placeholders:**
- Symptoms: 60 monthly benchmark files all weigh exactly 57 bytes (likely `{"latest_percentile": null, "latest_delta": null}` or similar). The `12_neighbor_benchmark.py` script appears to never have actually computed neighbor stats.
- Files: `data/processed/benchmark/*.json`, `scripts/12_neighbor_benchmark.py`
- Trigger: Any rule using `benchmark.latest_percentile` (e.g. `rules/benchmark.yaml`) silently fails to fire.
- Workaround: Treat current benchmark output as placeholder data; do not display in UI without a non-null guard.

## Security Considerations

**`.env` contains a real `GEMINI_API_KEY`:**
- Risk: The repo is fresh from `git init` and `.env` is correctly listed in `.gitignore` (line 1), so the key is not currently tracked. However, `git status -uall` should be checked before pushing; any contributor who copies `.env` into a docker image, screenshot, or prompt could leak it.
- Files: `.env` (untracked, contains `GEMINI_API_KEY`, `GEMINI_MODEL`, `OPEN_METEO_BASE`, `OPEN_METEO_ARCHIVE`, `NASA_POWER_BASE`, `ISRIC_BASE`, `STAC_URL`, `FARM_LAT`, `FARM_LON`, `BENCHMARK_RADIUS_M`, `LANG_DEFAULT`), `.gitignore` (line 1), `scripts/config.py` (lines 14, 49 — already masks the key in `summary()`)
- Current mitigation: `.gitignore` covers `.env`; `scripts/config.py` `_mask()` redacts the key when printing.
- Recommendations: (1) Add `.env.example` with `GEMINI_API_KEY=` (empty) so new contributors know the schema without leaking the real key. (2) Add a pre-commit hook (`gitleaks` or `detect-secrets`) since the repo is brownfield and has not been audited. (3) Document in `README.md` that `.env` must never be committed and rotate the current key after sharing the repo with others.

**Local dev server binds 127.0.0.1 with no auth (correct, but worth flagging):**
- Risk: `scripts/run_app.py` uses `http.server.SimpleHTTPRequestHandler` with `directory=ROOT`. It defaults to `127.0.0.1:8090` (Makefile) which is fine for local dev, but anyone overriding `--host 0.0.0.0` exposes the entire repo (including the unignored `data/processed/`, `outputs/`, and any working files) on the LAN. There is no path traversal protection beyond `SimpleHTTPRequestHandler`'s default, no auth, no TLS.
- Files: `scripts/run_app.py`, `Makefile` (`serve:` target)
- Current mitigation: Default host is `127.0.0.1`.
- Recommendations: Add a `--host 0.0.0.0` warning print, or refuse non-loopback bind without `--allow-public`. Document that `outputs/health-cards/*.pdf` and `data/processed/*.json` will be served as-is.

**No SRI on CDN scripts:**
- Risk: `outputs/dashboard.html` (and the v2 builder template at `scripts/15_build_dashboard_v2.py` lines 843–846) loads `https://cdn.jsdelivr.net/npm/chart.js@4.4.4`, `https://unpkg.com/leaflet@1.9.4/...`, and `https://fonts.googleapis.com/css2?...` without `integrity=` / `crossorigin="anonymous"` Subresource Integrity hashes. `dashboard/editor.html` lines 10–11 and 225–227 do the same for Leaflet, Leaflet.Draw, and Turf.
- Files: `outputs/dashboard.html` (lines 7–12), `dashboard/editor.html` (lines 7–11, 225–227), `scripts/15_build_dashboard_v2.py` (lines 841–846), `scripts/08_build_dashboard.py` (lines 98–100)
- Current mitigation: None.
- Recommendations: Either add SRI hashes (`integrity="sha384-..."`) or vendor the libraries locally under `dashboard/vendor/`. Vendoring also removes the CDN dependency for offline farm visits — consistent with the user-facing claim "✓ Works offline" on `outputs/index.html` line 191.

## Performance Bottlenecks

**Three CDN fonts/libraries fetched on every page load:**
- Problem: `outputs/dashboard.html` fetches IBM Plex Sans + IBM Plex Mono from Google Fonts (`fonts.googleapis.com` + `fonts.gstatic.com`), Leaflet 1.9.4 CSS+JS from `unpkg.com`, and Chart.js 4.4.4 from `cdn.jsdelivr.net`. Three different CDNs = three DNS lookups + three TLS handshakes.
- Files: `outputs/dashboard.html` (lines 7–12), `dashboard/editor.html` (lines 7–11 + 225–227 also pulls Leaflet.Draw and Turf), `scripts/15_build_dashboard_v2.py` (lines 841–846)
- Cause: Builder string literal embeds CDN URLs.
- Improvement path: Vendor `leaflet@1.9.4`, `chart.js@4.4.4`, `leaflet-draw@1.0.4`, `@turf/turf@7.0.0` under `dashboard/vendor/` and self-host IBM Plex (or use a system font stack fallback that only loads Plex when present). Saves ~3 round trips on first paint, ~600 KB of font/library bytes from third-party origins, and removes a hard runtime dependency on third-party uptime.

**26 MB inline dashboard HTML** (covered above under Tech Debt — repeated here as a perf concern):
- Problem: `outputs/dashboard.html` ships 26 MB inline because base64 thumbnail data is embedded.
- Files: `outputs/dashboard.html`, `scripts/15_build_dashboard_v2.py` line 79.
- Cause: `b64_image()` and `gather_data()["thumbnails"]` flatten 60 PNGs into the HTML's JS literal.
- Improvement path: Reference thumbnails by `<img src="../data/rasters/thumbnails/2026-04.png">`. The browser will cache them individually; the HTML drops to ~50 KB.

**Chart.js loaded eagerly even when no chart is in viewport:**
- Problem: `outputs/dashboard.html` loads `chart.js@4.4.4` (~80 KB minified) in `<head>` synchronously. The chart it renders (`renderTrendChart` near the file's end) only runs on a tab the user may never open.
- Files: `outputs/dashboard.html` line 11, `scripts/15_build_dashboard_v2.py` line 845.
- Cause: Eager `<script>` tag.
- Improvement path: Add `defer` (immediate fix), or `import()` Chart.js dynamically when the trend tab is first activated.

**Large GeoJSON not simplified, not vector-tiled:**
- Problem: `data/raw/farm_boundary.geojson` (8 KB) and `data/raw/crop_blocks.geojson` (4 KB on disk but only 10 lines — the polygon coordinates are likely on one line at high precision). All four trees layer files are inlined into the dashboard via `gather_data()` (`scripts/15_build_dashboard_v2.py` lines 75–77). When the farm boundary grows or new farms are added, this doesn't scale.
- Files: `data/raw/farm_boundary.geojson`, `data/raw/crop_blocks.geojson`, `data/processed/trees.geojson`, `scripts/15_build_dashboard_v2.py` (`gather_data` lines 65–85).
- Cause: No coordinate-precision pass, no simplification, no MVT/PMTiles output.
- Improvement path: For current single-farm scale, run `mapshaper -simplify 5%` and round coords to 6 decimal places. For multi-farm scale, generate `pmtiles`/`mvt` and switch to `maplibre-gl` (heavier than Leaflet but vector-native).

**No lazy-loading for the months panel:**
- Problem: `load_months_from_cache()` (`scripts/15_build_dashboard_v2.py` lines 33–49) packs 60 monthly Sentinel-2 records, each with its base64-encoded thumbnail, into the HTML. The user only needs the latest month at first paint.
- Files: `scripts/15_build_dashboard_v2.py` lines 33–49 and the JS that consumes `DATA.months`.
- Cause: All-in-one inline data model.
- Improvement path: Emit a small `data/processed/months_index.json` with month labels + thumbnail URLs only; lazy-fetch each month's full record on demand.

**Synthetic NDVI fallback in `04_pixel_analysis.py`:**
- Problem: When the STAC search returns no scene, `04_pixel_analysis.py` falls back to `np.random.default_rng(42).normal(...)` (lines 386–407) to fabricate NDVI/NDWI rasters and writes them to `outputs/ndvi_ndwi_heatmap.png` and `outputs/ndvi_stats.json`. There is a `[Demo mode]` print (line 365) but no flag in the JSON output indicating the values are synthetic.
- Files: `scripts/04_pixel_analysis.py` lines 356–410.
- Cause: Demo-mode shortcut left in production code path.
- Improvement path: Either remove (script is unused by Makefile, see Tech Debt) or refuse to write outputs in demo mode; if writing, embed `"synthetic": true` in `ndvi_stats.json` so downstream consumers can refuse it.

## Fragile Areas

**Hardcoded farm coordinates in 6 places:**
- Files: `scripts/04_pixel_analysis.py` line 34 (`LAT, LON = 11.317, 79.888`), `scripts/06_env_profile.py` line 18 (`LAT, LON = 11.317, 79.888`), `scripts/07_fetch_timeseries.py` line 254, `scripts/08_build_dashboard.py` lines 84–85, `dashboard/editor.html` lines 230–231 (`parseFloat(params.get("lat")) || 11.317`), and the canonical `scripts/config.py` lines 25–26 (`FARM_LAT`, `FARM_LON`).
- Why fragile: Six independent definitions of "where is the farm." Drift is inevitable; the v2 dashboard, `09_fetch_climate_daily.py`, `11_count_trees.py`, `12_neighbor_benchmark.py`, and `14_generate_health_pdf.py` correctly import from `config.py`, but the older scripts hardcode the literal.
- Safe modification: Replace each hardcoded `LAT, LON = 11.317, 79.888` with `from config import FARM_LAT, FARM_LON`. For `dashboard/editor.html`, inject the default via the dashboard builder rather than literal in JS.
- Test coverage: None.

**Rule YAMLs are not validated against any schema:**
- Files: `rules/*.yaml` (8 files: `anomaly.yaml`, `benchmark.yaml`, `drought.yaml`, `harvest.yaml`, `heat_stress.yaml`, `irrigation.yaml`, `pests.yaml`, `sowing.yaml`), `scripts/13_run_rules_engine.py` `load_rules()` line 201.
- Why fragile: `load_rules()` does `yaml.safe_load(p.read_text()) or {}` and `data.get("rules", [])` — any malformed file (typo in `severity`, missing `narrative_en`, wrong `when` predicate name) silently produces no rule firings. `eval_condition` (lines 64–84) silently treats unknown operators as no-op. Unknown `crop_is` values (line 109) silently fail to match. Templating uses `SafeFormat` (line 40) which silently swallows missing keys instead of raising.
- Safe modification: (1) Define a JSON Schema for rules and validate at load time. (2) In `eval_condition`, raise on unknown operators. (3) In `crop_matches`, raise or warn on unknown `desired` value. (4) Add `make validate-rules` to the Makefile and run it in `make build`.
- Test coverage: None. The `--dry-run` mode exercises rule firing against a hand-built context but does not validate schema.

**Static fallback data inside `06_env_profile.py`:**
- Files: `scripts/06_env_profile.py` lines 65–73 (NASA POWER fallback) and 89–106 (ISRIC SoilGrids fallback).
- Why fragile: When external APIs fail, the script returns hard-coded TNAU/ICAR climate normals and soil profile for Nagappattinam, written into `outputs/env_profile.json` with no flag indicating the fall-back happened. A failed network call is logged as `✗ (using static normals)` in stdout but the JSON output looks identical to a real fetch — downstream consumers (`13_run_rules_engine.py` reads `env_profile.json` for soil context) cannot tell the difference. Also: this script does **not** import from `config.py`; it hardcodes `LAT, LON, FARM_NAME, LOCATION` (lines 18–20).
- Safe modification: (1) Add `"source": "fallback_static"` (or `"live_api"`) to the returned dict so `env_profile.json` is self-describing. (2) Switch to `from config import OPEN_METEO_BASE, NASA_POWER_BASE, ISRIC_BASE, FARM_LAT, FARM_LON` so the script honours user overrides.
- Test coverage: None.

**`scripts/07_fetch_timeseries.py` snapshot-NDVI semantics:**
- Files: `scripts/07_fetch_timeseries.py`, `scripts/10_compute_ndvi_analytics.py`.
- Why fragile: The pipeline picks a single best Sentinel-2 scene per month (lowest cloud cover under `CLOUD_MAX = 60`) and uses its NDVI as that month's value. There is **no per-pixel cloud masking via the SCL band** — only a scene-level cloud cover threshold, applied via STAC query (line 73). Monsoon-month NDVI values (e.g. the dip from ~0.55 to ~0.15 visible in `data/processed/ndvi_timeseries.json`) are likely cloud contamination, not real vegetation loss. `10_compute_ndvi_analytics.py` then computes anomalies, percentiles, and rolling means on these contaminated values, and `13_run_rules_engine.py` triggers `ndvi_anomaly_low` based on them.
- Safe modification: (1) Read the SCL band alongside B4/B8, mask pixels with class ∈ {3,8,9,10,11} (cloud shadow, medium-prob cloud, high-prob cloud, thin cirrus, snow) before computing per-pixel NDVI mean. (2) Composite multiple scenes per month (e.g. monthly median) instead of taking the single best. (3) Output a `valid_pixel_pct` field per month and refuse to compute anomalies when it's below a threshold.
- Test coverage: None.

**`make clean` partially undoes the pipeline:**
- Files: `Makefile` `clean:` target.
- Why fragile: Removes `data/processed/{actions,benchmark,ndvi_analytics,trees_summary,trees,climate_summary}.json` and `outputs/dashboard.html`, but does **not** remove `data/processed/monthly/*.json`, `data/processed/benchmark/*.json`, `data/rasters/thumbnails/*.png`, or `data/climate/*.json`. After `make clean && make rules`, the rules engine reads from the still-present `monthly/*.json` cache but sees a deleted `ndvi_analytics.json` — `13_run_rules_engine.py`'s `load_json` (line 45) returns `{}` and rules silently fail.
- Safe modification: Either fully clean (`rm -rf data/processed data/rasters/thumbnails data/climate`) or split into `make clean` (artifacts only) and `make distclean` (all caches).
- Test coverage: None.

## Scaling Limits

**Single-farm assumption baked into config:**
- Current capacity: 1 farm, 3 crop blocks, ~26 acres.
- Limit: `scripts/config.py` exposes one `FARM_LAT`/`FARM_LON`. Every script reads `data/raw/farm_boundary.geojson` (singular). Dashboard builder writes one `outputs/dashboard.html`.
- Scaling path: Promote `farm` to a first-class entity (`farms/<id>/raw/...`, `farms/<id>/processed/...`). Replace `FARM_LAT`/`FARM_LON` with a `farms.yaml` registry. Make `run_app.py` route `/farms/<id>/dashboard.html`.

**Sentinel-2 monthly resolution capped by `CLOUD_MAX`:**
- Current capacity: 60 monthly observations 2021-06 … 2026-04 (`data/processed/monthly/`).
- Limit: Monsoon months (Oct–Dec for Cauvery delta) routinely exceed `CLOUD_MAX = 60` cloud cover and the script returns `status: "no_scene"` for those months — visible as gaps and NDVI drops to ~0.15 in `data/processed/ndvi_timeseries.json`.
- Scaling path: See "snapshot-NDVI semantics" under Fragile Areas — composite multiple scenes per month with SCL masking.

## Dependencies at Risk

**Unpinned floor-only versions in `requirements.txt`:**
- Risk: All 19 dependencies use `>=` floor pins (`geopandas>=0.14`, `rasterio>=1.3`, `numpy>=1.26`, `scikit-image>=0.24`, `weasyprint>=62.0`, `google-generativeai>=0.8.0`, etc.). No upper bounds, no lockfile.
- Impact: A `pip install -r requirements.txt` six months from now can pull a major-version bump that breaks the GDAL/rasterio binding chain (well-known sharp edges) or the `google-generativeai` client (which had breaking changes between 0.8 and 1.0). Reproducibility on a fresh machine is impossible.
- Migration plan: Generate `requirements.lock` (`pip-compile` from `pip-tools`, or `uv pip compile`). Pin `geopandas`, `rasterio`, `pyproj`, `shapely`, `numpy` to known-compatible majors (`<2.0` for numpy until rasterio confirms support). Document the supported Python version (currently `.venv/lib/python3.14` is in the tree — Python 3.14 is bleeding-edge and not all wheels exist for it).

**Python 3.14 venv with no documented minimum version:**
- Risk: `.venv/lib/python3.14/` exists. `requirements.txt` does not declare `python_requires`. `Makefile` uses `python3` from `$PATH`. New contributors with `python3.11` or `python3.12` may hit wheel availability issues (especially for `rasterio`/`weasyprint`).
- Impact: Setup failures on contributor machines.
- Migration plan: Add `pyproject.toml` with `requires-python = ">=3.11,<3.14"`. Document the supported version in `README.md`. Pin `python_version` in `Makefile setup` target.

**`google-generativeai` is the deprecated SDK:**
- Risk: `requirements.txt` line 19 (`google-generativeai>=0.8.0`). Google has deprecated this package in favour of `google-genai`. New features (and eventually security fixes) land only on the new SDK.
- Impact: `scripts/14_generate_health_pdf.py` (the only consumer, line 83 `genai.configure(api_key=GEMINI_API_KEY)`) will need rewriting when the old SDK is sunset.
- Migration plan: Migrate to `google-genai` package and the `genai.Client` API.

## Missing Critical Features

**No composite metrics, only raw values:**
- Problem: Every metric surfaced to the user is a raw scalar — latest NDVI, latest cloud cover, `forecast.water_deficit_mm_14d`, `benchmark.latest_percentile`. There is no derived "Farm Health Score" beyond the placeholder `ndvi.get("farm_health_score")` referenced in `scripts/13_run_rules_engine.py` line 174 (which is never populated by `10_compute_ndvi_analytics.py`).
- Blocks: A non-technical farmer cannot interpret raw NDVI=0.45 vs. NDVI=0.52. The dashboard shows numbers without a normalized 0–100 health/stress/yield-likelihood index. The PDF "health card" template (`templates/health_card.html`) is the closest thing but only renders text from Gemini.
- Fix approach: Compute a composite score per block (e.g. `0.4·percentile_NDVI + 0.3·(1 − water_deficit_norm) + 0.2·(1 − heat_stress_norm) + 0.1·anomaly_clear`) inside `10_compute_ndvi_analytics.py` and write it into `ndvi_analytics.json`'s `farm_health_score` and `block_series.<id>.health_score`. Surface in the dashboard as a single "78 / 100" tile per block.

**No temporal trend visualization for non-NDVI metrics:**
- Problem: NDVI has rolling 3m/12m means (`scripts/10_compute_ndvi_analytics.py`) but climate, benchmark, and water-deficit values are only ever rendered as the latest single number. Dashboard has a Chart.js trend chart only for NDVI farm vs. neighbor.
- Blocks: User cannot see "rainfall vs. ET₀ over the past year" or "benchmark percentile over time."
- Fix approach: Extend `climate_summary.json` and `benchmark/*.json` consumers to expose monthly time series; add Chart.js multi-line panels.

**No per-farm onboarding flow:**
- Problem: Adding a new farm requires (1) editing `.env` for new lat/lon, (2) replacing `data/raw/farm_boundary.geojson` and `data/raw/crop_blocks.geojson`, (3) deleting all caches, (4) re-running the pipeline. The polygon editor (`dashboard/editor.html`) is the closest tool but it only exports — no integration loop.
- Blocks: Cannot demo on a second farm without manual file shuffling.
- Fix approach: Multi-farm config (see Scaling Limits). `dashboard/editor.html` already exports `crop_blocks.geojson`; `scripts/ingest_editor_geojson.py` (2,773 bytes) wires this in but is not Make-targeted.

## Test Coverage Gaps

**Rules engine logic:**
- What's not tested: `eval_condition` operators, `crop_matches` aliases, `evaluate_when` `any`/nested predicates, `format_rule_text` `SafeFormat` swallow behaviour, severity ordering, scope routing (farm vs. block).
- Files: `scripts/13_run_rules_engine.py` lines 64–270.
- Risk: Silent rule mis-firing or rule-skipping after refactor.
- Priority: High — rules drive the action items farmers actually see.

**NDVI analytics math:**
- What's not tested: Rolling mean window edges, monthly baseline percentile computation, anomaly classification thresholds, year-over-year deltas.
- Files: `scripts/10_compute_ndvi_analytics.py`.
- Risk: A subtle off-by-one in rolling window logic silently produces wrong "trend" values surfaced in the dashboard.
- Priority: High.

**GeoJSON validation:**
- What's not tested: `01_validate.py` is a one-shot script but its validity/containment/overlap checks have no unit coverage. Edge case: a multipolygon farm boundary, or a crop block that exactly touches but does not cross the boundary.
- Files: `scripts/01_validate.py`.
- Risk: Future farms with multipolygon boundaries fail silently.
- Priority: Medium.

**Dashboard data assembly:**
- What's not tested: `gather_data()` (`scripts/15_build_dashboard_v2.py` lines 65–85) silently uses `{}` defaults when any input file is missing — the resulting dashboard renders without the missing panel and no warning is logged.
- Files: `scripts/15_build_dashboard_v2.py`.
- Risk: Forgotten pipeline step → quiet "missing data" UI.
- Priority: Medium — should at least log which inputs were absent.

**i18n key parity is run only on demand:**
- What's not tested: `scripts/validate_i18n.py` exists and works (`make validate` runs it) but is not enforced in CI (no CI is configured for this repo).
- Files: `scripts/validate_i18n.py`, `i18n/en.json` (12.9 KB), `i18n/ta.json` (21.8 KB).
- Risk: A developer adds an English string, ships, Tamil falls behind; native-Tamil-only users see English fallback in production.
- Priority: Medium — the script exists, just needs CI wiring.

---

*Concerns audit: 2026-05-10*
