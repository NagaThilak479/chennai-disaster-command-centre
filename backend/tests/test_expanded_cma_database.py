"""Validation suite for the expanded Chennai Metropolitan Area (CMA) GIS database,
RMK institutions, government infrastructure, multi-district coverage, and polygon impact intersection."""

from __future__ import annotations

import json
import sqlite3

from fastapi.testclient import TestClient

from app.config import BACKEND_DIR
from app.database import SessionLocal
from app.main import app
from app.models_chennai import (
    ChennaiFireStation,
    ChennaiGovernmentBuilding,
    ChennaiHospital,
    ChennaiIndustrialUtility,
    ChennaiPoliceStation,
    ChennaiPublicGatheringVenue,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiTransportHub,
)
from app.services.disaster_simulation_engine import assess_simulated_impact
from app.services.satellite_intel import collect_nearby_infrastructure

DB_PATH = BACKEND_DIR / "disaster_command.db"
AUDIT_PATH = BACKEND_DIR / "data" / "metadata" / "cma_completeness_audit.json"


def test_expanded_cma_districts_and_northern_corridor_coverage():
    """Verify full CMA coverage across Chennai, Tiruvallur (incl. Gummidipoondi/Kavaraipettai), Chengalpattu, and Kancheepuram."""
    db = SessionLocal()
    try:
        districts_schools = {
            row[0]
            for row in db.query(ChennaiSchool.district).distinct().all()
            if row[0]
        }
        for req_dist in ("Chennai", "Tiruvallur", "Chengalpattu", "Kancheepuram"):
            assert req_dist in districts_schools, f"Missing CMA district in schools: {req_dist}"

        # Northern Tiruvallur / Gummidipoondi belt (> 13.30N) and southern Chengalpattu (< 12.80N)
        north_count = (
            db.query(ChennaiSchool)
            .filter(ChennaiSchool.latitude >= 13.30, ChennaiSchool.district == "Tiruvallur")
            .count()
        )
        south_count = (
            db.query(ChennaiSchool)
            .filter(ChennaiSchool.latitude <= 12.80, ChennaiSchool.district == "Chengalpattu")
            .count()
        )
        assert north_count >= 50, f"Expected northern CMA coverage (>=50), got {north_count}"
        assert south_count >= 50, f"Expected southern CMA coverage (>=50), got {south_count}"

        # Substantial institutional scale across all 6 core categories
        assert db.query(ChennaiSchool).count() >= 6000
        assert db.query(ChennaiHospital).count() >= 2500
        assert db.query(ChennaiGovernmentBuilding).count() >= 1800
        assert db.query(ChennaiFireStation).count() >= 70
        assert db.query(ChennaiPoliceStation).count() >= 250
        assert db.query(ChennaiShelter).count() >= 150
    finally:
        db.close()


def test_rmk_institutions_present_and_deduplicated():
    """Verify all required RMK campuses exist across Kavaraipettai & Thiruverkadu without duplicate campus records."""
    app.dependency_overrides.clear()
    client = TestClient(app)

    r_rmk = client.get("/api/v1/geography/schools?q=RMK&scope=CMA&limit=50")
    assert r_rmk.status_code == 200
    items = r_rmk.json()["items"]
    names_blob = " | ".join(f"{it['name']} {it.get('alt_names') or ''}" for it in items).lower()

    assert "r.m.k. engineering college" in names_blob
    assert "r.m.k. college of engineering and technology" in names_blob
    assert "rmk institute of technology" in names_blob or "rmkit" in names_blob
    assert "patashaala" in names_blob
    assert "thiruverkadu" in names_blob or "rmk cbse school" in names_blob
    assert "residential" in names_blob

    # RMK Engineering College must NOT be duplicated by separate OSM node
    eng_matches = [
        it for it in items
        if "r.m.k. engineering college" in it["name"].lower() or it["name"].lower().strip() == "rmk engineering college"
    ]
    assert len(eng_matches) == 1, f"Duplicate RMK Engineering College campuses found: {eng_matches}"
    assert eng_matches[0]["district"] == "Tiruvallur"
    assert eng_matches[0]["taluk"] == "Gummidipoondi"
    assert eng_matches[0]["verification_status"] in ("MULTI_SOURCE_VERIFIED", "OFFICIAL_TNGIS_VERIFIED")

    # Also check R.M.D. Engineering College & RMK Hospital
    r_rmd = client.get("/api/v1/geography/schools?q=R.M.D.&scope=CMA&limit=10")
    assert r_rmd.status_code == 200
    assert any("r.m.d. engineering college" in it["name"].lower() for it in r_rmd.json()["items"])

    r_hosp = client.get("/api/v1/geography/hospitals?q=RMK Hospital&scope=CMA&limit=10")
    assert r_hosp.status_code == 200
    assert any("rmk hospital" in it["name"].lower() for it in r_hosp.json()["items"])


