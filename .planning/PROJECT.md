# Kaduveti Farm — Geospatial Analytics & Decision Support

## What This Is

A geospatial analytics workbench for a single 26-acre family farm in Sirkazhi, Tamil Nadu. It ingests satellite imagery, weather, soil and rule-based agronomy logic, runs a 15-step Python pipeline, and renders interactive maps, dashboards, and printable health-card PDFs in Tamil and English for the farm owner and visiting agronomists. Static-HTML output is the deploy target — no backend server beyond cron-runnable Python scripts.

## Core Value

Turn raw satellite, weather, and soil signals into **explainable agronomic decisions** for one specific farm — every metric on the dashboard must trace back to a rule the owner or agronomist can read in plain language.

## Requirements

### Validated

<!-- Inferred from existing code already on disk and committed. These are locked. -->

- ✓ **GEO-01**: Validate farm GeoJSON topology (geometry validity, containment, no overlaps, area consistency) — `scripts/01_validate.py`, `outputs/validation_report.md`
- ✓ **GEO-02**: Compute UTM-projected block areas (m², ha, acres) and emit GEE-ready unified GeoJSON — `scripts/02_compute_areas.py`, `data/processed/kaduveti_farm.geojson`
- ✓ **MAP-01**: Render interactive satellite map with layer toggle, popups, measure tool — `scripts/03_make_folium_map.py`, `outputs/kaduveti_map.html`
- ✓ **MAP-02**: Render print-ready A4 landscape PDF map at 300 DPI with north arrow, scale bar, legend, title block — `scripts/05_make_pdf_map.py`, `outputs/kaduveti_farm_map.pdf`
- ✓ **ENV-01**: Fetch weather + 7-day forecast (Open-Meteo), climate normals (NASA POWER), soil profile (ISRIC SoilGrids), and emit machine-readable env profile + markdown report — `scripts/06_env_profile.py`, `outputs/env_profile.json`, `outputs/env_report.md`
- ✓ **NDVI-01**: Pixel-level Sentinel-2 NDVI/NDWI snapshot per block (single-date) — `scripts/04_pixel_analysis.py`, `scripts/10_compute_ndvi_analytics.py`, `outputs/ndvi_stats.json`, `outputs/ndvi_ndwi_heatmap.png`
- ✓ **TS-01**: Sentinel-2 timeseries fetch with daily climate joins — `scripts/07_fetch_timeseries.py`, `scripts/09_fetch_climate_daily.py`
- ✓ **TREES-01**: Remote-sensed tree counting per block — `scripts/11_count_trees.py`
- ✓ **BENCH-01**: Neighbor benchmark vs nearby farms (point-in-time) — `scripts/12_neighbor_benchmark.py`
- ✓ **RULES-01**: YAML-driven rules engine (8 rules: anomaly, drought, harvest, heat_stress, irrigation, pests, sowing, benchmark) — `scripts/13_run_rules_engine.py`, `rules/*.yaml`
- ✓ **REPORT-01**: Health-card PDF generator — `scripts/14_generate_health_pdf.py`, `templates/health_card.{css,html}`, `outputs/health-cards/health_2026-05-06.pdf`
- ✓ **DASH-01**: Static-HTML dashboard with Leaflet + Chart.js (current state: `outputs/dashboard.html` 775 lines, `outputs/index.html` 302-line showcase) — `scripts/08_build_dashboard.py`, `scripts/15_build_dashboard_v2.py`
- ✓ **I18N-01**: Tamil/English translation files exist — `i18n/`, `scripts/validate_i18n.py`

### Active

<!-- Current milestone scope. Three locked priority axes; reqs decomposed during /gsd-discuss-phase or /gsd-plan-phase. -->

**Axis 1 — Temporal research pipeline**
- [ ] **TEMPO-01**: Multi-date Sentinel-2 NDVI/NDWI ingestion across the growing season with deterministic cloud masking (e.g. SCL-band or s2cloudless)
- [ ] **TEMPO-02**: Per-block NDVI/NDWI trajectories with cloud-aware interpolation/imputation
- [ ] **TEMPO-03**: Anomaly detection over the trajectory feeding `rules/anomaly.yaml`, `rules/drought.yaml`, `rules/heat_stress.yaml`
- [ ] **TEMPO-04**: Neighbor benchmark over time (delta NDVI vs. comparable nearby farms across the same window) replacing point-in-time `BENCH-01`
- [ ] **TEMPO-05**: Frozen Sentinel-2 fixture month committed for regression testing

**Axis 2 — UI unification**
- [ ] **UI-01**: Collapse `outputs/index.html` (showcase) and `outputs/dashboard.html` (live) into a single shell with route-level navigation
- [ ] **UI-02**: Lift inline `:root` CSS tokens into a real design-system file shared with `templates/health_card.{css,html}`
- [ ] **UI-03**: Wire the existing `i18n/` translation files into a runtime Tamil/English toggle in the dashboard header
- [ ] **UI-04**: Mobile-responsive layout (the farm owner reads on phone in the field)
- [ ] **UI-05**: Self-host IBM Plex + Noto Sans Tamil so the dashboard works offline / on slow rural connections

