# Pitfalls Research

**Domain:** Sentinel-2 cloud-masked time-series + composite agronomic metrics + bilingual rural static dashboard
**Researched:** 2026-05-10
**Confidence:** HIGH for remote-sensing pitfalls (multi-source, peer-reviewed); MEDIUM for rural-mobile UX pitfalls (community + vendor docs); HIGH for reproducibility (official ESA/ISRIC notices).

> **Relationship to `.planning/codebase/CONCERNS.md`** — The brownfield audit already documents repo-level hazards (silent API fallback in `06_env_profile.py`, scene-level `CLOUD_MAX=60` with no SCL masking in `07_fetch_timeseries.py`, 26 MB inline `dashboard.html`, hardcoded coords in 6 places, no rule-YAML schema, no tests, CDN with no SRI, deprecated `google-generativeai` SDK). This file builds the **next layer**: the domain-specific traps the new milestone work is statistically likely to fall into. Where a CONCERNS.md item is the seed of a domain pitfall, it is cited not duplicated.

---

## Critical Pitfalls

### Pitfall 1: SCL-band cloud masking treated as ground truth

**What goes wrong:**
The team replaces the existing scene-level `CLOUD_MAX=60` filter (CONCERNS.md §Fragile Areas) with the Sentinel-2 SCL band, masks classes {3, 8, 9, 10, 11}, and calls cloud masking "done." But Sen2Cor's SCL is well-documented to (a) miss thin cirrus at the "low probability" threshold, (b) confuse cloud shadow with water and dark soil — particularly bad for paddy/Cauvery delta where flooded fields look like shadow, (c) mark white sand, salt, and bright urban as cloud (commission errors), and (d) over-detect clouds near tile edges and over snow. A single SCL pass leaves contaminated NDVI flowing into anomaly detection.

**Why it happens:**
SCL is the official, free, "good enough" mask shipped inside L2A. It's a single pixel-class lookup — irresistibly cheap. Developers conflate "I masked cloud classes" with "I removed cloud contamination."

