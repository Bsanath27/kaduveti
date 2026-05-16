#!/usr/bin/env python3
"""Fetch a high-res Esri World Imagery tile for the farm bbox.

Saves to data/rasters/farm_esri.png — used in the Compare tab as a crisp
background instead of the blurry 10 m Sentinel-2 thumbnails.
"""
from __future__ import annotations
import json
from pathlib import Path
import urllib.request

ROOT     = Path(__file__).parent.parent
RAW_DIR  = ROOT / "data" / "raw"
OUT_DIR  = ROOT / "data" / "rasters"
OUT_FILE = OUT_DIR / "farm_esri.png"

# Esri World Imagery MapServer export endpoint (same as Leaflet basemap)
ESRI_URL = (
    "https://server.arcgisonline.com/arcgis/rest/services"
    "/World_Imagery/MapServer/export"
)


def farm_bbox_with_padding(pad_m: float = 120) -> tuple[float, float, float, float]:
    """Return (minx, miny, maxx, maxy) with a padding in metres around boundary."""
    boundary = json.loads((RAW_DIR / "farm_boundary.geojson").read_text())
    coords: list[list[float]] = []
    for feat in boundary.get("features", []):
        geom = feat.get("geometry", {})
        if geom.get("type") == "Polygon":
            coords.extend(geom["coordinates"][0])
        elif geom.get("type") == "MultiPolygon":
            for poly in geom["coordinates"]:
                coords.extend(poly[0])

    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    # 1° lat ≈ 111 km, 1° lon ≈ 111 km * cos(lat)
    import math
    dlat = pad_m / 111_000
    dlon = pad_m / (111_000 * math.cos(math.radians(sum(lats) / len(lats))))
    return min(lons) - dlon, min(lats) - dlat, max(lons) + dlon, max(lats) + dlat


def fetch(bbox: tuple, size: int = 800) -> bytes:
    minx, miny, maxx, maxy = bbox
    params = (
        f"?bbox={minx},{miny},{maxx},{maxy}"
        f"&bboxSR=4326"
        f"&size={size},{size}"
        f"&imageSR=4326"
        f"&format=png32"
        f"&f=image"
    )
    url = ESRI_URL + params
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Fetching Esri World Imagery for farm bbox …")
    bbox = farm_bbox_with_padding(pad_m=120)
    print(f"  bbox: {[round(v, 6) for v in bbox]}")
    data = fetch(bbox, size=800)
    OUT_FILE.write_bytes(data)
    print(f"✓ Saved {len(data) // 1024} KB → {OUT_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
