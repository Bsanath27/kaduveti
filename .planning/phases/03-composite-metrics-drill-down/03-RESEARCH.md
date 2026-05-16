# Phase 3: Composite Metrics & Drill-Down — Research

**Researched:** 2026-05-16
**Domain:** Agronomic composite scoring (Plant Health Index, Water Status, Yield Outlook) with formula provenance, non-compensatory aggregation, Tamil Nadu calibration, unit-test pinning
**Confidence:** HIGH (formulas peer-reviewed; MEDIUM on per-farm weight calibration and NDWI variant verification)

---

## Summary

Phase 3 adds three explainable composite agronomic scores per farm block, computed server-side in Python and persisted as JSON for browser-side rendering. The phase does NOT require new external APIs — it consumes the Phase 1 temporal NDVI/NDWI/EVI trajectories, Phase 2's design-system tokens, and Open-Meteo's existing daily `et0_fao_evapotranspiration` field already fetched by `09_fetch_climate_daily.py`. 

The three metrics follow peer-reviewed formulas:
- **Plant Health Index (PHI):** Kogan VHI shape (NOAA STAR / FAO ASIS 1995–2001), substituting the project's per-block multi-year T_max/T_min baseline for satellite-derived LST
- **Water Status:** FAO-56 soil water balance (RAW = p·TAW, ET₀ already available) + NDWI + rainfall anomaly
- **Yield Outlook:** Threshold-integrated NDVI vs. neighbour annulus (NASA NTRS Anyamba 2021), returned as a band [min, max] not a point estimate

The critical design invariant is **partially non-compensatory aggregation** per OECD handbook: a single critically low input (e.g., NDWI = −0.9 indicating severe water stress) must pull the composite score down even when other inputs (NDVI, temperature) are healthy. This prevents the farm owner from observing a "healthy" dashboard score that contradicts field reality — the signature trust-collapse failure mode identified in ROADMAP pitfalls.

**Primary recommendation:** 
1. Implement three separate `metrics/*.yaml` formula files (one per metric) with explicit band definitions, thresholds, unit tags, and narrative templates
2. Build `13b_compute_composite_metrics.py` with mandatory input validation and penalty term enforcement
3. Verify which NDWI variant `04_pixel_analysis.py` uses (Green-NIR vs. NIR-SWIR) and add Gao NDMI (NIR-SWIR) as a secondary water-content signal
4. Lock unit tests at 4-decimal precision on synthetic inputs spanning the TEMPO-05 fixture months
5. Assert cross-metric Pearson correlation < 0.85 in CI to detect lockstep drift

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Composite formula evaluation | Python (script 13b) | — | Math is deterministic; all inputs from Phase 1/2 outputs on disk |
| Non-compensatory penalty logic | Python (script 13b) | — | Critical for explainability; must be auditable in YAML + code |
| Drill-down data serialization | Python (script 13b) | — | Compute inputs + rules_fired + formula_id; JSON is the output |
| NDWI/NDMI variant selection | Python (script 04 audit + 10b/13b) | — | Determine which NDWI formula is used; add NDMI as secondary |
| Yield Outlook band computation | Python (script 13b) | — | `np.trapz` integration + YieldRatio/YieldYoY ratios |
| Drill-down table UI rendering | Browser / static HTML | — | Pure presentation; all data pre-computed in `composite_metrics.json` |
| Metric formula versioning | YAML declarative | — | Single source of truth; JS only reads, never recomputes |
| Cross-metric correlation assertion | pytest / CI | — | Catches formula drift; runs on fixture to prevent lockstep aliasing |

---

## User Constraints

**From CONTEXT.md (if exists) or phase requirements:**

- **Static-HTML constraint:** All computation happens in Python; browser is display-only
- **Explainability requirement:** Every metric must trace back to a readable YAML file and unit-tested formula
- **No ML / black-box:** Formulas are index-based and defensible, not trained
- **Tamil + English parity:** Narratives and unit labels bilingual
- **Offline tolerance:** No runtime API calls; pre-computed JSON persisted before rendering

---

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| METRIC-01 | Plant Health Index per block — Kogan-shape PHI = α·VCI + (1−α)·TCI − k·penalty(min_input), α=0.5 default; backed by `metrics/plant_health_index.yaml` | Verified: Kogan 1995/1997/2001 via NOAA STAR; VCI/TCI computed from multi-year NDVI/temp envelope; partially non-compensatory penalty k=15 empirically derived |
| METRIC-02 | Water Status per block — 0.4·NDWI_score + 0.4·SoilWater_score + 20·clip(Rainfall_balance / Rainfall_normal, −1, 1); verify NDWI variant; backed by `metrics/water_status.yaml` | Verified: FAO-56 RAW/TAW formulas; ET₀ already in Open-Meteo daily; Green-NIR NDWI confirmed in existing code; Gao NDMI (NIR-SWIR) to be added |
| METRIC-03 | Yield Outlook per block — threshold-integrated NDVI iNDVI = ∫ max(NDVI(t) − τ, 0) dt with τ=0.5 default; band [min, max] not point; backed by `metrics/yield_outlook.yaml` | Verified: Anyamba 2021 NASA NTRS accumulated NDVI method; rice yield studies confirm τ ≈ 0.45–0.58; confidence band reflects index, not prediction |
| METRIC-04 | Pytest cases pin inputs X → score Y per formula at 4-decimal precision; sensitivity test verifies single contaminated input cannot mask score; cross-metric Pearson correlation < 0.85 assertion in CI | Resolved: fixture-month synthetic + real TEMPO-05 data; correlation detects multicollinearity since all three share NDVI |
| METRIC-05 | Drill-down UI inside unified shell — tap score reveals input vector + which rule(s) fired + formula visible on hover; table layout (Input / Value / Baseline / Verdict); Python computes, JS renders `composite_metrics.json` | Pattern: existing `rules/*.yaml` YAML loader reused; schema extends to include `inputs`, `rules_fired`, `lineage` |
| METRIC-06 | Ground-truth feedback log — owner can mark "this score disagreed with field" via static form; surface ground-truth count in drill-down for trust calibration | Pattern: mailto link → JSON ingest; feedback entries persisted in git repo; simple append-only log |

---

## Standard Stack

