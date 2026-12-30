from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.database import Base, get_db
from app.seed import seed_initial_data


def _create_isolated_client(tmp_path: Path):
    db_file = tmp_path / "test_school_cors.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SessionMaker = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionMaker() as db:
        seed_initial_data(db)

    def _override_db():
        db = SessionMaker()
        try:
            yield db
        finally:
            db.close()

    main_module.app.dependency_overrides[get_db] = _override_db
    return TestClient(main_module.app)


def test_school_seed_buildings_assembly_and_accountability(tmp_path):
    client = _create_isolated_client(tmp_path)
    try:
        schools = client.get("/api/v1/schools").json()
        assert len(schools) >= 1
        school = schools[0]
        assert len(school["buildings"]) == 4
        assert len(school["assembly_points"]) == 3
        assert len(school["classrooms"]) == 6
        # Must never invent pre-completed student evacuation statistics
        assert all(r["accounted_students"] == 0 and r["status"] == "UNVERIFIED" for r in school["classrooms"])

        room = school["classrooms"][0]
        patch_res = client.patch(
            f"/api/v1/schools/{school['id']}/classrooms/{room['id']}",
            json={
                "accounted_students": room["expected_students"],
                "status": "SAFE_AT_ASSEMBLY",
                "verified_by": "Teacher M. Krishnan",
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["accounted_students"] == room["expected_students"]
        assert patch_res.json()["missing_students"] == 0

        reset_res = client.post(f"/api/v1/schools/{school['id']}/classrooms/reset")
        assert reset_res.status_code == 200
        assert all(r["status"] == "UNVERIFIED" and r["accounted_students"] == 0 for r in reset_res.json())
    finally:
        main_module.app.dependency_overrides.clear()


def test_evacuation_route_planner_marks_hazard_detours_and_blocked_paths(tmp_path):
    client = _create_isolated_client(tmp_path)
    try:
        school = client.get("/api/v1/schools").json()[0]
        # Put an active hazard halfway between the first block and its nearest assembly point.
        b = school["buildings"][0]
        ap = min(school["assembly_points"],
                 key=lambda p: (p["latitude"] - b["latitude"]) ** 2 + (p["longitude"] - b["longitude"]) ** 2)
        token = client.post("/api/v1/auth/login",
                            json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"}).json()["access_token"]
        created = client.post(
            "/incidents", params={"run_agents_now": "false"}, headers={"Authorization": f"Bearer {token}"},
            json={"title": "Fire near Block A", "disaster_type": "Fire", "location": "Demo school campus",
                  "latitude": (b["latitude"] + ap["latitude"]) / 2, "longitude": (b["longitude"] + ap["longitude"]) / 2,
                  "people_affected": 20},
        )
        assert created.status_code == 200, created.text
        plan_res = client.post(
            f"/api/v1/schools/{school['id']}/evacuation-routes/plan",
            json={"hazard_buffer_m": 80.0},
        )
        assert plan_res.status_code == 200
        routes = plan_res.json()
        assert len(routes) >= len(school["buildings"])
        statuses = {r["status"] for r in routes}
        assert "SAFE" in statuses or "CAUTION" in statuses
        assert "BLOCKED" in statuses
    finally:
        main_module.app.dependency_overrides.clear()


def test_positioning_honesty_guardrails(tmp_path):
    client = _create_isolated_client(tmp_path)
    try:
        status_res = client.get("/api/v1/positioning/status")
        assert status_res.status_code == 200
        data = status_res.json()
        assert data["actual_cors_connected"] is False
        assert data["latest_reading"]["source"] == "STATIC_CAMPUS_SURVEY"

        # Reject spoofed RTK_FIXED without real non-simulated NTRIP_RTCM
        spoof_res = client.post(
            "/api/v1/positioning/ingest",
            json={
                "source": "SIMULATED_CORS",
                "fix_quality": "RTK_FIXED",
                "latitude": 12.9716,
                "longitude": 77.5946,
                "accuracy_m": 0.02,
                "is_simulated": True,
            },
        )
        assert spoof_res.status_code == 422

        # Accept valid Browser GPS Fallback
        gps_res = client.post(
            "/api/v1/positioning/ingest",
            json={
                "source": "BROWSER_GPS_FALLBACK",
                "fix_quality": "AUTONOMOUS_GPS",
                "latitude": 12.9717,
                "longitude": 77.5945,
                "accuracy_m": 12.5,
                "is_simulated": False,
            },
        )
        assert gps_res.status_code == 200
        assert gps_res.json()["is_validated"] is False

        # Accept explicit simulated CORS reading
        sim_res = client.post("/api/v1/positioning/simulate-cors")
        assert sim_res.status_code == 200
        assert sim_res.json()["is_simulated"] is True
        assert sim_res.json()["fix_quality"] == "SIMULATED"
    finally:
        main_module.app.dependency_overrides.clear()
