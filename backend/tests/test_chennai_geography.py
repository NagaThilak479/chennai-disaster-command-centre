"""Comprehensive Phase 9 validation suite for Chennai Master Geospatial Integration."""

from __future__ import annotations

import json
import math
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.agents.coordination_agent import coordinate_incident_response
from app.config import BACKEND_DIR
from app.database import Base, SessionLocal, get_db
from app.main import app
from app.models import Incident
from app.models_chennai import (
    ChennaiDrain,
    ChennaiFireStation,
    ChennaiFloodZone,
    ChennaiHospital,
    ChennaiLocality,
    ChennaiPark,
    ChennaiPoliceStation,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiWard,
    ChennaiWaterbody,
    ChennaiZone,
)
from app.routers import geography as geography_router
from app.seed import seed_initial_data
from app.services.chennai_gis_service import get_chennai_location_context
from scripts.import_data import _upsert_feature

EXPECTED_TABLES = [
    "chennai_zones",
    "chennai_wards",
    "chennai_localities",
    "chennai_schools",
    "chennai_roads",
    "chennai_hospitals",
    "chennai_fire_stations",
    "chennai_police_stations",
    "chennai_waterbodies",
    "chennai_drains",
    "chennai_flood_zones",
    "chennai_shelters",
    "chennai_parks",
]

DB_PATH = BACKEND_DIR / "disaster_command.db"
METADATA_DIR = BACKEND_DIR / "data" / "metadata"


def _clear_overrides():
    app.dependency_overrides.clear()


def test_chennai_sqlite_tables_and_operational_preservation():
    """Verify all 13 Chennai GIS tables coexist with preserved operational tables and real counts."""
    assert DB_PATH.exists(), "Main SQLite database must exist"
    db = SessionLocal()
    try:
        insp = inspect(db.bind)
        tables = set(insp.get_table_names())
        for tbl in EXPECTED_TABLES:
            assert tbl in tables, f"Missing Chennai GIS table: {tbl}"
        for op_tbl in ("incidents", "schools", "complaints", "rescue_teams", "resources"):
            assert op_tbl in tables, f"Operational table must remain preserved: {op_tbl}"

        assert db.query(ChennaiZone).count() == 16
        assert db.query(ChennaiZone).filter(ChennaiZone.boundary_scope == "GCC").count() == 15
        assert db.query(ChennaiWard).count() == 201
        assert db.query(ChennaiLocality).count() >= 500
        assert db.query(ChennaiSchool).count() >= 150
        assert db.query(ChennaiRoad).count() >= 500
        assert db.query(ChennaiHospital).count() >= 400
        assert db.query(ChennaiFireStation).count() >= 5
        assert db.query(ChennaiPoliceStation).count() >= 50
        assert db.query(ChennaiWaterbody).count() >= 400
        assert db.query(ChennaiDrain).count() >= 200
        assert db.query(ChennaiShelter).count() >= 100
        assert db.query(ChennaiPark).count() >= 400
        # Honest missing official dataset check: never fabricated
        assert db.query(ChennaiFloodZone).count() == 0
    finally:
        db.close()


