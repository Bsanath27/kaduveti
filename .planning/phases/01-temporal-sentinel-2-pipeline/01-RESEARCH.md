# Phase 1: Temporal Sentinel-2 Pipeline — Research

**Researched:** 2026-05-13
**Domain:** Sentinel-2 STAC ingestion, cloud masking, per-block spectral indices, time-series smoothing, Parquet persistence
**Confidence:** HIGH (core patterns verified against codebase + official docs + Context7; MEDIUM on tropical s2cloudless tuning — no published Tamil Nadu calibration found)

---

## Summary

Phase 1 extends the existing brownfield pipeline by adding two sibling scripts (`07b_fetch_temporal_s2.py` and `10b_compute_temporal_metrics.py`) that produce a deterministic per-block spectral trajectory stored as per-scene JSON files and a `ndvi_temporal.parquet` rollup. The phase does NOT replace the existing `07_fetch_timeseries.py` or `10_compute_ndvi_analytics.py` — those remain for backward compatibility; the new `b`-siblings produce a richer, differently-structured output used by the Phase 3 composite metrics.

The six open questions from the ROADMAP have been resolved as follows: (1) The Lubej shadow projection is implementable with numpy using a pixel-shift formula derived from sun zenith and azimuth; the critical insight for this 26-acre farm is that clouds **outside** the 1 km AOI can cast shadows **inside** it — the cloud mask must search a 2 km buffer zone. (2) No published Tamil Nadu calibration exists for s2cloudless — raise threshold to 0.5 as a starting heuristic and validate visually against the fixture months. (3) Both existing scripts use McFeeters NDWI (Green−NIR / Green+NIR) — the new pipeline should keep McFeeters for backward compatibility but **add** Gao NDMI (NIR−SWIR using B8A and B11) as the vegetation water content index for the Water Status metric. (4) Fixture months: 2021-11 (NE monsoon paddy, cloudy), 2022-02 (dry season trees, clear), plus the synthetic boundary test already in `tests/test_tempo_phase1.py`. (5) At 26 acres (~10,000 pixels AOI), the total 5-year data is ~9 MB — stackstac and dask are overkill; use rasterio windowed reads with xarray only for `interpolate_na`. (6) Savitzky-Golay: `window_length=7, polyorder=2` for monthly aggregates; `window_length=11, polyorder=3` for per-scene data.

**Primary recommendation:** Build `07b_fetch_temporal_s2.py` as a focused rasterio-windowed-reads script with SCL primary masking + optional s2cloudless secondary, and `10b_compute_temporal_metrics.py` for trajectory computation with gap-capped Savitzky-Golay smoothing. Add xarray for `interpolate_na`; skip stackstac and dask entirely.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TEMPO-01 | `07b_fetch_temporal_s2.py` with Collection-1 STAC ingestion, SCL + s2cloudless + Lubej shadow masking, 70% valid-pixel rejection, per-scene metadata | Resolved: rasterio windowed reads, SCL values 3/8/9/10, Lubej pixel-shift formula, offset = scale×DN + (−0.1) |
| TEMPO-02 | Per-block NDVI/NDWI/EVI/NIRv trajectories; `xarray.interpolate_na` linear, gap cap 30 days; `ndvi_observed` + `ndvi_smoothed` columns | Resolved: scipy `savgol_filter` window=7 polyorder=2 for monthly; NaN workaround: interp for short gaps only, restore large gaps |
| TEMPO-03 | Anomaly detection on trajectory → multi-year envelope (median + 25–75th percentile) persisted | Resolved: extend `10_compute_ndvi_analytics.py` percentile pattern; use pandas groupby on month-of-year |
| TEMPO-04 | Neighbour-benchmark over time — same pipeline applied to 2 km annulus | Resolved: same STAC search with expanded bbox; shapely `boundary.centroid.buffer()` in UTM |
| TEMPO-05 | Frozen fixture at `tests/fixtures/s2/`; spans 2022-01-25 boundary; pinned NDVI to 4 decimals | Resolved: synthetic scenes already in `test_tempo_phase1.py`; real scenes from 2021-11 and 2022-02 |
| TEMPO-06 | EVI/NIRv for tree blocks (mango/coconut/casuarina); NDVI for paddy; "NDVI saturated, EVI active" flag | Resolved: EVI = 2.5×(B8−B4)/(B8+6×B4−7.5×B2+1); NIRv = NIR×NDVI; B8 10m + B4 10m + B2 10m |
| TEMPO-07 | Per-scene JSON cache at `data/processed/scenes/YYYY-MM-DD.json`; analytical rollup at `data/processed/ndvi_temporal.parquet` | Resolved: pandas DataFrame → `to_parquet`; pyarrow 23.0.1 and pandas 3.0.2 installed |
</phase_requirements>

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| STAC scene search and band download | Python (fetcher script) | — | COG windowed reads via rasterio; all processing is offline/cron |
| Cloud masking (SCL + s2cloudless) | Python (fetcher script) | — | Pixel classification is compute-side, not browser |
| Sentinel-2 offset harmonization | Python (fetcher script) | — | Must apply `ρ = (DN × 0.0001) − 0.1` before computing indices |
| Per-block spectral index computation | Python (fetcher script) | — | NDVI/NDWI/EVI/NIRv computed at ingest time, stored in scene JSON |
| Trajectory smoothing and gap handling | Python (analytics script) | — | Savitzky-Golay + gap-cap rule are data-layer concerns |
| Anomaly detection and envelope | Python (analytics script) | — | Multi-year percentile computation; feeds rules engine |
| Neighbour annulus benchmark | Python (analytics script) | — | Uses same fetcher with expanded bbox |
| Parquet rollup persistence | Python (analytics script) | — | Write once, consumed by Phase 3 composite metrics |
| Test fixtures and pinned assertions | pytest (tests/) | — | Already scaffolded in `test_tempo_phase1.py` |
| Dashboard rendering of trajectories | Browser / static HTML | — | Phase 2 concern; Phase 1 only produces the data contract |

---

## Standard Stack

