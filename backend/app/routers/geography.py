"""Additive Chennai Master Geospatial API endpoints (Phase 5 & 7)."""

from __future__ import annotations

import json
import math
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, defer

from app.database import get_db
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

router = APIRouter(prefix="/api/v1/geography", tags=["Chennai Master Geospatial Data"])

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DATA_RAW_DIR = BACKEND_DIR / "data" / "raw"
DATA_PROCESSED_DIR = BACKEND_DIR / "data" / "processed"
DATA_METADATA_DIR = BACKEND_DIR / "data" / "metadata"

OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL 1.0) — community-mapped; civic boundaries via DataMeet Chennai archive"

VALID_SCOPES = {"GCC", "CMA", "CMA_OUTSIDE_GCC", "ALL"}
_CACHE_LOCK = threading.Lock()
_GEOJSON_FILE_CACHE: Dict[Tuple[str, int, int, Optional[str]], Dict[str, Any]] = {}
_LAYER_QUERY_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
_LAYER_CACHE_TTL_SECONDS = 20.0
_LAYER_CACHE_MAX_ENTRIES = 64


def clear_geography_cache() -> None:
    with _CACHE_LOCK:
        _GEOJSON_FILE_CACHE.clear()
        _LAYER_QUERY_CACHE.clear()
    _parse_geometry_json.cache_clear()


@lru_cache(maxsize=2048)
def _parse_geometry_json(raw_geometry: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    try:
        parsed_geometry = json.loads(raw_geometry)
        if isinstance(parsed_geometry, dict) and parsed_geometry.get("type"):
            return parsed_geometry, True
        return None, False
    except (TypeError, ValueError, json.JSONDecodeError):
        return None, False


_OPTIONAL_MODEL_COLUMNS = (
    "facility_id",
    "alt_names",
    "subcategory",
    "district",
    "taluk",
    "locality",
    "admin_boundary_id",
    "source_record_id",
    "last_verified_date",
    "zone_no",
    "ward_no",
    "area_deg2",
    "student_count",
    "management_type",
    "oneway",
    "flood_event_year",
    "hazard_level",
    "is_official_flood_data",
    "capacity",
    "venue_type",
    "operating_status",
    "access_info",
    "capacity_source_note",
    "transit_mode",
    "operator_name",
    "hazard_classification",
    "voltage_or_capacity_info",
)

_LAYER_RAW_TO_KEY = [
    ("chennai_zones", "zones", ChennaiZone),
    ("chennai_wards", "wards", ChennaiWard),
    ("chennai_localities", "localities", ChennaiLocality),
    ("chennai_schools", "schools", ChennaiSchool),
    ("chennai_roads", "roads", ChennaiRoad),
    ("chennai_hospitals", "hospitals", ChennaiHospital),
    ("chennai_fire_stations", "fire_stations", ChennaiFireStation),
    ("chennai_police_stations", "police_stations", ChennaiPoliceStation),
    ("chennai_waterbodies", "waterbodies", ChennaiWaterbody),
    ("chennai_drains", "drainage", ChennaiDrain),
    ("chennai_flood_zones", "flood_zones", ChennaiFloodZone),
    ("chennai_shelters", "shelters", ChennaiShelter),
    ("chennai_parks", "parks", ChennaiPark),
    ("chennai_government_buildings", "government_buildings", ChennaiGovernmentBuilding),
    ("chennai_public_gathering_venues", "public_gathering_venues", ChennaiPublicGatheringVenue),
    ("chennai_transport_hubs", "transport_hubs", ChennaiTransportHub),
    ("chennai_industrial_utilities", "industrial_utilities", ChennaiIndustrialUtility),
]


def _is_valid_lat_lng(lat: Any, lng: Any) -> bool:
    if lat is None or lng is None:
        return False

    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return False

    return (
        math.isfinite(lat_f)
        and math.isfinite(lng_f)
        and -90.0 <= lat_f <= 90.0
        and -180.0 <= lng_f <= 180.0
    )


def _haversine_m(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    if not (
        _is_valid_lat_lng(lat1, lon1)
        and _is_valid_lat_lng(lat2, lon2)
    ):
        raise ValueError(
            "Invalid WGS84 coordinates supplied to haversine calculation."
        )

    earth_radius_m = 6371000.0

    p1 = math.radians(float(lat1))
    p2 = math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))

    a = (
        math.sin(dp / 2.0) ** 2
        + math.cos(p1)
        * math.cos(p2)
        * math.sin(dl / 2.0) ** 2
    )

    a = min(1.0, max(0.0, a))

    return 2.0 * earth_radius_m * math.atan2(
        math.sqrt(a),
        math.sqrt(max(0.0, 1.0 - a)),
    )


def _parse_bbox(
    raw: Optional[str],
) -> Optional[Tuple[float, float, float, float]]:
    if not raw:
        return None

    parts = [part.strip() for part in raw.split(",")]

    if len(parts) != 4:
        raise HTTPException(
            status_code=422,
            detail=(
                "Invalid bbox format. "
                "Expected 'south,west,north,east'."
            ),
        )

    try:
        south, west, north, east = (
            float(value) for value in parts
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="bbox values must be numeric.",
        ) from exc

    if not all(
        math.isfinite(value)
        for value in (south, west, north, east)
    ):
        raise HTTPException(
            status_code=422,
            detail="bbox values must be finite numbers.",
        )

    if not (
        -90.0 <= south <= 90.0
        and -90.0 <= north <= 90.0
    ):
        raise HTTPException(
            status_code=422,
            detail="bbox latitudes must be between -90 and 90.",
        )

    if not (
        -180.0 <= west <= 180.0
        and -180.0 <= east <= 180.0
    ):
        raise HTTPException(
            status_code=422,
            detail="bbox longitudes must be between -180 and 180.",
        )

    if south > north or west > east:
        raise HTTPException(
            status_code=422,
            detail=(
                "Invalid bbox: south must be <= north "
                "and west <= east."
            ),
        )

    return south, west, north, east


