#!/usr/bin/env python3
"""
T-000003: Compute areas and produce GEE-ready unified GeoJSON.
Merges all layers, reprojects to UTM for area calc, returns to EPSG:4326.
"""

import json
from pathlib import Path
from glob import glob

import geopandas as gpd
from shapely.geometry import mapping

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
PROCESSED_DIR = Path(__file__).parent.parent / "data" / "processed"
OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
PROCESSED_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

def main():
    print("\n" + "="*70)
    print("COMPUTING AREAS & GENERATING GEE-READY GEOJSON")
    print("="*70 + "\n")

    # Load all GeoJSON files from raw/
    geojson_files = sorted(glob(str(RAW_DIR / "*.geojson")))
    print(f"Found {len(geojson_files)} layers:")
    for f in geojson_files:
        print(f"  - {Path(f).stem}")

    all_features = []

    for geojson_path in geojson_files:
        layer_name = Path(geojson_path).stem
        print(f"\n[{layer_name}]")

        gdf = gpd.read_file(geojson_path)
        gdf = gdf.set_crs("EPSG:4326")

        # Reproject to UTM for area calculation
        gdf_utm = gdf.to_crs("EPSG:32644")

        # Add area fields
        gdf["area_m2"] = gdf_utm.geometry.area.astype(int)
        gdf["area_ha"] = (gdf["area_m2"] / 10000).round(2)
        gdf["area_acres"] = (gdf["area_ha"] * 2.47105).round(2)
        gdf["layer"] = layer_name

        # Convert back to EPSG:4326 for export
        gdf = gdf.to_crs("EPSG:4326")

        print(f"  Features: {len(gdf)}")
        for idx, row in gdf.iterrows():
            print(f"    {idx}: {row['area_acres']:.2f} acres")

        # Append features to unified list
        for idx, row in gdf.iterrows():
            feature = {
                "type": "Feature",
                "geometry": mapping(row.geometry),
                "properties": {
                    k: (float(v) if isinstance(v, (int, float)) else str(v) if v is not None else "")
                    for k, v in row.to_dict().items()
                    if k != "geometry"
                }
            }
            all_features.append(feature)

    # Create unified FeatureCollection
    unified_gj = {
        "type": "FeatureCollection",
        "name": "kaduveti_farm",
        "features": all_features
    }

    # Write to processed directory
    output_path = PROCESSED_DIR / "kaduveti_farm.geojson"
    with open(output_path, "w") as f:
        json.dump(unified_gj, f, indent=2)

    print(f"\n✓ Written: {output_path}")
    print(f"  Total features: {len(all_features)}")
    print(f"  Ready for Google Earth Engine import")

    # Also write a summary
    print("\n" + "-"*70)
    print("SUMMARY")
    print("-"*70)

    farm_boundary_area_acres = sum(
        f["properties"]["area_acres"]
        for f in all_features
        if f["properties"].get("layer") == "farm_boundary" and "area_acres" in f["properties"]
    )
    farm_boundary_area_ha = farm_boundary_area_acres / 2.47105

    print(f"Farm Total Area: {farm_boundary_area_acres:.2f} acres ({farm_boundary_area_ha:.2f} ha)")
    print(f"Location: Sirkazhi, Nagappattinam, Tamil Nadu, India")
    print(f"CRS: EPSG:4326 (WGS84)")
    print(f"\nFeature breakdown:")

    for layer in sorted(set(f["properties"]["layer"] for f in all_features)):
        layer_features = [f for f in all_features if f["properties"]["layer"] == layer]
        layer_area = sum(f["properties"]["area_acres"] for f in layer_features)
        print(f"  {layer:20s}: {len(layer_features)} feature(s), {layer_area:.2f} acres")

    print("\n✓ Ready for:", [
        "Google Earth Engine Python API",
        "PostGIS import via ogr2ogr",
        "QGIS drag-and-drop",
    ])
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
