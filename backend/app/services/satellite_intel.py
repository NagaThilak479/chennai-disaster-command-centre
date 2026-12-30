"""Satellite-Assisted Disaster Intelligence service (NASA GIBS, RainViewer, FIRMS/EONET, Copernicus EMS, Open-Meteo, Chennai GIS)."""

from __future__ import annotations

import concurrent.futures
import csv
import datetime
import io
import json
import math
import re
import threading
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app import config
from app.chennai.reference import haversine_km
from app.models import AssemblyPoint, Complaint, Incident
from app.models_chennai import (
    ChennaiDrain,
    ChennaiFireStation,
    ChennaiFloodZone,
    ChennaiGovernmentBuilding,
    ChennaiHospital,
    ChennaiIndustrialUtility,
    ChennaiLocality,
    ChennaiPark,
    ChennaiPoliceStation,
    ChennaiPublicGatheringVenue,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiTransportHub,
    ChennaiWard,
    ChennaiWaterbody,
    ChennaiZone,
)
from app.routers import geography
from app.services.external_data import external_data_service

GIBS_CAPABILITIES_URL = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/1.0.0/WMTSCapabilities.xml"
RAINVIEWER_MAPS_URL = "https://api.rainviewer.com/public/weather-maps.json"
NASA_EONET_EVENTS_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"
COPERNICUS_EMS_ACTIVATIONS_URL = "https://mapping.emergency.copernicus.eu/activations/api/activations/"
GDACS_SEARCH_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CHENNAI_CMA_BBOX = "79.85,12.65,80.45,13.45"

BASEMAP_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "natural_sentinel2",
        "label": "Natural Colour Satellite",
        "product": "Sentinel-2 Cloudless 2024 (EOX / Copernicus Sentinel-2)",
        "provider": "EOX IT Services GmbH / European Space Agency Copernicus Sentinel-2",
        "url": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
        "attribution": "Sentinel-2 cloudless 2024 by EOX (Contains modified Copernicus Sentinel data)",
        "spatial_resolution": "10 m",
        "acquisition_period": "2024 Annual Cloudless Composite",
        "freshness_tier": "HISTORICAL_SATELLITE",
        "max_native_zoom": 15,
        "max_zoom": 19,
        "supports_reference_labels": True,
    },
    {
        "id": "highres_esri",
        "label": "High Resolution Satellite",
        "product": "Esri World Imagery (Maxar / Earthstar Geographics)",
        "provider": "Esri / Maxar",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "reference_roads_url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
        "reference_places_url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        "attribution": "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
        "spatial_resolution": "0.3 - 1.0 m (urban core)",
        "acquisition_period": "Multi-date commercial aerial/satellite archive",
        "freshness_tier": "HISTORICAL_SATELLITE",
        "max_native_zoom": 18,
        "max_zoom": 19,
        "supports_reference_labels": True,
    },
    {
        "id": "street_osm",
        "label": "Standard Street Map",
        "product": "OpenStreetMap Standard",
        "provider": "OpenStreetMap Contributors",
        "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "&copy; OpenStreetMap contributors",
        "spatial_resolution": "Vector-rendered street basemap",
        "acquisition_period": "Continuous community updates",
        "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
        "max_native_zoom": 19,
        "max_zoom": 19,
        "supports_reference_labels": False,
    },
]

TEMPORAL_S2_BASELINE = {
    "id": "s2cloudless_2021",
    "label": "Sentinel-2 Cloudless 2021 Baseline (Before Comparison)",
    "provider": "EOX / Copernicus Sentinel-2",
    "url": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2021_3857/default/g/{z}/{y}/{x}.jpg",
    "acquisition_period": "2021 Cloudless Reference",
    "spatial_resolution": "10 m",
    "max_native_zoom": 15,
}

GIBS_LAYER_SPECS: List[Dict[str, Any]] = [
    {
        "id": "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1",
        "title": "NASA/JPL OPERA Sentinel-1 SAR Surface Water Extent",
        "sensor": "Sentinel-1A/B C-Band SAR (Cloud-Penetrating)",
        "category": "FLOOD_SAR",
        "spatial_resolution": "30 m",
        "default_matrix": "GoogleMapsCompatible_Level12",
        "max_zoom": 12,
        "ext": "png",
        "revisit_note": "Sentinel-1 SAR all-weather surface water overpass (6-12 day orbital cycle)",
    },
    {
        "id": "OPERA_L3_Dynamic_Surface_Water_Extent-HLS",
        "title": "NASA/JPL OPERA HLS Optical Surface Water Extent",
        "sensor": "Harmonized Landsat/Sentinel-2",
        "category": "FLOOD_OPTICAL",
        "spatial_resolution": "30 m",
        "default_matrix": "GoogleMapsCompatible_Level12",
        "max_zoom": 12,
        "ext": "png",
        "revisit_note": "Clear-sky optical surface water detection (cloud limited)",
    },
    {
        "id": "MODIS_Combined_Flood_3-Day",
        "title": "NASA MODIS 3-Day Flood & Surface Water Composite",
        "sensor": "MODIS Terra+Aqua",
        "category": "FLOOD_OPTICAL",
        "spatial_resolution": "250 m",
        "default_matrix": "GoogleMapsCompatible_Level9",
        "max_zoom": 9,
        "ext": "png",
        "revisit_note": "3-day optical flood vs reference water composite (cloud-affected during storms)",
    },
    {
        "id": "VIIRS_NOAA20_CorrectedReflectance_TrueColor",
        "title": "NASA VIIRS NOAA-20 Daily True Color",
        "sensor": "VIIRS / NOAA-20",
        "category": "TRUE_COLOR",
        "spatial_resolution": "375 m",
        "default_matrix": "GoogleMapsCompatible_Level9",
        "max_zoom": 9,
        "ext": "jpg",
        "revisit_note": "Daily polar overpass (~1-3h NRT processing latency; synoptic overview only)",
    },
    {
        "id": "MODIS_Aqua_CorrectedReflectance_TrueColor",
        "title": "NASA MODIS Aqua Daily True Color",
        "sensor": "MODIS / Aqua",
        "category": "TRUE_COLOR",
        "spatial_resolution": "250 m",
        "default_matrix": "GoogleMapsCompatible_Level9",
        "max_zoom": 9,
        "ext": "jpg",
        "revisit_note": "Daily afternoon overpass (~2-4h processing latency)",
    },
    {
        "id": "MODIS_Terra_CorrectedReflectance_TrueColor",
        "title": "NASA MODIS Terra Daily True Color",
        "sensor": "MODIS / Terra",
        "category": "TRUE_COLOR",
        "spatial_resolution": "250 m",
        "default_matrix": "GoogleMapsCompatible_Level9",
        "max_zoom": 9,
        "ext": "jpg",
        "revisit_note": "Daily morning overpass (archive/latest available date per GIBS)",
    },
    {
        "id": "IMERG_Precipitation_Rate_30min",
        "title": "NASA GPM IMERG 30-Min Precipitation Rate",
        "sensor": "GPM IMERG",
        "category": "PRECIPITATION",
        "spatial_resolution": "0.1 deg (~10 km)",
        "default_matrix": "GoogleMapsCompatible_Level6",
        "max_zoom": 6,
        "ext": "png",
        "revisit_note": "30-minute satellite rainfall product (~4h NRT latency)",
    },
]

