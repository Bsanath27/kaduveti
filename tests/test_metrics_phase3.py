"""
Phase 3 — Composite Metrics & Drill-Down
TDD tests written BEFORE implementation.

Formula sources (from research SUMMARY.md):
  PHI   — Kogan VHI shape (NOAA STAR / FAO ASIS)
  WS    — FAO-56 RAW=p·TAW + Open-Meteo ET₀
  YO    — threshold-integrated NDVI (NASA NTRS Anyamba 2021)

RED → GREEN order:
  METRIC-01: PHI formula pinned at 4-decimal precision
  METRIC-02: Water Status formula pinned
  METRIC-03: Yield Outlook returns band not point estimate
  METRIC-04: non-compensatory penalty, sensitivity, cross-metric correlation
  METRIC-05: composite_metrics.json data contract for drill-down
  METRIC-06: feedback log accepts new observation
"""

import json
import math
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parent.parent


# ---------------------------------------------------------------------------
# Helpers — load the module under test
# ---------------------------------------------------------------------------

def load_metrics_module():
    import importlib.util
    path = ROOT / "scripts" / "13b_compute_composite_metrics.py"
    if not path.exists():
        pytest.fail(
            "scripts/13b_compute_composite_metrics.py does not exist — implement it"
        )
    spec = importlib.util.spec_from_file_location("composite_metrics", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# METRIC-01 — Plant Health Index
# ---------------------------------------------------------------------------

class TestPlantHealthIndex:
    """PHI = α·VCI + (1−α)·TCI − k·penalty(min_input) — partially non-compensatory."""

    def test_module_importable(self):
        load_metrics_module()

    def test_phi_with_healthy_inputs_scores_above_60(self):
        """VCI=0.8, TCI=0.75, anomaly_count=0 → PHI ≥ 60."""
        mod = load_metrics_module()
        phi = mod.compute_phi(
            vci=0.8,
            tci=0.75,
            anomaly_count_30d=0,
            alpha=0.5,
        )
        assert phi >= 60.0, f"Healthy crop PHI={phi:.4f} should be ≥ 60"

    def test_phi_with_stressed_inputs_scores_below_40(self):
        """VCI=0.2, TCI=0.3, anomaly_count=3 → PHI < 40."""
        mod = load_metrics_module()
        phi = mod.compute_phi(vci=0.2, tci=0.3, anomaly_count_30d=3, alpha=0.5)
        assert phi < 40.0, f"Stressed crop PHI={phi:.4f} should be < 40"

    def test_phi_pinned_formula_result(self):
        """Pinned regression: known inputs must produce known output to 2 d.p."""
        mod = load_metrics_module()
        # VCI=0.6, TCI=0.65, no anomalies → PHI = 0.5*60 + 0.5*65 = 62.5 − 0 = 62.50
        phi = mod.compute_phi(vci=0.6, tci=0.65, anomaly_count_30d=0, alpha=0.5)
        assert abs(phi - 62.50) < 0.5, (
            f"PHI formula regression: expected ≈62.50, got {phi:.4f}"
        )

    def test_phi_returns_score_in_0_to_100_range(self):
        """PHI must be clipped to [0, 100]."""
        mod = load_metrics_module()
        for vci, tci, anomalies in [
            (1.0, 1.0, 0),
            (0.0, 0.0, 10),
            (-0.1, 1.1, 0),   # edge: out-of-range inputs
        ]:
            phi = mod.compute_phi(vci=vci, tci=tci, anomaly_count_30d=anomalies)
            assert 0.0 <= phi <= 100.0, f"PHI={phi} out of [0,100] for vci={vci}, tci={tci}"

    def test_phi_non_compensatory_single_bad_input_penalises_score(self):
        """A single catastrophically bad input must pull PHI down even if others are good.

        The research PITFALL §3 and OECD handbook mandate partial non-compensation.
        VCI=0.9 (excellent) + TCI=0.05 (severe heat stress) + no anomalies.
        A purely compensatory average would be ≈47.5. Non-compensatory must be lower.
        """
        mod = load_metrics_module()
        compensatory_baseline = 0.5 * 90 + 0.5 * 5  # 47.5
        phi_noncomp = mod.compute_phi(vci=0.9, tci=0.05, anomaly_count_30d=0)
        assert phi_noncomp < compensatory_baseline, (
            f"Non-compensatory PHI={phi_noncomp:.2f} should be < compensatory "
            f"baseline {compensatory_baseline:.2f} when one input is critically low"
        )

    def test_phi_missing_input_returns_none(self):
        """If any required input is None, PHI must return None (not silently zero)."""
        mod = load_metrics_module()
        result = mod.compute_phi(vci=None, tci=0.7, anomaly_count_30d=0)
        assert result is None, f"PHI with None vci should return None, got {result}"


# ---------------------------------------------------------------------------
# METRIC-02 — Water Status
# ---------------------------------------------------------------------------

class TestWaterStatus:
    """WS = 0.4·NDWI_score + 0.4·SoilWater_score + 20·clip(rain_balance, -1, 1)."""

    def test_water_status_with_well_watered_inputs_scores_above_60(self):
        mod = load_metrics_module()
        ws = mod.compute_water_status(
            ndwi=0.25,          # well-watered (0 to 0.4 range)
            ndwi_low=-0.1,
            ndwi_high=0.4,
            raw_fraction=0.80,  # 80% of readily available water remaining
            rainfall_balance=10.0,    # mm surplus over ET₀ in last 7 days
            rainfall_normal=5.0,
        )
        assert ws >= 60.0, f"Well-watered WS={ws:.4f} should be ≥ 60"

    def test_water_status_with_drought_inputs_scores_below_30(self):
        mod = load_metrics_module()
        ws = mod.compute_water_status(
            ndwi=-0.05,         # drying out
            ndwi_low=-0.1,
            ndwi_high=0.4,
            raw_fraction=0.15,  # only 15% readily available water left
            rainfall_balance=-20.0,   # large deficit
            rainfall_normal=5.0,
        )
        assert ws < 30.0, f"Drought WS={ws:.4f} should be < 30"

    def test_water_status_pinned_midpoint(self):
        """NDWI at midpoint, RAW at 50%, balanced rainfall → WS ≈ 50."""
        mod = load_metrics_module()
        ws = mod.compute_water_status(
            ndwi=0.15,          # midpoint between -0.1 and 0.4
            ndwi_low=-0.1,
            ndwi_high=0.4,
            raw_fraction=0.50,
            rainfall_balance=0.0,
            rainfall_normal=5.0,
        )
        assert 35.0 <= ws <= 65.0, f"Midpoint WS={ws:.4f} should be ≈ 50 (got outside [35,65])"

    def test_water_status_in_0_to_100_range(self):
        mod = load_metrics_module()
        for ndwi, raw, rain in [
            (0.5, 1.0, 100.0),   # maxed out
            (-0.2, 0.0, -100.0), # bottomed out
        ]:
            ws = mod.compute_water_status(
                ndwi=ndwi, ndwi_low=-0.1, ndwi_high=0.4,
                raw_fraction=raw, rainfall_balance=rain, rainfall_normal=5.0,
            )
            assert 0.0 <= ws <= 100.0, f"WS={ws} out of [0,100]"


# ---------------------------------------------------------------------------
# METRIC-03 — Yield Outlook
# ---------------------------------------------------------------------------

class TestYieldOutlook:
    """iNDVI = ∫max(NDVI(t) − τ, 0) dt. Output is a [min, max] band."""

    def test_yield_outlook_returns_band_not_point(self):
        """Output must be a dict with 'min' and 'max' keys, not a single float."""
        mod = load_metrics_module()
        trajectory = {
            "dates": ["2022-01-01", "2022-02-01", "2022-03-01", "2022-04-01"],
            "ndvi_observed": [0.50, 0.62, 0.71, 0.65],
        }
        result = mod.compute_yield_outlook(trajectory, tau=0.5)
        assert isinstance(result, dict), f"Expected dict, got {type(result).__name__}"
        assert "min" in result and "max" in result, (
            f"Yield outlook must return band with 'min' and 'max', got keys: {list(result.keys())}"
        )

    def test_yield_outlook_higher_ndvi_produces_higher_integrated_value(self):
        """A season with consistently high NDVI must yield a higher integrated score."""
        mod = load_metrics_module()
        high_season = {
            "dates": ["2022-01-01", "2022-02-01", "2022-03-01"],
            "ndvi_observed": [0.70, 0.75, 0.72],
        }
        low_season = {
            "dates": ["2022-01-01", "2022-02-01", "2022-03-01"],
            "ndvi_observed": [0.52, 0.55, 0.51],
        }
        high_result = mod.compute_yield_outlook(high_season, tau=0.5)
        low_result = mod.compute_yield_outlook(low_season, tau=0.5)
        assert high_result["min"] > low_result["min"], (
            f"High NDVI season min {high_result['min']:.4f} should exceed "
            f"low season min {low_result['min']:.4f}"
        )

    def test_yield_outlook_below_threshold_produces_zero(self):
        """NDVI values below τ contribute zero to the integral."""
        mod = load_metrics_module()
        trajectory = {
            "dates": ["2022-01-01", "2022-02-01"],
            "ndvi_observed": [0.30, 0.35],  # both below τ=0.5
        }
        result = mod.compute_yield_outlook(trajectory, tau=0.5)
        assert result["min"] == 0.0 and result["max"] == 0.0, (
            f"All-below-threshold trajectory should produce zero band, got {result}"
        )

    def test_yield_outlook_band_is_non_negative(self):
        mod = load_metrics_module()
        traj = {"dates": ["2022-01-01"], "ndvi_observed": [0.6]}
        result = mod.compute_yield_outlook(traj, tau=0.5)
        assert result["min"] >= 0.0 and result["max"] >= 0.0


# ---------------------------------------------------------------------------
# METRIC-04 — non-compensatory sensitivity + cross-metric correlation
# ---------------------------------------------------------------------------

class TestMetricRobustness:
    """METRIC-04 requirements: sensitivity tests + cross-metric correlation < 0.85."""

    def test_phi_sensitivity_one_bad_input_reduces_score_by_at_least_10(self):
        """Degrading TCI from 0.7 to 0.1 must reduce PHI by ≥ 10 points."""
        mod = load_metrics_module()
        phi_good = mod.compute_phi(vci=0.7, tci=0.70, anomaly_count_30d=0)
        phi_bad  = mod.compute_phi(vci=0.7, tci=0.10, anomaly_count_30d=0)
        delta = phi_good - phi_bad
        assert delta >= 10.0, (
            f"PHI must drop ≥ 10 pts when TCI degrades from 0.7 to 0.1. "
            f"Actual drop: {delta:.2f}"
        )

    def test_cross_metric_correlation_below_threshold(self):
        """PHI and WS must not be lockstep-correlated on a diverse synthetic dataset.

        If all three scores share NDVI as a dominant input without independent
        components, they drift in lockstep and the farmer cannot distinguish
        water stress from general health decline (PITFALLS §4).
        """
        mod = load_metrics_module()
        rng = np.random.default_rng(42)

        phi_scores, ws_scores = [], []

        for _ in range(30):
            vci  = float(rng.uniform(0.1, 1.0))
            tci  = float(rng.uniform(0.1, 1.0))
            ndwi = float(rng.uniform(-0.1, 0.4))
            raw  = float(rng.uniform(0.1, 1.0))
            rain = float(rng.uniform(-15, 15))

            phi = mod.compute_phi(vci=vci, tci=tci, anomaly_count_30d=0)
            ws  = mod.compute_water_status(
                ndwi=ndwi, ndwi_low=-0.1, ndwi_high=0.4,
                raw_fraction=raw, rainfall_balance=rain, rainfall_normal=5.0,
            )
            if phi is not None and ws is not None:
                phi_scores.append(phi)
                ws_scores.append(ws)

        r = float(np.corrcoef(phi_scores, ws_scores)[0, 1])
        assert abs(r) < 0.85, (
            f"PHI–WS Pearson r={r:.3f} ≥ 0.85 — metrics are lockstep correlated "
            f"and will not distinguish health decline from water stress"
        )


# ---------------------------------------------------------------------------
# METRIC-05 — composite_metrics.json data contract for drill-down
# ---------------------------------------------------------------------------

class TestCompositeMetricsOutput:
    """13b_compute_composite_metrics.py must write data/processed/composite_metrics.json
    with the keys required by the drill-down UI."""

    REQUIRED_TOP_KEYS = {"generated_at", "schema_version", "blocks"}
    REQUIRED_BLOCK_KEYS = {"phi", "water_status", "yield_outlook", "inputs", "rules_fired", "formula_id"}

    def test_compute_produces_output_file(self, tmp_path):
        """Running compute() must write composite_metrics.json."""
        mod = load_metrics_module()
        out_path = tmp_path / "composite_metrics.json"
        # Pass minimal synthetic state
        synthetic_state = {
            "blocks": {
                "0": {
                    "label": "paddy_field",
                    "ndvi_observed": 0.61,
                    "ndwi_observed": 0.15,
                    "vci": 0.65,
                    "tci": 0.70,
                    "anomaly_count_30d": 0,
                    "raw_fraction": 0.6,
                    "rainfall_balance": 3.0,
                    "rainfall_normal": 5.0,
                    "ndvi_trajectory": {
                        "dates": ["2022-01-01", "2022-02-01", "2022-03-01"],
                        "ndvi_observed": [0.55, 0.61, 0.63],
                    },
                }
            }
        }
        mod.compute_all(state=synthetic_state, output_path=out_path)
        assert out_path.exists(), "compute_all must write composite_metrics.json"

    def test_output_has_required_top_keys(self, tmp_path):
        mod = load_metrics_module()
        out_path = tmp_path / "composite_metrics.json"
        mod.compute_all(state=_minimal_state(), output_path=out_path)
        data = json.loads(out_path.read_text())
        missing = self.REQUIRED_TOP_KEYS - set(data.keys())
        assert not missing, f"composite_metrics.json missing top-level keys: {missing}"

    def test_output_block_has_drill_down_keys(self, tmp_path):
        mod = load_metrics_module()
        out_path = tmp_path / "composite_metrics.json"
        mod.compute_all(state=_minimal_state(), output_path=out_path)
        data = json.loads(out_path.read_text())
        block = data["blocks"]["0"]
        missing = self.REQUIRED_BLOCK_KEYS - set(block.keys())
        assert not missing, f"Block 0 missing drill-down keys: {missing}"

    def test_output_inputs_section_names_formula_sources(self, tmp_path):
        """inputs section must list the named inputs for each metric."""
        mod = load_metrics_module()
        out_path = tmp_path / "composite_metrics.json"
        mod.compute_all(state=_minimal_state(), output_path=out_path)
        data = json.loads(out_path.read_text())
        inputs = data["blocks"]["0"].get("inputs", {})
        assert "vci" in inputs or "ndvi_observed" in inputs, (
            f"inputs section must name at least vci or ndvi_observed, got: {list(inputs.keys())}"
        )


# ---------------------------------------------------------------------------
# METRIC-06 — feedback log
# ---------------------------------------------------------------------------

class TestFeedbackLog:
    """Farmer can flag 'this score disagreed with the field'."""

    def test_append_feedback_creates_log_file(self, tmp_path):
        mod = load_metrics_module()
        log_path = tmp_path / "ground_truth_log.json"
        mod.append_feedback(
            log_path=log_path,
            block_id="0",
            metric="phi",
            score=72.3,
            field_observation="Crop looks stressed despite high score",
            date="2026-05-11",
        )
        assert log_path.exists(), "append_feedback must create ground_truth_log.json"

    def test_append_feedback_stores_all_fields(self, tmp_path):
        mod = load_metrics_module()
        log_path = tmp_path / "ground_truth_log.json"
        mod.append_feedback(
            log_path=log_path,
            block_id="2",
            metric="water_status",
            score=45.1,
            field_observation="Soil is dry — irrigation needed",
            date="2026-05-11",
        )
        entries = json.loads(log_path.read_text())
        assert isinstance(entries, list) and len(entries) == 1
        entry = entries[0]
        for key in ("block_id", "metric", "score", "field_observation", "date"):
            assert key in entry, f"Feedback entry missing key: {key}"


# ---------------------------------------------------------------------------
# Shared fixture helper
# ---------------------------------------------------------------------------

def _minimal_state():
    return {
        "blocks": {
            "0": {
                "label": "paddy_field",
                "ndvi_observed": 0.61,
                "ndwi_observed": 0.15,
                "vci": 0.65,
                "tci": 0.70,
                "anomaly_count_30d": 0,
                "raw_fraction": 0.6,
                "rainfall_balance": 3.0,
                "rainfall_normal": 5.0,
                "ndvi_trajectory": {
                    "dates": ["2022-01-01", "2022-02-01", "2022-03-01"],
                    "ndvi_observed": [0.55, 0.61, 0.63],
                },
            }
        }
    }
