# Stack Research

**Domain:** Geospatial agronomy analytics + static-HTML dashboard (single-farm, brownfield)
**Researched:** 2026-05-10
**Confidence:** HIGH for Axis 1 (well-trodden Sentinel-2 stack); HIGH for Axis 2 (vanilla web is mature); MEDIUM for Axis 3 (composite indices are domain-judgement, not library-selection)

## Scope of this research

This is a **subsequent-milestone, brownfield** stack research. The existing Python + Folium/Leaflet/Chart.js stack is locked (see `.planning/codebase/STACK.md`). Recommendations below are restricted to the three locked axes:

1. Temporal Sentinel-2 cloud-masking + interpolation pipeline
2. Static-HTML design-system + i18n unification
3. Deterministic composite agronomic indices (PHI / Water Status / Yield Outlook)

**Heuristic for every recommendation:** does it slot into the existing pip + static-HTML world without dragging in Node, a backend server, or a new toolchain? If not, rejected.

---

## Recommended Stack

### Axis 1 — Temporal Sentinel-2 pipeline

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| **`pystac-client`** | 0.9.0 (Jul 2025) | STAC search against Element 84 Earth Search | Already in `requirements.txt`; latest minor adds CQL2 filtering — useful for `eo:cloud_cover<=N` server-side pre-filter. Add to existing stack. |
| **`stackstac`** | 0.5.1 (Aug 2024) | Lazy STAC items → `xarray.DataArray` (time, band, y, x) | Standard tool for stacking Sentinel-2 scenes into a datacube. Hands you reprojection-to-common-grid for free, which is the part hand-rolled today. **Add to existing stack** — it sits on top of `rasterio` you already use. |
| **`xarray`** | 2026.4.0 (Apr 2026) | N-d labelled arrays for time-series math | Replaces ad-hoc numpy + per-month loops in `10_compute_ndvi_analytics.py`. Built-in `.interp()`, `.rolling()`, `.resample()` are exactly the temporal ops TEMPO-02 / TEMPO-03 need. Add. |
| **`dask`** | 2025.x | Lazy/chunked compute backing xarray + stackstac | Pulled in transitively by stackstac. Lets the cube stay larger-than-RAM if the season grows beyond one year. Add. |
| **SCL band (built into S2 L2A)** | n/a | Fast, free, deterministic cloud mask | Comes with every Sentinel-2 L2A scene from Element 84 (already used). Mask SCL ∈ {0,1,3,8,9,10} for conservative mode; add 7 for aggressive. **Use as primary cloud mask** — explainable, no model dependency, zero extra compute. |
| **`s2cloudless`** | 1.7.3 (Sep 2024) | ML cloud-probability fallback | Use **only** for tricky scenes where SCL flags bright surfaces (limestone / wet sand) as cloud. Pairs with SCL: cloud-prob from s2cloudless, hard semantic vetoes (snow, shadow) from SCL. Drags in `lightgbm` (~5 MB wheel). **Add gated behind a config flag**, not on critical path. |
| **`scipy.signal.savgol_filter`** | already in `scipy>=1.13` | Smooth NDVI/NDWI trajectories | Standard for remote-sensing time-series denoising; literature consensus that Savitzky-Golay (window 5–9, order 2–3) is the right default for Sentinel-2 5-day cadence. **Already installed**, just use it. |
| **`xarray.DataArray.interpolate_na`** | already pulled by xarray | Linear/cubic gap-fill across `time` dim | Cheaper than Whittaker, deterministic, and good enough for 5-day cadence with SCL gaps. Whittaker is research-paper territory and adds a dependency for marginal gain on a 26-acre, 8-block farm. |