def _model_has_col(model_cls: Any, col_name: str) -> bool:
    return hasattr(model_cls, col_name)


def _scope_metadata(scope_upper: str) -> Tuple[str, str]:
    if scope_upper == "GCC":
        return (
            "Greater Chennai Corporation (GCC)",
            (
                "Default operational scope restricted strictly "
                "to Greater Chennai Corporation (GCC) records."
            ),
        )

    if scope_upper == "CMA_OUTSIDE_GCC":
        return (
            "Chennai Metropolitan Area Outer Ring (Excluding GCC)",
            (
                "Records in the declared CMA coverage strictly "
                "outside the Greater Chennai Corporation (GCC) boundary."
            ),
        )

    if scope_upper == "CMA":
        return (
            "Chennai Metropolitan Area (CMA) (including GCC)",
            (
                "Records across the declared Chennai Metropolitan Area "
                "(CMA), including core GCC and outer CMA records."
            ),
        )

    return (
        "All Imported Spatial Scopes (GCC + CMA)",
        (
            "Unfiltered scope spanning all imported GCC and CMA "
            "records in SQLite."
        ),
    )


def _serialize_feature(
    row: Any,
    include_geometry: bool = True,
    distance_m: Optional[float] = None,
) -> Dict[str, Any]:
    geometry: Optional[Dict[str, Any]] = None
    geometry_valid: Optional[bool] = None

    raw_geometry = getattr(row, "geometry_json", None) if include_geometry else None

    if include_geometry and raw_geometry:
        if isinstance(raw_geometry, str):
            geometry, is_valid = _parse_geometry_json(raw_geometry)
            geometry_valid = is_valid
        elif isinstance(raw_geometry, dict) and raw_geometry.get("type"):
            geometry = raw_geometry
            geometry_valid = True
        else:
            geometry_valid = False

    raw_lat = getattr(row, "latitude", None)
    raw_lng = getattr(row, "longitude", None)

    lat_value = (
        round(float(raw_lat), 6)
        if _is_valid_lat_lng(raw_lat, 0.0)
        else None
    )

    lng_value = (
        round(float(raw_lng), 6)
        if _is_valid_lat_lng(0.0, raw_lng)
        else None
    )

    item: Dict[str, Any] = {
        "id": getattr(row, "id", None),
        "geo_id": getattr(row, "geo_id", None),
        "name": getattr(row, "name", None),
        "address": getattr(row, "address", None),
        "latitude": lat_value,
        "longitude": lng_value,
        "zone": getattr(row, "zone", None),
        "ward": getattr(row, "ward", None),
        "boundary_scope": getattr(row, "boundary_scope", None),
        "category": getattr(row, "category", None),
        "geometry_type": getattr(row, "geometry_type", None),
        "geometry": geometry,
        "source": getattr(row, "source", None),
        "license": getattr(row, "license", None),
        "collection_date": getattr(row, "collection_date", None),
        "data_classification": getattr(
            row, "data_classification", None
        ),
        "verification_status": getattr(
            row, "verification_status", None
        ),
    }

    if geometry_valid is False:
        item["geometry_valid"] = False

    model_type = type(row)

    for column_name in _OPTIONAL_MODEL_COLUMNS:
        if hasattr(model_type, column_name) or column_name in getattr(row, "__dict__", {}):
            item[column_name] = getattr(
                row, column_name, None
            )

    if distance_m is not None and math.isfinite(float(distance_m)):
        rounded_distance = round(float(distance_m), 1)
        item["distance_m"] = rounded_distance
        item["straight_line_distance_m"] = rounded_distance
        item["distance_method"] = "HAVERSINE_STRAIGHT_LINE"

    return item