**Axis 3 — Composite metrics**
- [ ] **METRIC-01**: **Plant Health Index** per block — composed from NDVI + NDWI + anomaly count, formula explainable, backed by rule YAMLs, with drill-down to inputs
- [ ] **METRIC-02**: **Water Status** per block — NDWI + ISRIC soil profile + 7-day rainfall vs. ET, surfaces deficit / surplus
- [ ] **METRIC-03**: **Yield Outlook** per block — rolling NDVI integral over the season vs. neighbor benchmark, with confidence band
- [ ] **METRIC-04**: Each composite metric ships with a unit test asserting "given inputs X, score = Y" so formulas don't drift silently
- [ ] **METRIC-05**: Drill-down UI — clicking a score reveals the inputs and which rule(s) fired

**Cross-cutting (folds opportunistically into the three axes above)**
- [ ] **PERF-01**: Vector tiles or simplified GeoJSON for Leaflet (current raw GeoJSON likely chokes on mobile)
- [ ] **PERF-02**: Lazy-load Chart.js so the map renders before charts initialize
- [ ] **TEST-01**: Pytest scaffold + CI smoke check (Playwright headless render of the unified dashboard) — closes the gap flagged in `.planning/codebase/TESTING.md`

### Out of Scope

- **Multi-farm support** — this milestone is single-farm by design; multi-tenancy bloats schema and UI without serving the owner.
- **User authentication / login** — the dashboard is a private artifact opened locally or hosted behind a static-site password; no auth flow needed.
- **Mobile-app build (native iOS/Android)** — responsive web is sufficient for the field use case; native apps add a build pipeline with no current ROI.
- **Backend server / database** — pipeline is laptop or cron-driven; introducing a server adds operations cost incompatible with a one-farm tool.
- **Tree-counting expansion** — `TREES-01` (`11_count_trees.py`) stays as-is; further species detection / canopy modelling deferred.
- **Yield prediction via ML** — composite **Yield Outlook** (METRIC-03) is index-based, not a trained model. ML deferred until we have multi-season ground truth.
- **Live ADS-B / aircraft tracking** — not relevant to this farm project (referenced only because skyrik-v2 muscle memory).

## Context

**Codebase shape (committed map at `.planning/codebase/`).** 15 numbered Python pipeline scripts, two static HTML outputs, 8 rule YAMLs, Tamil/English `i18n/`, health-card HTML/CSS template, and a hardcoded farm coordinate (11.317°N, 79.888°E). The pipeline is run-by-hand via Makefile; outputs go to `outputs/`. No tests, no CI — `01_validate.py` and `validate_i18n.py` serve as poor-man's gates but don't exit non-zero. Several fetch scripts have **silent fallback to "static data"** if the upstream API is down (Open-Meteo, NASA POWER, ISRIC SoilGrids), which is a known regression hot-spot.

**Why these three axes now.** The current dashboard answers "what does the farm look like today?" but not "is plant health declining?", "is water deficit forming?", or "will yield beat last year?". Temporal data plus composite scores convert raw signals into actionable agronomy. The UI unification is the prerequisite that lets these new metrics surface coherently rather than crowding into the existing 775-line dashboard.

**Audience.** Farm owner (Tamil-first reader, non-technical) + visiting agronomists (English / bilingual, technical). Both will open the same URL on different devices.

**Repo state.** Fresh `git init` on branch `main`. No GitHub remote. Three commits so far: codebase map (`86f4845`), intent doc (`db72e09`), config (`efa86e8`).

## Constraints

- **Tech stack**: Python 3 (pandas, geopandas, folium, matplotlib, requests, pyyaml — see `requirements.txt`); plain HTML + Leaflet 1.9.4 + Chart.js 4.4.4 for dashboard; IBM Plex Sans/Mono + Noto Sans Tamil for typography. **Reason:** existing code uses these; rewrite cost is high and existing scripts work.
- **Deploy**: Static HTML only (no Node, no SSR, no API server). **Reason:** explicit user preference; rural deploy targets and predictable costs.
- **External APIs**: Free-tier only (Open-Meteo, NASA POWER, ISRIC SoilGrids; Google Earth Engine via free researcher access). **Reason:** project is personal / non-commercial, no API key budget.
- **Languages**: Tamil + English required at parity. **Reason:** primary user reads Tamil-first.
- **Performance budget**: Dashboard must render usably on a 4G phone connection in rural Tamil Nadu (≤ 3s to first map tile, ≤ 2 MB initial JS+CSS). **Reason:** real-world end-user network conditions.
- **Single-farm scope**: All hardcoded farm coordinates and 26-acre boundary — no abstraction for multi-farm. **Reason:** YAGNI; abstraction would dilute focus.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Keep the 15 numbered Python scripts; do not rewrite | Working code; rewrite cost > improvement value for this milestone | — Pending |
| Brownfield via `/gsd-map-codebase` before requirements | Existing 775-line dashboard + 15 scripts contain locked decisions that must be respected by the planner | ✓ Map committed at `86f4845` |
| Three locked axes (temporal research / UI unification / composite metrics) | Maximum decision-leverage per axis; performance folds in opportunistically | — Pending |
| Static-HTML deploy retained | User preference; no ops burden | — Pending |
| GSD config: yolo + coarse + parallel + research+plan-check+verifier on | Coarse granularity matches three-axis structure; full verification because composite metrics will be relied on | — Pending |
| Composite metrics must ship with unit tests (`METRIC-04`) | Formulas will drift silently otherwise; no other tests in repo to catch this | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-05-10 after initialization (brownfield bootstrap from existing 15-script + dashboard codebase).*