### Axis 2 — UI unification (design tokens + i18n, no build step)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| **CSS Custom Properties (`--var`)** | native, evergreen browsers | Design-token primitives at runtime | Lifts the inline `:root` block already in `outputs/dashboard.html` into one file. **Zero build step, zero dependencies, supports cascade + theming.** Sass would force a build pipeline — explicitly rejected by the static-HTML constraint. |
| **Three-tier token layering** | pattern, not a library | primitive → semantic → component | Standard design-system pattern: `--color-green-600` (primitive) → `--color-text-success` (semantic) → `--metric-card-fg` (component). Lets `templates/health_card.css` (PDF) and the dashboard share one source of truth without duplicating hex codes. |
| **`data-i18n` attribute pattern** | vanilla JS, ~30 LOC | Tamil/English runtime toggle | Pattern: `<span data-i18n="metric.phi.title">…</span>` + JSON dict + one `applyLang(lang)` function reading `i18n/{en,ta}.json` (already on disk). No library needed; code fits in `<script>` block. **Replaces:** any framework dependency. |
| **`vanilla-i18n`** *(optional)* | 1.x | Drop-in if `applyLang` grows | Sub-1KB lib — only adopt if interpolation (`{name}`), pluralization, or namespaces are needed. Currently the i18n JSON is flat key→string, so handwritten is fine. **Defer until needed.** |
| **`<html lang>` + `:lang(ta)` selectors** | native CSS | Per-language font-stack switching | Lets `font-family` differ for Tamil vs English without JS re-flow: `:lang(ta) { font-family: 'Noto Sans Tamil', sans-serif; }`. Native, free, accessible. |
| **Self-hosted woff2 fonts** | n/a | Offline-capable typography | Subset IBM Plex Sans (Latin) and Noto Sans Tamil (Tamil block U+0B80–U+0BFF) with `fonttools` (already a transitive dep of WeasyPrint? — verify), serve from `/static/fonts/` with `font-display: swap`. **Replaces:** Google Fonts CDN dependency (the rural-network hit you flagged in PERF). |
| **`geojson-vt` + `Leaflet.VectorGrid`** | geojson-vt 4.x, VectorGrid 1.3.0 | Client-side vector tiling for PERF-01 | If raw GeoJSON proves too heavy on mobile, slice it in-browser into vector tiles. Both load from CDN; no Node build required. **Add only if PERF-01 telemetry justifies it** — for 8 blocks on 26 acres the existing GeoJSON is probably fine; this is on standby. |

### Axis 3 — Composite agronomic metrics

**Verdict: no new library; build composite indices as pure-Python functions backed by YAML.** The "stack" here is a *pattern*, not a package.

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| **`PyYAML`** | already in stack (`pyyaml>=6.0`) | Weights + thresholds in declarative form | Extends the existing `rules/*.yaml` convention. Each composite metric ships a `metrics/{phi,water,yield}.yaml` declaring inputs, weights, and threshold→band mappings. Same engine pattern as `13_run_rules_engine.py`. |
| **`pydantic`** | 2.9+ | Schema-validate metric YAML at load | Catches typos in weights/thresholds at pipeline boot, not at metric-time. Optional — `dataclasses` + manual checks also work — but pydantic gets you free JSON-schema export for docs. **Add (small win, 1 dep).** |
| **`pytest`** | 8.x | Unit tests asserting "inputs X → score Y" | METRIC-04 explicitly demands this and the repo has zero tests today. **Add as dev-dep.** Closes the `TESTING.md` gap. |
| **Kogan VHI as reference pattern** | formula, not a library | Established weighted-composite precedent | `VHI = α·VCI + (1−α)·TCI` with α=0.5 is the canonical agronomy composite. Plant Health Index follows the same shape: `PHI = w₁·NDVI_norm + w₂·NDWI_norm − w₃·anomaly_count`, weights in YAML, normalisation per-block over the season. **Use the pattern, not the literal index** — VHI needs LST which we don't compute. |
| **`pyeto` (FAO-56 PM)** | 0.2 | ET₀ for Water Status metric | **Reject** — Open-Meteo already returns `et0_fao_evapotranspiration` in its `daily=` response (verified 2026-05-10) and `06_env_profile.py` already requests it. Adding pyeto would re-implement a value we get for free. Document the existing dataflow instead. |
| **NDVI integral via `np.trapz` / `xarray.integrate`** | already installed | Yield Outlook seasonal integral | Trapezoidal integration of the smoothed NDVI curve over the growing window. Stdlib + numpy. No new dep. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `pytest` | Unit tests for METRIC-04 + pipeline regression | Add `tests/` dir, fixture the frozen Sentinel-2 month from TEMPO-05. Keep it CI-able even though no CI runs today. |
| `playwright` (Python bindings) | Headless smoke render of dashboard for TEST-01 | Single-purpose: load the unified HTML, assert charts/map mounted, capture screenshot. ~50 LOC. |
| `fonttools` | Offline subset Tamil + Latin glyphs to woff2 | One-time script under `scripts/build_fonts.py`; output checked into `static/fonts/`. |
| `ruff` | Lint Python (optional) | Already on most modern Python projects. Zero-config; fast. **Defer** unless a lint gate is wanted. |

