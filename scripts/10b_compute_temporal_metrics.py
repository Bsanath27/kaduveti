"""
TEMPO-02..03..06: Temporal metrics from per-scene Sentinel-2 JSON cache.

Reads: data/processed/scenes/YYYY-MM-DD.json (written by 07b_fetch_temporal_s2.py)
Writes: data/processed/ndvi_temporal.parquet (columnar analytical roll-up)
        data/processed/trajectories.json (per-block time-series with anomalies)
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"

# Crop labels → primary vegetation index (TEMPO-06)
_CROP_INDEX_MAP: dict[str, str] = {
    "homestead": "evi",      # mango + coconut — NDVI saturates at LAI≳3-4
    "temple": "evi",         # likely tree crops too
    "paddy_field": "ndvi",   # paddy — NDVI is appropriate
    "unknown": "ndvi",       # default
}

# Anomaly detection: z-score threshold
_ANOMALY_ZSCORE_THRESHOLD = 1.5


def get_primary_index(block_label: str) -> str:
    """Return the primary vegetation index for a crop type (TEMPO-06).

    Tree blocks (mango, coconut, casuarina) use EVI because NDVI saturates
    at LAI > 3–4 and flattens at ~0.85 year-round for these species.
    Paddy and unclassified blocks use NDVI.
    """
    return _CROP_INDEX_MAP.get(block_label.lower(), "ndvi")


def build_trajectory(scenes: list[dict], block_id: str) -> dict:
    """Build a time-ordered trajectory dict for one block from per-scene JSONs.

    Returns:
        {
          "block_id": str,
          "dates": [...],
          "ndvi_observed": [...],   # raw (rule engine reads this)
          "ndwi_observed": [...],
          "evi_observed": [...],
          "ndvi_smoothed": [...],   # Savitzky-Golay, visualization only
          "has_gap_over_30d": bool,
        }
    """
    sorted_scenes = sorted(scenes, key=lambda s: s["date"])

    dates: list[str] = []
    ndvi_obs: list[float | None] = []
    ndwi_obs: list[float | None] = []
    evi_obs: list[float | None] = []

    for scene in sorted_scenes:
        block = scene.get("blocks", {}).get(str(block_id))
        if block is None:
            continue
        dates.append(scene["date"])
        ndvi_obs.append(block.get("ndvi_observed"))
        ndwi_obs.append(block.get("ndwi_observed"))
        evi_obs.append(block.get("evi_observed"))

    # Gap detection (TEMPO-02: refuse to fill gaps > 30 days)
    has_gap = False
    if len(dates) >= 2:
        for i in range(1, len(dates)):
            d1 = datetime.strptime(dates[i - 1], "%Y-%m-%d")
            d2 = datetime.strptime(dates[i], "%Y-%m-%d")
            if (d2 - d1).days > 30:
                has_gap = True
                break

    # Savitzky-Golay smoothing for *visualization only*
    # Rule engine MUST read ndvi_observed, never ndvi_smoothed
    ndvi_smoothed = _savgol_smooth(ndvi_obs)

    return {
        "block_id": block_id,
        "dates": dates,
        "ndvi_observed": ndvi_obs,
        "ndwi_observed": ndwi_obs,
        "evi_observed": evi_obs,
        "ndvi_smoothed": ndvi_smoothed,
        "has_gap_over_30d": has_gap,
    }


def detect_anomalies(trajectory: dict, window_days: int = 30) -> list[dict]:
    """Flag observations that deviate significantly from the trailing mean.

    Uses a simple z-score approach: anomaly if (value - mean) / std > threshold.
    Only uses ndvi_observed (never smoothed) per PITFALLS §5.

    Returns list of {"date": ..., "value": ..., "zscore": ..., "severity": ...}
    """
    dates = trajectory["dates"]
    values = trajectory["ndvi_observed"]

    if len(values) < 3:
        return []

    arr = np.array([v if v is not None else np.nan for v in values])
    mean = np.nanmean(arr)
    std = np.nanstd(arr)

    if std < 1e-6:
        return []

    anomalies = []
    for i, (date, val) in enumerate(zip(dates, values)):
        if val is None:
            continue
        zscore = (mean - val) / std  # positive = below-mean = drought/stress
        if abs(zscore) >= _ANOMALY_ZSCORE_THRESHOLD:
            severity = "HIGH" if abs(zscore) >= 2.5 else "MEDIUM"
            anomalies.append({
                "date": date,
                "value": round(val, 4),
                "zscore": round(float(zscore), 3),
                "severity": severity,
                "type": "low_ndvi" if zscore > 0 else "high_ndvi",
            })

    return anomalies


def _savgol_smooth(values: list[float | None], window: int = 5, poly: int = 2) -> list[float | None]:
    """Savitzky-Golay smoothing, preserving None gaps.

    Window shrinks gracefully for short series. Returns None for positions
    where the original value was None.
    """
    try:
        from scipy.signal import savgol_filter
    except ImportError:
        return values  # scipy not available — return raw

    arr = np.array([v if v is not None else np.nan for v in values], dtype=float)
    n = len(arr)
    if n < 3:
        return values

    # Window must be odd and <= n
    actual_window = min(window, n)
    if actual_window % 2 == 0:
        actual_window -= 1
    actual_window = max(actual_window, 3)
    actual_poly = min(poly, actual_window - 1)

    # Only smooth non-nan runs
    mask = ~np.isnan(arr)
    smoothed = arr.copy()
    if mask.sum() >= actual_window:
        temp = arr.copy()
        # Fill NaN with linear interpolation for smoothing pass only
        nans = np.isnan(temp)
        x = np.arange(len(temp))
        temp[nans] = np.interp(x[nans], x[~nans], temp[~nans])
        smoothed = savgol_filter(temp, actual_window, actual_poly)
        smoothed[nans] = np.nan

    return [None if np.isnan(v) else round(float(v), 4) for v in smoothed]