def _query_layer(
    db: Session,
    model_cls: Type[Any],
    layer_name: str,
    q: Optional[str] = None,
    zone: Optional[str] = None,
    ward: Optional[str] = None,
    district: Optional[str] = None,
    taluk: Optional[str] = None,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    scope: str = "GCC",
    bbox: Optional[str] = None,
    near_lat: Optional[float] = None,
    near_lng: Optional[float] = None,
    radius_m: float = 2000.0,
    include_geometry: bool = True,
    limit: int = 200,
    offset: int = 0,
) -> Dict[str, Any]:
    scope_upper = (scope or "GCC").strip().upper()

    if scope_upper not in VALID_SCOPES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid boundary scope '{scope}'. "
                f"Allowed scopes: {sorted(VALID_SCOPES)}."
            ),
        )

    if (near_lat is None) != (near_lng is None):
        raise HTTPException(
            status_code=422,
            detail=(
                "Both 'near_lat' and 'near_lng' must be supplied "
                "together for nearby coordinate filtering."
            ),
        )

    if (
        near_lat is not None
        and near_lng is not None
        and not _is_valid_lat_lng(near_lat, near_lng)
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "near_lat/near_lng must be valid finite "
                "WGS84 coordinates."
            ),
        )

    if not math.isfinite(float(radius_m)) or float(radius_m) <= 0:
        raise HTTPException(
            status_code=422,
            detail="radius_m must be a positive finite number.",
        )

    if limit < 1 or offset < 0:
        raise HTTPException(
            status_code=422,
            detail=(
                "Pagination parameters invalid: "
                "require limit >= 1 and offset >= 0."
            ),
        )

    query = db.query(model_cls)

    if not include_geometry and _model_has_col(model_cls, "geometry_json"):
        query = query.options(defer(model_cls.geometry_json))

    cache_key: Optional[Tuple[Any, ...]] = None
    if near_lat is None and not (q and q.strip()):
        try:
            bind_url = str(db.get_bind().url)
        except Exception:
            bind_url = "default"
        cache_key = (
            bind_url,
            layer_name,
            scope_upper,
            (zone or "").strip().lower(),
            (ward or "").strip().lower(),
            (district or "").strip().lower(),
            (taluk or "").strip().lower(),
            (category or "").strip().lower(),
            (subcategory or "").strip().lower(),
            bbox or "",
            bool(include_geometry),
            int(limit),
            int(offset),
        )
        now_mono = time.monotonic()
        with _CACHE_LOCK:
            cached_entry = _LAYER_QUERY_CACHE.get(cache_key)
            if cached_entry and (now_mono - cached_entry[0]) <= _LAYER_CACHE_TTL_SECONDS:
                return cached_entry[1]

    if _model_has_col(model_cls, "boundary_scope"):
        if scope_upper == "GCC":
            query = query.filter(
                model_cls.boundary_scope == "GCC"
            )

        elif scope_upper == "CMA_OUTSIDE_GCC":
            query = query.filter(
                model_cls.boundary_scope == "CMA_OUTSIDE_GCC"
            )

        elif scope_upper == "CMA":
            query = query.filter(
                model_cls.boundary_scope.in_(
                    ["GCC", "CMA_OUTSIDE_GCC", "CMA"]
                )
            )

    elif scope_upper in ("GCC", "CMA_OUTSIDE_GCC", "CMA"):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Model {model_cls.__name__} "
                "does not support boundary_scope filtering."
            ),
        )

    if q and q.strip():
        pattern = f"%{q.strip()}%"

        search_columns = [
            getattr(model_cls, column_name)
            for column_name in (
                "name",
                "alt_names",
                "address",
                "locality",
                "district",
                "taluk",
                "zone",
                "ward",
                "geo_id",
            )
            if _model_has_col(model_cls, column_name)
        ]

        if not search_columns:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} "
                    "does not support text search."
                ),
            )

        query = query.filter(
            or_(
                *[
                    column.ilike(pattern)
                    for column in search_columns
                ]
            )
        )

    if zone and zone.strip():
        if not _model_has_col(model_cls, "zone"):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} "
                    "does not support zone filtering."
                ),
            )

        query = query.filter(
            model_cls.zone.ilike(f"%{zone.strip()}%")
        )

    if ward and ward.strip():
        if not _model_has_col(model_cls, "ward"):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} "
                    "does not support ward filtering."
                ),
            )

        query = query.filter(
            model_cls.ward.ilike(f"%{ward.strip()}%")
        )

    if district and district.strip() and _model_has_col(model_cls, "district"):
        query = query.filter(model_cls.district.ilike(f"%{district.strip()}%"))

    if taluk and taluk.strip() and _model_has_col(model_cls, "taluk"):
        query = query.filter(model_cls.taluk.ilike(f"%{taluk.strip()}%"))

    if subcategory and subcategory.strip() and _model_has_col(model_cls, "subcategory"):
        query = query.filter(model_cls.subcategory.ilike(f"%{subcategory.strip()}%"))

    if category and category.strip():
        if not _model_has_col(model_cls, "category"):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} "
                    "does not support category filtering."
                ),
            )

        query = query.filter(
            model_cls.category.ilike(f"%{category.strip()}%")
        )

    parsed_bbox = _parse_bbox(bbox)

    if parsed_bbox:
        if not (
            _model_has_col(model_cls, "latitude")
            and _model_has_col(model_cls, "longitude")
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} lacks coordinate "
                    "columns for bbox filter."
                ),
            )

        south, west, north, east = parsed_bbox

        query = query.filter(
            model_cls.latitude.isnot(None),
            model_cls.longitude.isnot(None),
            model_cls.latitude >= south,
            model_cls.latitude <= north,
            model_cls.longitude >= west,
            model_cls.longitude <= east,
        )

    if near_lat is not None and near_lng is not None:
        if not (
            _model_has_col(model_cls, "latitude")
            and _model_has_col(model_cls, "longitude")
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Model {model_cls.__name__} lacks coordinate "
                    "columns for nearby search."
                ),
            )

        # Coarse bounding-box prefilter before exact Haversine distance.
        delta_lat = (float(radius_m) / 111320.0) * 1.15

        cosine_lat = max(
            0.01,
            abs(math.cos(math.radians(float(near_lat)))),
        )

        delta_lng = (
            float(radius_m) / (111320.0 * cosine_lat)
        ) * 1.15

        candidates = query.filter(
            model_cls.latitude.isnot(None),
            model_cls.longitude.isnot(None),
            model_cls.latitude >= float(near_lat) - delta_lat,
            model_cls.latitude <= float(near_lat) + delta_lat,
            model_cls.longitude >= float(near_lng) - delta_lng,
            model_cls.longitude <= float(near_lng) + delta_lng,
        ).all()

        rows_with_distance: List[Tuple[float, Any]] = []

        for row in candidates:
            if not _is_valid_lat_lng(
                row.latitude,
                row.longitude,
            ):
                continue

            distance = _haversine_m(
                float(near_lat),
                float(near_lng),
                float(row.latitude),
                float(row.longitude),
            )

            if distance <= float(radius_m):
                rows_with_distance.append((distance, row))

        rows_with_distance.sort(
            key=lambda pair: (
                pair[0],
                getattr(pair[1], "id", 0) or 0,
            )
        )

        total = len(rows_with_distance)
        sliced_rows = rows_with_distance[
            offset: offset + limit
        ]

        items = [
            _serialize_feature(
                row,
                include_geometry=include_geometry,
                distance_m=distance,
            )
            for distance, row in sliced_rows
        ]

    else:
        total = query.count()

        ordered_query = (
            query.order_by(model_cls.id.asc())
            if _model_has_col(model_cls, "id")
            else query
        )

        rows = (
            ordered_query
            .offset(offset)
            .limit(limit)
            .all()
        )

        items = [
            _serialize_feature(
                row,
                include_geometry=include_geometry,
            )
            for row in rows
        ]

    operational_boundary, scope_description = _scope_metadata(
        scope_upper
    )

    result = {
        "layer": layer_name,
        "operational_boundary": operational_boundary,
        "scope": scope_upper,
        "scope_description": scope_description,
        "total": total,
        "limit": limit,
        "offset": offset,
        "attribution": OSM_ATTRIBUTION,
        "items": items,
    }
    if cache_key is not None:
        with _CACHE_LOCK:
            if len(_LAYER_QUERY_CACHE) >= _LAYER_CACHE_MAX_ENTRIES:
                oldest_k = min(_LAYER_QUERY_CACHE.items(), key=lambda kv: kv[1][0])[0]
                _LAYER_QUERY_CACHE.pop(oldest_k, None)
            _LAYER_QUERY_CACHE[cache_key] = (time.monotonic(), result)
    return result


