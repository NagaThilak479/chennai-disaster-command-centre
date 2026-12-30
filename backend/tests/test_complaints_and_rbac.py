import base64
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.database import Base, get_db
from app.seed import seed_initial_data

# Minimal valid 1x1 PNG bytes
_TINY_PNG_B64 = base64.b64encode(
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
).decode("ascii")


def _make_isolated_client(tmp_path: Path):
    db_file = tmp_path / "test_complaints_rbac.db"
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


def test_public_complaint_submission_photo_and_sanitized_tracking(tmp_path):
    client = _make_isolated_client(tmp_path)
    try:
        with patch("app.routers.complaints.UPLOAD_DIR", tmp_path / "uploads"):
            res = client.post(
                "/api/v1/complaints",
                json={
                    "disaster_category": "Fire",
                    "description": "Smoke visible near Science Lab corridor.",
                    "urgency": "HIGH",
                    "location_label": "Science & Chemistry Wing",
                    "latitude": 13.0228,
                    "longitude": 80.2245,
                    "location_source": "MANUAL_MAP_PIN",
                    "reporter_name": "Teacher Priya",
                    "reporter_contact": "+91 90000 11111",
                    "photos": [
                        {
                            "filename": "smoke.png",
                            "content_type": "image/png",
                            "data_base64": f"data:image/png;base64,{_TINY_PNG_B64}",
                        }
                    ],
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["complaint_ref"].startswith("CMP-")
            assert data["tracking_code"]
            assert data["status"] == "SUBMITTED"
            assert len(data["photo_urls"]) == 1

            # Photo serves cleanly
            photo_res = client.get(data["photo_urls"][0])
            assert photo_res.status_code == 200

            # Public tracking must NOT expose reporter PII or internal notes
            track_res = client.get(f"/api/v1/complaints/{data['complaint_ref']}")
            assert track_res.status_code == 200
            tracked = track_res.json()
            assert "reporter_name" not in tracked
            assert "reporter_contact" not in tracked
            assert "internal_notes" not in tracked
            assert "reviewed_by_badge" not in tracked
            assert tracked["tracking_code"] is None

            # Reject fake image content claiming to be PNG
            bad_photo = client.post(
                "/api/v1/complaints",
                json={
                    "disaster_category": "Flood",
                    "description": "Water logging test",
                    "urgency": "LOW",
                    "location_label": "Gate 1",
                    "latitude": 13.0230,
                    "longitude": 80.2250,
                    "photos": [
                        {
                            "filename": "evil.png",
                            "content_type": "image/png",
                            "data_base64": base64.b64encode(b"NOT_A_PNG").decode("ascii"),
                        }
                    ],
                },
            )
            assert bad_photo.status_code == 422
    finally:
        main_module.app.dependency_overrides.clear()


def test_officer_rbac_and_complaint_to_incident_workflow(tmp_path):
    client = _make_isolated_client(tmp_path)
    try:
        # Unauthenticated officer routes must reject
        assert client.get("/api/v1/complaints").status_code == 401
        assert (
            client.patch("/api/v1/complaints/CMP-2026-000001/status", json={"status": "UNDER_REVIEW"}).status_code
            == 401
        )
        assert client.post("/api/v1/complaints/CMP-2026-000001/verify", json={}).status_code == 401

        # Public submits complaint
        sub = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Chemical / Gas Leak",
                "description": "Strong chemical odor near Block B lab.",
                "urgency": "CRITICAL",
                "location_label": "Science Wing Lab B-102",
                "latitude": 13.0228,
                "longitude": 80.2245,
                "location_source": "BROWSER_GPS",
                "location_accuracy_m": 11.4,
                "reporter_name": "Lab Assistant",
                "reporter_contact": "9988776655",
            },
        )
        assert sub.status_code == 200
        ref = sub.json()["complaint_ref"]

        # Officer login
        bad_login = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "wrong"})
        assert bad_login.status_code == 401

        login = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Officer lists complaints
        list_res = client.get("/api/v1/complaints", headers=headers)
        assert list_res.status_code == 200
        assert any(c["complaint_ref"] == ref and c["reporter_name"] == "Lab Assistant" for c in list_res.json())

        # Officer verifies & escalates to Incident + six-agent pipeline
        with patch("app.agents.navigation_agent._query_osrm_route", return_value=None):
            verify_res = client.post(
                f"/api/v1/complaints/{ref}/verify",
                headers=headers,
                json={
                    "create_incident": True,
                    "run_ai_coordination": True,
                    "people_affected": 25,
                    "public_note": "Verified by EOC-101. Response units dispatched.",
                },
            )
        assert verify_res.status_code == 200
        verified = verify_res.json()
        assert verified["status"] == "RESPONSE_DISPATCHED"
        assert verified["linked_incident_id"] is not None
        inc_id = verified["linked_incident_id"]

        # Resolve linked incident -> complaint syncs to RESOLVED
        res_inc = client.post(f"/incidents/{inc_id}/resolve", headers=headers)
        assert res_inc.status_code == 200

        tracked_after = client.get(f"/api/v1/complaints/{ref}").json()
        assert tracked_after["status"] == "RESOLVED"
        assert tracked_after["linked_incident_status"] == "RESOLVED"
    finally:
        main_module.app.dependency_overrides.clear()


