# Roadmap: Kaduveti Farm — Geospatial Analytics & Decision Support

**Milestone:** v1 — Temporal Pipeline + Unified UI + Composite Metrics
**Phases:** 5
**Requirements:** 31
**Created:** 2026-05-11

## Phases

| # | Phase | Goal | Reqs | Depends On |
|---|-------|------|------|------------|
| 0 | Reproducibility & Source Hardening | Every machine and every cron run produces byte-identical NDVI values and fails loudly on API drift | REPRO-01, REPRO-02, REPRO-03, REPRO-04, REPRO-05, REPRO-06, REPRO-07 | — |
| 1 | Temporal Sentinel-2 Pipeline | The farm has a deterministic, cloud-masked, per-block NDVI/NDWI/EVI trajectory stored on disk that downstream metrics and tests can rely on | TEMPO-01, TEMPO-02, TEMPO-03, TEMPO-04, TEMPO-05, TEMPO-06, TEMPO-07 | Phase 0 |
| 2 | Design System + Unified Shell | The farm owner and agronomist open one URL, toggle Tamil/English, and see a mobile-readable dashboard backed by a single source-of-truth design token file | UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08 | Phase 0 |
| 3 | Composite Metrics & Drill-Down | Every block on the dashboard shows an explainable Plant Health Index, Water Status, and Yield Outlook score whose formula traces back to a readable YAML and is pinned by a unit test | METRIC-01, METRIC-02, METRIC-03, METRIC-04, METRIC-05, METRIC-06 | Phase 1, Phase 2 |
| 4 | Performance, Smoke Tests & Polish | The unified dashboard passes Lighthouse budget on Slow-4G + 4× CPU, renders Tamil without tofu glyphs, and is gated by a CI smoke test on every push | PERF-01, PERF-02, TEST-01 | Phase 2, Phase 3 |

## Phase Details

### Phase 0: Reproducibility & Source Hardening
**Goal**: Every machine and every cron run produces byte-identical NDVI values and fails loudly on API drift
**Depends on**: Nothing (cross-cutting prerequisite)
**Requirements**: REPRO-01, REPRO-02, REPRO-03, REPRO-04, REPRO-05, REPRO-06, REPRO-07
**Success Criteria** (what must be TRUE):
  1. Running `uv pip sync requirements.lock` on a fresh machine and re-running any fetch script produces NDVI values identical to 4 decimal places
  2. Feeding a synthetic response that deviates from the declared schema into any fetcher (Open-Meteo, NASA POWER, SoilGrids, STAC) raises a Pydantic validation error and aborts with a non-zero exit code — no silent fallback
  3. Every output JSON in `outputs/` carries `source`, `fetched_at`, `schema_version`, and `api_version` fields; `source: fallback_static` is surfaced visibly rather than silently masquerading as live data
  4. Running `make validate` exits non-zero when `01_validate.py` finds a geometry error or `validate_i18n.py` finds a missing translation key
  5. `pyproject.toml` pins `requires-python = ">=3.11,<3.13"` and `google-genai` replaces the deprecated `google-generativeai` import
**Plans:** 4 plans
Plans:
**Wave 1**
- [ ] 00-01-PLAN.md — Lockfile generation, google-genai migration, pyproject.toml verification (REPRO-01, REPRO-02, REPRO-07)
- [ ] 00-02-PLAN.md — Pydantic schema wiring and provenance hardening in 06_env_profile.py and 09_fetch_climate_daily.py (REPRO-04, REPRO-05)
- [ ] 00-03-PLAN.md — STAC collection pin and per-month provenance metadata in 07_fetch_timeseries.py (REPRO-03, REPRO-05)

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 00-04-PLAN.md — Makefile setup and validate target hardening (REPRO-01, REPRO-06)
**Research flag**: NO — lockfile, provenance flags, Pydantic schemas are standard patterns

