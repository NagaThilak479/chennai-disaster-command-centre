from __future__ import annotations

import datetime
import json
import math
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    AssemblyPoint,
    ClassroomAccountability,
    CorsReferenceStation,
    EvacuationRoutePlan,
    Incident,
    PositioningReading,
    School,
    SchoolBuilding,
)
from app.schemas import (
    AssemblyPointCreate,
    AssemblyPointSchema,
    AssemblyPointUpdate,
    ClassroomAccountabilityCreate,
    ClassroomAccountabilitySchema,
    ClassroomAccountabilityUpdate,
    CorsReferenceStationSchema,
    EvacuationPlanRequest,
    EvacuationRoutePlanSchema,
    PositioningIngestRequest,
    PositioningReadingSchema,
    SchoolBuildingCreate,
    SchoolBuildingSchema,
    SchoolBuildingUpdate,
    SchoolCreate,
    SchoolSchema,
    SchoolUpdate,
)
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["School Preparedness & CORS Positioning"])

_POSITIONING_TRANSPARENCY_NOTICE = (
    "Positioning provenance is strictly verified: BROWSER_GPS_FALLBACK reflects device geolocation, "
    "STATIC_CAMPUS_SURVEY reflects surveyed building coordinates, and SIMULATED_CORS is software-generated test data. "
    "Centimeter-level RTK claims are disabled unless a validated NTRIP_RTCM stream is connected."
)


def _haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _point_to_segment_m(
    plat: float,
    plng: float,
    alat: float,
    alng: float,
    blat: float,
    blng: float,
) -> float:
    """Local equirectangular approximation for campus-scale point-to-segment distance in meters."""
    lat_scale = 111320.0
    lng_scale = 111320.0 * math.cos(math.radians((alat + blat) / 2.0))
    px, py = (plng - alng) * lng_scale, (plat - alat) * lat_scale
    bx, by = (blng - alng) * lng_scale, (blat - alat) * lat_scale
    seg_len_sq = bx * bx + by * by
    if seg_len_sq < 1e-6:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / seg_len_sq))
    proj_x = t * bx
    proj_y = t * by
    return math.hypot(px - proj_x, py - proj_y)


def _detour_waypoint(
    alat: float,
    alng: float,
    blat: float,
    blng: float,
    hlat: float,
    hlng: float,
    offset_m: float,
) -> List[float]:
    """Compute a perpendicular campus waypoint steering away from a hazard coordinate."""
    lat_scale = 111320.0
    lng_scale = 111320.0 * math.cos(math.radians((alat + blat) / 2.0))
    dx = (blng - alng) * lng_scale
    dy = (blat - alat) * lat_scale
    norm = math.hypot(dx, dy) or 1.0
    # Unit normal vectors
    nx, ny = -dy / norm, dx / norm
    mid_x = dx * 0.5
    mid_y = dy * 0.5
    hx = (hlng - alng) * lng_scale
    hy = (hlat - alat) * lat_scale

    # Pick the normal direction further away from the hazard
    cand1_x, cand1_y = mid_x + nx * offset_m, mid_y + ny * offset_m
    cand2_x, cand2_y = mid_x - nx * offset_m, mid_y - ny * offset_m
    d1 = math.hypot(cand1_x - hx, cand1_y - hy)
    d2 = math.hypot(cand2_x - hx, cand2_y - hy)
    wx, wy = (cand1_x, cand1_y) if d1 >= d2 else (cand2_x, cand2_y)
    return [round(alat + wy / lat_scale, 6), round(alng + wx / lng_scale, 6)]


def _get_school_full(db: Session, school_id: int) -> School:
    school = (
        db.query(School)
        .options(
            selectinload(School.buildings),
            selectinload(School.assembly_points),
            selectinload(School.classrooms),
            selectinload(School.evacuation_routes),
            selectinload(School.cors_stations),
        )
        .filter(School.id == school_id)
        .first()
    )
    if not school:
        raise HTTPException(status_code=404, detail="School profile not found.")
    return school


