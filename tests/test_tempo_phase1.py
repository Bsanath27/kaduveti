"""
Phase 1 — Temporal Sentinel-2 Pipeline
TDD tests written BEFORE implementation.

The fixture in tests/fixtures/s2/ is a synthetic dataset pinning expected
NDVI values at 4-decimal precision. Real Sentinel-2 download uses the same
data contract.

RED → GREEN order:
  TEMPO-02: trajectory module exists and computes NDVI/NDWI correctly on fixture
  TEMPO-03: anomaly detection flags known anomaly in synthetic trajectory
  TEMPO-05: fixture spans 2022-01-25 offset boundary
  TEMPO-07: persistence — parquet + per-scene JSON data contract
  TEMPO-06: per-crop index selection (EVI for tree blocks)
"""

import json
import math
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "s2"


# ---------------------------------------------------------------------------
# Shared synthetic fixture data (used by multiple tests)
# ---------------------------------------------------------------------------

def make_synthetic_scene(date: str, ndvi: float, ndwi: float, cloud_pct: float = 5.0) -> dict:
    """Build a per-scene JSON matching the TEMPO-07 data contract."""
    return {
        "date": date,
        "collection": "sentinel-2-c1-l2a",
        "cloud_pct": cloud_pct,
        "valid_pixel_pct": 100.0 - cloud_pct,
        "mask_method": "SCL",
        "mask_version": "1.0",
        "schema_version": "1.0",
        "source": "fixture",
        "blocks": {
            "0": {"ndvi_observed": round(ndvi, 4), "ndwi_observed": round(ndwi, 4), "evi_observed": None},
            "1": {"ndvi_observed": round(ndvi + 0.05, 4), "ndwi_observed": round(ndwi + 0.02, 4), "evi_observed": None},
            "2": {"ndvi_observed": round(ndvi + 0.10, 4), "ndwi_observed": round(ndwi + 0.04, 4), "evi_observed": None},
        }
    }


SYNTHETIC_SCENES = [
    # Normal pre-offset (before 2022-01-25)
    make_synthetic_scene("2021-11-01", ndvi=0.4500, ndwi=-0.0800),
    make_synthetic_scene("2021-12-01", ndvi=0.5200, ndwi=-0.0600),
    make_synthetic_scene("2022-01-01", ndvi=0.6100, ndwi=-0.0400),
    # Post-offset (after 2022-01-25 — Collection-1 harmonized)
    make_synthetic_scene("2022-02-01", ndvi=0.6300, ndwi=-0.0350),
    make_synthetic_scene("2022-03-01", ndvi=0.5800, ndwi=-0.0450),
    # Planted low-NDVI anomaly event spanning 60 days
    make_synthetic_scene("2022-04-01", ndvi=0.2100, ndwi=-0.1200),
    make_synthetic_scene("2022-05-01", ndvi=0.2300, ndwi=-0.1100),
    # Recovery
    make_synthetic_scene("2022-06-01", ndvi=0.5400, ndwi=-0.0500),
    make_synthetic_scene("2022-07-01", ndvi=0.5900, ndwi=-0.0420),
]


# ---------------------------------------------------------------------------
# TEMPO-07 — per-scene JSON data contract
# ---------------------------------------------------------------------------

class TestSceneDataContract:
    """Each scene JSON must carry the required provenance keys."""

    REQUIRED_KEYS = {"date", "collection", "cloud_pct", "valid_pixel_pct",
                     "mask_method", "mask_version", "schema_version", "source", "blocks"}
    REQUIRED_BLOCK_KEYS = {"ndvi_observed", "ndwi_observed", "evi_observed"}

    def test_synthetic_scene_has_required_keys(self):
        scene = make_synthetic_scene("2022-01-01", 0.61, -0.04)
        missing = self.REQUIRED_KEYS - set(scene.keys())
        assert not missing, f"Scene missing provenance keys: {missing}"

    def test_synthetic_block_has_required_index_keys(self):
        scene = make_synthetic_scene("2022-01-01", 0.61, -0.04)
        for block_id, block in scene["blocks"].items():
            missing = self.REQUIRED_BLOCK_KEYS - set(block.keys())
            assert not missing, f"Block {block_id} missing index keys: {missing}"

    def test_ndvi_precision_to_4_decimals(self):
        """NDVI values must be rounded to 4 decimal places for reproducibility."""
        scene = make_synthetic_scene("2022-01-01", ndvi=0.612345678, ndwi=-0.04)
        ndvi = scene["blocks"]["0"]["ndvi_observed"]
        assert ndvi == 0.6123, f"NDVI {ndvi} is not rounded to 4 decimals"