---

## Installation

```bash
# Axis 1 additions
pip install 'stackstac>=0.5.1' 'xarray>=2026.4.0' 'dask[array]>=2025.5.0'
pip install 's2cloudless>=1.7.3'   # optional, gated by config flag

# Axis 3 additions
pip install 'pydantic>=2.9'

# Dev / tests
pip install -e '.[dev]'   # or: pip install pytest playwright fonttools

# Frontend (CDN-loaded — only if PERF-01 escalates):
#   <script src="https://unpkg.com/geojson-vt@4.0.2/geojson-vt.js"></script>
#   <script src="https://unpkg.com/leaflet.vectorgrid@1.3.0/dist/Leaflet.VectorGrid.bundled.js"></script>
```

`requirements.txt` should grow by 4 lines (`stackstac`, `xarray`, `dask`, `pydantic`); `requirements-dev.txt` is new and holds `pytest`, `playwright`, `fonttools`, `s2cloudless`.

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| `stackstac` | `odc-stac` 0.5.2 | If you start loading **mosaics across many spatial tiles**, odc-stac is ~2.5× faster and has `groupby="solar_day"` for adjacent-scene merge. For a single 26-acre AOI, stackstac's per-scene ergonomics + smaller dep tree win. |
| `stackstac` | Hand-rolled `rasterio` loops (current) | Only if you need byte-exact reproducibility of existing outputs and don't want to retire the per-month caching in `10_compute_ndvi_analytics.py`. The existing code works; migration is gradual. |
| SCL primary + s2cloudless gated | s2cloudless primary | If field validation shows SCL miscalls bright Tamil-Nadu sand/limestone as cloud often enough to dent the trajectory. Switch then; not before. |
| Savitzky-Golay smoothing | Whittaker smoother | When you have multi-sensor fusion (Landsat + S2 + MODIS); for single-sensor S2 over 8 blocks, Savitzky-Golay is plenty and ships in scipy. |
| CSS custom properties | Sass / PostCSS + tokens.json | If you ever adopt a Node build step. We won't — it's an explicit constraint. |
| Vanilla `data-i18n` JS | i18next / Tolgee / Paraglide | When translation count crosses ~200 keys, you want pluralization, ICU MessageFormat, or translator workflow. Currently we have ~50 keys; not worth the dep. |
| `pydantic` | `dataclasses` + manual validation | Ultra-light projects without YAML schemas. We have YAML schemas; pydantic earns its keep. |
| Self-hosted woff2 | Google Fonts CDN (current) | Never — explicit perf constraint (≤ 3s on rural 4G). Self-host is the right call. |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| Node-based build tooling (Vite, webpack, Tailwind CLI, Next.js) | Violates the static-HTML / no-Node constraint locked in PROJECT.md | CSS custom properties + hand-written CSS |
| React / Vue / Svelte for the dashboard | Adds a build pipeline; bundler maintenance; rural-perf hit; existing dashboard is vanilla and works | Vanilla DOM + Leaflet + Chart.js (already there) |
| Tailwind CSS (CDN build) | CDN build is officially deprecated for production; full Tailwind needs Node | Hand-curated CSS tokens in `:root` |
| `sentinelsat` for S2 ingest | Targets the Copernicus Open Access Hub which has been replaced by the Copernicus Data Space Ecosystem; auth changed; slower than STAC+COG | Keep STAC + Element 84 (already in use) |
| Google Earth Engine Python SDK | Requires Earth Engine auth; pulls compute into Google's servers; adds a non-free-tier ceiling; orthogonal to the COG/STAC path you already invested in | Stay on Element 84 STAC + stackstac. GEE is fine for one-off exploration; don't make the pipeline depend on it. |
| `eo-learn` framework | Heavyweight (sentinelhub-py, xarray, dask, scikit-learn, ...) for what we need; designed for ML pipelines, not an 8-block dashboard | Direct stackstac + xarray; cherry-pick s2cloudless from sentinel-hub if needed |
| Whittaker smoother packages (`whittaker-eilers`, custom impls) | Extra dep for marginal gain over Savitzky-Golay at S2 5-day cadence on 8 blocks | `scipy.signal.savgol_filter` |
| `pyeto` for ET₀ | Open-Meteo already returns `et0_fao_evapotranspiration`; pyeto would re-derive what's free | Use the existing Open-Meteo daily field |
| Backend i18n libs (Babel, gettext .po files) | Designed for compiled apps; overkill for a runtime JSON toggle in a single HTML page | Vanilla `data-i18n` + the JSON files already in `i18n/` |
| Heavy charting libs (D3, Plotly, ECharts) | Chart.js is already in use, lazy-load-friendly, ~70 KB gz; swapping is pure cost | Stay on Chart.js 4.4.4 |
| `geopandas.GeoDataFrame.explore()` for the live dashboard | Generates a fresh Folium map each time; the dashboard is unified, not regenerated per block | Reserve folium for the static map output that already works |