def _make_layer_params(
    q: Optional[str] = Query(
        default=None,
        description="Search by name, alt name, locality, district, address, zone, or ward",
    ),
    zone: Optional[str] = Query(
        default=None,
        description="Filter by GCC zone name or number",
    ),
    ward: Optional[str] = Query(
        default=None,
        description="Filter by GCC ward",
    ),
    district: Optional[str] = Query(
        default=None,
        description="Filter by CMA district (Chennai, Tiruvallur, Chengalpattu, Kancheepuram)",
    ),
    taluk: Optional[str] = Query(
        default=None,
        description="Filter by taluk name",
    ),
    category: Optional[str] = Query(
        default=None,
        description="Filter by feature category",
    ),
    subcategory: Optional[str] = Query(
        default=None,
        description="Filter by detailed facility subcategory",
    ),
    scope: str = Query(
        default="CMA",
        pattern="^(GCC|CMA|CMA_OUTSIDE_GCC|ALL)$",
    ),
    bbox: Optional[str] = Query(
        default=None,
        description="south,west,north,east",
    ),
    near_lat: Optional[float] = Query(
        default=None,
        ge=-90,
        le=90,
    ),
    near_lng: Optional[float] = Query(
        default=None,
        ge=-180,
        le=180,
    ),
    radius_m: float = Query(
        default=2000.0,
        gt=0.0,
        le=50000.0,
    ),
    include_geometry: bool = Query(default=True),
    limit: int = Query(
        default=200,
        ge=1,
        le=10000,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
) -> Dict[str, Any]:
    if (near_lat is None) != (near_lng is None):
        raise HTTPException(
            status_code=422,
            detail=(
                "Both 'near_lat' and 'near_lng' must be supplied "
                "together for nearby coordinate filtering."
            ),
        )

    if (
        near_lat is not None
        and not _is_valid_lat_lng(near_lat, near_lng)
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "near_lat and near_lng must be finite "
                "WGS84 coordinates."
            ),
        )

    return {
        "q": q,
        "zone": zone,
        "ward": ward,
        "district": district,
        "taluk": taluk,
        "category": category,
        "subcategory": subcategory,
        "scope": scope,
        "bbox": bbox,
        "near_lat": near_lat,
        "near_lng": near_lng,
        "radius_m": radius_m,
        "include_geometry": include_geometry,
        "limit": limit,
        "offset": offset,
    }


def _make_admin_params(
    params: Dict[str, Any] = Depends(_make_layer_params),
    scope: str = Query(default="GCC", pattern="^(GCC|CMA|CMA_OUTSIDE_GCC|ALL)$"),
) -> Dict[str, Any]:
    return {**params, "scope": scope}


