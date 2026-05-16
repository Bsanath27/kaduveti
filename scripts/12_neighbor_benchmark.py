#!/usr/bin/env python3
"""12_neighbor_benchmark.py — compare farm NDVI vs 2km surrounding annulus."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.mask import mask as rio_mask
from rasterio.windows import from_bounds as window_from_bounds
import geopandas as gpd
from shapely.geometry import mapping
from pyproj import Transformer

warnings.filterwarnings("ignore")

sys.path.insert(0, str(Path(__file__).parent))
from config import STAC_URL, BENCHMARK_RADIUS_M

ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
MONTHLY_DIR = ROOT / "data" / "processed" / "monthly"
BENCH_DIR = ROOT / "data" / "processed" / "benchmark"
PROCESSED_DIR = ROOT / "data" / "processed"
BENCH_DIR.mkdir(parents=True, exist_ok=True)


def load_buffers():
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson").set_crs("EPSG:4326")
    utm = boundary.to_crs(epsg=32644)
    buffered = utm.buffer(BENCHMARK_RADIUS_M)
    farm_utm = utm.geometry.union_all()
    annulus_utm = buffered.geometry.union_all().difference(farm_utm)
    annulus_ll = gpd.GeoSeries([annulus_utm], crs="EPSG:32644").to_crs("EPSG:4326").iloc[0]
    minx, miny, maxx, maxy = annulus_ll.bounds
    aoi_bbox = [minx, miny, maxx, maxy]
    return boundary, annulus_ll, aoi_bbox


def fetch_scene_by_id(scene_id: str):
    """Try Collection-1 first (harmonised reflectance), fall back to legacy l2a."""
    from pystac_client import Client

    for collection in ("sentinel-2-c1-l2a", "sentinel-2-l2a"):
        try:
            catalog = Client.open(STAC_URL)
            results = catalog.search(collections=[collection], ids=[scene_id])
            items = list(results.items())
            if items:
                return items[0]
        except Exception:
            continue
    return None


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


def annulus_pixels(arr: np.ndarray, profile: dict, annulus_ll) -> np.ndarray:
    raster_epsg = profile["crs"].to_epsg()
    annulus_proj = gpd.GeoSeries([annulus_ll], crs="EPSG:4326").to_crs(epsg=raster_epsg).iloc[0]
    h, w = arr.shape
    with MemoryFile() as mf:
        with mf.open(
            driver="GTiff",
            height=h,
            width=w,
            count=1,
            dtype=rasterio.float32,
            crs=profile["crs"],
            transform=profile["transform"],
        ) as ds:
            ds.write(arr.astype(rasterio.float32), 1)
        with mf.open() as ds:
            masked, _ = rio_mask(ds, [mapping(annulus_proj)], crop=True, nodata=np.nan)
    vals = masked[0]
    return vals[~np.isnan(vals)]


def process_month(month_obj: dict, annulus_ll, aoi_bbox) -> dict:
    label = month_obj["month"]
    cache = BENCH_DIR / f"{label}.json"
    if cache.exists():
        return json.loads(cache.read_text())

    scene_id = month_obj.get("scene_id")
    if not scene_id:
        result = {"month": label, "status": "no_scene_id"}
        cache.write_text(json.dumps(result, indent=2))
        return result

    item = fetch_scene_by_id(scene_id)
    if item is None:
        result = {"month": label, "status": "scene_unavailable"}
        cache.write_text(json.dumps(result, indent=2))
        return result

    nir, prof = read_band(item, "nir", aoi_bbox)
    red, _ = read_band(item, "red", aoi_bbox)
    grn, _ = read_band(item, "green", aoi_bbox)
    if nir is None or red is None:
        result = {"month": label, "status": "band_fetch_failed"}
        cache.write_text(json.dumps(result, indent=2))
        return result

    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = np.where((nir + red) > 0, (nir - red) / (nir + red), np.nan)
        ndwi = np.where((grn + nir) > 0, (grn - nir) / (grn + nir), np.nan) if grn is not None else None

    ndvi = np.clip(ndvi, -1, 1)
    vals = annulus_pixels(ndvi, prof, annulus_ll)

    keep_mask = vals >= 0.2
    if ndwi is not None:
        ndwi_vals = annulus_pixels(np.clip(ndwi, -1, 1), prof, annulus_ll)
        if ndwi_vals.shape == vals.shape:
            keep_mask &= (ndwi_vals <= 0.3)
    kept = vals[keep_mask]

    farm_ndvi = float(month_obj.get("farm_ndvi", np.nan))
    if kept.size > 50 and not np.isnan(farm_ndvi):
        percentile = float((kept < farm_ndvi).sum()) / kept.size * 100
    else:
        percentile = None

    result = {
        "month": label,
        "status": "ok",
        "farm_ndvi": farm_ndvi,
        "neighbour_mean_ndvi": round(float(np.mean(kept)), 4) if kept.size else None,
        "neighbour_median": round(float(np.median(kept)), 4) if kept.size else None,
        "neighbour_pixel_count": int(kept.size),
        "delta": round(farm_ndvi - float(np.mean(kept)), 4) if kept.size else None,
        "percentile": round(percentile, 1) if percentile is not None else None,
    }
    cache.write_text(json.dumps(result, indent=2))
    return result


def main() -> int:
    _, annulus_ll, aoi_bbox = load_buffers()

    series = []
    months = sorted(MONTHLY_DIR.glob("*.json")) if MONTHLY_DIR.exists() else []
    for p in months:
        month_obj = json.loads(p.read_text())
        if month_obj.get("status") != "ok":
            continue
        series.append(process_month(month_obj, annulus_ll, aoi_bbox))

    ok_series = [s for s in series if s.get("status") == "ok"]
    latest = ok_series[-1] if ok_series else {}

    master = {
        "series": ok_series,
        "latest_month": latest.get("month"),
        "latest_percentile": latest.get("percentile"),
        "latest_delta": latest.get("delta"),
    }

    out = PROCESSED_DIR / "benchmark.json"
    out.write_text(json.dumps(master, indent=2))
    print(f"✓ Benchmark written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