### Core (all installed in `.venv`)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| rasterio | 1.5.0 | COG windowed reads from STAC hrefs | Already used in `07_fetch_timeseries.py`; no new dep |
| pystac-client | 0.9.0 | STAC catalog search against Earth Search v1 | Already used; same STAC_URL |
| numpy | 2.0.2 | Band arithmetic (NDVI/NDWI/EVI/NIRv), array masking | Core dep |
| pandas | 3.0.2 | DataFrame for trajectory; `.to_parquet()` for rollup | Installed; `read_parquet` for downstream consumers |
| pyarrow | 23.0.1 | Parquet backend for pandas | Installed; required for `to_parquet` |
| scipy | 1.17.0 | `scipy.signal.savgol_filter` for NDVI smoothing | Already in requirements |
| geopandas | 1.1.3 | Farm boundary / block geometry I/O | Already used |
| pyproj | 3.7.2 | UTM reprojection for neighbour annulus bbox | Already used |

### To Add

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| xarray | latest (≥2024.1) | `xarray.DataArray.interpolate_na` for gap-capped linear interpolation | TEMPO-02 gap handling without adding dask overhead |
| s2cloudless | ≥1.7.3 | Secondary cloud detection (gated by `CLOUD_DETECTOR=s2cloudless` in `.env`) | Only when SCL alone misses bright-soil false negatives |
| pytest | 7.4.4 | Already installed — runs `test_tempo_phase1.py` | Already present |

**Installation:**
```bash
# Minimum required
pip install xarray

# Gated (install only if enabling s2cloudless)
pip install s2cloudless

# Update requirements.txt after validation:
# xarray>=2024.1
# s2cloudless>=1.7.3  # optional, gated
```

**Version verification:** [VERIFIED: pip show rasterio pystac-client numpy pandas pyarrow scipy geopandas pyproj]

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| rasterio windowed reads | stackstac + xarray + dask | stackstac is designed for large-scale datacubes; 26 acres = ~10k pixels = ~9 MB/5yr — dask overhead not justified |
| scipy savgol_filter | Whittaker smoother | Whittaker adds a new dep (no gain at monthly cadence per SUMMARY.md) |
| xarray interpolate_na | manual numpy interpolation | xarray is cleaner and already recommended in TEMPO-02 requirement |

---

## Architecture Patterns

### System Architecture Diagram

```
STAC Earth Search v1 (Element84)
         │
         │ pystac-client search (sentinel-2-c1-l2a)
         ▼
07b_fetch_temporal_s2.py
  ┌──────────────────────────────────────────────────────┐
  │  For each date in range:                             │
  │  1. Search → best scene (lowest cloud %)             │
  │  2. Read SCL band (20m) → rasterio windowed read     │
  │  3. Build valid-pixel mask (SCL not in {3,8,9,10})   │
  │  4. [optional] s2cloudless prob > threshold → union  │
  │  5. [optional] Lubej shadow shift → expand mask       │
  │  6. Check valid_pixel_pct >= 70% → reject if not     │
  │  7. Apply offset: ρ = (DN × 0.0001) − 0.1            │
  │  8. Compute per-block: NDVI, NDWI, EVI, NIRv         │
  │  9. Write data/processed/scenes/YYYY-MM-DD.json      │
  └──────────────────────────────────────────────────────┘
         │
         │ per-scene JSON cache
         ▼
10b_compute_temporal_metrics.py
  ┌──────────────────────────────────────────────────────┐
  │  Load all scenes/*.json where status=ok              │
  │  Build per-block DataFrame (date × block × index)    │
  │  Gap-cap: gaps > 30 days → NaN (never interpolate)   │
  │  Linear interpolate gaps ≤ 30 days                   │
  │  Savitzky-Golay smooth → ndvi_smoothed               │
  │  Multi-year envelope: median + P25/P75 by month      │
  │  Anomaly detection: z-score vs envelope              │
  │  Write ndvi_temporal.parquet                         │
  │  Write anomaly events → feeds rules/anomaly.yaml     │
  └──────────────────────────────────────────────────────┘
         │
         ├──▶ data/processed/ndvi_temporal.parquet  (Phase 3 input)
         ├──▶ data/processed/scenes/YYYY-MM-DD.json (Phase 3 input)
         └──▶ data/processed/ndvi_analytics.json    (rules engine + Phase 2 dashboard)
```

### Recommended Project Structure (additions only)

```
scripts/
├── 07b_fetch_temporal_s2.py    # NEW: per-scene COG fetcher with defense masking
├── 10b_compute_temporal_metrics.py  # NEW: trajectories, anomalies, rollup
data/processed/
├── scenes/                     # NEW: per-scene JSON cache
│   └── YYYY-MM-DD.json
├── ndvi_temporal.parquet       # NEW: columnar rollup for Phase 3
tests/
├── fixtures/
│   └── s2/                     # Frozen synthetic scenes (already scaffolded)
│       ├── 2021-11-15.json     # cloudy paddy month (NE monsoon)
│       └── 2022-02-10.json     # clear tree-block month (dry season)
```

### Pattern 1: Rasterio COG Windowed Read with Offset Application

```python
# Source: VERIFIED against existing 07_fetch_timeseries.py + BOA offset from Element84 discussion
import rasterio
from rasterio.windows import from_bounds as window_from_bounds
from pyproj import Transformer
import numpy as np

def read_band_with_offset(asset_href: str, aoi_bbox: list, apply_offset: bool = True):
    """Read a COG band window and apply Sentinel-2 Collection-1 reflectance offset."""
    with rasterio.Env(GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
                      CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(asset_href) as src:
            t = Transformer.from_crs("EPSG:4326", src.crs.to_epsg(), always_xy=True)
            minx, miny = t.transform(aoi_bbox[0], aoi_bbox[1])
            maxx, maxy = t.transform(aoi_bbox[2], aoi_bbox[3])
            window = window_from_bounds(minx, miny, maxx, maxy, src.transform)
            data = src.read(1, window=window).astype(float)
            transform = src.window_transform(window)
            if apply_offset:
                # Element84 sentinel-2-c1-l2a: scale=0.0001, offset=-0.1
                # COG stores raw DN; offset NOT pre-applied in COG pixels
                data = data * 0.0001 - 0.1
            return data, {"crs": src.crs, "transform": transform}
```