---

## Stack Patterns by Variant

**If a single-month frozen fixture is enough for tests:**
- Cache one Sentinel-2 month under `tests/fixtures/s2/` as raw COGs or pre-computed numpy arrays.
- pystac-client mocked with `responses` or a local STAC JSON fixture.

**If field validation shows SCL false-positives on bright soil:**
- Enable s2cloudless gated by `CLOUD_DETECTOR=s2cloudless` env var.
- Combine: `cloud_mask = (scl ∈ veto_set) | (s2cloudless_prob > 0.4)`.

**If mobile dashboard struggles with raw GeoJSON:**
- Promote `geojson-vt` + `Leaflet.VectorGrid` from "standby" to "ship".
- Otherwise keep the simpler raw-GeoJSON path — premature for 8 polygons.

**If translations grow past ~200 keys or need pluralization:**
- Migrate the hand-rolled `applyLang` to `vanilla-i18n` or Paraglide-compiled functions.

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `stackstac>=0.5.1` | `xarray>=2024.x`, `rasterio>=1.3` | Already-installed `rasterio>=1.3` is the floor; xarray must be modern enough for `interpolate_na` |
| `xarray>=2026.4.0` | `numpy>=1.26`, `pandas>=2.0`, Python ≥ 3.10 | All satisfied by current venv |
| `s2cloudless>=1.7.3` | Python 3.8–3.11, `lightgbm` | **Verify Python 3.12 compatibility** — release supports up to 3.11 per PyPI. May need a 1.8.x pre-release or run on 3.11. **Confidence: MEDIUM, flagged for verification at install.** |
| `pydantic>=2.9` | Python ≥ 3.8 | Pydantic v1 → v2 is a breaking change; we're greenfield on this dep so v2 is the right call |
| `pystac-client>=0.9.0` | Python ≥ 3.10 | Already in stack |
| `Leaflet.VectorGrid 1.3.0` | Leaflet 1.x | Compatible with the 1.9.4 you're already loading |

---

## Sources