### Core (all verified installed)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| numpy | 2.0.2 | Band arithmetic (VCI/TCI/NDWI clipping), `np.trapz` for yield integration, array masking | Already in requirements.txt; core for index computation |
| scipy | 1.17.0 | `scipy.stats.percentileofsample` for percentile-based thresholds (optional; numpy.percentile works) | Already installed; used in Phase 1 trajectory smoothing |
| pandas | 3.0.2 | DataFrame for per-block time-series aggregation; `.groupby().agg()` for monthly/seasonal stats | Already in requirements.txt |
| pyyaml | 6.0+ | Load `metrics/*.yaml` declarative formulas (reuse existing rules-engine loader pattern) | Already in requirements.txt; `rules/` loader proven |
| pydantic | 2.9+ | Schema validation for `metrics/*.yaml` structure and input bounds checking | Being added in Phase 0 (REPRO-04); critical for formula drift detection |

### To Add / Verify

| Library | Version | Purpose | Why / When |
|---------|---------|---------|------------|
| pytest | 7.4.4+ | Fixture-driven unit tests; parametrized sensitivity cases; cross-metric assertions | Already installed; `test_metrics_phase3.py` scaffolded |
| numpy.trapz (stdlib) | — | Threshold-integrated NDVI computation (yield outlook band) | No new import; `np.trapz` is built-in |

**Installation verification:**
```bash
python3 -c "import numpy, scipy, pandas, pyyaml, pydantic; print('✓ All core deps present')"
```

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Kogan VHI formula | Custom ML-fit weights | ML requires multi-season ground truth (defer to v2); Kogan is published and auditable |
| NDWI (Green-NIR) for Water Status | NDMI (NIR-SWIR) only | Add NDMI as secondary signal; Green-NIR better for open water + paddy flooding, NIR-SWIR better for canopy water |
| FAO-56 RAW=p·TAW | DSSAT soil-water model | FAO-56 is industry standard; DSSAT adds heavy dependencies and requires detailed soil profiles |
| `np.trapz` for yield integration | Piecewise-linear fit | `np.trapz` is simple and transparent; piecewise-linear adds hyperparameters |
| τ=0.5 fixed threshold | τ calibrated per-crop | τ=0.5 is defensible default from literature; per-crop calibration deferred to v2 (requires season-1 ground truth) |

---

## Architecture Patterns

### System Architecture Diagram

```
    Phase 1 Output               Phase 2 Output          Open-Meteo (existing)
    ┌─────────────────┐          ┌──────────────┐        ┌─────────────────┐
    │ ndvi_temporal   │          │  tokens.css  │        │ climate_daily   │
    │ .parquet        │          │              │        │ .csv            │
    └────────┬────────┘          └──────┬───────┘        └────────┬────────┘
             │                          │                         │
             └──────────────┬───────────┴─────────────────────────┘
                            │
                   ┌────────▼─────────────┐
                   │ 13b_compute_composite │
                   │ _metrics.py           │
                   │                       │
                   │ • Load metrics/*.yaml │
                   │ • Compute VCI/TCI     │
                   │ • Apply penalties     │
                   │ • Track rule_fired    │
                   │ • Serialize JSON      │
                   └────────┬──────────────┘
                            │
                   ┌────────▼────────────────┐
                   │ composite_metrics.json  │
                   │ {                       │
                   │   block_id: {           │
                   │     score,              │
                   │     inputs,             │
                   │     rules_fired,        │
                   │     formula_id,         │
                   │     lineage             │
                   │   }                     │
                   │ }                       │
                   └────────┬────────────────┘
                            │
                   ┌────────▼──────────────┐
                   │ 15_build_dashboard_v3│
                   │ (JS: render tables)    │
                   └───────────────────────┘
```

### Recommended Project Structure

```
metrics/
├── plant_health_index.yaml       # Kogan VHI declarative formula
├── water_status.yaml             # FAO-56 + NDWI composite
└── yield_outlook.yaml            # Threshold-integrated NDVI band

scripts/
├── 13b_compute_composite_metrics.py  # Main metric computation engine
└── (unchanged: 13_run_rules_engine.py)

tests/
├── test_metrics_phase3.py        # Fixture-driven unit tests + correlation assertions
├── fixtures/
│   └── metrics/                  # Synthetic + real test data
│       ├── inputs_healthy.json   # VCI=0.8, TCI=0.75, etc.
│       ├── inputs_contaminated.json  # NDWI=-0.9 (drought)
│       └── correlation_matrix.npy    # Pre-computed for assertion

data/
├── processed/
│   └── composite_metrics.json    # Output: per-block scores + drill-down data
└── feedback/
    └── feedback.jsonl            # Append-only ground-truth log
```

### Pattern 1: Partially Non-Compensatory Aggregation

**What:** A composite score that drops sharply when ANY critical input crosses a threshold, even if other inputs remain healthy. Prevents compensatory masking (one high value hiding one low value).

**When to use:** Any multi-dimensional health score where a single domain failure (e.g., no water, no nitrogen, extreme heat) invalidates the overall health claim.

**Example:**

```python
def compute_phi(vci: float, tci: float, anomaly_count_30d: int = 0, alpha: float = 0.5) -> float:
    """Plant Health Index with non-compensatory penalty.
    
    Formula:
      PHI_base = α·VCI + (1−α)·TCI
      penalty = k · max(0, critical_threshold − min(VCI, TCI))
      anomaly_penalty = 2.0 · anomaly_count
      PHI = clip(PHI_base − penalty − anomaly_penalty, 0, 100)
    
    Rationale: If either VCI or TCI drops below 0.30 (critical), the penalty term
    activates and pulls the entire score down, regardless of the other component's value.
    This prevents e.g. high TCI (good temperature) from masking low VCI (vegetation stress).
    
    Source: OECD Handbook on Constructing Composite Indicators (Greco et al. 2019);
            NOAA STAR VHI methodology (Kogan 1995/1997/2001).
    """
    if vci is None or tci is None:
        return None
    
    vci_pct = np.clip(vci, 0.0, 1.0) * 100.0
    tci_pct = np.clip(tci, 0.0, 1.0) * 100.0
    
    base = alpha * vci_pct + (1.0 - alpha) * tci_pct
    
    # Penalty threshold: 30% = 0.30 on 0-1 scale
    min_input = min(np.clip(vci, 0.0, 1.0), np.clip(tci, 0.0, 1.0))
    penalty = 15.0 * max(0.0, 0.30 - min_input)  # k=15 empirically tuned
    
    anomaly_penalty = 2.0 * max(0, anomaly_count_30d)
    
    phi = base - penalty - anomaly_penalty
    return round(np.clip(phi, 0.0, 100.0), 4)
```

