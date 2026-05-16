"""Runtime config loader. Reads .env, exposes constants, validates on import."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")

# LLM
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Public APIs
OPEN_METEO_BASE = os.getenv("OPEN_METEO_BASE", "https://api.open-meteo.com/v1")
OPEN_METEO_ARCHIVE = os.getenv("OPEN_METEO_ARCHIVE", "https://archive-api.open-meteo.com/v1/archive")
NASA_POWER_BASE = os.getenv("NASA_POWER_BASE", "https://power.larc.nasa.gov/api")
ISRIC_BASE = os.getenv("ISRIC_BASE", "https://rest.isric.org/soilgrids/v2.0")
STAC_URL = os.getenv("STAC_URL", "https://earth-search.aws.element84.com/v1")

# Farm
FARM_LAT = float(os.getenv("FARM_LAT", "11.317"))
FARM_LON = float(os.getenv("FARM_LON", "79.888"))
BENCHMARK_RADIUS_M = int(os.getenv("BENCHMARK_RADIUS_M", "2000"))

# UI
LANG_DEFAULT = os.getenv("LANG_DEFAULT", "ta")


def require(key: str) -> str:
    """Return env var value or raise with a clear message."""
    val = os.getenv(key, "")
    if not val:
        raise RuntimeError(f"Missing required env var: {key}. Add it to .env and retry.")
    return val


def _mask(val: str) -> str:
    if not val:
        return "(unset)"
    return f"****{val[-4:]}" if len(val) > 4 else "****"


def summary() -> dict:
    return {
        "GEMINI_API_KEY": _mask(GEMINI_API_KEY),
        "GEMINI_MODEL": GEMINI_MODEL,
        "OPEN_METEO_BASE": OPEN_METEO_BASE,
        "OPEN_METEO_ARCHIVE": OPEN_METEO_ARCHIVE,
        "NASA_POWER_BASE": NASA_POWER_BASE,
        "ISRIC_BASE": ISRIC_BASE,
        "STAC_URL": STAC_URL,
        "FARM": f"{FARM_LAT}, {FARM_LON}",
        "BENCHMARK_RADIUS_M": BENCHMARK_RADIUS_M,
        "LANG_DEFAULT": LANG_DEFAULT,
    }


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2))
