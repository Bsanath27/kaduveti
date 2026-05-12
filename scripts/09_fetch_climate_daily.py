#!/usr/bin/env python3
"""09_fetch_climate_daily.py — 10-year daily climate history + 14-day forecast."""
from __future__ import annotations

import csv
import json
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import OPEN_METEO_BASE, OPEN_METEO_ARCHIVE, FARM_LAT, FARM_LON
from schemas import OpenMeteoForecastDaily
from pydantic import ValidationError

ROOT = Path(__file__).parent.parent
CLIMATE_DIR = ROOT / "data" / "climate"
PROCESSED_DIR = ROOT / "data" / "processed"
CLIMATE_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

START_YEAR = 2015

DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "relative_humidity_2m_mean",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "shortwave_radiation_sum",
    "wind_speed_10m_max",
    "soil_moisture_0_to_10cm_mean",
]

SUM_VARS = {
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "shortwave_radiation_sum",
}


def read_cache(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", newline="") as f:
        return list(csv.DictReader(f))


def write_cache(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["date"] + DAILY_VARS)
        writer.writeheader()
        writer.writerows(rows)


def last_cached_date(rows: list[dict]) -> str | None:
    if not rows:
        return None
    return max(r.get("date", "") for r in rows)


def fetch_year(year: int) -> tuple[list[dict], str]:
    cache = CLIMATE_DIR / f"daily_{year}.csv"
    today = date.today()
    is_current = year == today.year

    cached_rows = read_cache(cache)
    if cached_rows and not is_current:
        return cached_rows, "cache"
    if cached_rows and is_current:
        last_date = last_cached_date(cached_rows)
        if last_date and last_date >= today.isoformat():
            return cached_rows, "cache"

    end = today.isoformat() if is_current else f"{year}-12-31"
    start = f"{year}-01-01"
    params = {
        "latitude": FARM_LAT,
        "longitude": FARM_LON,
        "start_date": start,
        "end_date": end,
        "daily": ",".join(DAILY_VARS),
        "timezone": "Asia/Kolkata",
    }
    url = f"{OPEN_METEO_ARCHIVE}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
    except Exception:
        if cached_rows:
            return cached_rows, "cache"
        raise

    # REPRO-04: lightweight schema check — just verify "daily" key with expected structure
    daily_data = payload.get("daily", {})
    if not isinstance(daily_data, dict) or "time" not in daily_data:
        raise ValueError(f"Unexpected Open-Meteo archive response shape: missing 'daily.time' key")

    times = daily_data.get("time", [])
    rows = []
    for i, t in enumerate(times):
        row = {"date": t}
        for v in DAILY_VARS:
            vals = daily_data.get(v, [])
            row[v] = vals[i] if i < len(vals) else None
        rows.append(row)

    write_cache(cache, rows)
    return rows, "network"


def fetch_forecast() -> dict:
    params = {
        "latitude": FARM_LAT,
        "longitude": FARM_LON,
        "daily": ",".join(DAILY_VARS),
        "forecast_days": 14,
        "timezone": "Asia/Kolkata",
    }
    url = f"{OPEN_METEO_BASE}/forecast?{urllib.parse.urlencode(params)}"
    out = CLIMATE_DIR / "forecast_14d.json"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
        # REPRO-04: validate schema before accepting — raises ValidationError on drift
        daily_data = payload.get("daily", {})
        OpenMeteoForecastDaily(**daily_data)  # raises if schema drifted
        out.write_text(json.dumps(payload, indent=2))
        return payload
    except ValidationError:
        raise  # schema drift — abort loudly, do NOT fall back to stale cache
    except Exception:
        if out.exists():
            return json.loads(out.read_text())
        return {"status": "unavailable", "daily": {}}


def to_float(val):
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def monthly_aggregates(rows: list[dict]) -> dict:
    by_month = defaultdict(list)
    for r in rows:
        ym = (r.get("date") or "")[:7]
        if ym:
            by_month[ym].append(r)

    out = {}
    for ym, items in by_month.items():
        agg = {"row_count": len(items)}
        for v in DAILY_VARS:
            vals = [to_float(i.get(v)) for i in items]
            vals = [x for x in vals if x is not None]
            if not vals:
                continue
            if v in SUM_VARS:
                agg[v] = round(sum(vals), 3)
            else:
                agg[v] = round(sum(vals) / len(vals), 3)
        out[ym] = agg
    return out


def annual_aggregates(monthly: dict) -> dict:
    by_year = defaultdict(list)
    for ym, data in monthly.items():
        y = ym[:4]
        by_year[y].append(data)

    out = {}
    for y, items in by_year.items():
        agg = {}
        for v in DAILY_VARS:
            vals = [to_float(i.get(v)) for i in items]
            vals = [x for x in vals if x is not None]
            if not vals:
                continue
            if v in SUM_VARS:
                agg[v] = round(sum(vals), 3)
            else:
                agg[v] = round(sum(vals) / len(vals), 3)
        agg["months"] = len(items)
        out[y] = agg
    return out


def baseline_normals(monthly: dict) -> dict:
    by_key = defaultdict(list)
    for ym, data in monthly.items():
        m = ym[5:7]
        for v, val in data.items():
            if v == "row_count":
                continue
            by_key[(m, v)].append(val)

    out = defaultdict(dict)
    for (m, v), vals in by_key.items():
        if vals:
            out[m][v] = round(sum(vals) / len(vals), 3)
    return dict(out)


def anomalies(monthly: dict, baseline: dict) -> dict:
    out = {}
    for ym, data in monthly.items():
        m = ym[5:7]
        base = baseline.get(m, {})
        diff = {}
        for v, val in data.items():
            if v == "row_count":
                continue
            b = base.get(v)
            if b is None:
                continue
            diff[v] = round(val - b, 3)
        out[ym] = diff
    return out


def recent_window(rows: list[dict], days: int = 30) -> dict:
    today = date.today()
    cutoff = (today - timedelta(days=days)).isoformat()
    sub = [r for r in rows if (r.get("date") or "") >= cutoff]
    if not sub:
        return {}
    out = {"window_days": days, "row_count": len(sub)}
    for v in DAILY_VARS:
        vals = [to_float(r.get(v)) for r in sub]
        vals = [x for x in vals if x is not None]
        if not vals:
            continue
        if v in SUM_VARS:
            out[v] = round(sum(vals), 3)
        else:
            out[v] = round(sum(vals) / len(vals), 3)
    return out


def main() -> int:
    print("=" * 70)
    print("DAILY CLIMATE HISTORY FETCH")
    print("=" * 70)

    all_rows = []
    network_fetches = 0
    cache_hits = 0

    for year in range(START_YEAR, date.today().year + 1):
        try:
            rows, mode = fetch_year(year)
        except Exception:
            rows, mode = [], "unavailable"
        if mode == "network":
            network_fetches += 1
        elif mode == "cache":
            cache_hits += 1
        all_rows.extend(rows)
        print(f"  {year}: {len(rows)} rows ({mode})")

    all_rows = sorted(all_rows, key=lambda r: r.get("date", ""))

    monthly = monthly_aggregates(all_rows)
    annual = annual_aggregates(monthly)
    baseline = baseline_normals(monthly)
    anomaly = anomalies(monthly, baseline)
    recent = recent_window(all_rows, 30)

    summary = {
        "source": "live_api",
        "fetched_at": date.today().isoformat(),
        "schema_version": "1.0",
        "api_version": "open-meteo-archive",
        "generated": date.today().isoformat(),
        "range": {
            "start": f"{START_YEAR}-01-01",
            "end": date.today().isoformat(),
        },
        "daily_variables": DAILY_VARS,
        "monthly": monthly,
        "annual": annual,
        "baseline": baseline,
        "anomalies": anomaly,
        "recent": recent,
        "cache_hits": cache_hits,
        "network_fetches": network_fetches,
    }

    out = PROCESSED_DIR / "climate_summary.json"
    out.write_text(json.dumps(summary, indent=2))
    fetch_forecast()

    print(f"\n✓ Climate summary written: {out}")
    print(f"✓ Forecast saved: {CLIMATE_DIR / 'forecast_14d.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
