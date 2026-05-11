"""
PERF-01: Simplify farm GeoJSON for the dashboard.

Uses Shapely/geopandas (already in requirements) instead of Node mapshaper.
Truncates coordinates to 5 decimal places (~1.1 m precision at equator).
Topology-preserving simplification via Douglas-Peucker.
"""

import json
from pathlib import Path

import geopandas as gpd
from shapely.geometry import mapping

ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TOLERANCE_DEG = 0.00001   # ~1.1 m at the equator; adequate for farm polygons
MAX_DECIMALS = 5


def _truncate_coords(geometry: dict) -> dict:
    """Recursively truncate all coordinate values to MAX_DECIMALS decimal places."""
    geom_type = geometry["type"]
    coords = geometry["coordinates"]

    def truncate(c):
        if isinstance(c[0], (int, float)):
            return [round(c[0], MAX_DECIMALS), round(c[1], MAX_DECIMALS)]
        return [truncate(ring) for ring in c]

    return {"type": geom_type, "coordinates": truncate(coords)}


def simplify() -> Path:
    # Load raw layers
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson")
    crops = gpd.read_file(RAW_DIR / "crop_blocks.geojson")

    # Reproject → simplify → reproject back
    for gdf_name, gdf in [("boundary", boundary), ("crops", crops)]:
        gdf_utm = gdf.to_crs("EPSG:32644")
        gdf["geometry"] = gdf_utm.simplify(TOLERANCE_DEG * 111_000).to_crs("EPSG:4326").geometry

    # Merge into a single FeatureCollection, truncate coordinates
    features = []
    for gdf, layer in [(boundary, "farm_boundary"), (crops, "crop_blocks")]:
        for _, row in gdf.iterrows():
            geom = _truncate_coords(mapping(row.geometry))
            props = {k: v for k, v in row.items() if k != "geometry"}
            props["layer"] = layer
            features.append({"type": "Feature", "geometry": geom, "properties": props})

    fc = {"type": "FeatureCollection", "features": features}
    out = OUT_DIR / "farm_simplified.geojson"
    out.write_text(json.dumps(fc, separators=(",", ":")))
    size_kb = out.stat().st_size / 1024
    print(f"✓ Simplified GeoJSON: {out} ({size_kb:.1f} KB, {len(features)} features)")
    return out


if __name__ == "__main__":
    simplify()
