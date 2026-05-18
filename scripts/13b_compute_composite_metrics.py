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
import yaml

ROOT = Path(__file__).parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
METRICS_DIR = ROOT / "metrics"

SCHEMA_VERSION = "1.0"


# ---------------------------------------------------------------------------
# YAML Formula Loaders
# ---------------------------------------------------------------------------

def load_metric_config(metric_id: str) -> dict:
    """Load YAML formula config for a metric.

    Args:
        metric_id: base filename without .yaml (e.g., 'plant_health_index')

    Returns:
        Parsed YAML dict with version, id, formula, parameters, inputs, outputs.

    Raises:
        FileNotFoundError or yaml.YAMLError if file is missing or invalid.
    """
    path = METRICS_DIR / f"{metric_id}.yaml"
    if not path.exists():
        raise FileNotFoundError(
            f"Metric config not found: {path}\n"
            f"Ensure {metric_id}.yaml exists in {METRICS_DIR}/"
        )
    try:
        with open(path) as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise yaml.YAMLError(
            f"Invalid YAML in {path}:\n{e}"
        ) from e


# Load metric configs at module startup
try:
    phi_config = load_metric_config("plant_health_index")
    water_status_config = load_metric_config("water_status")
    yield_outlook_config = load_metric_config("yield_outlook")
    _CONFIGS_LOADED = True
except (FileNotFoundError, yaml.YAMLError) as e:
    print(f"⚠ Warning: Failed to load metric YAML configs: {e}")
    print("  Using fallback hardcoded parameters (not recommended for production)")
    phi_config = water_status_config = yield_outlook_config = None
    _CONFIGS_LOADED = False


# ---------------------------------------------------------------------------
# METRIC-01 — Plant Health Index
# ---------------------------------------------------------------------------

def compute_phi(
    vci: Optional[float],
    tci: Optional[float],
    anomaly_count_30d: int = 0,
    alpha: Optional[float] = None,
) -> Optional[float]:
    """Compute Plant Health Index using Kogan VHI shape.

    PHI = α·VCI_pct + (1−α)·TCI_pct − k·max(0, crit − min(VCI, TCI)) − 2·anomaly_count
    clipped to [0, 100].

    Parameters are loaded from metrics/plant_health_index.yaml at module startup.

    Args:
        vci: Vegetation Condition Index [0-1]
        tci: Temperature Condition Index [0-1]
        anomaly_count_30d: number of anomaly events in last 30 days
        alpha: override weight for VCI vs TCI (default loads from YAML config)

    Returns None if any required input is None.
    """
    if vci is None or tci is None:
        return None

    # Load parameters from YAML config
    if phi_config is None:
        raise RuntimeError(
            "Metric YAML configs not loaded. Check metrics/ directory and YAML syntax."
        )

    if alpha is None:
        alpha = phi_config["parameters"]["alpha"]["default"]

    k = phi_config["parameters"]["k"]["default"]
    critical_threshold = phi_config["parameters"]["critical_threshold"]["default"]
    anomaly_penalty_per_event = phi_config["parameters"]["anomaly_penalty"]["default"]

    # Convert to 0-100 percentage scale (matches Kogan 1995 VHI scale)
    vci_pct = float(np.clip(vci, 0.0, 1.0)) * 100.0
    tci_pct = float(np.clip(tci, 0.0, 1.0)) * 100.0

    # Base score (Kogan VHI formula)
    base = alpha * vci_pct + (1.0 - alpha) * tci_pct

    # Partially non-compensatory penalty (OECD handbook / PITFALLS §3)
    min_input = min(float(np.clip(vci, 0.0, 1.0)), float(np.clip(tci, 0.0, 1.0)))
    penalty = k * max(0.0, critical_threshold - min_input)

    # Anomaly surcharge (each 30d anomaly reduces score)
    anomaly_penalty = anomaly_penalty_per_event * max(0, int(anomaly_count_30d))

    phi = base - penalty - anomaly_penalty
    return round(float(np.clip(phi, 0.0, 100.0)), 4)


# ---------------------------------------------------------------------------
# METRIC-02 — Water Status
# ---------------------------------------------------------------------------

def compute_water_status(
    ndwi: float,
    raw_fraction: float,
    rainfall_balance: float,
    rainfall_normal: float,
    ndwi_low: Optional[float] = None,
    ndwi_high: Optional[float] = None,
) -> float:
    """Compute Water Status per block.

    WS = 0.4·NDWI_score + 0.4·SoilWater_score + 20·clip(rain_balance/rain_normal, -1, 1)
    clipped to [0, 100].

    Parameters are loaded from metrics/water_status.yaml at module startup.

    Args:
        ndwi: observed NDWI value
        raw_fraction: RAW/TAW ratio (0=wilting, 1=field capacity) — FAO-56
        rainfall_balance: 7-day (rainfall − ET₀·Kc) in mm
        rainfall_normal: long-term 7-day normal rainfall for this month
        ndwi_low/high: override NDWI thresholds (default loads from YAML config)
    """
    # Load parameters from YAML config
    if water_status_config is None:
        raise RuntimeError(
            "Metric YAML configs not loaded. Check metrics/ directory and YAML syntax."
        )

    if ndwi_low is None:
        ndwi_low = water_status_config["parameters"]["ndwi_low"]["default"]
    if ndwi_high is None:
        ndwi_high = water_status_config["parameters"]["ndwi_high"]["default"]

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
    tau: Optional[float] = None,
    tau_uncertainty: Optional[float] = None,
) -> dict:
    """Compute threshold-integrated NDVI as a [min, max] confidence band.

    iNDVI = ∫ max(NDVI(t) − τ, 0) dt  (trapezoidal integration)
    Returns a band by varying τ ± tau_uncertainty so output is honest.

    Parameters are loaded from metrics/yield_outlook.yaml at module startup.

    Source: NASA NTRS Anyamba 2021 accumulated NDVI; MDPI 2013 SOS threshold.

    Args:
        trajectory: dict with 'ndvi_observed' list
        tau: override season-start threshold (default loads from YAML config)
        tau_uncertainty: override uncertainty half-width (default loads from YAML config)
    """
    # Load parameters from YAML config
    if yield_outlook_config is None:
        raise RuntimeError(
            "Metric YAML configs not loaded. Check metrics/ directory and YAML syntax."
        )

    if tau is None:
        tau = yield_outlook_config["parameters"]["tau"]["default"]
    if tau_uncertainty is None:
        tau_uncertainty = yield_outlook_config["parameters"]["tau_uncertainty"]["default"]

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
# Helper: Build baseline envelope for drill-down context
# ---------------------------------------------------------------------------