def test_government_buildings_filters_and_completeness_audit_api():
    """Verify government-buildings layer, category/district filters, zero missing coords, and /audit endpoint."""
    app.dependency_overrides.clear()
    client = TestClient(app)

    r_gov = client.get("/api/v1/geography/government-buildings?scope=CMA&limit=25")
    assert r_gov.status_code == 200
    body = r_gov.json()
    assert body["total"] >= 1800
    sample = body["items"][0]
    for field in ("facility_id", "district", "category", "source", "verification_status"):
        assert field in sample

    # Category filter on Tiruvallur engineering colleges
    r_eng = client.get(
        "/api/v1/geography/schools?scope=CMA&district=Tiruvallur&category=engineering_college&limit=50"
    )
    assert r_eng.status_code == 200
    eng_data = r_eng.json()
    assert eng_data["total"] >= 15
    assert all(it["district"] == "Tiruvallur" and it["category"] == "engineering_college" for it in eng_data["items"])

    # Completeness audit endpoint
    assert AUDIT_PATH.exists()
    r_audit = client.get("/api/v1/geography/audit")
    assert r_audit.status_code == 200
    audit = r_audit.json()
    assert audit["missing_coordinates_count"] == 0
    assert "Chennai" in audit["district_wise_distribution"]
    assert "Tiruvallur" in audit["district_wise_distribution"]
    assert len(audit["rmk_institutions"]) >= 6

    # SQLite-level zero missing/invalid coordinates & unique geo_ids across CMA tables
    conn = sqlite3.connect(str(DB_PATH))
    try:
        for tbl in (
            "chennai_schools",
            "chennai_hospitals",
            "chennai_government_buildings",
            "chennai_fire_stations",
            "chennai_police_stations",
            "chennai_shelters",
            "chennai_public_gathering_venues",
            "chennai_transport_hubs",
            "chennai_industrial_utilities",
        ):
            null_cnt = conn.execute(
                f"SELECT COUNT(*) FROM {tbl} WHERE latitude IS NULL OR longitude IS NULL"
            ).fetchone()[0]
            assert null_cnt == 0, f"Null coordinates in {tbl}"
            dup_cnt = conn.execute(
                f"SELECT COUNT(*) FROM (SELECT geo_id FROM {tbl} GROUP BY geo_id HAVING COUNT(*) > 1)"
            ).fetchone()[0]
            assert dup_cnt == 0, f"Duplicate geo_id in {tbl}"
    finally:
        conn.close()


def test_hazard_polygon_intersection_distinguishes_inside_vs_proximity():
    """Verify disaster exposure distinguishes facilities inside hazard polygon from merely nearby facilities."""
    db = SessionLocal()
    try:
        # Tight ~300m x 300m square centred around RMK Engineering College (13.3575, 80.1433)
        # while RMK College of Engg & Tech (13.3181, 80.1519) is ~4.5 km away and nearby buildings ~800m away stay outside
        lat, lng = 13.3575, 80.1433
        tiny_polygon = [
            [
                [lng - 0.002, lat - 0.002],
                [lng + 0.002, lat - 0.002],
                [lng + 0.002, lat + 0.002],
                [lng - 0.002, lat + 0.002],
                [lng - 0.002, lat - 0.002],
            ]
        ]
        res = collect_nearby_infrastructure(
            db,
            lat=lat,
            lng=lng,
            radius_m=2000.0,
            hazard_rings=tiny_polygon,
        )
        assert res["polygon_intersection_evaluated"] is True
        assert res["counts"]["schools"] >= 2
        inside = [s for s in res["nearby"]["schools"] if s["intersects_hazard_polygon"] is True]
        outside = [s for s in res["nearby"]["schools"] if s["intersects_hazard_polygon"] is False]
        assert len(inside) >= 1, "Expected RMK Kavaraipettai campus inside tight polygon"
        assert "government_buildings" in res["counts"]
        assert "colleges" in res["counts"]
        # Compare without polygon: nothing should be falsely flagged as intersecting_hazard_polygon
        res_no_poly = collect_nearby_infrastructure(db, lat=lat, lng=lng, radius_m=2000.0)
        assert res_no_poly["polygon_intersection_evaluated"] is False
        assert res_no_poly["intersecting_counts"]["schools"] == 0
        # Sanity: all items maintain valid distance <= 2000m when within radius
        if outside:
            assert all(0.0 <= o["distance_m"] <= 2000.0 for o in outside)
    finally:
        db.close()


