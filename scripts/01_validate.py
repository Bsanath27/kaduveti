#!/usr/bin/env python3
"""
T-000002: Validation script for farm GeoJSON layers.
Checks topology, containment, overlaps, and computes area summary.
"""

import json
import sys
from pathlib import Path
from tabulate import tabulate

import geopandas as gpd
from shapely.geometry import shape
from shapely.validation import make_valid

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

def load_geojson(path):
    """Load GeoJSON and return GeoDataFrame."""
    gdf = gpd.read_file(path)
    gdf = gdf.set_crs("EPSG:4326")
    return gdf

def check_validity(gdf, name):
    """Check geometry validity."""
    invalid = gdf[~gdf.geometry.is_valid]
    if len(invalid) > 0:
        print(f"⚠ {name}: {len(invalid)} invalid geometries")
        for idx, row in invalid.iterrows():
            print(f"  Feature {idx}: {row.geometry.is_valid_reason}")
        return False
    print(f"✓ {name}: All geometries valid")
    return True

def main():
    print("\n" + "="*70)
    print("KADUVETI FARM VALIDATION REPORT")
    print("="*70 + "\n")

    # Load all layers
    try:
        boundary = load_geojson(RAW_DIR / "farm_boundary.geojson")
        crops = load_geojson(RAW_DIR / "crop_blocks.geojson")
        features = load_geojson(RAW_DIR / "features_point.geojson")
    except Exception as e:
        print(f"✗ Error loading GeoJSON: {e}")
        sys.exit(1)

    # Reproject to UTM for area calculations
    boundary_utm = boundary.to_crs("EPSG:32644")
    crops_utm = crops.to_crs("EPSG:32644")

    # --- VALIDITY CHECK ---
    print("[1] Geometry Validity Check")
    print("-" * 70)
    all_valid = True
    all_valid &= check_validity(boundary, "farm_boundary")
    all_valid &= check_validity(crops, "crop_blocks")
    all_valid &= check_validity(features, "features_point")

    if not all_valid:
        print("\n✗ Some geometries are invalid. Attempting repair with make_valid...")
        boundary.geometry = boundary.geometry.apply(make_valid)
        crops.geometry = crops.geometry.apply(make_valid)

    # --- CONTAINMENT CHECK ---
    print("\n[2] Crop Blocks Containment Check")
    print("-" * 70)
    boundary_union = boundary_utm.geometry.union_all()

    containment_ok = True
    for idx, row in crops_utm.iterrows():
        if not row.geometry.within(boundary_union):
            print(f"⚠ Crop block {idx} extends outside farm boundary")
            containment_ok = False
        else:
            print(f"✓ Crop block {idx} fully contained within boundary")

    # --- OVERLAP CHECK ---
    print("\n[3] Crop Blocks Overlap Check")
    print("-" * 70)
    crop_list = list(crops_utm.geometry)
    overlaps_found = False
    for i in range(len(crop_list)):
        for j in range(i + 1, len(crop_list)):
            if crop_list[i].intersects(crop_list[j]):
                intersection_area = crop_list[i].intersection(crop_list[j]).area
                if intersection_area > 1:  # > 1 m² is significant
                    print(f"⚠ Blocks {i} and {j} overlap: {intersection_area:.1f} m²")
                    overlaps_found = True

    if not overlaps_found:
        print("✓ No significant overlaps detected between crop blocks")

    # --- AREA SUMMARY ---
    print("\n[4] Area Summary")
    print("-" * 70)

    # Compute areas per block
    data = []
    total_crop_area = 0
    for idx, row in crops_utm.iterrows():
        area_m2 = row.geometry.area
        area_ha = area_m2 / 10000
        area_ac = area_ha * 2.47105
        total_crop_area += area_m2
        crop_type = row.get("crop_type", "unknown")
        data.append([f"Block {idx}", crop_type, f"{area_m2:,.0f}", f"{area_ha:.2f}", f"{area_ac:.2f}"])

    boundary_area_m2 = boundary_utm.geometry.union_all().area
    boundary_area_ha = boundary_area_m2 / 10000
    boundary_area_ac = boundary_area_ha * 2.47105

    data.append(["BOUNDARY", "—", f"{boundary_area_m2:,.0f}", f"{boundary_area_ha:.2f}", f"{boundary_area_ac:.2f}"])

    print(tabulate(data, headers=["Feature", "Type", "Area (m²)", "Area (ha)", "Area (acres)"], tablefmt="grid"))

    # Check consistency
    area_diff_pct = abs(boundary_area_m2 - total_crop_area) / boundary_area_m2 * 100
    print(f"\nArea consistency: {area_diff_pct:.1f}% difference between boundary and block sum")
    if area_diff_pct < 5:
        print("✓ Areas consistent (within 5%)")
    else:
        print(f"⚠ Large discrepancy detected ({area_diff_pct:.1f}%)")

    # --- SUMMARY ---
    print("\n" + "="*70)
    if all_valid and containment_ok and not overlaps_found and area_diff_pct < 5:
        print("✓ VALIDATION PASSED")
        status = 0
    else:
        print("⚠ VALIDATION WITH WARNINGS")
        status = 1

    print(f"  Farm: {boundary_area_ac:.2f} acres ({boundary_area_ha:.2f} ha)")
    print(f"  Blocks: {total_crop_area/4047:.2f} acres ({total_crop_area/10000:.2f} ha)")
    print(f"  Location: Sirkazhi, Nagappattinam, Tamil Nadu")
    print("="*70 + "\n")

    # Write report to markdown
    with open(OUTPUT_DIR / "validation_report.md", "w") as f:
        f.write("# Kaduveti Farm Validation Report\n\n")
        f.write(f"**Generated:** {Path(__file__).parent.parent.name}\n\n")
        f.write("## Summary\n\n")
        f.write(f"- **Farm Boundary Area:** {boundary_area_ac:.2f} acres ({boundary_area_ha:.2f} ha)\n")
        f.write(f"- **Total Crop Blocks:** {total_crop_area/4047:.2f} acres ({total_crop_area/10000:.2f} ha)\n")
        f.write(f"- **Validity:** {'✓ Passed' if all_valid else '⚠ Failed'}\n")
        f.write(f"- **Overlaps:** {'✓ None' if not overlaps_found else '⚠ Detected'}\n\n")
        f.write("## Area Breakdown\n\n")
        f.write(tabulate(data, headers=["Feature", "Type", "Area (m²)", "Area (ha)", "Area (acres)"], tablefmt="github"))

    print(f"✓ Report saved to: outputs/validation_report.md\n")
    sys.exit(status)

if __name__ == "__main__":
    main()