@router.get("/zones")
def get_chennai_zones(
    params: Dict[str, Any] = Depends(_make_admin_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiZone, "zones", **params
    )


@router.get("/wards")
def get_chennai_wards(
    params: Dict[str, Any] = Depends(_make_admin_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiWard, "wards", **params
    )


@router.get("/localities")
def get_chennai_localities(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiLocality, "localities", **params
    )


@router.get("/schools")
def get_chennai_schools(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiSchool, "schools", **params
    )


@router.get("/hospitals")
def get_chennai_hospitals(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiHospital, "hospitals", **params
    )


@router.get("/fire-stations")
def get_chennai_fire_stations(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiFireStation, "fire_stations", **params
    )


@router.get("/police-stations")
def get_chennai_police_stations(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiPoliceStation, "police_stations", **params
    )


@router.get("/waterbodies")
def get_chennai_waterbodies(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiWaterbody, "waterbodies", **params
    )


@router.get("/drainage")
def get_chennai_drainage(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiDrain, "drainage", **params
    )


@router.get("/shelters")
def get_chennai_shelters(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiShelter, "shelters", **params
    )


@router.get("/parks")
def get_chennai_parks(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiPark, "parks", **params
    )


@router.get("/government-buildings")
def get_chennai_government_buildings(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiGovernmentBuilding, "government_buildings", **params
    )


@router.get("/public-gathering-venues")
def get_chennai_public_gathering_venues(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiPublicGatheringVenue, "public_gathering_venues", **params
    )


@router.get("/transport-hubs")
def get_chennai_transport_hubs(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiTransportHub, "transport_hubs", **params
    )


@router.get("/industrial-utilities")
def get_chennai_industrial_utilities(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiIndustrialUtility, "industrial_utilities", **params
    )


@router.get("/audit")
def get_cma_completeness_audit():
    audit_path = DATA_METADATA_DIR / "cma_completeness_audit.json"
    if audit_path.exists():
        try:
            return json.loads(audit_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"status": "AUDIT_NOT_GENERATED_YET"}


@router.get("/roads")
def get_chennai_roads(
    params: Dict[str, Any] = Depends(_make_layer_params),
    db: Session = Depends(get_db),
):
    return _query_layer(
        db, ChennaiRoad, "roads", **params
    )


def _is_valid_geojson_feature(feat: Any) -> bool:
    if not isinstance(feat, dict):
        return False

    geometry = feat.get("geometry")

    if (
        isinstance(geometry, dict)
        and geometry.get("type")
        and "coordinates" in geometry
    ):
        return True

    properties = feat.get("properties")

    if isinstance(properties, dict) and _is_valid_lat_lng(
        properties.get("latitude"),
        properties.get("longitude"),
    ):
        return True

    return False


def _load_geojson_file(
    path: Path,
    boundary_scope: Optional[str] = None,
) -> Dict[str, Any]:
    """Safely load and validate a GeoJSON FeatureCollection."""

    base: Dict[str, Any] = {
        "type": "FeatureCollection",
        "features": [],
        "invalid_features_skipped": 0,
    }

    if boundary_scope:
        base["boundary_scope"] = boundary_scope

    if not path.exists():
        base["dataset_status"] = "MISSING_FILE"
        base["notice"] = (
            f"GeoJSON file '{path.name}' is not present."
        )
        return base

    try:
        st = path.stat()
        file_cache_key = (str(path.resolve()), int(st.st_mtime_ns), int(st.st_size), boundary_scope)
        with _CACHE_LOCK:
            cached_geo = _GEOJSON_FILE_CACHE.get(file_cache_key)
        if cached_geo is not None:
            return dict(cached_geo)
    except OSError:
        file_cache_key = None

    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)

    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        base["dataset_status"] = "INVALID_GEOJSON"
        base["notice"] = (
            f"Failed to parse GeoJSON '{path.name}': "
            f"{type(exc).__name__}."
        )
        return base

    if (
        not isinstance(data, dict)
        or data.get("type") != "FeatureCollection"
        or not isinstance(data.get("features"), list)
    ):
        base["dataset_status"] = "INVALID_GEOJSON"
        base["notice"] = (
            f"File '{path.name}' is not a valid "
            "GeoJSON FeatureCollection."
        )
        return base

    valid_features = []
    skipped = 0

    for feature in data["features"]:
        if _is_valid_geojson_feature(feature):
            valid_features.append(feature)
        else:
            skipped += 1

    result = dict(data)
    result["features"] = valid_features
    result["invalid_features_skipped"] = skipped
    result["dataset_status"] = (
        "AVAILABLE"
        if valid_features
        else "EMPTY_FEATURE_COLLECTION"
    )

    if boundary_scope and "boundary_scope" not in result:
        result["boundary_scope"] = boundary_scope

    if file_cache_key is not None:
        with _CACHE_LOCK:
            if len(_GEOJSON_FILE_CACHE) >= 32:
                _GEOJSON_FILE_CACHE.clear()
            _GEOJSON_FILE_CACHE[file_cache_key] = result

    return dict(result)


@router.get("/flood-zones")
def get_chennai_flood_zones(
    params: Dict[str, Any] = Depends(_make_layer_params),
    include_unverified_osm_tags: bool = Query(
        default=False,
        description=(
            "Optionally return separate community-mapped OSM "
            "flood tags (NOT authoritative flood classifications)."
        ),
    ),
    db: Session = Depends(get_db),
):
    official = _query_layer(
        db,
        ChennaiFloodZone,
        "flood_zones",
        **params,
    )

    official["official_data_status"] = (
        "AVAILABLE"
        if official["total"] > 0
        else "MISSING_OFFICIAL_DATASET"
    )

    official["official_data_notice"] = (
        "Authoritative GCC/TNSDMA flood inundation datasets are not "
        "present in automatic open downloads (OpenCity returned "
        "HTTP 403). Zero synthetic flood zones were created."
        if official["total"] == 0
        else "Official historical/verified flood dataset loaded."
    )

    if include_unverified_osm_tags:
        osm_flood_path = (
            DATA_PROCESSED_DIR / "osm_flood_tags.geojson"
        )

        loaded = _load_geojson_file(osm_flood_path)
        tags_list = loaded.get("features") or []

        official["unverified_osm_flood_tags"] = {
            "dataset_status": loaded.get("dataset_status"),
            "warning": (
                "Community-mapped OSM flood tags only; "
                "NOT an official flood hazard classification."
            ),
            "count": len(tags_list),
            "invalid_features_skipped": loaded.get(
                "invalid_features_skipped",
                0,
            ),
            "features": tags_list,
        }

    return official

@router.get("/cma-boundary")
def get_chennai_cma_boundary():
    """Return the separate Chennai Metropolitan Area boundary."""
    cma_path = DATA_PROCESSED_DIR / "cma.geojson"

    return _load_geojson_file(
        cma_path,
        boundary_scope="CMA",
    )


def _attach_optional_road_travel(
    origin_lat: float,
    origin_lng: float,
    facility: Dict[str, Any],
    enable_osrm: bool = True,
) -> Dict[str, Any]:

    enriched = dict(facility)

    target_lat = enriched.get("latitude")
    target_lng = enriched.get("longitude")

    if not enable_osrm or not (
        _is_valid_lat_lng(origin_lat, origin_lng)
        and _is_valid_lat_lng(target_lat, target_lng)
    ):
        enriched["road_travel_distance_km"] = None
        enriched["road_eta_minutes"] = None
        enriched["travel_distance_method"] = (
            "OSRM_DISABLED"
            if not enable_osrm
            else "INVALID_COORDINATES"
        )
        return enriched

    try:
        from app.agents.navigation_agent import _query_osrm_route

        route = _query_osrm_route(
            float(origin_lat),
            float(origin_lng),
            float(target_lat),
            float(target_lng),
            timeout_s=2.0,
        )

    except Exception:
        route = None

    if route and route.get("distance_km") is not None:
        enriched["road_travel_distance_km"] = route.get(
            "distance_km"
        )
        enriched["road_eta_minutes"] = route.get("eta_minutes")
        enriched["road_summary"] = route.get("road_name")
        enriched["travel_distance_method"] = "OSRM_ROAD_NETWORK"

    else:
        enriched["road_travel_distance_km"] = None
        enriched["road_eta_minutes"] = None
        enriched["travel_distance_method"] = "OSRM_UNAVAILABLE"

    return enriched


@router.get("/schools/{school_id}/preparedness")
def get_chennai_school_preparedness(
    school_id: int,
    radius_m: float = Query(
        default=2000.0,
        ge=250.0,
        le=10000.0,
    ),
    include_road_routing: bool = Query(
        default=True,
        description=(
            "Compute OSRM road travel distance to nearest hospital "
            "and fire station (strictly separate from straight-line distance)."
        ),
    ),
    db: Session = Depends(get_db),
):
    """Phase 7: Contextual school disaster preparedness query."""
    try:
        school = (
            db.query(ChennaiSchool)
            .filter(ChennaiSchool.id == school_id)
            .first()
        )
    except Exception:
        # Legacy / isolated partial SQLite schemas may lack extended CMA columns
        from types import SimpleNamespace
        from sqlalchemy import inspect, text

        insp = inspect(db.bind)
        if not insp.has_table("chennai_schools"):
            school = None
        else:
            avail = {c["name"] for c in insp.get_columns("chennai_schools")}
            want = [c for c in _OPTIONAL_MODEL_COLUMNS if c in avail]
            base = ["id", "geo_id", "name", "address", "latitude", "longitude", "zone", "ward", "boundary_scope", "category", "geometry_type", "geometry_json", "source", "license", "collection_date", "data_classification", "verification_status", "student_count", "management_type"]
            cols = [c for c in dict.fromkeys([*base, *want]) if c in avail]
            col_sql = ", ".join(f'"{c}"' for c in cols)
            row = db.execute(text(f"SELECT {col_sql} FROM chennai_schools WHERE id = :sid"), {"sid": school_id}).mappings().first()
            school = SimpleNamespace(**dict(row)) if row else None

    if not school:
        raise HTTPException(
            status_code=404,
            detail=f"Chennai school #{school_id} not found.",
        )

    lat = school.latitude
    lng = school.longitude

    if not _is_valid_lat_lng(lat, lng):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Chennai school #{school_id} lacks valid WGS84 "
                "coordinates; preparedness analysis cannot be computed."
            ),
        )

    lat_f = float(lat)
    lng_f = float(lng)

    # Search across CMA so border schools can see adjacent responders.
    nearby_scope = "CMA"

    def _nearest(
        model_cls: Type[Any],
        max_items: int,
        include_geom: bool = False,
    ) -> List[Dict[str, Any]]:
        result = _query_layer(
            db,
            model_cls,
            model_cls.__tablename__,
            scope=nearby_scope,
            near_lat=lat_f,
            near_lng=lng_f,
            radius_m=radius_m,
            include_geometry=include_geom,
            limit=max_items,
            offset=0,
        )

        return result["items"]

    nearby_roads = _nearest(
        ChennaiRoad, 8, include_geom=False
    )
    nearby_waterbodies = _nearest(
        ChennaiWaterbody, 6, include_geom=False
    )
    nearby_drains = _nearest(
        ChennaiDrain, 8, include_geom=False
    )
    nearby_hospitals = _nearest(
        ChennaiHospital, 6, include_geom=False
    )
    nearby_fire_stations = _nearest(
        ChennaiFireStation, 5, include_geom=False
    )
    nearby_police = _nearest(
        ChennaiPoliceStation, 5, include_geom=False
    )
    nearby_shelters = _nearest(
        ChennaiShelter, 5, include_geom=False
    )
    nearby_parks = _nearest(
        ChennaiPark, 5, include_geom=False
    )

    has_official_flood_data = (
        db.query(ChennaiFloodZone.id).first() is not None
    )

    nearby_official_flood = (
        _nearest(ChennaiFloodZone, 5, include_geom=False)
        if has_official_flood_data
        else []
    )

    if nearby_hospitals:
        nearby_hospitals[0] = _attach_optional_road_travel(
            lat_f,
            lng_f,
            nearby_hospitals[0],
            enable_osrm=include_road_routing,
        )

    if nearby_fire_stations:
        nearby_fire_stations[0] = _attach_optional_road_travel(
            lat_f,
            lng_f,
            nearby_fire_stations[0],
            enable_osrm=include_road_routing,
        )

    osm_flood_tags_nearby: List[Dict[str, Any]] = []

    osm_flood_loaded = _load_geojson_file(
        DATA_PROCESSED_DIR / "osm_flood_tags.geojson"
    )

    for feature in osm_flood_loaded.get("features") or []:
        properties = feature.get("properties") or {}

        flood_lat = properties.get("latitude")
        flood_lng = properties.get("longitude")

        if _is_valid_lat_lng(flood_lat, flood_lng):
            distance = _haversine_m(
                lat_f,
                lng_f,
                float(flood_lat),
                float(flood_lng),
            )

            if distance <= radius_m:
                osm_flood_tags_nearby.append(
                    {
                        "geo_id": properties.get("geo_id"),
                        "name": properties.get("name"),
                        "category": properties.get("category"),
                        "straight_line_distance_m": round(
                            distance, 1
                        ),
                        "distance_method": "HAVERSINE_STRAIGHT_LINE",
                        "verification_status": properties.get(
                            "verification_status"
                        ),
                    }
                )

    osm_flood_tags_nearby.sort(
        key=lambda item: item["straight_line_distance_m"]
    )

    nearest_drain_m = (
        nearby_drains[0]["straight_line_distance_m"]
        if nearby_drains
        else None
    )

    nearest_waterbody_m = (
        nearby_waterbodies[0]["straight_line_distance_m"]
        if nearby_waterbodies
        else None
    )

    nearest_road_m = (
        nearby_roads[0]["straight_line_distance_m"]
        if nearby_roads
        else None
    )

    candidates: List[Dict[str, Any]] = []

    for item in nearby_shelters + nearby_parks:
        is_park = item.get("category") in (
            "park",
            "playground",
            "recreation_ground",
        )

        candidates.append(
            {
                **item,
                "candidate_type": (
                    "OPEN_PARK_OR_GROUND"
                    if is_park
                    else "COMMUNITY_SHELTER_OR_CENTRE"
                ),
                "assessment_label": (
                    "CANDIDATE — REQUIRES SAFETY VERIFICATION"
                ),
                "is_certified_safe": False,
                "requires_field_safety_assessment": True,
                "safety_caveat": (
                    "CANDIDATE — REQUIRES SAFETY VERIFICATION: "
                    "Do not classify as safe based solely on park "
                    "or shelter status. Field verification of flood "
                    "exposure, waterbody/drainage clearance, road "
                    "access, capacity, and structural safety is required."
                ),
                "nearest_known_drain_m": nearest_drain_m,
                "assessment_criteria_status": {
                    "flood_exposure": (
                        "OFFICIAL_DATASET_UNAVAILABLE"
                        if not has_official_flood_data
                        else (
                            f"{len(nearby_official_flood)} "
                            f"official flood record(s) within "
                            f"{int(radius_m)}m"
                        )
                    ),
                    "waterbody_proximity_note": (
                        f"Nearest mapped waterbody "
                        f"{nearest_waterbody_m}m "
                        "(context only, NOT proof of flood risk)"
                        if nearest_waterbody_m is not None
                        else "No mapped waterbody within radius"
                    ),
                    "nearest_waterbody_m": nearest_waterbody_m,
                    "nearest_drain_m": nearest_drain_m,
                    "road_access_m": nearest_road_m,
                    "capacity_and_accessibility": "UNVERIFIED",
                    "structural_and_elevation_check": (
                        "REQUIRES_FIELD_VERIFICATION"
                    ),
                },
            }
        )

    candidates.sort(
        key=lambda candidate: (
            candidate.get("straight_line_distance_m")
            or candidate.get("distance_m")
            or 999999
        )
    )

    has_any_context = any(
        [
            nearby_roads,
            nearby_waterbodies,
            nearby_drains,
            nearby_hospitals,
            nearby_fire_stations,
            candidates,
        ]
    )

    assessment_status = (
        "PARTIAL_GIS_CONTEXT_UNVERIFIED"
        if has_any_context
        else "UNAVAILABLE_NO_NEARBY_GIS_FEATURES_DO_NOT_ASSUME_SAFE"
    )

    return {
        "school": _serialize_feature(
            school,
            include_geometry=True,
        ),
        "search_radius_m": radius_m,
        "operational_boundary": (
            _scope_metadata(school.boundary_scope)[0]
            if school.boundary_scope in VALID_SCOPES
            else school.boundary_scope
        ),
        "nearby_search_scope": nearby_scope,
        "preparedness_assessment_status": assessment_status,
        "distance_methodology": {
            "straight_line": (
                "HAVERSINE_STRAIGHT_LINE (straight_line_distance_m)"
            ),
            "road_network": (
                "OSRM_ROAD_NETWORK when available on nearest "
                "primary emergency facilities (road_travel_distance_km)"
            ),
        },
        "provenance_notice": (
            "Facility and terrain layers originate from "
            "community-mapped OpenStreetMap (ODbL) and DataMeet "
            "civic boundaries. Official GCC flood-inundation zones "
            "and UDISE+ enrollment counts are not populated unless "
            "verified datasets are provided."
        ),
        "nearby_roads": nearby_roads,
        "nearby_waterbodies": nearby_waterbodies,
        "nearby_drainage": nearby_drains,
        "nearby_hospitals": nearby_hospitals,
        "nearby_fire_stations": nearby_fire_stations,
        "nearby_police_stations": nearby_police,
        "candidate_assembly_locations": candidates[:8],
        "available_historical_flood_info": {
            "official_flood_dataset_status": (
                "AVAILABLE"
                if has_official_flood_data
                else "MISSING_OFFICIAL_DATASET"
            ),
            "official_records_nearby": nearby_official_flood,
            "osm_flood_tags_dataset_status": (
                osm_flood_loaded.get("dataset_status")
            ),
            "unverified_osm_flood_tags_nearby": (
                osm_flood_tags_nearby[:5]
            ),
            "notice": (
                "Official GCC/TNSDMA flood-prone polygons are not "
                "present in open downloads (OpenCity HTTP 403). "
                "Waterbody proximity and community OSM flood tags "
                "are context signals only, NOT proof of flooding."
                if not has_official_flood_data
                else (
                    "Official historical flood records retrieved "
                    "within search radius."
                )
            ),
        },
    }