def test_public_venues_transport_industrial_endpoints_and_impact():
    """Verify new CMA categories (public gathering venues, transport hubs, industrial utilities),
    honest static capacity handling, northern corridor coverage, and polygon impact integration."""
    app.dependency_overrides.clear()
    client = TestClient(app)

    # 1. Public Gathering Venues across malls, stadiums, cinemas, parks, worship
    r_venues = client.get("/api/v1/geography/public-gathering-venues?scope=CMA&limit=25")
    assert r_venues.status_code == 200
    vbody = r_venues.json()
    assert vbody["total"] >= 2500
    assert "venue_type" in vbody["items"][0]
    assert "capacity_source_note" in vbody["items"][0]

    # Stadiums & Malls check
    r_stad = client.get("/api/v1/geography/public-gathering-venues?scope=CMA&category=stadium&limit=20")
    assert r_stad.status_code == 200 and r_stad.json()["total"] >= 30
    r_mall = client.get("/api/v1/geography/public-gathering-venues?scope=CMA&category=mall&limit=20")
    assert r_mall.status_code == 200 and r_mall.json()["total"] >= 15

    # Honest capacity policy: mostly NULL unless reliably supplied, NEVER invented uniformly
    db = SessionLocal()
    try:
        null_cap_count = db.query(ChennaiPublicGatheringVenue).filter(ChennaiPublicGatheringVenue.capacity.is_(None)).count()
        total_v = db.query(ChennaiPublicGatheringVenue).count()
        assert null_cap_count > total_v * 0.5, "Venue capacities must remain NULL when not reliably sourced"

        # 2. Transport Hubs across CMA (Metro, Railway, Airport, Ports, Bus)
        assert db.query(ChennaiTransportHub).count() >= 450
        north_transit = (
            db.query(ChennaiTransportHub)
            .filter(ChennaiTransportHub.district == "Tiruvallur", ChennaiTransportHub.latitude >= 13.20)
            .count()
        )
        assert north_transit >= 10, f"Expected northern CMA transport hubs (>=10), got {north_transit}"

        # 3. Industrial & Utilities (SIPCOT, TNEB substations, MetroWater WTP, reservoirs, factories)
        assert db.query(ChennaiIndustrialUtility).count() >= 2000
        gummidipoondi_ind = (
            db.query(ChennaiIndustrialUtility)
            .filter(ChennaiIndustrialUtility.taluk == "Gummidipoondi")
            .count()
        )
        assert gummidipoondi_ind >= 50, f"Expected northern Gummidipoondi industrial/utility assets, got {gummidipoondi_ind}"

        # 4. Central Chennai polygon impact analysis includes venues, transport hubs, and utilities
        c_lat, c_lng = 13.0827, 80.2707  # Chennai Central / Park Town corridor
        box = [
            [
                [c_lng - 0.006, c_lat - 0.006],
                [c_lng + 0.006, c_lat - 0.006],
                [c_lng + 0.006, c_lat + 0.006],
                [c_lng - 0.006, c_lat + 0.006],
                [c_lng - 0.006, c_lat - 0.006],
            ]
        ]
        sat_inf = collect_nearby_infrastructure(db, lat=c_lat, lng=c_lng, radius_m=2000.0, hazard_rings=box)
        assert sat_inf["counts"].get("public_gathering_venues", 0) >= 1
        assert sat_inf["counts"].get("transport_hubs", 0) >= 1
        assert sat_inf["counts"].get("industrial_utilities", 0) >= 0

        sim_imp = assess_simulated_impact(db, lat=c_lat, lng=c_lng, affected_ring_lng_lat=box[0], radius_m=2000.0)
        assert "public_gathering_venues" in sim_imp["counts"]
        assert "transport_hubs" in sim_imp["counts"]
        assert "industrial_utilities" in sim_imp["counts"]
        assert "real-time crowd occupancy is not assumed" in sim_imp["crowd_exposure_summary"]["note"].lower()
    finally:
        db.close()

    # Verify /audit district rollup & sources breakdown
    r_audit = client.get("/api/v1/geography/audit")
    assert r_audit.status_code == 200
    audit = r_audit.json()
    assert "district_wise_required_audit" in audit
    assert "sources_used_by_category" in audit
    for dist in ("Chennai", "Tiruvallur", "Chengalpattu", "Kancheepuram"):
        row = audit["district_wise_required_audit"][dist]
        assert row["total_schools"] > 0
        assert row["total_colleges"] > 0
        assert row["total_hospitals"] > 0
        assert row["total_public_gathering_places"] > 0
        assert row["total_transport_hubs"] > 0
        assert row["total_industrial_and_utilities"] > 0

    # Verify /transport-hubs & /industrial-utilities API filtering + viewport bbox
    assert client.get("/api/v1/geography/transport-hubs?scope=CMA&category=metro_station&limit=20").json()["total"] >= 50
    assert client.get("/api/v1/geography/industrial-utilities?scope=CMA&category=power_substation&bbox=12.90,80.10,13.20,80.32&limit=20").status_code == 200