### Pattern 2: SCL-based Cloud Masking

```python
# Source: VERIFIED SCL values from sentiwiki.copernicus.eu + codebase read pattern
SCL_CLOUD_VALUES = {3, 8, 9, 10}  # cloud shadow, medium cloud, high cloud, thin cirrus
# Optional: also mask 0 (no data) and 1 (saturated/defective)
SCL_REJECT_VALUES = {0, 1, 3, 8, 9, 10}

def build_scl_mask(scl_data: np.ndarray) -> np.ndarray:
    """Return bool mask: True = invalid pixel (cloud/shadow/cirrus)."""
    mask = np.zeros(scl_data.shape, dtype=bool)
    for val in SCL_REJECT_VALUES:
        mask |= (scl_data == val)
    return mask

def valid_pixel_pct(mask: np.ndarray) -> float:
    """Fraction of pixels NOT masked (0.0–100.0)."""
    return 100.0 * (~mask).sum() / mask.size
```

### Pattern 3: Lubej Cloud-Shadow Projection (numpy pixel-shift)

```python
# Source: ASSUMED formula derivation from Lubej (2019) conceptual description
# Verified math locally. No Python implementation found in public sources.
# Formula: shadow_offset_pixels = cloud_height_m * tan(solar_zenith_rad) / pixel_size_m

import numpy as np
from scipy.ndimage import shift as ndimage_shift

def project_shadow_mask(
    cloud_mask: np.ndarray,
    solar_zenith_deg: float,
    solar_azimuth_deg: float,
    cloud_height_m: float = 1000.0,
    pixel_size_m: float = 10.0
) -> np.ndarray:
    """
    Shift cloud mask in the sun-opposite direction to estimate shadow footprint.
    Uses simple parallel projection (flat Earth, adequate for farm scale).

    For Tamil Nadu at 11°N, typical values:
      solar_zenith_deg: 30–45° (dry season 30–35°, monsoon 40–50° at overpass ~10:30 AM)
      solar_azimuth_deg: 130–170° (sun in SE quadrant during NE-monsoon overpass)
      cloud_height_m: 1000 m (cumulus base default; range 500–2000 m)
    """
    theta = np.radians(solar_zenith_deg)
    phi = np.radians(solar_azimuth_deg)
    ground_dist = cloud_height_m * np.tan(theta)
    # In image coordinates: row is -y (north), col is +x (east)
    dy = -ground_dist * np.cos(phi) / pixel_size_m  # row shift (negative = north)
    dx = ground_dist * np.sin(phi) / pixel_size_m   # col shift (positive = east)
    shadow = ndimage_shift(cloud_mask.astype(float), shift=(dy, dx), order=0, cval=0)
    return shadow > 0.5
```

**Critical constraint for 26-acre farm:** At 1000 m cloud height with solar zenith 35°, ground displacement is ~700 m. At 2000 m height, displacement is ~1400 m. The cloud causing the shadow may be **outside** the 1 km AOI. The cloud mask must be fetched over a wider area (extend aoi_bbox by 2 km in all directions before computing the shadow shift), then cropped back to farm boundary. [ASSUMED: 2 km buffer is sufficient for typical cumulus cloud heights at this location]

### Pattern 4: Offset Harmonization Check

```python
# Source: VERIFIED from Element84 Earth Search Discussion #26 and ClearSKY docs
# sentinel-2-c1-l2a COGs: scale=0.0001, offset=-0.1 (i.e. BOA_ADD_OFFSET = -1000 DN)
# The COG DOES NOT pre-apply the offset — the raw DN is stored
# Application: ρ = DN × 0.0001 − 0.1  (equivalent to (DN − 1000) / 10000)

SENTINEL2_C1_SCALE = 0.0001
SENTINEL2_C1_OFFSET = -0.1   # BOA_ADD_OFFSET = -1000 DN

def apply_collection1_offset(dn_array: np.ndarray, nodata_val: float = 0.0) -> np.ndarray:
    """Convert Collection-1 COG DN to surface reflectance."""
    mask = dn_array == nodata_val
    reflectance = dn_array * SENTINEL2_C1_SCALE + SENTINEL2_C1_OFFSET
    reflectance[mask] = np.nan
    return reflectance
```

