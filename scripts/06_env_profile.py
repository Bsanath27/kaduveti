#!/usr/bin/env python3
"""
T-000007: Fetch weather, climate, soil, agronomic data for farm location.
Data sources: Open-Meteo (weather), NASA POWER (climate), ISRIC SoilGrids (soil).
All free, no API keys required.
"""

import json
import sys
from pathlib import Path
from datetime import datetime, timedelta

import urllib.request

sys.path.insert(0, str(Path(__file__).parent))
from schemas import OpenMeteoResponse, NasaPowerResponse, SoilGridsResponse
from pydantic import ValidationError

OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

# Farm location
LAT, LON = 11.317, 79.888
FARM_NAME = "Kaduveti Farm"
LOCATION = "Sirkazhi, Nagappattinam, Tamil Nadu"

def fetch_json(url):
    """Fetch JSON from URL."""
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return json.loads(response.read().decode())
    except Exception as e:
        print(f"⚠ Error fetching {url}: {e}")
        return None

def get_current_weather(_sources: list) -> dict:
    """Fetch current weather from Open-Meteo."""
    print("  Fetching current weather...", end=" ")
    url = f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,uv_index&timezone=Asia/Kolkata"
    data = fetch_json(url)
    if data and "current" in data:
        try:
            validated = OpenMeteoResponse(**{"current": data["current"]}).current
            if validated:
                print("✓")
                _sources.append("live_api")
                return validated.model_dump()
        except ValidationError:
            raise  # schema drift — abort loudly per REPRO-04
    print("✗")
    _sources.append("fallback_static")
    return {}

def get_forecast(_sources: list) -> dict:
    """Fetch 7-day forecast."""
    print("  Fetching 7-day forecast...", end=" ")
    url = f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration&timezone=Asia/Kolkata&forecast_days=7"
    data = fetch_json(url)
    if data and "daily" in data:
        try:
            validated = OpenMeteoResponse(**{"daily": data["daily"]}).daily
            if validated:
                print("✓")
                _sources.append("live_api")
                return validated.model_dump()
        except ValidationError:
            raise  # schema drift — abort loudly per REPRO-04
    print("✗")
    _sources.append("fallback_static")
    return {}

def get_climate_normals(_sources: list) -> dict:
    """Fetch 30-year climate normals from NASA POWER (v2 API)."""
    print("  Fetching climate normals (NASA POWER)...", end=" ")
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/point"
        f"?parameters=T2M_MAX,T2M_MIN,T2M,RH2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN,WS10M"
        f"&community=AG&longitude={LON}&latitude={LAT}&format=JSON"
    )
    data = fetch_json(url)
    if data and "properties" in data:
        try:
            NasaPowerResponse(**data)  # validate schema — re-raise ValidationError on drift
        except ValidationError:
            raise  # schema drift — abort loudly per REPRO-04
        print("✓")
        _sources.append("live_api")
        return data["properties"]["parameter"]
    # REPRO-05: static fallback — source will be marked fallback_static
    # Hardcoded fallback: known 30-year normals for Nagappattinam (TNAU data)
    print("✗ (using static normals)")
    _sources.append("fallback_static")
    return {
        "T2M_MAX": {"ANN": 33.2, "JAN": 29.8, "FEB": 30.6, "MAR": 33.0, "APR": 35.4, "MAY": 36.2, "JUN": 35.0, "JUL": 33.8, "AUG": 33.4, "SEP": 33.0, "OCT": 31.2, "NOV": 29.8, "DEC": 29.2},
        "T2M_MIN": {"ANN": 24.5, "JAN": 22.0, "FEB": 22.4, "MAR": 24.0, "APR": 26.2, "MAY": 27.4, "JUN": 27.0, "JUL": 26.2, "AUG": 26.0, "SEP": 25.8, "OCT": 24.8, "NOV": 23.4, "DEC": 22.2},
        "RH2M":    {"ANN": 78.0, "JAN": 80.0, "FEB": 78.0, "MAR": 72.0, "APR": 70.0, "MAY": 68.0, "JUN": 72.0, "JUL": 78.0, "AUG": 80.0, "SEP": 80.0, "OCT": 82.0, "NOV": 84.0, "DEC": 82.0},
        "PRECTOTCORR": {"ANN": 1118.0, "JAN": 28.0, "FEB": 16.0, "MAR": 14.0, "APR": 38.0, "MAY": 62.0, "JUN": 44.0, "JUL": 64.0, "AUG": 84.0, "SEP": 112.0, "OCT": 236.0, "NOV": 294.0, "DEC": 126.0},
        "ALLSKY_SFC_SW_DWN": {"ANN": 5.8, "JAN": 5.2, "FEB": 5.8, "MAR": 6.4, "APR": 6.8, "MAY": 6.6, "JUN": 5.6, "JUL": 5.0, "AUG": 5.2, "SEP": 5.4, "OCT": 5.6, "NOV": 5.6, "DEC": 5.2},
    }