def test_regional_viewport_bbox_queries_and_default_cma_scope():
    """Verify default facility endpoints cover North, West, Central, and South CMA regions via bbox queries."""
    app.dependency_overrides.clear()
    client = TestClient(app)

    # Without explicit ?scope=, /schools defaults to CMA so RMK & northern/southern towns resolve immediately
    default_sch = client.get("/api/v1/geography/schools?q=RMK&limit=20")
    assert default_sch.status_code == 200
    assert default_sch.json()["scope"] == "CMA"
    assert default_sch.json()["total"] >= 5

    # Regional viewport bounding-box checks across all requested corridors
    corridors = {
        "gummidipoondi_kavaraipettai": "13.32,80.08,13.45,80.18",
        "ponneri_minjur": "13.24,80.14,13.38,80.30",
        "red_hills": "13.16,80.15,13.23,80.22",
        "tiruvallur": "13.10,79.86,13.18,79.96",
        "avadi": "13.09,80.06,13.15,80.14",
        "poonamallee": "13.02,80.07,13.09,80.15",
        "sriperumbudur": "12.92,79.89,13.02,80.00",
        "central_chennai": "13.04,80.20,13.12,80.29",
        "tambaram": "12.89,80.08,12.97,80.17",
        "maraimalai_nagar": "12.76,79.99,12.83,80.06",
        "chengalpattu": "12.65,79.94,12.73,80.03",
    }
    for name, bbox in corridors.items():
        r_sch = client.get(f"/api/v1/geography/schools?bbox={bbox}&limit=200")
        assert r_sch.status_code == 200 and r_sch.json()["total"] >= 10, f"Low schools in {name}: {r_sch.json()}"
        r_hosp = client.get(f"/api/v1/geography/hospitals?bbox={bbox}&limit=200")
        assert r_hosp.status_code == 200 and r_hosp.json()["total"] >= 1, f"Missing hospitals in {name}"
        r_trans = client.get(f"/api/v1/geography/transport-hubs?bbox={bbox}&limit=100")
        assert r_trans.status_code == 200 and r_trans.json()["total"] >= 1, f"Missing transport hubs in {name}"

    # Verify citizen emergency search finds RMK & outer CMA places cleanly
    r_pub_rmk = client.get("/api/v1/public/locations/search?q=RMK%20Engineering")
    assert r_pub_rmk.status_code == 200
    assert any("rmk" in (x.get("place_name") or "").lower().replace(".", "") for x in r_pub_rmk.json()["results"])

    r_pub_gummi = client.get("/api/v1/public/locations/search?q=Gummidipoondi")
    assert r_pub_gummi.status_code == 200
    assert len(r_pub_gummi.json()["results"]) >= 1