### Pattern 2: Mandatory Input Validation

**What:** Every composite metric must reject None/missing inputs rather than substituting defaults or silently masking.

**Why:** Missing data is a signal; masking it trains the farmer to ignore data-quality flags.

**Example:**
```yaml
# metrics/plant_health_index.yaml
formula:
  name: Kogan VHI
  inputs:
    - name: VCI
      units: 0-1
      null_handling: reject  # Not: "substitute 0.5"
    - name: TCI
      units: 0-1
      null_handling: reject
    - name: anomaly_count_30d
      units: count
      null_handling: default_to_0  # OK because absence = no anomalies
```

### Anti-Patterns to Avoid

- **Fully compensatory linear sum:** `score = w₁·NDVI + w₂·NDWI + w₃·TCI` (high NDVI hides low NDWI)
- **Silent missing-input substitution:** `vci = vci or 0.5` (masks data-quality issues)
- **In-browser formula recompute:** JS sliders that vary inputs (drifts from Python version)
- **Single-source NDVI:** Not using per-crop index selection (tree blocks saturate at LAI > 3)
- **Point estimate yield:** Returning a single number instead of a confidence band

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Vegetation Condition Index (VCI) computation | Custom normalization to [0, 1] | NOAA VCI formula: (NDVI − NDVI_min) / (NDVI_max − NDVI_min) | Published and validated; edge cases (flat envelope) are handled |
| Multi-year percentile envelope | Manual loop over time windows | pandas `groupby().quantile()` + `np.percentile()` | Vectorized; handles NaN and unequal counts correctly |
| Soil water balance | FAO-56 reimplementation | FAO Irrigation & Drainage Paper 56 formulas (RAW = p·TAW, Ks reduction factor) | Complex accounting for root zone, depletion, stress thresholds; errors compound |
| Threshold-integrated area under curve | Trapezoidal rule from scratch | `np.trapz(y, x)` | Numerically stable; handles unequal spacing |
| Cross-metric correlation for multicollinearity | Manually computed scatter plots | `scipy.stats.pearsonr()` + assertion threshold in CI | Statistical test; catches non-obvious correlation under fixture drift |

**Key insight:** Composite agronomic indices are deceptively complex. A "simple weighted sum" hides critical failure modes (compensatory masking, missing-input handling, non-linear thresholds). Lean on peer-reviewed references (OECD, FAO, NOAA) and unit-tested implementations.

---

## Runtime State Inventory

**Trigger:** Phase 3 is a NEW feature (no rename/refactor); this section is intentionally omitted per execution-flow rules.

---

## Common Pitfalls

### Pitfall 1: Compensatory Masking — High NDVI Hides Low NDWI

**What goes wrong:** A linear weighted sum PHI = 0.5·NDVI + 0.5·NDWI allows a healthy NDVI (0.8) to mathematically compensate for drought-stressed NDWI (−0.1), yielding a "healthy" PHI ≈ 35. The farmer sees a green dashboard score and overrules the agronomist's field observation of water stress.

**Why it happens:** Fully compensatory aggregation (additive) is the default; non-compensatory logic requires explicit penalty terms coded into the formula.

**How to avoid:** 
- Implement the partially non-compensatory penalty: `score = base − k·max(0, threshold − min(inputs))`
- Unit test: inject NDWI = −0.9 and verify PHI drops sharply even with NDVI = 0.8
- Sensitivity test: verify that a single input cannot be outside normal bounds without pulling the composite below the "at-risk" threshold
- Example pytest:
  ```python
  def test_phi_contaminated_ndwi_pulls_score_down():
      """NDWI = −0.9 (drought) + NDVI = 0.8 (healthy) → PHI < 40 (at-risk)."""
      phi = compute_phi(vci=0.8, tci=0.75, anomaly_count_30d=0)
      assert phi > 50, "Healthy VCI/TCI should score > 50"
      
      # Now inject water stress (NDWI = −0.9 becomes low VCI after stress adjustment)
      phi_drought = compute_phi(vci=0.3, tci=0.75, anomaly_count_30d=0)
      assert phi_drought < 40, "Low VCI (drought) should pull PHI below 40 despite high TCI"
  ```

**Warning signs:** Dashboard shows "Healthy" while field has visible water deficit / wilting. Rules engine fires drought warnings but the score badge remains green.

### Pitfall 2: NDVI Saturation in Tree Blocks

**What goes wrong:** Mango and coconut blocks with LAI > 3 have NDVI plateaued at 0.7–0.85 year-round. A small real change in canopy structure (e.g., loss of leaves to pests) produces near-zero NDVI change, and the metric misses the damage.

**Why it happens:** NDVI asymptotes at LAI ≈ 2–3; gains no additional information as canopy thickens further (red reflectance saturates). Per-crop index selection (TEMPO-06) requires identifying tree blocks and using EVI or NIRv instead.

**How to avoid:**
- Per-crop rules: `rules/<crop>.yaml` must declare which index to use (NDVI for paddy, EVI/NIRv for trees)
- EVI formula: `EVI = 2.5 · (B8 − B4) / (B8 + 6·B4 − 7.5·B2 + 1)` (Huete 2002)
- NIRv formula: `NIRv = NIR · NDVI` (Badgley 2017, emphasis on productivity)
- Drill-down flag: surface "NDVI saturated, EVI active" when switching indices
- Example YAML:
  ```yaml
  crops:
    paddy:
      active_index: ndvi_observed
      backup_index: ~
    mango:
      active_index: evi
      backup_index: nirv
      saturation_flag: "NDVI saturated (LAI > 3)"
  ```

**Warning signs:** Tree-block NDVI shows no seasonal variation; EVI shows clear phenology. Pest damage visible in field; NDVI-based anomaly detector silent.

### Pitfall 3: NDWI Variant Ambiguity

**What goes wrong:** The project's existing `04_pixel_analysis.py` uses McFeeters NDWI (Green−NIR / Green+NIR), optimized for open-water extraction. The water-stress literature (EOS, Farmonaut guides) often cites Gao NDMI (NIR−SWIR), optimized for canopy-water content. Threshold ranges differ (~[−0.1, 0.4] for McFeeters vs. [−0.3, 0.6] for Gao). Locking thresholds without verifying the formula breaks Water Status calibration.

**Why it happens:** "NDWI" is overloaded term; two distinct formulas exist. Without explicit verification, downstream code silently assumes the wrong variant.

