"""Chennai GIS context resolver for the five-agent AI emergency workflow (Phase 8).

Queries the verified SQLite Chennai geospatial tables (GCC default + CMA layer)
to provide terrain, facility, road, school, and flood-provenance context without
fabricating live telemetry, student counts, flood classifications, or hospital stock.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple, Type

from sqlalchemy.orm import Session

from app.models_chennai import (
    ChennaiDrain,
    ChennaiFireStation,
    ChennaiFloodZone,
    ChennaiGovernmentBuilding,
    ChennaiHospital,
    ChennaiLocality,
    ChennaiPark,
    ChennaiPoliceStation,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiWard,
    ChennaiWaterbody,
)

# Enclosing operational bounds for Greater Chennai Corporation + Expanded CMA (5,904 sq km)
CHENNAI_CMA_BBOX = {
    "south": 12.56,
    "west": 79.72,
    "north": 13.56,
    "east": 80.38,
}


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * radius * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def is_within_chennai_bbox(lat: Optional[float], lng: Optional[float]) -> bool:
    if lat is None or lng is None:
        return False
    try:
        lat_f, lng_f = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    return (
        CHENNAI_CMA_BBOX["south"] <= lat_f <= CHENNAI_CMA_BBOX["north"]
        and CHENNAI_CMA_BBOX["west"] <= lng_f <= CHENNAI_CMA_BBOX["east"]
    )


def _nearest_features(
    db: Session,
    model_cls: Type[Any],
    lat: float,
    lng: float,
    radius_m: float = 2000.0,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    dlat = (radius_m / 111320.0) * 1.15
    dlon = (radius_m / max(10000.0, 111320.0 * math.cos(math.radians(lat)))) * 1.15
    candidates = (
        db.query(model_cls)
        .filter(
            model_cls.latitude >= lat - dlat,
            model_cls.latitude <= lat + dlat,
            model_cls.longitude >= lng - dlon,
            model_cls.longitude <= lng + dlon,
        )
        .all()
    )
    ranked: List[Tuple[float, Any]] = []
    for row in candidates:
        dist = haversine_m(lat, lng, row.latitude, row.longitude)
        if dist <= radius_m:
            ranked.append((dist, row))
    ranked.sort(key=lambda pair: pair[0])

    results: List[Dict[str, Any]] = []
    for dist, row in ranked[:limit]:
        results.append(
            {
                "id": row.id,
                "geo_id": row.geo_id,
                "name": row.name,
                "category": row.category,
                "zone": row.zone,
                "ward": row.ward,
                "boundary_scope": row.boundary_scope,
                "latitude": row.latitude,
                "longitude": row.longitude,
                "straight_line_distance_m": round(dist, 1),
                "distance_method": "HAVERSINE_STRAIGHT_LINE",
                "verification_status": row.verification_status,
                "data_classification": row.data_classification,
                "source": row.source,
            }
        )
    return results


def get_chennai_location_context(
    db: Optional[Session],
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    location_name: Optional[str] = None,
    radius_m: float = 2000.0,
) -> Dict[str, Any]:
    """Retrieve structured Chennai geospatial context around coordinates or matched school/locality."""
    if db is None:
        return {"available": False, "in_chennai": False, "reason": "Database session unavailable"}

    resolved_lat = latitude
    resolved_lng = longitude
    matched_by = "coordinates"

    if (resolved_lat is None or resolved_lng is None) and location_name and str(location_name).strip():
        q = str(location_name).strip()
        school = db.query(ChennaiSchool).filter(ChennaiSchool.name.ilike(f"%{q}%")).first()
        if school:
            resolved_lat, resolved_lng = school.latitude, school.longitude
            matched_by = "school_name"
        else:
            loc = db.query(ChennaiLocality).filter(ChennaiLocality.name.ilike(f"%{q}%")).first()
            if loc:
                resolved_lat, resolved_lng = loc.latitude, loc.longitude
                matched_by = "locality_name"

    if not is_within_chennai_bbox(resolved_lat, resolved_lng):
        return {
            "available": True,
            "in_chennai": False,
            "operational_boundary": "OUTSIDE_CHENNAI_CMA",
            "reason": "Coordinates are outside Chennai CMA operational bounds; Chennai GIS context skipped.",
        }

    lat_f = float(resolved_lat)
    lng_f = float(resolved_lng)

    nearest_wards = _nearest_features(db, ChennaiWard, lat_f, lng_f, radius_m=4000.0, limit=1)
    nearest_localities = _nearest_features(db, ChennaiLocality, lat_f, lng_f, radius_m=radius_m, limit=3)
    nearby_schools = _nearest_features(db, ChennaiSchool, lat_f, lng_f, radius_m=radius_m, limit=3)
    nearby_roads = _nearest_features(db, ChennaiRoad, lat_f, lng_f, radius_m=min(radius_m, 1200.0), limit=5)
    nearby_waterbodies = _nearest_features(db, ChennaiWaterbody, lat_f, lng_f, radius_m=radius_m, limit=4)
    nearby_drains = _nearest_features(db, ChennaiDrain, lat_f, lng_f, radius_m=min(radius_m, 1500.0), limit=4)
    nearby_hospitals = _nearest_features(db, ChennaiHospital, lat_f, lng_f, radius_m=max(radius_m, 3000.0), limit=4)
    nearby_fire_stations = _nearest_features(db, ChennaiFireStation, lat_f, lng_f, radius_m=5000.0, limit=3)
    nearby_police = _nearest_features(db, ChennaiPoliceStation, lat_f, lng_f, radius_m=4000.0, limit=3)
    nearby_shelters = _nearest_features(db, ChennaiShelter, lat_f, lng_f, radius_m=radius_m, limit=3)
    nearby_parks = _nearest_features(db, ChennaiPark, lat_f, lng_f, radius_m=radius_m, limit=3)
    nearby_govt = _nearest_features(db, ChennaiGovernmentBuilding, lat_f, lng_f, radius_m=radius_m, limit=4)

    official_flood_total = db.query(ChennaiFloodZone).count()
    nearby_official_flood = (
        _nearest_features(db, ChennaiFloodZone, lat_f, lng_f, radius_m=radius_m, limit=3)
        if official_flood_total > 0
        else []
    )

    ward_ref = nearest_wards[0] if nearest_wards else None
    school_ref = nearby_schools[0] if nearby_schools else None
    loc_ref = nearest_localities[0] if nearest_localities else None

    zone_name = (
        (ward_ref and ward_ref.get("zone"))
        or (school_ref and school_ref.get("zone"))
        or (loc_ref and loc_ref.get("zone"))
    )
    ward_name = (
        (ward_ref and ward_ref.get("name"))
        or (school_ref and school_ref.get("ward"))
        or (loc_ref and loc_ref.get("ward"))
    )
    boundary_scope = "GCC" if zone_name else (
        (school_ref and school_ref.get("boundary_scope"))
        or (loc_ref and loc_ref.get("boundary_scope"))
        or "CMA_OUTSIDE_GCC"
    )

    candidate_assembly: List[Dict[str, Any]] = []
    for cand in sorted(
        nearby_shelters + nearby_parks,
        key=lambda item: item["straight_line_distance_m"],
    )[:4]:
        candidate_assembly.append(
            {
                **cand,
                "assessment_label": "CANDIDATE — REQUIRES SAFETY VERIFICATION",
                "is_certified_safe": False,
            }
        )

    return {
        "available": True,
        "in_chennai": True,
        "matched_by": matched_by,
        "operational_boundary": boundary_scope,
        "zone": zone_name,
        "ward": ward_name,
        "nearest_locality": loc_ref["name"] if loc_ref else None,
        "nearby_schools": nearby_schools,
        "nearby_roads": nearby_roads,
        "nearby_waterbodies": nearby_waterbodies,
        "nearby_drainage": nearby_drains,
        "nearby_hospitals": nearby_hospitals,
        "nearby_fire_stations": nearby_fire_stations,
        "nearby_police_stations": nearby_police,
        "candidate_assembly_locations": candidate_assembly,
        "official_flood_zones_count": official_flood_total,
        "nearby_official_flood_zones": nearby_official_flood,
        "disclaimers": {
            "source_status": "OSM community-mapped data (ODbL, COMMUNITY_MAPPED_UNVERIFIED) and DataMeet civic boundaries.",
            "flood_disclaimer": "Proximity to a waterbody or drain is static hydrological context only and NOT proof of flooding.",
            "resource_disclaimer": "Facility coordinates are static GIS records; live hospital bed counts and vehicle readiness are not fabricated.",
            "assembly_disclaimer": "Parks and relief centres remain CANDIDATE — REQUIRES SAFETY VERIFICATION unless officially certified.",
        },
    }
