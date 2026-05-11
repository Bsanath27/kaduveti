"""
Pydantic schemas for external API responses (REPRO-04).

Every fetcher boundary validates responses against these models so schema
drift fails loudly rather than silently falling through to static data.
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

VALID_SENTINEL2_COLLECTIONS = {
    "sentinel-2-c1-l2a",  # Collection-1 harmonized (pinned per REPRO-03)
    "sentinel-2-l2a",     # legacy (read-only, warn on use)
}


# ---------------------------------------------------------------------------
# Open-Meteo
# ---------------------------------------------------------------------------

class OpenMeteoCurrentWeather(BaseModel):
    temperature_2m: float
    windspeed_10m: Optional[float] = None
    weathercode: Optional[int] = None
    time: Optional[str] = None
    relative_humidity_2m: Optional[float] = None
    uv_index: Optional[float] = None


class OpenMeteoForecastDaily(BaseModel):
    time: list[str]
    temperature_2m_max: list[float]
    temperature_2m_min: list[float]
    precipitation_sum: list[float]
    et0_fao_evapotranspiration: list[float]


class OpenMeteoResponse(BaseModel):
    current: Optional[OpenMeteoCurrentWeather] = None
    daily: Optional[OpenMeteoForecastDaily] = None


# ---------------------------------------------------------------------------
# NASA POWER
# ---------------------------------------------------------------------------

class NasaPowerProperties(BaseModel):
    parameter: dict[str, dict]  # {"T2M": {"ANN": ..., "JAN": ..., ...}, ...}


class NasaPowerResponse(BaseModel):
    properties: NasaPowerProperties


# ---------------------------------------------------------------------------
# ISRIC SoilGrids
# ---------------------------------------------------------------------------

class SoilGridsPropertyLayer(BaseModel):
    mean: Optional[float] = None
    uncertainty: Optional[float] = None


class SoilGridsResponse(BaseModel):
    properties: dict  # flexible — SoilGrids schema evolves


# ---------------------------------------------------------------------------
# Sentinel-2 STAC
# ---------------------------------------------------------------------------

class SourcesConfig(BaseModel):
    sentinel2_collection: str
    nasa_power_api_version: str
    soilgrids_api_version: str

    @field_validator("sentinel2_collection")
    @classmethod
    def validate_collection(cls, v: str) -> str:
        if v not in VALID_SENTINEL2_COLLECTIONS:
            raise ValueError(
                f"Unknown Sentinel-2 collection {v!r}. "
                f"Expected one of {VALID_SENTINEL2_COLLECTIONS}. "
                "Pin to 'sentinel-2-c1-l2a' (Collection-1 harmonized)."
            )
        return v