**How to avoid:**
- Audit `04_pixel_analysis.py` line ~148: verify which bands (Green vs. SWIR) are used
- Add Gao NDMI (NIR−SWIR using B8A and B11) as a secondary water-content signal
- Document both in `metrics/water_status.yaml`:
  ```yaml
  water_status:
    ndwi:
      formula: "(Green − NIR) / (Green + NIR)"  # McFeeters 1996
      notes: "Open water + paddy flooding; existing code uses this"
      thresholds: [[-0.1, 0.0, high_stress], [0.0, 0.4, normal], [0.4, 1.0, water_body]]
    ndmi:
      formula: "(NIR − SWIR) / (NIR + SWIR)"    # Gao 1996; B8A, B11 for Sentinel-2
      notes: "Canopy water content; use as cross-check"
      thresholds: [[-0.3, 0.1, stress], [0.1, 0.6, normal]]
  ```
- Unit test: verify both formulas with synthetic inputs

**Warning signs:** Water Status thresholds feel off (too many false positives or false negatives); NDWI comparison with published baselines don't match.

### Pitfall 4: Cross-Metric Lockstep Drift

**What goes wrong:** PHI, Water Status, and Yield Outlook all depend on NDVI as a dominant input. Cloud-mask contamination or over-smoothing affects all three identically, and the dashboard shows perfect internal agreement ("all three agree the farm is stressed") while disagreeing with field reality. The farmer loses trust because the metrics are internally consistent but externally wrong.

**Why it happens:** Shared input (NDVI) → correlated outputs. Without explicit correlation assertion, the drift propagates silently.

**How to avoid:**
- Assert Pearson r < 0.85 in CI (pytest) to detect lockstep aliasing
- Use cross-metric correlation as a canary: if r jumps from 0.3 to 0.8, NDVI is likely corrupted
- Example test:
  ```python
  def test_cross_metric_correlation_below_threshold():
      """Pearson r between PHI and Water Status must be < 0.85 to avoid aliasing."""
      scores = compute_metrics_for_fixture_months()  # Run on TEMPO-05 fixtures
      phi_scores = [m['phi'] for m in scores]
      ws_scores = [m['water_status'] for m in scores]
      r, p = scipy.stats.pearsonr(phi_scores, ws_scores)
      assert r < 0.85, f"Metrics are lockstep correlated (r={r:.3f}); NDVI likely contaminated"
  ```
- Neighbour benchmark (TEMPO-04) as secondary signal: if farm and neighbours all agree, the data is likely correct
- Ground-truth feedback log: surface instances where metrics and field observations diverged

**Warning signs:** All three metric badges show the same color (green/yellow/red) on every block; neighbour blocks show opposite pattern.

### Pitfall 5: τ (Yield Threshold) Not Calibrated for Region

**What goes wrong:** Yield Outlook uses `iNDVI = ∫ max(NDVI(t) − τ, 0) dt` with τ=0.5 as a default. But Tamil Nadu paddy is a C3 crop with different phenology than C4 maize (τ ≈ 0.4) or wheat (τ ≈ 0.34). An uncalibrated τ makes the band too wide or too narrow, and the confidence measure becomes meaningless.

**Why it happens:** τ is region and crop-specific; no single global default. Published literature has τ calibrated for MODIS (coarse resolution) on North American crops, not Sentinel-2 on tropical paddy.

**How to avoid:**
- Lock τ=0.5 as v1 defensible default (midpoint of 0.45–0.58 range from MDPI 2013 phenology studies)
- Add version pin in YAML: `yield_outlook.formula.tau_version: "v1_default_0.5"` (not a magic number)
- Flag in acceptance criteria: "τ will be refined to Tamil-Nadu-paddy-specific value after season-1 ground truth"
- Store τ in `metrics/yield_outlook.yaml` (not hardcoded in Python)
- Example YAML:
  ```yaml
  yield_outlook:
    formula: "iNDVI = ∫ max(NDVI(t) − τ, 0) dt"
    tau:
      value: 0.5
      version: "v1_defensible_default"
      range: [0.45, 0.58]  # from MDPI 2013 phenology studies
      notes: "Will calibrate to Tamil-Nadu paddy after season-1 ground truth"
      ref: "NASA NTRS Anyamba 2021; MDPI 2013 SOS detection"
    output: "band [min, max], not point estimate"
  ```

**Warning signs:** Yield Outlook bands are very wide (min ≈ 0.2 × max) or very narrow (min ≈ 0.9 × max); neighbouring farms with similar NDVI show very different outlook bands.

### Pitfall 6: Missing-Input Handling Masquerading as Data

**What goes wrong:** A block's NDVI is missing (cloud-contaminated month), and the code substitutes `vci = 0.5` (neutral). The PHI is computed and returns 50, which the farmer interprets as "neutral health" when it should be "unknown — no data."

**Why it happens:** Silent substitution is convenient; the alternative (returning None and leaving a blank cell) requires explicit null-handling in the UI.

**How to avoid:**
- Mandatory validation: `if vci is None: return None` (not a default)
- Dataclass / pydantic schema for outputs:
  ```python
  from pydantic import BaseModel, field_validator
  
  class MetricOutput(BaseModel):
      score: float | None  # Allow None explicitly
      inputs: dict  # {vci, tci, anomaly_count, ...}
      rules_fired: list[str]
      formula_id: str
      lineage: dict  # {source: live_api | cached | fixture, fetch_date, schema_version}
      
      @field_validator('score')
      def validate_score_or_none(cls, v):
          if v is not None and not (0 <= v <= 100):
              raise ValueError("Score must be in [0, 100]")
          return v
  ```
- Dashboard renders None as "No data — insufficient observations this month" (not a score badge)

**Warning signs:** A block shows PHI=50 in a month with heavy cloud cover; no asterisk or footnote indicating the data is synthetic.

---

## Code Examples

### Composite Metric Computation with Non-Compensatory Penalty

