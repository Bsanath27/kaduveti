# Feature Research

**Domain:** Geospatial agronomy decision-support dashboard (single-farm, bilingual, static-HTML, rural 4G)
**Researched:** 2026-05-10
**Confidence:** MEDIUM-HIGH overall (formulas: HIGH on VHI/VCI/TCI and FAO-56 ET; MEDIUM on accumulated-NDVI yield models; UX patterns: MEDIUM, drawn from published case studies of Indian rural ag apps)

## Scope of this research

This file investigates how comparable agronomy / precision-ag / farm-management dashboards expose:

- (a) temporal vegetation indices and trend visualization
- (b) explainable composite scoring (PHI / Water Status / Yield Outlook)
- (c) drill-down UX from a score back to the inputs that drove it
- (d) rural / low-bandwidth / bilingual UX
- (e) anomaly / alerting tied to human-readable rules

Findings are mapped onto the locked Kaduveti milestone axes (TEMPO-, UI-, METRIC-) so the downstream `/gsd-plan-phase` can use this as a feature decomposition input.

---

## Feature Landscape

### Table Stakes (Owner + agronomists won't trust the metric without these)

| Feature | Why Expected | Complexity | Notes / Maps to |
|---------|--------------|------------|-----------------|
| **Per-block NDVI/NDWI time-series chart** with a multi-month X-axis and a smoothed line | Industry baseline since SatVeg/Climate Engine/Farmonaut/EOS Crop Monitoring all expose this; agronomists read it before anything else | LOW | TEMPO-02; backed by `data/processed/monthly/*.json` cache already on disk |
| **Cloud-mask-aware quality flag on each datapoint** (cloud %, SCL pass/fail) | Agronomists are trained to disbelieve a single high-cloud date; missing this destroys trust | MEDIUM | TEMPO-01; SCL band + s2cloudless probability is the published standard |
| **Phenology-aware comparison** ("this date vs. same week last year" / vs. multi-year baseline) | Year-to-year planting-date shifts mean raw NDVI trends mislead; baseline-relative is what FAO/NOAA VHI does (VCI = NDVI anomaly vs. 25-yr climatology) | MEDIUM | TEMPO-03, METRIC-01 |
| **Plain-language interpretation of every chart** ("NDVI trending down ~12% vs. last 3 years; below median") | Without this the chart is decorative; farmer-facing dashboards (Uzhavan, FarmRise, Agrio) all ship plain-text annotations | LOW | UI-03 + i18n already in place |
| **Drill-down: tap a score → see the inputs that produced it** | Black-box scoring is the #1 reason farmer-decision-support tools fail to get adopted (XAI agriculture literature is unanimous) | MEDIUM | METRIC-05 |
| **Rule provenance on every alert** ("Heat stress flagged because forecast Tmax ≥ 38 °C for 3 consecutive days — `rules/heat_stress.yaml`") | Agronomist must be able to argue with the rule; opaque alerts get ignored | LOW | RULES-01 already does this in `narrative_en/ta` — surface it in UI |
| **Tamil + English at parity, runtime toggle, persistent across pages** | Single primary user is Tamil-first; partial bilingual (Uzhavan's known weakness) erodes trust | LOW | UI-03 — parity already validated by `validate_i18n.py` |
| **Mobile-first responsive layout, readable in sunlight** | The owner reads in the field on a phone; design literature for rural India is unanimous on heavy fonts, solid icons, off-white backgrounds (not pure white) | MEDIUM | UI-04 |
| **Map + chart cross-highlight** (hover a block on the map → its trace highlights in the chart, and vice versa) | Standard precision-ag UX (FarmQA, Agworld, Climate FieldView); without it the farm-level chart and per-block map feel disconnected | MEDIUM | UI-01 |
| **Printable / share-ready static artifact** (the existing health-card PDF in Tamil + English) | Owner shares with neighbours and visiting agronomists who don't have the link; existing `health_card.html` already covers this | LOW | REPORT-01 — keep, surface a "Print" button in unified UI |
| **Offline-tolerant first paint** (dashboard must render usably even if a fetch failed) | Existing pipeline already degrades gracefully; UI must not regress (don't show "no data" — show "last known: 2 weeks ago") | MEDIUM | PERF-01/02; documented anti-pattern in ARCHITECTURE.md |
| **Date stamp + data freshness on every panel** | If the owner is looking at 3-week-old NDVI without knowing it, every downstream decision is wrong | LOW | New requirement to surface in UI-01 |

### Differentiators (What makes this dashboard genuinely useful vs. yet-another precision-ag tool)

| Feature | Value Proposition | Complexity | Notes / Maps to |
|---------|-------------------|------------|-----------------|
| **Three explainable composite scores per block (PHI, Water Status, Yield Outlook), each with formula visible on hover/click** | Most commercial tools either show raw indices (too technical for owner) or a single opaque "health score" (no agronomic credibility); the trio split matches how agronomists actually think | HIGH | METRIC-01/02/03 — see "Composite Metric Formulas" below |
| **"Why this score?" panel per block** that lists each input, its current value, the threshold the rule is comparing against, and which rule(s) fired | Direct answer to the XAI-in-agriculture literature; nobody in the rural-friendly free-tier space ships this concretely | MEDIUM | METRIC-05; format = small table with columns `Input | Value | Threshold | Verdict` |
| **Composite-score formulas pinned to a published reference** (Kogan VHI for the temperature/vegetation combo; FAO-56 for ET; thresholded NDVI integral for yield outlook) | Lets a visiting agronomist verify the scoring is principled, not invented; pre-empts "where did this number come from?" objection | LOW (citation work) | METRIC-04 — unit tests + provenance comment on every formula |
| **Trajectory anomaly view** — current-season NDVI overlaid on the multi-year envelope (median + 25–75th percentile band) so divergence is visible | This is what NOAA/FAO ASIS does for global drought monitoring; visually unmissable, no statistics knowledge needed to read | MEDIUM | TEMPO-03 |
| **Neighbor-benchmark delta over time** — your farm's NDVI minus the 2 km annulus median across the season | Existing `12_neighbor_benchmark.py` is point-in-time; turning it into a delta-trace is the single most credible "is my farm above or below average?" view | MEDIUM | TEMPO-04 (replaces BENCH-01) |
| **Action-card view** — alerts and recommendations rendered as scrollable cards with severity tags (info / advice / warn / alert) and the bilingual narrative already in `actions.json` | The rules engine already produces this; surfacing it as the dashboard's landing/today page (rather than burying it behind charts) puts decision-support first | LOW | RULES-01 already produces `data/processed/actions.json` |
| **Self-hosted Tamil + Latin fonts** (Noto Sans Tamil + IBM Plex) so the dashboard is readable on first paint over rural 4G | CDN fonts add 200–400 ms of jank on rural connections; Indic-script fallbacks are particularly ugly | LOW | UI-05 |
| **"What changed since last week?"** banner on dashboard load — diffing the current `actions.json` against the previous one | Agworld/FarmQA-style "what needs my attention" — high-value, low-cost since the rules engine already runs deterministically | MEDIUM | New, folds into UI-01 |
| **Block-level note pinning** (text only, written by the owner / agronomist, persisted as a flat JSON in `data/processed/notes.json`) | Closes the loop between "satellite said X" and "what I actually did about it"; persists ground truth without a backend | MEDIUM | New, defer to v1.x — useful but not blocking |
| **Confidence band on Yield Outlook** (e.g. "above average, 70–85% of last season's yield") rather than a point estimate | The composite is index-based, not ML; presenting a band honestly matches the precision and avoids over-claiming | MEDIUM | METRIC-03 |
| **Rule-dictionary page** — a static page that lists every rule YAML with its bilingual narrative, threshold values, and a small example | Lets an agronomist read the entire decision logic in one screen; powerful trust-building artifact, costs almost nothing because YAMLs are already declarative | LOW | New, folds into UI-01 |

### Anti-Features (Commonly built, deliberately don't build for this project)

| Feature | Why Requested / Why It Looks Good | Why Problematic Here | Alternative |
|---------|------------------------------------|---------------------|-------------|
| **Black-box ML "field health score"** (a single neural-net regression onto a 0–100 number) | Looks impressive in demos; vendors love it | Owner can't argue with it, agronomist can't audit it, no multi-season ground truth to train on, contradicts the "every metric traces back to a rule" core value | Index-based composites with declarative weights and unit tests (METRIC-04) |
| **Real-time / push-notification alerting** | "Modern apps get notifications" instinct | Sentinel-2 has 5-day revisit at best; cloud-cover means most days have no fresh data; rural 4G makes push unreliable; alert fatigue is well-documented in farm-app literature | Daily / weekly digest in the static dashboard + dated PDF health card |
| **In-app irrigation scheduling automation** (writing setpoints to controllers) | Looks like the natural next step from "water status" | Out of scope (no IoT layer, no actuators, single static deploy); creates safety/liability surface | Recommendation text in `actions.json` only — owner stays in the loop |
| **AI chatbot / generative narrative for every block** | Competitors are bolting LLMs onto everything in 2026 | Hallucination risk, requires online inference, defeats explainability, language-quality for Tamil is variable | Optional Gemini narrative (already gated by `--no-llm` in `14_generate_health_pdf.py`); rule narratives remain authoritative |
| **Heatmap-of-everything dashboards** (10+ vegetation indices side-by-side) | Looks "comprehensive" | Cognitive load is fatal for non-technical users; ag literature is clear that 2–3 indices interpreted well beats 10 indices shown raw | Two indices (NDVI + NDWI) in raw view; everything else is in the three composites |
| **Multi-tenant / multi-farm switcher UI** | "Future-proofing" | Already declared out-of-scope in PROJECT.md; abstraction inflates schema, dilutes copy | Hard-coded farm in config, single-farm scope |
| **Custom rule-builder UI in the dashboard** | "Let agronomist add new rules" | YAML rules are already auditable in git; a UI rule-builder bypasses code review and version history | Rule changes go through git PR on `rules/*.yaml`; dashboard exposes a read-only rule dictionary instead |
| **User-level permissions / accounts** | "Different views for owner vs. agronomist" | Single static URL; both audiences see the same dashboard with a language toggle | Bilingual toggle is sufficient; technical detail is progressive-disclosure (collapsed by default) |
| **Pixel-level time-series for every block** (one trace per pixel) | Visually dense, looks like a power tool | Mobile-unreadable, drowns out signal; per-block aggregate is the right granularity for a 26-acre farm | Per-block aggregated traces with optional pixel heatmap on a separate detail view |
| **Real-time satellite latency claims** (i.e. "today's NDVI") | Marketing pressure | Sentinel-2 latency is 12–48 h L2A + cloud cover; lying about it destroys credibility | Always show "Sentinel-2 capture date" and "data age" labels |
| **Currency / market-price integration** | "Yield outlook is more useful with price" | Adds external API dep, distracts from agronomy core, prices are non-trivial in Tamil Nadu mandi context | Defer to v2+; index-only Yield Outlook is enough for this milestone |

---

## Composite Metric Formulas (with citations)

These are **the formulas this milestone should ship**, each with a published reference so the unit tests in METRIC-04 cite a source rather than an invented constant.

### METRIC-01 — Plant Health Index (PHI)

**Recommended formulation:** Kogan-style weighted composite, adapted.

```
VCI_block = 100 × (NDVI_now − NDVI_min_baseline) / (NDVI_max_baseline − NDVI_min_baseline)
TCI_block = 100 × (T_max_baseline − T_now) / (T_max_baseline − T_min_baseline)
PHI_block = α × VCI_block + (1 − α) × TCI_block          # default α = 0.5
            − penalty × anomaly_count_last_30d
```

- **Source:** Kogan F. N. (1995, 1997, 2001) Vegetation Health Index family, formalised by NOAA STAR and FAO ASIS. Default α = 0.5 is the FAO/NOAA convention; values below 40 = drought, with classes 0–5 exceptional, 6–15 extreme, 16–25 severe, 26–35 moderate, 35–40 abnormally dry. ([NOAA STAR](https://www.star.nesdis.noaa.gov/smcd/emb/vci/VH/VH-Syst_10ap30.php), [Integrated Drought Management Programme — VHI](https://www.droughtmanagement.info/vegetation-health-index-vhi/), [FAO ASIS dataset](https://data.apps.fao.org/catalog/dataset/d2a848f2-8ce2-47d7-9e99-b6f175464255))
- **Confidence:** HIGH (formula is from peer-reviewed/official agency literature).
- **Baselines:** `NDVI_min/max` and `T_min/max` from the per-block multi-year monthly cache in `data/processed/monthly/*.json` (TEMPO-01). Use the same calendar week across years to be phenology-fair.
- **Anomaly penalty:** drives the bridge to `rules/anomaly.yaml`. Suggest 5 points per anomaly fired in the last 30 days, capped at 25.
- **Drill-down inputs to surface in UI:** current NDVI, baseline NDVI range, current Tmax, baseline Tmax range, count and titles of anomaly rules fired.

### METRIC-02 — Water Status

**Recommended formulation:** Two-component score combining a vegetation-water signal with an FAO-56 soil-water-balance estimate.

```
NDWI_score      = clip((NDWI_now − NDWI_low_threshold) /
                       (NDWI_high_threshold − NDWI_low_threshold), 0, 1) × 100

SoilWater_score = 100 × (RAW_now / TAW)                  # FAO-56
   where:
     TAW   = 1000 × (θ_FC − θ_WP) × Z_root              # Total Available Water (mm)
     RAW   = p × TAW                                    # Readily Available Water
     p     = soil-and-crop-specific depletion fraction (FAO-56 Table 22)
     θ_FC, θ_WP from ISRIC SoilGrids; Z_root from crop type

Rainfall_balance = Σ rainfall_7d − Σ ET0_7d × Kc        # mm, FAO-56 single-Kc
WaterStatus = 0.4 × NDWI_score + 0.4 × SoilWater_score + 20 × clip(Rainfall_balance / Rainfall_normal, −1, 1)
```

- **Source:** FAO Irrigation and Drainage Paper 56 — *Crop Evapotranspiration: Guidelines for Computing Crop Water Requirements*. The `Ks × Kcb` framework, the `RAW = p × TAW` definition, and `ET0` reference equation are all from FAO-56 and are the global standard. ([FAO-56 paper](https://www.fao.org/4/x0490e/x0490e00.htm), [FAO-56 Chapter 8](https://www.fao.org/4/x0490e/x0490e0e.htm), [FAO-56 Dual Kc method](https://water.nv.gov/mapping/et/Docs/Annex_1.pdf))
- **NDWI thresholds:** NDWI for vegetation water stress (Gao 1996, NIR–SWIR formulation) — choose `NDWI_low ≈ −0.1`, `NDWI_high ≈ 0.4` per [EOS NDWI/NDMI guidance](https://eos.com/make-an-analysis/ndwi/) and [Farmonaut NDWI/NDMI/ET reference](https://farmonaut.com/remote-sensing/mastering-crop-hydration-farmonauts-guide-to-ndwi-ndmi-and-evapotranspiration). Note: confirm at unit-test time which NDWI variant the existing `04_pixel_analysis.py` computes (Green–NIR vs. NIR–SWIR) — these threshold ranges differ.
- **Confidence:** HIGH on FAO-56 components; MEDIUM on the specific weighting (0.4/0.4/0.2) — this is the project's call; document it as a calibration choice in `METRIC-04` and a unit test should fix it.
- **Drill-down inputs to surface:** NDWI value, soil θ_FC and θ_WP from ISRIC, root depth assumption, 7-day rainfall total from `data/climate/forecast_14d.json`, computed ET0, depletion fraction `p` used.

### METRIC-03 — Yield Outlook

**Recommended formulation:** Threshold-integrated NDVI vs. neighbour benchmark, returned as a band rather than a point.

```
iNDVI_farm     = ∫_{t=SOS}^{t=now} max(NDVI(t) − τ, 0) dt        # τ = 0.45–0.58
iNDVI_neighbor = same integral, computed over 2 km annulus
YieldRatio     = iNDVI_farm / iNDVI_neighbor                      # vs. neighbours
YieldYoY       = iNDVI_farm_thisYear / iNDVI_farm_lastYear        # vs. self
YieldOutlook_low  = min(YieldRatio, YieldYoY) × normalisation
YieldOutlook_high = max(YieldRatio, YieldYoY) × normalisation
```

- **Source:** Threshold-integrated NDVI (also called accumulated NDVI / cumulative NDVI, AGNDVI, iNDVI) is the classical seasonal-yield proxy; thresholds in the 0.45–0.75 range produce R² ≥ 0.90 in published corn studies, with τ = 0.58 reported as optimal. ([NASA NTRS – MODIS NDVI USA crop yield estimation](https://ntrs.nasa.gov/api/citations/20210023414/downloads/Anyamba_et_al_2021_remotesensing-13-04227.pdf), [Multi-temporal NDVI rice yield](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0070816), [ScienceDirect — VGM yield modelling](https://www.sciencedirect.com/science/article/pii/S1470160X20310633), [Frontiers — wheat in-season yield](https://www.frontiersin.org/articles/10.3389/fpls.2023.1063983/full))
- **Confidence:** MEDIUM (formula family is well-established; the exact τ for tropical paddy / mixed Tamil Nadu crops is region-specific — pick τ = 0.5 as a defensible default and document, then refine once a season of ground truth exists).
- **SOS (Start-Of-Season):** detect by phenology-threshold method (NDVI rising past a fixed value, e.g. 0.3) per [MDPI threshold-method phenology paper](https://www.mdpi.com/2072-4292/5/7/3190).
- **Output framing:** **a band, not a point** — match `Yield Outlook: above average, 70–85 % of last season` style. This is the honest representation of an index-based estimator without ML.
- **Drill-down inputs to surface:** SOS date detected, integration window, τ value used, current cumulative iNDVI, neighbour annulus iNDVI, last-year iNDVI for the same calendar window.

### METRIC-04 — Unit-test deliverables (re-stated from PROJECT.md)

Each formula above ships with at least one pytest case asserting `given inputs X → score Y` with the source citation in the test docstring. This is what makes "formulas don't drift silently" enforceable in CI (TEST-01).

### METRIC-05 — Drill-down UX, concrete pattern

The drill-down view should be a **table, not prose**. Pattern (used by FarmQA and most precision-ag tools that explain scores):

```
Score: Plant Health Index = 62 / 100  (block 3)
─────────────────────────────────────────────────────────
Input              Value      Baseline       Verdict
─────────────────────────────────────────────────────────
NDVI (now)         0.61       0.55–0.78      LOW
T_max (forecast)   34.2 °C    31–36 °C       WITHIN
Anomalies (30d)    2          0              ELEVATED
─────────────────────────────────────────────────────────
Rules fired (link to rule YAML):
- anomaly.yaml:R-04  "NDVI dropped > 0.1 in 14 days"
- heat_stress.yaml:R-02  "Tmax ≥ 38 °C forecast 3+ days"
─────────────────────────────────────────────────────────
Formula:
PHI = 0.5 × VCI + 0.5 × TCI − 5 × anomaly_count
    = 0.5 × 67  + 0.5 × 60  − 5 × 2  = 53.5 → 62 (clamped + rounded)
```

This pattern satisfies (b), (c), and (e) of the research scope simultaneously and is what XAI-in-agriculture literature ([Tandfonline — XAI crop recommendation](https://www.tandfonline.com/doi/full/10.1080/0952813X.2025.2595024), [ResearchGate — XAI for transparent decision-making in precision agriculture](https://www.researchgate.net/publication/393983577_Explainable_Ai_Xai_For_Transparent_Decision-Making_In_Precision_Agriculture_Platforms)) explicitly recommends.

---

## Tamil / Indian-Rural-Context Features

Called out separately because the milestone has a Tamil-first non-technical primary user, deployed over rural 4G:

| Feature | Notes / Maps to |
|---------|-----------------|
| **Self-hosted Noto Sans Tamil + IBM Plex** with `font-display: swap` and a Tamil-first stylesheet | UI-05; Tamil glyphs on system fallback fonts on rural Android phones are visually rough; self-hosted ≤ 80 KB woff2 each |
| **All numeric values formatted with Indian digit grouping** (lakh / crore not used here, but `1,23,456` style for areas) where culturally expected — *only* if it doesn't break agronomist English copy | Defer; verify with user |
| **Thumbnail sizes ≤ 30 KB**, vector tiles or simplified GeoJSON for Leaflet | PERF-01; current raw GeoJSON is the known mobile bottleneck (called out in PROJECT.md) |
| **Initial JS+CSS budget ≤ 2 MB**, `defer` / lazy-load Chart.js so the map paints first | PERF-02 + UI-01 |
| **Heavy-weight typography (≥ 500), high-contrast solid icons, off-white background** — sunlight readability is the dominant constraint | UI-04; published Indian rural-ag UX literature is unanimous ([Lollypop FarmRise case study](https://lollypop.design/projects/farmrise/), [Asha rural-India case study](https://medium.com/@shraddhadhodi/ux-ui-case-study-asha-designing-for-rural-india-a-mock-project-6893aac49d3f), [Qaltivate ag interface design](https://qaltivate.com/blog/agriculture-app-interface-design/)) |
| **Show "data age" prominently** ("Sentinel-2 capture: 8 days ago") rather than implying real-time | Existing pipeline knows this; just a UI surfacing |
| **Audio / TTS for the action cards** (read the Tamil narrative aloud) | Differentiator; defer to v1.x — 1M+ Uzhavan farmers use audio per [Inderscience Uzhavan study](https://www.inderscience.com/info/inarticle.php?artid=126875). Not table-stakes for this owner specifically (educated reader) |
| **Functional illustrations** (e.g. paddy seedling, irrigation channel) over abstract icons in action cards | Defer; useful when literacy varies. Owner is literate, so abstract icons + Tamil text are acceptable for v1 |
| **Persistent language toggle in localStorage**, not a per-page query param | UI-03; users switching pages and losing their language is the #1 complaint in bilingual ag apps |
| **Tamil and English at strict parity for rule narratives + dashboard strings** | Already enforced by `validate_i18n.py` and the `_en/_ta` convention in `rules/*.yaml` — preserve; the Uzhavan study explicitly flags partial bilingualism as a major weakness |

---

## Anomaly / Alerting Patterns Tied to Human-Readable Rules

The existing `13_run_rules_engine.py` + 8 rule YAMLs is already the right architecture (declarative, bilingual, file-based). What this milestone needs to add:

| Pattern | Maps to |
|---------|---------|
| **Anomaly defined as deviation from the per-block multi-year baseline at the same phenological week** (NDVI z-score, threshold ≈ −1.5σ) | TEMPO-03; matches the "NDVI anomaly" view used by NOAA Crop Explorer and FAO ASIS |
| **Anomaly count over a rolling 30-day window** feeds the PHI penalty (METRIC-01) | TEMPO-03 → METRIC-01 link |
| **Each fired alert renders bilingual: title + 1-sentence narrative + plain-language threshold** ("Tmax ≥ 38 °C predicted for 3+ days, irrigate at dawn") | RULES-01 already produces this — surface the `evidence` field on hover/click |
| **Alert severity badges** (info / advice / warn / alert) sorted by priority on a "Today" landing page | Already in YAML schema; UI work only |
| **Alerts cite the YAML rule path + rule ID** (e.g. `rules/heat_stress.yaml#R-02`) so an agronomist can open and read the rule | New, low-cost; the YAMLs are the source of truth and should be linkable |
| **No push notifications, no email** — the dashboard is the alert surface; the PDF health card is the offline summary | Anti-feature row above |

---

## Feature Dependencies

```
TEMPO-01 (multi-date Sentinel-2 + cloud mask)
   └──required by──> TEMPO-02 (per-block trajectories)
                       └──required by──> TEMPO-03 (anomaly detection)
                                            └──required by──> METRIC-01 (PHI anomaly penalty)
                       └──required by──> TEMPO-04 (neighbour delta over time)
                                            └──required by──> METRIC-03 (Yield Outlook ratio)

METRIC-01 / METRIC-02 / METRIC-03 ──require──> METRIC-05 (drill-down UX)
                                  ──require──> METRIC-04 (unit tests)

UI-01 (unified shell)
   └──required by──> UI-02 (design system file)
                       └──required by──> UI-03 (i18n toggle)
                                            └──required by──> UI-04 (mobile responsive)
                                                                └──required by──> UI-05 (self-host fonts)

PERF-01 (vector tiles) ──enhances──> UI-04 (mobile)
PERF-02 (lazy Chart.js) ──enhances──> UI-04 (mobile)

TEMPO-05 (frozen fixture month) ──required by──> TEST-01 (CI smoke check)
                                ──required by──> METRIC-04 (deterministic unit tests)
```

### Dependency Notes

- **Composites depend on the temporal pipeline** (METRIC-01/02/03 all read multi-date data). TEMPO-01..03 must precede the metric phase, or the metrics will be hard-coded to point-in-time NDVI and lose their value.
- **Drill-down depends on metrics being decomposable** (METRIC-05 requires that each composite expose its inputs and the rules it triggered). This forces the metric implementations to keep input vectors, not just final scores.
- **Frozen fixture month (TEMPO-05) is the linchpin for testing** (TEST-01 + METRIC-04). Without it, unit tests on real Sentinel-2 fetches are flaky.
- **UI unification (UI-01) blocks the i18n toggle (UI-03)**: a runtime toggle across two separate HTML files is messy.
- **Performance work folds in opportunistically**, not as a separate phase — confirmed by PROJECT.md's locked decisions.

---

## MVP Definition (this milestone)

### Launch With (v1 = end of this milestone)

- [ ] Multi-date Sentinel-2 NDVI/NDWI cache with deterministic cloud masking (TEMPO-01)
- [ ] Per-block trajectories with cloud-aware interpolation (TEMPO-02)
- [ ] Anomaly detection feeding the existing rule YAMLs (TEMPO-03)
- [ ] Neighbour-benchmark delta over time (TEMPO-04, replacing point-in-time BENCH-01)
- [ ] Frozen Sentinel-2 fixture month for regression tests (TEMPO-05)
- [ ] Unified single-shell dashboard with route-level navigation (UI-01)
- [ ] Real design-system file shared with health-card template (UI-02)
- [ ] Runtime Tamil/English toggle persisting across navigation (UI-03)
- [ ] Mobile-responsive layout sunlight-readable on 4G (UI-04)
- [ ] Self-hosted Noto Sans Tamil + IBM Plex (UI-05)
- [ ] Plant Health Index per block, Kogan-style, with PHI penalty for anomalies (METRIC-01)
- [ ] Water Status per block, FAO-56-based composite (METRIC-02)
- [ ] Yield Outlook per block, threshold-integrated NDVI vs. neighbour, returned as a band (METRIC-03)
- [ ] Unit tests asserting "given inputs X → score Y" for each composite (METRIC-04)
- [ ] Drill-down UX showing inputs + rules-fired per score (METRIC-05)
- [ ] CI smoke check via Playwright headless render (TEST-01)

### Add After Validation (v1.x)

- [ ] **Per-block notes pinning** (owner / agronomist comments persisted to a flat JSON) — closes the loop on satellite-said vs. action-taken.
- [ ] **Audio / TTS playback for Tamil action cards** — useful when extension officers come and read for less-literate stakeholders.
- [ ] **"What changed since last week?" diff banner** between consecutive `actions.json` runs.
- [ ] **Rule-dictionary page** — a static read-only page listing all rules.
- [ ] **Functional illustrations** in action cards (paddy seedling, irrigation channel) for visual recognition.

### Future Consideration (v2+)

- [ ] **Multi-season ML yield model** — only after 2+ growing seasons of paired NDVI + actual-harvest data. Until then the index-based Yield Outlook is the right call.
- [ ] **In-app irrigation actuator integration** — requires an IoT layer this project explicitly doesn't have.
- [ ] **Mandi-price overlay** on Yield Outlook — requires an external API and adds non-agronomic surface.
- [ ] **Multi-farm support** — explicitly out of scope at the project level.

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Multi-date Sentinel-2 + cloud mask (TEMPO-01) | HIGH | MEDIUM | P1 |
| Per-block trajectories (TEMPO-02) | HIGH | MEDIUM | P1 |
| Anomaly detection over trajectory (TEMPO-03) | HIGH | MEDIUM | P1 |
| Plant Health Index (METRIC-01) | HIGH | MEDIUM | P1 |
| Water Status (METRIC-02) | HIGH | HIGH | P1 |
| Yield Outlook (METRIC-03) | HIGH | MEDIUM | P1 |
| Drill-down UX (METRIC-05) | HIGH | MEDIUM | P1 |
| Composite unit tests (METRIC-04) | HIGH | LOW | P1 |
| Unified dashboard shell (UI-01) | HIGH | MEDIUM | P1 |
| Design-system file (UI-02) | MEDIUM | LOW | P1 |
| i18n runtime toggle (UI-03) | HIGH | LOW | P1 |
| Mobile-responsive layout (UI-04) | HIGH | MEDIUM | P1 |
| Self-host fonts (UI-05) | MEDIUM | LOW | P1 |
| Frozen fixture month (TEMPO-05) | MEDIUM | LOW | P1 (enables tests) |
| Vector tiles / simplified GeoJSON (PERF-01) | HIGH | MEDIUM | P2 (folds opportunistically) |
| Lazy Chart.js (PERF-02) | MEDIUM | LOW | P2 |
| CI smoke check (TEST-01) | HIGH | MEDIUM | P2 |
| Neighbour delta over time (TEMPO-04) | HIGH | MEDIUM | P1 |
| Block notes pinning | MEDIUM | MEDIUM | P3 (v1.x) |
| Tamil TTS for action cards | MEDIUM | HIGH | P3 (v1.x) |
| "Since last week" diff banner | MEDIUM | LOW | P3 (v1.x) |
| Rule-dictionary page | MEDIUM | LOW | P3 (v1.x) |

**Priority key:**
- P1: Must have for milestone close — blocking the locked three-axis scope.
- P2: Should fold in opportunistically inside one of the three axes (PROJECT.md is explicit on this).
- P3: Defer to v1.x.

---

## Competitor Feature Analysis

| Feature | EOS Crop Monitoring / Climate FieldView / FarmRise | Agworld / FarmQA | Our Approach |
|---------|---------------------------------------------------|------------------|--------------|
| Time-series NDVI | Yes, multi-year, often gap-filled (Savitzky-Golay) | Yes, with field-boundary overlay | Yes — TEMPO-01..03 with SCL+s2cloudless masking |
| Composite "health score" | Yes — but black-box / proprietary | Yes — usually input-traceable | Yes — Kogan VHI-derived, formula visible, drill-down (differentiator) |
| Cloud masking exposed to user | Mostly hidden | Mostly hidden | Cloud % shown per datapoint (table-stakes for agronomist trust) |
| Bilingual including Tamil | FarmRise (Bayer): Hindi-first, Tamil partial; Uzhavan: Tamil-first but partial parity | Mostly English-only | Strict parity, runtime toggle, persisted (differentiator vs. existing Tamil ag apps) |
| Drill-down rule provenance | Rare — black-box scoring is the norm | FarmQA: yes, scout notes link to recommendations | Every score → inputs → rule YAML link (differentiator) |
| Static-HTML / offline-tolerant artifact | No (all SaaS) | No | Yes — printable health-card PDF + dashboard works from `file://` (differentiator for rural deploy) |
| Real-time push alerts | Yes — but with documented alert-fatigue | Yes | **Anti-feature** — daily/weekly digest only |
| ML yield prediction | Yes (most paid tiers) | Some | **Anti-feature** until multi-season ground truth exists; index-based band only |
| In-field mobile UX (sunlight, low bandwidth) | FarmRise: well-optimised for India | Less optimised | Self-hosted fonts, ≤ 2 MB initial payload, ≤ 3 s first tile (matches FarmRise; betters most western tools on rural 4G) |

---

## Quality-Gate Verification

- [x] Composite metric formulas cite real agronomy sources — Kogan VHI/VCI/TCI (NOAA STAR, FAO ASIS, IDMP); FAO-56 ET/`Kc`/`Ks`/RAW/TAW (FAO Irrigation and Drainage Paper 56); accumulated-NDVI yield models (NASA NTRS, PLOS ONE, ScienceDirect, Frontiers). No invented constants except weights, which are flagged as project-calibration choices fixed by unit tests.
- [x] Categories clear — Table Stakes / Differentiators / Anti-Features sections are explicit and non-overlapping.
- [x] Tamil / Indian-rural-context features called out separately — dedicated section above with citations from Lollypop FarmRise case study, Uzhavan adoption study, Asha rural-India case study, Qaltivate.
- [x] Drill-down patterns described concretely — METRIC-05 shows the actual table layout, including which columns appear and how rule-YAML linking works.

---

## Sources

**Composite-metric formulas (HIGH confidence):**
- [NOAA STAR — Global Vegetation Health Products background](https://www.star.nesdis.noaa.gov/smcd/emb/vci/VH/VH-Syst_10ap30.php) — VHI, VCI, TCI definitions and operational use
- [Integrated Drought Management Programme — Vegetation Health Index](https://www.droughtmanagement.info/vegetation-health-index-vhi/) — VHI formula and severity classes
- [Integrated Drought Management Programme — Vegetation Condition Index](https://www.droughtmanagement.info/vegetation-condition-index-vci/) — VCI definition and baseline period
- [FAO ASIS Vegetation Health Index dataset](https://data.apps.fao.org/catalog/dataset/d2a848f2-8ce2-47d7-9e99-b6f175464255) — official FAO operational VHI
- [Scientific Data — Improved global VHI dataset](https://www.nature.com/articles/s41597-023-02255-3) — modern VHI evaluation
- [MDPI — Optimizing VHI for Agricultural Drought Monitoring](https://www.mdpi.com/2072-4292/16/23/4507) — alpha-weight calibration
- [FAO Irrigation and Drainage Paper 56](https://www.fao.org/4/x0490e/x0490e00.htm) — global standard for ET0, Kc, Ks, RAW, TAW
- [FAO-56 Chapter 8 — ETc under soil water stress](https://www.fao.org/4/x0490e/x0490e0e.htm)
- [FAO-56 Dual Crop Coefficient annex](https://water.nv.gov/mapping/et/Docs/Annex_1.pdf)
- [FAO Irrigation Manual Module 4 — Crop Water Requirements & Scheduling](https://openknowledge.fao.org/server/api/core/bitstreams/e7d053e8-9c16-4ceb-80d5-990865b794c6/content)

**Yield-Outlook formula family (MEDIUM-HIGH confidence):**
- [NASA NTRS — USA Crop Yield Estimation with MODIS NDVI (Anyamba et al., 2021)](https://ntrs.nasa.gov/api/citations/20210023414/downloads/Anyamba_et_al_2021_remotesensing-13-04227.pdf) — accumulated NDVI threshold τ optimisation
- [PLOS One — Multi-temporal NDVI for rice yield](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0070816)
- [ScienceDirect — Dynamic crop growth metrics for yield modeling](https://www.sciencedirect.com/science/article/pii/S1470160X20310633)
- [Frontiers — Improving in-season wheat yield prediction](https://www.frontiersin.org/articles/10.3389/fpls.2023.1063983/full)
- [PMC — Phenological information for yield](https://pmc.ncbi.nlm.nih.gov/articles/PMC7922106/)
- [MDPI — Threshold method for crop phenology in China](https://www.mdpi.com/2072-4292/5/7/3190) — SOS detection

**Vegetation indices reference:**
- [Alabama Cooperative Extension — Understanding Vegetation Indices](https://www.aces.edu/blog/topics/crop-production/understanding-vegetation-indices-used-in-precision-agriculture/)
- [Auravant — NDVI/GNDVI/MSAVI2/NDRE/NDWI interpretation](https://www.auravant.com/en/articles/precision-agriculture/vegetation-indices-and-their-interpretation-ndvi-gndvi-msavi2-ndre-and-ndwi/)
- [EOS — NDWI Index, Formula, and Use in Agriculture](https://eos.com/make-an-analysis/ndwi/)
- [EOS — NDMI Index for crop moisture](https://eos.com/make-an-analysis/ndmi/)
- [Farmonaut — Mastering NDWI/NDMI/ET](https://farmonaut.com/remote-sensing/mastering-crop-hydration-farmonauts-guide-to-ndwi-ndmi-and-evapotranspiration)
- [MDPI — NDWI for pasture monitoring in Mediterranean systems](https://www.mdpi.com/2073-4441/11/1/62)
- [ScienceDirect — Systematic review of remote-sensing vegetation indices](https://www.sciencedirect.com/science/article/pii/S1569843225002079)

**Anomaly detection & cloud masking (HIGH confidence):**
- [PMC — Near real-time vegetation anomaly detection with MODIS NDVI](https://pmc.ncbi.nlm.nih.gov/articles/PMC6360378/) — z-score anomaly methodology
- [Google Earth Engine — Sentinel-2 cloud masking with s2cloudless tutorial](https://developers.google.com/earth-engine/tutorials/community/sentinel-2-s2cloudless)
- [Google Earth Medium — More accurate Sentinel-2 cloud masking](https://medium.com/google-earth/more-accurate-and-flexible-cloud-masking-for-sentinel-2-images-766897a9ba5f)
- [MDPI — Comparison of cloud-mask algorithms for Sentinel-2](https://www.mdpi.com/2072-4292/16/7/1305) — Savitzky-Golay smoothing, s2cloudless+RF best
- [Sentinel Hub — Cloud Masks documentation](https://docs.sentinel-hub.com/api/latest/user-guides/cloud-masks/)
- [Springer — Field validation of NDVI for crop phenological signatures](https://link.springer.com/article/10.1007/s11119-024-10165-6)
- [Off-Nadir Delta — Sentinel-2 cloud masking techniques](https://offnadir-delta.com/blog/sentinel-2-cloud-masking-techniques)
- [Off-Nadir Delta — Phenology tracking from satellite time series](https://offnadir-delta.com/blog/phenology-tracking-crop-growth)

**Explainable AI / drill-down UX (MEDIUM confidence):**
- [Tandfonline — Interactive crop recommendation system using XAI with visualisation dashboards](https://www.tandfonline.com/doi/full/10.1080/0952813X.2025.2595024)
- [ResearchGate — XAI for transparent decision-making in precision agriculture](https://www.researchgate.net/publication/393983577_Explainable_Ai_Xai_For_Transparent_Decision-Making_In_Precision_Agriculture_Platforms)
- [Wiley Agronomy Journal — AI in farming: building trust](https://acsess.onlinelibrary.wiley.com/doi/10.1002/agj2.21353)
- [Frontiers — XAI for precision crop yield predictions](https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2024.1451607/full)
- [Spectroscopy Online — Role of Explainable AI in Agriculture](https://www.spectroscopyonline.com/view/the-role-of-explainable-ai-in-agriculture)

**Bilingual / rural-India / mobile UX (MEDIUM confidence):**
- [Lollypop — FarmRise (Bayer) UI/UX case study](https://lollypop.design/projects/farmrise/) — sunlight-readable, low-bandwidth Indian rural ag
- [Inderscience — Uzhavan app as a conduit to reduce digital divide in Tamil Nadu](https://www.inderscience.com/info/inarticle.php?artid=126875) — Tamil-first ag extension; partial bilingualism flagged
- [ResearchGate — Mobile UI design for smallholder agriculture (scoping review)](https://www.researchgate.net/publication/359901065_MOBILE_USER_INTERFACE_DESIGN_FOR_SMALLHOLDER_AGRICULTURE_TO_BE_A_SMART_FARMER_A_SCOPING_REVIEW)
- [Medium — Asha: Designing for Rural India case study](https://medium.com/@shraddhadhodi/ux-ui-case-study-asha-designing-for-rural-india-a-mock-project-6893aac49d3f)
- [Qaltivate — Interface design in agriculture software](https://qaltivate.com/blog/agriculture-app-interface-design/) — heavy fonts, off-white backgrounds, solid icons
- [Google Play — UZHAVAR Tamil Nadu farmer app](https://play.google.com/store/apps/details?id=agri.tnagri&hl=en)

**Competitor / commercial reference (LOW-MEDIUM confidence — marketing material):**
- [Agworld — data-driven farm management](https://www.agworld.com/us/)
- [FarmQA — agronomy management software](https://farmqa.com/)
- [Climate Engine / EOS Crop Monitoring / Farmonaut precision-ag references](https://farmonaut.com/remote-sensing/ndvi-imaging-in-qgis-top-7-satellite-agriculture-trends)

---
*Feature research for: geospatial agronomy decision-support dashboard, single-farm Kaduveti milestone*
*Researched: 2026-05-10*
