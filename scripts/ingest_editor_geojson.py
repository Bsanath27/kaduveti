#!/usr/bin/env python3
"""Ingest editor-exported GeoJSON into data/raw/crop_blocks.geojson."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
TARGET = RAW_DIR / "crop_blocks.geojson"


def fail(msg: str) -> int:
    print(f"✗ {msg}")
    return 1


def compute_areas(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    utm = gdf.to_crs(epsg=32644)
    gdf = gdf.copy()
    gdf["area_m2"] = utm.area.round(2)
    gdf["area_acres"] = (utm.area / 4046.86).round(3)
    return gdf


def summarize(gdf: gpd.GeoDataFrame) -> dict:
    return {
        "count": len(gdf),
        "total_acres": round(float(gdf["area_acres"].sum()), 3) if "area_acres" in gdf else None,
    }


def diff_props(old: gpd.GeoDataFrame, new: gpd.GeoDataFrame) -> list[str]:
    lines = []
    max_len = max(len(old), len(new))
    for i in range(max_len):
        o = old.iloc[i] if i < len(old) else None
        n = new.iloc[i] if i < len(new) else None
        if o is None:
            lines.append(f"+ feature[{i}] added")
            continue
        if n is None:
            lines.append(f"- feature[{i}] removed")
            continue
        for key in ("label", "crop_type"):
            ov = o.get(key)
            nv = n.get(key)
            if ov != nv:
                lines.append(f"~ feature[{i}] {key}: {ov} -> {nv}")
    return lines


def main() -> int:
    if len(sys.argv) < 2:
        return fail("Usage: python3 scripts/ingest_editor_geojson.py <path_to_geojson>")

    source = Path(sys.argv[1])
    if not source.exists():
        return fail(f"File not found: {source}")

    try:
        gdf = gpd.read_file(source)
    except Exception as exc:
        return fail(f"Unable to read GeoJSON: {exc}")

    if gdf.empty:
        return fail("GeoJSON has no features")

    for required in ("crop_type", "label"):
        if required not in gdf.columns:
            return fail(f"Missing required property: {required}")

    gdf = compute_areas(gdf)

    old = gpd.read_file(TARGET).set_crs("EPSG:4326") if TARGET.exists() else gdf.head(0)
    old = compute_areas(old) if not old.empty else old

    new_summary = summarize(gdf)
    old_summary = summarize(old)

    print("Summary")
    print(json.dumps({"old": old_summary, "new": new_summary}, indent=2))

    diffs = diff_props(old, gdf)
    if diffs:
        print("Changes")
        for line in diffs:
            print(f"  {line}")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    gdf.to_file(TARGET, driver="GeoJSON")
    print(f"✓ Updated {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
