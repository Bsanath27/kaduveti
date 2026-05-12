#!/usr/bin/env python3
"""
07_fetch_timeseries.py
5-year monthly Sentinel-2 time series — NDVI, NDWI, RGB thumbnail per month.
Uses Earth Search STAC (free, no auth). Results cached per month.
Run time: ~10–20 min first pass, instant on reruns (cached).
"""

import json
import warnings
import sys
import yaml
from pathlib import Path
from datetime import datetime, date
import calendar

import numpy as np
import rasterio
from rasterio.mask import mask as rio_mask
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
import geopandas as gpd
from shapely.geometry import mapping
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from schemas import SourcesConfig, STACItemProperties, STACItemAssets
from pydantic import ValidationError

warnings.filterwarnings("ignore")

# REPRO-03: load pinned API versions from config/sources.yaml
_CONFIG_PATH = Path(__file__).parent.parent / "config" / "sources.yaml"
with _CONFIG_PATH.open() as _f:
    _raw_cfg = yaml.safe_load(_f)

_s2_cfg = _raw_cfg["sentinel2"]
_sources_cfg = SourcesConfig(
    sentinel2_collection=_s2_cfg["collection"],
    nasa_power_api_version=_raw_cfg["nasa_power"]["api_version"],
    soilgrids_api_version=_raw_cfg["soilgrids"]["api_version"],
)
# SourcesConfig.validate_collection raises ValueError if not in valid set

STAC_URL   = _s2_cfg.get("stac_url", "https://earth-search.aws.element84.com/v1")
COLLECTION = _sources_cfg.sentinel2_collection   # "sentinel-2-c1-l2a"
CLOUD_MAX  = _s2_cfg.get("cloud_cover_max_pct", 60)   # generous — monsoon months get cloudy
START_YEAR   = 2021
START_MONTH  = 6
END_YEAR     = 2026
END_MONTH    = 4

RAW_DIR       = Path(__file__).parent.parent / "data" / "raw"
MONTHLY_DIR   = Path(__file__).parent.parent / "data" / "processed" / "monthly"
THUMB_DIR     = Path(__file__).parent.parent / "data" / "rasters" / "thumbnails"
PROCESSED_DIR = Path(__file__).parent.parent / "data" / "processed"
MONTHLY_DIR.mkdir(exist_ok=True)
THUMB_DIR.mkdir(exist_ok=True)


def month_range():
    y, m = START_YEAR, START_MONTH
    while (y, m) <= (END_YEAR, END_MONTH):
        yield y, m
        m += 1
        if m > 12:
            m = 1
            y += 1


def load_farm():
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson").set_crs("EPSG:4326")
    crops    = gpd.read_file(RAW_DIR / "crop_blocks.geojson").set_crs("EPSG:4326")
    b        = boundary.total_bounds
    buf      = 0.003
    aoi_bbox = [b[0]-buf, b[1]-buf, b[2]+buf, b[3]+buf]
    return boundary, crops, aoi_bbox


def search_best_scene(aoi_bbox, year, month):
    from pystac_client import Client
    last_day = calendar.monthrange(year, month)[1]
    dt_range = f"{year}-{month:02d}-01/{year}-{month:02d}-{last_day}"
    try:
        catalog = Client.open(STAC_URL)
        results  = catalog.search(
            collections=[COLLECTION],
            bbox=aoi_bbox,
            datetime=dt_range,
            query={"eo:cloud_cover": {"lt": CLOUD_MAX}},
            max_items=10,
        )
        items = list(results.items())
        if not items:
            return None
        items.sort(key=lambda x: x.properties.get("eo:cloud_cover", 99))
        best = items[0]

        # REPRO-04: validate STAC item schema before consuming — raises on API drift
        try:
            STACItemProperties(**best.properties)
            # pystac Asset objects expose .href; convert to plain dict for Pydantic
            assets_dict = {k: {"href": v.href} for k, v in best.assets.items()}
            STACItemAssets(**assets_dict)
        except ValidationError as exc:
            # Schema drift is a hard failure — abort so the operator investigates
            raise RuntimeError(
                f"STAC item schema changed for collection {COLLECTION}. "
                f"Check that 'eo:cloud_cover', 'datetime', and band assets "
                f"(red/nir/green/blue) are present. Detail: {exc}"
            ) from exc

        return best
    except RuntimeError:
        raise
    except Exception as e:
        print(f"    STAC error: {e}")
        return None


