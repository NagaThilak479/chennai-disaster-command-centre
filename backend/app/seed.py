"""Seed Chennai operational data (non-destructive: each block runs only when its table is empty)."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.chennai.reference import response_unit_catalogue
from app.config import DEFAULT_OFFICER_PIN, logger
from app.models import (
    AssemblyPoint,
    ClassroomAccountability,
    CorsReferenceStation,
    Operator,
    PositioningReading,
    RescueTeam,
    Resource,
    School,
    SchoolBuilding,
)
from app.services.auth_service import hash_secret

# Sample preparedness profile. The site is real (Saidapet, on the Adyar flood plain, flooded in
# 2015 and 2023); the school name, buildings, rooms and staff are ILLUSTRATIVE demo data.
DEMO_SCHOOL = {
    "name": "Demo Govt. Higher Secondary School, Saidapet (sample profile)",
    "code": "GCC-Z10-DEMO-001",
    "address": "Saidapet, Zone X (Kodambakkam), Greater Chennai Corporation",
    "lat": 13.0228, "lng": 80.2245,
}


def _offset(dlat: float, dlng: float):
    return DEMO_SCHOOL["lat"] + dlat, DEMO_SCHOOL["lng"] + dlng


def _box(lat: float, lng: float, h: float = 0.00015, w: float = 0.0002):
    return json.dumps([[lat - h, lng - w], [lat + h, lng - w], [lat + h, lng + w], [lat - h, lng + w]])


def seed_units(db: Session) -> int:
    cat = response_unit_catalogue()
    added = 0
    for u in cat.get("units", []):
        if db.query(RescueTeam).filter(RescueTeam.name == u["name"]).first():
            continue
        db.add(RescueTeam(
            name=u["name"], team_type=u["team_type"], unit_category=u["unit_category"], status="AVAILABLE",
            distance_km=0.0, location_name=u["location_name"], zone=u.get("zone"), latitude=u["latitude"],
            longitude=u["longitude"], personnel=u["personnel"], mobilisation_minutes=u["mobilisation_minutes"],
            capabilities=json.dumps(u.get("capabilities", [])), coordinate_source=u.get("coordinate_source"),
            contact={"TNFRS": "101", "EMRI_108": "108", "GCP": "100", "GCC_SWD": "1913", "GCC_TREE": "1913",
                     "TANGEDCO": "94987 94987", "SDRF": "1070", "NDRF": "1070"}.get(u["unit_category"]),
        ))
        added += 1
    return added


def seed_initial_data(db: Session) -> None:
    if not db.query(RescueTeam).first():
        n = seed_units(db)
        logger.info("Seeded %d Chennai response units", n)

    if not db.query(Resource).first():
        for r in response_unit_catalogue().get("resources", []):
            db.add(Resource(name=r["name"], category=r["category"], quantity=r["quantity"], unit=r["unit"], status="READY"))

    if not db.query(Operator).first():
        pin = hash_secret(DEFAULT_OFFICER_PIN)
        db.add_all([
            Operator(name="Duty Officer — GCC Emergency Operations Centre", role="EOC Duty Officer",
                     badge_number="GCC-EOC-101", status="ACTIVE", pin_hash=pin),
            Operator(name="Zonal Officer — Zone X Kodambakkam", role="Zonal Response Lead",
                     badge_number="GCC-Z10-201", status="ACTIVE", pin_hash=pin),
            Operator(name="Schools Safety Cell — Chennai District", role="Education Safety Officer",
                     badge_number="EDU-CHN-301", status="ACTIVE", pin_hash=pin),
        ])

    if not db.query(School).first():
        _seed_demo_school(db)

    db.commit()


def _seed_demo_school(db: Session) -> None:
    s = DEMO_SCHOOL
    school = School(name=s["name"], code=s["code"], address=s["address"], latitude=s["lat"], longitude=s["lng"],
                    total_students=640, total_staff=38, emergency_contact="GCC helpline 1913")
    db.add(school)
    db.flush()

    blocks = []
    for name, code, floors, occ, dlat, dlng in [
        ("Main Academic Block", "BLK-A", 3, 260, 0.0, 0.0),
        ("Science Labs Block", "BLK-B", 2, 140, 0.0004, -0.0004),
        ("Primary Wing (Ground floor)", "BLK-C", 1, 180, -0.0004, -0.0003),
        ("Office & Sick Room", "BLK-D", 2, 60, -0.0002, 0.0005),
    ]:
        lat, lng = _offset(dlat, dlng)
        b = SchoolBuilding(school_id=school.id, name=name, block_code=code, floors=floors, occupancy=occ,
                           latitude=lat, longitude=lng, primary_exit_lat=lat + 0.0001, primary_exit_lng=lng + 0.0001,
                           status="OPERATIONAL", footprint_json=_box(lat, lng))
        db.add(b)
        blocks.append(b)
    db.flush()

    aps = []
    for name, code, dlat, dlng, cap, covered, note in [
        ("First-floor corridor, Main Block (flood refuge)", "AP-UPPER", 0.0, 0.0001, 400, True,
         "Use during Adyar flooding: ground is low-lying; move students UP, not out."),
        ("Front playground", "AP-FRONT", 0.0007, 0.0003, 500, False, "Fire / gas leak assembly point; away from labs."),
        ("Rear gate open area", "AP-REAR", -0.0008, -0.0002, 250, False, "Second exit; ambulance access from side road."),
    ]:
        lat, lng = _offset(dlat, dlng)
        ap = AssemblyPoint(school_id=school.id, name=name, zone_code=code, latitude=lat, longitude=lng, capacity=cap,
                           elevation_m=None, is_covered=covered, readiness_status="READY", notes=note)
        db.add(ap)
        aps.append(ap)
    db.flush()

    rooms = [
        (0, 0, "Room A-101", "Class 10 - A", "Teacher (Class 10 A)", 42),
        (0, 0, "Room A-204", "Class 12 - Science", "Teacher (Class 12)", 38),
        (1, 1, "Chemistry Lab B-01", "Class 11 - Science", "Lab Assistant", 32),
        (2, 0, "Room C-03", "Class 3 - B", "Teacher (Class 3 B)", 36),
        (2, 0, "Room C-05", "Class 5 - A", "Teacher (Class 5 A)", 40),
        (3, 2, "Office & Sick Room", "Staff", "Office Assistant", 12),
    ]
    for bi, ai, room, grade, teacher, n in rooms:
        db.add(ClassroomAccountability(school_id=school.id, building_id=blocks[bi].id, assembly_point_id=aps[ai].id,
                                       room_name=room, grade_or_dept=grade, teacher_name=teacher, expected_students=n,
                                       accounted_students=0, missing_students=0, status="UNVERIFIED"))

    db.add(CorsReferenceStation(school_id=school.id, station_code="CORS-CHN-SIM01",
                                name="Campus GNSS Reference (Simulated / not connected)",
                                network_name="Simulated CORS Test Harness", latitude=s["lat"] + 0.003,
                                longitude=s["lng"] + 0.003, mountpoint="NONE_CONFIGURED",
                                connection_status="SIMULATED", is_simulated=True))
    db.add(PositioningReading(school_id=school.id, station_id="STATIC-CAMPUS-BASELINE", source="STATIC_CAMPUS_SURVEY",
                              fix_quality="STATIC", latitude=s["lat"], longitude=s["lng"], accuracy_m=5.0,
                              satellites_used=0, is_simulated=False, is_validated=False,
                              notes="Approximate campus coordinate (demo profile)."))