**How to avoid:**
- **Defense-in-depth, not single mask.** Combine SCL ∈ {3,8,9,10,11} **AND** a CLD-prob threshold from `MSK_CLDPRB`/s2cloudless > 40, **AND** a buffered shadow projection (project cloud geometry along solar azimuth/elevation — `Matic Lubej`'s technique).
- **Reject scenes**, do not just mask, when SCL says < 70% valid pixels over the farm AOI. Half-masked scenes produce biased per-block means.
- For paddy blocks, never trust water/shadow disambiguation — composite with median over a ±15-day window before computing block stats.
- Persist `valid_pixel_pct`, `mask_method`, `mask_version` per scene in `data/processed/monthly/<date>.json`; refuse downstream computation when `valid_pixel_pct < 0.7`.

**Warning signs:**
- Block NDVI drops > 0.2 month-over-month in the absence of harvest or known stress.
- Anomaly rule fires only in monsoon months (Oct–Dec on the Cauvery delta).
- NDWI rises sharply on a date that is also unusually bright (cloud commission) or dark (shadow leak).
- "valid pixel %" is not in the output schema — you cannot tell good scenes from bad after the fact.

**Phase to address:**
Temporal Pipeline phase (TEMPO-01, TEMPO-02). Must land before any composite metric (METRIC-*) consumes the trajectory.

---

### Pitfall 2: NDVI smoother silently hallucinates a healthy growing season

**What goes wrong:**
Whittaker / Savitzky-Golay / BISE smoothers all assume vegetation follows an annual cycle and noise depresses NDVI. They aggressively reconstruct the **upper envelope** of the trajectory. In the Cauvery delta where cyclones, flooding, harvest, and a real vegetation collapse all *also* depress NDVI, the smoother silently fills genuine low-NDVI events with fabricated mid-NDVI values. The dashboard shows a smooth, plausible season trajectory that **disagrees with what the farmer saw in the field**. Anomaly rules then fail to fire on real stress events.

**Why it happens:**
The smoother is presented in tutorials as a "denoising" step. Iterative upper-envelope methods are explicitly designed to over-smooth toward optimistic NDVI — which is the opposite of what an early-warning agronomy tool needs.

**How to avoid:**
- **Smooth for visualization, raw-with-uncertainty for decisions.** The rule engine must read `ndvi_observed` (raw, masked) and `ndvi_observed_count_30d`, never the smoothed series.
- If smoothing is unavoidable for trend display, use **Whittaker with weights driven by per-pixel cloud probability**, not equal-weighted SG. Cap interpolation gap length (e.g., refuse to fill gaps > 30 days; show as broken line).
- Always render two layers on the trend chart: smoothed line + raw observation dots with cloud-probability opacity. The agronomist must see the underlying noise.
- Add a unit test that injects a sustained low-NDVI event (flood/harvest) into a synthetic series and asserts the smoother does **not** fill it back to climatology.

**Warning signs:**
- Smoothed NDVI looks "too clean" — no observable monsoon dip.
- Last-known cloud-free observation was 6+ weeks ago but the chart still shows recent values.
- Farmer reports stress that the dashboard does not show.
- `ndvi_observed_count_30d == 0` but a NDVI value is being displayed.

**Phase to address:**
Temporal Pipeline phase (TEMPO-02, TEMPO-03). Composite metrics phase must declare which series (raw vs smoothed) feeds each rule.

---

### Pitfall 3: Composite metric weighting hides a single broken input

**What goes wrong:**
"Plant Health Index = 0.4·NDVI + 0.3·NDWI + 0.2·anomaly_count + 0.1·rules_fired" looks transparent. But weighted-sum aggregation is **fully compensatory** — a healthy NDVI of 0.8 will mathematically mask a catastrophic NDWI of 0.1. The score reads "78/100, healthy" while a water-deficit emergency is in progress. Worse: when one input is missing (CONCERNS.md notes `gather_data()` silently uses `{}` defaults), the weighted sum re-normalizes against the present inputs and the score stays plausible without the user knowing an input dropped out.

**Why it happens:**
Linear weighted sums are taught as the default in every composite-index tutorial. The OECD Handbook on Composite Indicators explicitly warns this disguises poor performance on individual indicators (see Sources). Equal weighting "feels objective" but encodes a strong assumption that all inputs are equally reliable, equally substitutable, and uncorrelated.

**How to avoid:**
- **Penalty term, not just weight.** Use a partially-non-compensatory aggregation: `score = mean(inputs) − k·max(0, threshold − min(inputs))`. A single critically low input drags the composite down regardless of the rest.
- **Mandatory input presence check.** If any input is `None`/missing, the composite returns `null` with a `missing_inputs: [...]` field. Never silently re-normalize.
- **Surface input vector, not just score.** The drill-down (METRIC-05) must show the input values **and** which input is the bottleneck. "78/100, bottleneck: NDWI=0.1" is honest; "78/100" is misleading.
- **Sensitivity test.** For each composite, unit-test that swapping one input from "good" to "critical" moves the score by at least the magnitude of `weight_i · (max−min)`. If it doesn't, the metric is broken.
- Audit input correlation: if NDVI and NDWI correlate at r > 0.85 over the year, the index is effectively double-counting — either drop one or use a covariance-aware weighting (see Springer review in Sources).

**Warning signs:**
- Score never drops below 60 even on visibly stressed blocks.
- Dropping any input from the dataset and recomputing changes the score by < 5%.
- Score is high but a `rules/anomaly.yaml` rule fired this week.
- `missing_inputs` is not a field in `block_series.<id>.composite`.

**Phase to address:**
Composite Metrics phase (METRIC-01..05). The `METRIC-04` unit-test deliverable already in PROJECT.md must include the sensitivity tests above.

---

### Pitfall 4: Composite metric agrees with itself, disagrees with the field

**What goes wrong:**
PHI / Water Status / Yield Outlook are all computed from substantially the same upstream signals (NDVI, NDWI, rainfall). When NDVI is contaminated (Pitfall 1) or smoothed (Pitfall 2), all three composite scores drift together in the same direction. The dashboard looks internally consistent — three scores agreeing — and the farmer overrules the dashboard from field observation. Trust collapses.

**Why it happens:**
Index designers optimize for "metrics tell a coherent story." But coherence among indices that share inputs is mechanical, not evidentiary. Without external validation against ground truth (yield records, farmer observation diary, neighbour-farm sanity check), the system is unfalsifiable.

**How to avoid:**
- **Ground-truth feedback loop.** Add a single `ground_truth_log.csv` (farmer's text observation per block per visit) read by `13_run_rules_engine.py`. When a metric and the latest observation disagree, the rule engine emits a `metric_disagreement` action surfacing the conflict — never auto-resolved.
- **Neighbour benchmark as independent signal.** TEMPO-04 must source NDVI for nearby farms from the **same** Sentinel-2 pipeline so anomalies that are regional (real) vs farm-specific (real but local) vs sensor-only (fake) become distinguishable.
- **One metric must not be derivable from another.** If `Yield Outlook = f(NDVI integral)` and `PHI = g(NDVI, ...)`, they share a dominant input — declare this in the formula docstring and avoid presenting them as independent confirmations in the UI.

**Warning signs:**
- All three composite scores move in lockstep over the trajectory (corr > 0.9).
- Farmer-reported events never appear in the dashboard's anomaly list.
- Neighbour benchmark percentile is computed from a different pipeline / dataset than farm NDVI.

**Phase to address:**
Composite Metrics phase (METRIC-04 unit tests must include cross-metric correlation assertion); Temporal Pipeline phase (TEMPO-04 neighbour benchmark provenance).

---

### Pitfall 5: Sentinel-2 baseline-04.00 reflectance offset breaks the long history

**What goes wrong:**
On 25-Jan-2022, ESA introduced a +1000 DN radiometric offset in Sentinel-2 L1C/L2A products (Processing Baseline 04.00) so quantized reflectance no longer truncates negatives. The full archive has been re-processed into Collection 1 (rolled out 2022→2024). Code that downloaded scenes pre-2022 and post-2022 from a non-harmonized collection (or mixed sources) and computed NDVI with a single fixed formula sees a **false step-change** in NDVI on Jan-25-2022. The current pipeline pulls 2021-06 → 2026-04 (60 months, see CONCERNS.md) which **straddles this boundary**.

**Why it happens:**
The offset is invisible at the user code level — it's metadata in `BOA_ADD_OFFSET`. Tutorials written before 2022 don't mention it. Some platforms (GEE `HARMONIZED`, Sentinel Hub `harmonizeValues`) silently fix it; raw STAC + rasterio reads do not. The code assumes one B4/B8 scaling for all dates.

**How to avoke:**
- Use the **`COPERNICUS/S2_SR_HARMONIZED`** GEE collection (or Element84 `sentinel-2-c1-l2a` Collection-1 STAC) and pin the collection ID in a config file with a comment explaining why.
- If reading from a raw L2A SAFE/zarr, apply: `if BOA_ADD_OFFSET is set: SR = (DN + offset) / 10000 else SR = DN / 10000`. Never hardcode `/10000`.
- Add a regression test (TEMPO-05 frozen fixture month requires this) that includes both a pre-2022-01-25 month and a post-date and asserts derived NDVI is on a continuous distribution across the boundary.
- Document the collection ID and offset handling in the dashboard's "About this data" footer.

**Warning signs:**
- Mean NDVI for Jan-2022 differs from Dec-2021 by a large constant (~0.1) for every block.
- Code computing NDVI uses a literal `/ 10000` with no offset branch.
- The collection ID is `COPERNICUS/S2_SR` (deprecated) instead of `COPERNICUS/S2_SR_HARMONIZED`.

**Phase to address:**
Temporal Pipeline phase (TEMPO-01 must pin a harmonized collection; TEMPO-05 fixture must span the 2022-01-25 boundary).

---

### Pitfall 6: NDVI saturation hides dense-canopy stress

**What goes wrong:**
NDVI saturates at LAI ≳ 3–4 (mature paddy, banana, mango canopy). For Kaduveti's tree blocks (mango/coconut/casuarina), NDVI sits at 0.7–0.85 year-round and barely moves under moderate stress; the same ratio for declining canopy and healthy canopy makes early-stage stress invisible. The "Plant Health Index" derived from NDVI then mis-classifies a stressed mango orchard as healthy until canopy collapses irreversibly.

**Why it happens:**
NDVI is the default tutorial vegetation index. It's defensible to use it for paddy at panicle stage but failing for tree blocks is a known limitation, not a bug. Most agro-tech demos optimize on grain crops.

**How to avoid:**
- For tree blocks, replace NDVI in the composite with **EVI** (uses blue band, saturates at higher LAI) or **NIRv** (NIR × NDVI; sensitive in dense canopy and physically tied to GPP). Both compute from existing S2 bands.
- Per-crop index selection in `rules/<crop>.yaml` (e.g., `index: evi` for mango, `index: ndvi` for paddy). Hardcoding NDVI farm-wide is wrong.
- Compute and log per-block per-month index value AND its 95th-percentile-of-history; flag "NDVI saturated, EVI active" in the metric drill-down.

**Warning signs:**
- Mango/coconut block NDVI std-dev across the year < 0.05.
- Block trajectory is a flat line near 0.8 while neighbouring annual-crop blocks vary 0.2–0.7.
- The farmer reports a tree-block problem but the dashboard score is unchanged.

**Phase to address:**
Composite Metrics phase (METRIC-01 must declare per-crop index choice); Temporal Pipeline phase must compute EVI/NIRv alongside NDVI for tree blocks.

---

### Pitfall 7: Tamil glyph rendering breaks on the farmer's actual phone

**What goes wrong:**
The dashboard tests fine in dev (macOS, latest Chrome, fast Wi-Fi) and renders **tofu (▯)** or partial conjuncts on the owner's actual device — likely a 2–4 GB RAM Android, Chrome on Android Webview, occasional offline. Tamil is a complex script: the cluster `க்ஷ` and conjuncts like `ண்ட` need OpenType GSUB/GPOS substitution, which fails when (a) the font subset omits required glyphs, (b) the OS font fallback chain doesn't include any Tamil-capable font, (c) the font loads after first paint and FOUT swaps mid-cluster, or (d) UI-05 self-host strips the font's `dlng`/`slng` OT metadata that Chromium uses for run segmentation (known Chromium issue with Noto family).

**Why it happens:**
Latin-only developers don't visually catch broken Tamil. CI doesn't render. Self-hosting strips metadata. WOFF2 subsetting tools (`pyftsubset`) by default drop ranges the developer didn't know were needed.

**How to avoid:**
- Self-host **Noto Sans Tamil** as a single complete WOFF2 (not subsetted) — it is ~250 KB, the budget allows it. Subset only as a follow-up after end-to-end Tamil rendering verifies on real-device.
- `font-display: swap` is wrong for Tamil; use `font-display: block` with a 200ms timeout so cluster-shaped text never flashes as Latin fallback (which mangles conjuncts).
- Include `dlng="Taml"` and `unicode-range: U+0B80-U+0BFF, U+200C-U+200D, U+25CC` in the `@font-face` declaration.
- Render fallback chain: `'Noto Sans Tamil', 'Latha', 'Nirmala UI', sans-serif` — add Windows/Android system Tamil fonts before generic sans.
- **Real-device CI gate.** Playwright headless renders the dashboard with `--lang=ta`, screenshots the Tamil section, and a small golden-diff test asserts no `▯` and that conjuncts match. CONCERNS.md flags zero CI today; this is the chance.
- Validate i18n at render time, not just at extraction (`scripts/validate_i18n.py` checks key parity but not glyph coverage).

**Warning signs:**
- Tamil section width changes after font loads (FOUT, broken cluster shaping).
- A Tamil string contains characters outside U+0B80–U+0BFF (likely an English fallback embedded in a translation).
- WOFF2 file < 60 KB (over-subsetted, glyphs missing).
- Tamil text wraps at clearly wrong points (no joiner handling).

**Phase to address:**
UI Unification phase (UI-03 i18n toggle + UI-05 font self-hosting must include real-device render test). Should not ship without Playwright Tamil-render gate.

---

### Pitfall 8: Bilingual copy that is "translated" but not actually translatable

**What goes wrong:**
Translation strings written in English with placeholders ("Block {name} health is {score}/100") translate cleanly via `i18n/ta.json`, but agronomy phrases ("water deficit accumulating", "panicle stage at risk", "vegetative vigour declining") don't have direct Tamil equivalents — the translator either transliterates English words ("வாட்டர் டெஃபிசிட்") or substitutes a vague phrase that loses precision. The English version reads as actionable; the Tamil version reads as bureaucratic, and the Tamil-first owner stops trusting the dashboard. CONCERNS.md notes `validate_i18n.py` checks key parity but not semantic adequacy.

**Why it happens:**
i18n keyed on developer-chosen English strings. Translator works string-by-string with no agricultural-domain context. Pluralization/gender/honorifics in Tamil aren't expressible in flat key/value JSON.

**How to avoid:**
- **Tamil-first authoring** for the agronomy vocabulary: write rules narratives in Tamil first, English as the explicit translation. The owner is the primary audience.
- Add a `glossary.yaml` of agronomic terms (panicle, deficit, vigour, etc.) with the canonical Tamil rendering and an example sentence; the rule narratives reference the glossary.
- Tamil-fluent agronomist reviews the top-20 rule narratives; this is a one-shot review, not ongoing.
- For numeric units always pair the unit with a script-aware token: `{value}{unit_ta}` where `unit_ta` is "மிமீ" (mm) etc., never "mm" inside Tamil prose.
- Avoid bidirectional mixed runs (Tamil prose with quoted English term) where possible — when unavoidable wrap with `<bdi>` so browsers don't reorder around digits/Latin.

**Warning signs:**
- Tamil string contains > 30% Latin characters or Latin loan-words.
- The English narrative is longer than the Tamil narrative by 2× (signals the Tamil is summarizing/dropping info).
- New rule shipped with `narrative_en` but not `narrative_ta` (only English fallback shown; CONCERNS.md notes `SafeFormat` swallows missing keys silently).

**Phase to address:**
UI Unification phase (UI-03). Glossary should land before composite-metric drill-down narratives are written.

---

### Pitfall 9: Rule YAML drift — silent typos, unit confusion, threshold creep

**What goes wrong:**
CONCERNS.md already flags this: `eval_condition` silently treats unknown operators as no-op, `crop_matches` silently fails on unknown crops, `SafeFormat` swallows missing keys. New rules added during the temporal/composite phases will compound this. The deeper, domain-specific traps are: (a) **unit confusion** — `forecast.water_deficit_mm_14d` (mm) compared against `0.5` (interpreted as mm? cm? meters?), (b) **threshold creep** where each new rule slightly relaxes the previous threshold to "make it fire on this farm," eroding ground truth, (c) **inverted logic** — `>` vs `<` typo in a YAML predicate cannot be caught by Python type-checking.

**Why it happens:**
YAML is intentionally untyped. No schema → no validation. Domain experts edit thresholds by feel. Diffs over months drift.

**How to avoid:**
- **JSON Schema for `rules/*.yaml`** with required units in field names: `water_deficit_mm_14d_gt: 5` not `water_deficit_14d > 5`. Schema validation in CI; refuses build on schema violation.
- Each numeric threshold field is **typed and unit-tagged**: `{ value: 5, unit: "mm", direction: "gt" }`.
- **Golden-fixture test per rule.** Hand-built input contexts (one positive, one negative, one boundary) under `tests/fixtures/rules/<rule>.yaml`; refactor cannot silently flip rule firings (CONCERNS.md highlights this exact risk).
- Threshold change requires a corresponding fixture update — if the threshold shifts but no fixture catches it, CI fails.
- Annotate every threshold with a citation comment: `# source: TNAU paddy crop calendar 2024, p.12`. Threshold-creep PRs are visible in diff.

**Warning signs:**
- A rule fires in dry-run but never on real data (or vice versa).
- A unit appears once as `mm` and once as `cm` in different YAMLs.
- Threshold edited in last 30 days with no fixture update commit.
- New `when:` predicate uses an operator not in the schema enum.

**Phase to address:**
Temporal Pipeline + Composite Metrics phases (rules consume both). Schema + fixtures should be added in the same phase that introduces the first new rule.

---

### Pitfall 10: Static-site dashboard fails on rural mobile despite "passing" on dev laptop

**What goes wrong:**
The dashboard reaches "looks done" on the developer's M-series Mac in Chrome with full bandwidth, then chokes on the actual user's device:
- **GeoJSON > 5 MB** (CONCERNS.md notes the dashboard already inlines layers via `gather_data`) — Leaflet's `L.geoJson` is well-documented to crash mobile browsers at 40k+ features and degrade severely with high-precision coordinates, even for small farms when polygons are at full S2 resolution. Memory on a 3 GB Android Chrome tab is ≈ 200 MB before OOM.
- **Chart.js eager-load** (CONCERNS.md): blocks first paint on a tab the user may never open; main-thread work spikes when the JSON literal `FARM_DATA = {...}` parses.
- **Leaflet tile cache misses on intermittent connectivity** — the default OSM/Esri tile providers don't honour `Cache-Control` aggressively; field-mode reload after a tunnel re-fetches everything.
- **Self-hosted font 404 on Netlify subpath** — UI-05 self-hosts but if the build path is wrong, the request 404s, swap waits the full block period, the user sees a blank where Tamil should be.

**Why it happens:**
"Static site" is treated as automatically performant. Developer has not field-tested. Single payload feels simpler than lazy-loading.

**How to avoid:**
- **Performance budget enforced in CI.** Initial HTML+CSS+JS+font+critical-data ≤ 1 MB gzipped (PROJECT.md sets ≤ 2 MB; tighten to 1 MB to leave headroom for tiles). Fail build on regression. Use Lighthouse-CI / `size-limit`.
- **Coordinate precision pass.** `mapshaper -simplify dp=0.0001 keep-shapes` and round to 5 decimal places (~1 m precision; far below S2's 10 m pixel — anything more is theatrical). CONCERNS.md flags this as not done today.
- **Lazy-load Chart.js + month-data.** `import('chart.js')` only when the trend tab activates. `fetch('data/processed/months_index.json')` for the month list, then per-month full data on demand. CONCERNS.md flags the all-in-one `FARM_DATA` literal.
- **Cache headers on the static host.** If on Netlify/CF: `_headers` file with `Cache-Control: public, max-age=31536000, immutable` for hashed assets, `max-age=3600` for HTML. Tile provider that supports HTTP cache (Stadia/MapTiler) over OSM.
- **Service worker for offline tiles** (UI-05 self-host claim "works offline" on `index.html` line 191 in CONCERNS.md is currently false). Cache the visible-tile set on first load; return cached on subsequent visits.
- **Test on a throttled emulator profile** before claiming done: Chrome devtools "Slow 4G" + 4× CPU slowdown + 3 GB device emulation.

**Warning signs:**
- Dev console shows `farm_boundary.geojson` larger than 200 KB.
- Coordinates in GeoJSON have > 5 decimal places.
- Initial bundle includes Chart.js without `defer` or `import()`.
- No `Cache-Control` header on Netlify deploy preview.
- Time-to-interactive on Slow-4G emulator > 5 s.

**Phase to address:**
UI Unification phase (UI-04 mobile responsive must include perf budget; UI-05 font self-hosting); cross-cutting PERF-01/PERF-02 fold in here. CI Lighthouse gate is the verification.

---

### Pitfall 11: Source schema drift breaks the cron silently

**What goes wrong:**
The pipeline depends on three free APIs (Open-Meteo, NASA POWER, ISRIC SoilGrids) plus Sentinel-2 STAC. Each has changed its schema or endpoint within recent memory:
- **Sentinel-2** baseline 04.00 offset (Pitfall 5); also Element84 / Sentinel Hub STAC have been migrating from Collection-0 to Collection-1 IDs — pinning `sentinel-2-l2a` (Collection-0, frozen) vs `sentinel-2-c1-l2a` (Collection-1) silently picks different scenes.
- **NASA POWER** has rolled API versions (v8 → v9) with field-name changes; older endpoints redirect with warnings then 404.
- **ISRIC SoilGrids** retired the v1 REST API on 2020-06-20 in favour of v2 at `rest.isric.org/soilgrids/v2.0`; the v2 API is in beta and ISRIC has paused service for maintenance more than once. Schema for `properties/query` has changed depth labels and uncertainty quantiles.
- **Open-Meteo** has added/removed parameters and changed default models without notice.

CONCERNS.md already flags `06_env_profile.py` silently substitutes hardcoded TNAU normals on API failure with no `source` flag in the JSON. Same risk applies to every fetcher: schema drift produces empty/None fields, fallback (or worse, silent partial data) propagates, dashboard renders, no one notices for weeks.

**Why it happens:**
Free APIs are "free" — no SLA, no migration emails. Schema is implicit in JSON, not enforced. Cron runs at 4 AM, no one reads logs.

**How to avoid:**
- **Pydantic / dataclass schemas at the API boundary.** Every fetcher parses into a typed model — schema drift raises at fetch time, not weeks later in `13_run_rules_engine.py`.
- **Pin and document collection/version IDs** in a single `config/sources.yaml`: `sentinel2.collection: "sentinel-2-c1-l2a"`, `soilgrids.api: "v2.0"`, `nasa_power.community: "AG"`, `nasa_power.version: "v9"`. Comment with the URL and the date pinned.
- **Provenance flag in every output JSON**: `{ "source": "live_api", "fetched_at": "...", "schema_version": "..." }` or `{ "source": "fallback_static", ... }`. Dashboard refuses to display fallback data without a visible "stale" badge.
- **Daily smoke test** that hits each API once and asserts the schema; alert (email/Slack/even a `failures.log` watched by cron) on drift.
- **Frozen test fixture per source** committed to `tests/fixtures/sources/` so unit tests don't depend on live APIs and a real-vs-frozen diff catches drift.

**Warning signs:**
- Output JSON has the same field values for many days running (silent freeze or fallback).
- API client uses unversioned base URL.
- `env_profile.json` lacks a `source` field.
- HTTP 301/302 redirects in fetcher logs (API migration warning).

**Phase to address:**
Cross-cutting / Temporal Pipeline phase (TEMPO-01..05 all depend on this). Should land alongside TEMPO-05 frozen fixture month — same test scaffold.

---

### Pitfall 12: Reproducibility erosion — pipeline gives different answers on different machines

**What goes wrong:**
CONCERNS.md notes (a) `requirements.txt` floor-pins only, (b) Python 3.14 venv with no documented minimum, (c) deprecated `google-generativeai`. Add to that: rasterio/GDAL is notoriously sensitive to platform binary wheels (Linux glibc vs macOS arm64 vs CI Ubuntu); pyproj's PROJ database version affects projection results in the 6th decimal; xarray/dask/numpy 2.0 transition has broken many scientific stacks. Six months from now `pip install -r requirements.txt` produces a different NDVI value for the same scene on the same input. Rules fire differently. The "regression test fixture month" (TEMPO-05) becomes a ground truth that disagrees with itself across machines.

**Why it happens:**
Geo Python ecosystem is the worst case: native deps + scientific math + active major-version transitions. Floor pins compound the risk over time.

**How to avoid:**
- **Lockfile.** `uv pip compile requirements.in -o requirements.lock` (or `pip-tools`). Lock all transitive deps.
- **Python version pinned** in `pyproject.toml` `requires-python = ">=3.11,<3.13"` (avoid 3.14 bleeding edge — CONCERNS.md flags this explicitly).
- **Numerical determinism on fixture data.** TEMPO-05 fixture must round NDVI to 4 decimal places before assertion to absorb sub-floating-point drift; document this tolerance.
- **Containerize the pipeline.** A simple `Dockerfile` based on `osgeo/gdal:ubuntu-...` for cron usage; no need for k8s, just bit-reproducible math.
- **Migrate `google-generativeai` → `google-genai`** during this milestone (CONCERNS.md flag) — sunset risk is real and the new SDK has different model identifiers.

**Warning signs:**
- Same scene, different NDVI on dev machine vs CI.
- `pip install` in CI installs different sub-versions than developer's local venv.
- Health-card PDF generator works locally, breaks in CI (Gemini SDK breakage).

**Phase to address:**
Cross-cutting (TEST-01) — must land before any composite metric is asserted via unit test (METRIC-04), otherwise the unit tests are non-deterministic.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Single SCL pass + scene-level cloud %, no s2cloudless / no shadow projection | One LOC of mask logic | Contaminated NDVI propagates into every composite; anomaly rules become noise | Only as a stop-gap fallback when the better mask fails — must be flagged in output JSON |
| Smoothed NDVI shown without raw observation overlay | Pretty chart | Hides data gaps, hallucinates healthy seasons | Never — at minimum, observation count must be visible |
| Equal-weighted linear composite with no penalty term | Trivial to compute | Compensatory aggregation hides single-input failures | Only for prototype demo; shipped composites must be partially non-compensatory |
| Inlined dashboard data (`FARM_DATA = {...}`) | One file to deploy | 26 MB initial payload (CONCERNS.md), main-thread blocked, cannot cache | Never at this point — repo already has the regression |
| Translation strings keyed on English | Familiar dev workflow | Tamil-first user gets second-class language; agronomy idioms lost | Acceptable for the dashboard chrome (buttons, headers); not for rule narratives |
| Floor-only pinned `requirements.txt` | Fast initial install | Pipeline gives different NDVI 6 months later | Never — lockfile is mandatory before METRIC-04 unit tests |
| Hardcoded farm coordinates (CONCERNS.md: 6 places) | Saves a config plumb | Drift between scripts; multi-farm migration painful | Acceptable only if reduced to a single canonical `config.py` import — multiple hardcode is never acceptable |
| Silent API fallback to TNAU normals (CONCERNS.md) | Pipeline never breaks the cron | Dashboard shows wrong data with no warning | Never silent — must set `source: "fallback_static"` and the UI must surface it |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Sentinel-2 STAC (Element84 / Earth Search) | Pinning `sentinel-2-l2a` (Collection-0, deprecated) instead of `sentinel-2-c1-l2a` (Collection-1) | Pin Collection-1; document the migration date; refresh fixture if collection retires |
| Sentinel-2 reflectance scaling | `SR = DN / 10000` regardless of date | Branch on `BOA_ADD_OFFSET`: pre-2022-01-25 use no offset, post use offset (or use `_HARMONIZED` collection that hides the boundary) |
| Sen2Cor SCL band | Treating SCL=4 (vegetation) as definitive | Combine SCL classes with `MSK_CLDPRB > 40` and shadow projection — SCL alone misses cirrus and confuses paddy/water/shadow |
| GEE `s2cloudless` | Using default 50% probability threshold globally | Tropical paddy needs 30–40% (more aggressive); tune per region with a labelled validation set |
| NASA POWER | Hard-coding `parameters` query string with old field names | Pin `community` (`AG`/`RE`/`SB`), API version, parameter list in config; parse into a typed model |
| ISRIC SoilGrids v2.0 | Treating beta API as production with no fallback | Cache the once-fetched soil profile (it doesn't change); refresh annually; do not depend on live availability |
| Open-Meteo forecast | Assuming default model is stable | Pin `models=` parameter; assert response schema |
| Leaflet tile providers | Default OSM tile URL with no attribution / heavy use | Switch to a provider that allows the volume (Stadia, MapTiler with API key, or self-hosted MBTiles) — but free OSM is fine for a single-farm tool |
| Chart.js | Loading via `<script>` in `<head>` | `defer` minimum; `import()` on tab activation; tree-shake by importing only the chart types used |
| Google Fonts | `<link>` to googleapis.com (CDN) | Self-host WOFF2; stable, GDPR-friendly, faster on rural 4G; preserve OT metadata when subsetting |
| Gemini API (`google-generativeai`) | Continuing on the deprecated SDK (CONCERNS.md) | Migrate to `google-genai` (new SDK + new model IDs) during this milestone |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| GeoJSON at full coordinate precision | Map pan/zoom janky on phone; tab memory > 200 MB | `mapshaper -simplify dp=0.0001`; round to 5 decimals; use Leaflet canvas renderer for > 1k features | Already breaks for tree-block layers (~hundreds of polygons); will worsen if `crop_blocks.geojson` grows |
| Inline base64 images in HTML | Initial parse 5+ seconds on 3 GB Android | Reference by relative URL; let the browser cache individually | At any image total > 200 KB; CONCERNS.md notes 26 MB inline today |
| Eager Chart.js + eager month data | First paint blocked by JS parse | Lazy `import('chart.js')` on tab activation; lazy `fetch()` per-month detail | Already affecting cold-start; gets worse with more months |
| Smoothing the entire history on every page load | TTI grows with history length | Pre-compute smoothed series in pipeline; ship JSON, not JS computation | At ~24+ months of history |
| Cloud-mask pipeline downloading full S2 tiles | Hours-long cron, GB of bandwidth | Use STAC `assets[band].href` + windowed `rasterio.open` over `/vsicurl/`; fetch only the AOI box | At every run on a metered connection |
| Service-worker missing → no offline tiles | Field reload re-fetches everything | Workbox precache of basemap tiles for AOI bbox + zooms 14–18 | Rural 4G dropouts (every field visit) |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Static site assumed not to need a deploy auth | Embedded farm coords, owner contact, soil profile leak via crawler | Cloudflare Access or simple HTTP basic auth on Netlify even for static; the dashboard is private |
| `.env` GEMINI_API_KEY committed by mistake (CONCERNS.md) | Key abuse on free-tier consumer | `gitleaks` pre-commit; `.env.example`; rotate the current key now |
| CDN scripts without SRI (CONCERNS.md) | Supply-chain compromise of jsdelivr/unpkg/Google Fonts injects JS into the dashboard | Vendor locally OR add `integrity=` SRI on each CDN reference |
| User-generated GeoJSON via the polygon editor | Editor accepts arbitrary GeoJSON; an injected feature with HTML in `properties.name` runs in Leaflet popup | Sanitize all string fields before binding to popup HTML — Leaflet `bindPopup(string)` does not escape |
| Health-card PDF generation accepts text from Gemini | LLM-injected content in PDF (less harmful than a web context but still surprising) | Schema-validate Gemini response; reject if it contains URLs/scripts |
| `run_app.py` defaults to 127.0.0.1 (CONCERNS.md) but `--host 0.0.0.0` exposes the whole repo | LAN exposure of `data/`, `outputs/`, `.env` if someone overrides | Refuse non-loopback bind unless `--allow-public` and warn loudly |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Showing "Plant Health: 78/100" with no inputs visible | Owner cannot reason about the score; trust collapses the first time it disagrees with the field | Drill-down shows input vector + which input dragged the score; bottleneck called out (METRIC-05) |
| Showing a smooth trend line with no observation dots | Looks confident even when last clear scene was 8 weeks ago | Always render observation count + age-of-most-recent-clear-pixel alongside the trend |
| Numbers in English (digits or units) inside Tamil prose without `<bdi>` | Line-break and bidi reorder around digits create misread values | Wrap units/values in `<bdi>` tags; use Tamil numerals only if the user explicitly prefers |
| Default language detection from browser | A bilingual owner using a borrowed phone gets the wrong default | Persistent language toggle (UI-03) stored in localStorage; explicit, not auto-detected |
| Tooltips on tap-only interfaces | Hover-only patterns are invisible on phone | Tap-toggle popover with a visible affordance (info icon) |
| Showing "as of 2 hours ago" without timezone | Owner doesn't know if the data is from this morning or last night | Render in IST explicitly: "10 May 2026, 09:32 IST" |
| PDF health card with right-to-left or mixed-script paragraphs | `weasyprint` font fallback for Tamil at PDF build time can corrupt clusters | Render Tamil in PDF with `@font-face` to a local Tamil-capable WOFF2 — not relying on system font |
| "Sync" or "refresh" button that re-runs the cron from the browser | User taps repeatedly during a network glitch, hammers free-tier APIs | Disable button while in flight; show data freshness without a manual refresh button |

## "Looks Done But Isn't" Checklist

- [ ] **Cloud masking:** `valid_pixel_pct > 0.7` enforced per scene, not just SCL classes nulled — verify `data/processed/monthly/<date>.json` has the field and downstream refuses to compute when below threshold.
- [ ] **Cloud-shadow projection:** Verify that for at least one known cloudy month, shadow pixels are masked even though SCL marked them as "vegetation" — visual diff against raw RGB.
- [ ] **NDVI smoothing:** Inject a synthetic 60-day low-NDVI event into the test fixture; assert the smoother does not fill it.
- [ ] **Composite metric:** Drop one input from a known-good context; assert composite returns `null` with `missing_inputs` populated, not a partial number.
- [ ] **Composite metric:** Set one input to its "critical" value; assert composite drops by ≥ the weighted contribution of that input — sensitivity test.
- [ ] **Cross-metric independence:** Pearson r between PHI / Water Status / Yield Outlook over the test fixture < 0.85.
- [ ] **Sentinel-2 collection:** Configured collection ID is Collection-1 (`sentinel-2-c1-l2a` or `COPERNICUS/S2_SR_HARMONIZED`); reflectance offset handled across the 2022-01-25 boundary.
- [ ] **EVI/NIRv for tree blocks:** Crop YAML declares per-crop index; verify mango/coconut blocks use EVI in the composite, not NDVI.
- [ ] **i18n parity:** `validate_i18n.py` runs in CI (CONCERNS.md flags it isn't); plus a render-test asserting Tamil text contains no Latin characters and no `▯`.
- [ ] **Tamil glyph render:** Playwright headless screenshot in `--lang=ta` matches a golden image for at least one rule narrative with conjuncts.
- [ ] **Self-hosted font:** Network panel shows `noto-sans-tamil.woff2` 200 OK from the deploy origin (not 404, not Google CDN); file size > 100 KB (not over-subsetted).
- [ ] **Performance budget:** Lighthouse-CI run on the deploy preview; initial transfer ≤ 1 MB, TTI ≤ 5 s on Slow-4G + 4× CPU emulation.
- [ ] **Lazy Chart.js:** Network panel confirms `chart.js` is requested only after the trend tab is activated.
- [ ] **GeoJSON simplification:** Coordinates are at most 5 decimal places; total inline GeoJSON < 200 KB.
- [ ] **Cache headers:** Static assets have `Cache-Control: immutable`; HTML has short max-age.
- [ ] **Provenance:** Every output JSON has `source: live_api | fallback_static | cached` and `fetched_at`; dashboard refuses to render fallback as live without a "stale" badge.
- [ ] **Lockfile:** `requirements.lock` committed; CI installs from the lockfile, not `requirements.txt`.
- [ ] **Rule schema:** All `rules/*.yaml` validate against `rules/schema.json` in CI; unknown operators rejected, not silently no-op.
- [ ] **Rule fixtures:** Every rule has positive + negative + boundary fixture under `tests/fixtures/rules/`.
- [ ] **Gemini SDK:** Migrated to `google-genai`; old `google-generativeai` removed from `requirements.txt`.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Contaminated NDVI shipped to dashboard | LOW (re-mask + re-compute) | Add SCL+s2cloudless+shadow mask, re-run pipeline for affected months, re-aggregate composites; flag affected dates in the UI history |
| Smoothed series hallucinated a season | MEDIUM (trust damage) | Switch to weighted Whittaker; re-publish; add prominent "raw observations" toggle; communicate the change to the owner with the diff |
| Composite metric mis-classified stress | HIGH (trust + agronomy decision) | Switch to non-compensatory aggregation; re-compute history; document the change; flag historical scores in the UI as "method v1, recomputed" |
| Tamil glyph broken in production | LOW (font fix) | Replace WOFF2 with un-subsetted Noto Sans Tamil; bust cache; verify on real device |
| Bilingual copy drifts | MEDIUM (translator round) | Tamil-first re-author of rule narratives; glossary review; re-validate `i18n/ta.json` |
| Sentinel-2 baseline boundary glitch in long history | LOW (config + recompute) | Switch to `_HARMONIZED` collection or apply offset branch; recompute affected months |
| API schema drift in upstream source | LOW–MEDIUM | Update typed schema; redeploy; if outage, render the cached `source: cached` value until next successful fetch |
| Dashboard 26 MB on first load | LOW (refactor data fetch) | Externalize `FARM_DATA` to JSON files; lazy-fetch; verify with Lighthouse |
| `requirements.txt` non-reproducible | LOW (lockfile) | `uv pip compile` → commit lockfile → freeze CI |
| Rule YAML typo | LOW once schema in place | Schema validation catches at next CI run; fix and redeploy |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1. SCL-only cloud masking | Temporal Pipeline (TEMPO-01) | TEMPO-05 fixture + golden NDVI assertion across cloudy months |
| 2. Smoother hallucinates season | Temporal Pipeline (TEMPO-02, TEMPO-03) | Synthetic event injection unit test |
| 3. Compensatory composite hides input failure | Composite Metrics (METRIC-01..04) | METRIC-04 sensitivity test; missing-input null test |
| 4. Composite agrees with itself, not with field | Composite Metrics (METRIC-04) + Temporal (TEMPO-04) | Cross-metric correlation < 0.85; ground-truth log integration |
| 5. Sentinel-2 baseline 04.00 offset | Temporal Pipeline (TEMPO-01) | Pinned harmonized collection; fixture spans Jan-2022 |
| 6. NDVI saturation in tree blocks | Composite Metrics (METRIC-01) + Temporal | Per-crop index in `rules/<crop>.yaml`; EVI computed for tree blocks |
| 7. Tamil glyph rendering | UI Unification (UI-03, UI-05) | Playwright Tamil-render golden test in CI |
| 8. Translation drift | UI Unification (UI-03) | Glossary committed; Tamil-first rule narratives |
| 9. Rule YAML drift | Cross-cutting (TEST-01) inside Composite Metrics | Schema in CI; per-rule fixtures; unit-tagged thresholds |
| 10. Static-site mobile failure | UI Unification (UI-04) + cross-cutting (PERF-01, PERF-02) | Lighthouse-CI on deploy preview; perf budget |
| 11. API schema drift | Temporal Pipeline (TEMPO-01) + cross-cutting | Typed schemas at boundaries; provenance flag in every output JSON |
| 12. Reproducibility erosion | Cross-cutting (TEST-01) | Lockfile committed; CI installs from lock; container image |

## Sources

Cloud masking and Sentinel-2 quality:
- [Comparison of cloud detection algorithms for Sentinel-2 imagery — ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2666017220300092)
- [Comparison of Masking Algorithms for Sentinel-2 Imagery — MDPI Remote Sensing](https://www.mdpi.com/2072-4292/13/1/137)
- [Sentinel-2 Cloud Masking with s2cloudless — Google Earth Engine docs](https://developers.google.com/earth-engine/tutorials/community/sentinel-2-s2cloudless)
- [Projecting Cloud Shadows from Clouds — Matic Lubej / Sentinel Hub](https://medium.com/sentinel-hub/projecting-cloud-shadows-from-clouds-c2fd2263139d)
- [Cloud Masking for Sentinel-2 images — FU-Berlin reseda blog](https://blogs.fu-berlin.de/reseda/quality-band/)
- [Dealing with Clouds in Sentinel-2 Data — Off-Nadir Delta blog](https://offnadir-delta.com/blog/sentinel-2-cloud-masking-techniques)
- [A globally applicable deep learning model for Sentinel-2 cloud and shadow detection — ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2666017225000847)

NDVI time-series smoothing:
- [Reconstructing high-quality NDVI time-series with the Savitzky–Golay filter — Chen et al., Remote Sensing of Environment](https://www.sciencedirect.com/science/article/abs/pii/S003442570400080X)
- [A method for reconstructing NDVI time-series based on envelope detection and S–G filter — Taylor & Francis](https://www.tandfonline.com/doi/full/10.1080/17538947.2022.2044397)
- [Improving NDVI time-series with spatiotemporal S–G filter — ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0034425718303985)
- [A practical approach to reconstruct high-quality Landsat NDVI time-series by gap filling and S–G — ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0924271621002215)

Sentinel-2 baseline 04.00 / Collection 1:
- [Sentinel-2 Scaling & Harmonization — ClearSKY Knowledge](https://clearsky.vision/knowledge/sentinel2-scaling-harmonization)
- [S2 Processing — SentiWiki / Copernicus](https://sentiwiki.copernicus.eu/web/s2-processing)
- [Changes in band data after 25 Jan 2022 / Baseline 04.00 — STEP Forum](https://forum.step.esa.int/t/changes-in-band-data-after-25-jan-2022-baseline-04-00-harmonizevalues-sentinel-2-l2a-snappy/36270)
- [Sentinel-2 processing baseline changes and harmonizeValues — Sentinel Hub Forum](https://forum.sentinel-hub.com/t/sentinel-2-processing-baseline-changes-and-harmonizevalues/4635)
- [Processing Baseline 05 deployment — Sentinel Online](https://sentinels.copernicus.eu/web/sentinel/-/sentinel-2-processing-baseline-05-deployment-on-06-december-1)
- [Sentinel-2 Indices: Big Cheat Sheet — ClearSKY Knowledge](https://clearsky.vision/knowledge/sentinel2-indices-cheatsheet)
- [Sentinel-2 Datasets in Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/sentinel-2)

Composite indices methodology:
- [On the Methodological Framework of Composite Indices — Greco et al., Social Indicators Research](https://link.springer.com/article/10.1007/s11205-017-1832-9)
- [OECD Handbook on Constructing Composite Indicators (PDF)](https://www.oecd.org/content/dam/oecd/en/publications/reports/2008/08/handbook-on-constructing-composite-indicators-methodology-and-user-guide_g1gh9301/9789264043466-en.pdf)
- [Developing Composite Indicators for Agricultural Sustainability — MDPI Resources](https://www.mdpi.com/2079-9276/6/4/66)
- [Robustness and sensitivity of weighting and aggregation — Ecological Indicators](https://www.sciencedirect.com/science/article/abs/pii/S1470160X13000034)
- [COINr: Composite Indicator Development in R — Weighting chapter](https://bluefoxr.github.io/COINrDoc/weighting-1.html)

External data sources:
- [SoilGrids FAQs — ISRIC Documentation](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs.html)
- [SoilGrids 2.0 REST entry page — rest.isric.org](https://rest.isric.org/)
- [SoilGrids version 2017 services communication — ISRIC](https://isric.org/news/soilgrids-version-2017-services-communication)

Static-site / Leaflet performance:
- [GeoJSON memory leak when updating data — Leaflet.VectorGrid #193](https://github.com/Leaflet/Leaflet.VectorGrid/issues/193)
- [GeoJSON with lines is very slow — Leaflet #7309](https://github.com/Leaflet/Leaflet/issues/7309)
- [Crash when panning/zooming many markers — Mozilla Bugzilla 784580](https://bugzilla.mozilla.org/show_bug.cgi?id=784580)
- [Leaflet GeoJson Performance — leaflet-js Google Group](https://groups.google.com/g/leaflet-js/c/QTrWPWU_S1c)

Tamil/Noto rendering:
- [Noto fonts missing OpenType dlng/slng metadata — google/fonts #7805](https://github.com/google/fonts/issues/7805)
- [Tamil character using @font-face Noto Sans Tamil not rendering properly — danfickle/openhtmltopdf #958](https://github.com/danfickle/openhtmltopdf/issues/958)
- [Tofu: Why Characters Show as Empty Rectangles — SymbolFYI](https://symbolfyi.com/guides/tofu-missing-glyphs/)

Internal:
- `.planning/codebase/CONCERNS.md` (silent fallback, hardcoded coords, no SRI, no tests, 26 MB inline dashboard, deprecated SDK, scene-level cloud filter)
- `.planning/PROJECT.md` (axes, METRIC-04 unit-test deliverable)
- `.planning/INTENT.md` (research focus on temporal NDVI / cloud masking / composite indices)

---
*Pitfalls research for: Sentinel-2 time-series + composite agronomic metrics + bilingual rural static dashboard*
*Researched: 2026-05-10*
