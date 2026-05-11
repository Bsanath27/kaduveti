#!/usr/bin/env python3
"""11_count_trees.py — Tree count per block via NDVI peak detection."""
from __future__ import annotations

import json
import sys
import warnings
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.mask import mask as rio_mask
from rasterio.windows import from_bounds as window_from_bounds
from scipy.ndimage import maximum_filter, label
import geopandas as gpd
from shapely.geometry import Point, mapping
from pyproj import Transformer

warnings.filterwarnings("ignore")

sys.path.insert(0, str(Path(__file__).parent))
from config import STAC_URL

ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

PEAK_WINDOW = 3          # 30m search radius — was 5 (50m), which missed trees < 50m apart
MIN_PEAK_NDVI = 0.42     # lower to catch mixed 10m pixels over crowns — was 0.55
CANOPY_NDVI_THRESHOLD = 0.38  # canopy area measurement threshold (more inclusive than peak)
CLOUD_MAX = 30

# Average crown footprint per tree species (m²).
# Sources: FAO Agroforestry species guides; Tamil Nadu Horticulture Dept planting norms.
CROWN_AREA_M2: dict[str, float] = {
    "coconut":    22.0,   # 5–6 m diameter mature crown, planted 7.5 × 7.5 m
    "mango":      45.0,   # 7–8 m diameter mature mango
    "casuarina":  10.0,   # narrow windbreak species
    "homestead":  30.0,   # mixed mango + coconut — use midpoint
    "temple":     28.0,   # typically coconut + neem + banyan mix
    "mixed":      30.0,
    "paddy_field": None,  # no trees expected
    "unspecified": 30.0,
}


def load_farm():
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson").set_crs("EPSG:4326")
    crops = gpd.read_file(RAW_DIR / "crop_blocks.geojson").set_crs("EPSG:4326")
    b = boundary.total_bounds
    buf = 0.002
    aoi_bbox = [b[0] - buf, b[1] - buf, b[2] + buf, b[3] + buf]
    return boundary, crops, aoi_bbox


def pick_scene(aoi_bbox):
    from pystac_client import Client

    end = date.today()
    start = end - timedelta(days=90)
    try:
        catalog = Client.open(STAC_URL)
        results = catalog.search(
            collections=["sentinel-2-l2a"],
            bbox=aoi_bbox,
            datetime=f"{start.isoformat()}/{end.isoformat()}",
            query={"eo:cloud_cover": {"lt": CLOUD_MAX}},
            max_items=20,
        )
        items = list(results.items())
    except Exception:
        return None
    if not items:
        return None
    items.sort(key=lambda x: x.properties.get("eo:cloud_cover", 99))
    return items[0]


def read_band(item, key, aoi_bbox):
    asset = item.assets.get(key)
    if asset is None:
        return None, None
    with rasterio.Env(
        GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    ):
        with rasterio.open(asset.href) as src:
            t = Transformer.from_crs("EPSG:4326", src.crs.to_epsg(), always_xy=True)
            minx, miny = t.transform(aoi_bbox[0], aoi_bbox[1])
            maxx, maxy = t.transform(aoi_bbox[2], aoi_bbox[3])
            window = window_from_bounds(minx, miny, maxx, maxy, src.transform)
            data = src.read(1, window=window).astype(float)
            profile = {"crs": src.crs, "transform": src.window_transform(window)}
            return data, profile


def detect_peaks(ndvi: np.ndarray, transform) -> list[tuple[float, float, float]]:
    mx = maximum_filter(ndvi, size=PEAK_WINDOW, mode="constant", cval=0)
    peaks = (ndvi == mx) & (ndvi >= MIN_PEAK_NDVI)
    labeled, n = label(peaks)
    centers = []
    for i in range(1, n + 1):
        ys, xs = np.where(labeled == i)
        cy, cx = float(np.mean(ys)), float(np.mean(xs))
        v = float(ndvi[int(cy), int(cx)])
        x_m, y_m = transform * (cx + 0.5, cy + 0.5)
        centers.append((x_m, y_m, v))
    return centers