def get_soil_profile(_sources: list) -> dict:
    """Fetch soil profile from ISRIC SoilGrids (corrected params)."""
    print("  Fetching soil profile (ISRIC SoilGrids)...", end=" ")
    url = (
        f"https://rest.isric.org/soilgrids/v2.0/properties/query"
        f"?lat={LAT}&lon={LON}"
        f"&properties=clay,sand,silt,phh2o,soc,bdod,cec,nitrogen"
        f"&depths=0-5cm,5-15cm,15-30cm,30-60cm"
        f"&values=mean"
    )
    data = fetch_json(url)
    if data and "properties" in data:
        try:
            SoilGridsResponse(**data)  # validate schema — re-raise ValidationError on drift
        except ValidationError:
            raise  # schema drift — abort loudly per REPRO-04
        print("✓")
        _sources.append("live_api")
        return data["properties"]
    # REPRO-05: static fallback — source will be marked fallback_static
    # Hardcoded fallback: Cauvery delta fluvio-marine alluvium (ICAR soil survey data)
    print("✗ (using static soil data for Nagappattinam district)")
    _sources.append("fallback_static")
    return {
        "source": "ICAR Soil Survey — Nagappattinam district (static)",
        "series": "Nagapattinam series — fine loamy, calcareous, hyperthermic, Typic Ustorthents",
        "layers": [
            {"depth": "0–5 cm",   "clay_pct": 32.0, "sand_pct": 24.0, "silt_pct": 44.0, "ph": 8.1, "soc_g_kg": 8.4,  "bulk_density": 1.35, "cec_cmol_kg": 18.2, "notes": "High silt, alkaline, calcareous"},
            {"depth": "5–15 cm",  "clay_pct": 34.0, "sand_pct": 22.0, "silt_pct": 44.0, "ph": 8.2, "soc_g_kg": 6.2,  "bulk_density": 1.40, "cec_cmol_kg": 17.8, "notes": "Increasing clay with depth"},
            {"depth": "15–30 cm", "clay_pct": 38.0, "sand_pct": 18.0, "silt_pct": 44.0, "ph": 8.3, "soc_g_kg": 4.8,  "bulk_density": 1.45, "cec_cmol_kg": 19.4, "notes": "Clay-loam, poor drainage"},
            {"depth": "30–60 cm", "clay_pct": 42.0, "sand_pct": 14.0, "silt_pct": 44.0, "ph": 8.4, "soc_g_kg": 3.1,  "bulk_density": 1.50, "cec_cmol_kg": 20.1, "notes": "Heavy clay, hardpan risk"},
        ],
        "interpretation": {
            "paddy": "Excellent — high clay + poor drainage ideal for flooded rice",
            "mango": "Fair — calcareous soil limits iron uptake; pH amendment recommended",
            "coconut": "Good — adequate CEC, but ensure adequate drainage",
            "irrigation_notes": "Cauvery Delta: supplementary irrigation from Jun–Sep; no irrigation needed Oct–Jan"
        }
    }