def test_chennai_no_duplicate_geo_ids_and_idempotent_import(tmp_path):
    """Ensure imported records have unique geo_ids and re-running import_layer inserts zero duplicates."""
    conn = sqlite3.connect(str(DB_PATH))
    try:
        for tbl in EXPECTED_TABLES:
            dup_count = conn.execute(
                f"SELECT COUNT(*) FROM (SELECT geo_id FROM {tbl} GROUP BY geo_id HAVING COUNT(*) > 1)"
            ).fetchone()[0]
            assert dup_count == 0, f"Duplicate geo_id found in {tbl}"
    finally:
        conn.close()

    # Test real idempotent import behavior on an isolated temp SQLite database
    temp_db = tmp_path / "idempotent_gis.db"
    engine = create_engine(f"sqlite:///{temp_db.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        fc = json.loads((BACKEND_DIR / "data" / "processed" / "fire_stations.geojson").read_text(encoding="utf-8"))
        features = fc.get("features") or []
        first_statuses = [_upsert_feature(db, ChennaiFireStation, feat, "fire_stations") for feat in features]
        db.commit()
        second_statuses = [_upsert_feature(db, ChennaiFireStation, feat, "fire_stations") for feat in features]
        db.commit()
        assert len(features) > 0
        assert all(s == "inserted" for s in first_statuses)
        assert all(s == "updated" for s in second_statuses)
        assert db.query(ChennaiFireStation).count() == len(features)
    finally:
        db.close()
        engine.dispose()


def test_validation_report_and_boundary_separation():
    """Confirm validation metadata explicitly reports rejected/questionable records and keeps GCC separate from CMA."""
    val_report_path = METADATA_DIR / "validation_report.json"
    rej_report_path = METADATA_DIR / "rejected_and_questionable_records.json"
    assert val_report_path.exists()
    assert rej_report_path.exists()

    report = json.loads(val_report_path.read_text(encoding="utf-8"))
    assert report["overall_valid"] is True
    by_layer = {item["layer"]: item for item in report["layers"]}
    assert by_layer["schools"]["valid"] is True
    assert by_layer["schools"]["feature_count"] >= 150
    assert by_layer["zones"]["gcc_count"] == 15
    assert by_layer["zones"]["cma_outside_gcc_count"] == 1

    rej = json.loads(rej_report_path.read_text(encoding="utf-8"))
    assert rej["total_flagged"] > 0
    assert any(r["status"] == "QUESTIONABLE_OUTSIDE_DEFAULT_GCC" for r in rej["records"])


def test_geography_api_endpoints_filtering_pagination_and_bbox():
    """Test all Chennai Geography API endpoints with genuine assertions (not bare HTTP 200)."""
    _clear_overrides()
    client = TestClient(app)

    # 1. Zones: GCC default vs CMA scope separation
    r_zones_gcc = client.get("/api/v1/geography/zones?scope=GCC")
    assert r_zones_gcc.status_code == 200
    d_zones_gcc = r_zones_gcc.json()
    assert d_zones_gcc["scope"] == "GCC"
    assert d_zones_gcc["total"] == 15
    assert all(item["boundary_scope"] == "GCC" for item in d_zones_gcc["items"])

    r_zones_cma_ext = client.get("/api/v1/geography/zones?scope=CMA_OUTSIDE_GCC")
    assert r_zones_cma_ext.status_code == 200
    assert r_zones_cma_ext.json()["total"] == 1
    assert r_zones_cma_ext.json()["items"][0]["boundary_scope"] == "CMA_OUTSIDE_GCC"

    r_zones_all = client.get("/api/v1/geography/zones?scope=CMA")
    assert r_zones_all.status_code == 200
    assert r_zones_all.json()["total"] == 16

    # 2. Pagination & Search on schools
    p1 = client.get("/api/v1/geography/schools?limit=10&offset=0").json()
    p2 = client.get("/api/v1/geography/schools?limit=10&offset=10").json()
    assert p1["total"] >= 150
    ids1 = {x["id"] for x in p1["items"]}
    ids2 = {x["id"] for x in p2["items"]}
    assert len(ids1) == 10 and len(ids2) == 10 and ids1.isdisjoint(ids2)

    r_adyar = client.get("/api/v1/geography/schools?zone=ADYAR&limit=50")
    assert r_adyar.status_code == 200
    assert r_adyar.json()["total"] >= 1
    assert all("ADYAR" in (item.get("zone") or "").upper() for item in r_adyar.json()["items"])

    # 3. Check remaining layer endpoints return structured items and provenance
    for slug in (
        "wards",
        "localities",
        "roads",
        "hospitals",
        "fire-stations",
        "police-stations",
        "waterbodies",
        "drainage",
        "shelters",
        "parks",
    ):
        resp = client.get(f"/api/v1/geography/{slug}?limit=5")
        assert resp.status_code == 200, f"Endpoint failed: {slug}"
        body = resp.json()
        assert body["total"] > 0
        assert "OpenStreetMap" in body["attribution"]
        assert body["items"][0]["verification_status"]

    # 4. Bounding box query & malformed bbox error handling
    r_bbox_ok = client.get("/api/v1/geography/schools?bbox=12.98,80.20,13.08,80.28&limit=25")
    assert r_bbox_ok.status_code == 200
    for sc in r_bbox_ok.json()["items"]:
        assert 12.98 <= sc["latitude"] <= 13.08
        assert 80.20 <= sc["longitude"] <= 80.28

    r_bbox_bad = client.get("/api/v1/geography/schools?bbox=13.20,80.20,13.00,80.28")
    assert r_bbox_bad.status_code == 422

    # 5. Flood-zones honesty & separate OSM tag flag
    r_flood = client.get("/api/v1/geography/flood-zones?include_unverified_osm_tags=true")
    assert r_flood.status_code == 200
    flood_body = r_flood.json()
    assert flood_body["total"] == 0
    assert flood_body["official_data_status"] == "MISSING_OFFICIAL_DATASET"
    assert "unverified_osm_flood_tags" in flood_body
    assert "NOT an official flood hazard classification" in flood_body["unverified_osm_flood_tags"]["warning"]

    # 6. CMA outer boundary & Provenance endpoint
    r_cma = client.get("/api/v1/geography/cma-boundary")
    assert r_cma.status_code == 200
    assert r_cma.json()["type"] == "FeatureCollection"
    assert len(r_cma.json()["features"]) >= 1

    r_prov = client.get("/api/v1/geography/provenance")
    assert r_prov.status_code == 200
    prov = r_prov.json()
    assert prov["table_counts"]["chennai_schools"]["gcc"] >= 150
    assert prov["table_counts"]["chennai_flood_zones"]["total"] == 0
    assert len(prov["missing_official_datasets"]) >= 3


def test_school_preparedness_distance_distinction_and_candidate_safety():
    """Verify preparedness distinguishes straight-line vs road travel and never auto-certifies parks as safe."""
    _clear_overrides()
    client = TestClient(app)
    schools = client.get("/api/v1/geography/schools?limit=1").json()["items"]
    school_id = schools[0]["id"]

    resp = client.get(f"/api/v1/geography/schools/{school_id}/preparedness?radius_m=3000&include_road_routing=false")
    assert resp.status_code == 200
    prep = resp.json()

    assert prep["school"]["id"] == school_id
    assert prep["school"]["student_count"] is None
    assert prep["available_historical_flood_info"]["official_flood_dataset_status"] == "MISSING_OFFICIAL_DATASET"

    if prep["nearby_roads"]:
        rd = prep["nearby_roads"][0]
        assert rd["distance_method"] == "HAVERSINE_STRAIGHT_LINE"
        assert rd["straight_line_distance_m"] == rd["distance_m"]

    if prep["nearby_hospitals"]:
        hp = prep["nearby_hospitals"][0]
        assert hp["distance_method"] == "HAVERSINE_STRAIGHT_LINE"
        assert hp["travel_distance_method"] == "OSRM_DISABLED"
        assert hp["road_travel_distance_km"] is None

    for cand in prep["candidate_assembly_locations"]:
        assert cand["is_certified_safe"] is False
        assert cand["requires_field_safety_assessment"] is True
        assert cand["assessment_label"] == "CANDIDATE — REQUIRES SAFETY VERIFICATION"
        assert "flood_exposure" in cand["assessment_criteria_status"]

    r_404 = client.get("/api/v1/geography/schools/999999/preparedness")
    assert r_404.status_code == 404


def test_chennai_gis_context_and_ai_agent_integration(tmp_path):
    """Verify Phase 8 GIS integration across all 5 AI agents without polluting production DB or inflating water risk."""
    real_db = SessionLocal()
    try:
        # Inside Chennai (Adyar School coordinates)
        ctx_in = get_chennai_location_context(real_db, latitude=13.0067, longitude=80.2565)
        assert ctx_in["in_chennai"] is True
        assert ctx_in["operational_boundary"] == "GCC"
        assert len(ctx_in["nearby_hospitals"]) >= 1
        assert all(c["is_certified_safe"] is False for c in ctx_in["candidate_assembly_locations"])

        # Outside Chennai (Bengaluru coordinates must cleanly skip Chennai GIS)
        ctx_out = get_chennai_location_context(real_db, latitude=12.9716, longitude=77.5946)
        assert ctx_out["in_chennai"] is False
        assert ctx_out["operational_boundary"] == "OUTSIDE_CHENNAI_CMA"
    finally:
        real_db.close()

    # Build isolated temp DB seeded with Chennai school/facility fixture + operational seed data
    temp_db = tmp_path / "agent_chennai.db"
    engine = create_engine(f"sqlite:///{temp_db.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        seed_initial_data(db)
        db.add(
            ChennaiWard(
                geo_id="test:ward/176",
                name="Ward 176",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0067,
                longitude=80.2565,
                boundary_scope="GCC",
                category="ward",
                geometry_type="Point",
                source="DataMeet",
                license="ODbL",
                collection_date="2026-12-10",
                verification_status="OFFICIAL_CIVIC_BOUNDARY",
                data_classification="REAL_DATA",
            )
        )
        db.add(
            ChennaiSchool(
                geo_id="test:school/1",
                name="Adyar Test High School",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0068,
                longitude=80.2566,
                boundary_scope="GCC",
                category="school",
                geometry_type="Point",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-10",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
            )
        )
        db.add(
            ChennaiWaterbody(
                geo_id="test:wb/1",
                name="Adyar Creek",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0075,
                longitude=80.2570,
                boundary_scope="GCC",
                category="waterbody",
                geometry_type="Point",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-10",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
            )
        )
        db.add(
            ChennaiHospital(
                geo_id="test:hosp/1",
                name="Adyar Govt Health Centre",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0080,
                longitude=80.2540,
                boundary_scope="GCC",
                category="hospital",
                geometry_type="Point",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-10",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
            )
        )
        db.add(
            ChennaiPark(
                geo_id="test:park/1",
                name="Adyar Open Ground",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0060,
                longitude=80.2560,
                boundary_scope="GCC",
                category="park",
                geometry_type="Point",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-10",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
            )
        )
        db.commit()

        inc = Incident(
            title="Adyar School Waterlogging Alert",
            disaster_type="Flood",
            location="Adyar Test High School, Chennai",
            latitude=13.0068,
            longitude=80.2566,
            description="Water accumulation near school gate.",
            people_affected=12,
            severity="HIGH",
            status="REPORTED",
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)

        report = coordinate_incident_response(db=db, incident=inc, use_osrm=False, include_external_context=False)
        by_step = {a["step"]: a for a in report["agents"]}
        assert sorted(by_step) == [1, 2, 3, 4, 5, 6]

        # Agent 1 — Disaster Intel resolves the Chennai GIS zone of the incident.
        assert by_step[1]["data"]["location"]["zone"] == "Zone XIII - ADYAR"
        # Agent 2 — transparent factor breakdown that sums to the score.
        risk = by_step[2]["data"]
        assert abs(sum(f["points"] for f in risk["factors"]) - risk["risk_score"]) <= 1
        # Agent 3 — at least one unit planned for a HIGH flood.
        assert by_step[3]["data"]["assigned_units"]
        # Agent 4/5/6 — a route, an ETA and a clearance estimate exist.
        assert by_step[4]["data"]["unit_routes"]
        assert by_step[5]["data"]["first_on_scene"]["eta_minutes"] >= 1
        assert by_step[6]["data"]["total_minutes"] > by_step[5]["data"]["first_on_scene"]["eta_minutes"]
    finally:
        db.close()
        engine.dispose()


def test_bbox_nearby_haversine_and_scope_metadata_validation():
    """Verify bbox bounds validation, paired near_lat/near_lng, haversine accuracy, filters, and scope metadata."""
    _clear_overrides()
    client = TestClient(app)

    # 1. Invalid bbox inputs -> HTTP 422
    for bad_bbox in (
        "nan,80.1,13.1,80.3",
        "-95.0,80.1,13.1,80.3",
        "12.9,-200.0,13.1,80.3",
        "13.20,80.20,13.00,80.28",
        "12.9,80.1,13.1",
        "abc,80.1,13.1,80.3",
    ):
        resp = client.get(f"/api/v1/geography/schools?bbox={bad_bbox}")
        assert resp.status_code == 422, f"Expected 422 for bbox={bad_bbox}"

    # 2. Single nearby coordinate -> HTTP 422
    assert client.get("/api/v1/geography/schools?near_lat=13.0067").status_code == 422
    assert client.get("/api/v1/geography/schools?near_lng=80.2565").status_code == 422

    # 3. Valid nearby search sorts monotonically by straight-line Haversine distance
    near_resp = client.get("/api/v1/geography/hospitals?near_lat=13.0067&near_lng=80.2565&radius_m=3000&limit=10")
    assert near_resp.status_code == 200
    near_items = near_resp.json()["items"]
    assert len(near_items) >= 2
    dists = [it["straight_line_distance_m"] for it in near_items]
    assert dists == sorted(dists)
    assert all(it["distance_method"] == "HAVERSINE_STRAIGHT_LINE" for it in near_items)

    # 4. Known WGS84 Haversine distance & antipodal edge case without math domain error
    d_adyar_central = geography_router._haversine_m(13.0067, 80.2565, 13.0827, 80.2707)
    assert 8400.0 <= d_adyar_central <= 8800.0
    d_antipodal = geography_router._haversine_m(0.0, 0.0, 0.0, 180.0)
    assert math.isfinite(d_antipodal) and d_antipodal > 20000000.0

    # 5. Ward, category, and scope metadata distinction
    ward_resp = client.get("/api/v1/geography/schools?ward=176&limit=20")
    assert ward_resp.status_code == 200
    assert all("176" in (x.get("ward") or "") for x in ward_resp.json()["items"])

    # Pagination boundaries & invalid nearby coordinates -> HTTP 422
    assert client.get("/api/v1/geography/schools?limit=0").status_code == 422
    assert client.get("/api/v1/geography/schools?offset=-1").status_code == 422
    assert client.get("/api/v1/geography/schools?near_lat=95.0&near_lng=80.2").status_code == 422

    cat_resp = client.get("/api/v1/geography/parks?category=park&limit=10")
    assert cat_resp.status_code == 200
    assert cat_resp.json()["total"] > 0

    for scope_val, expected_label in (
        ("GCC", "Greater Chennai Corporation (GCC)"),
        ("CMA", "Chennai Metropolitan Area (CMA) (including GCC)"),
        ("CMA_OUTSIDE_GCC", "Chennai Metropolitan Area Outer Ring (Excluding GCC)"),
        ("ALL", "All Imported Spatial Scopes (GCC + CMA)"),
    ):
        s_resp = client.get(f"/api/v1/geography/zones?scope={scope_val}")
        assert s_resp.status_code == 200
        assert s_resp.json()["operational_boundary"] == expected_label
        assert s_resp.json()["scope"] == scope_val
    assert client.get("/api/v1/geography/zones?scope=INVALID").status_code == 422


def test_isolated_db_edge_cases_malformed_geom_null_coords_osrm_failure_and_geojson(tmp_path, monkeypatch):
    """Test malformed geometry, NULL coords, OSRM failures, corrupt GeoJSON, and dynamic provenance in isolation."""
    # Isolated SQLite DB (never touches production disaster_command.db)
    iso_db = tmp_path / "isolated_geo.db"
    engine = create_engine(f"sqlite:///{iso_db.as_posix()}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    raw_dir = tmp_path / "data" / "raw"
    proc_dir = tmp_path / "data" / "processed"
    meta_dir = tmp_path / "data" / "metadata"
    raw_dir.mkdir(parents=True)
    proc_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)

    monkeypatch.setattr(geography_router, "DATA_RAW_DIR", raw_dir)
    monkeypatch.setattr(geography_router, "DATA_PROCESSED_DIR", proc_dir)
    monkeypatch.setattr(geography_router, "DATA_METADATA_DIR", meta_dir)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = TestingSession()
    try:
        db.add(
            ChennaiSchool(
                geo_id="iso:school/1",
                name="Isolated Test School",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0068,
                longitude=80.2566,
                boundary_scope="GCC",
                category="school",
                geometry_type="Polygon",
                geometry_json="{malformed-json",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-11",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
                management_type="Government",
            )
        )
        db.add(
            ChennaiHospital(
                geo_id="iso:hosp/1",
                name="Isolated Clinic",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0085,
                longitude=80.2580,
                boundary_scope="GCC",
                category="clinic",
                geometry_type="Point",
                geometry_json='{"type":"Point","coordinates":[80.2580,13.0085]}',
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-11",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
            )
        )
        db.add(
            ChennaiShelter(
                geo_id="iso:sh/1",
                name="Isolated Community Hall",
                zone="Zone XIII - ADYAR",
                ward="Ward 176",
                latitude=13.0072,
                longitude=80.2569,
                boundary_scope="GCC",
                category="community_centre",
                geometry_type="Point",
                source="OpenStreetMap",
                license="ODbL",
                collection_date="2026-12-11",
                verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                data_classification="REAL_DATA",
                capacity=None,
            )
        )
        db.commit()

        client = TestClient(app)

        # 1. Malformed geometry JSON serializes safely without crashing
        sch_res = client.get("/api/v1/geography/schools").json()
        assert sch_res["total"] == 1
        assert sch_res["items"][0]["geometry"] is None
        assert sch_res["items"][0]["geometry_valid"] is False
        assert sch_res["items"][0]["management_type"] == "Government"

        # 2. Missing CMA boundary & malformed CMA GeoJSON return explicit status (never HTTP 500)
        assert client.get("/api/v1/geography/cma-boundary").json()["dataset_status"] == "MISSING_FILE"
        (proc_dir / "cma.geojson").write_text("{corrupt json", encoding="utf-8")
        assert client.get("/api/v1/geography/cma-boundary").json()["dataset_status"] == "INVALID_GEOJSON"
        (proc_dir / "cma.geojson").write_text('{"type":"Point","coordinates":[80.2,13.0]}', encoding="utf-8")
        assert client.get("/api/v1/geography/cma-boundary").json()["dataset_status"] == "INVALID_GEOJSON"

        # 3. Missing / corrupt OSM flood tags handled cleanly without HTTP 500
        flood_missing = client.get("/api/v1/geography/flood-zones?include_unverified_osm_tags=true").json()
        assert flood_missing["official_data_status"] == "MISSING_OFFICIAL_DATASET"
        assert flood_missing["unverified_osm_flood_tags"]["dataset_status"] == "MISSING_FILE"

        # 4. OSRM failure does NOT crash preparedness endpoint
        def _failing_osrm(*args, **kwargs):
            raise RuntimeError("Simulated OSRM network timeout")

        monkeypatch.setattr("app.agents.navigation_agent._query_osrm_route", _failing_osrm)
        prep_res = client.get("/api/v1/geography/schools/1/preparedness?include_road_routing=true")
        assert prep_res.status_code == 200
        prep_body = prep_res.json()
        assert prep_body["nearby_hospitals"][0]["travel_distance_method"] == "OSRM_UNAVAILABLE"
        assert prep_body["nearby_hospitals"][0]["road_travel_distance_km"] is None
        assert prep_body["candidate_assembly_locations"][0]["assessment_label"] == "CANDIDATE — REQUIRES SAFETY VERIFICATION"

        # 5. Missing school coordinates handling via endpoint HTTP 422 + _serialize_feature check
        bad_row = SimpleNamespace(
            id=99, geo_id="bad:1", name="NoCoords", address=None,
            latitude=None, longitude=None, zone=None, ward=None,
            boundary_scope="GCC", category="school", geometry_type="Point",
            geometry_json=None, source="Test", license="ODbL",
            collection_date=None, data_classification="REAL_DATA",
            verification_status="UNVERIFIED", student_count=None,
        )
        ser_bad = geography_router._serialize_feature(bad_row)
        assert ser_bad["latitude"] is None and ser_bad["longitude"] is None
        assert ser_bad["student_count"] is None

        # Verify /preparedness returns explicit HTTP 422 when persisted school row lacks valid coordinates
        # (using isolated temp table without NOT NULL constraint to simulate corrupt imported record)
        db.close()
        engine.dispose()
        null_coord_db = tmp_path / "null_coord.db"
        nc_engine = create_engine(f"sqlite:///{null_coord_db.as_posix()}", connect_args={"check_same_thread": False})
        with nc_engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE chennai_schools (id INTEGER PRIMARY KEY, geo_id TEXT UNIQUE, name TEXT, address TEXT, "
                "latitude REAL, longitude REAL, zone TEXT, ward TEXT, boundary_scope TEXT, category TEXT, "
                "geometry_type TEXT, geometry_json TEXT, source TEXT, license TEXT, collection_date TEXT, "
                "data_classification TEXT, verification_status TEXT, imported_at TEXT, student_count INTEGER, management_type TEXT)"
            ))
            conn.execute(text(
                "INSERT INTO chennai_schools (id, geo_id, name, boundary_scope, geometry_type, source, license, data_classification, verification_status) "
                "VALUES (55, 'bad:school/55', 'Null Coord School', 'GCC', 'Point', 'Test', 'ODbL', 'REAL_DATA', 'UNVERIFIED')"
            ))
        NcSession = sessionmaker(autocommit=False, autoflush=False, bind=nc_engine)

        def _nc_get_db():
            s = NcSession()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _nc_get_db
        assert client.get("/api/v1/geography/schools/55/preparedness").status_code == 422
        nc_engine.dispose()

        # Restore isolated DB for remaining provenance & duplicate checks
        engine = create_engine(f"sqlite:///{iso_db.as_posix()}", connect_args={"check_same_thread": False})
        TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = TestingSession()
        app.dependency_overrides[get_db] = override_get_db

        # Verify UNIQUE geo_id constraint prevents duplicate inserts
        dup_school = ChennaiSchool(
            geo_id="iso:school/1",
            name="Duplicate School",
            latitude=13.0068,
            longitude=80.2566,
            boundary_scope="GCC",
            geometry_type="Point",
            source="OpenStreetMap",
            license="ODbL",
            data_classification="REAL_DATA",
            verification_status="COMMUNITY_MAPPED_UNVERIFIED",
        )
        db.add(dup_school)
        dup_raised = False
        try:
            db.commit()
        except IntegrityError:
            dup_raised = True
            db.rollback()
        assert dup_raised is True

        # 6. Dynamic provenance lifecycle statuses without hardcoded static report
        (proc_dir / "roads.geojson").write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [80.25, 13.0]}, "properties": {}}],
            }),
            encoding="utf-8",
        )
        prov = client.get("/api/v1/geography/provenance").json()
        assert prov["manifest_status"] == "MISSING_FILE"
        assert prov["dataset_lifecycle"]["schools"]["lifecycle_status"] == "AVAILABLE_UNVERIFIED"
        assert prov["dataset_lifecycle"]["roads"]["lifecycle_status"] == "PROCESSED_NOT_IMPORTED"
        assert prov["dataset_lifecycle"]["flood_zones"]["lifecycle_status"] == "OFFICIAL_DATASET_UNAVAILABLE"
        assert any("chennai_flood_zones" in m for m in prov["missing_official_datasets"])
    finally:
        db.close()
        engine.dispose()
        _clear_overrides()