### Phase 1: Temporal Sentinel-2 Pipeline
**Goal**: The farm has a deterministic, cloud-masked, per-block NDVI/NDWI/EVI trajectory stored on disk that downstream metrics and tests can rely on
**Depends on**: Phase 0
**Requirements**: TEMPO-01, TEMPO-02, TEMPO-03, TEMPO-04, TEMPO-05, TEMPO-06, TEMPO-07
**Parallelization hint**: Parallelisable with Phase 2 — temporal pipeline (data layer) and design system (presentation layer) share no contract; they converge at Phase 3
**Success Criteria** (what must be TRUE):
  1. Running `07b_fetch_temporal_s2.py` for a date range that straddles 2022-01-25 produces a `data/processed/ndvi_temporal.parquet` file where NDVI values are continuous across the boundary (no visible step-change), and each scene record carries `valid_pixel_pct`, `mask_method`, `mask_version`, and `cloud_pct`
  2. Scenes with fewer than 70% valid pixels after cloud masking are written to a rejection log and excluded from `ndvi_temporal.parquet` — no silent inclusion
  3. Per-block trajectory CSVs contain both `ndvi_observed` (raw) and `ndvi_smoothed` (Savitzky-Golay) columns; gaps longer than 30 days are left as `NaN` (not interpolated) and render as a broken line in the chart
  4. The frozen fixture month in `tests/fixtures/s2/` spans the 2022-01-25 reflectance-offset boundary, covers a cloudy paddy month and a clear tree-block month, and running `pytest tests/` against it passes pinned NDVI assertions to 4 decimal places
  5. Tree blocks (mango, coconut, casuarina) use EVI or NIRv as their active index per `rules/<crop>.yaml`; the drill-down surfaces a "NDVI saturated, EVI active" flag for those blocks
**Plans**: TBD
**Research flag**: YES — Lubej shadow-projection codification; s2cloudless threshold tuning for tropical paddy; harmonic-fit smoother parameters for the fixture month
**UI hint**: no

### Phase 2: Design System + Unified Shell
**Goal**: The farm owner and agronomist open one URL, toggle Tamil/English, and see a mobile-readable dashboard backed by a single source-of-truth design token file
**Depends on**: Phase 0
**Requirements**: UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08
**Parallelization hint**: Parallelisable with Phase 1 — runs concurrently if capacity allows; tokens (UI-02) must be the first deliverable within this phase before the shell (UI-01)
**Success Criteria** (what must be TRUE):
  1. Navigating `outputs/dashboard_v3.html#temporal` and `#today` in the same browser tab shows route-level content without a full page reload; the old `outputs/index.html` and `outputs/dashboard.html` are superseded
  2. Changing the language toggle in the dashboard header switches all visible text between Tamil and English, the choice survives a browser refresh (localStorage), and no agronomy term appears as an untranslated English loan-word in Tamil mode
  3. Opening the dashboard on a mobile viewport (≤ 375 px wide) in a sunlight-readable single-column layout shows the map and chart without horizontal scrolling, and Lighthouse Slow-4G + 4× CPU emulation reports ≤ 2 MB initial JS+CSS transfer
  4. With all network requests blocked, Tamil text renders in Noto Sans Tamil (no `▯` tofu glyphs) and Latin text renders in IBM Plex Sans using the self-hosted WOFF2 files in `assets/fonts/`
  5. `assets/css/tokens.css` is the only file declaring color, spacing, and type-scale values; `templates/health_card.css` imports it and contains no duplicate token declarations
**Plans:** 3 plans
Plans:
**Wave 1**
- [ ] 02-01-PLAN.md — Tokens + fonts + components.css + print.css; refactor health_card.css to import tokens.css (UI-02, UI-05)
- [ ] 02-02-PLAN.md — i18n key extensions for Phase 2 surfaces + glossary.yaml authoring (UI-03, UI-06)

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 02-03-PLAN.md — Unified shell scripts/15_build_dashboard_v3.py: hash routing, language toggle, action cards, diff banner, rule dictionary, glossary, mobile responsive (UI-01, UI-03, UI-04, UI-07, UI-08)
**Research flag**: YES — Tamil agronomy glossary content requires Tamil-fluent agronomist review; real-device WOFF2 testing protocol
**UI hint**: yes

