from __future__ import annotations

import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.chennai.reference import haversine_km
from app.config import ENABLE_EXTERNAL_DATA, EXTERNAL_API_TIMEOUT_SECONDS, logger
from app.models_chennai import (
    ChennaiFireStation,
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
)

NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org"
NOMINATIM_USER_AGENT = "ChennaiDisasterCommandCentre/2.0 (emergency-portal)"
# Expanded Chennai Metropolitan Area bounding box for biasing search results
CHENNAI_VIEWBOX = "79.72,13.56,80.38,12.56"  # left,top,right,bottom

_GEOCODE_CACHE_LOCK = threading.Lock()
_SEARCH_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_REVERSE_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 300.0
_CACHE_MAX_ENTRIES = 256

_RATE_LIMIT_LOCK = threading.Lock()
_LAST_NOMINATIM_MONO = 0.0
_NOMINATIM_MIN_INTERVAL_S = 1.05


def clear_geocoding_cache() -> None:
    with _GEOCODE_CACHE_LOCK:
        _SEARCH_CACHE.clear()
        _REVERSE_CACHE.clear()


def _is_valid_coords(lat: float, lng: float) -> bool:
    return (
        math.isfinite(lat)
        and math.isfinite(lng)
        and -90.0 <= lat <= 90.0
        and -180.0 <= lng <= 180.0
    )


def _is_in_chennai_region(lat: float, lng: float) -> bool:
    return 12.56 <= lat <= 13.56 and 79.72 <= lng <= 80.38


def _respect_nominatim_rate_limit() -> None:
    global _LAST_NOMINATIM_MONO
    with _RATE_LIMIT_LOCK:
        now = time.monotonic()
        elapsed = now - _LAST_NOMINATIM_MONO
        if elapsed < _NOMINATIM_MIN_INTERVAL_S:
            time.sleep(_NOMINATIM_MIN_INTERVAL_S - elapsed)
        _LAST_NOMINATIM_MONO = time.monotonic()


def _format_local_address(row: Any) -> str:
    parts: List[str] = []
    for val in (
        getattr(row, "address", None),
        getattr(row, "locality", None),
        getattr(row, "taluk", None),
        getattr(row, "district", None),
        getattr(row, "ward", None),
        getattr(row, "zone", None),
    ):
        if val and str(val).strip():
            s = str(val).strip()
            if s not in parts:
                parts.append(s)
    if "Tamil Nadu" not in " ".join(parts):
        parts.append("Tamil Nadu")
    return ", ".join(parts)


def _search_local_chennai_db(db: Session, query: str, limit: int) -> List[Dict[str, Any]]:
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    pattern = f"%{cleaned}%"
    lower_q = cleaned.lower()

    sources = [
        (ChennaiSchool, "School / College", 1.05),
        (ChennaiHospital, "Hospital / Clinic", 1.05),
        (ChennaiPublicGatheringVenue, "Public Venue / Gathering", 1.0),
        (ChennaiTransportHub, "Transport Hub", 1.05),
        (ChennaiLocality, "Locality", 1.1),
        (ChennaiGovernmentBuilding, "Government Office", 0.95),
        (ChennaiFireStation, "Fire Station", 0.95),
        (ChennaiPoliceStation, "Police Station", 0.95),
        (ChennaiShelter, "Relief Centre", 0.9),
        (ChennaiIndustrialUtility, "Industrial / Utility", 0.9),
        (ChennaiPark, "Park / Ground", 0.85),
        (ChennaiRoad, "Road / Street", 0.8),
    ]

    candidates: List[Tuple[float, Dict[str, Any]]] = []
    per_table_limit = max(4, min(limit, 8))

    patterns = [pattern]
    if "rmk" in lower_q:
        patterns.append(f"%{lower_q.replace('rmk', 'r.m.k.')}%")
        patterns.append(f"%{lower_q.replace('rmk', 'r.m.k')}%")
    if "rmd" in lower_q:
        patterns.append(f"%{lower_q.replace('rmd', 'r.m.d.')}%")

    for model_cls, type_label, base_weight in sources:
        cols = []
        for pat in patterns:
            cols.append(model_cls.name.ilike(pat))
            for col_name in ("alt_names", "locality", "taluk", "district"):
                if hasattr(model_cls, col_name):
                    cols.append(getattr(model_cls, col_name).ilike(pat))
        rows = (
            db.query(model_cls)
            .filter(or_(*cols))
            .limit(per_table_limit)
            .all()
        )
        for r in rows:
            if not _is_valid_coords(float(r.latitude), float(r.longitude)):
                continue
            name = str(r.name or "").strip()
            if not name:
                continue
            name_lower = name.lower()
            if name_lower == lower_q:
                score = 10.0 * base_weight
            elif name_lower.startswith(lower_q):
                score = 6.0 * base_weight
            else:
                score = 3.0 * base_weight

            candidates.append(
                (
                    score,
                    {
                        "id": f"local:{r.geo_id}",
                        "place_name": name,
                        "formatted_address": _format_local_address(r),
                        "latitude": round(float(r.latitude), 6),
                        "longitude": round(float(r.longitude), 6),
                        "category": getattr(r, "category", None) or type_label,
                        "source": "CHENNAI_OSM_DB",
                    },
                )
            )

    candidates.sort(key=lambda pair: (-pair[0], pair[1]["place_name"]))
    return [item for _, item in candidates[:limit]]