def read_band_window(item, band_key, aoi_bbox):
    asset = item.assets.get(band_key)
    if asset is None:
        return None, None
    try:
        from rasterio.windows import from_bounds as wb
        from pyproj import Transformer
        with rasterio.Env(GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
            with rasterio.open(asset.href) as src:
                t = Transformer.from_crs("EPSG:4326", src.crs.to_epsg(), always_xy=True)
                minx, miny = t.transform(aoi_bbox[0], aoi_bbox[1])
                maxx, maxy = t.transform(aoi_bbox[2], aoi_bbox[3])
                window = wb(minx, miny, maxx, maxy, src.transform)
                data = src.read(1, window=window).astype(float)
                profile = {"crs": src.crs, "transform": src.window_transform(window)}
                return data, profile
    except Exception as e:
        return None, None


def compute_block_stats(band_data, profile, crops):
    raster_epsg = profile["crs"].to_epsg()
    crops_r     = crops.to_crs(f"EPSG:{raster_epsg}")
    stats = []
    h, w  = band_data.shape
    for idx, row in crops_r.iterrows():
        orig = crops.iloc[idx]
        try:
            with MemoryFile() as mf:
                with mf.open(driver="GTiff", height=h, width=w, count=1,
                             dtype=rasterio.float32,
                             crs=profile["crs"], transform=profile["transform"]) as ds:
                    ds.write(band_data.astype(rasterio.float32), 1)
                with mf.open() as ds:
                    masked, _ = rio_mask(ds, [mapping(row.geometry)], crop=True, nodata=np.nan)
                    vals = masked[0][~np.isnan(masked[0])]
            if len(vals) > 10:
                stats.append({
                    "block": int(idx),
                    "label": str(orig.get("label", f"Block {idx}")),
                    "crop_type": str(orig.get("crop_type", "unspecified")),
                    "mean": round(float(np.mean(vals)), 4),
                    "median": round(float(np.median(vals)), 4),
                    "std":  round(float(np.std(vals)), 4),
                    "min":  round(float(np.min(vals)), 4),
                    "max":  round(float(np.max(vals)), 4),
                    "pixel_count": int(len(vals)),
                })
        except Exception:
            pass
    return stats


def make_rgb_thumbnail(r, g, b, out_path, size=(320, 320)):
    """Create a contrast-stretched true-color PNG thumbnail."""
    def stretch(band):
        p2, p98 = np.nanpercentile(band[band > 0], [2, 98])
        stretched = np.clip((band - p2) / max(p98 - p2, 1), 0, 1)
        return (stretched * 255).astype(np.uint8)

    rgb = np.stack([stretch(r), stretch(g), stretch(b)], axis=2)
    img = Image.fromarray(rgb, mode="RGB").resize(size, Image.LANCZOS)
    img.save(out_path, quality=90)


def process_month(year, month, aoi_bbox, boundary, crops):
    label    = f"{year}-{month:02d}"
    cache    = MONTHLY_DIR / f"{label}.json"
    thumb    = THUMB_DIR   / f"{label}.png"

    if cache.exists():
        with open(cache) as f:
            return json.load(f)

    item = search_best_scene(aoi_bbox, year, month)
    if item is None:
        result = {
            "month": label, "status": "no_scene", "cloud_cover": None,
            "source": "fallback_static",    # REPRO-05: provenance
            "fetched_at": datetime.utcnow().isoformat() + "Z",
            "schema_version": "1.0",
            "api_version": COLLECTION,
        }
        cache.write_text(json.dumps(result))
        return result

    cloud = item.properties.get("eo:cloud_cover", 99)
    scene_id   = item.id
    scene_date = item.properties.get("datetime", "?")[:10]

    # Download bands
    red, prof = read_band_window(item, "red",   aoi_bbox)
    nir, _    = read_band_window(item, "nir",   aoi_bbox)
    grn, _    = read_band_window(item, "green", aoi_bbox)
    blu, _    = read_band_window(item, "blue",  aoi_bbox)

    if red is None or nir is None:
        result = {
            "month": label, "status": "download_failed", "cloud_cover": cloud, "scene_id": scene_id,
            "source": "fallback_static",    # REPRO-05: provenance
            "fetched_at": datetime.utcnow().isoformat() + "Z",
            "schema_version": "1.0",
            "api_version": COLLECTION,
        }
        cache.write_text(json.dumps(result))
        return result

    # NDVI
    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = np.where((nir + red) > 0, (nir - red) / (nir + red), np.nan)
    ndvi = np.clip(ndvi, -1, 1)

    # NDWI (Gao — NIR-SWIR, approximated as green-NIR here for soil moisture)
    ndwi = None
    if grn is not None:
        with np.errstate(divide="ignore", invalid="ignore"):
            ndwi = np.where((grn + nir) > 0, (grn - nir) / (grn + nir), np.nan)
        ndwi = np.clip(ndwi, -1, 1)

    ndvi_stats = compute_block_stats(ndvi, prof, crops)
    farm_ndvi  = round(float(np.nanmean(ndvi)), 4)

    # RGB thumbnail
    if all(x is not None for x in [red, grn, blu]):
        make_rgb_thumbnail(red, grn, blu, thumb)

    result = {
        "month":       label,
        "scene_date":  scene_date,
        "scene_id":    scene_id,
        "cloud_cover": round(float(cloud), 2),
        "status":      "ok",
        "farm_ndvi":   farm_ndvi,
        "farm_ndwi":   round(float(np.nanmean(ndwi)), 4) if ndwi is not None else None,
        "ndvi_range":  [round(float(np.nanmin(ndvi)), 3), round(float(np.nanmax(ndvi)), 3)],
        "block_stats": ndvi_stats,
        "has_thumbnail": thumb.exists(),
        "source": "live_api",               # REPRO-05: provenance
        "fetched_at": datetime.utcnow().isoformat() + "Z",
        "schema_version": "1.0",
        "api_version": COLLECTION,
    }
    cache.write_text(json.dumps(result, indent=2))
    return result


def main():
    print("\n" + "="*70)
    print("5-YEAR SENTINEL-2 TIME SERIES — KADUVETI FARM")
    print("="*70 + "\n")

    boundary, crops, aoi_bbox = load_farm()
    months = list(month_range())
    total  = len(months)
    print(f"Collecting {total} months ({START_YEAR}-{START_MONTH:02d} → {END_YEAR}-{END_MONTH:02d})\n")

    results = []
    ok = skip = fail = 0

    for i, (year, month) in enumerate(months):
        label = f"{year}-{month:02d}"
        cached = (MONTHLY_DIR / f"{label}.json").exists()
        prefix = "  [cached]" if cached else f"  [{i+1:02d}/{total}]"
        print(f"{prefix} {label} ...", end=" ", flush=True)
        r = process_month(year, month, aoi_bbox, boundary, crops)
        results.append(r)
        status = r.get("status", "?")
        if status == "ok":
            ok += 1
            ndvi_str = f"NDVI={r['farm_ndvi']:.3f}  cloud={r.get('cloud_cover','?'):.1f}%"
            print(f"✓  {ndvi_str}")
        elif status == "no_scene":
            skip += 1
            print("⚠  no scene")
        else:
            fail += 1
            print(f"✗  {status}")

    # Write master time series
    out = PROCESSED_DIR / "ndvi_timeseries.json"
    with open(out, "w") as f:
        json.dump({
            "farm":     "Kaduveti Farm",
            "location": "Sirkazhi, Nagappattinam, Tamil Nadu",
            "lat": 11.317, "lon": 79.888,
            "generated": datetime.now().isoformat(),
            "range":    f"{START_YEAR}-{START_MONTH:02d} to {END_YEAR}-{END_MONTH:02d}",
            "months":   results
        }, f, indent=2)

    print(f"\n✓  Time series written: {out}")
    print(f"   OK: {ok} | Skipped: {skip} | Failed: {fail}")
    print(f"   Thumbnails: {len(list(THUMB_DIR.glob('*.png')))}")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()
