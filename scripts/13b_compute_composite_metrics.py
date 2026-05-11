"""
METRIC-01..06: Composite agronomic metrics with explainable drill-down.

Formulas (sources in metrics/*.yaml):
  PHI         — Kogan VHI shape (NOAA STAR / FAO ASIS), partially non-compensatory
  Water Status — FAO-56 RAW=p·TAW + Open-Meteo ET₀ + NDWI
  Yield Outlook — threshold-integrated NDVI band (NASA NTRS Anyamba 2021)

CRITICAL design invariants (PITFALLS §3, OECD handbook):
  - Partially non-compensatory: a single critically low input pulls the score
    down even when all others are good. Formula: score_base − k·max(0, crit_threshold − min(inputs))
  - Rule engine reads ndvi_observed (raw), never ndvi_smoothed
  - Output is Python float, JSON-serialisable, rounded to 4 decimal places
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

ROOT = Path(__file__).parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"

# Non-compensatory penalty weight (per OECD handbook recommendation)
_PENALTY_K = 15.0
# Critical threshold below which the penalty activates (normalised 0-1)
_CRITICAL_THRESHOLD = 0.30

SCHEMA_VERSION = "1.0"


# ---------------------------------------------------------------------------
# METRIC-01 — Plant Health Index
# ---------------------------------------------------------------------------

def compute_phi(
    vci: Optional[float],
    tci: Optional[float],
    anomaly_count_30d: int = 0,
    alpha: float = 0.5,
) -> Optional[float]:
    """Compute Plant Health Index using Kogan VHI shape.

    PHI = α·VCI_pct + (1−α)·TCI_pct − k·max(0, crit − min(VCI, TCI)) − 2·anomaly_count
    clipped to [0, 100].

    Args:
        vci: Vegetation Condition Index [0-1]
        tci: Temperature Condition Index [0-1]
        anomaly_count_30d: number of anomaly events in last 30 days
        alpha: weight for VCI vs TCI (default 0.5, per FAO ASIS)

    Returns None if any required input is None.
    """
    if vci is None or tci is None:
        return None

    # Convert to 0-100 percentage scale (matches Kogan 1995 VHI scale)
    vci_pct = float(np.clip(vci, 0.0, 1.0)) * 100.0
    tci_pct = float(np.clip(tci, 0.0, 1.0)) * 100.0

    # Base score (Kogan VHI formula)
    base = alpha * vci_pct + (1.0 - alpha) * tci_pct

    # Partially non-compensatory penalty (OECD handbook / PITFALLS §3)
    min_input = min(float(np.clip(vci, 0.0, 1.0)), float(np.clip(tci, 0.0, 1.0)))
    penalty = _PENALTY_K * max(0.0, _CRITICAL_THRESHOLD - min_input)

    # Anomaly surcharge (each 30d anomaly reduces score)
    anomaly_penalty = 2.0 * max(0, int(anomaly_count_30d))

    phi = base - penalty - anomaly_penalty
    return round(float(np.clip(phi, 0.0, 100.0)), 4)


# ---------------------------------------------------------------------------
# METRIC-02 — Water Status
# ---------------------------------------------------------------------------

def compute_water_status(
    ndwi: float,
    ndwi_low: float,
    ndwi_high: float,
    raw_fraction: float,
    rainfall_balance: float,
    rainfall_normal: float,
) -> float:
    """Compute Water Status per block.

    WS = 0.4·NDWI_score + 0.4·SoilWater_score + 20·clip(rain_balance/rain_normal, -1, 1)
    clipped to [0, 100].

    Args:
        ndwi: observed NDWI value
        ndwi_low/high: NDWI range thresholds for the block crop type
        raw_fraction: RAW/TAW ratio (0=wilting, 1=field capacity) — FAO-56
        rainfall_balance: 7-day (rainfall − ET₀·Kc) in mm
        rainfall_normal: long-term 7-day normal rainfall for this month
    """
    # NDWI score: normalise to 0-100
    denom = ndwi_high - ndwi_low
    if denom < 1e-6:
        ndwi_score = 50.0
    else:
        ndwi_score = float(np.clip((ndwi - ndwi_low) / denom, 0.0, 1.0)) * 100.0

    # Soil water score: 0-100 from RAW fraction (FAO-56)
    soil_score = float(np.clip(raw_fraction, 0.0, 1.0)) * 100.0

    # Rainfall balance: normalised contribution (-20 to +20 pts)
    if rainfall_normal < 1e-6:
        rain_component = 0.0
    else:
        rain_component = 20.0 * float(np.clip(rainfall_balance / rainfall_normal, -1.0, 1.0))

    ws = 0.4 * ndwi_score + 0.4 * soil_score + rain_component
    return round(float(np.clip(ws, 0.0, 100.0)), 4)


# ---------------------------------------------------------------------------
# METRIC-03 — Yield Outlook
# ---------------------------------------------------------------------------

def compute_yield_outlook(
    trajectory: dict,
    tau: float = 0.5,
    tau_uncertainty: float = 0.03,
) -> dict:
    """Compute threshold-integrated NDVI as a [min, max] confidence band.

    iNDVI = ∫ max(NDVI(t) − τ, 0) dt  (trapezoidal integration)
    Returns a band by varying τ ± tau_uncertainty so output is honest.

    Source: NASA NTRS Anyamba 2021 accumulated NDVI; MDPI 2013 SOS threshold.
    """
    ndvi_values = trajectory.get("ndvi_observed", [])
    if not ndvi_values:
        return {"min": 0.0, "max": 0.0, "tau": tau, "unit": "day-NDVI"}

    arr = np.array([v if v is not None else 0.0 for v in ndvi_values], dtype=float)
    n = len(arr)

    def integrate(threshold: float) -> float:
        excess = np.maximum(arr - threshold, 0.0)
        if n == 1:
            return float(excess[0])
        # Trapezoidal rule: assume 1 time-unit between scenes
        return float(np.trapezoid(excess))

    i_low  = integrate(tau + tau_uncertainty)
    i_high = integrate(tau - tau_uncertainty)

    return {
        "min": round(max(0.0, i_low), 4),
        "max": round(max(0.0, i_high), 4),
        "tau": tau,
        "unit": "day-NDVI",
    }


# ---------------------------------------------------------------------------
# METRIC-05 — compute_all: write composite_metrics.json
# ---------------------------------------------------------------------------

def compute_all(
    state: Optional[dict] = None,
    output_path: Optional[Path] = None,
) -> dict:
    """Compute all composite metrics for every block in state.

    Args:
        state: dict with "blocks" keyed by block_id. If None, loads from disk.
        output_path: where to write JSON. Defaults to data/processed/composite_metrics.json.

    Returns the composite metrics dict.
    """
    if state is None:
        state_path = PROCESSED_DIR / "env_profile.json"
        state = json.loads(state_path.read_text()) if state_path.exists() else {}

    if output_path is None:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        output_path = PROCESSED_DIR / "composite_metrics.json"

    blocks_out: dict = {}
    blocks_in = state.get("blocks", {})

    for block_id, block in blocks_in.items():
        vci  = block.get("vci")
        tci  = block.get("tci")
        ndwi = block.get("ndwi_observed", 0.0)
        raw  = block.get("raw_fraction", 0.5)
        rain = block.get("rainfall_balance", 0.0)
        norm = block.get("rainfall_normal", 5.0)
        anomalies = block.get("anomaly_count_30d", 0)
        trajectory = block.get("ndvi_trajectory", {"dates": [], "ndvi_observed": []})

        # Provide default VCI/TCI from NDVI if not pre-computed
        if vci is None:
            ndvi = block.get("ndvi_observed")
            vci = float(np.clip((ndvi - 0.2) / 0.6, 0.0, 1.0)) if ndvi is not None else None
        if tci is None:
            tci = vci  # fallback: assume TCI ≈ VCI when LST not available

        phi = compute_phi(vci=vci, tci=tci, anomaly_count_30d=anomalies)
        ws  = compute_water_status(
            ndwi=ndwi, ndwi_low=-0.1, ndwi_high=0.4,
            raw_fraction=raw, rainfall_balance=rain, rainfall_normal=norm,
        )
        yo  = compute_yield_outlook(trajectory)

        blocks_out[str(block_id)] = {
            "phi":           phi,
            "water_status":  ws,
            "yield_outlook": yo,
            "inputs": {
                "vci":               vci,
                "tci":               tci,
                "ndvi_observed":     block.get("ndvi_observed"),
                "ndwi_observed":     block.get("ndwi_observed"),
                "raw_fraction":      raw,
                "rainfall_balance":  rain,
                "anomaly_count_30d": anomalies,
            },
            "rules_fired":  [],   # populated by rules engine in a full pipeline run
            "formula_id": {
                "phi":          "kogan-vhi-v1",
                "water_status": "fao56-ndwi-v1",
                "yield_outlook":"integrated-ndvi-v1",
            },
            "lineage": {
                "computed_at": datetime.now().isoformat(),
                "schema_version": SCHEMA_VERSION,
            },
        }

    result = {
        "generated_at":   datetime.now().isoformat(),
        "schema_version": SCHEMA_VERSION,
        "blocks":         blocks_out,
    }

    Path(output_path).write_text(json.dumps(result, indent=2))
    return result


# ---------------------------------------------------------------------------
# METRIC-06 — ground-truth feedback log
# ---------------------------------------------------------------------------

def append_feedback(
    log_path: Path,
    block_id: str,
    metric: str,
    score: float,
    field_observation: str,
    date: str,
) -> None:
    """Append a farmer's ground-truth observation to the feedback log (METRIC-06).

    The log is a JSON array. Each entry carries the block, metric, computed score,
    and the farmer's free-text field observation. Used for calibration audits.
    """
    log_path = Path(log_path)
    entries = json.loads(log_path.read_text()) if log_path.exists() else []
    entries.append({
        "block_id":          block_id,
        "metric":            metric,
        "score":             round(float(score), 4),
        "field_observation": field_observation,
        "date":              date,
        "logged_at":         datetime.now().isoformat(),
    })
    log_path.write_text(json.dumps(entries, indent=2))
