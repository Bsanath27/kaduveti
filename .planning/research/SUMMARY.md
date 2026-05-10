# Project Research Summary

**Project:** Kaduveti Farm — Geospatial Analytics & Decision Support
**Domain:** Brownfield geospatial agronomy (single-farm Sentinel-2 time-series + bilingual static-HTML dashboard)
**Researched:** 2026-05-10
**Confidence:** HIGH (extensions to an already-mapped pipeline; formulas and pitfalls have peer-reviewed sources; MEDIUM only on per-farm weight calibration for composite metrics)

## Executive Summary

This is **not a greenfield product**. It is a tightly scoped extension to an existing 15-script Python ETL pipeline + Leaflet/Chart.js static-HTML dashboard, locked to three axes: (1) per-scene Sentinel-2 NDVI/NDWI with deterministic cloud masking, (2) UI unification with design tokens + Tamil/English i18n, and (3) three explainable composite agronomic scores (Plant Health Index, Water Status, Yield Outlook) backed by YAML and unit-tested. All four researchers converged on the same architectural shape: a **file-system-as-message-bus pipeline emitting per-scene JSON + a Parquet roll-up, with Python computing every score and JS only rendering pre-baked state**. SQLite was explicitly evaluated and rejected (OLAP-shaped workload, 400 KB WASM cost, binary diff opacity). No backend, no Node, no framework — `Path.read_text()` is the build tool.

