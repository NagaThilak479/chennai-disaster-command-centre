from __future__ import annotations

import datetime
import math
import time
from typing import Any, Dict, List, Optional

import requests

from app.config import (
    ENABLE_EXTERNAL_DATA,
    EXTERNAL_API_TIMEOUT_SECONDS,
    EXTERNAL_CACHE_TTL_SECONDS,
    logger,
)


def _validate_lat_lng(lat: float, lng: float) -> tuple[float, float]:
    lat_f, lng_f = float(lat), float(lng)
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        raise ValueError("Latitude and longitude must be finite numbers.")
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        raise ValueError(f"Coordinates ({lat_f}, {lng_f}) out of valid WGS84 range.")
    return round(lat_f, 4), round(lng_f, 4)


class ExternalDataService:
    """
    Integrates verified public environmental APIs (Open-Meteo Weather, Open-Meteo Flood/River Discharge,
    Open-Meteo Elevation, and USGS Earthquake Feed) with TTL caching, strict timeouts, graceful offline fallback,
    and explicit LIVE / CACHED / UNAVAILABLE provenance tags. Never invents live measurements.
    """

    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, Any]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def _get_cached(self, key: str, ttl: int) -> Optional[Dict[str, Any]]:
        entry = self._cache.get(key)
        if not entry:
            return None
        if (time.monotonic() - entry["stored_monotonic"]) <= ttl:
            payload = dict(entry["data"])
            payload["data_status"] = "CACHED"
            return payload
        return None

    def _put_cache(self, key: str, data: Dict[str, Any]) -> None:
        self._cache[key] = {
            "stored_monotonic": time.monotonic(),
            "data": dict(data),
        }

    def fetch_weather(self, lat: float, lng: float) -> Dict[str, Any]:
        lat_r, lng_r = _validate_lat_lng(lat, lng)
        cache_key = f"weather:{lat_r}:{lng_r}"
        cached = self._get_cached(cache_key, EXTERNAL_CACHE_TTL_SECONDS)
        if cached:
            return cached

        if not ENABLE_EXTERNAL_DATA:
            return {
                "source": "Open-Meteo Weather Forecast API",
                "data_status": "UNAVAILABLE",
                "reason": "External data integration disabled by configuration (ENABLE_EXTERNAL_DATA=false).",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat_r,
            "longitude": lng_r,
            "current": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code",
            "hourly": "precipitation",
            "forecast_days": 1,
            "timezone": "UTC",
        }
        try:
            resp = requests.get(url, params=params, timeout=EXTERNAL_API_TIMEOUT_SECONDS)
            resp.raise_for_status()
            raw = resp.json()
            cur = raw.get("current") or {}
            hourly_precip = [
                float(x) for x in ((raw.get("hourly") or {}).get("precipitation") or [])[:6] if x is not None
            ]
            result = {
                "source": "Open-Meteo Weather Forecast API",
                "data_status": "LIVE",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "observed_time_utc": cur.get("time"),
                "temperature_c": cur.get("temperature_2m"),
                "precipitation_mm": cur.get("precipitation"),
                "rain_mm": cur.get("rain"),
                "wind_speed_kmh": cur.get("wind_speed_10m"),
                "next_6h_peak_precip_mm": max(hourly_precip) if hourly_precip else None,
            }
            self._put_cache(cache_key, result)
            return result
        except Exception as exc:
            logger.warning("Open-Meteo weather fetch unavailable (%s): %s", type(exc).__name__, exc)
            return {
                "source": "Open-Meteo Weather Forecast API",
                "data_status": "UNAVAILABLE",
                "reason": f"Request failed: {type(exc).__name__}",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

    def fetch_flood_discharge(self, lat: float, lng: float) -> Dict[str, Any]:
        lat_r, lng_r = _validate_lat_lng(lat, lng)
        cache_key = f"flood:{lat_r}:{lng_r}"
        cached = self._get_cached(cache_key, EXTERNAL_CACHE_TTL_SECONDS)
        if cached:
            return cached

        if not ENABLE_EXTERNAL_DATA:
            return {
                "source": "Open-Meteo Global Flood API",
                "data_status": "UNAVAILABLE",
                "reason": "External data disabled.",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

        url = "https://flood-api.open-meteo.com/v1/flood"
        params = {
            "latitude": lat_r,
            "longitude": lng_r,
            "daily": "river_discharge,river_discharge_max",
            "forecast_days": 3,
        }
        try:
            resp = requests.get(url, params=params, timeout=EXTERNAL_API_TIMEOUT_SECONDS)
            resp.raise_for_status()
            raw = resp.json()
            daily = raw.get("daily") or {}
            discharges = [float(x) for x in (daily.get("river_discharge") or []) if x is not None]
            result = {
                "source": "Open-Meteo Global Flood API (GloFAS)",
                "data_status": "LIVE",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "current_river_discharge_m3s": round(discharges[0], 2) if discharges else None,
                "forecast_3d_max_discharge_m3s": round(max(discharges), 2) if discharges else None,
            }
            self._put_cache(cache_key, result)
            return result
        except Exception as exc:
            logger.warning("Open-Meteo flood fetch unavailable (%s): %s", type(exc).__name__, exc)
            return {
                "source": "Open-Meteo Global Flood API (GloFAS)",
                "data_status": "UNAVAILABLE",
                "reason": f"Request failed: {type(exc).__name__}",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

    def fetch_elevation(self, lat: float, lng: float) -> Dict[str, Any]:
        lat_r, lng_r = _validate_lat_lng(lat, lng)
        cache_key = f"elevation:{lat_r}:{lng_r}"
        cached = self._get_cached(cache_key, 3600)
        if cached:
            return cached

        if not ENABLE_EXTERNAL_DATA:
            return {
                "source": "Open-Meteo Elevation DEM",
                "data_status": "UNAVAILABLE",
                "elevation_m": None,
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

        url = "https://api.open-meteo.com/v1/elevation"
        try:
            resp = requests.get(
                url,
                params={"latitude": lat_r, "longitude": lng_r},
                timeout=EXTERNAL_API_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            elev_list = resp.json().get("elevation") or []
            elev = round(float(elev_list[0]), 1) if elev_list and elev_list[0] is not None else None
            result = {
                "source": "Open-Meteo Elevation DEM",
                "data_status": "LIVE",
                "elevation_m": elev,
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            self._put_cache(cache_key, result)
            return result
        except Exception as exc:
            logger.warning("Open-Meteo elevation unavailable (%s): %s", type(exc).__name__, exc)
            return {
                "source": "Open-Meteo Elevation DEM",
                "data_status": "UNAVAILABLE",
                "elevation_m": None,
                "reason": f"Request failed: {type(exc).__name__}",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

    def fetch_nearby_earthquakes(self, lat: float, lng: float, radius_km: int = 500) -> Dict[str, Any]:
        lat_r, lng_r = _validate_lat_lng(lat, lng)
        cache_key = f"usgs:{lat_r}:{lng_r}:{radius_km}"
        cached = self._get_cached(cache_key, 300)
        if cached:
            return cached

        if not ENABLE_EXTERNAL_DATA:
            return {
                "source": "USGS Earthquake Hazards GeoJSON API",
                "data_status": "UNAVAILABLE",
                "events": [],
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

        start_dt = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
        url = "https://earthquake.usgs.gov/fdsnws/event/1/query"
        params = {
            "format": "geojson",
            "starttime": start_dt,
            "latitude": lat_r,
            "longitude": lng_r,
            "maxradiuskm": radius_km,
            "minmagnitude": 4.0,
            "limit": 5,
        }
        try:
            resp = requests.get(url, params=params, timeout=EXTERNAL_API_TIMEOUT_SECONDS)
            resp.raise_for_status()
            features = resp.json().get("features") or []
            events: List[Dict[str, Any]] = []
            for f in features:
                props = f.get("properties") or {}
                events.append(
                    {
                        "id": f.get("id"),
                        "magnitude": props.get("mag"),
                        "place": props.get("place"),
                        "time_ms": props.get("time"),
                        "url": props.get("url"),
                    }
                )
            result = {
                "source": "USGS Earthquake Hazards GeoJSON API",
                "data_status": "LIVE",
                "radius_km": radius_km,
                "recent_m4_count": len(events),
                "events": events,
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            self._put_cache(cache_key, result)
            return result
        except Exception as exc:
            logger.warning("USGS earthquake feed unavailable (%s): %s", type(exc).__name__, exc)
            return {
                "source": "USGS Earthquake Hazards GeoJSON API",
                "data_status": "UNAVAILABLE",
                "events": [],
                "reason": f"Request failed: {type(exc).__name__}",
                "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }

    def get_location_context(self, lat: float, lng: float) -> Dict[str, Any]:
        """Aggregate weather, river discharge flood context, DEM elevation, and USGS seismic context."""
        lat_r, lng_r = _validate_lat_lng(lat, lng)
        weather = self.fetch_weather(lat_r, lng_r)
        flood = self.fetch_flood_discharge(lat_r, lng_r)
        elevation = self.fetch_elevation(lat_r, lng_r)
        seismic = self.fetch_nearby_earthquakes(lat_r, lng_r)
        return {
            "coordinates": {"latitude": lat_r, "longitude": lng_r},
            "weather": weather,
            "flood": flood,
            "elevation": elevation,
            "seismic": seismic,
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }


external_data_service = ExternalDataService()