def _build_baseline_envelope(baseline_monthly: dict, block: dict, raw: float, rainfall_normal: float) -> dict:
    """Construct baseline context for drill-down UI.

    Args:
        baseline_monthly: dict keyed by month (MM) with mean/std/n per month from Phase 1
        block: current block data
        raw: current RAW fraction
        rainfall_normal: long-term normal rainfall for this month

    Returns:
        dict with min/max/median ranges for each metric input, plus RAW/rainfall normal
    """
    # Extract NDVI values from baseline to compute envelope
    ndvi_values = []
    for month_data in baseline_monthly.values():
        if isinstance(month_data, dict) and "mean" in month_data and month_data["mean"] is not None:
            ndvi_values.append(month_data["mean"])

    # Compute min/max/median for VCI envelope (from NDVI range)
    if ndvi_values:
        ndvi_min = round(float(np.min(ndvi_values)), 4)
        ndvi_max = round(float(np.max(ndvi_values)), 4)
        ndvi_median = round(float(np.median(ndvi_values)), 4)

        # Convert NDVI envelope to VCI envelope
        # VCI = (NDVI − 0.2) / 0.6, clipped to [0, 1]
        vci_min = round(float(np.clip((ndvi_min - 0.2) / 0.6, 0.0, 1.0)) * 100, 4)
        vci_max = round(float(np.clip((ndvi_max - 0.2) / 0.6, 0.0, 1.0)) * 100, 4)
        vci_median = round(float(np.clip((ndvi_median - 0.2) / 0.6, 0.0, 1.0)) * 100, 4)
    else:
        vci_min = vci_max = vci_median = None
        ndvi_min = ndvi_max = ndvi_median = None

    # TCI envelope (often same as VCI when LST not available)
    tci_min = vci_min
    tci_max = vci_max
    tci_median = vci_median

    # NDWI envelope (from block data if available, else default)
    ndwi = block.get("ndwi_observed", 0.15)
    ndwi_min = -0.1
    ndwi_max = 0.4

    return {
        "vci_range": {
            "min": vci_min,
            "max": vci_max,
            "median": vci_median,
        },
        "tci_range": {
            "min": tci_min,
            "max": tci_max,
            "median": tci_median,
        },
        "ndvi_range": {
            "min": ndvi_min,
            "max": ndvi_max,
            "median": ndvi_median,
        },
        "ndwi_range": {
            "min": ndwi_min,
            "max": ndwi_max,
        },
        "raw_fraction_threshold": raw,
        "rainfall_normal": rainfall_normal,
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
    # Log config status
    if _CONFIGS_LOADED:
        print("✓ Loaded metrics config: kogan-vhi-v1, fao56-ndwi-v1, integrated-ndvi-v1")
    else:
        raise RuntimeError(
            "Metric YAML configs failed to load. Cannot proceed without formula definitions."
        )

    if state is None:
        state_path = PROCESSED_DIR / "env_profile.json"
        state = json.loads(state_path.read_text()) if state_path.exists() else {}

    if output_path is None:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        output_path = PROCESSED_DIR / "composite_metrics.json"

    # Load Phase 1 baseline envelopes if available
    baselines_by_block: dict = {}
    try:
        ndvi_analytics_path = PROCESSED_DIR / "ndvi_analytics.json"
        if ndvi_analytics_path.exists():
            ndvi_data = json.loads(ndvi_analytics_path.read_text())
            baselines_by_block = ndvi_data.get("seasonal_baseline", {}).get("blocks", {})
            if baselines_by_block:
                print(f"✓ Loaded baseline envelopes for {len(baselines_by_block)} blocks")
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        print("⚠ Could not load Phase 1 baselines; composite_metrics.json will have empty baselines")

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
            ndwi=ndwi,
            raw_fraction=raw, rainfall_balance=rain, rainfall_normal=norm,
        )
        yo  = compute_yield_outlook(trajectory)

        # Construct baseline data from Phase 1 analysis
        baseline_obj = baselines_by_block.get(str(block_id), {})
        baselines_out = _build_baseline_envelope(baseline_obj, block, raw, norm)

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
            "baselines":     baselines_out,
            "rules_fired":   [],   # populated by rules engine in a full pipeline run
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