The five most load-bearing decisions emerging from research: **(a)** Pin Sentinel-2 Collection-1 (`sentinel-2-c1-l2a`) and harmonize the 2022-01-25 reflectance offset across the existing 2021-06 → 2026-04 history — the current pipeline straddles this boundary and would produce a false NDVI step-change. **(b)** Use SCL-band masking as the primary cloud filter with `s2cloudless` gated behind a config flag; reject scenes below 70% valid pixels rather than masking them. **(c)** Composite metrics use **partially non-compensatory aggregation** (`mean − k·penalty(min)`) — a plain weighted sum mathematically hides single-input failures (a healthy NDVI masks a catastrophic NDWI), which is the canonical OECD composite-indicator anti-pattern. **(d)** Formula provenance is non-negotiable: Plant Health Index = Kogan VHI shape (`α·VCI + (1−α)·TCI`, α=0.5, NOAA/FAO ASIS), Water Status = FAO-56 (`RAW=p·TAW`, ET₀ from Open-Meteo's existing `et0_fao_evapotranspiration` field — `pyeto` rejected as duplicate compute), Yield Outlook = threshold-integrated NDVI vs neighbour annulus, returned as a band not a point. **(e)** Every metric ships with a pytest case pinning `inputs X → score Y`; without this the formulas drift silently and the "every metric traces back to a rule" core value erodes.

The principal risk is **trust collapse via lockstep composite drift** (Pitfall 4): all three scores share NDVI as a dominant input, so contaminated cloud masking (Pitfall 1) or over-smoothed trajectories (Pitfall 2) propagate identically into PHI / Water Status / Yield Outlook, the dashboard looks internally consistent, and the farmer overrules it from field observation. Mitigation is structural: ground-truth feedback log + cross-metric correlation assertion (< 0.85) in CI + raw observations always rendered alongside smoothed lines + per-crop index selection (EVI/NIRv for tree blocks where NDVI saturates).

## Convergences and Tensions Across the Four Research Files

### Where all four researchers converged

| Decision | STACK | FEATURES | ARCH | PITFALLS |
|----------|-------|----------|------|----------|
| Static-HTML constraint preserved; no backend, no Node | rejects Vite/React/Tailwind | "static-HTML / offline-tolerant artifact" | anti-pattern: backend "just for temporal" | Leaflet/Chart.js perf gates |
| Drill-down is presentational only (Python computes, JS renders) | pytest deliverable | METRIC-05 table-not-prose pattern | explicit anti-pattern: JS-side formulas | formula drift = trust collapse |
| Kogan VHI as the formula pattern for PHI | "use pattern, not literal VHI" | NOAA STAR / FAO ASIS citations | `metrics/plant_health_index.yaml` | flagged as the safe published reference |
| Self-host fonts; do not subset Tamil heavily | `fonttools` subset to woff2 | "self-hosted Noto Sans Tamil ≤ 80 KB" | `assets/fonts/` | **tension — see below** |
| Per-scene JSON cache + analytical Parquet | implicit | implicit | explicit format decision | provenance flag per scene |
| Frozen Sentinel-2 fixture month is the linchpin | `tests/fixtures/s2/` | TEMPO-05 listed v1 | blocks TEMPO-03..04 | must span 2022-01-25 baseline boundary |

### Tensions surfaced

| Tension | STACK says | PITFALLS says | Resolution |
|---------|------------|---------------|------------|
| **Tamil font subsetting** | "Subset IBM Plex (Latin) and Noto Sans Tamil (U+0B80–U+0BFF) with `fonttools`" | "Self-host **single complete WOFF2**, not subsetted — ~250 KB is fine; subsetting strips Chromium's `dlng`/`slng` OT metadata and breaks cluster shaping" | **PITFALLS wins.** Ship un-subsetted Noto Sans Tamil v1; revisit subsetting only after Playwright golden-image render test passes on real Tamil clusters. STACK's `fonttools` recommendation is a v1.x optimization. |
| **NDVI smoothing default** | "`scipy.signal.savgol_filter` is the right default for Sentinel-2 5-day cadence" | "Whittaker / S-G / BISE smoothers all silently hallucinate the upper envelope; smooth for visualization, raw-with-uncertainty for decisions" | **Reconcile.** Use Savitzky-Golay (STACK is correct on library selection), but architecture must enforce: rule engine reads `ndvi_observed`, not smoothed; chart renders both layers; unit test asserts a synthetic 60-day low-NDVI event is NOT filled back to climatology. |
| **Composite-metric aggregation** | "PHI = w₁·NDVI + w₂·NDWI − w₃·anomaly_count" (linear with penalty term) | "Linear weighted sums are fully compensatory; use `score = mean(inputs) − k·max(0, threshold − min(inputs))`" | **PITFALLS hardens STACK.** The penalty term in STACK is good but not sufficient; the formula must also drop the score whenever any single input crosses a critical threshold. Encode in `metrics/*.yaml` schema. |
| **Anomaly imputation method** | "`xarray.interpolate_na` linear/cubic — Whittaker is research-paper territory and adds a dep for marginal gain" | "Cap interpolation gap length (refuse to fill gaps > 30 days; show as broken line)" | **Both.** Use linear `interpolate_na` (STACK is right on dep cost) but enforce PITFALLS's gap cap in `10b_compute_temporal_metrics.py`. No new dep. |
| **`s2cloudless` posture** | "Gated behind config flag, not on critical path" | "Defense-in-depth: SCL AND s2cloudless AND shadow projection" | **PITFALLS escalates.** Re-evaluate gating after fixture-month visual diff. If SCL false-positives on bright Tamil-Nadu soil are visible, promote s2cloudless from optional to default. Shadow-projection (Lubej technique) is new and not in STACK — add to TEMPO-01 acceptance criteria. |

No tensions surfaced between FEATURES and ARCHITECTURE — they describe the same composite-metric drill-down pattern in different vocabularies.

## What to Add / What to Keep / What NOT to Add (one-page distillation)

| Status | Item | Justification (source) |
|--------|------|------------------------|
| **ADD** | `stackstac` + `xarray` + `dask` | STAC→datacube replaces hand-rolled `rasterio` loops in `10_compute_ndvi_analytics.py` (STACK §Axis 1) |
| **ADD** | `pydantic>=2.9` | Schema-validate `metrics/*.yaml` and API response shapes at boundary; catches drift early (STACK; PITFALLS §11) |
| **ADD (gated)** | `s2cloudless>=1.7.3` | Behind `CLOUD_DETECTOR=s2cloudless` flag; flagged for Python 3.12 compatibility check (STACK; PITFALLS §1) |
| **ADD (dev)** | `pytest` + `playwright` + `fonttools` | METRIC-04 unit tests + Tamil-glyph golden image + woff2 build (STACK; PITFALLS §7, §12) |
| **ADD** | `metrics/` directory parallel to `rules/` | Declarative formula YAMLs (ARCH §Composite Metrics) |
| **ADD** | `assets/css/{tokens,components,print}.css` | Single source of truth shared by dashboard + WeasyPrint health-card (ARCH §Design System; FEATURES UI-02) |
| **ADD** | `data/processed/scenes/YYYY-MM-DD.json` + `ndvi_temporal.parquet` | Per-scene durable cache + columnar analytical roll-up (ARCH §Persistence) |
| **ADD** | `tests/fixtures/2025-11/` frozen S2 month spanning 2022-01-25 | TEMPO-05; locks SCL + offset behaviour (PITFALLS §5, §12) |
| **ADD** | `requirements.lock` via `uv pip compile` | Reproducibility (PITFALLS §12) |
| **ADD** | `config/sources.yaml` pinning STAC collection IDs, NASA POWER version, SoilGrids API version | API drift defense (PITFALLS §11) |
| **KEEP** | 15 numbered Python scripts; add `NNb_` siblings, do not renumber | Numbers are identifiers, not sort keys (ARCH §Anti-Pattern 5) |
| **KEEP** | Leaflet 1.9.4 + Chart.js 4.4.4 | Already working; rewrite cost > improvement (STACK; PROJECT.md constraint) |
| **KEEP** | Existing rules-engine YAML loader pattern | `metrics/*.yaml` reuses it (ARCH §Pattern 3) |
| **KEEP** | Open-Meteo's `et0_fao_evapotranspiration` daily field | Already fetched; `pyeto` would re-derive a free value (STACK; FEATURES METRIC-02) |
| **KEEP** | Bundled JSON via `<script>window.__STATE__ = {...}</script>` | `fetch()` of local files breaks on `file://` (ARCH §Anti-Pattern 6) |
| **KEEP** | Folium for the static PDF map output | Different artefact from the unified dashboard (STACK avoid-list) |
| **DO NOT ADD** | Node tooling (Vite, webpack, Tailwind, Sass) | Explicit project constraint; static-HTML deploy (STACK; ARCH §Anti-Pattern 3) |
| **DO NOT ADD** | React / Vue / Svelte | Adds build pipeline; existing vanilla DOM works (STACK) |
| **DO NOT ADD** | SQLite (server-side or sql.js in browser) | OLAP not OLTP; +400 KB WASM; binary diff opacity (ARCH §Persistence; STACK avoid-list) |
| **DO NOT ADD** | `sentinelsat` / `eo-learn` / GEE Python SDK | Wrong abstraction level; pulls in heavy ML stack; auth dependencies (STACK avoid-list) |
| **DO NOT ADD** | `pyeto` for ET₀ | Open-Meteo provides it (STACK; FEATURES METRIC-02) |
| **DO NOT ADD** | Whittaker smoother package | Marginal gain over scipy's Savitzky-Golay at 5-day cadence; new dep (STACK) |
| **DO NOT ADD** | Backend i18n (Babel, gettext) | Overkill for runtime JSON toggle (STACK avoid-list) |
| **DO NOT ADD** | LLM chatbot / ML yield model | Hallucination risk; no multi-season ground truth (FEATURES anti-features) |
| **DO NOT ADD** | Real-time push notifications | S2 5-day revisit + cloud cover make this dishonest (FEATURES anti-features) |
| **DO NOT ADD** | Live JS formula recompute / sliders | Drifts vs Python; audience wants trustworthy number, not interactivity (ARCH §Anti-Pattern 2) |

## Features: Table Stakes / Differentiators / Anti-Features (with formula provenance preserved)

### Table stakes (won't be trusted without these)

- Per-block NDVI/NDWI time-series chart with smoothed line AND raw observation dots (FEATURES; PITFALLS §2 — must render both)
- Cloud-mask quality flag on every datapoint (`cloud_pct`, `valid_pixel_pct`, SCL distribution per scene)
- Phenology-aware "this week vs same week prior years" comparison (the VCI half of Kogan VHI)
- Plain-language interpretation under every chart (the existing `narrative_en` / `narrative_ta` infrastructure)
- Drill-down: tap a score → see the input vector + which rule(s) fired (METRIC-05)
- Rule provenance ("Heat stress flagged because forecast Tmax ≥ 38 °C for 3 consecutive days — `rules/heat_stress.yaml#R-02`")
- Tamil + English at parity, persisted in localStorage, runtime toggle
- Mobile-first responsive, sunlight-readable, ≤ 2 MB initial JS+CSS, ≤ 3 s to first map tile on 4G
- Map ↔ chart cross-highlight
- Printable bilingual health-card PDF (existing artefact, surfaced via "Print" button)
- Data freshness + capture-date stamp on every panel
- Offline-tolerant first paint (degrades gracefully on fetch failure — existing pattern)

### Differentiators (project's competitive edge)

- **Three explainable composite scores per block**, formula visible on hover, backed by YAML:
  - **Plant Health Index (METRIC-01)** — Kogan-shape: `PHI = α·VCI + (1−α)·TCI − penalty·anomaly_count_30d`, default α=0.5. Source: Kogan F.N. (1995, 1997, 2001) via NOAA STAR, IDMP VHI, FAO ASIS. **Adapt the pattern; we lack LST so we substitute the project's per-block multi-year `T_max/T_min` baseline.** (FEATURES §METRIC-01)
  - **Water Status (METRIC-02)** — Three-component:
    - `NDWI_score = clip((NDWI − NDWI_low) / (NDWI_high − NDWI_low), 0, 1) × 100`
    - `SoilWater_score = 100 × (RAW / TAW)` with `TAW = 1000·(θ_FC − θ_WP)·Z_root` and `RAW = p·TAW` — **FAO-56 Irrigation and Drainage Paper 56**
    - `Rainfall_balance = Σ rainfall_7d − Σ ET₀_7d × Kc` (ET₀ from Open-Meteo's daily `et0_fao_evapotranspiration`)
    - `WaterStatus = 0.4·NDWI_score + 0.4·SoilWater_score + 20·clip(Rainfall_balance / Rainfall_normal, −1, 1)`
    - NDWI thresholds: `low ≈ −0.1`, `high ≈ 0.4` per EOS NDWI; **verify which NDWI variant `04_pixel_analysis.py` computes** (Green-NIR vs NIR-SWIR — threshold ranges differ).
  - **Yield Outlook (METRIC-03)** — Threshold-integrated NDVI, returned as a band:
    - `iNDVI_farm = ∫_{SOS}^{now} max(NDVI(t) − τ, 0) dt`, τ = 0.45–0.58 (default 0.5)
    - `YieldRatio = iNDVI_farm / iNDVI_neighbor` (2 km annulus, same pipeline)
    - `YieldYoY = iNDVI_farm_thisYear / iNDVI_farm_lastYear`
    - Output: `[min, max] × normalisation` band, never a point estimate.
    - Source: NASA NTRS Anyamba 2021, PLOS One rice yield, Frontiers wheat yield. SOS detected via NDVI rising past 0.3 threshold (MDPI 2013).

- **"Why this score?" drill-down table** (METRIC-05 — concrete pattern in FEATURES, table layout):
  ```
  Input              Value      Baseline       Verdict
  NDVI (now)         0.61       0.55–0.78      LOW
  T_max (forecast)   34.2 °C    31–36 °C       WITHIN
  Anomalies (30d)    2          0              ELEVATED
  Rules fired: anomaly.yaml#R-04, heat_stress.yaml#R-02
  Formula: PHI = 0.5·VCI + 0.5·TCI − 5·anomaly_count
  ```
- Multi-year envelope (median + 25–75th band) with current season overlaid (NOAA/FAO ASIS pattern)
- Neighbour-benchmark **delta over time** (replaces point-in-time `BENCH-01`; TEMPO-04)
- Action-card landing page (severity-sorted, bilingual; existing `actions.json` surfaced)
- "What changed since last week?" diff banner between consecutive `actions.json` runs
- Rule-dictionary page (static read-only listing of every YAML with bilingual narrative)
- Confidence band on Yield Outlook (honest representation of an index, not ML)
- Per-block notes pinning (deferred to v1.x)

### Anti-features (commonly built; deliberately don't build)

- Black-box ML "field health score" — contradicts core value (no multi-season ground truth either)
- Real-time push notifications — S2 5-day revisit + cloud cover make this dishonest
- In-app irrigation actuator control — no IoT layer; safety/liability surface
- AI chatbot per block — hallucination + Tamil quality variable
- Heatmap-of-everything (10+ indices side-by-side) — cognitive overload
- Multi-farm switcher UI — out of scope per PROJECT.md
- In-dashboard rule builder — bypasses git review
- User accounts / permissions — single static URL is the contract
- Pixel-level traces for every block — mobile-unreadable
- "Today's NDVI" marketing claims — S2 latency is 12–48 h L2A + cloud cover; always show capture date
- Currency / mandi-price overlay — defer to v2+

## Architecture: Build-Order Mapped to Phases

The 8-step build-order from ARCH §Build-Order Dependencies maps cleanly to the three locked axes plus a cross-cutting prerequisite phase. Recommended phase grouping below.

| Order | Item | Axis | Depends on | Why this order |
|-------|------|------|------------|----------------|
| 1 | TEMPO-01..02 (per-scene fetch + cache + Parquet roll-up; harmonized collection; SCL+s2cloudless+shadow mask) | Axis 1 | — | Everything else reads `ndvi_temporal.parquet` |
| 2 | TEMPO-05 (frozen fixture month spanning 2022-01-25) + lockfile + provenance flags + API typed schemas | cross-cutting | TEMPO-01..02 | Locks SCL + offset behaviour BEFORE consumers (PITFALLS §1, §5, §11, §12) |
| 3 | UI-02 (`assets/css/tokens.css`) + UI-05 (un-subsetted self-hosted fonts) | Axis 2 | — | Tokens are inputs to every other UI component; **parallelisable with phase 1** |
| 4 | UI-01 (unified `dashboard.html` shell with hash routes) + UI-03 (i18n runtime toggle, localStorage-persisted) + UI-04 (mobile responsive, Lighthouse CI gate) | Axis 2 | UI-02 | Shell hosts every other UI feature |
| 5 | TEMPO-03..04 (anomaly detection on per-scene cache; neighbour-annulus trajectories) | Axis 1 | TEMPO-01..02 | Anomaly inputs feed METRIC-01 penalty term |
| 6 | METRIC-01..04 (PHI, Water Status, Yield Outlook formulas + pytest pinned cases + sensitivity + cross-metric correlation assertions) | Axis 3 | TEMPO-03..04, UI-02 | Score cards consume tokens; unit tests pin formulas |
| 7 | METRIC-05 (drill-down UI rendering `composite_metrics.json` inside unified shell) | Axis 3 | METRIC-01..04, UI-01 | Last in the chain — pure presentation of pre-baked state |
| 8 | PERF-01..02 + TEST-01 (vector tiles if telemetry justifies; lazy Chart.js; Playwright smoke + Tamil golden image) | cross-cutting | All UI complete | Optimize against the finished shell |

**Anti-order to avoid (ARCH-flagged):** Building UI-01 unified shell before UI-02 tokens — the shell hardcodes colors and the migration becomes a refactor.

### Static-HTML constraint anti-patterns (from ARCH §Anti-Patterns; non-negotiable)

1. **No backend "just for temporal data"** — pre-aggregate in Python, ship a small projection.
2. **No JS-side composite metric computation** — formulas drift between Python (PDF) and JS (dashboard); audience does not want sliders.
3. **No two CSS files for screen vs print** — `tokens.css` is shared; `print.css` overrides only page-size / page-break.
4. **No SQLite "for queryability"** — OLAP workload, WASM bundle cost, binary diff opacity.
5. **No script renumbering** — numbers are identifiers (`NNb_` siblings preserve order).
6. **No `fetch()` of local JSON from the dashboard** — Chrome blocks `file://` fetches; bundled `<script>window.__STATE__` works everywhere.

## Top Pitfalls (severity × phase relevance, ranked)

| # | Pitfall | Severity | Phase tag | Mitigation summary |
|---|---------|----------|-----------|--------------------|
| 1 | **Composite metric hides single broken input via compensatory aggregation** | CRITICAL | Axis 3 (METRIC-01..04) | Partially non-compensatory: `score = mean − k·max(0, threshold − min(inputs))`; mandatory missing-input null return; surface bottleneck input in drill-down; sensitivity unit test (OECD handbook) |
| 2 | **SCL-only cloud masking treated as ground truth** | CRITICAL | Axis 1 (TEMPO-01) | Defense-in-depth: SCL + `MSK_CLDPRB`/s2cloudless > 40 + shadow projection (Lubej); reject scenes < 70% valid pixels; persist `valid_pixel_pct`, `mask_method`, `mask_version` |
| 3 | **Sentinel-2 baseline-04.00 reflectance offset breaks long history at 2022-01-25** | CRITICAL | Axis 1 (TEMPO-01, TEMPO-05) | Pin `sentinel-2-c1-l2a` (Collection-1, harmonized); branch on `BOA_ADD_OFFSET`; fixture month must span the boundary |
| 4 | **Three composites drift in lockstep; agree with each other, disagree with the field** | HIGH | Axis 3 (METRIC-04) + Axis 1 (TEMPO-04) | Ground-truth log read by rules engine; cross-metric Pearson r < 0.85 assertion in CI; neighbour benchmark from same pipeline |
| 5 | **Smoother hallucinates a healthy growing season** (S-G/Whittaker fills genuine low-NDVI events) | HIGH | Axis 1 (TEMPO-02..03) | Rule engine reads raw `ndvi_observed`, never smoothed; chart renders both layers with cloud-prob opacity; cap interp gap at 30 days; unit-test synthetic-event preservation |
| 6 | **Tamil glyph rendering breaks on the farmer's actual phone** (tofu, broken conjuncts, OT metadata stripped by `pyftsubset`) | HIGH | Axis 2 (UI-03, UI-05) | Ship un-subsetted Noto Sans Tamil WOFF2 v1; `font-display: block` (not swap); include `unicode-range U+0B80-U+0BFF, U+200C-U+200D, U+25CC`; Playwright Tamil golden-image gate in CI |
| 7 | **NDVI saturates at LAI ≳ 3–4; tree blocks (mango/coconut/casuarina) flat at 0.7–0.85 year-round** | HIGH | Axis 3 (METRIC-01) + Axis 1 | Per-crop index in `rules/<crop>.yaml`: EVI or NIRv for tree blocks, NDVI for paddy; flag "NDVI saturated, EVI active" in drill-down |
| 8 | **Rule YAML drift — silent typos, unit confusion, threshold creep** (`SafeFormat` already swallows missing keys per CONCERNS.md) | HIGH | Axis 3 + cross-cutting | JSON Schema for `rules/*.yaml` and `metrics/*.yaml` with unit-tagged field names (`water_deficit_mm_14d_gt`); per-rule positive/negative/boundary fixtures; citation comments on every threshold |
| 9 | **Bilingual copy "translated but not translatable"** (agronomy phrases transliterate to English loan-words in Tamil) | MEDIUM-HIGH | Axis 2 (UI-03) | Tamil-first authoring for rule narratives; `glossary.yaml` for agronomic terms; one-shot review by Tamil-fluent agronomist |
| 10 | **Static-site dashboard fails on rural 4G despite passing on dev laptop** (GeoJSON > 5 MB, eager Chart.js, font 404, no cache headers) | MEDIUM-HIGH | Axis 2 (UI-04) + PERF | Lighthouse-CI gate ≤ 1 MB initial transfer (tighter than the 2 MB PROJECT.md budget); `mapshaper -simplify dp=0.0001`; coordinates ≤ 5 decimals; lazy `import('chart.js')`; service worker for offline tiles |
| 11 | **Source schema drift silently breaks the cron** (NASA POWER v8→v9; SoilGrids v1 retired; existing silent fallback in `06_env_profile.py`) | MEDIUM | cross-cutting (lands with TEMPO-05) | Pydantic at every API boundary; `config/sources.yaml` pinning collection/version IDs; provenance flag (`source: live_api | fallback_static | cached`) on every output JSON; dashboard refuses to render fallback as live without "stale" badge |
| 12 | **Reproducibility erosion — different NDVI on different machines** (floor-pinned `requirements.txt`, Python 3.14 venv, deprecated `google-generativeai`) | MEDIUM | cross-cutting (blocks METRIC-04 tests) | `uv pip compile` lockfile; pin `requires-python = ">=3.11,<3.13"`; round NDVI to 4 decimals in fixture assertions; migrate to `google-genai`; optional Docker image based on `osgeo/gdal` |

## Implications for Roadmap

The research strongly suggests **5 coarse phases** (the roadmapper's coarse-granularity output should map to these). Phase boundaries align with the build-order table above; the cross-cutting "harden the boundary" work is gathered into Phase 0 so it does not get scattered.

### Phase 0 — Reproducibility & Source Hardening (cross-cutting prerequisite)
**Rationale:** Pitfalls 5, 11, 12 will all corrupt the milestone if Axis 1 ships without them. CONCERNS.md flags silent fallback, floor-pinned deps, deprecated SDK, missing provenance flags. None of these have user-visible deliverables but every downstream test depends on them being fixed first.
**Delivers:** `requirements.lock`; `config/sources.yaml` pinning STAC Collection-1, NASA POWER, SoilGrids v2; Pydantic schemas at every fetcher boundary; provenance flag (`source`, `fetched_at`, `schema_version`) on every output JSON; `pyproject.toml` Python pin; migration to `google-genai`.
**Addresses pitfalls:** §5, §11, §12.
**Standard patterns** — no new research needed; lockfile + provenance flag is well-trodden.

### Phase 1 — Temporal Sentinel-2 Pipeline (Axis 1)
**Rationale:** Every composite metric reads `ndvi_temporal.parquet`. Anomaly detection feeds METRIC-01's penalty term. Neighbour-delta feeds METRIC-03. The data layer is the gate to Axis 3.
**Delivers:** `07b_fetch_temporal_s2.py` (pystac-client + stackstac + xarray + SCL+s2cloudless+shadow mask + reject < 70% valid); `data/processed/scenes/YYYY-MM-DD.json`; `data/processed/ndvi_temporal.parquet`; `10b_compute_temporal_metrics.py` (trajectories, anomalies, neighbour annulus); TEMPO-05 frozen fixture month spanning 2022-01-25 with pinned NDVI assertions; per-crop EVI/NIRv path for tree blocks.
**Uses stack:** stackstac, xarray, dask, pystac-client, scipy.signal.savgol_filter, s2cloudless (gated).
**Addresses pitfalls:** §1, §2, §5, §6, §11.
**Needs deeper research during planning:** Shadow projection technique (Lubej) is referenced but not yet codified; s2cloudless threshold tuning for tropical paddy may need a small labelled set.

### Phase 2 — Design System + Unified Shell (Axis 2)
**Rationale:** Tokens before shell (ARCH anti-order). i18n toggle requires a unified shell to live in. Mobile budget enforced at this phase, not retroactively. **Parallelisable with Phase 1** if capacity allows.
**Delivers:** `assets/css/{tokens,components,print}.css`; un-subsetted self-hosted Noto Sans Tamil + IBM Plex WOFF2; `assets/js/{i18n,router,drilldown}.js`; `15_build_dashboard_v3.py` collapsing `index.html` + `dashboard.html` into one hash-routed shell (`#today`, `#temporal`, `#blocks/<id>`, `#health/<metric>`); localStorage-persisted Tamil/English toggle; mobile-responsive layout with Lighthouse-CI gate; `glossary.yaml` for agronomic Tamil terms.
**Uses stack:** CSS custom properties (three-tier tokens), `data-i18n` vanilla JS, native `:lang(ta)` selectors, `<bdi>` for mixed-script runs.
**Addresses pitfalls:** §7, §8, §9, §10.
**Needs deeper research during planning:** Tamil-first agronomy vocabulary (glossary content) requires domain input — flag for the Tamil-fluent agronomist review session.

### Phase 3 — Composite Metrics & Drill-Down (Axis 3)
**Rationale:** This is the user-visible payoff. Depends on Phases 0, 1, 2. Unit tests are the deliverable that prevents formula drift.
**Delivers:** `metrics/{plant_health_index,water_status,yield_outlook}.yaml` declarative formulas with `version`, `formula`, `bands`, `linked_rules`, `narrative_en/ta`; `13b_compute_composite_metrics.py` reading `actions.json` + `trajectories.json` + `metrics/*.yaml`; `data/processed/composite_metrics.json` with `score`, `inputs`, `rules_fired`, `formula_id`, `lineage`; METRIC-04 pytest cases pinning `inputs X → score Y` per formula + sensitivity tests + cross-metric correlation < 0.85; METRIC-05 drill-down table UI inside unified shell.
**Uses stack:** PyYAML, pydantic, pytest, numpy/scipy for `np.trapz` integration.
**Addresses pitfalls:** §3, §4, §6, §8.
**Needs deeper research during planning:** τ calibration for Yield Outlook (0.45–0.58 range, region-specific for tropical paddy); α-weight calibration for PHI (default 0.5 from FAO ASIS, may want per-crop override); NDWI variant verification in existing `04_pixel_analysis.py`.

### Phase 4 — Performance, Smoke Test, Polish (cross-cutting close)
**Rationale:** Optimize against the finished shell. Playwright Tamil golden image is the trust gate that prevents Pitfall 7 reaching production.
**Delivers:** PERF-01 vector-tile / `mapshaper` simplification if telemetry justifies; PERF-02 lazy `import('chart.js')`; service-worker for offline tiles; TEST-01 Playwright headless render asserting charts/map mounted + Tamil golden image with no `▯`; Lighthouse-CI gate on deploy preview ≤ 1 MB initial transfer + TTI ≤ 5 s on Slow-4G + 4× CPU emulation; CDN SRI hashes; rule-dictionary static page; "What changed since last week?" diff banner.
**Uses stack:** Playwright, Lighthouse-CI, `mapshaper` (Node tool used out-of-band for asset prep — not a runtime dep), optional `geojson-vt` + `Leaflet.VectorGrid` if escalation needed.
**Addresses pitfalls:** §7, §10.
**Standard patterns** — performance + CI smoke is well-trodden.

### Phase Ordering Rationale

- **Phase 0 first** because every other phase's tests depend on reproducible numerical output. A milestone built on a non-deterministic foundation invalidates METRIC-04's whole point.
- **Phase 1 and Phase 2 parallelisable** — temporal pipeline (data) and design system (presentation) share no contract; they meet at Phase 3 / 4.
- **Phase 3 last among feature phases** because the composite metrics consume Phase 1's data and Phase 2's tokens. Building scores first forces hardcoding and rework.
- **Phase 4 closes** — optimization without a finished surface is premature.

### Research Flags

| Phase | Needs deeper research during planning? | Reason |
|-------|----------------------------------------|--------|
| Phase 0 | NO (standard patterns) | Lockfile, provenance flags, Pydantic schemas all well-trodden |
| Phase 1 | **YES** | Lubej shadow-projection codification; s2cloudless threshold for tropical paddy; harmonic-fit smoother parameters for the fixture month |
| Phase 2 | **YES** | Tamil agronomy glossary content + agronomist review; real-device WOFF2 testing protocol |
| Phase 3 | **YES** | τ calibration for Yield Outlook in Tamil-Nadu context; α-weight tuning per-crop; NDWI-variant verification + threshold mapping |
| Phase 4 | NO (standard patterns) | Lighthouse-CI + Playwright + service-worker well-trodden |

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| **Stack** | HIGH | Brownfield extension; all recommendations slot into existing pip + static-HTML world; one MEDIUM flag for `s2cloudless` Python 3.12 compatibility (verify at install) |
| **Features (formulas)** | HIGH | Kogan VHI, FAO-56 ET/RAW/TAW, accumulated-NDVI yield all peer-reviewed / official agency sources |
| **Features (weights & thresholds)** | MEDIUM | α=0.5, NDWI thresholds, weight splits (0.4/0.4/0.2 for Water Status), τ=0.5 for Yield Outlook are defensible defaults; per-region calibration deferred to a future season-with-ground-truth |
| **Architecture** | HIGH | Extends an already-mapped codebase; persistence decision (per-scene JSON + Parquet, no SQLite) is unambiguous given workload shape; build-order well-defined |
| **Pitfalls** | HIGH | Remote-sensing pitfalls are multi-source peer-reviewed; reproducibility pitfalls are ESA/ISRIC official notices; Tamil rendering pitfalls have GitHub-issue evidence; mobile-perf pitfalls have CONCERNS.md as direct repo evidence |

### Gaps to address during planning

1. **τ calibration for Yield Outlook** — picked 0.5 as defensible default; tropical-paddy-optimal value unknown without a season of ground truth. Flag in METRIC-03 acceptance criteria that τ is a v1 calibration choice, version-pinned in YAML, will refine after season 1.
2. **Per-crop index selection (NDVI vs EVI/NIRv)** — Pitfall 6 requires per-crop YAML declaration; the actual crop assignment per block needs the owner / agronomist to confirm in Phase 1.
3. **Tamil agronomy glossary content** — names, phrasings, honorific level for the owner-facing voice. Needs Tamil-fluent agronomist for one review pass in Phase 2.
4. **NDWI formula variant** in existing `04_pixel_analysis.py` (Green–NIR vs NIR–SWIR) — threshold ranges differ. Verify at the start of Phase 1 before the temporal pipeline locks in the threshold.
5. **Real-device Tamil render verification** — the Playwright golden image is the proxy; ideally an actual test on the owner's phone-model class (2–4 GB Android Chrome WebView).
6. **Fixture-month selection** — should span 2022-01-25 (Pitfall 5), include both a cloudy paddy month and a clear tree-block month for the saturation test (Pitfall 6); a single month likely insufficient — TEMPO-05 may need 2–3 months.

## Sources

Aggregated from the four research files; deduplicated; grouped by topic. Full citations live in the source files — this is a navigational index.

**Sentinel-2 cloud masking & time-series** — STACK §Axis 1, ARCH §Cloud Masking, PITFALLS §1, §2, §5:
ClearSKY "Best Sentinel-2 Cloud Mask: SCL vs s2cloudless vs FMask"; GEE s2cloudless tutorial; Sentinel Hub Cloud Masks docs; Matic Lubej "Projecting Cloud Shadows from Clouds"; Chen et al. RSE Savitzky-Golay reconstruction; MDPI 2024 cloud-mask comparison; STEP Forum "Baseline 04.00"; Copernicus SentiWiki S2 Processing; ClearSKY "S2 Scaling & Harmonization".

**Composite agronomic indices** — STACK §Axis 3, FEATURES §Composite Metric Formulas, ARCH §Composite Metrics, PITFALLS §3:
NOAA STAR Vegetation Health Products; IDMP VHI/VCI; FAO ASIS dataset; Kogan F.N. (1995, 1997, 2001); MDPI 2024 "Optimizing VHI"; Nature Scientific Data improved VHI; FAO Irrigation and Drainage Paper 56 (full + Ch.8 + Dual Kc Annex); OECD Handbook on Constructing Composite Indicators; Greco et al. Social Indicators Research on composite-index methodology; COINr Weighting chapter.

**Yield-outlook formula family** — FEATURES §METRIC-03, PITFALLS §3:
NASA NTRS Anyamba 2021 accumulated NDVI; PLOS One multi-temporal NDVI rice yield; Frontiers in-season wheat yield prediction; MDPI 2013 phenology threshold method; PMC phenological information for yield.

**Vegetation indices reference** — FEATURES §METRIC-02:
EOS NDWI / NDMI guides; Auravant NDVI/GNDVI/MSAVI2/NDRE/NDWI; Farmonaut Mastering Crop Hydration; Alabama Cooperative Extension Understanding Vegetation Indices; Open-Meteo `et0_fao_evapotranspiration` confirmation.

**Static-site design-system + i18n** — STACK §Axis 2, ARCH §Design System:
"CSS Custom Properties for Design Tokens" (DEV); Backlight "Design Tokens using CSS custom properties"; Andreas Remdt "Super Small i18n Script"; vanilla-i18n GitHub; geojson-vt + Leaflet.VectorGrid; Dominik Schilling "Self-hosting web fonts".

**Bilingual / rural-India / mobile UX** — FEATURES §Tamil/Indian-Rural-Context, PITFALLS §7, §8, §10:
Lollypop FarmRise case study; Inderscience Uzhavan study (Tamil Nadu farmer app); Asha rural-India UX case study; Qaltivate agriculture interface design; Google/fonts #7805 (Noto OT metadata); openhtmltopdf #958 (Tamil rendering); SymbolFYI "Tofu" guide.

**Explainable AI in agriculture** — FEATURES §METRIC-05:
Tandfonline XAI crop-recommendation visualisation dashboards; Frontiers XAI precision crop yield predictions; Wiley Agronomy Journal "AI in farming: building trust"; ResearchGate XAI for transparent decision-making in precision agriculture.

**Reproducibility & API drift** — PITFALLS §11, §12:
ISRIC SoilGrids FAQs; SoilGrids 2.0 REST entry page; ISRIC 2017-services communication; ESA Processing Baseline 05 deployment notice; Element84 Earth Search Collection-1 migration.

**Internal references (HIGH confidence)** — primary truth for the brownfield context:
- `.planning/PROJECT.md` — three locked axes, requirements list, key decisions
- `.planning/INTENT.md` — handoff doc with locked decisions
- `.planning/codebase/{ARCHITECTURE,STRUCTURE,CONCERNS,TESTING,CONVENTIONS,STACK,INTEGRATIONS}.md` — brownfield audit committed at `86f4845`

---
*Synthesis of STACK.md (184 lines) + FEATURES.md (398 lines) + ARCHITECTURE.md (641 lines) + PITFALLS.md (501 lines).*
*Synthesized: 2026-05-10*