def test_live_responder_dispatch_gps_dynamic_eta_and_privacy(tmp_path):
    client = _make_isolated_client(tmp_path)
    try:
        sub = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Fire",
                "description": "Smoke in auditorium wing",
                "urgency": "HIGH",
                "location_label": "Main Auditorium",
                "latitude": 13.0228,
                "longitude": 80.2245,
                "location_source": "MANUAL_MAP_PIN",
            },
        )
        assert sub.status_code == 200
        ref = sub.json()["complaint_ref"]

        # Unauthenticated dispatch / location updates must fail with 401
        assert client.post(f"/api/v1/complaints/{ref}/dispatch", json={}).status_code == 401
        assert (
            client.post(
                f"/api/v1/complaints/{ref}/location",
                json={"latitude": 13.0300, "longitude": 80.2300, "mode": "REAL_GPS", "is_simulated": False},
            ).status_code
            == 401
        )

        login = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # Cannot push location before dispatch
        pre_loc = client.post(
            f"/api/v1/complaints/{ref}/location",
            headers=headers,
            json={"latitude": 13.0300, "longitude": 80.2300, "mode": "REAL_GPS", "is_simulated": False},
        )
        assert pre_loc.status_code == 409

        # Officer dispatches without initial GPS -> gps_available False
        disp = client.post(
            f"/api/v1/complaints/{ref}/dispatch",
            headers=headers,
            json={"assigned_unit_label": "Campus Fire Rapid Unit"},
        )
        assert disp.status_code == 200
        assert disp.json()["response_track"]["response_status"] == "DISPATCHED"
        assert disp.json()["response_track"]["gps_available"] is False

        # Real browser GPS ~1.5 km away, routed on the Chennai OSM road graph (A*)
        loc1 = client.post(
            f"/api/v1/complaints/{ref}/location",
            headers=headers,
            json={
                "latitude": 13.0330,
                "longitude": 80.2330,
                "accuracy_m": 12.0,
                "is_simulated": False,
                "mode": "REAL_GPS",
                "use_osrm": False,
            },
        )
        assert loc1.status_code == 200
        t1 = loc1.json()
        assert t1["gps_source"] == "REAL_BROWSER_GPS"
        assert t1["is_simulated"] is False
        assert 1.0 < t1["distance_remaining_km"] < 4.0
        assert t1["eta_minutes"] >= 1
        assert t1["routing_source"] == "CHENNAI_OSM_ROAD_GRAPH_ASTAR"
        assert t1["response_status"] == "EN_ROUTE"

        # Public tracking must NOT expose officer badge or personal name
        pub = client.get(f"/api/v1/complaints/{ref}/tracking")
        assert pub.status_code == 200
        pub_data = pub.json()
        assert pub_data["response"]["eta_minutes"] == t1["eta_minutes"]
        assert pub_data["response"]["distance_remaining_km"] == t1["distance_remaining_km"]
        assert "assigned_officer_badge" not in pub_data["response"]
        assert "assigned_officer_name" not in pub_data["response"]

        # Simulated location step near arrival (< 60m) transitions to ARRIVED
        sim_loc = client.post(
            f"/api/v1/complaints/{ref}/location",
            headers=headers,
            json={
                "latitude": 13.0228,
                "longitude": 80.2245,
                "accuracy_m": 5.0,
                "is_simulated": True,
                "mode": "SIMULATED_DEMO",
                "use_osrm": False,
            },
        )
        assert sim_loc.status_code == 200
        assert sim_loc.json()["gps_source"] == "SIMULATED_DEMO"
        assert sim_loc.json()["is_simulated"] is True
        assert sim_loc.json()["response_status"] == "ARRIVED"

        # Resolve response -> stops GPS sharing
        done = client.post(
            f"/api/v1/complaints/{ref}/response-status",
            headers=headers,
            json={"response_status": "RESOLVED"},
        )
        assert done.status_code == 200
        assert done.json()["status"] == "RESOLVED"

        blocked = client.post(
            f"/api/v1/complaints/{ref}/location",
            headers=headers,
            json={"latitude": 13.0228, "longitude": 80.2245, "mode": "REAL_GPS", "is_simulated": False},
        )
        assert blocked.status_code == 409
    finally:
        main_module.app.dependency_overrides.clear()