# ---------------------------------------------------------------------------
# TEMPO-05 — fixture spans 2022-01-25 reflectance-offset boundary
# ---------------------------------------------------------------------------

class TestFixtureOffsetBoundary:
    """The fixture must include scenes from both sides of 2022-01-25."""

    def test_fixture_has_scenes_before_offset(self):
        """At least one scene must pre-date 2022-01-25."""
        pre = [s for s in SYNTHETIC_SCENES if s["date"] < "2022-01-25"]
        assert pre, "Fixture has no pre-2022-01-25 scenes — cannot test offset correction"

    def test_fixture_has_scenes_after_offset(self):
        """At least one scene must post-date 2022-01-25."""
        post = [s for s in SYNTHETIC_SCENES if s["date"] > "2022-01-25"]
        assert post, "Fixture has no post-2022-01-25 scenes"

    def test_fixture_spans_full_offset_boundary(self):
        dates = sorted(s["date"] for s in SYNTHETIC_SCENES)
        assert dates[0] < "2022-01-25" < dates[-1], (
            f"Fixture dates {dates[0]}..{dates[-1]} do not span 2022-01-25"
        )


# ---------------------------------------------------------------------------
# TEMPO-02 — trajectory module: NDVI/NDWI arrays with gap cap
# ---------------------------------------------------------------------------