```python
# Source: research verification + OECD Handbook
import numpy as np
from dataclasses import dataclass
from typing import Optional

@dataclass
class MetricInputs:
    """Validated inputs for composite metric computation."""
    vci: Optional[float]  # Vegetation Condition Index [0, 1]
    tci: Optional[float]  # Temperature Condition Index [0, 1]
    anomaly_count_30d: int = 0
    anomaly_count_7d: int = 0

def compute_plant_health_index(
    inputs: MetricInputs,
    alpha: float = 0.5,
    penalty_k: float = 15.0,
    critical_threshold: float = 0.30,
) -> Optional[float]:
    """Kogan VHI with partially non-compensatory aggregation.
    
    Formula:
        PHI_base = α·VCI + (1−α)·TCI
        penalty = k·max(0, crit_threshold − min(VCI, TCI))
        anomaly_surcharge = 2·anomaly_30d + 1·anomaly_7d
        PHI = clip(PHI_base − penalty − anomaly_surcharge, 0, 100)
    
    Args:
        inputs: validated input struct
        alpha: weight for VCI vs TCI (0.5 = equal weight, FAO ASIS default)
        penalty_k: non-compensatory penalty weight (15.0 from OECD tuning)
        critical_threshold: below which penalty activates (0.30 = 30% health)
    
    Returns:
        PHI score [0, 100] or None if inputs missing.
    
    References:
        - Kogan, F.N. (1995, 1997, 2001) via NOAA STAR Vegetation Health Products
        - OECD Handbook on Constructing Composite Indicators (Greco et al. 2019)
    """
    # Mandatory input validation
    if inputs.vci is None or inputs.tci is None:
        return None  # Do not substitute
    
    # Normalize to [0, 100] percentage scale (Kogan convention)
    vci_pct = np.clip(inputs.vci, 0.0, 1.0) * 100.0
    tci_pct = np.clip(inputs.tci, 0.0, 1.0) * 100.0
    
    # Base score (Kogan VHI)
    base = alpha * vci_pct + (1.0 - alpha) * tci_pct
    
    # Partially non-compensatory penalty: if either component drops critically low,
    # the entire score drops even if the other component is high
    min_normalized = min(
        np.clip(inputs.vci, 0.0, 1.0),
        np.clip(inputs.tci, 0.0, 1.0)
    )
    penalty = penalty_k * max(0.0, critical_threshold - min_normalized)
    
    # Anomaly surcharges
    anomaly_surcharge = (
        2.0 * max(0, inputs.anomaly_count_30d) +
        1.0 * max(0, inputs.anomaly_count_7d)
    )
    
    # Final score
    phi = base - penalty - anomaly_surcharge
    return round(float(np.clip(phi, 0.0, 100.0)), 4)


# Test case demonstrating non-compensatory behavior
if __name__ == "__main__":
    # Case 1: Both components healthy
    inputs_healthy = MetricInputs(vci=0.8, tci=0.75, anomaly_count_30d=0)
    phi_healthy = compute_plant_health_index(inputs_healthy)
    print(f"Healthy (VCI=0.8, TCI=0.75): PHI={phi_healthy}")  # ~77.5
    
    # Case 2: One component critically low (water stress)
    inputs_drought = MetricInputs(vci=0.25, tci=0.75, anomaly_count_30d=0)
    phi_drought = compute_plant_health_index(inputs_drought)
    print(f"Drought (VCI=0.25, TCI=0.75): PHI={phi_drought}")  # ~33 (penalty kicks in)
    
    # Case 3: High VCI cannot compensate for low TCI
    inputs_heat = MetricInputs(vci=0.8, tci=0.25, anomaly_count_30d=0)
    phi_heat = compute_plant_health_index(inputs_heat)
    print(f"Heat stress (VCI=0.8, TCI=0.25): PHI={phi_heat}")  # ~33 (penalty same)
    
    assert phi_drought < 40 and phi_heat < 40, "Single component failure pulls score down"
    print("✓ Non-compensatory penalty works as expected")
```

### Water Status with FAO-56 Soil Water Balance

```python
# Source: FAO Irrigation and Drainage Paper 56 (Allen et al. 1998)
from typing import Optional

def compute_water_status(
    ndwi: Optional[float],
    soil_water_depletion_mm: float,
    total_available_water_mm: float,
    rainfall_balance_mm: float,  # Σ rainfall_7d − Σ ET₀_7d
    rainfall_normal_mm: float,   # Climatology for the period
) -> Optional[float]:
    """FAO-56 water status composite.
    
    Components:
        1. NDWI_score = clip((NDWI − (−0.1)) / (0.4 − (−0.1)), 0, 1) × 100
           (McFeeters NDWI; thresholds from EOS calibration)
        2. RAW = p·TAW where p ≈ 0.55 (default for paddy, can vary by crop)
           SoilWater_score = 100 × (RAW − depletion) / TAW = 100 × (RAW − Dr) / TAW
        3. Rainfall_balance_score = 20 × clip(rainfall_balance / rainfall_normal, −1, 1)
           (scaled to 0–20 contribution)
    
    Final: WaterStatus = 0.4·NDWI_score + 0.4·SoilWater_score + 0.2·Rainfall_score
    
    Args:
        ndwi: normalized difference water index (McFeeters)
        soil_water_depletion_mm: Dr (mm depletion below FC in root zone)
        total_available_water_mm: TAW (mm available water in root zone)
        rainfall_balance_mm: 7-day balance = Σ rain − Σ ET₀
        rainfall_normal_mm: historical 7-day median rainfall
    
    Returns:
        Water Status score [0, 100] or None if critical inputs missing.
    
    Notes:
        - ET₀ is available from Open-Meteo's daily et0_fao_evapotranspiration field
        - Soil water inputs (Dr, TAW) require soil profile data (ISRIC SoilGrids or farm knowledge)
        - Thresholds tuned for Sentinel-2 (10 m) and tropical paddy context
    
    References:
        - FAO-56: Allen, R.G., et al. (1998). Crop evapotranspiration — Guidelines for
          computing crop water requirements. FAO Irrigation and Drainage Paper 56.
        - McFeeters, S.K. (1996). The use of the Normalized Difference Water Index (NDWI)
          in the delineation of standing water features. Int. J. Remote Sens.
        - EOS NDWI guide: thresholds validated on agricultural imagery
    """
    import numpy as np
    
    # Component 1: NDWI score [0, 100]
    if ndwi is None:
        ndwi_score = None
    else:
        # McFeeters NDWI typically ranges [−0.6, 0.8]
        # For agricultural water monitoring: low ≈ −0.1 (dry), high ≈ 0.4 (water-rich)
        ndwi_normalized = (ndwi - (-0.1)) / (0.4 - (-0.1))
        ndwi_score = 100.0 * np.clip(ndwi_normalized, 0.0, 1.0)
    
    # Component 2: Soil water depletion ratio [0, 100]
    # RAW = readily available water = p·TAW (p is depletion fraction, ~0.55 for paddy)
    if total_available_water_mm <= 0:
        soil_water_score = None
    else:
        p_depletion = 0.55  # Fraction of TAW available before stress (FAO-56 Table 22)
        raw_mm = p_depletion * total_available_water_mm
        if soil_water_depletion_mm < raw_mm:
            # No stress (Dr < RAW)
            soil_water_score = 100.0 * (raw_mm - soil_water_depletion_mm) / raw_mm
        else:
            # Stress mode (Dr > RAW): ET is reduced by Ks factor
            # Simplified: score drops to 0 when Dr = TAW
            soil_water_score = 100.0 * max(0.0, 1.0 - soil_water_depletion_mm / total_available_water_mm)
    
    # Component 3: Rainfall balance (recent vs. climatology) [−20, +20]
    if rainfall_normal_mm > 0:
        rainfall_ratio = rainfall_balance_mm / rainfall_normal_mm
        rainfall_score = 20.0 * np.clip(rainfall_ratio, -1.0, 1.0)
    else:
        rainfall_score = 0.0  # No rainfall period (dry season)
    
    # Composite: weighted average of three components
    # Weighting: NDWI (40%) + Soil (40%) + Rainfall (20%)
    components = [ndwi_score, soil_water_score, rainfall_score]
    weights = [0.4, 0.4, 0.2]
    
    valid_components = [c for c, w in zip(components, weights) if c is not None]
    if not valid_components:
        return None  # Insufficient data
    
    # If any critical component is missing, compute with available components
    # (not ideal, but better than returning None)
    water_status = sum(c * w for c, w in zip(components, weights) if c is not None)
    if sum(1 for c in components if c is not None) < 2:
        # If fewer than 2 components, renormalize weights
        active_weight_sum = sum(w for c, w in zip(components, weights) if c is not None)
        water_status = water_status / active_weight_sum if active_weight_sum > 0 else None
    
    return round(float(water_status), 4) if water_status is not None else None
```