@router.get("/schools", response_model=List[SchoolSchema])
def list_schools(db: Session = Depends(get_db)):
    return (
        db.query(School)
        .options(
            selectinload(School.buildings),
            selectinload(School.assembly_points),
            selectinload(School.classrooms),
            selectinload(School.evacuation_routes),
            selectinload(School.cors_stations),
        )
        .order_by(School.id.asc())
        .all()
    )


@router.post("/schools", response_model=SchoolSchema)
def create_school(payload: SchoolCreate, db: Session = Depends(get_db)):
    existing = db.query(School).filter(School.code == payload.code.strip()).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"School code '{payload.code}' already exists.")
    school = School(
        name=payload.name.strip(),
        code=payload.code.strip(),
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        total_students=payload.total_students,
        total_staff=payload.total_staff,
        emergency_contact=payload.emergency_contact,
    )
    db.add(school)
    db.commit()
    return _get_school_full(db, school.id)


@router.patch("/schools/{school_id}", response_model=SchoolSchema)
def update_school(school_id: int, payload: SchoolUpdate, db: Session = Depends(get_db)):
    school = db.query(School).filter(School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School profile not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(school, field, value)
    db.commit()
    return _get_school_full(db, school_id)


@router.post("/schools/{school_id}/buildings", response_model=SchoolBuildingSchema)
def create_building(school_id: int, payload: SchoolBuildingCreate, db: Session = Depends(get_db)):
    _get_school_full(db, school_id)
    building = SchoolBuilding(
        school_id=school_id,
        name=payload.name.strip(),
        block_code=payload.block_code.strip(),
        floors=payload.floors,
        occupancy=payload.occupancy,
        latitude=payload.latitude,
        longitude=payload.longitude,
        primary_exit_lat=payload.primary_exit_lat,
        primary_exit_lng=payload.primary_exit_lng,
        status=payload.status,
        footprint_json=payload.footprint_json,
    )
    db.add(building)
    db.commit()
    db.refresh(building)
    return building


@router.patch("/schools/{school_id}/buildings/{building_id}", response_model=SchoolBuildingSchema)
def update_building(
    school_id: int,
    building_id: int,
    payload: SchoolBuildingUpdate,
    db: Session = Depends(get_db),
):
    building = (
        db.query(SchoolBuilding)
        .filter(SchoolBuilding.id == building_id, SchoolBuilding.school_id == school_id)
        .first()
    )
    if not building:
        raise HTTPException(status_code=404, detail="School building not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(building, field, value)
    db.commit()
    db.refresh(building)
    return building


@router.post("/schools/{school_id}/assembly-points", response_model=AssemblyPointSchema)
def create_assembly_point(school_id: int, payload: AssemblyPointCreate, db: Session = Depends(get_db)):
    _get_school_full(db, school_id)
    ap = AssemblyPoint(
        school_id=school_id,
        name=payload.name.strip(),
        zone_code=payload.zone_code.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        capacity=payload.capacity,
        elevation_m=payload.elevation_m,
        is_covered=payload.is_covered,
        readiness_status=payload.readiness_status,
        notes=payload.notes,
    )
    db.add(ap)
    db.commit()
    db.refresh(ap)
    ws_manager.broadcast_from_sync(
        "school_update",
        {"school_id": school_id, "entity": "assembly_point", "id": ap.id},
        is_simulated=False,
    )
    return ap


@router.patch("/schools/{school_id}/assembly-points/{ap_id}", response_model=AssemblyPointSchema)
def update_assembly_point(
    school_id: int,
    ap_id: int,
    payload: AssemblyPointUpdate,
    db: Session = Depends(get_db),
):
    ap = (
        db.query(AssemblyPoint)
        .filter(AssemblyPoint.id == ap_id, AssemblyPoint.school_id == school_id)
        .first()
    )
    if not ap:
        raise HTTPException(status_code=404, detail="Assembly point not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ap, field, value)
    db.commit()
    db.refresh(ap)
    ws_manager.broadcast_from_sync(
        "school_update",
        {"school_id": school_id, "entity": "assembly_point", "id": ap.id},
        is_simulated=False,
    )
    return ap


@router.post("/schools/{school_id}/classrooms", response_model=ClassroomAccountabilitySchema)
def create_classroom(
    school_id: int,
    payload: ClassroomAccountabilityCreate,
    db: Session = Depends(get_db),
):
    _get_school_full(db, school_id)
    room = ClassroomAccountability(
        school_id=school_id,
        building_id=payload.building_id,
        assembly_point_id=payload.assembly_point_id,
        room_name=payload.room_name.strip(),
        grade_or_dept=payload.grade_or_dept.strip(),
        teacher_name=payload.teacher_name,
        expected_students=payload.expected_students,
        accounted_students=0,
        missing_students=0,
        status="UNVERIFIED",
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.patch("/schools/{school_id}/classrooms/{room_id}", response_model=ClassroomAccountabilitySchema)
def update_classroom_accountability(
    school_id: int,
    room_id: int,
    payload: ClassroomAccountabilityUpdate,
    db: Session = Depends(get_db),
):
    room = (
        db.query(ClassroomAccountability)
        .filter(ClassroomAccountability.id == room_id, ClassroomAccountability.school_id == school_id)
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Classroom roll-call record not found.")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(room, field, value)

    if room.accounted_students > room.expected_students and "expected_students" not in data:
        room.accounted_students = room.expected_students
    if "missing_students" not in data and room.status in {"SAFE_AT_ASSEMBLY", "MISSING_REPORTED"}:
        room.missing_students = max(0, room.expected_students - room.accounted_students)

    db.commit()
    db.refresh(room)
    ws_manager.broadcast_from_sync(
        "school_accountability_update",
        ClassroomAccountabilitySchema.model_validate(room).model_dump(mode="json"),
        is_simulated=False,
    )
    return room


@router.post("/schools/{school_id}/classrooms/reset", response_model=List[ClassroomAccountabilitySchema])
def reset_classroom_roll_call(school_id: int, db: Session = Depends(get_db)):
    _get_school_full(db, school_id)
    rooms = (
        db.query(ClassroomAccountability)
        .filter(ClassroomAccountability.school_id == school_id)
        .all()
    )
    for r in rooms:
        r.accounted_students = 0
        r.missing_students = 0
        r.status = "UNVERIFIED"
        r.verified_by = None
    db.commit()
    for r in rooms:
        db.refresh(r)
    ws_manager.broadcast_from_sync(
        "school_update",
        {"school_id": school_id, "entity": "accountability_reset"},
        is_simulated=False,
    )
    return rooms


@router.post("/schools/{school_id}/evacuation-routes/plan", response_model=List[EvacuationRoutePlanSchema])
def plan_school_evacuation_routes(
    school_id: int,
    payload: EvacuationPlanRequest = EvacuationPlanRequest(),
    db: Session = Depends(get_db),
):
    """
    Compute deterministic campus egress corridors from every school building to the nearest
    non-compromised assembly point, avoiding active incident hazard buffers and recording
    any obstructed direct corridors for map transparency.
    """
    school = _get_school_full(db, school_id)
    if not school.buildings or not school.assembly_points:
        raise HTTPException(
            status_code=422,
            detail="School must have at least one building and one assembly point to plan evacuation routes.",
        )

    if payload.incident_id is not None:
        hazards = (
            db.query(Incident)
            .filter(Incident.id == payload.incident_id, Incident.status != "RESOLVED")
            .all()
        )
    else:
        hazards = db.query(Incident).filter(Incident.status != "RESOLVED").all()

    available_aps = [ap for ap in school.assembly_points if ap.readiness_status != "COMPROMISED"]
    if not available_aps:
        available_aps = list(school.assembly_points)

    for existing in list(school.evacuation_routes):
        db.delete(existing)
    db.flush()

    created_routes: List[EvacuationRoutePlan] = []
    buffer_m = float(payload.hazard_buffer_m)

    for bld in school.buildings:
        start_lat = bld.primary_exit_lat if bld.primary_exit_lat is not None else bld.latitude
        start_lng = bld.primary_exit_lng if bld.primary_exit_lng is not None else bld.longitude

        # Score candidate assembly points by walking distance + hazard clearance
        candidates = []
        for ap in available_aps:
            dist_m = _haversine_m(start_lat, start_lng, ap.latitude, ap.longitude)
            ap_haz_dist = min(
                (_haversine_m(ap.latitude, ap.longitude, h.latitude, h.longitude) for h in hazards),
                default=9999.0,
            )
            seg_haz = None
            seg_haz_dist = 9999.0
            for h in hazards:
                d_seg = _point_to_segment_m(h.latitude, h.longitude, start_lat, start_lng, ap.latitude, ap.longitude)
                if d_seg < seg_haz_dist:
                    seg_haz_dist = d_seg
                    seg_haz = h
            penalty = 10000.0 if ap_haz_dist < buffer_m else (500.0 if seg_haz_dist < buffer_m else 0.0)
            candidates.append((dist_m + penalty, dist_m, ap, seg_haz, seg_haz_dist, ap_haz_dist))

        candidates.sort(key=lambda item: item[0])
        _, direct_dist_m, best_ap, hit_hazard, seg_dist_m, ap_haz_dist = candidates[0]

        if hit_hazard is not None and seg_dist_m < buffer_m:
            # Record blocked direct egress corridor
            blocked_route = EvacuationRoutePlan(
                school_id=school.id,
                building_id=bld.id,
                assembly_point_id=best_ap.id,
                incident_id=hit_hazard.id,
                route_name=f"{bld.block_code} Direct Egress → {best_ap.zone_code} (Obstructed)",
                distance_m=round(direct_dist_m, 1),
                estimated_walk_sec=max(15, int(math.ceil(direct_dist_m / 1.35))),
                status="BLOCKED",
                avoided_hazard=f"#{hit_hazard.id} {hit_hazard.disaster_type} ({round(seg_dist_m, 1)}m from path)",
                geometry_json=json.dumps([[start_lat, start_lng], [best_ap.latitude, best_ap.longitude]]),
            )
            db.add(blocked_route)
            created_routes.append(blocked_route)

            # Compute detour waypoint around hazard
            wp = _detour_waypoint(
                start_lat,
                start_lng,
                best_ap.latitude,
                best_ap.longitude,
                hit_hazard.latitude,
                hit_hazard.longitude,
                offset_m=buffer_m + 35.0,
            )
            detour_m = _haversine_m(start_lat, start_lng, wp[0], wp[1]) + _haversine_m(
                wp[0], wp[1], best_ap.latitude, best_ap.longitude
            )
            safe_status = "CAUTION" if ap_haz_dist < buffer_m else "SAFE"
            detour_route = EvacuationRoutePlan(
                school_id=school.id,
                building_id=bld.id,
                assembly_point_id=best_ap.id,
                incident_id=hit_hazard.id,
                route_name=f"{bld.block_code} Detour Corridor → {best_ap.zone_code}",
                distance_m=round(detour_m, 1),
                estimated_walk_sec=max(20, int(math.ceil(detour_m / 1.35))),
                status=safe_status,
                avoided_hazard=f"Bypassing #{hit_hazard.id} {hit_hazard.disaster_type}",
                geometry_json=json.dumps([[start_lat, start_lng], wp, [best_ap.latitude, best_ap.longitude]]),
            )
            db.add(detour_route)
            created_routes.append(detour_route)
        else:
            safe_status = "CAUTION" if ap_haz_dist < buffer_m else "SAFE"
            safe_route = EvacuationRoutePlan(
                school_id=school.id,
                building_id=bld.id,
                assembly_point_id=best_ap.id,
                incident_id=hazards[0].id if hazards else None,
                route_name=f"{bld.block_code} Safe Egress → {best_ap.zone_code}",
                distance_m=round(direct_dist_m, 1),
                estimated_walk_sec=max(15, int(math.ceil(direct_dist_m / 1.35))),
                status=safe_status,
                avoided_hazard=None,
                geometry_json=json.dumps([[start_lat, start_lng], [best_ap.latitude, best_ap.longitude]]),
            )
            db.add(safe_route)
            created_routes.append(safe_route)

    db.commit()
    for r in created_routes:
        db.refresh(r)

    ws_manager.broadcast_from_sync(
        "school_update",
        {"school_id": school_id, "entity": "evacuation_routes", "count": len(created_routes)},
        is_simulated=False,
    )
    return created_routes


@router.get("/positioning/status")
def get_positioning_status(
    school_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(PositioningReading)
    if school_id is not None:
        q = q.filter((PositioningReading.school_id == school_id) | (PositioningReading.school_id.is_(None)))
    latest = q.order_by(PositioningReading.recorded_at.desc(), PositioningReading.id.desc()).first()

    st_q = db.query(CorsReferenceStation)
    if school_id is not None:
        st_q = st_q.filter((CorsReferenceStation.school_id == school_id) | (CorsReferenceStation.school_id.is_(None)))
    stations = st_q.all()

    actual_cors_connected = bool(
        latest
        and latest.source == "NTRIP_RTCM"
        and not latest.is_simulated
        and latest.is_validated
    )

    return {
        "actual_cors_connected": actual_cors_connected,
        "latest_reading": PositioningReadingSchema.model_validate(latest).model_dump(mode="json") if latest else None,
        "cors_stations": [CorsReferenceStationSchema.model_validate(s).model_dump(mode="json") for s in stations],
        "transparency_notice": _POSITIONING_TRANSPARENCY_NOTICE,
    }


@router.post("/positioning/ingest", response_model=PositioningReadingSchema)
def ingest_positioning_reading(payload: PositioningIngestRequest, db: Session = Depends(get_db)):
    # Enforce CORS positioning honesty: never permit centimeter RTK claims without real NTRIP_RTCM source
    if payload.fix_quality in {"RTK_FIXED", "RTK_FLOAT"} and (payload.source != "NTRIP_RTCM" or payload.is_simulated):
        raise HTTPException(
            status_code=422,
            detail="RTK_FIXED / RTK_FLOAT fix quality is only valid for non-simulated NTRIP_RTCM streams.",
        )
    if payload.accuracy_m is not None and payload.accuracy_m < 0.25 and (payload.source != "NTRIP_RTCM" or payload.is_simulated):
        raise HTTPException(
            status_code=422,
            detail="Sub-25cm accuracy claims require a validated non-simulated NTRIP_RTCM GNSS stream.",
        )

    is_validated = bool(payload.source == "NTRIP_RTCM" and not payload.is_simulated)
    reading = PositioningReading(
        school_id=payload.school_id,
        station_id=payload.station_id or ("BROWSER-GPS" if payload.source == "BROWSER_GPS_FALLBACK" else payload.source),
        source=payload.source,
        fix_quality=payload.fix_quality,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_m=payload.accuracy_m,
        hdop=payload.hdop,
        baseline_km=payload.baseline_km,
        satellites_used=payload.satellites_used,
        is_simulated=payload.is_simulated,
        is_validated=is_validated,
        notes=payload.notes,
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)

    serialized = PositioningReadingSchema.model_validate(reading).model_dump(mode="json")
    ws_manager.broadcast_from_sync("positioning_update", serialized, is_simulated=reading.is_simulated)
    return reading


@router.post("/positioning/simulate-cors", response_model=PositioningReadingSchema)
def emit_simulated_cors_reading(
    school_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Explicitly record a SIMULATED_CORS test reading labeled as simulated (never real RTK)."""
    school = db.query(School).filter(School.id == school_id).first() if school_id else db.query(School).first()
    lat = school.latitude if school else 13.0827
    lng = school.longitude if school else 80.2707
    station = db.query(CorsReferenceStation).first()

    reading = PositioningReading(
        school_id=school.id if school else None,
        station_id=station.station_code if station else "CORS-CHN-SIM01",
        source="SIMULATED_CORS",
        fix_quality="SIMULATED",
        latitude=lat,
        longitude=lng,
        accuracy_m=1.2,
        hdop=1.1,
        baseline_km=0.9,
        satellites_used=0,
        is_simulated=True,
        is_validated=False,
        notes="SIMULATED CORS TEST STREAM — No physical GNSS/RTCM receiver connected.",
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)

    serialized = PositioningReadingSchema.model_validate(reading).model_dump(mode="json")
    ws_manager.broadcast_from_sync("positioning_update", serialized, is_simulated=True)
    return reading
