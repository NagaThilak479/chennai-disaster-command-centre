"""End-to-end tests for the Interactive Disaster Detection & Officer Alert Simulation Engine."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.database import Base, get_db
from app.models import Complaint, Incident
from app.models_chennai import (
    ChennaiFireStation,
    ChennaiHospital,
    ChennaiLocality,
    ChennaiSchool,
    ChennaiShelter,
)
from app.seed import seed_initial_data
from app.services.disaster_simulation_engine import disaster_simulation_manager


def _make_isolated_client(tmp_path: Path):
    db_file = tmp_path / "test_sim_lab.db"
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
        # Seed Chennai GIS assets right around Urban Flood (13.0185, 80.2412) & Fire Emergency (13.0098, 80.2122)
        db.add_all(
            [
                ChennaiSchool(
                    geo_id="node/sim_sch1",
                    name="Kotturpuram Govt High School",
                    address="River View Rd, Kotturpuram",
                    latitude=13.0189,
                    longitude=80.2416,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    category="school",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiHospital(
                    geo_id="node/sim_hosp1",
                    name="Adyar Cancer Institute Campus Hospital",
                    address="Sardar Patel Rd, Adyar",
                    latitude=13.0145,
                    longitude=80.2385,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    category="hospital",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiFireStation(
                    geo_id="node/sim_fire1",
                    name="Guindy Fire & Rescue Station",
                    address="GST Rd, Guindy",
                    latitude=13.0102,
                    longitude=80.2130,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    category="fire_station",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiShelter(
                    geo_id="node/sim_sh1",
                    name="Adyar Community Relief Shelter",
                    address="Kotturpuram",
                    latitude=13.0205,
                    longitude=80.2440,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    category="shelter",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiLocality(
                    geo_id="node/sim_loc1",
                    name="Kotturpuram",
                    address="Chennai",
                    latitude=13.0180,
                    longitude=80.2420,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    category="suburb",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
            ]
        )
        db.commit()

    def _override_db():
        db = SessionMaker()
        try:
            yield db
        finally:
            db.close()

    main_module.app.dependency_overrides[get_db] = _override_db
    return TestClient(main_module.app), SessionMaker


def _officer_headers(client: TestClient) -> dict:
    res = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_simulation_lab_requires_officer_auth(tmp_path):
    client, _ = _make_isolated_client(tmp_path)
    try:
        assert client.get("/api/v1/simulation/state").status_code == 401
        assert client.post("/api/v1/simulation/start", json={"scenario_key": "urban_flood"}).status_code == 401
        assert client.post("/api/v1/simulation/reset").status_code == 401
    finally:
        main_module.app.dependency_overrides.clear()


def test_urban_flood_full_lifecycle_isolation_and_reset(tmp_path):
    client, SessionMaker = _make_isolated_client(tmp_path)
    try:
        headers = _officer_headers(client)
        # Ensure clean slate before starting
        client.post("/api/v1/simulation/reset", headers=headers)

        # 1. Create a REAL citizen complaint & REAL operational incident to prove simulation never mutates/deletes real records
        real_cmp = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Structural",
                "description": "Real citizen report on Anna Salai.",
                "urgency": "HIGH",
                "location_label": "Gemini Circle",
                "latitude": 13.0524,
                "longitude": 80.2511,
                "location_source": "SEARCH",
            },
        )
        assert real_cmp.status_code == 200
        real_ref = real_cmp.json()["complaint_ref"]

        real_inc = client.post(
            "/incidents",
            headers=headers,
            json={
                "title": "Real Power Line Hazard",
                "disaster_type": "Other",
                "location": "Mylapore Tank Rd",
                "people_affected": 10,
                "latitude": 13.0335,
                "longitude": 80.2695,
                "record_origin": "operational",
            },
        )
        assert real_inc.status_code == 200
        real_inc_id = real_inc.json()["id"]

        # 2. Start Urban Flood scenario (step 0 -> monitoring baseline)
        start_res = client.post(
            "/api/v1/simulation/start",
            headers=headers,
            json={"scenario_key": "urban_flood", "speed": 2.0, "radius_m": 2000.0},
        )
        assert start_res.status_code == 200
        st = start_res.json()
        assert st["status"] == "RUNNING"
        assert st["is_simulated"] is True
        assert st["simulation_id"].startswith("SIM-")
        assert st["detection"]["detected"] is False
        assert st["satellite_observation"]["is_simulated"] is True
        assert "SIMULATED DATA" in st["satellite_observation"]["data_label"]

        # Pause & resume check
        assert client.post("/api/v1/simulation/pause", headers=headers).json()["status"] == "PAUSED"
        assert client.post("/api/v1/simulation/resume?speed=2", headers=headers).json()["status"] == "RUNNING"

        # 3. Advance steps until flood threshold crosses & simulated incident is generated
        detected_state = None
        for _ in range(5):
            step_res = client.post("/api/v1/simulation/step", headers=headers)
            assert step_res.status_code == 200
            st = step_res.json()
            if st["alert_emitted"]:
                detected_state = st

        assert detected_state is not None
        assert detected_state["detection"]["detected"] is True
        assert detected_state["detection"]["detection_status"] == "DISASTER_DETECTED"
        assert detected_state["metrics"]["total_detections"] >= 1
        sim_inc_id = detected_state["created_incident_id"]
        assert sim_inc_id is not None

        # Verify simulated incident provenance, polygon, and real GIS exposure
        all_incidents = client.get("/incidents", headers=headers).json()
        sim_incidents = [i for i in all_incidents if i["id"] == sim_inc_id]
        assert len(sim_incidents) == 1
        sim_inc = sim_incidents[0]
        assert sim_inc["is_simulated"] is True
        assert sim_inc["record_origin"] == "simulated_detection"
        assert sim_inc["simulation_id"] == detected_state["simulation_id"]
        assert sim_inc["scenario_type"] == "urban_flood"
        assert sim_inc["detection_source"] == "RULE_BASED_SIMULATION_ENGINE"
        assert sim_inc["affected_polygon_json"] is not None

        assert detected_state["impact"]["counts"]["schools"] >= 1
        assert detected_state["impact"]["counts"]["hospitals"] >= 1
        assert detected_state["impact"]["intersecting_counts"]["schools"] >= 1

        # Verify duplicate-alert prevention: stepping further must NOT create a second incident for same simulation_id
        for _ in range(2):
            client.post("/api/v1/simulation/step", headers=headers)
        all_after_extra_steps = client.get("/incidents", headers=headers).json()
        assert len([i for i in all_after_extra_steps if i.get("simulation_id") == detected_state["simulation_id"]]) == 1

        # 4. Officer workflow: Acknowledge -> Verify -> Assign -> Dispatch Team -> Live Vehicle Movement -> Citizen Sync -> Resolved -> Stop
        ack = client.post(f"/api/v1/simulation/incidents/{sim_inc_id}/acknowledge", headers=headers)
        assert ack.status_code == 200

        ver = client.post(f"/api/v1/simulation/incidents/{sim_inc_id}/verify", headers=headers)
        assert ver.status_code == 200
        ver_inc = client.get(f"/incidents/{sim_inc_id}", headers=headers).json()
        import json as _json
        ver_ev = _json.loads(ver_inc["detection_evidence_json"])
        assert ver_ev["verified_by_badge"] == "GCC-EOC-101"
        assert ver_ev.get("verified_at") is not None

        assign_res = client.post(f"/api/v1/simulation/incidents/{sim_inc_id}/assign", headers=headers, json={})
        assert assign_res.status_code == 200
        assert assign_res.json()["simulated_vehicle"]["tracking_status"] == "ASSIGNED"

        disp = client.post(f"/api/v1/simulation/incidents/{sim_inc_id}/dispatch", headers=headers, json={})
        assert disp.status_code == 200
        disp_st = disp.json()
        assert disp_st["metrics"]["response_teams_assigned"] >= 1
        veh0 = disp_st["simulated_vehicle"]
        assert veh0 is not None
        assert veh0["is_simulated"] is True
        assert veh0["gps_source"] == "SIMULATED_DEMO"
        assert len(veh0["route_coordinates"]) >= 2
        start_lat, start_lng = veh0["current_latitude"], veh0["current_longitude"]
        start_rem_km = veh0["remaining_distance_km"]
        start_prog = veh0["progress"]

        # 4b. Step simulated vehicle along the route and verify coordinates move, progress increases, and distance/ETA drop
        moved_coords = [(start_lat, start_lng)]
        latest_veh = veh0
        for _ in range(4):
            vstep = client.post("/api/v1/simulation/vehicle/step", headers=headers)
            assert vstep.status_code == 200
            latest_veh = vstep.json()["simulated_vehicle"]
            moved_coords.append((latest_veh["current_latitude"], latest_veh["current_longitude"]))

        assert len(set(moved_coords)) >= 2
        assert latest_veh["progress"] > start_prog
        assert latest_veh["remaining_distance_km"] <= start_rem_km
        assert isinstance(latest_veh["heading_deg"], (int, float))

        # 4c. Public citizen preview endpoint returns matching synced coordinates (isolated from real complaints)
        pub = client.get("/api/v1/simulation/public-track")
        assert pub.status_code == 200
        pub_json = pub.json()
        assert pub_json["active"] is True
        assert pub_json["is_simulated"] is True
        assert pub_json["response"]["current_latitude"] == latest_veh["current_latitude"]
        assert pub_json["response"]["current_longitude"] == latest_veh["current_longitude"]
        assert pub_json["response"]["gps_source"] == "SIMULATED_DEMO"
        assert len(pub_json["response"]["route_coordinates"]) >= 2

        # Verify Stop stops a running scenario before resolution
        stopped = client.post("/api/v1/simulation/stop", headers=headers)
        assert stopped.status_code == 200
        assert stopped.json()["status"] == "STOPPED"

        resolved = client.post(
            f"/api/v1/simulation/incidents/{sim_inc_id}/status",
            headers=headers,
            json={"status": "RESOLVED"},
        )
        assert resolved.status_code == 200
        rj = resolved.json()
        assert rj["status"] == "RESOLVED"
        assert rj["resolved"] is True
        assert rj["affected_polygon"] is None
        assert rj["satellite_observation"] is None
        assert rj["simulated_vehicle"]["tracking_status"] == "RESOLVED"
        assert rj["metrics"]["active_simulated_disasters"] == 0

        # Verify clock-derived timeline contains all lifecycle entries
        labels = [e["label"] for e in rj["timeline"]]
        assert "Scenario started" in labels
        assert "Officer alert generated" in labels
        assert "Officer acknowledged incident" in labels
        assert "Detection verified by officer" in labels
        assert "Response team assigned" in labels
        assert "Response team dispatched (live movement started)" in labels
        assert "Incident resolved & overlays cleared" in labels

        # 5. Reset Simulation -> clears ONLY simulated_detection incidents, keeping REAL complaint & operational incident intact
        reset_res = client.post("/api/v1/simulation/reset", headers=headers)
        assert reset_res.status_code == 200
        assert reset_res.json()["status"] == "IDLE"
        assert reset_res.json()["deleted_simulated_incidents"] >= 1

        with SessionMaker() as db:
            assert db.query(Incident).filter(Incident.is_simulated.is_(True)).count() == 0
            assert db.query(Incident).filter(Incident.id == real_inc_id).first() is not None
            assert db.query(Complaint).filter(Complaint.complaint_ref == real_ref).first() is not None
    finally:
        with SessionMaker() as db:
            disaster_simulation_manager.reset(db)
        main_module.app.dependency_overrides.clear()


def test_two_incidents_resolve_first_stops_animations_keeps_second_active_and_is_idempotent(tmp_path):
    client, SessionMaker = _make_isolated_client(tmp_path)
    try:
        headers = _officer_headers(client)
        client.post("/api/v1/simulation/reset", headers=headers)

        # Create an independent active operational incident (#2)
        second_inc_res = client.post(
            "/incidents",
            headers=headers,
            json={
                "title": "Active Flood Substation Hazard",
                "disaster_type": "Flood",
                "location": "Saidapet Causeway",
                "people_affected": 45,
                "latitude": 13.0213,
                "longitude": 80.2231,
                "record_origin": "operational",
            },
        )
        assert second_inc_res.status_code == 200
        second_inc_id = second_inc_res.json()["id"]

        # Start and detect simulated flood incident (#1) with dispatched vehicle & active polygon
        client.post(
            "/api/v1/simulation/start",
            headers=headers,
            json={"scenario_key": "urban_flood", "speed": 4.0},
        )
        st = None
        for _ in range(5):
            st = client.post("/api/v1/simulation/step", headers=headers).json()
            if st["alert_emitted"]:
                break
        assert st and st["alert_emitted"] is True
        first_inc_id = st["created_incident_id"]
        client.post(f"/api/v1/simulation/incidents/{first_inc_id}/dispatch", headers=headers, json={})

        # Resolve first incident via Officer Portal /incidents/{id}/resolve
        res1 = client.post(f"/incidents/{first_inc_id}/resolve", headers=headers)
        assert res1.status_code == 200
        assert res1.json()["status"] == "RESOLVED"
        assert res1.json()["resolved_at"] is not None

        # Idempotent double-Resolve click must succeed 200 without duplicating cleanup events
        events_count_after_first = len(res1.json()["events"])
        res2 = client.post(f"/incidents/{first_inc_id}/resolve", headers=headers)
        assert res2.status_code == 200
        assert len(res2.json()["events"]) == events_count_after_first

        # Verify simulation clock/overlays/vehicle/alerts are stopped and cleared, while timeline history persists
        sim_after = client.get("/api/v1/simulation/state", headers=headers).json()
        assert sim_after["status"] == "RESOLVED"
        assert sim_after["resolved"] is True
        assert sim_after["affected_polygon"] is None
        assert sim_after["satellite_observation"] is None
        assert sim_after["simulated_vehicle"]["tracking_status"] == "RESOLVED"
        assert sim_after["simulated_vehicle"]["speed_kmh"] == 0.0
        assert sim_after["metrics"]["active_simulated_disasters"] == 0
        assert len(sim_after["timeline"]) >= 3

        # Stale step attempt after resolution must NOT re-enable polygon or change status back
        after_stale_step = client.post("/api/v1/simulation/step", headers=headers).json()
        assert after_stale_step["status"] == "RESOLVED"
        assert after_stale_step["affected_polygon"] is None

        # Public citizen tracking view reflects RESOLVED cleanly
        pub_after = client.get("/api/v1/simulation/public-track").json()
        assert pub_after["status"] == "RESOLVED"
        assert pub_after["response"]["response_status"] == "RESOLVED"

        # Page refresh simulation: GET /incidents preserves resolved history of #1 AND keeps #2 active
        inc_list = client.get("/incidents", headers=headers).json()
        inc1 = next(i for i in inc_list if i["id"] == first_inc_id)
        inc2 = next(i for i in inc_list if i["id"] == second_inc_id)
        assert inc1["status"] == "RESOLVED"
        assert inc1["resolved_at"] is not None
        assert len(inc1["events"]) >= 1
        assert inc2["status"] != "RESOLVED"
    finally:
        with SessionMaker() as db:
            disaster_simulation_manager.reset(db)
        main_module.app.dependency_overrides.clear()


def test_all_other_scenarios_trigger_detections(tmp_path):
    client, SessionMaker = _make_isolated_client(tmp_path)
    try:
        headers = _officer_headers(client)
        for scenario_key in ("flash_flood", "fire_emergency", "cyclone_impact", "multi_hazard"):
            client.post("/api/v1/simulation/reset", headers=headers)
            res = client.post(
                "/api/v1/simulation/start",
                headers=headers,
                json={"scenario_key": scenario_key, "speed": 5.0},
            )
            assert res.status_code == 200
            st = res.json()
            for _ in range(5):
                if st["alert_emitted"]:
                    break
                st = client.post("/api/v1/simulation/step", headers=headers).json()
            assert st["alert_emitted"] is True, f"{scenario_key} failed to emit officer alert"
            assert st["created_incident_id"] is not None
            assert st["detection"]["detection_status"] == "DISASTER_DETECTED"

        # Verify Chennai location preset selection & replay endpoint
        client.post("/api/v1/simulation/reset", headers=headers)
        loc_start = client.post(
            "/api/v1/simulation/start",
            headers=headers,
            json={"scenario_key": "urban_flood", "location_key": "ennore_creek", "speed": 4.0},
        )
        assert loc_start.status_code == 200
        loc_json = loc_start.json()
        assert loc_json["scenario"]["location_key"] == "ennore_creek"
        assert abs(loc_json["scenario"]["latitude"] - 13.2145) < 1e-4
        assert loc_json["telemetry"]["affected_area_km2"] > 0
        assert len(loc_json["location_presets"]) >= 5

        replay_res = client.post("/api/v1/simulation/replay?speed=2", headers=headers)
        assert replay_res.status_code == 200
        rp = replay_res.json()
        assert rp["status"] == "RUNNING"
        assert rp["step_index"] == 0
        assert rp["scenario"]["location_key"] == "ennore_creek"
        assert rp["simulation_id"] != loc_json["simulation_id"]
    finally:
        with SessionMaker() as db:
            disaster_simulation_manager.reset(db)
        main_module.app.dependency_overrides.clear()


def test_two_incidents_resolve_first_stops_animations_keeps_second_active_and_is_idempotent(tmp_path):
    client, SessionMaker = _make_isolated_client(tmp_path)
    try:
        headers = _officer_headers(client)
        client.post("/api/v1/simulation/reset", headers=headers)

        # Create an independent active operational incident (#2)
        second_inc_res = client.post(
            "/incidents",
            headers=headers,
            json={
                "title": "Active Flood Substation Hazard",
                "disaster_type": "Flood",
                "location": "Saidapet Causeway",
                "people_affected": 45,
                "latitude": 13.0213,
                "longitude": 80.2231,
                "record_origin": "operational",
            },
        )
        assert second_inc_res.status_code == 200
        second_inc_id = second_inc_res.json()["id"]

        # Start and detect simulated flood incident (#1) with dispatched vehicle & active polygon
        client.post(
            "/api/v1/simulation/start",
            headers=headers,
            json={"scenario_key": "urban_flood", "speed": 4.0},
        )
        st = None
        for _ in range(5):
            st = client.post("/api/v1/simulation/step", headers=headers).json()
            if st["alert_emitted"]:
                break
        assert st and st["alert_emitted"] is True
        first_inc_id = st["created_incident_id"]
        client.post(f"/api/v1/simulation/incidents/{first_inc_id}/dispatch", headers=headers, json={})

        # Resolve first incident via Officer Portal /incidents/{id}/resolve
        res1 = client.post(f"/incidents/{first_inc_id}/resolve", headers=headers)
        assert res1.status_code == 200
        assert res1.json()["status"] == "RESOLVED"
        assert res1.json()["resolved_at"] is not None

        # Idempotent double-Resolve click must succeed 200 without duplicating cleanup events
        events_count_after_first = len(res1.json()["events"])
        res2 = client.post(f"/incidents/{first_inc_id}/resolve", headers=headers)
        assert res2.status_code == 200
        assert len(res2.json()["events"]) == events_count_after_first

        # Verify simulation clock/overlays/vehicle/alerts are stopped and cleared, while timeline history persists
        sim_after = client.get("/api/v1/simulation/state", headers=headers).json()
        assert sim_after["status"] == "RESOLVED"
        assert sim_after["resolved"] is True
        assert sim_after["affected_polygon"] is None
        assert sim_after["satellite_observation"] is None
        assert sim_after["simulated_vehicle"]["tracking_status"] == "RESOLVED"
        assert sim_after["simulated_vehicle"]["speed_kmh"] == 0.0
        assert sim_after["metrics"]["active_simulated_disasters"] == 0
        assert len(sim_after["timeline"]) >= 3

        # Stale step attempt after resolution must NOT re-enable polygon or change status back
        after_stale_step = client.post("/api/v1/simulation/step", headers=headers).json()
        assert after_stale_step["status"] == "RESOLVED"
        assert after_stale_step["affected_polygon"] is None

        # Public citizen tracking view reflects RESOLVED cleanly
        pub_after = client.get("/api/v1/simulation/public-track").json()
        assert pub_after["status"] == "RESOLVED"
        assert pub_after["response"]["response_status"] == "RESOLVED"

        # Page refresh simulation: GET /incidents preserves resolved history of #1 AND keeps #2 active
        inc_list = client.get("/incidents", headers=headers).json()
        inc1 = next(i for i in inc_list if i["id"] == first_inc_id)
        inc2 = next(i for i in inc_list if i["id"] == second_inc_id)
        assert inc1["status"] == "RESOLVED"
        assert inc1["resolved_at"] is not None
        assert len(inc1["events"]) >= 1
        assert inc2["status"] != "RESOLVED"
    finally:
        with SessionMaker() as db:
            disaster_simulation_manager.reset(db)
        main_module.app.dependency_overrides.clear()