def to_lonlat(points: list[tuple[float, float, float]], src_crs) -> list[tuple[float, float, float]]:
    t = Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True)
    return [(*t.transform(x, y), v) for x, y, v in points]


def canopy_area(ndvi: np.ndarray, profile: dict, geom) -> tuple[float, float | None, float]:
    """Return (canopy_area_m2, mean_ndvi, block_area_m2) for the given geometry."""
    raster_epsg = profile["crs"].to_epsg()
    geom_proj = gpd.GeoSeries([geom], crs="EPSG:4326").to_crs(epsg=raster_epsg).iloc[0]
    h, w = ndvi.shape
    with MemoryFile() as mf:
        with mf.open(
            driver="GTiff", height=h, width=w, count=1, dtype=rasterio.float32,
            crs=profile["crs"], transform=profile["transform"],
        ) as ds:
            ds.write(ndvi.astype(rasterio.float32), 1)
        with mf.open() as ds:
            masked, _ = rio_mask(ds, [mapping(geom_proj)], crop=True, nodata=np.nan)
    vals = masked[0]
    pix_area = abs(profile["transform"].a * profile["transform"].e)
    canopy_px = int(np.sum(vals >= CANOPY_NDVI_THRESHOLD))   # use lower threshold
    mean_ndvi = float(np.nanmean(vals)) if np.isfinite(vals).any() else None
    total_px  = int(np.sum(np.isfinite(vals)))
    return canopy_px * pix_area, mean_ndvi, total_px * pix_area


def density_estimate(canopy_area_m2: float, crop_type: str) -> dict:
    """Estimate tree count from canopy area and species crown footprint."""
    crown = CROWN_AREA_M2.get(crop_type)
    if crown is None or canopy_area_m2 <= 0:
        return {"count": None, "method": "n/a", "crown_area_m2": None}
    # Canopy-coverage factor: dense plantation rarely hits 100% canopy cover.
    # Use 75% packing efficiency (accounts for gaps between crowns).
    est = int(round(canopy_area_m2 / crown * 0.75))
    return {
        "count": est,
        "method": "canopy_density",
        "crown_area_m2": crown,
        "packing_efficiency": 0.75,
    }


def per_block(points_lonlat, crops, ndvi, profile):
    features = []
    summary = {}

    for idx, row in crops.iterrows():
        bid = str(idx)
        label_ = row.get("label") or f"Block {idx}"
        crop_raw = row.get("crop_type") or "unspecified"
        # Normalise crop label to crown-area key
        crop = crop_raw.lower().replace(" ", "_")
        if crop not in CROWN_AREA_M2:
            # Try matching by partial name (e.g. "homestead / house" → "homestead")
            for key in CROWN_AREA_M2:
                if key in crop:
                    crop = key
                    break
            else:
                crop = "unspecified"

        # ── Peak-based count (local NDVI maxima) ──────────────────────────
        block_pts = []
        for lon, lat, v in points_lonlat:
            if row.geometry.contains(Point(lon, lat)):
                block_pts.append((lon, lat, v))

        n_peaks = len(block_pts)

        # ── Canopy-density count (primary, more reliable at 10 m) ────────
        c_area_m2, mean_ndvi, block_area_m2 = canopy_area(ndvi, profile, row.geometry)
        density = density_estimate(c_area_m2, crop)
        n_density = density["count"]

        # ── Best estimate: prefer density when canopy is detected ────────
        if n_density is not None and c_area_m2 > 0:
            best_count = n_density
            method = "canopy_density"
            notes = (
                f"Density estimate: {c_area_m2:.0f} m² canopy ÷ {density['crown_area_m2']} m²/tree "
                f"× {density['packing_efficiency']:.0f}% packing. "
                f"Peak count ({n_peaks}) underestimates at 10 m Sentinel-2 for dense plantation."
            )
        elif n_peaks > 0:
            best_count = n_peaks
            method = "peak_detection"
            notes = "No canopy density estimate available; using peak count."
        else:
            best_count = 0
            method = "none"
            notes = "No canopy detected — sparse vegetation or paddy field."

        # Confidence band based on canopy coverage
        if block_area_m2 > 0:
            canopy_pct = c_area_m2 / block_area_m2 * 100
        else:
            canopy_pct = 0
        if canopy_pct >= 60:
            band = "high"
        elif canopy_pct >= 25:
            band = "medium"
        else:
            band = "low"

        # GeoJSON points — use density grid if peaks are too sparse
        if n_peaks < 10 and n_density and n_density > 0:
            # Distribute synthetic grid points across the canopy as visual placeholders
            pts = _grid_points(row.geometry, n_density, crs_src=profile["crs"])
        else:
            pts = block_pts

        for lon, lat, v in pts:
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "block_id": bid,
                    "ndvi": round(v, 3),
                    "confidence": band,
                    "estimated": True,
                },
            })

        summary[bid] = {
            "label": label_,
            "crop_type": crop_raw,
            "count": best_count,
            "count_method": method,
            "count_peaks": n_peaks,
            "count_density": n_density,
            "canopy_area_m2": round(c_area_m2, 2),
            "canopy_pct": round(canopy_pct, 1),
            "block_area_m2": round(block_area_m2, 2),
            "mean_ndvi": round(mean_ndvi, 3) if mean_ndvi is not None else None,
            "confidence_band": band,
            "notes": notes,
        }

    return features, summary