def _nominatim_search(query: str, limit: int) -> Tuple[List[Dict[str, Any]], str]:
    if not ENABLE_EXTERNAL_DATA:
        return [], "DISABLED"

    params = {
        "q": f"{query}, Chennai, Tamil Nadu" if "chennai" not in query.lower() else query,
        "format": "jsonv2",
        "addressdetails": 1,
        "countrycodes": "in",
        "viewbox": CHENNAI_VIEWBOX,
        "bounded": 0,
        "limit": max(5, min(limit, 12)),
    }
    headers = {
        "User-Agent": NOMINATIM_USER_AGENT,
        "Accept-Language": "en",
    }

    try:
        _respect_nominatim_rate_limit()
        resp = requests.get(
            f"{NOMINATIM_BASE_URL}/search",
            params=params,
            headers=headers,
            timeout=EXTERNAL_API_TIMEOUT_SECONDS,
        )
        if resp.status_code == 429:
            return [], "RATE_LIMITED"
        resp.raise_for_status()
        raw = resp.json()
        if not isinstance(raw, list):
            return [], "INVALID_RESPONSE"

        out: List[Dict[str, Any]] = []
        for entry in raw:
            try:
                lat = float(entry.get("lat"))
                lng = float(entry.get("lon"))
            except (TypeError, ValueError):
                continue
            if not _is_valid_coords(lat, lng):
                continue

            display_name = str(entry.get("display_name") or "").strip()
            name = str(entry.get("name") or "").strip()
            if not name and display_name:
                name = display_name.split(",")[0].strip()
            if not display_name:
                display_name = name
            if not name:
                continue

            out.append(
                {
                    "id": f"osm:{entry.get('osm_type', 'n')}:{entry.get('osm_id', len(out))}",
                    "place_name": name,
                    "formatted_address": display_name,
                    "latitude": round(lat, 6),
                    "longitude": round(lng, 6),
                    "category": str(entry.get("type") or entry.get("category") or "Place"),
                    "source": "NOMINATIM_OSM",
                    "_in_chennai": _is_in_chennai_region(lat, lng),
                }
            )

        out.sort(key=lambda x: (0 if x.get("_in_chennai") else 1))
        for item in out:
            item.pop("_in_chennai", None)
        return out[:limit], "LIVE"
    except Exception as exc:
        logger.info("Nominatim search unavailable (%s)", type(exc).__name__)
        return [], "UNAVAILABLE"


def search_chennai_locations(db: Session, query: str, limit: int = 8) -> Dict[str, Any]:
    cleaned = query.strip()
    if len(cleaned) < 2:
        return {"query": cleaned, "count": 0, "geocoder_status": "TOO_SHORT", "results": []}

    cache_key = f"{cleaned.lower()}|{limit}"
    now_mono = time.monotonic()
    with _GEOCODE_CACHE_LOCK:
        cached = _SEARCH_CACHE.get(cache_key)
        if cached and (now_mono - cached[0]) <= _CACHE_TTL_SECONDS:
            return dict(cached[1])

    local_results = _search_local_chennai_db(db, cleaned, limit=limit)
    nom_results, nom_status = _nominatim_search(cleaned, limit=limit)

    merged: List[Dict[str, Any]] = []
    for item in local_results + nom_results:
        is_dup = False
        for existing in merged:
            dist = haversine_km(
                item["latitude"],
                item["longitude"],
                existing["latitude"],
                existing["longitude"],
            )
            if dist <= 0.08 and (
                item["place_name"].lower() == existing["place_name"].lower()
                or item["place_name"].lower() in existing["place_name"].lower()
                or existing["place_name"].lower() in item["place_name"].lower()
            ):
                is_dup = True
                break
        if not is_dup:
            merged.append(item)

    # Prioritize Chennai CMA coordinates and explicit name/prefix matches first, then slice to limit
    q_low = cleaned.lower()
    merged.sort(
        key=lambda x: (
            0 if _is_in_chennai_region(x["latitude"], x["longitude"]) else 1,
            0 if q_low in (x.get("place_name") or "").lower().replace(".", "") else 1,
            0 if x["source"] == "NOMINATIM_OSM" else 1,
        )
    )
    merged = merged[:limit]

    payload = {
        "query": cleaned,
        "count": len(merged),
        "geocoder_status": nom_status,
        "results": merged,
    }

    if nom_status in {"LIVE", "DISABLED"}:
        with _GEOCODE_CACHE_LOCK:
            if len(_SEARCH_CACHE) >= _CACHE_MAX_ENTRIES:
                oldest = min(_SEARCH_CACHE.items(), key=lambda kv: kv[1][0])[0]
                _SEARCH_CACHE.pop(oldest, None)
            _SEARCH_CACHE[cache_key] = (now_mono, payload)

    return dict(payload)