def _safe_load_json_file(
    path: Path,
) -> Tuple[Optional[Dict[str, Any]], str]:
    if not path.exists():
        return None, "MISSING_FILE"

    try:
        parsed = json.loads(
            path.read_text(encoding="utf-8")
        )

        if not isinstance(parsed, dict):
            return None, "INVALID_JSON_STRUCTURE"

        return parsed, "AVAILABLE"

    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ):
        return None, "INVALID_JSON"


@router.get("/provenance")
def get_geography_provenance(
    db: Session = Depends(get_db),
):
    """Return dynamic SQLite dataset provenance and verified data gaps."""

    download_manifest, manifest_status = _safe_load_json_file(
        DATA_METADATA_DIR / "download_manifest.json"
    )

    report_summary, report_status = _safe_load_json_file(
        DATA_METADATA_DIR / "chennai_data_integration_report.json"
    )

    download_by_layer = {
        entry.get("layer"): entry
        for entry in (
            download_manifest.get("layers") or []
        )
        if isinstance(entry, dict) and entry.get("layer")
    } if download_manifest else {}

    counts: Dict[str, Any] = {}
    dataset_lifecycle: Dict[str, Any] = {}
    missing_official: List[str] = []

    for table_name, layer_key, model_cls in _LAYER_RAW_TO_KEY:
        total = db.query(model_cls).count()

        gcc_count = (
            db.query(model_cls)
            .filter(model_cls.boundary_scope == "GCC")
            .count()
        )

        cma_outside_count = (
            db.query(model_cls)
            .filter(
                model_cls.boundary_scope == "CMA_OUTSIDE_GCC"
            )
            .count()
        )

        unverified_count = (
            db.query(model_cls)
            .filter(
                model_cls.verification_status.ilike(
                    "%UNVERIFIED%"
                )
            )
            .count()
        )

        verified_count = max(
            0,
            total - unverified_count,
        )

        raw_directory = DATA_RAW_DIR / layer_key

        has_raw = (
            raw_directory.exists()
            and any(raw_directory.iterdir())
        )

        processed_path = (
            DATA_PROCESSED_DIR / f"{layer_key}.geojson"
        )

        processed_geojson = _load_geojson_file(
            processed_path
        )

        processed_count = len(
            processed_geojson.get("features") or []
        )

        if total > 0 and verified_count > 0:
            lifecycle = "IMPORTED_AND_AVAILABLE"

        elif total > 0 and unverified_count > 0:
            lifecycle = "AVAILABLE_UNVERIFIED"

        elif processed_count > 0 and total == 0:
            lifecycle = "PROCESSED_NOT_IMPORTED"

        elif has_raw and processed_count == 0:
            lifecycle = "DOWNLOADED_NOT_PROCESSED"

        else:
            lifecycle = (
                "OFFICIAL_DATASET_UNAVAILABLE"
                if layer_key == "flood_zones"
                else "MISSING_SOURCE"
            )

        download_entry = (
            download_by_layer.get(layer_key) or {}
        )

        counts[table_name] = {
            "total": total,
            "gcc": gcc_count,
            "cma_outside_gcc": cma_outside_count,
            "verified": verified_count,
            "unverified": unverified_count,
        }

        dataset_lifecycle[layer_key] = {
            "table": table_name,
            "lifecycle_status": lifecycle,
            "raw_present": has_raw,
            "processed_geojson_status": (
                processed_geojson.get("dataset_status")
            ),
            "processed_feature_count": processed_count,
            "db_total": total,
            "source_organization": (
                download_entry.get("source_organization")
                or (
                    "OpenStreetMap Contributors"
                    if unverified_count > 0
                    else "Unavailable Official Source"
                )
            ),
            "source_url": (
                download_entry.get("url")
                or download_entry.get("source_url")
            ),
            "license": download_entry.get("license"),
            "download_status": download_entry.get("status"),
        }

    # Compute missing official datasets from database and manifest.
    if counts["chennai_flood_zones"]["total"] == 0:
        missing_official.append(
            "chennai_flood_zones: 0 rows imported — official "
            "GCC/TNSDMA flood polygons unavailable from automated "
            "download (OpenCity HTTP 403 / TNSDMA SSL)."
        )

    if (
        db.query(ChennaiSchool.id)
        .filter(
            ChennaiSchool.student_count.isnot(None)
        )
        .first()
        is None
    ):
        missing_official.append(
            "chennai_schools.student_count: NULL across all "
            "imported schools — verified UDISE+ student "
            "population export not loaded."
        )

    report_manifest_missing = (
        (download_manifest or {}).get(
            "unavailable_official_sources"
        )
        or (report_summary or {}).get("missing_datasets")
        or []
    )

    for item in report_manifest_missing:
        if isinstance(item, dict) and item.get("dataset"):
            description = (
                f"{item['dataset']} "
                f"({item.get('source_url', 'unknown')}): "
                f"{item.get('reason', 'unavailable')}"
            )

            if description not in missing_official:
                missing_official.append(description)

    return {
        "operational_boundary": (
            "Greater Chennai Corporation (GCC)"
        ),
        "extended_boundary": (
            "Chennai Metropolitan Area (CMA)"
        ),
        "attribution": OSM_ATTRIBUTION,
        "table_counts": counts,
        "dataset_lifecycle": dataset_lifecycle,
        "manifest_status": manifest_status,
        "integration_report_status": report_status,
        "missing_official_datasets": missing_official,
        "integration_report": report_summary,
    }