### Phase 3: Composite Metrics & Drill-Down
**Goal**: Every block on the dashboard shows an explainable Plant Health Index, Water Status, and Yield Outlook score whose formula traces back to a readable YAML and is pinned by a unit test
**Depends on**: Phase 1, Phase 2
**Requirements**: METRIC-01, METRIC-02, METRIC-03, METRIC-04, METRIC-05, METRIC-06
**Success Criteria** (what must be TRUE):
  1. Tapping any block's Plant Health Index score opens a drill-down table showing Input / Value / Baseline / Verdict rows for NDVI, TCI, and anomaly count, plus the rules that fired and the formula string; no value is computed in the browser — all inputs come from `data/processed/composite_metrics.json`
  2. Running `pytest tests/test_metrics_*.py` against the TEMPO-05 fixture passes for all three formulas at 4-decimal precision, a single contaminated input (e.g. NDWI = −0.9) does not mask the composite score (non-compensatory penalty fires), and the cross-metric Pearson correlation assertion (< 0.85) passes
  3. `data/processed/composite_metrics.json` exists after running `13b_compute_composite_metrics.py` and each block entry carries `score`, `inputs`, `rules_fired`, `formula_id`, and `lineage` fields
  4. Yield Outlook per block is rendered as a band `[min, max]`, never a point estimate, and the drill-down labels it as an index not a prediction
  5. The farm owner can submit a "this score disagreed with the field" feedback entry via the static form; the ground-truth count is visible in the drill-down for trust calibration
**Plans:** 2 plans
Plans:
**Wave 1** *(data layer: metrics computation)*
- [ ] 03-01-PLAN.md — YAML metric formulas (PHI, Water Status, Yield Outlook) + Python compute engine (13b_compute_composite_metrics.py) + unit tests (METRIC-01, METRIC-02, METRIC-03, METRIC-04)

**Wave 2** *(presentation layer: drill-down UI + feedback)*
- [ ] 03-02-PLAN.md — Drill-down modal integration into dashboard_v3.html + feedback form + ground-truth counter (METRIC-05, METRIC-06)
**Research flag**: YES — τ calibration for Yield Outlook in Tamil-Nadu paddy context; α-weight tuning per crop; NDWI-variant verification in existing `04_pixel_analysis.py`
**UI hint**: yes

### Phase 4: Performance, Smoke Tests & Polish
**Goal**: The unified dashboard passes Lighthouse budget on Slow-4G + 4× CPU, renders Tamil without tofu glyphs, and is gated by a CI smoke test on every push
**Depends on**: Phase 2, Phase 3
**Requirements**: PERF-01, PERF-02, TEST-01
**Success Criteria** (what must be TRUE):
  1. Lighthouse-CI run on the finished dashboard reports initial transfer ≤ 1 MB and TTI ≤ 5 s under Slow-4G + 4× CPU emulation
  2. Playwright headless smoke test (`tests/smoke/`) completes without console errors, asserts the Leaflet map tile layer and at least one Chart.js chart mounted, and the Tamil golden-image diff finds zero `▯` tofu glyphs
  3. The Leaflet map renders visibly (first tile appears) before Chart.js initialises; GeoJSON loads without hanging on a mid-range Android-class connection (GeoJSON simplified to ≤ 5-decimal coordinates via `mapshaper`)
**Plans**: TBD
**Research flag**: NO — Lighthouse-CI, Playwright, service-worker and mapshaper are standard patterns
**UI hint**: yes

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 0. Reproducibility & Source Hardening | 0/4 | Not started | — |
| 1. Temporal Sentinel-2 Pipeline | 0/? | Not started | — |
| 2. Design System + Unified Shell | 0/? | Not started | — |
| 3. Composite Metrics & Drill-Down | 0/2 | Planning complete | — |
| 4. Performance, Smoke Tests & Polish | 0/? | Not started | — |