def _reverse_from_local_db(db: Session, lat: float, lng: float) -> Optional[Dict[str, Any]]:
    if not _is_in_chennai_region(lat, lng):
        return None
    delta = 0.012  # ~1.3 km search box
    best: Optional[Tuple[float, Any, str]] = None
    for model_cls, kind in (
        (ChennaiSchool, "School"),
        (ChennaiHospital, "Hospital"),
        (ChennaiLocality, "Locality"),
        (ChennaiRoad, "Road"),
    ):
        rows = (
            db.query(model_cls)
            .filter(
                model_cls.latitude >= lat - delta,
                model_cls.latitude <= lat + delta,
                model_cls.longitude >= lng - delta,
                model_cls.longitude <= lng + delta,
            )
            .limit(25)
            .all()
        )
        for r in rows:
            dist = haversine_km(lat, lng, float(r.latitude), float(r.longitude))
            if best is None or dist < best[0]:
                best = (dist, r, kind)

    if not best or best[0] > 1.2:
        return None
    dist_km, row, _kind = best
    place = str(row.name or "").strip()
    zone_part = f", {row.zone}" if getattr(row, "zone", None) else ""
    prefix = "" if dist_km <= 0.1 else "Near "
    return {
        "place_name": place,
        "formatted_address": f"{prefix}{place}{zone_part}, Chennai, Tamil Nadu",
        "source": "CHENNAI_OSM_DB",
    }


def reverse_geocode_location(db: Session, lat: float, lng: float) -> Dict[str, Any]:
    lat_f = float(lat)
    lng_f = float(lng)
    if not _is_valid_coords(lat_f, lng_f):
        raise ValueError("Invalid WGS84 coordinates.")

    cache_key = (round(lat_f, 5), round(lng_f, 5))
    now_mono = time.monotonic()
    with _GEOCODE_CACHE_LOCK:
        cached = _REVERSE_CACHE.get(cache_key)
        if cached and (now_mono - cached[0]) <= _CACHE_TTL_SECONDS:
            return dict(cached[1])

    nom_status = "DISABLED"
    if ENABLE_EXTERNAL_DATA:
        try:
            _respect_nominatim_rate_limit()
            resp = requests.get(
                f"{NOMINATIM_BASE_URL}/reverse",
                params={
                    "lat": round(lat_f, 6),
                    "lon": round(lng_f, 6),
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "zoom": 18,
                },
                headers={
                    "User-Agent": NOMINATIM_USER_AGENT,
                    "Accept-Language": "en",
                },
                timeout=EXTERNAL_API_TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                data = resp.json()
                display_name = str(data.get("display_name") or "").strip()
                name = str(data.get("name") or "").strip()
                if not name and display_name:
                    name = display_name.split(",")[0].strip()
                if display_name:
                    result = {
                        "latitude": round(lat_f, 6),
                        "longitude": round(lng_f, 6),
                        "place_name": name or None,
                        "formatted_address": display_name,
                        "source": "NOMINATIM_OSM",
                        "geocoder_status": "LIVE",
                    }
                    with _GEOCODE_CACHE_LOCK:
                        if len(_REVERSE_CACHE) >= _CACHE_MAX_ENTRIES:
                            _REVERSE_CACHE.clear()
                        _REVERSE_CACHE[cache_key] = (now_mono, result)
                    return dict(result)
                nom_status = "NO_RESULT"
            else:
                nom_status = f"HTTP_{resp.status_code}"
        except Exception as exc:
            logger.info("Nominatim reverse geocode unavailable (%s)", type(exc).__name__)
            nom_status = "UNAVAILABLE"

    local_fallback = _reverse_from_local_db(db, lat_f, lng_f)
    if local_fallback:
        return {
            "latitude": round(lat_f, 6),
            "longitude": round(lng_f, 6),
            "place_name": local_fallback["place_name"],
            "formatted_address": local_fallback["formatted_address"],
            "source": local_fallback["source"],
            "geocoder_status": nom_status,
        }

    return {
        "latitude": round(lat_f, 6),
        "longitude": round(lng_f, 6),
        "place_name": None,
        "formatted_address": None,
        "source": "UNAVAILABLE",
        "geocoder_status": nom_status,
    }