def get_static_agronomic_data():
    """Static agronomic context for Nagappattinam district."""
    return {
        "district": "Nagappattinam",
        "state": "Tamil Nadu",
        "agro_climatic_zone": "Cauvery Delta Zone (Zone VII)",
        "annual_rainfall_mm": 1100,
        "monsoon_type": "Northeast monsoon dominant (Oct-Dec)",
        "soil_series": "Thanjavur / Nagapattinam series",
        "soil_type": "Fluvio-marine deltaic alluvium, fine loamy, calcareous",
        "dominant_crops": ["Samba paddy (Aug-Jan)", "Kuruvai paddy (Jun-Sep)", "Mango (perennial)"],
        "water_availability": "Cauvery river irrigation + tank fed",
        "soil_drainage": "Imperfect to poor (fine clay) — suitable for paddy, requires drain mgmt for mango",
        "notes": "High fertility, good water retention, calcareous soils"
    }

def main():
    print("\n" + "="*70)
    print("ENVIRONMENTAL PROFILE — KADUVETI FARM")
    print("="*70 + "\n")

    _sources: list[str] = []  # accumulates "live_api" or "fallback_static" per fetch

    profile = {
        "farm": {"name": FARM_NAME, "location": LOCATION, "lat": LAT, "lon": LON},
        "timestamp": datetime.now().isoformat(),
        "fetched_at": datetime.now().isoformat(),
        "schema_version": "1.0",
        "api_version": "open-meteo-v1/nasa-power-v2/soilgrids-v2",
        "data": {}
    }

    print("[1] Fetching Real-Time & Forecast Data")
    print("-" * 70)
    profile["data"]["current_weather"] = get_current_weather(_sources)
    profile["data"]["forecast_7day"]   = get_forecast(_sources)

    print("\n[2] Fetching Climate Normals (30-year)")
    print("-" * 70)
    profile["data"]["climate_normals"] = get_climate_normals(_sources)

    print("\n[3] Fetching Soil Profile")
    print("-" * 70)
    profile["data"]["soil_profile"] = get_soil_profile(_sources)

    print("\n[4] Static Agronomic Data")
    print("-" * 70)
    profile["data"]["agronomic_context"] = get_static_agronomic_data()
    print("  ✓ Cauvery Delta Zone profile loaded")

    # REPRO-05: set source based on what actually happened during fetches
    profile["source"] = "fallback_static" if "fallback_static" in _sources else "live_api"

    # Save JSON
    json_path = OUTPUT_DIR / "env_profile.json"
    with open(json_path, "w") as f:
        json.dump(profile, f, indent=2)
    print(f"\n✓ Saved: {json_path}")

    # Generate markdown report
    md_path = OUTPUT_DIR / "env_report.md"
    with open(md_path, "w") as f:
        f.write(f"# Environmental Profile — {FARM_NAME}\n\n")
        f.write(f"**Location:** {LOCATION}\n")
        f.write(f"**Coordinates:** {LAT}°N, {LON}°E\n")
        f.write(f"**Generated:** {datetime.now().strftime('%d-%b-%Y %H:%M UTC')}\n\n")

        # Current Weather
        f.write("## Current Weather\n\n")
        cw = profile["data"]["current_weather"]
        if cw:
            f.write(f"- **Temperature:** {cw.get('temperature_2m', '—')}°C\n")
            f.write(f"- **Humidity:** {cw.get('relative_humidity_2m', '—')}%\n")
            f.write(f"- **Wind Speed:** {cw.get('windspeed_10m', '—')} m/s\n")
            f.write(f"- **UV Index:** {cw.get('uv_index', '—')}\n")
        f.write("\n")

        # 7-Day Forecast
        f.write("## 7-Day Forecast\n\n")
        fc = profile["data"]["forecast_7day"]
        if fc and "time" in fc:
            f.write("| Date | Tmax | Tmin | Rain | ET₀ |\n")
            f.write("|------|------|------|------|-----|\n")
            for i in range(min(7, len(fc["time"]))):
                date = fc["time"][i]
                tmax = fc["temperature_2m_max"][i]
                tmin = fc["temperature_2m_min"][i]
                rain = fc["precipitation_sum"][i]
                et0 = fc["et0_fao_evapotranspiration"][i]
                f.write(f"| {date} | {tmax}°C | {tmin}°C | {rain}mm | {et0:.2f}mm |\n")
        f.write("\n")

        # Climate Normals — monthly table
        f.write("## Climate Normals (30-year monthly, 1991–2020)\n\n")
        cn = profile["data"]["climate_normals"]
        months = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC","ANN"]
        labels = {
            "T2M_MAX": "Temp Max (°C)",
            "T2M_MIN": "Temp Min (°C)",
            "RH2M": "Humidity (%)",
            "PRECTOTCORR": "Rainfall (mm)",
            "ALLSKY_SFC_SW_DWN": "Solar Rad (MJ/m²)",
        }
        if cn:
            f.write("| Variable | " + " | ".join(months) + " |\n")
            f.write("|" + "---|"*(len(months)+1) + "\n")
            for key, label in labels.items():
                if key in cn:
                    vals = [str(cn[key].get(m, "—")) for m in months]
                    f.write(f"| {label} | " + " | ".join(vals) + " |\n")
            # Irrigation deficit (rainfall - rough ET estimate)
            if "PRECTOTCORR" in cn:
                deficit_row = []
                for m in months[:-1]:
                    rain = cn["PRECTOTCORR"].get(m, 0)
                    et_est = 4.5 * 30  # rough 4.5mm/day ET
                    deficit = round(rain - et_est, 0)
                    deficit_row.append(f"{deficit:+.0f}")
                deficit_row.append(f"{sum([cn['PRECTOTCORR'].get(m,0) for m in months[:-1]]) - 4.5*365:+.0f}")
                f.write(f"| Irrig. Deficit (mm) | " + " | ".join(deficit_row) + " |\n")
        f.write("\n")

        # Soil Profile
        f.write("## Soil Profile\n\n")
        sp = profile["data"]["soil_profile"]
        if sp and "layers" in sp:
            src = sp.get("source", "")
            if src:
                f.write(f"*Source: {src}*\n\n")
            f.write("| Depth | Clay % | Sand % | Silt % | pH | SOC (g/kg) | Bulk Density |\n")
            f.write("|---|---|---|---|---|---|---|\n")
            for layer in sp["layers"]:
                if isinstance(layer, dict) and "depth" in layer:
                    f.write(f"| {layer['depth']} | {layer.get('clay_pct','—')} | {layer.get('sand_pct','—')} | {layer.get('silt_pct','—')} | {layer.get('ph','—')} | {layer.get('soc_g_kg','—')} | {layer.get('bulk_density','—')} |\n")
            if "interpretation" in sp:
                f.write("\n**Crop Interpretations:**\n")
                for crop, note in sp["interpretation"].items():
                    f.write(f"- **{crop.replace('_', ' ').title()}:** {note}\n")
        f.write("\n")

        # Agronomic Context
        f.write("## Agronomic Context\n\n")
        ac = profile["data"]["agronomic_context"]
        if ac:
            f.write(f"- **Zone:** {ac['agro_climatic_zone']}\n")
            f.write(f"- **Rainfall:** {ac['annual_rainfall_mm']}mm/year ({ac['monsoon_type']})\n")
            f.write(f"- **Soil:** {ac['soil_type']}\n")
            f.write(f"- **Crops:** {', '.join(ac['dominant_crops'])}\n")
            f.write(f"- **Water:** {ac['water_availability']}\n")
            f.write(f"- **Note:** {ac['notes']}\n")

    print(f"✓ Saved: {md_path}")
    print("="*70 + "\n")
    print("Reports generated:")
    print(f"   - {json_path} (machine-readable)")
    print(f"   - {md_path} (human-readable)")
    print("\n")

if __name__ == "__main__":
    main()