_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Tuple[float, Any]] = {}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def clear_satellite_cache() -> None:
    """Clear in-memory satellite provider caches (used by automated tests)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def _cache_get(key: str) -> Optional[Any]:
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if not entry:
            return None
        expires_at, val = entry
        if time.monotonic() > expires_at:
            _CACHE.pop(key, None)
            return None
        return val


def _cache_set(key: str, val: Any, ttl_seconds: float) -> Any:
    with _CACHE_LOCK:
        _CACHE[key] = (time.monotonic() + max(1.0, float(ttl_seconds)), val)
    return val


def _iso_utc(dt: Optional[datetime.datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    else:
        dt = dt.astimezone(datetime.timezone.utc)
    return dt.isoformat()


def _safe_error_message(prefix: str, exc: Exception) -> str:
    """Return a clean provider error message guaranteed never to expose configured API secrets."""
    raw = str(exc or type(exc).__name__)
    secret = getattr(config, "NASA_FIRMS_MAP_KEY", "") or ""
    if secret:
        raw = raw.replace(secret, "[REDACTED]")
    return f"{prefix}: {type(exc).__name__}" if secret and "[REDACTED]" in raw else f"{prefix}: {raw}"


def validate_coordinates(lat: Any, lng: Any) -> Tuple[float, float]:
    """Validate WGS84 coordinates strictly and reject NaN/inf/out-of-range."""
    try:
        flat = float(lat)
        flng = float(lng)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid coordinates provided.") from exc
    if not (math.isfinite(flat) and math.isfinite(flng)):
        raise ValueError("Coordinates must be finite numbers.")
    if not (-90.0 <= flat <= 90.0 and -180.0 <= flng <= 180.0):
        raise ValueError("Coordinates are outside valid WGS84 range.")
    return round(flat, 6), round(flng, 6)


def parse_gibs_capabilities_xml(xml_text: str) -> Dict[str, Dict[str, str]]:
    """Parse exact <Default> observation dates and tile matrix sets from NASA GIBS WMTSCapabilities.xml."""
    parsed: Dict[str, Dict[str, str]] = {}
    root = ET.fromstring(xml_text)
    wanted = {spec["id"] for spec in GIBS_LAYER_SPECS}

    for elem in root.iter():
        if not elem.tag.endswith("Layer"):
            continue
        identifier = None
        default_time = None
        matrix_set = None
        for child in elem:
            tag = child.tag.split("}", 1)[-1]
            if tag == "Identifier" and child.text:
                identifier = child.text.strip()
            elif tag == "Dimension":
                dim_id = None
                dim_default = None
                for dchild in child:
                    dtag = dchild.tag.split("}", 1)[-1]
                    if dtag == "Identifier" and dchild.text:
                        dim_id = dchild.text.strip()
                    elif dtag == "Default" and dchild.text:
                        dim_default = dchild.text.strip()
                if (dim_id or "").lower() == "time" and dim_default:
                    default_time = dim_default
            elif tag == "TileMatrixSetLink":
                for mchild in child:
                    mtag = mchild.tag.split("}", 1)[-1]
                    if mtag == "TileMatrixSet" and mchild.text and not matrix_set:
                        matrix_set = mchild.text.strip()
        if identifier and identifier in wanted:
            parsed[identifier] = {
                "default_time": default_time or "",
                "tile_matrix_set": matrix_set or "",
            }
    return parsed


def fetch_gibs_catalog(imagery_date: Optional[str] = None) -> Dict[str, Any]:
    """Fetch NASA GIBS metadata + layer tile templates with true observation dates and freshness classification."""
    requested_date = imagery_date.strip() if isinstance(imagery_date, str) and imagery_date.strip() else None
    if requested_date and not _DATE_RE.match(requested_date):
        raise ValueError("imagery_date must use YYYY-MM-DD format.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "NASA GIBS / Worldview (EOSDIS)",
            "status": "DISABLED",
            "fetched_at": now_iso,
            "is_live": False,
            "requested_date": requested_date,
            "layers": [],
            "error": "External data fetching is disabled (ENABLE_EXTERNAL_DATA=false).",
        }

    caps_cache = _cache_get("gibs_caps")
    caps_error = None
    if caps_cache is None:
        try:
            with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                resp = client.get(GIBS_CAPABILITIES_URL)
                resp.raise_for_status()
                caps_map = parse_gibs_capabilities_xml(resp.text)
                caps_cache = _cache_set(
                    "gibs_caps",
                    {"layers": caps_map, "fetched_at": now_iso},
                    ttl_seconds=3600.0,
                )
        except Exception as exc:
            caps_error = _safe_error_message("NASA GIBS capabilities unavailable", exc)
            caps_cache = {"layers": {}, "fetched_at": now_iso}

    caps_layers = caps_cache.get("layers") or {}
    layers_out: List[Dict[str, Any]] = []
    for spec in GIBS_LAYER_SPECS:
        cap = caps_layers.get(spec["id"]) or {}
        latest_obs = cap.get("default_time") or None
        matrix = cap.get("tile_matrix_set") or spec["default_matrix"]

        selected_obs: Optional[str] = None
        freshness_tier = "UNAVAILABLE"
        tile_url_template = None

        if latest_obs:
            if requested_date:
                # Preserve exact timestamp suffix for sub-daily IMERG if needed, else use YYYY-MM-DD
                if "T" in latest_obs and len(requested_date) == 10 and not latest_obs.startswith(requested_date):
                    selected_obs = f"{requested_date}T12:00:00Z"
                else:
                    selected_obs = latest_obs if latest_obs.startswith(requested_date) else requested_date
                latest_day = latest_obs[:10]
                freshness_tier = (
                    "NEAR_REAL_TIME_SATELLITE"
                    if requested_date >= latest_day
                    else "HISTORICAL_SATELLITE"
                )
            else:
                selected_obs = latest_obs
                freshness_tier = "NEAR_REAL_TIME_SATELLITE"

            tile_url_template = (
                f"https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/"
                f"{spec['id']}/default/{selected_obs}/{matrix}/{{z}}/{{y}}/{{x}}.{spec['ext']}"
            )

        layers_out.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "sensor": spec["sensor"],
                "category": spec["category"],
                "provider": "NASA GIBS / Worldview (EOSDIS)",
                "source_category": "SATELLITE_OBSERVATION",
                "spatial_resolution": spec["spatial_resolution"],
                "revisit_note": spec["revisit_note"],
                "tile_matrix_set": matrix,
                "max_zoom": spec["max_zoom"],
                "format": spec["ext"],
                "latest_observation_date": latest_obs,
                "selected_observation_date": selected_obs,
                "published_at": caps_cache.get("fetched_at"),
                "freshness_tier": freshness_tier,
                "is_live": False,
                "status": "AVAILABLE" if tile_url_template else "UNAVAILABLE",
                "tile_url_template": tile_url_template,
                "attribution": "NASA EOSDIS GIBS (near-real-time / archived satellite imagery, non-video)",
            }
        )

    available_count = sum(1 for item in layers_out if item["status"] == "AVAILABLE")
    return {
        "provider": "NASA GIBS / Worldview (EOSDIS)",
        "status": "AVAILABLE" if available_count > 0 else "UNAVAILABLE",
        "fetched_at": caps_cache.get("fetched_at") or now_iso,
        "is_live": False,
        "requested_date": requested_date,
        "available_layers_count": available_count,
        "layers": layers_out,
        "error": caps_error,
    }


def fetch_rainviewer_radar() -> Dict[str, Any]:
    """Fetch RainViewer precipitation radar frame metadata and tile template."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "RainViewer Weather Radar",
            "status": "DISABLED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "fetched_at": now_iso,
            "error": "External data fetching is disabled.",
        }

    cached = _cache_get("rainviewer_maps")
    if cached is not None:
        return cached

    try:
        with httpx.Client(timeout=config.SATELLITE_TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = client.get(RAINVIEWER_MAPS_URL)
            resp.raise_for_status()
            data = resp.json()

        host = str(data.get("host") or "https://tilecache.rainviewer.com").rstrip("/")
        past = ((data.get("radar") or {}).get("past") or [])
        if not past:
            return _cache_set(
                "rainviewer_maps",
                {
                    "provider": "RainViewer Weather Radar",
                    "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
                    "status": "UNAVAILABLE",
                    "is_live": False,
                    "freshness_tier": "UNAVAILABLE",
                    "fetched_at": now_iso,
                    "error": "No radar mosaic frames returned by RainViewer.",
                },
                ttl_seconds=120.0,
            )

        latest = past[-1]
        epoch = int(latest.get("time"))
        path = str(latest.get("path") or "")
        obs_dt = datetime.datetime.fromtimestamp(epoch, tz=datetime.timezone.utc)
        frames = [
            {
                "observation_time": datetime.datetime.fromtimestamp(int(f["time"]), tz=datetime.timezone.utc).isoformat(),
                "tile_url_template": f"{host}{f['path']}/256/{{z}}/{{x}}/{{y}}/2/1_1.png",
            }
            for f in past[-3:]
            if isinstance(f, dict) and f.get("time") and f.get("path")
        ]
        result = {
            "provider": "RainViewer Global Weather Radar",
            "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
            "status": "AVAILABLE",
            "is_live": False,
            "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
            "spatial_resolution": "~1 km radar mosaic (RainViewer max tile zoom 7)",
            "observation_time": obs_dt.isoformat(),
            "fetched_at": now_iso,
            "tile_url_template": f"{host}{path}/256/{{z}}/{{x}}/{{y}}/2/1_1.png",
            "recent_frames": frames,
            "attribution": "RainViewer Weather Radar (composite observation; periodic updates)",
            "error": None,
        }
        return _cache_set("rainviewer_maps", result, ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
    except Exception as exc:
        return {
            "provider": "RainViewer Global Weather Radar",
            "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
            "status": "UNAVAILABLE",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "fetched_at": now_iso,
            "error": _safe_error_message("RainViewer unavailable", exc),
        }


def parse_firms_csv(csv_text: str, lat: float, lng: float) -> List[Dict[str, Any]]:
    """Parse NASA FIRMS CSV rows, deduplicate co-located detections, and attach distance_km."""
    deduped: Dict[Tuple[float, float, Optional[str], str], Dict[str, Any]] = {}
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    for row in reader:
        try:
            hlat = float(row.get("latitude", ""))
            hlng = float(row.get("longitude", ""))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(hlat) and math.isfinite(hlng)):
            continue
        acq_date = (row.get("acq_date") or "").strip()
        acq_time = (row.get("acq_time") or "").strip().zfill(4)
        obs_iso = None
        if _DATE_RE.match(acq_date):
            hh = acq_time[:2] if len(acq_time) == 4 else "00"
            mm = acq_time[2:4] if len(acq_time) == 4 else "00"
            obs_iso = f"{acq_date}T{hh}:{mm}:00Z"

        brightness = row.get("bright_ti4") or row.get("brightness")
        frp_raw = row.get("frp")
        satellite_name = (row.get("satellite") or "VIIRS").strip()
        frp_val = float(frp_raw) if frp_raw else None
        cand = {
            "latitude": round(hlat, 6),
            "longitude": round(hlng, 6),
            "distance_km": round(haversine_km(lat, lng, hlat, hlng), 2),
            "brightness_k": float(brightness) if brightness else None,
            "frp_mw": frp_val,
            "confidence": (row.get("confidence") or "unknown").strip(),
            "satellite": satellite_name,
            "instrument": (row.get("instrument") or "VIIRS").strip(),
            "daynight": (row.get("daynight") or "").strip(),
            "observation_time": obs_iso,
            "provider": "NASA FIRMS (VIIRS SNPP NRT)",
            "source_category": "SATELLITE_OBSERVATION",
            "is_verified_emergency": False,
        }
        dkey = (round(hlat, 4), round(hlng, 4), obs_iso, satellite_name)
        existing = deduped.get(dkey)
        if existing is None or ((frp_val or 0.0) > (existing.get("frp_mw") or 0.0)):
            deduped[dkey] = cand

    hotspots = list(deduped.values())
    hotspots.sort(key=lambda item: item["distance_km"])
    return hotspots


def fetch_firms_hotspots(lat: float, lng: float) -> Dict[str, Any]:
    """Fetch NASA FIRMS active thermal anomalies if server MAP_KEY is configured; never fake hotspots."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "NASA FIRMS (VIIRS NRT 375m)",
            "source_category": "SATELLITE_OBSERVATION",
            "status": "DISABLED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "spatial_resolution": "375 m",
            "fetched_at": now_iso,
            "hotspots": [],
            "message": "External data fetching is disabled.",
        }

    api_key = config.NASA_FIRMS_MAP_KEY
    if not api_key:
        return {
            "provider": "NASA FIRMS (VIIRS NRT 375m)",
            "source_category": "SATELLITE_OBSERVATION",
            "status": "KEY_REQUIRED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "spatial_resolution": "375 m",
            "fetched_at": now_iso,
            "hotspots": [],
            "message": (
                "Server-side NASA_FIRMS_MAP_KEY not configured; NASA FIRMS VIIRS thermal anomaly detections are unavailable "
                "(requires free Earthdata MAP_KEY in backend environment — never exposed to browser)."
            ),
        }

    cache_key = f"firms_csv_{CHENNAI_CMA_BBOX}"
    csv_text = _cache_get(cache_key)
    if csv_text is None:
        url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{api_key}/VIIRS_SNPP_NRT/{CHENNAI_CMA_BBOX}/2"
        try:
            with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
                csv_text = resp.text
            if "Invalid MAP_KEY" in csv_text or "Exceeding" in csv_text:
                return {
                    "provider": "NASA FIRMS (VIIRS NRT 375m)",
                    "source_category": "SATELLITE_OBSERVATION",
                    "status": "UNAVAILABLE",
                    "is_live": False,
                    "freshness_tier": "UNAVAILABLE",
                    "spatial_resolution": "375 m",
                    "fetched_at": now_iso,
                    "hotspots": [],
                    "message": "NASA FIRMS API rejected MAP_KEY or rate limit exceeded.",
                }
            _cache_set(cache_key, csv_text, ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
        except Exception:
            # Never log/echo api_key in exception message
            return {
                "provider": "NASA FIRMS (VIIRS NRT 375m)",
                "source_category": "SATELLITE_OBSERVATION",
                "status": "UNAVAILABLE",
                "is_live": False,
                "freshness_tier": "UNAVAILABLE",
                "spatial_resolution": "375 m",
                "fetched_at": now_iso,
                "hotspots": [],
                "message": "NASA FIRMS endpoint temporarily unreachable or timed out.",
            }

    hotspots = parse_firms_csv(csv_text, lat, lng)
    latest_obs = max((h["observation_time"] for h in hotspots if h.get("observation_time")), default=None)
    return {
        "provider": "NASA FIRMS (VIIRS NRT 375m)",
        "source_category": "SATELLITE_OBSERVATION",
        "status": "AVAILABLE",
        "is_live": False,
        "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
        "spatial_resolution": "375 m",
        "observation_window": "Last 48 hours (Chennai CMA bounding box)",
        "latest_observation_time": latest_obs,
        "fetched_at": now_iso,
        "hotspots": hotspots,
        "message": (
            f"{len(hotspots)} satellite thermal anomaly pixel(s) detected in CMA over last 48h (unverified thermal signal — not an official fire confirmation)."
            if hotspots
            else "0 VIIRS NRT thermal anomalies detected inside Chennai CMA over the last 48 hours."
        ),
    }


def fetch_eonet_events(lat: float, lng: float) -> Dict[str, Any]:
    """Fetch open NASA EONET v3 natural hazard events and filter for Chennai/India region."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "NASA EONET v3",
            "source_category": "SATELLITE_OBSERVATION",
            "status": "DISABLED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "fetched_at": now_iso,
            "events": [],
        }

    raw = _cache_get("nasa_eonet_open")
    if raw is None:
        try:
            with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                resp = client.get(
                    NASA_EONET_EVENTS_URL,
                    params={"status": "open", "limit": 50},
                    headers={"Accept": "application/json"},
                )
                resp.raise_for_status()
                raw = _cache_set("nasa_eonet_open", resp.json(), ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
        except Exception as exc:
            return {
                "provider": "NASA EONET v3",
                "source_category": "SATELLITE_OBSERVATION",
                "status": "UNAVAILABLE",
                "is_live": False,
                "freshness_tier": "UNAVAILABLE",
                "fetched_at": now_iso,
                "events": [],
                "error": _safe_error_message("NASA EONET unavailable", exc),
            }

    regional: List[Dict[str, Any]] = []
    for ev in raw.get("events") or []:
        geoms = ev.get("geometry") or []
        latest_geom = geoms[-1] if geoms else {}
        coords = latest_geom.get("coordinates") if isinstance(latest_geom, dict) else None
        ev_lat = ev_lng = dist_km = None
        if isinstance(coords, list) and len(coords) >= 2:
            try:
                ev_lng = float(coords[0])
                ev_lat = float(coords[1])
                dist_km = round(haversine_km(lat, lng, ev_lat, ev_lng), 1)
            except (TypeError, ValueError):
                ev_lat = ev_lng = dist_km = None

        in_india_region = (
            ev_lat is not None
            and ev_lng is not None
            and ((6.0 <= ev_lat <= 37.0 and 68.0 <= ev_lng <= 98.0) or (dist_km is not None and dist_km <= 1500.0))
        )
        if not in_india_region:
            continue

        regional.append(
            {
                "id": ev.get("id"),
                "title": ev.get("title"),
                "categories": [c.get("title") for c in (ev.get("categories") or []) if c.get("title")],
                "observation_time": latest_geom.get("date"),
                "latitude": round(ev_lat, 5) if ev_lat is not None else None,
                "longitude": round(ev_lng, 5) if ev_lng is not None else None,
                "distance_km": dist_km,
                "sources": [s.get("id") for s in (ev.get("sources") or []) if s.get("id")],
                "link": ev.get("link"),
                "provider": "NASA EONET v3",
                "source_category": "SATELLITE_OBSERVATION",
                "is_live": False,
            }
        )
    regional.sort(key=lambda e: e.get("distance_km") if e.get("distance_km") is not None else 999999.0)
    return {
        "provider": "NASA EONET v3",
        "source_category": "SATELLITE_OBSERVATION",
        "status": "AVAILABLE",
        "is_live": False,
        "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
        "fetched_at": now_iso,
        "regional_count": len(regional),
        "total_open_global": len(raw.get("events") or []),
        "events": regional[:10],
        "error": None,
    }


def fetch_copernicus_ems(lat: float, lng: float) -> Dict[str, Any]:
    """Fetch public Copernicus Emergency Management Service (EMS) Rapid Mapping activations."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "Copernicus Emergency Management Service (EMS)",
            "source_category": "OFFICIAL_CONFIRMATION",
            "status": "DISABLED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "fetched_at": now_iso,
            "activations": [],
        }

    raw = _cache_get("copernicus_ems_recent")
    if raw is None:
        try:
            with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                resp = client.get(
                    COPERNICUS_EMS_ACTIVATIONS_URL,
                    params={"limit": 20},
                    headers={"Accept": "application/json"},
                )
                resp.raise_for_status()
                raw = _cache_set("copernicus_ems_recent", resp.json(), ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
        except Exception as exc:
            return {
                "provider": "Copernicus Emergency Management Service (EMS)",
                "source_category": "OFFICIAL_CONFIRMATION",
                "status": "UNAVAILABLE",
                "is_live": False,
                "freshness_tier": "UNAVAILABLE",
                "fetched_at": now_iso,
                "activations": [],
                "error": _safe_error_message("Copernicus EMS unavailable", exc),
            }

    regional_activations: List[Dict[str, Any]] = []
    latest_global: List[Dict[str, Any]] = []
    for row in raw.get("results") or []:
        countries = row.get("countries") or []
        country_codes = [c.get("short_name") for c in countries if isinstance(c, dict)]
        country_names = [c.get("name") for c in countries if isinstance(c, dict)]
        centroid = str(row.get("centroid") or "")
        clat = clng = dist_km = None
        if "POINT" in centroid:
            m = re.search(r"POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)", centroid)
            if m:
                clng = float(m.group(1))
                clat = float(m.group(2))
                dist_km = round(haversine_km(lat, lng, clat, clng), 1)

        cat = row.get("category") or {}
        item = {
            "code": row.get("code"),
            "name": row.get("name"),
            "category": cat.get("name") if isinstance(cat, dict) else str(cat or ""),
            "countries": country_names,
            "country_codes": country_codes,
            "activation_time": row.get("activationTime"),
            "last_update": row.get("lastUpdate"),
            "drm_phase": row.get("drmPhase"),
            "closed": bool(row.get("closed")),
            "aoi_count": row.get("n_aois"),
            "products_count": row.get("n_products"),
            "distance_km": dist_km,
            "source_url": f"https://mapping.emergency.copernicus.eu/activations/{row.get('code')}/"
            if row.get("code")
            else "https://mapping.emergency.copernicus.eu/activations/",
        }
        latest_global.append(item)
        if "IN" in country_codes or (dist_km is not None and dist_km <= 2000.0):
            regional_activations.append(item)

    return {
        "provider": "Copernicus Emergency Management Service (EMS)",
        "source_category": "OFFICIAL_CONFIRMATION",
        "status": "AVAILABLE",
        "is_live": False,
        "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
        "spatial_resolution": "Rapid Mapping event extent polygons (official EMS products)",
        "fetched_at": now_iso,
        "regional_india_activations": regional_activations,
        "latest_global_activations": latest_global[:5],
        "has_active_chennai_activation": any(
            not a.get("closed") and a.get("distance_km") is not None and a["distance_km"] <= 150.0
            for a in regional_activations
        ),
        "error": None,
    }


def _point_in_ring(lat: float, lng: float, ring: List[List[float]]) -> bool:
    """Ray-casting check for ring coordinates in [lng, lat] GeoJSON order."""
    if not ring or len(ring) < 3:
        return False
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        if ((yi > lat) != (yj > lat)) and (lng < (xj - xi) * (lat - yi) / ((yj - yi) if yj != yi else 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def collect_nearby_infrastructure(
    db: Session,
    lat: float,
    lng: float,
    radius_m: float = 2000.0,
    hazard_rings: Optional[List[List[List[float]]]] = None,
) -> Dict[str, Any]:
    """Query nearby Chennai GIS infrastructure & distinguish polygon intersection vs circular proximity."""
    layer_defs = [
        ("hospitals", ChennaiHospital, 20),
        ("schools", ChennaiSchool, 25),
        ("public_gathering_venues", ChennaiPublicGatheringVenue, 20),
        ("transport_hubs", ChennaiTransportHub, 15),
        ("fire_stations", ChennaiFireStation, 10),
        ("police_stations", ChennaiPoliceStation, 12),
        ("shelters", ChennaiShelter, 15),
        ("government_buildings", ChennaiGovernmentBuilding, 15),
        ("industrial_utilities", ChennaiIndustrialUtility, 15),
        ("localities", ChennaiLocality, 15),
        ("waterbodies", ChennaiWaterbody, 15),
        ("drains", ChennaiDrain, 15),
        ("parks", ChennaiPark, 12),
        ("roads", ChennaiRoad, 20),
    ]
    rings = hazard_rings or []
    nearby: Dict[str, Any] = {}
    counts: Dict[str, int] = {}
    intersecting_counts: Dict[str, int] = {}
    for key, model_cls, lim in layer_defs:
        res = geography._query_layer(
            db,
            model_cls,
            layer_name=key,
            scope="ALL",
            near_lat=lat,
            near_lng=lng,
            radius_m=radius_m,
            include_geometry=(key == "roads"),
            limit=lim,
        )
        items = res.get("items") or []
        enriched_items = []
        inter_n = 0
        for it in items:
            ilat, ilng = it.get("latitude"), it.get("longitude")
            intersects = bool(
                rings
                and ilat is not None
                and ilng is not None
                and any(_point_in_ring(float(ilat), float(ilng), r) for r in rings)
            )
            if intersects:
                inter_n += 1
            enriched_items.append({**it, "intersects_hazard_polygon": intersects})
        nearby[key] = enriched_items
        counts[key] = int(res.get("total") or len(items))
        intersecting_counts[key] = inter_n

    # Distinguish schools vs higher-education colleges/universities cleanly
    school_items = nearby.get("schools") or []
    nearby["colleges"] = [
        s
        for s in school_items
        if (s.get("category") or "").lower() in {"college", "university", "engineering_college", "medical_college", "polytechnic", "vocational"}
    ]
    counts["colleges"] = len(nearby["colleges"])

    # Nearest school campus assembly points (if within 5 km of incident)
    assembly_nearby: List[Dict[str, Any]] = []
    for ap in db.query(AssemblyPoint).all():
        if ap.latitude is None or ap.longitude is None:
            continue
        d_m = haversine_km(lat, lng, float(ap.latitude), float(ap.longitude)) * 1000.0
        if d_m <= max(radius_m, 5000.0):
            assembly_nearby.append(
                {
                    "id": ap.id,
                    "name": ap.name,
                    "zone_code": ap.zone_code,
                    "latitude": round(float(ap.latitude), 6),
                    "longitude": round(float(ap.longitude), 6),
                    "capacity": ap.capacity,
                    "elevation_m": ap.elevation_m,
                    "is_covered": bool(ap.is_covered),
                    "readiness_status": ap.readiness_status,
                    "distance_m": round(d_m, 1),
                }
            )
    assembly_nearby.sort(key=lambda a: a["distance_m"])
    nearby["assembly_points"] = assembly_nearby[:12]
    counts["assembly_points"] = len(assembly_nearby)

    # Nearest GCC Zone and Ward
    nearest_zone = (
        geography._query_layer(
            db,
            ChennaiZone,
            layer_name="zones",
            scope="ALL",
            near_lat=lat,
            near_lng=lng,
            radius_m=25000.0,
            include_geometry=False,
            limit=1,
        ).get("items")
        or []
    )
    nearest_ward = (
        geography._query_layer(
            db,
            ChennaiWard,
            layer_name="wards",
            scope="ALL",
            near_lat=lat,
            near_lng=lng,
            radius_m=15000.0,
            include_geometry=False,
            limit=1,
        ).get("items")
        or []
    )

    official_flood_count = db.query(ChennaiFloodZone.id).count()
    osm_flood_features = []
    try:
        flood_doc = geography._load_geojson_file(geography.DATA_PROCESSED_DIR / "osm_flood_tags.geojson")
        for feat in flood_doc.get("features") or []:
            props = feat.get("properties") or {}
            flat = props.get("latitude")
            flng = props.get("longitude")
            if flat is None or flng is None:
                continue
            d_km = haversine_km(lat, lng, float(flat), float(flng))
            if d_km * 1000.0 <= radius_m:
                osm_flood_features.append(
                    {
                        "name": props.get("name") or "OSM Flood-Tagged Feature",
                        "category": props.get("category") or "flood_prone",
                        "distance_m": round(d_km * 1000.0, 1),
                        "latitude": round(float(flat), 6),
                        "longitude": round(float(flng), 6),
                        "source": "OpenStreetMap Contributors (Community-Tagged, Unverified)",
                    }
                )
        osm_flood_features.sort(key=lambda x: x["distance_m"])
    except Exception:
        osm_flood_features = []

    return {
        "radius_m": radius_m,
        "administrative_context": {
            "nearest_zone": nearest_zone[0]["name"] if nearest_zone else None,
            "nearest_ward": nearest_ward[0]["name"] if nearest_ward else None,
            "zone_no": nearest_zone[0].get("zone_no") if nearest_zone else None,
            "ward_no": nearest_ward[0].get("ward_no") if nearest_ward else None,
        },
        "counts": counts,
        "intersecting_counts": intersecting_counts,
        "polygon_intersection_evaluated": bool(rings),
        "nearby": nearby,
        "flood_hazard_context": {
            "official_flood_polygons_count": official_flood_count,
            "official_polygons_available": official_flood_count > 0,
            "osm_community_flood_tags": osm_flood_features[:10],
            "note": (
                "Official GCC/TNSDMA flood inundation polygons loaded."
                if official_flood_count > 0
                else "Official GCC/TNSDMA flood polygons are unavailable in offline archive; showing nearby OpenStreetMap community waterbody/flood features and GloFAS river discharge separately."
            ),
        },
    }


def _build_advisory_assessment(
    disaster_category: Optional[str],
    severity_reported: Optional[str],
    firms: Dict[str, Any],
    eonet: Dict[str, Any],
    copernicus: Dict[str, Any],
    weather_ctx: Dict[str, Any],
    infra: Dict[str, Any],
) -> Dict[str, Any]:
    """Produce a transparent, explicitly non-authoritative advisory assessment across telemetry sources."""
    cat = (disaster_category or "GENERAL_EMERGENCY").upper()
    sev = (severity_reported or "UNKNOWN").upper()
    counts = infra.get("counts") or {}
    cw = (weather_ctx or {}).get("weather") or (weather_ctx or {}).get("current_weather") or {}
    rd = (weather_ctx or {}).get("flood") or (weather_ctx or {}).get("river_discharge") or {}
    elev = (weather_ctx or {}).get("elevation") or {}
    signals = (weather_ctx or {}).get("early_warning_signals") or []

    rain_mm = cw.get("precipitation_mm") if cw.get("precipitation_mm") is not None else cw.get("rain_mm")
    wind_kmh = cw.get("wind_speed_kmh")
    temp_c = cw.get("temperature_c")
    discharge_m3s = rd.get("current_river_discharge_m3s")
    if discharge_m3s is None:
        discharge_m3s = rd.get("river_discharge_m3s")
    elev_m = elev.get("elevation_m")
    hotspots_within_5km = [h for h in (firms.get("hotspots") or []) if h.get("distance_km", 999) <= 5.0]

    observations: List[str] = []
    if signals:
        for sig in signals:
            observations.append(f"Weather/Hydro signal: {sig.get('metric')}={sig.get('value')} ({sig.get('level')})")
    if rain_mm is not None:
        observations.append(f"Open-Meteo precipitation at incident pin: {rain_mm} mm/h")
    if discharge_m3s is not None:
        observations.append(f"GloFAS hydrological discharge estimate: {discharge_m3s} m3/s")
    if elev_m is not None:
        observations.append(f"Open-Meteo DEM terrain elevation at incident pin: {elev_m} m")
    if hotspots_within_5km:
        observations.append(
            f"NASA FIRMS detected {len(hotspots_within_5km)} VIIRS thermal anomaly pixel(s) within 5 km (requires field verification)"
        )
    if (eonet.get("regional_count") or 0) > 0:
        observations.append(f"NASA EONET lists {eonet['regional_count']} open natural event(s) in India/Bay of Bengal region")

    advisory_focus = "Standard Emergency Dispatch & Field Verification"
    if "FLOOD" in cat or "WATER" in cat or "CYCLONE" in cat:
        advisory_focus = "Flood & Drainage Exposure Check (cross-check Open-Meteo rain, IMERG precip & nearby waterbodies/shelters)"
    elif "FIRE" in cat:
        advisory_focus = "Thermal & Fire Station Mobilization Check (cross-check VIIRS FIRMS if configured & nearest fire stations)"

    return {
        "source_category": "MODEL_ASSESSMENT",
        "is_official_confirmation": False,
        "epistemic_label": "ADVISORY MODEL ESTIMATE — NOT AN OFFICIAL DISASTER CONFIRMATION",
        "disclaimer": (
            "Advisory synthesis merges unverified citizen report details, near-real-time satellite/weather context, and "
            "Chennai GIS proximity. Command officers must independently verify field conditions."
        ),
        "reported_category": cat,
        "reported_severity": sev,
        "advisory_focus": advisory_focus,
        "corroborating_signals": observations,
        "exposure_within_2km": {
            "hospitals": counts.get("hospitals", 0),
            "schools": counts.get("schools", 0),
            "shelters": counts.get("shelters", 0),
            "fire_stations": counts.get("fire_stations", 0),
            "police_stations": counts.get("police_stations", 0),
            "waterbodies": counts.get("waterbodies", 0),
        },
        "current_weather_snapshot": {
            "temperature_c": temp_c,
            "wind_speed_kmh": wind_kmh,
            "precipitation_mm": rain_mm,
        },
        "copernicus_local_activation": bool(copernicus.get("has_active_chennai_activation")),
    }


def build_operational_timeline(complaint: Complaint) -> List[Dict[str, Any]]:
    """Build the 8-stage Incident & Response Operational Timeline from actual backend timestamps/statuses."""
    track = complaint.response_track
    history = sorted(
        list(complaint.status_history or []),
        key=lambda h: h.changed_at or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc),
    )

    def _find_history_time(match_statuses: set[str], text_substr: Optional[str] = None) -> Optional[str]:
        for entry in history:
            st = (entry.status or "").upper()
            msg = (entry.public_message or "").lower()
            if st in match_statuses and (text_substr is None or text_substr in msg):
                return _iso_utc(entry.changed_at)
        return None

    submitted_ts = _iso_utc(complaint.submitted_at)
    received_ts = _find_history_time({"SUBMITTED", "UNDER_REVIEW"}) or submitted_ts
    assigned_ts = _find_history_time({"RESPONSE_DISPATCHED"}, "assigned") or _find_history_time({"VERIFIED"})
    dispatched_ts = _find_history_time({"RESPONSE_DISPATCHED"}) or (_iso_utc(track.updated_at) if track else None)

    resp_status = (track.response_status or "").upper() if track else ""
    gps_active_ts = (
        _iso_utc(track.last_gps_at or track.last_location_update)
        if track and (track.gps_available or track.last_gps_at or track.last_location_update)
        else None
    )
    approaching_ts = _find_history_time({"RESPONSE_DISPATCHED"}, "approaching") or (
        _iso_utc(track.last_location_update or track.updated_at)
        if resp_status in {"APPROACHING", "ARRIVED", "RESOLVED"}
        else None
    )
    arrived_ts = _find_history_time({"RESPONSE_DISPATCHED", "RESOLVED"}, "arrived") or (
        _iso_utc(track.last_location_update or track.updated_at) if resp_status == "ARRIVED" else None
    )
    completed_ts = _find_history_time({"RESOLVED"}) or (
        _iso_utc(track.updated_at) if complaint.status == "RESOLVED" or resp_status == "RESOLVED" else None
    )

    stages = [
        {
            "key": "EMERGENCY_REPORTED",
            "label": "Emergency reported",
            "completed": bool(submitted_ts),
            "timestamp": submitted_ts,
            "detail": f"Submitted via citizen portal ({complaint.location_source or 'UNSPECIFIED'})",
        },
        {
            "key": "RECEIVED_BY_CONTROL_CENTRE",
            "label": "Report received by control centre",
            "completed": bool(received_ts),
            "timestamp": received_ts,
            "detail": f"Complaint {complaint.complaint_ref} status: {complaint.status}",
        },
        {
            "key": "OFFICER_ASSIGNED",
            "label": "Officer assigned",
            "completed": bool(track and (track.assigned_officer_name or assigned_ts)),
            "timestamp": assigned_ts or dispatched_ts,
            "detail": (
                f"{track.assigned_officer_name} ({track.assigned_unit_label})"
                if track and track.assigned_officer_name
                else "Awaiting officer assignment"
            ),
        },
        {
            "key": "DISPATCH_INITIATED",
            "label": "Dispatch initiated",
            "completed": bool(dispatched_ts or resp_status in {"DISPATCHED", "EN_ROUTE", "APPROACHING", "ARRIVED", "RESOLVED"}),
            "timestamp": dispatched_ts,
            "detail": f"Dispatch state: {resp_status}" if track else "Not dispatched yet",
        },
        {
            "key": "VEHICLE_GPS_ACTIVE",
            "label": "Vehicle GPS active",
            "completed": bool(track and track.gps_available and gps_active_ts),
            "timestamp": gps_active_ts,
            "detail": (
                f"Source: {track.gps_source} ({'SIMULATED DEMO' if track.is_simulated else 'REAL OFFICER GPS'})"
                if track and track.gps_available
                else "Awaiting live officer GPS fix"
            ),
        },
        {
            "key": "OFFICER_APPROACHING",
            "label": "Officer approaching incident",
            "completed": resp_status in {"APPROACHING", "ARRIVED", "RESOLVED"} or bool(approaching_ts),
            "timestamp": approaching_ts,
            "detail": "Within < 250 m approach zone" if resp_status in {"APPROACHING", "ARRIVED", "RESOLVED"} else "Pending",
        },
        {
            "key": "OFFICER_ARRIVED",
            "label": "Officer arrived",
            "completed": resp_status in {"ARRIVED", "RESOLVED"} or bool(arrived_ts),
            "timestamp": arrived_ts,
            "detail": "Officer arrived at reported location" if resp_status in {"ARRIVED", "RESOLVED"} else "Pending",
        },
        {
            "key": "RESPONSE_COMPLETED",
            "label": "Response completed",
            "completed": complaint.status == "RESOLVED" or resp_status == "RESOLVED",
            "timestamp": completed_ts,
            "detail": "Emergency resolved and cleared" if (complaint.status == "RESOLVED" or resp_status == "RESOLVED") else "Active",
        },
    ]
    return stages


def fetch_gdacs_cyclones_and_floods(lat: float, lng: float) -> Dict[str, Any]:
    """Fetch authoritative GDACS/JTWC Tropical Cyclone & Flood alerts + track/cone geometry near India."""
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now_utc.isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "GDACS / JTWC (Global Disaster Alert and Coordination System)",
            "source_category": "OFFICIAL_CONFIRMATION",
            "status": "DISABLED",
            "is_live": False,
            "freshness_tier": "UNAVAILABLE",
            "fetched_at": now_iso,
            "cyclones": [],
            "floods": [],
            "active_cyclone_geometry": None,
        }

    cache_key = "gdacs_tc_fl_recent"
    raw = _cache_get(cache_key)
    if raw is None:
        from_day = (now_utc - datetime.timedelta(days=60)).strftime("%Y-%m-%d")
        to_day = (now_utc + datetime.timedelta(days=2)).strftime("%Y-%m-%d")
        try:
            with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                resp = client.get(
                    GDACS_SEARCH_URL,
                    params={"eventlist": "TC,FL", "fromDate": from_day, "toDate": to_day, "limit": 25},
                    headers={"Accept": "application/json", "User-Agent": "ChennaiDCC/2.0"},
                )
                resp.raise_for_status()
                raw = _cache_set(cache_key, resp.json(), ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
        except Exception as exc:
            return {
                "provider": "GDACS / JTWC (Global Disaster Alert and Coordination System)",
                "source_category": "OFFICIAL_CONFIRMATION",
                "status": "UNAVAILABLE",
                "is_live": False,
                "freshness_tier": "UNAVAILABLE",
                "fetched_at": now_iso,
                "cyclones": [],
                "floods": [],
                "active_cyclone_geometry": None,
                "error": _safe_error_message("GDACS unavailable", exc),
            }

    cyclones: List[Dict[str, Any]] = []
    floods: List[Dict[str, Any]] = []
    for feat in raw.get("features") or []:
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") if isinstance(geom, dict) else None
        elat = elng = dist_km = None
        if isinstance(coords, list) and len(coords) >= 2 and isinstance(coords[0], (int, float)):
            elng = float(coords[0])
            elat = float(coords[1])
            dist_km = round(haversine_km(lat, lng, elat, elng), 1)

        iso3 = str(props.get("iso3") or "").upper()
        country = str(props.get("country") or "")
        in_region = iso3 == "IND" or "india" in country.lower() or (dist_km is not None and dist_km <= 2200.0)
        if not in_region:
            continue

        sev = props.get("severitydata") or {}
        urls = props.get("url") or {}
        item = {
            "event_type": props.get("eventtype"),
            "event_id": props.get("eventid"),
            "episode_id": props.get("episodeid"),
            "name": props.get("eventname") or props.get("name"),
            "title": props.get("name") or props.get("description"),
            "alert_level": props.get("alertlevel"),
            "is_current": str(props.get("iscurrent") or "").lower() == "true",
            "country": country,
            "source": props.get("source") or "GDACS",
            "severity_value": sev.get("severity"),
            "severity_unit": sev.get("severityunit"),
            "severity_text": sev.get("severitytext"),
            "from_date": props.get("fromdate"),
            "to_date": props.get("todate"),
            "modified_at": props.get("datemodified"),
            "latitude": round(elat, 4) if elat is not None else None,
            "longitude": round(elng, 4) if elng is not None else None,
            "distance_km": dist_km,
            "geometry_url": urls.get("geometry"),
            "report_url": urls.get("report"),
        }
        if props.get("eventtype") == "TC":
            cyclones.append(item)
        elif props.get("eventtype") == "FL":
            floods.append(item)

    cyclones.sort(key=lambda x: (not x["is_current"], x.get("distance_km") if x.get("distance_km") is not None else 99999))
    floods.sort(key=lambda x: (not x["is_current"], x.get("distance_km") if x.get("distance_km") is not None else 99999))

    # Fetch authoritative track & forecast uncertainty cone for top active/regional cyclone
    active_cyclone_geometry = None
    top_tc = cyclones[0] if cyclones else None
    if top_tc and top_tc.get("geometry_url"):
        geom_cache_key = f"gdacs_geom_{top_tc['event_id']}_{top_tc['episode_id']}"
        cached_geom = _cache_get(geom_cache_key)
        if cached_geom is None:
            try:
                with httpx.Client(
                timeout=max(12.0, config.SATELLITE_TIMEOUT_SECONDS * 2.0),
                follow_redirects=True,
            ) as client:
                    gresp = client.get(top_tc["geometry_url"], headers={"Accept": "application/json", "User-Agent": "ChennaiDCC/2.0"})
                    gresp.raise_for_status()
                    gjson = gresp.json()
                track_lines: List[List[List[float]]] = []
                forecast_cones: List[List[List[float]]] = []
                wind_polygons: List[Dict[str, Any]] = []
                storm_points: List[Dict[str, Any]] = []
                for gf in gjson.get("features") or []:
                    gp = gf.get("properties") or {}
                    gg = gf.get("geometry") or {}
                    gtype = gg.get("type")
                    gcoords = gg.get("coordinates")
                    gclass = str(gp.get("Class") or "")
                    if gtype == "LineString" and isinstance(gcoords, list):
                        track_lines.append([[float(pt[1]), float(pt[0])] for pt in gcoords if len(pt) >= 2])
                    elif gtype == "Polygon" and isinstance(gcoords, list) and gcoords:
                        ring = [[float(pt[1]), float(pt[0])] for pt in gcoords[0] if len(pt) >= 2]
                        if "Cone" in gclass:
                            forecast_cones.append(ring)
                        else:
                            wind_polygons.append({"class_name": gclass, "coordinates": ring})
                    elif gtype == "MultiPolygon" and isinstance(gcoords, list):
                        for poly in gcoords:
                            if poly and len(poly) > 0:
                                ring = [[float(pt[1]), float(pt[0])] for pt in poly[0] if len(pt) >= 2]
                                if "Cone" in gclass:
                                    forecast_cones.append(ring)
                                else:
                                    wind_polygons.append({"class_name": gclass, "coordinates": ring})
                    elif gtype == "Point" and isinstance(gcoords, list) and len(gcoords) >= 2:
                        storm_points.append(
                            {
                                "latitude": float(gcoords[1]),
                                "longitude": float(gcoords[0]),
                                "label": gp.get("polygonlabel") or gclass,
                            }
                        )
                cached_geom = _cache_set(
                    geom_cache_key,
                    {
                        "event_id": top_tc["event_id"],
                        "event_name": top_tc["name"],
                        "source": top_tc["source"],
                        "alert_level": top_tc["alert_level"],
                        "is_current": top_tc["is_current"],
                        "from_date": top_tc["from_date"],
                        "to_date": top_tc["to_date"],
                        "modified_at": top_tc["modified_at"],
                        "track_lines": track_lines,
                        "forecast_cones": forecast_cones,
                        "wind_polygons": wind_polygons[:6],
                        "storm_points": storm_points[:16],
                    },
                    ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS,
                )
            except Exception:
                cached_geom = None
        active_cyclone_geometry = cached_geom

    return {
        "provider": "GDACS / JTWC (Global Disaster Alert and Coordination System)",
        "source_category": "OFFICIAL_CONFIRMATION",
        "status": "AVAILABLE",
        "is_live": False,
        "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
        "fetched_at": now_iso,
        "cyclones": cyclones[:5],
        "floods": floods[:5],
        "has_active_cyclone_in_region": any(c["is_current"] for c in cyclones),
        "active_cyclone_geometry": active_cyclone_geometry,
        "error": None,
    }


def fetch_open_meteo_rainfall_summary(lat: float, lng: float) -> Dict[str, Any]:
    """Fetch 24h observed + 24h forecast rainfall accumulations and wind gusts via Open-Meteo."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not config.ENABLE_EXTERNAL_DATA:
        return {
            "provider": "Open-Meteo Hourly Precipitation & Wind",
            "status": "DISABLED",
            "fetched_at": now_iso,
        }

    lat_r = round(lat, 3)
    lng_r = round(lng, 3)
    ckey = f"om_rain_24h_{lat_r}_{lng_r}"
    cached = _cache_get(ckey)
    if cached is not None:
        return cached

    try:
        with httpx.Client(timeout=config.SATELLITE_TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = client.get(
                OPEN_METEO_FORECAST_URL,
                params={
                    "latitude": lat_r,
                    "longitude": lng_r,
                    "hourly": "precipitation,rain,precipitation_probability,wind_speed_10m,wind_gusts_10m",
                    "past_days": 1,
                    "forecast_days": 2,
                    "timezone": "UTC",
                },
            )
            resp.raise_for_status()
            raw = resp.json()

        hourly = raw.get("hourly") or {}
        times = hourly.get("time") or []
        precip = hourly.get("precipitation") or []
        probs = hourly.get("precipitation_probability") or []
        gusts = hourly.get("wind_gusts_10m") or []

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        now_prefix = now_utc.strftime("%Y-%m-%dT%H:00")

        past_vals: List[float] = []
        next_vals: List[float] = []
        next_probs: List[float] = []
        next_gusts: List[float] = []
        for idx, tstr in enumerate(times):
            pval = float(precip[idx]) if idx < len(precip) and precip[idx] is not None else 0.0
            if tstr <= now_prefix:
                past_vals.append(pval)
            else:
                if len(next_vals) < 24:
                    next_vals.append(pval)
                    if idx < len(probs) and probs[idx] is not None:
                        next_probs.append(float(probs[idx]))
                    if idx < len(gusts) and gusts[idx] is not None:
                        next_gusts.append(float(gusts[idx]))

        past_24h = round(sum(past_vals[-24:]), 2)
        next_24h = round(sum(next_vals), 2)
        peak_rate = round(max([0.0, *next_vals, *past_vals[-24:]]), 2)
        max_gust = round(max([0.0, *next_gusts]), 1)
        max_prob = round(max([0.0, *next_probs]), 0)

        intensity_band = "DRY"
        if peak_rate >= 30.0 or next_24h >= 64.5:
            intensity_band = "HEAVY"
        elif peak_rate >= 7.5 or next_24h >= 15.6:
            intensity_band = "MODERATE"
        elif peak_rate >= 0.5 or next_24h >= 2.5:
            intensity_band = "LIGHT"

        res = {
            "provider": "Open-Meteo Hourly NWP (ECMWF/GFS blend)",
            "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
            "status": "AVAILABLE",
            "is_live": False,
            "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
            "fetched_at": now_iso,
            "forecast_valid_from": times[len(past_vals)] if len(past_vals) < len(times) else now_iso,
            "forecast_valid_until": times[min(len(times) - 1, len(past_vals) + 23)] if times else None,
            "past_24h_precip_mm": past_24h,
            "next_24h_precip_mm": next_24h,
            "peak_hourly_rain_mm": peak_rate,
            "max_precip_probability_pct": max_prob,
            "max_wind_gust_kmh": max_gust,
            "intensity_band": intensity_band,
        }
        return _cache_set(ckey, res, ttl_seconds=config.SATELLITE_CACHE_TTL_SECONDS)
    except Exception as exc:
        return {
            "provider": "Open-Meteo Hourly NWP",
            "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
            "status": "UNAVAILABLE",
            "fetched_at": now_iso,
            "error": _safe_error_message("Open-Meteo rainfall accumulation unavailable", exc),
        }


def _build_domain_detection_engines(
    *,
    lat: float,
    lng: float,
    disaster_category: Optional[str],
    severity_reported: Optional[str],
    gibs: Dict[str, Any],
    rainviewer: Dict[str, Any],
    firms: Dict[str, Any],
    eonet: Dict[str, Any],
    copernicus: Dict[str, Any],
    gdacs: Dict[str, Any],
    rainfall_summary: Dict[str, Any],
    weather_ctx: Dict[str, Any],
    infra: Dict[str, Any],
    advisory: Dict[str, Any],
) -> Dict[str, Any]:
    """Assemble purpose-specific Flood, Fire, Cyclone/Rainfall & Evidence Panel outputs."""
    layers_by_id = {l["id"]: l for l in (gibs.get("layers") or [])}
    s1_sar = layers_by_id.get("OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1")
    modis_flood = layers_by_id.get("MODIS_Combined_Flood_3-Day")
    imerg = layers_by_id.get("IMERG_Precipitation_Rate_30min")

    flood_ctx = (weather_ctx or {}).get("flood") or {}
    elev_ctx = (weather_ctx or {}).get("elevation") or {}
    discharge_now = flood_ctx.get("current_river_discharge_m3s")
    discharge_max = flood_ctx.get("forecast_3d_max_discharge_m3s")
    elev_m = elev_ctx.get("elevation_m")

    cop_floods = [
        a
        for a in (copernicus.get("regional_india_activations") or [])
        if "flood" in str(a.get("category") or "").lower()
    ]
    gdacs_floods = gdacs.get("floods") or []
    osm_flood_tags = (infra.get("flood_hazard_context") or {}).get("osm_community_flood_tags") or []
    counts = infra.get("counts") or {}

    flood_signals = []
    if s1_sar and s1_sar.get("status") == "AVAILABLE":
        flood_signals.append(f"NASA/JPL OPERA Sentinel-1 SAR ({s1_sar.get('selected_observation_date')})")
    if modis_flood and modis_flood.get("status") == "AVAILABLE":
        flood_signals.append(f"MODIS 3-Day Flood ({modis_flood.get('selected_observation_date')})")
    if discharge_now is not None and float(discharge_now) >= 100.0:
        flood_signals.append(f"Elevated GloFAS discharge ({discharge_now} m³/s)")
    if cop_floods:
        flood_signals.append(f"{len(cop_floods)} Copernicus EMS flood activation(s) in India")
    if gdacs_floods:
        flood_signals.append(f"{len(gdacs_floods)} GDACS regional flood alert(s)")

    flood_confidence = "BASELINE_MONITORING"
    if copernicus.get("has_active_chennai_activation") or (discharge_now and float(discharge_now) >= 150.0):
        flood_confidence = "ELEVATED_EVIDENCE"
    elif (rainfall_summary.get("next_24h_precip_mm") or 0) >= 15.0 or osm_flood_tags:
        flood_confidence = "MODERATE_CONTEXT"

    flood_detection = {
        "layer_key": "flood_extent",
        "title": "Flood & Surface Water Detection",
        "status": "AVAILABLE" if (s1_sar or modis_flood) else "UNAVAILABLE",
        "confidence": flood_confidence,
        "sar_layer": s1_sar,
        "optical_flood_layer": modis_flood,
        "copernicus_flood_activations": cop_floods,
        "gdacs_flood_alerts": gdacs_floods,
        "glofas_discharge_m3s": discharge_now,
        "glofas_3d_max_m3s": discharge_max,
        "dem_elevation_m": elev_m,
        "permanent_waterbodies_within_2km": counts.get("waterbodies", 0),
        "storm_drains_within_2km": counts.get("drains", 0),
        "osm_community_flood_spots_within_2km": len(osm_flood_tags),
        "official_gcc_flood_polygons_loaded": bool((infra.get("flood_hazard_context") or {}).get("official_polygons_available")),
        "signals": flood_signals,
        "scientific_limitation": (
            "Sentinel-1 C-band SAR penetrates cloud cover (30 m resolution, 6-12 day revisit), while MODIS Flood is cloud-limited. "
            "Neither product directly measures urban street water depth; cross-check against permanent Chennai waterbodies and field reports."
        ),
    }

    # Nearest facility enrichment for thermal hotspots if present
    schools = (infra.get("nearby") or {}).get("schools") or []
    hospitals = (infra.get("nearby") or {}).get("hospitals") or []
    enriched_hotspots = []
    for hs in firms.get("hotspots") or []:
        nearest_school = None
        if schools:
            best_s = min(schools, key=lambda s: haversine_km(hs["latitude"], hs["longitude"], s["latitude"], s["longitude"]))
            nearest_school = f"{best_s['name']} ({round(haversine_km(hs['latitude'], hs['longitude'], best_s['latitude'], best_s['longitude']), 2)} km)"
        nearest_hosp = None
        if hospitals:
            best_h = min(hospitals, key=lambda h: haversine_km(hs["latitude"], hs["longitude"], h["latitude"], h["longitude"]))
            nearest_hosp = f"{best_h['name']} ({round(haversine_km(hs['latitude'], hs['longitude'], best_h['latitude'], best_h['longitude']), 2)} km)"
        enriched_hotspots.append({**hs, "nearest_school": nearest_school, "nearest_hospital": nearest_hosp})

    fire_detection = {
        **firms,
        "hotspots": enriched_hotspots,
        "schools_within_2km": counts.get("schools", 0),
        "fire_stations_within_2km": counts.get("fire_stations", 0),
        "scientific_limitation": (
            "Satellite VIIRS thermal pixels (375 m) flag industrial heat/flare sources as well as fires; "
            "they are unverified thermal detections distinct from citizen emergency reports."
        ),
    }

    cw = (weather_ctx or {}).get("weather") or {}
    cyclone_and_rainfall = {
        "status": "AVAILABLE" if (rainfall_summary.get("status") == "AVAILABLE" or rainviewer.get("status") == "AVAILABLE" or gdacs.get("status") == "AVAILABLE") else "UNAVAILABLE",
        "current_weather": cw,
        "rainfall_accumulation": rainfall_summary,
        "radar_mosaic": rainviewer,
        "imerg_satellite_precip": imerg,
        "gdacs_cyclones": gdacs,
        "has_authoritative_cyclone_cone": bool(gdacs.get("active_cyclone_geometry")),
        "scientific_limitation": (
            "Rainfall accumulation combines Open-Meteo ECMWF/GFS forecasts with RainViewer radar and GPM IMERG (~10 km). "
            "Cyclone tracks and uncertainty cones are shown strictly when issued by JTWC/GDACS."
        ),
    }

    evidence_panel = {
        "reported_emergency_type": disaster_category or "UNSPECIFIED",
        "reported_severity": severity_reported or "UNKNOWN",
        "actual_coordinates": {"latitude": lat, "longitude": lng},
        "administrative_context": infra.get("administrative_context"),
        "latest_satellite_observation": (
            f"{s1_sar['sensor']} water extent ({s1_sar.get('selected_observation_date')}); "
            f"VIIRS True Color ({(layers_by_id.get('VIIRS_NOAA20_CorrectedReflectance_TrueColor') or {}).get('selected_observation_date') or 'N/A'})"
            if s1_sar
            else "Sentinel-2 Cloudless basemap + NRT weather radar"
        ),
        "detected_hazards": {
            "firms_thermal_hotspots_count": len(enriched_hotspots),
            "eonet_regional_events_count": eonet.get("regional_count", 0),
            "copernicus_india_activations_count": len(copernicus.get("regional_india_activations") or []),
            "gdacs_cyclones_count": len(gdacs.get("cyclones") or []),
            "gdacs_floods_count": len(gdacs_floods),
        },
        "exposed_infrastructure_within_2km": counts,
        "evacuation_and_access_summary": {
            "shelters_within_2km": counts.get("shelters", 0),
            "assembly_points_nearby": counts.get("assembly_points", 0),
            "transport_hubs_within_2km": counts.get("transport_hubs", 0),
            "public_gathering_venues_within_2km": counts.get("public_gathering_venues", 0),
            "industrial_utilities_within_2km": counts.get("industrial_utilities", 0),
            "roads_indexed_within_2km": counts.get("roads", 0),
            "localities_within_2km": counts.get("localities", 0),
            "crowd_occupancy_disclaimer": (
                "Static venue capacities reflect only source-listed design figures (NULL if unavailable); "
                "live crowd occupancy is never inferred from mapped POI presence."
            ),
        },
        "data_confidence_and_freshness": {
            "flood_confidence": flood_confidence,
            "basemap_freshness": "HISTORICAL_CLOUDLESS_MOSAIC (2024 Sentinel-2)",
            "radar_observation_time": rainviewer.get("observation_time"),
            "sar_observation_date": s1_sar.get("selected_observation_date") if s1_sar else None,
        },
        "source_attributions": [
            "EOX / ESA Copernicus Sentinel-2 Cloudless",
            "Esri / Maxar World Imagery",
            "NASA EOSDIS GIBS (OPERA Sentinel-1 SAR, VIIRS NOAA-20, MODIS, GPM IMERG)",
            "RainViewer Weather Radar",
            "GDACS / JTWC Cyclones & Floods",
            "Copernicus EMS Rapid Mapping",
            "Open-Meteo NWP / GloFAS / DEM",
            "Chennai GIS & OpenStreetMap (ODbL)",
        ],
        "ai_advisory_estimate": advisory,
    }

    return {
        "flood_detection": flood_detection,
        "fire_detection": fire_detection,
        "cyclone_and_rainfall": cyclone_and_rainfall,
        "evidence_panel": evidence_panel,
    }


def get_satellite_overview(
    db: Session,
    lat: float,
    lng: float,
    imagery_date: Optional[str] = None,
    disaster_category: Optional[str] = None,
    severity_reported: Optional[str] = None,
) -> Dict[str, Any]:
    """Gather basemaps, satellite/SAR detection layers, GDACS cyclones, rainfall accumulation, and Chennai GIS impact."""
    vlat, vlng = validate_coordinates(lat, lng)
    req_date = imagery_date.strip() if isinstance(imagery_date, str) and imagery_date.strip() else None

    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        fut_gibs = pool.submit(fetch_gibs_catalog, req_date)
        fut_rain = pool.submit(fetch_rainviewer_radar)
        fut_firms = pool.submit(fetch_firms_hotspots, vlat, vlng)
        fut_eonet = pool.submit(fetch_eonet_events, vlat, vlng)
        fut_cop = pool.submit(fetch_copernicus_ems, vlat, vlng)
        fut_gdacs = pool.submit(fetch_gdacs_cyclones_and_floods, vlat, vlng)
        fut_rain_24h = pool.submit(fetch_open_meteo_rainfall_summary, vlat, vlng)
        fut_weather = pool.submit(external_data_service.get_location_context, vlat, vlng)

        gibs = fut_gibs.result()
        rainviewer = fut_rain.result()
        firms = fut_firms.result()
        eonet = fut_eonet.result()
        copernicus = fut_cop.result()
        gdacs = fut_gdacs.result()
        rainfall_summary = fut_rain_24h.result()
        try:
            weather_ctx = fut_weather.result()
        except Exception as exc:
            weather_ctx = {"status": "UNAVAILABLE", "error": _safe_error_message("Weather context unavailable", exc)}

    infra = collect_nearby_infrastructure(db, vlat, vlng, radius_m=2000.0)
    advisory = _build_advisory_assessment(
        disaster_category=disaster_category,
        severity_reported=severity_reported,
        firms=firms,
        eonet=eonet,
        copernicus=copernicus,
        weather_ctx=weather_ctx,
        infra=infra,
    )
    domain_engines = _build_domain_detection_engines(
        lat=vlat,
        lng=vlng,
        disaster_category=disaster_category,
        severity_reported=severity_reported,
        gibs=gibs,
        rainviewer=rainviewer,
        firms=firms,
        eonet=eonet,
        copernicus=copernicus,
        gdacs=gdacs,
        rainfall_summary=rainfall_summary,
        weather_ctx=weather_ctx,
        infra=infra,
        advisory=advisory,
    )

    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "target": {
            "latitude": vlat,
            "longitude": vlng,
        },
        "basemaps": BASEMAP_CATALOG,
        "temporal_baseline": TEMPORAL_S2_BASELINE,
        "feed_classification": {
            "live_field_response": {
                "label": "LIVE FIELD RESPONSE",
                "is_live": True,
                "description": "Real-time officer device GPS telemetry & dispatch status updates via WebSocket/polling.",
            },
            "near_real_time_satellite": {
                "label": "NEAR-REAL-TIME SATELLITE INTELLIGENCE",
                "is_live": False,
                "description": "Latest Earth-observation overpass & radar composite products subject to orbital revisit & processing latency.",
            },
            "historical_satellite": {
                "label": "HISTORICAL SATELLITE IMAGERY",
                "is_live": False,
                "description": "Archived Sentinel-2 cloudless reference & past imagery dates for pre/post comparison.",
            },
        },
        "satellite_imagery": gibs,
        "weather_radar": rainviewer,
        "thermal_hotspots": domain_engines["fire_detection"],
        "natural_hazard_events": eonet,
        "copernicus_ems": copernicus,
        "flood_detection": domain_engines["flood_detection"],
        "fire_detection": domain_engines["fire_detection"],
        "cyclone_and_rainfall": domain_engines["cyclone_and_rainfall"],
        "weather_and_flood": {
            "source_category": "WEATHER_OBSERVATION_AND_FORECAST",
            "is_live": False,
            "freshness_tier": "NEAR_REAL_TIME_SATELLITE",
            "context": weather_ctx,
        },
        "infrastructure_exposure": infra,
        "model_assessment": advisory,
        "evidence_panel": domain_engines["evidence_panel"],
    }