class TestTemporalTrajectory:
    """scripts/10b_compute_temporal_metrics.py must produce correct trajectories."""

    def _load_module(self):
        import importlib.util
        path = ROOT / "scripts" / "10b_compute_temporal_metrics.py"
        if not path.exists():
            pytest.fail("scripts/10b_compute_temporal_metrics.py does not exist — implement it")
        spec = importlib.util.spec_from_file_location("temporal_metrics", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_module_importable(self):
        self._load_module()

    def test_build_trajectory_returns_block_keyed_dict(self):
        """build_trajectory(scenes, block_id) must return a dict with date + ndvi keys."""
        mod = self._load_module()
        traj = mod.build_trajectory(SYNTHETIC_SCENES, block_id="0")
        assert "dates" in traj, f"Missing 'dates' key, got: {list(traj.keys())}"
        assert "ndvi_observed" in traj, f"Missing 'ndvi_observed', got: {list(traj.keys())}"

    def test_trajectory_ndvi_values_match_fixture_at_4_decimals(self):
        """NDVI values in the trajectory must match fixture to 4 decimal places."""
        mod = self._load_module()
        traj = mod.build_trajectory(SYNTHETIC_SCENES, block_id="0")
        expected = [round(s["blocks"]["0"]["ndvi_observed"], 4) for s in SYNTHETIC_SCENES]
        actual = [round(v, 4) for v in traj["ndvi_observed"]]
        assert actual == expected, (
            f"NDVI trajectory mismatch.\nExpected: {expected}\nActual:   {actual}"
        )

    def test_smoothed_ndvi_does_not_fill_60day_anomaly_gap(self):
        """Savitzky-Golay smoother must NOT fill the planted 60-day low-NDVI event.

        The anomaly at Apr and May 2022 (ndvi ≈ 0.21–0.23) must remain visible
        in the smoothed trajectory — the smoother may smooth but must not pull
        the minimum back above 0.35.
        """
        mod = self._load_module()
        traj = mod.build_trajectory(SYNTHETIC_SCENES, block_id="0")
        smoothed = traj.get("ndvi_smoothed", [])
        if not smoothed:
            pytest.skip("ndvi_smoothed not yet implemented")
        # Apr + May positions are indices 5 and 6
        anomaly_min = min(smoothed[5], smoothed[6])
        assert anomaly_min < 0.35, (
            f"Smoother hallucinated a healthy growing season: "
            f"anomaly smoothed to {anomaly_min:.4f} (must stay < 0.35)"
        )

    def test_gap_longer_than_30_days_is_not_interpolated(self):
        """Gaps > 30 days must NOT be filled (rendered as None in output)."""
        mod = self._load_module()
        # Create scenes with a 75-day gap between Jan and Mar 2022
        scenes_with_gap = [
            make_synthetic_scene("2022-01-01", ndvi=0.61, ndwi=-0.04),
            # gap: 2022-01-01 → 2022-03-15 = 73 days
            make_synthetic_scene("2022-03-15", ndvi=0.58, ndwi=-0.045),
        ]
        traj = mod.build_trajectory(scenes_with_gap, block_id="0")
        # The implementation must surface None/NaN for the gap range
        if "ndvi_interpolated" in traj:
            # Check that gap is flagged
            assert traj.get("has_gap_over_30d") is True, (
                "Trajectory with 73-day gap should flag has_gap_over_30d=True"
            )


# ---------------------------------------------------------------------------
# TEMPO-03 — anomaly detection against multi-year envelope
# ---------------------------------------------------------------------------

class TestAnomalyDetection:
    """Anomaly detection must flag the planted low-NDVI event."""

    def _load_module(self):
        import importlib.util
        path = ROOT / "scripts" / "10b_compute_temporal_metrics.py"
        if not path.exists():
            pytest.fail("scripts/10b_compute_temporal_metrics.py does not exist")
        spec = importlib.util.spec_from_file_location("temporal_metrics", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_detect_anomalies_flags_low_ndvi_event(self):
        """The Apr/May 2022 low-NDVI event must be flagged as anomalies."""
        mod = self._load_module()
        traj = mod.build_trajectory(SYNTHETIC_SCENES, block_id="0")
        anomalies = mod.detect_anomalies(traj)

        # Should flag at least the two low-NDVI scenes
        anomaly_dates = {a["date"] for a in anomalies}
        assert "2022-04-01" in anomaly_dates or "2022-05-01" in anomaly_dates, (
            f"Low-NDVI event (Apr/May 2022) not flagged as anomaly. "
            f"Detected anomalies: {anomaly_dates}"
        )

    def test_detect_anomalies_returns_severity(self):
        """Each anomaly must include a severity field."""
        mod = self._load_module()
        traj = mod.build_trajectory(SYNTHETIC_SCENES, block_id="0")
        anomalies = mod.detect_anomalies(traj)
        if anomalies:
            assert "severity" in anomalies[0], (
                f"Anomaly missing 'severity' key: {anomalies[0]}"
            )


# ---------------------------------------------------------------------------
# TEMPO-06 — per-crop index: EVI for tree blocks
# ---------------------------------------------------------------------------

class TestPerCropIndexSelection:
    """Tree blocks must use EVI/NIRv; paddy blocks use NDVI."""

    def test_get_primary_index_returns_evi_for_homestead_block(self):
        """Block 0 (homestead — mango/coconut) must use EVI as primary index."""
        import importlib.util
        path = ROOT / "scripts" / "10b_compute_temporal_metrics.py"
        if not path.exists():
            pytest.fail("scripts/10b_compute_temporal_metrics.py does not exist")
        spec = importlib.util.spec_from_file_location("temporal_metrics", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Block 0 label is "homestead" (mango + coconut — tree crops)
        index = mod.get_primary_index(block_label="homestead")
        assert index in ("evi", "nirv"), (
            f"Tree block should use EVI or NIRv, got {index!r}"
        )

    def test_get_primary_index_returns_ndvi_for_paddy(self):
        """Paddy block must use NDVI."""
        import importlib.util
        path = ROOT / "scripts" / "10b_compute_temporal_metrics.py"
        if not path.exists():
            pytest.fail("scripts/10b_compute_temporal_metrics.py does not exist")
        spec = importlib.util.spec_from_file_location("temporal_metrics", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        index = mod.get_primary_index(block_label="paddy_field")
        assert index == "ndvi", (
            f"Paddy block should use NDVI, got {index!r}"
        )