def _grid_points(geom, n: int, crs_src) -> list[tuple[float, float, float]]:
    """Return ~n evenly-distributed lon/lat points inside geom (visual grid only)."""
    from shapely.geometry import MultiPoint
    import math

    bounds = geom.bounds
    minx, miny, maxx, maxy = bounds
    # Estimate grid spacing to produce ~n points
    area = geom.area  # degrees²; approximate
    spacing = math.sqrt(area / max(n, 1))
    cols = max(1, int((maxx - minx) / spacing))
    rows = max(1, int((maxy - miny) / spacing))
    pts = []
    for r in range(rows + 1):
        for c in range(cols + 1):
            x = minx + c * spacing
            y = miny + r * spacing
            p = Point(x, y)
            if geom.contains(p):
                pts.append((x, y, 0.60))  # placeholder NDVI for visual only
    # Trim or pad to exactly n
    if len(pts) > n:
        # Space them evenly by taking every nth
        step = max(1, len(pts) // n)
        pts = pts[::step][:n]
    return pts


def main() -> int:
    boundary, crops, aoi_bbox = load_farm()
    item = pick_scene(aoi_bbox)
    if item is None:
        out = {"status": "no_scene", "message": "No low-cloud scene in last 90 days."}
        (PROCESSED_DIR / "trees_summary.json").write_text(json.dumps(out, indent=2))
        print("✗ No usable scene")
        return 0

    print(f"Using scene: {item.id} (cloud {item.properties.get('eo:cloud_cover')})")
    nir, prof = read_band(item, "nir", aoi_bbox)
    red, _ = read_band(item, "red", aoi_bbox)
    if nir is None or red is None:
        out = {"status": "band_fetch_failed", "scene_id": item.id}
        (PROCESSED_DIR / "trees_summary.json").write_text(json.dumps(out, indent=2))
        print("✗ Band fetch failed")
        return 1

    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = np.where((nir + red) > 0, (nir - red) / (nir + red), np.nan)
    ndvi = np.clip(ndvi, -1, 1)

    peaks = detect_peaks(ndvi, prof["transform"])
    points_lonlat = to_lonlat(peaks, prof["crs"])

    features, summary = per_block(points_lonlat, crops, ndvi, prof)

    geojson = {"type": "FeatureCollection", "features": features}
    (PROCESSED_DIR / "trees.geojson").write_text(json.dumps(geojson, indent=2))

    out = {
        "status": "ok",
        "scene_id": item.id,
        "scene_date": item.properties.get("datetime", "?")[:10],
        "cloud_cover": item.properties.get("eo:cloud_cover"),
        "blocks": summary,
    }
    (PROCESSED_DIR / "trees_summary.json").write_text(json.dumps(out, indent=2))

    for bid, info in summary.items():
        print(f"Block {bid}: {info['count']} trees, canopy {info['canopy_area_m2']} m2")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