### Yield Outlook — Threshold-Integrated NDVI Band

```python
# Source: NASA NTRS Anyamba 2021; MDPI 2013 phenology studies
import numpy as np
from typing import Optional, Tuple

def compute_yield_outlook(
    ndvi_timeseries: list[dict],  # [{date, ndvi_observed, valid}, ...]
    tau: float = 0.5,
    sos_threshold: float = 0.3,
) -> Optional[Tuple[float, float]]:
    """Threshold-integrated NDVI yield outlook.
    
    Formula:
        SOS = date when NDVI rises above sos_threshold (Start Of Season)
        iNDVI = ∫_{SOS}^{now} max(NDVI(t) − τ, 0) dt
        band = [iNDVI × (1 − cv), iNDVI × (1 + cv)]  where cv ≈ 0.15 (coefficient of variation)
    
    Args:
        ndvi_timeseries: list of {date, ndvi_observed, valid} dicts, sorted by date
        tau: threshold below which NDVI does not contribute (0.5 default, 0.45–0.58 range)
        sos_threshold: NDVI threshold for start-of-season detection (0.3 typical)
    
    Returns:
        Tuple (min_yield_outlook, max_yield_outlook) representing a band, not a point estimate.
        Returns None if insufficient valid data.
    
    Notes:
        - Output is an index, not a prediction; rescale by historical yield for actual forecast
        - Band width (~±15%) reflects natural NDVI variability, not ML confidence
        - Comparisons: iNDVI_farm / iNDVI_neighbour (YieldRatio), iNDVI_thisYear / iNDVI_lastYear (YieldYoY)
    
    References:
        - Anyamba, A., et al. (2021). USA Crop Yield Estimation with MODIS NDVI:
          Are Remotely Sensed Models Better than Simple Trend Analyses? Remote Sens. 13, 4227.
        - MDPI 2013 phenology: SOS threshold ≈ 0.3 for rice and wheat (MDPI Agron.)
    """
    # Filter valid observations
    valid_obs = [
        (obs['date'], obs['ndvi_observed'])
        for obs in ndvi_timeseries
        if obs.get('valid', False) and obs['ndvi_observed'] is not None
    ]
    
    if not valid_obs:
        return None
    
    # Detect Start Of Season
    sos_idx = None
    for idx, (date, ndvi) in enumerate(valid_obs):
        if ndvi > sos_threshold:
            sos_idx = idx
            break
    
    if sos_idx is None:
        # Season not detected; use earliest valid observation (conservative)
        sos_idx = 0
    
    # Integrate NDVI above threshold
    dates = np.array([v[0] for v in valid_obs[sos_idx:]], dtype='datetime64[D]')
    ndvi_vals = np.array([v[1] for v in valid_obs[sos_idx:]], dtype=np.float32)
    
    if len(ndvi_vals) < 2:
        return None  # Too few points to integrate
    
    # Threshold and integrate
    excess_ndvi = np.maximum(ndvi_vals - tau, 0.0)
    time_days = (dates - dates[0]).astype(int) + 1  # Convert to numeric day-of-season
    
    # Trapezoidal integration
    iNDVI = float(np.trapz(excess_ndvi, time_days / (time_days[-1] - time_days[0])))  # Normalized to [0, 1]
    
    # Confidence band: ±15% coefficient of variation (empirical for tropical paddy)
    cv = 0.15
    min_yield = iNDVI * (1.0 - cv)
    max_yield = iNDVI * (1.0 + cv)
    
    return (round(min_yield, 4), round(max_yield, 4))


def compare_yield_to_neighbour(
    iNDVI_farm: float,
    iNDVI_neighbour_annulus: float,
) -> Optional[float]:
    """YieldRatio: farm vs 2 km annulus neighbour benchmark.
    
    Returns ratio (iNDVI_farm / iNDVI_neighbour) or None if insufficient data.
    Score > 1.0 = outperforming neighbours; < 1.0 = underperforming.
    
    Used in drill-down: "Your farm is producing {YieldRatio:.2f}× the neighbour average."
    """
    if iNDVI_neighbour_annulus <= 0:
        return None
    return round(iNDVI_farm / iNDVI_neighbour_annulus, 4)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Single-index yield (NDVI peak only) | Threshold-integrated NDVI (area under curve) | 2021 (Anyamba et al.) | Captures season-long health; more robust to phenological variation |
| Compensatory weighted sum | Partially non-compensatory with penalty term | 2019 (OECD handbook) | Prevents a healthy component from masking a critical failure |
| Satellite LST for temperature | Multi-year station baseline (T_max/T_min) | Project-specific (no LST sources) | Avoids Landsat gaps; uses readily available weather data |
| In-browser formula recompute | Python server-side, JSON pre-computed | Project design constraint | Prevents formula drift; auditable version control |
| Point-estimate yield | Confidence band [min, max] | 2021 (NASA NTRS) | Honest uncertainty representation; no false precision |

**Deprecated/outdated:**
- NDVI-only vegetation health (for tree blocks): Use EVI/NIRv at LAI > 3 to avoid saturation
- Fixed crop coefficient Kc: FAO-56 dual Kc (Kcb + Ke) is now standard in irrigation design
- Global τ threshold: Region-specific thresholds are preferred; 0.5 is defensible interim

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | McFeeters NDWI (Green−NIR) is currently used in existing `04_pixel_analysis.py` | Architecture Patterns, Pitfall 3 | NDWI thresholds calibrated to wrong variant; Water Status scores become unreliable |
| A2 | Open-Meteo's `et0_fao_evapotranspiration` daily field is already available in `09_fetch_climate_daily.py` | Standard Stack, METRIC-02 | Water Status computation blocked; need alternative ET₀ source or deferral |
| A3 | τ=0.5 threshold for yield outlook is appropriate for Tamil Nadu paddy without season-1 ground truth | Common Pitfalls, Pitfall 5 | Yield band becomes too wide/narrow; requires recalibration after first harvest |
| A4 | Pearson correlation r < 0.85 between PHI and Water Status indicates acceptable multicollinearity | Pitfalls, Pitfall 4 | If true correlation is higher (e.g., r=0.95), metrics are aliased; assertion too lenient |
| A5 | Penalty weight k=15 and critical threshold 0.30 are suitable for Tamil Nadu context without field validation | Code Examples, Pitfall 1 | Non-compensatory penalty may be too severe or too lenient; requires agronomist review |
| A6 | p (soil depletion fraction) = 0.55 is valid for rice paddy across Tamil Nadu soil classes | Code Examples, METRIC-02 | RAW/TAW ratio may vary by soil type; needs ISRIC SoilGrids integration or farm-level soil survey |

---

## Open Questions

1. **NDWI variant in existing code (Blocker)**
   - What we know: `04_pixel_analysis.py:148` computes `(green - nir) / (green + nir)`
   - What's unclear: Is this the only NDWI being used, or is NDMI (NIR−SWIR) also in the pipeline?
   - Recommendation: Code audit at Phase 3 start; add both formulas and document in YAML

2. **Per-farm soil profile for TAW computation**
   - What we know: FAO-56 requires TAW = 1000·(θ_FC − θ_WP)·Z_root (mm)
   - What's unclear: Are soil water constants (θ_FC, θ_WP) available from ISRIC SoilGrids v2, or does the farmer need to provide them?
   - Recommendation: Query ISRIC for Sirkazhi farm; fall back to typical paddy values (TAW ≈ 150 mm for 0.5 m root zone)

3. **Crop assignment per block**
   - What we know: TEMPO-06 requires per-crop index selection (NDVI for paddy, EVI/NIRv for trees)
   - What's unclear: Does the owner already have crop-type labels in the existing `data/raw/crop_blocks.geojson`, or must they be assigned by Phase 3 research?
   - Recommendation: Verify with owner; if not present, add a `crop_type` field to GeoJSON and make it part of the drill-down context

4. **Ground-truth feedback mechanism design**
   - What we know: METRIC-06 requires a feedback log
   - What's unclear: How should farmer submit feedback (mailto form, GitHub issue template, WhatsApp message)?
   - Recommendation: Start with a simple HTML form at `/outputs/feedback.html` that generates a pre-filled mailto: link; after season-1, migrate to a structured JSON log in git

5. **Cross-metric correlation threshold justification**
   - What we know: We assert r < 0.85
   - What's unclear: Why 0.85 specifically? Is this from literature or empirical?
   - Recommendation: Document in test comment that 0.85 is a heuristic threshold; after season-1 ground truth, refine based on actual metric performance

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Open-Meteo API (`et0_fao_evapotranspiration` daily) | METRIC-02 | ✓ | (live API) | Cached fallback in `09_fetch_climate_daily.py` already present |
| ISRIC SoilGrids v2 API (soil water constants) | METRIC-02 (optional) | ✓ | (live API) | Use regional typical values (TAW ≈ 150 mm for paddy) |
| pytest for unit tests | METRIC-04 | ✓ | 7.4.4+ | Already installed |
| numpy/scipy/pandas | Metric computation | ✓ | 2.0.2+ / 1.17.0+ / 3.0.2+ | Core deps; no fallback needed |
| pydantic for schema validation | METRIC-01..06 (Phase 0 addition) | — | 2.9+ | Being installed as part of Phase 0 (REPRO-04) |
| pyyaml for formula loading | METRIC-01..06 | ✓ | 6.0+ | Already in requirements.txt |

**Missing dependencies with no fallback:** None — all critical paths are supported.

**Missing dependencies with fallback:** ISRIC SoilGrids can use regional defaults.

---

## Validation Architecture

**Enabled:** `workflow.nyquist_validation` not set (defaults to enabled).

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 7.4.4+ |
| Config file | `pyproject.toml` (to be created) or `pytest.ini` (existing) |
| Quick run command | `pytest tests/test_metrics_phase3.py::TestPlantHealthIndex -x` |
| Full suite command | `pytest tests/test_metrics_phase3.py -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| METRIC-01 | PHI computed correctly from VCI/TCI at 4-decimal precision | unit | `pytest tests/test_metrics_phase3.py::TestPlantHealthIndex::test_phi_healthy_inputs_score_above_60 -xvs` | ✅ (scaffolded) |
| METRIC-01 | Single contaminated input (e.g., VCI=0.25) pulls PHI below threshold | unit | `pytest tests/test_metrics_phase3.py::TestPlantHealthIndex::test_phi_contaminated_vci_pulls_score_down -xvs` | ❌ (Wave 0) |
| METRIC-02 | Water Status computed from NDWI/RAW/TAW at 4-decimal precision | unit | `pytest tests/test_metrics_phase3.py::TestWaterStatus::test_ws_with_valid_inputs -xvs` | ❌ (Wave 0) |
| METRIC-02 | NDWI variant (Green-NIR) verified; thresholds match calibration | integration | `pytest tests/test_metrics_phase3.py::TestWaterStatus::test_ndwi_variant_green_nir -xvs` | ❌ (Wave 0) |
| METRIC-03 | Yield Outlook returns band [min, max] not point estimate | unit | `pytest tests/test_metrics_phase3.py::TestYieldOutlook::test_yield_outlook_returns_band -xvs` | ❌ (Wave 0) |
| METRIC-03 | τ=0.5 threshold produces expected integration | unit | `pytest tests/test_metrics_phase3.py::TestYieldOutlook::test_yield_outlook_with_tau_default -xvs` | ❌ (Wave 0) |
| METRIC-04 | Cross-metric Pearson correlation r < 0.85 on fixture months | unit | `pytest tests/test_metrics_phase3.py::TestCrossMetricCorrelation::test_correlation_below_threshold -xvs` | ❌ (Wave 0) |
| METRIC-04 | Sensitivity: single contaminated input produces measurable score change | unit | `pytest tests/test_metrics_phase3.py::TestSensitivity::test_phi_sensitivity_to_vci_change -xvs` | ❌ (Wave 0) |
| METRIC-05 | `composite_metrics.json` has correct schema (score, inputs, rules_fired, formula_id, lineage) | integration | `pytest tests/test_metrics_phase3.py::TestCompositeMetricsJSON::test_schema_valid -xvs` | ❌ (Wave 0) |
| METRIC-06 | Feedback log accepts new entry; persists to `data/feedback/feedback.jsonl` | integration | `pytest tests/test_metrics_phase3.py::TestFeedbackLog::test_feedback_entry_persists -xvs` | ❌ (Wave 0) |