- [stackstac PyPI](https://pypi.org/project/stackstac/) — version 0.5.1, Aug 2024 (HIGH confidence)
- [s2cloudless PyPI](https://pypi.org/project/s2cloudless/) — version 1.7.3, Sep 2024; LightGBM dep; Python 3.8–3.11 (HIGH confidence; flag Python 3.12 unverified)
- [xarray PyPI](https://pypi.org/project/xarray/) — version 2026.4.0, Apr 2026 (HIGH confidence)
- [pystac-client PyPI](https://pypi.org/project/pystac-client/) — version 0.9.0, Jul 2025 (HIGH confidence)
- [Best Sentinel-2 Cloud Mask: SCL vs s2cloudless vs FMask — ClearSKY](https://clearsky.vision/knowledge/best-sentinel-2-cloud-mask-scl-vs-s2cloudless-vs-fmask) — SCL+s2cloudless complementary pattern (MEDIUM)
- [Sentinel-2 Cloud Masking with s2cloudless — Google Earth Engine](https://developers.google.com/earth-engine/tutorials/community/sentinel-2-s2cloudless) — algorithm description (HIGH; official tutorial)
- [Cloud Masks at Your Service — EO Research](https://medium.com/sentinel-hub/cloud-masks-at-your-service-6e5b2cb2ce8a) — s2cloudless usage guidance (MEDIUM)
- [stackstac docs — basic example](https://stackstac.readthedocs.io/en/latest/basic.html) — STAC→xarray pipeline pattern (HIGH)
- [Comparing odc.stac.load and stackstac — Pangeo Discourse](https://discourse.pangeo.io/t/comparing-odc-stac-load-and-stackstac-for-raster-composite-workflow/4097) — perf trade-offs (MEDIUM)
- [Vegetation Health Index — Integrated Drought Management Programme](https://www.droughtmanagement.info/vegetation-health-index-vhi/) — VHI = 0.5·VCI + 0.5·TCI canonical formula (HIGH)
- [Optimizing the Vegetation Health Index — MDPI Remote Sensing 2024](https://www.mdpi.com/2072-4292/16/23/4507) — composite-index weighting practice (MEDIUM)
- [Reference Evapotranspiration for Irrigation — Open-Meteo blog](https://openmeteo.substack.com/p/reference-evapotranspiration-for) — confirms `et0_fao_evapotranspiration` is a daily variable (HIGH)
- [Open-Meteo API docs](https://open-meteo.com/en/docs) — daily variable list (HIGH)
- [PyETo docs](https://pyeto.readthedocs.io/en/latest/index.html) — FAO-56 PM reference; rejected because Open-Meteo provides the value (HIGH)
- [CSS Custom Properties: Modern Way to Manage Design Tokens — DEV](https://dev.to/snappy_tools/css-custom-properties-the-modern-way-to-manage-design-tokens-1ohg) — three-tier token layering (MEDIUM)
- [Design Tokens using CSS custom properties — Backlight](https://backlight.dev/docs/design-tokens-using-css-custom-properties) — runtime vs build-time variables (HIGH)
- [Building a Super Small i18n Script in JavaScript — Andreas Remdt](https://andreasremdt.com/blog/building-a-super-small-and-simple-i18n-script-in-javascript/) — `data-i18n` attribute pattern (MEDIUM)
- [vanilla-i18n on GitHub](https://github.com/thealphadollar/vanilla-i18n) — drop-in lib if hand-rolled grows (MEDIUM)
- [geojson-vt — GeoJSON Vector Tiles](http://mapbox.github.io/geojson-vt/) — client-side tiling on standby for PERF-01 (HIGH)
- [Leaflet.VectorGrid](https://github.com/Leaflet/Leaflet.VectorGrid) — Leaflet binding (HIGH)
- [Self-hosting web fonts — Dominik Schilling](https://dominikschilling.de/notes/self-hosting-google-web-fonts-helper/) — woff2 self-host pattern (MEDIUM)
- [A practical approach to reconstruct high-quality NDVI time-series — JPRS](https://www.sciencedirect.com/science/article/abs/pii/S0924271621002215) — Savitzky-Golay parameter guidance (HIGH; peer-reviewed)

---
*Stack research for: geospatial agronomy analytics, milestone scope*
*Researched: 2026-05-10*