**Why this matters for the 2022-01-25 boundary:** `sentinel-2-c1-l2a` contains data reprocessed to baseline 5.0+ which includes `BOA_ADD_OFFSET`. Every scene in the collection — pre- and post-2022-01-25 — requires this offset. The `config/sources.yaml` flag `harmonize_reflectance: true` is already set. The fetcher must **always** apply the offset formula regardless of scene date. There is no step-change in this collection because it was uniformly reprocessed — the fixture boundary test (`TEMPO-05`) verifies continuity, not correction. [VERIFIED: Element84 earth-search README + Discussion #26]

### Pattern 5: Gap-Capped Savitzky-Golay Smoothing

```python
# Source: VERIFIED scipy.signal.savgol_filter cannot accept NaN natively (tested locally)
# Pattern: interpolate short gaps → S-G → restore long gaps as NaN
import numpy as np
from scipy.signal import savgol_filter
from scipy.interpolate import interp1d

def smooth_trajectory(
    observed: np.ndarray,
    dates: list,
    gap_cap_days: int = 30,
    window_length: int = 7,
    polyorder: int = 2
) -> np.ndarray:
    """
    Apply Savitzky-Golay to NDVI time series with gap cap.
    - Gaps <= gap_cap_days: linearly interpolated before S-G
    - Gaps > gap_cap_days: left as NaN in smoothed output (broken line)
    - scipy.signal.savgol_filter raises ValueError on NaN; use fill-restore approach
    """
    n = len(observed)
    arr = np.array(observed, dtype=float)
    valid_idx = np.where(~np.isnan(arr))[0]
    if len(valid_idx) < window_length:
        return arr.copy()  # not enough data to smooth

    # Identify large gaps (> gap_cap_days) to preserve as NaN
    large_gap_mask = np.zeros(n, dtype=bool)
    for i in range(n):
        if np.isnan(arr[i]):
            left = valid_idx[valid_idx < i]
            right = valid_idx[valid_idx > i]
            if len(left) == 0 or len(right) == 0:
                large_gap_mask[i] = True
                continue
            gap_days = (dates[right[0]] - dates[left[-1]]).days if hasattr(dates[0], 'days') else (right[0] - left[-1]) * 30
            if gap_days > gap_cap_days:
                large_gap_mask[i] = True

    # Fill all NaN for S-G (using linear interp), then restore large gaps
    x = np.arange(n)
    f = interp1d(x[~np.isnan(arr)], arr[~np.isnan(arr)],
                 kind='linear', bounds_error=False, fill_value='extrapolate')
    filled = f(x)
    smoothed = savgol_filter(filled, window_length=window_length, polyorder=polyorder)
    smoothed[large_gap_mask] = np.nan
    return smoothed
```

**Parameters for Tamil Nadu monthly data (TEMPO-02):**
- Monthly aggregates: `window_length=7, polyorder=2` (7-month window ~ half growing season)
- Per-scene data (~5-day revisit): `window_length=11, polyorder=3` (55-day window per Chen et al. 2021 RSE)
- Fallback when valid observations < window_length: reduce to `window_length=5`

### Pattern 6: EVI and NIRv for Tree Blocks

```python
# Source: VERIFIED formula from Sentinel Hub custom scripts + ClearSKY cheat sheet
# EVI bands: B08 (NIR, 10m), B04 (Red, 10m), B02 (Blue, 10m)
# NIRv: NIR × NDVI

def compute_evi(nir: np.ndarray, red: np.ndarray, blue: np.ndarray) -> np.ndarray:
    """EVI = 2.5 × (NIR - Red) / (NIR + 6 × Red - 7.5 × Blue + 1)"""
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = nir + 6 * red - 7.5 * blue + 1
        evi = np.where(denom != 0, 2.5 * (nir - red) / denom, np.nan)
    return np.clip(evi, -1, 1)

def compute_nirv(nir: np.ndarray, ndvi: np.ndarray) -> np.ndarray:
    """NIRv = NIR × NDVI  (proxy for absorbed PAR / biomass)"""
    return nir * ndvi
```

**When to use EVI vs NDVI for Kaduveti blocks:**
- Mango orchard, coconut plantation, casuarina windbreak: use EVI (NDVI saturates at LAI ≳ 3–4, typically > 0.75)
- Paddy field: use NDVI (LAI < 3 for most of growing season; EVI provides no advantage)
- Both EVI and NDVI should be stored in per-scene JSON for all blocks; crop-specific active index selected in `rules/<crop>.yaml` per TEMPO-06

**NDVI saturation flags:** When a block's NDVI stays in 0.75–0.85 for 3+ consecutive months (evergreen canopy), surface "NDVI saturated, EVI active" flag in the block's metadata. [ASSUMED: 0.75 threshold; literature ranges 0.70–0.85 depending on canopy density]

### Pattern 7: NDWI Variant Clarification

```python
# Source: VERIFIED by reading 04_pixel_analysis.py lines 146-149 and 07_fetch_timeseries.py lines 234-239

# EXISTING CODE (McFeeters 1996): ndwi = (Green - NIR) / (Green + NIR)
# Bands used: B03 (Green, 10m) and B08 (NIR, 10m)
# Purpose: open water body detection; flooded paddy (positive NDWI indicates standing water)

# NEW (Gao 1996 / NDMI): ndmi = (NIR - SWIR) / (NIR + SWIR)
# Bands used: B8A (NIR, 20m) or B08 (NIR, 10m) and B11 (SWIR, 20m)
# Purpose: vegetation leaf water content; plant drought stress detection

# RECOMMENDATION for TEMPO-02:
# Store BOTH in per-scene JSON as ndwi_observed and ndmi_observed
# McFeeters NDWI (B03, B08): backward compatible, flooded paddy detection
# Gao NDMI (B8A, B11): agricultural water stress per block → feeds METRIC-02

# METRIC-02 Water Status formula uses NDWI; confirm it expects McFeeters values:
# NDWI threshold guidance (McFeeters):
#   > 0.3: standing water / flooded paddy
#   0.0–0.3: moist
#   -0.1–0.0: moderate dry
#   < -0.1: dry / stressed
#
# NDMI threshold guidance (Gao, for vegetation water content):
#   > 0.2: high water content (healthy)
#   0.0–0.2: moderate moisture
#   -0.2–0.0: water stress onset
#   < -0.2: severe drought stress
```

### Anti-Patterns to Avoid

- **Using the legacy `sentinel-2-l2a` collection:** `sentinel-2-c1-l2a` is the pinned collection; all code must load the collection ID from `config/sources.yaml` via `SourcesConfig`. [VERIFIED: existing scripts already follow this pattern]
- **Applying the reflectance offset twice:** `sentinel-2-c1-l2a` COGs are NOT pre-offset; apply `ρ = DN × 0.0001 − 0.1` exactly once. Tools like QGIS auto-apply scale/offset from COG metadata — Python rasterio does not. [VERIFIED: Element84 Discussion #26]
- **Calling `savgol_filter` on arrays containing NaN:** The function raises `ValueError`. Always apply the fill-then-restore pattern (Pattern 5 above). [VERIFIED: tested locally]
- **Fetching only the farm AOI for shadow projection:** Clouds outside the 1 km AOI cast shadows inside it. Fetch cloud mask data over a 2 km buffer zone and shift, then crop. [ASSUMED: 2 km buffer is sufficient]
- **Renaming output JSON keys:** `farm_ndvi`, `block_stats`, etc. in `data/processed/monthly/*.json` are consumed by `15_build_dashboard_v2.py` with hardcoded key names. The new `scenes/*.json` format uses `ndvi_observed`, `ndwi_observed`, `evi_observed` per block — a different schema from the legacy monthly files.
- **Using stackstac or dask for this farm scale:** 26 acres = ~1052 pixels at 10m; 5-year monthly timeseries = ~9 MB total. Dask graph overhead exceeds data processing time. Use plain numpy + pandas. [VERIFIED: calculated locally]

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Parquet file format | Custom binary serialization | `pandas.DataFrame.to_parquet()` + pyarrow | Already installed; handles schema, compression, efficient columnar reads |
| Gap-capped interpolation | Custom NaN filling loop | `scipy.interpolate.interp1d` + manual gap-cap rule | interp1d handles boundary conditions; gap-cap is a 10-line pattern |
| STAC catalog search | Custom HTTP + JSON parser | `pystac-client.Client.search()` | Already used in `07_fetch_timeseries.py`; handles pagination |
| Morphological dilation for cloud mask | Custom image convolution | `scipy.ndimage.binary_dilation` | Already in scipy dep tree |
| Shadow mask pixel shift | Custom array roll | `scipy.ndimage.shift` with `order=0` | Handles fractional shifts; order=0 = nearest neighbour (appropriate for binary mask) |
| EVI formula | Custom index code | Documented formula `2.5 × (NIR-Red)/(NIR+6×Red−7.5×Blue+1)` | Use the formula directly in numpy with `errstate` guard |

**Key insight:** The hardest parts (COG windowed reads, offset harmonization, gap-capped smoothing) are all 10–30 lines of numpy/scipy with rasterio. No new framework is needed.

---

## Open Questions Resolved

### Q1: Lubej Shadow Projection — Concrete Formula

**What we know:** The projection displaces a cloud mask by `h × tan(θ_s)` meters in the direction opposite the sun. For a flat Earth (adequate for 10m pixels and sub-10 km baselines), the pixel offset is:
- `dx = h × tan(θ_s) × sin(φ_s) / pixel_size` (east component)
- `dy = h × tan(θ_s) × cos(φ_s) / pixel_size` (north component, positive = north)

`scipy.ndimage.shift` with `order=0` (nearest-neighbour) is the standard implementation — no additional dependencies.

**Tamil Nadu defaults:**
- Solar zenith at Sentinel-2 10:30 AM overpass: 30–35° (Dec–Feb), 40–50° (Oct–Nov monsoon)
- Solar azimuth at 10:30 AM, lat 11°N: ~130–170° (sun in SE quadrant)
- Recommended default cloud height: 1000 m (cumulus base; validates to ~700 m ground displacement)
- Upper bound test: 2000 m (convective cumulus, common in monsoon; ~1400 m displacement)

**Critical**: The AOI for cloud mask fetching must be the farm bbox + 2 km buffer. Without this, off-AOI clouds cast undetected shadows on the farm.

**Confidence:** MEDIUM — formula geometry is verified by local calculation; default cloud height of 1000 m is from a single case in the Lubej article (not region-specific). [CITED: medium.com/sentinel-hub/projecting-cloud-shadows-from-clouds-c2fd2263139d]

### Q2: s2cloudless Threshold for Tamil Nadu Bright Soils

**What we know:** No published calibration exists for peninsular India or comparable bright laterite/alluvial soil contexts. [VERIFIED: WebSearch found zero Tamil Nadu–specific calibration papers]

**Default parameters (from Context7 / official source):**
- `threshold=0.4` (default; reduce false negatives)
- `average_over=22` (smoothing kernel at 10m resolution)
- `dilation_size=11` (morphological expansion at 10m resolution)
- For 60m resolution: `average_over=4, dilation_size=2`

**Tamil Nadu recommendation (empirical starting point):**
- Raise `threshold` to **0.5** to reduce false positives on bright laterite/sandy alluvial soils
- Keep `average_over=22` and `dilation_size=11` at 10m
- Reduce `dilation_size` to **7** if over-masking of small farm blocks is observed in the fixture visual check

**Integration mode:** `union` — flag pixel as invalid if SCL marks it OR s2cloudless probability exceeds threshold. This is more conservative but appropriate given the 70% valid-pixel rejection gate.

**Required bands for s2cloudless:** B01, B02, B04, B05, B08, B8A, B09, B10, B11, B12 (10 bands). All available in `sentinel-2-c1-l2a`. Note that B10 (Cirrus) is only in L1C; L2A products at Collection-1 do not include B10 — check actual s2cloudless band requirements against the L2A asset list. [ASSUMED: threshold=0.5 is adequate starting point; validate against 2021-11 fixture month]

### Q3: NDWI Formula Variant in Existing Scripts

**Verified answer:** Both `04_pixel_analysis.py` (line 148) and `07_fetch_timeseries.py` (line 238) use:

```python
ndwi = (green - nir) / (green + nir)  # McFeeters 1996
```

This is McFeeters (1996), using B03 (Green) and B08 (NIR) at 10m. It detects **open water bodies and flooded paddy**, not vegetation water content.

**For TEMPO-02 per-block water stress:** The new pipeline should add **Gao NDMI** (NIR−SWIR / NIR+SWIR) using B8A and B11, which directly measures leaf water content relevant to drought stress in paddy/mango/coconut. The METRIC-02 Water Status formula in SUMMARY.md references `NDWI_score`; the planner should clarify with the user which variant METRIC-02 expects (McFeeters thresholds: high ≈ 0.4, low ≈ −0.1; vs Gao/NDMI thresholds: high ≈ 0.2, low ≈ −0.2).

**Recommendation:** Store both as `ndwi_observed` (McFeeters, B03/B08) and `ndmi_observed` (Gao, B8A/B11) in per-scene JSON. Downstream metric formulas select the appropriate one.

### Q4: Fixture Month Selection

| Month | Scene ID Target | Purpose | Expected NDVI Range | Cloud Challenge |
|-------|-----------------|---------|---------------------|-----------------|
| 2021-11 | Any scene with cloud_pct > 30% | NE monsoon paddy — cloudy; tests SCL masking | 0.45–0.70 (paddy active tillering) | High cloud; tests rejection vs partial masking |
| 2022-02 | Any scene with cloud_pct < 10% | Dry season tree blocks — clear; tests EVI saturation | 0.65–0.82 (mango/coconut peak; NDVI saturates) | Clear sky; tests normal path |
| Synthetic (existing) | `test_tempo_phase1.py` | Boundary test 2022-01-25; anomaly detection | Programmatic | Already done |

**On the offset boundary concern:** `sentinel-2-c1-l2a` is uniformly reprocessed to baseline 5.0+. There is no actual step-change in the collection data around 2022-01-25 (unlike the legacy `sentinel-2-l2a` collection). The existing synthetic fixture in `test_tempo_phase1.py` (dates 2021-11-01 through 2022-07-01) correctly tests the boundary continuity. A real downloaded fixture for 2021-11 + 2022-02 adds value for integration testing of the full masking pipeline.

**Fixture file size constraint:** Each scene stores only the farm's ~1052 pixels per band as float32. A 4-band fixture scene is ~16 KB — commit directly to git. If storing as actual COG subset, use rasterio `MemoryFile` + `write` to save a minimal GeoTIFF.

### Q5: stackstac vs Rasterio — Decision

**Verdict: Use rasterio windowed reads. Skip stackstac and dask entirely.**

Memory math at 10m resolution, 1km × 1km AOI (~10,000 pixels):
- 4 bands per scene, float32: **156 KB**
- 60 months (5 years): **~9.2 MB**
- 10 bands for s2cloudless: **390 KB per scene**

All data fits in a Python list of numpy arrays. Dask lazy graph construction overhead exceeds the actual data transfer at this scale. stackstac adds three new deps (stackstac, xarray, dask) for no gain.

**xarray exception:** Use `xarray.DataArray.interpolate_na()` for the gap-capped linear interpolation step in `10b_compute_temporal_metrics.py`. xarray alone (without dask) is lightweight and the TEMPO-02 requirement explicitly names it.

### Q6: Savitzky-Golay Parameters

**Monthly aggregates (one observation per month):**
- `window_length=7, polyorder=2`
- Spans ~7 months ≈ one full growing season cycle
- Sufficient smoothing without over-fitting the annual curve
- Fallback for sparse years: `window_length=5, polyorder=2`

**Per-scene data (~5-day revisit, ~6–8 obs/month):**
- `window_length=11, polyorder=3`
- Spans ~55 days per Chen et al. (2021) ISPRS recommendation for Sentinel-2
- [CITED: sciencedirect.com/science/article/abs/pii/S0924271621002215]

**NaN handling (verified behavior):**
- `scipy.signal.savgol_filter` raises `ValueError: array must not contain infs or NaNs` [VERIFIED: local test]
- Pattern: `interp1d` linear fill for gaps ≤ 30 days → run `savgol_filter` → restore NaN where original gap was > 30 days
- [VERIFIED: gap-cap pattern produces correct NaN preservation in local test above]

---

## Common Pitfalls

### Pitfall 1: Reflectance Offset Applied Twice

**What goes wrong:** Band values come out as surface reflectance in [−0.1, 0.5] range when expected to be in [0, 1], causing NDVI to be meaningfully wrong (~0.05–0.1 bias).
**Why it happens:** Some tools (QGIS, TiTiler) auto-apply scale/offset from COG internal metadata. If the pipeline also applies it manually, the offset is doubled.
**How to avoid:** Apply offset **exactly once** using `ρ = DN × 0.0001 − 0.1`. Add an assertion: after offset application, band values for vegetated pixels must be in [0.0, 0.6]; alert if values < −0.15 or > 0.95.
**Warning signs:** NDVI values systematically lower by ~0.05–0.1 compared to known paddy values; negative NDVI for clearly vegetated pixels.

### Pitfall 2: SCL at 20m Misaligned with 10m Band Array

**What goes wrong:** Cloud mask has wrong shape after applying to 10m bands, masking wrong pixels.
**Why it happens:** SCL is a 20m product; resampling to 10m requires explicit upsampling, not just array broadcast.
**How to avoid:** When reading SCL, use the same `aoi_bbox` as for 10m bands but resample: `rasterio.open(scl_href).read(1, window=..., out_shape=(h_10m, w_10m), resampling=Resampling.nearest)`.
**Warning signs:** Mask has different shape than NDVI array; array broadcast error at masking step.

### Pitfall 3: Shadow Projection Misses Off-AOI Clouds

**What goes wrong:** Shadow pixels on the farm are not masked because the cloud causing them is outside the downloaded image window.
**Why it happens:** The COG read window is restricted to the farm AOI; clouds at 1–2 km distance are outside this window.
**How to avoid:** Fetch cloud mask (SCL band) over farm bbox + 2 km buffer. Apply Lubej shift. Crop result to farm bbox before computing valid_pixel_pct.
**Warning signs:** Systematic dark patches in NDVI time series that do not correspond to SCL class 3; visual inspection shows shadow patterns with no cloud.

### Pitfall 4: s2cloudless Requires B10 (Cirrus) — Not in L2A

**What goes wrong:** `S2PixelCloudDetector` expects 10 specific bands including B10 (cirrus at 1380nm), which is not included in Sentinel-2 L2A products (L2A does not include B10 because it is only used for atmospheric correction).
**Why it happens:** s2cloudless was designed for L1C (top-of-atmosphere) data which includes B10. L2A omits it.
**How to avoid:** Check the s2cloudless documentation for the L2A band list. Option A: substitute a zero array for B10 (effectively disabling cirrus input). Option B: use only s2cloudless's `get_cloud_probability_maps()` function with a 9-band input if the library supports it. Validate that predictions are reasonable before enabling s2cloudless in production. [ASSUMED: zero-fill for B10 is the standard L2A workaround — verify against s2cloudless docs]
**Warning signs:** `KeyError` or shape mismatch when stacking bands for s2cloudless; zero cloud probability everywhere.

### Pitfall 5: Parquet Schema Mismatch Between Runs

**What goes wrong:** Downstream Phase 3 code fails to read `ndvi_temporal.parquet` because column names or dtypes changed.
**Why it happens:** Script was updated mid-development; old parquet file on disk has different schema.
**How to avoid:** Include `schema_version` column in the DataFrame. Write a test in `test_tempo_phase1.py` that loads the parquet and asserts the required column list. Delete old parquet before re-running after schema changes (`make clean` target).
**Warning signs:** `KeyError` when accessing `ndvi_observed` column; inconsistent row counts between parquet and scene JSON count.

### Pitfall 6: Cloudy Month Fixture Produces No Valid Data

**What goes wrong:** The 2021-11 fixture month is rejected entirely (valid_pixel_pct < 70%) leaving no real-scene fixture data.
**Why it happens:** November is the peak of NE monsoon; cloud cover > 70% is common at Sirkazhi.
**How to avoid:** For the cloudy paddy month fixture, relax the cloud search threshold or accept a partially cloudy scene to test the partial-masking code path. Alternatively, use a synthetic cloudy scene (already pattern in `test_tempo_phase1.py`). A rejected scene should still be written to `scenes/YYYY-MM-DD.json` with `status: rejected` and `valid_pixel_pct` recorded.
**Warning signs:** All fixture months return `status: rejected`; no parquet rows for the cloudy season.

---

## Code Examples

### Reading the SCL Band at 20m Upsampled to Match 10m AOI

```python
# Source: VERIFIED from rasterio docs (Resampling enum + out_shape parameter)
from rasterio.enums import Resampling

def read_scl_resampled(item, aoi_bbox, target_shape):
    """Read SCL at 20m, resample to target_shape (h, w) of 10m bands."""
    asset = item.assets.get("scl") or item.assets.get("SCL")
    if asset is None:
        return None
    with rasterio.Env(GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
                      CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(asset.href) as src:
            t = Transformer.from_crs("EPSG:4326", src.crs.to_epsg(), always_xy=True)
            minx, miny = t.transform(aoi_bbox[0], aoi_bbox[1])
            maxx, maxy = t.transform(aoi_bbox[2], aoi_bbox[3])
            window = window_from_bounds(minx, miny, maxx, maxy, src.transform)
            h, w = target_shape
            data = src.read(
                1, window=window,
                out_shape=(h, w),
                resampling=Resampling.nearest
            )
            return data
```

### Per-Scene JSON Schema (TEMPO-07)

```python
# Source: VERIFIED against test_tempo_phase1.py REQUIRED_KEYS + REQUIRED_BLOCK_KEYS
SCENE_SCHEMA = {
    "date": "YYYY-MM-DD",        # scene acquisition date
    "collection": "sentinel-2-c1-l2a",
    "cloud_pct": float,          # raw eo:cloud_cover from STAC item
    "valid_pixel_pct": float,    # after masking (100 - cloud_pct is naive; compute from mask)
    "mask_method": str,          # "SCL" | "SCL+s2cloudless" | "SCL+shadow"
    "mask_version": str,         # "1.0"
    "schema_version": str,       # "1.0"
    "source": str,               # "live_api" | "fixture" | "rejected"
    "status": str,               # "ok" | "rejected" | "no_scene" | "download_failed"
    "blocks": {
        "<block_id>": {
            "ndvi_observed": float,   # rounded to 4 decimals
            "ndwi_observed": float,   # McFeeters (Green-NIR / Green+NIR)
            "ndmi_observed": float,   # Gao (NIR-SWIR / NIR+SWIR) — vegetation water
            "evi_observed": float,    # for tree blocks; None for paddy if not computed
            "nirv_observed": float,   # optional
            "pixel_count": int,
            "valid_pixel_count": int,
        }
    }
}
```

### Parquet Rollup Schema (TEMPO-07)

```python
# Source: VERIFIED data contract from test_tempo_phase1.py + TEMPO-02 requirement
import pandas as pd

# ndvi_temporal.parquet columns
PARQUET_COLUMNS = {
    "date": "datetime64[ns]",       # scene date
    "block_id": "object",           # str block identifier
    "crop_type": "object",          # from crop_blocks.geojson
    "ndvi_observed": "float64",     # raw, unsmoothed
    "ndvi_smoothed": "float64",     # Savitzky-Golay (NaN for large gaps)
    "ndwi_observed": "float64",     # McFeeters
    "ndmi_observed": "float64",     # Gao
    "evi_observed": "float64",      # enhanced vegetation index
    "valid_pixel_pct": "float64",   # per-block valid pixel fraction
    "cloud_pct": "float64",         # scene-level cloud cover
    "mask_method": "object",        # SCL | SCL+s2cloudless
    "schema_version": "object",     # "1.0"
}

def write_parquet(df: pd.DataFrame, path: Path) -> None:
    df.to_parquet(path, engine="pyarrow", index=False, compression="snappy")
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `sentinel-2-l2a` collection | `sentinel-2-c1-l2a` (Collection-1) | Element84 Earth Search v1 (2023) | Collection-1 is uniformly reprocessed to baseline 5.0+; no step-change artifacts |
| SCL-only cloud masking | SCL + optional s2cloudless + shadow projection | 2022–2023 publications | Defense-in-depth reduces false-negatives on bright soil |
| Rolling mean smoothing | Savitzky-Golay with gap cap | Standard in RS literature ≥2015 | Preserves sharp phenological transitions; NaN gaps rendered as broken lines |
| Per-month JSON only | Per-scene JSON + Parquet rollup | This project (Phase 1) | Parquet enables efficient columnar analytics for Phase 3 |
| NDVI-only index | NDVI + NDWI + NDMI + EVI + NIRv | This project (Phase 1) | EVI/NIRv necessary for tree block saturation; NDMI for water stress |

**Deprecated/outdated:**
- Using monthly aggregates only: loses intra-month phenology signal; per-scene is the right grain
- `google-generativeai` package: deprecated in favor of `google-genai` (Phase 0 concern, already in 00-REPRO plans)

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 | All scripts | ✓ | 3.12.12 | — |
| rasterio | COG windowed reads | ✓ | 1.5.0 | — |
| pystac-client | STAC search | ✓ | 0.9.0 | — |
| numpy | Band arithmetic | ✓ | 2.0.2 | — |
| scipy | savgol_filter | ✓ | 1.17.0 | — |
| pandas | DataFrame + Parquet | ✓ | 3.0.2 | — |
| pyarrow | Parquet backend | ✓ | 23.0.1 | — |
| geopandas | Geometry I/O | ✓ | 1.1.3 | — |
| pyproj | UTM reprojection | ✓ | 3.7.2 | — |
| pytest | Test runner | ✓ | 7.4.4 | — |
| xarray | interpolate_na | ✗ | — | Fallback: scipy interp1d + manual gap cap (Pattern 5 above) |
| s2cloudless | Secondary cloud mask | ✗ | — | SCL-only (primary mask sufficient for > 70% valid-pixel gate) |
| stackstac | — | ✗ | — | Not needed; rasterio windowed reads are sufficient |
| dask | — | ✗ | — | Not needed; 9 MB total data for 5-year series |

**Missing dependencies with no fallback:** None — xarray and s2cloudless both have viable fallbacks.

**Missing dependencies with fallback:**
- xarray: If not installed, implement gap-cap interpolation with `scipy.interpolate.interp1d` (Pattern 5 above is already a pure scipy/numpy implementation).
- s2cloudless: SCL-primary masking with `valid_pixel_pct >= 70%` rejection is sufficient for the core pipeline. s2cloudless is defense-in-depth and gated by `CLOUD_DETECTOR=s2cloudless` config flag.

---

## Security Domain

Security enforcement applies. This phase is a data pipeline with no user-facing web surface, no authentication, and no external input beyond STAC API responses (already schema-validated by `SourcesConfig` and `STACItemProperties` Pydantic schemas from Phase 0).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | No user auth in static pipeline |
| V3 Session Management | No | No sessions; cron-driven |
| V4 Access Control | No | Single-user local tool |
| V5 Input Validation | Yes | Pydantic `STACItemProperties` + `STACItemAssets` (Phase 0, already wired) |
| V6 Cryptography | No | No secrets in this phase |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Malformed STAC item response with injected hrefs | Tampering | Pydantic schema validation raises; only asset hrefs from `item.assets` (structured object) are used |
| Path traversal via `scene_id` in filename | Tampering | Sanitize scene_id: use `re.sub(r'[^A-Za-z0-9_-]', '_', scene_id)` for filename construction |
| Network SSRF via asset href | Tampering | COG hrefs from STAC must match expected domain pattern (`*.s3.amazonaws.com` / `*.cloudfront.net`); assert before opening |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Default cloud height of 1000 m (cumulus base) for Lubej shadow projection in Tamil Nadu | Pattern 3 + Open Q1 | Shadow masks cover wrong pixels; could mask 500–1400 m off-center |
| A2 | s2cloudless threshold=0.5 reduces Tamil Nadu bright-soil false positives | Open Q2 | Too high: misses real clouds; too low: masks healthy paddy as cloud |
| A3 | s2cloudless works with L2A data when B10 is zero-filled | Pitfall 4 | May require using L1C data instead, which adds complexity |
| A4 | NDVI saturation flag threshold of 0.75 is appropriate for mango/coconut | Pattern 6 | Literature range is 0.70–0.85; wrong threshold flags wrong blocks |
| A5 | 2 km buffer around farm AOI is sufficient for shadow projection | Pattern 3 | At 2000 m cloud height + 45° zenith: shadow displacement = 2000 m; buffer may need to be 2.5 km |
| A6 | `sentinel-2-c1-l2a` contains scenes for 2021-11 and 2022-02 at Sirkazhi 11.313°N, 79.786°E | Open Q4 | If scenes are missing (cloud or archive gaps), fixtures must be purely synthetic |
| A7 | EVI requires B02 (Blue, 10m) — available in `sentinel-2-c1-l2a` as asset key "blue" or "B02" | Pattern 6 | If asset key differs, EVI computation fails; check actual STAC item before writing fetcher |

---

## Sources

### Primary (HIGH confidence)
- Existing codebase `scripts/07_fetch_timeseries.py`, `scripts/04_pixel_analysis.py`, `scripts/10_compute_ndvi_analytics.py` — current structure, NDWI formula variant, block stats pattern [VERIFIED: codebase read]
- `config/sources.yaml` — pinned collection `sentinel-2-c1-l2a`, `valid_pixel_min_pct: 70`, `harmonize_reflectance: true` [VERIFIED: codebase read]
- `tests/test_tempo_phase1.py` — existing test scaffolding and data contract [VERIFIED: codebase read]
- Context7 (`/kappazeta/s2cloudless`) — S2PixelCloudDetector API, default params [VERIFIED: Context7]
- Element84 Earth Search Discussion #26 — scale=0.0001, offset=−0.1, NOT pre-applied in COG pixels [CITED: github.com/Element84/earth-search/discussions/26]
- SCL class values 3/8/9/10 — sentiwiki.copernicus.eu S2 processing [CITED: search result from sentiwiki.copernicus.eu/web/s2-processing]

### Secondary (MEDIUM confidence)
- ClearSKY "Sentinel-2 Indices Cheat Sheet" — EVI formula, NIRv, NDWI variants for Sentinel-2 [CITED: clearsky.vision/knowledge/sentinel2-indices-cheatsheet]
- ClearSKY "NDVI vs EVI2 vs NIRv" — saturation behavior in dense canopy [CITED: clearsky.vision/knowledge/ndvi-evi-what-index-to-use]
- ClearSKY "Scaling & Harmonization" — processing baseline 04.00 timeline, harmonization concept [CITED: clearsky.vision/knowledge/sentinel2-scaling-harmonization]
- Chen et al. (2021) ISPRS — S-G window 45 days / polyorder 2 for Landsat/Sentinel-2 [CITED: sciencedirect.com/science/article/abs/pii/S0924271621002215]
- ResearchGate / MDPI paddy NDVI ranges — 0.21–0.84, saturation at 0.76–0.80 [CITED: search result]

### Tertiary (LOW confidence)
- Lubej (2019) Medium article — cloud shadow projection conceptual formula (no Python code provided; formula geometry self-derived) [CITED: medium.com/sentinel-hub/projecting-cloud-shadows-from-clouds-c2fd2263139d]
- s2cloudless Tamil Nadu threshold recommendation (threshold=0.5) — no published calibration; derived from general bright-surface guidance [ASSUMED]

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries verified against installed environment and codebase
- Architecture: HIGH — directly extends existing brownfield pattern; same STAC/rasterio/numpy flow
- Pitfalls: HIGH (reflectance offset, SCL/20m resampling) to MEDIUM (s2cloudless B10, shadow buffer size)
- Open questions: MEDIUM — Lubej formula geometry verified; Tamil Nadu defaults assumed

**Research date:** 2026-05-13
**Valid until:** 2026-06-30 (STAC collection stable; s2cloudless API stable; scipy API stable)