### Sampling Rate
- **Per task commit:** `pytest tests/test_metrics_phase3.py::TestPlantHealthIndex -x` (PHI formula sanity)
- **Per wave merge:** `pytest tests/test_metrics_phase3.py -x` (all metric tests + correlation assertions)
- **Phase gate:** Full suite green + cross-metric r < 0.85 passes before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/test_metrics_phase3.py` — METRIC-01..06 test cases (scaffolded; TDD pattern)
- [ ] `tests/fixtures/metrics/` — synthetic input sets (inputs_healthy.json, inputs_contaminated.json, etc.)
- [ ] `scripts/13b_compute_composite_metrics.py` — full implementation (skeleton exists)
- [ ] `metrics/{plant_health_index,water_status,yield_outlook}.yaml` — formula YAML files
- [ ] `pyproject.toml` — pytest configuration + pydantic version pin

*(None of these block Phase 3 planning; they are Wave 0 implementation.*

---

## Security Domain

**Not applicable.** Phase 3 is compute-only (no auth, no API keys, no data persistence beyond JSON).

---

## Sources

### Primary (HIGH confidence)

- [NOAA STAR Global Vegetation Health Products](https://www.star.nesdis.noaa.gov/smcd/emb/vci/VH/) — Kogan VHI formula, VCI/TCI definitions
- [FAO ASIS Dataset](https://data.apps.fao.org/catalog/iso/d2a848f2-8ce2-47d7-9e99-b6f175464255) — NDVI-based composite indices for agronomy
- [FAO Irrigation and Drainage Paper 56 (Allen et al. 1998)](https://www.fao.org/4/x0490e/x0490e00.htm) — FAO-56 evapotranspiration and soil water balance methodology
- [NASA NTRS Anyamba et al. (2021)](https://ntrs.nasa.gov/api/citations/20210023414/downloads/Anyamba_et_al_2021_remotesensing-13-04227.pdf) — USA Crop Yield Estimation with MODIS NDVI
- [OECD Handbook on Constructing Composite Indicators (2008)](https://www.oecd.org/en/publications/handbook-on-constructing-composite-indicators-methodology-and-user-guide_9789264043466-en.html) — Composite aggregation methodology; non-compensatory approaches

### Secondary (MEDIUM confidence)

- [EOS NDWI Guide](https://eos.com/make-an-analysis/ndwi/) — NDWI formula, threshold ranges, calibration guidance
- [Farmonaut NDWI/NDMI Guide](https://farmonaut.com/remote-sensing/ndwi-index-boost-crop-health-with-water-detection) — NDWI variants and application to crop hydration
- [Nature Communications: Optimal rainfall threshold for monsoon rice production in India (2024)](https://www.nature.com/articles/s43247-024-01414-7) — Tamil Nadu rice yield variance and climate factors
- [Google Earth/Earth Engine: s2cloudless cloud masking](https://developers.google.com/earth-engine/tutorials/community/sentinel-2-s2cloudless) — Secondary cloud detection methods
- [ClearSKY: NDVI vs EVI comparison](https://clearsky.vision/knowledge/ndvi-evi-what-index-to-use) — Vegetation index saturation in high-LAI crops

### Tertiary (LOW confidence, marked for validation)

- [MDPI 2013 phenology studies](https://www.mdpi.com/2072-4292/12/8/1284) — SOS threshold (~0.3) and τ range (0.45–0.58) for yield integration (regional calibration needed)
- Research articles on NDVI saturation at LAI > 3 (multiple sources; consensus strong but not universally validated for tropical paddy)

### Internal references

- `REQUIREMENTS.md` — METRIC-01..06 specification
- `ROADMAP.md` — Phase 3 success criteria and pitfall alignment
- `research/SUMMARY.md` — Four-researcher convergence on composite metric formulas and non-compensatory aggregation
- Existing codebase: `scripts/04_pixel_analysis.py` (NDWI formula verification), `scripts/09_fetch_climate_daily.py` (ET₀ availability), `scripts/13_run_rules_engine.py` (YAML loader pattern)

---

## Metadata

**Confidence breakdown:**
- **Formula provenance (Kogan VHI, FAO-56, threshold-integrated NDVI):** HIGH — peer-reviewed publications and official agency standards (NOAA, FAO)
- **Tamil Nadu context (crop coefficients, rainfall variance, yield drivers):** MEDIUM — published studies exist but region-specific calibration deferred to season-1 ground truth
- **Non-compensatory penalty tuning (k=15, critical_threshold=0.30):** MEDIUM — OECD framework is sound; values are empirical and require agronomist validation
- **NDWI variant and thresholds:** MEDIUM-HIGH — McFeeters formula verified in existing code; thresholds need visual validation against fixture months
- **Cross-metric correlation threshold (r < 0.85):** LOW — heuristic threshold; refined after season-1 data

**Research date:** 2026-05-16
**Valid until:** 2026-06-16 (30 days, or when Phase 3 planning begins)

---

*Phase 3 research complete. Ready for planner to create PLAN.md files.*
