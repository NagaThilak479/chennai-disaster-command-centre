import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.agents.pathway_agent import clear_osrm_cache, query_osrm
from app.database import Base, get_db
from app.seed import seed_initial_data


def _make_isolated_client(tmp_path: Path):
    db_file = tmp_path / "test_live_tracking.db"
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


def _login_officer(client: TestClient) -> dict:
    login = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _submit_complaint(client: TestClient, lat: float = 13.0228, lng: float = 80.2245) -> str:
    res = client.post(
        "/api/v1/complaints",
        json={
            "disaster_category": "Fire",
            "description": "Smoke detected in laboratory block.",
            "urgency": "HIGH",
            "location_label": "Science Wing",
            "latitude": lat,
            "longitude": lng,
            "location_source": "MANUAL_MAP_PIN",
            "reporter_name": "Citizen Reporter",
            "reporter_contact": "+91 98765 43210",
        },
    )
    assert res.status_code == 200
    return res.json()["complaint_ref"]


def test_osrm_coordinate_order_and_unit_conversions():
    clear_osrm_cache()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "code": "Ok",
        "routes": [
            {
                "distance": 3450.0,  # metres -> 3.45 km
                "duration": 510.0,   # seconds -> 8.5 min -> ceil 9 min
                "legs": [{"summary": "Anna Salai"}],
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [80.2330, 13.0330],  # [lng, lat]
                        [80.2280, 13.0280],
                        [80.2245, 13.0228],
                    ],
                },
            }
        ],
    }

    with patch("app.agents.pathway_agent.requests.get", return_value=mock_resp) as mock_get:
        res = query_osrm((13.0330, 80.2330), (13.0228, 80.2245), timeout_s=3.5)

    assert res is not None
    called_url = mock_get.call_args[0][0]
    # OSRM requires longitude,latitude order: {start_lng},{start_lat};{end_lng},{end_lat}
    assert "/route/v1/driving/80.233,13.033;80.2245,13.0228" in called_url
    assert mock_get.call_args[1]["params"] == {"overview": "full", "geometries": "geojson"}
    assert mock_get.call_args[1]["timeout"] == 3.5

    assert res["distance_km"] == 3.45
    assert res["osrm_minutes"] == 8.5
    assert res["eta_minutes"] == 9
    assert res["duration_seconds"] == 510.0
    assert res["road_name"] == "Anna Salai"
    # Leaflet coordinates must be [lat, lng]
    assert res["coordinates"] == [
        [13.033, 80.233],
        [13.028, 80.228],
        [13.0228, 80.2245],
    ]


def test_osrm_invalid_coordinate_rejection():
    clear_osrm_cache()
    with pytest.raises(ValueError):
        query_osrm((95.0, 80.2), (13.02, 80.22))
    with pytest.raises(ValueError):
        query_osrm((13.02, 185.0), (13.02, 80.22))
    with pytest.raises(ValueError):
        query_osrm((float("nan"), 80.2), (13.02, 80.22))


def test_live_tracking_osrm_persistence_caching_and_stale_rejection(tmp_path):
    clear_osrm_cache()
    client = _make_isolated_client(tmp_path)
    try:
        headers = _login_officer(client)
        ref_a = _submit_complaint(client, lat=13.0228, lng=80.2245)
        ref_b = _submit_complaint(client, lat=13.0500, lng=80.2500)

        # 1. Submitted without officer assigned
        pre_track = client.get(f"/api/v1/complaints/{ref_a}/tracking")
        assert pre_track.status_code == 200
        assert pre_track.json()["response"] is None

        # 2. Dispatched without GPS -> gps_available False, ETA None
        disp = client.post(
            f"/api/v1/complaints/{ref_a}/dispatch",
            headers=headers,
            json={"assigned_unit_label": "Unit Alpha"},
        )
        assert disp.status_code == 200
        t0 = client.get(f"/api/v1/complaints/{ref_a}/tracking").json()["response"]
        assert t0["gps_available"] is False
        assert t0["gps_source"] == "UNAVAILABLE"
        assert t0["eta_minutes"] is None
        assert t0["road_eta_minutes"] is None

        # 3. Invalid coordinates rejected with HTTP 422
        bad_lat = client.post(
            f"/api/v1/complaints/{ref_a}/location",
            headers=headers,
            json={"latitude": 91.5, "longitude": 80.23, "mode": "REAL_GPS"},
        )
        assert bad_lat.status_code == 422
        bad_lng = client.post(
            f"/api/v1/complaints/{ref_a}/location",
            headers=headers,
            json={"latitude": 13.03, "longitude": -181.0, "mode": "REAL_GPS"},
        )
        assert bad_lng.status_code == 422

        # 4. Valid GPS update triggers OSRM & persists all required fields
        def _fake_osrm(url, params=None, timeout=None):
            resp = MagicMock()
            resp.status_code = 200
            if "80.233,13.033" in url:
                resp.json.return_value = {
                    "code": "Ok",
                    "routes": [
                        {
                            "distance": 2400.0,
                            "duration": 360.0,
                            "legs": [{"summary": "Sardar Patel Rd"}],
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [[80.233, 13.033], [80.228, 13.027], [80.2245, 13.0228]],
                            },
                        }
                    ],
                }
            else:
                resp.json.return_value = {
                    "code": "Ok",
                    "routes": [
                        {
                            "distance": 1100.0,
                            "duration": 150.0,
                            "legs": [{"summary": "Guindy Link Rd"}],
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [[80.227, 13.026], [80.2245, 13.0228]],
                            },
                        }
                    ],
                }
            return resp

        t_newer = datetime.datetime(2026, 12, 11, 13, 30, 0, tzinfo=datetime.timezone.utc).isoformat()
        t_older = datetime.datetime(2026, 12, 11, 13, 25, 0, tzinfo=datetime.timezone.utc).isoformat()

        with patch("app.agents.pathway_agent.requests.get", side_effect=_fake_osrm) as mock_get:
            loc1 = client.post(
                f"/api/v1/complaints/{ref_a}/location",
                headers=headers,
                json={
                    "latitude": 13.0330,
                    "longitude": 80.2330,
                    "accuracy_m": 9.5,
                    "is_simulated": False,
                    "mode": "REAL_GPS",
                    "use_osrm": True,
                    "recorded_at": t_newer,
                },
            )
            assert loc1.status_code == 200
            assert mock_get.call_count == 1

            # Identical coordinates should NOT trigger another OSRM call
            loc_same = client.post(
                f"/api/v1/complaints/{ref_a}/location",
                headers=headers,
                json={
                    "latitude": 13.0330,
                    "longitude": 80.2330,
                    "accuracy_m": 8.0,
                    "is_simulated": False,
                    "mode": "REAL_GPS",
                    "use_osrm": True,
                },
            )
            assert loc_same.status_code == 200
            assert mock_get.call_count == 1

            # Older GPS timestamp cannot overwrite newer reading
            loc_stale = client.post(
                f"/api/v1/complaints/{ref_a}/location",
                headers=headers,
                json={
                    "latitude": 13.0400,
                    "longitude": 80.2400,
                    "is_simulated": False,
                    "mode": "REAL_GPS",
                    "use_osrm": True,
                    "recorded_at": t_older,
                },
            )
            assert loc_stale.status_code == 200
            assert loc_stale.json()["current_latitude"] == 13.0330

        # Verify public tracking endpoint for ref_a
        pub_a = client.get(f"/api/v1/complaints/{ref_a}/tracking").json()
        assert pub_a["destination_latitude"] == 13.0228
        assert pub_a["destination_longitude"] == 80.2245
        ra = pub_a["response"]
        assert ra["current_latitude"] == 13.0330
        assert ra["current_longitude"] == 80.2330
        assert ra["road_travel_distance_km"] == 2.4
        assert ra["distance_remaining_km"] == 2.4
        assert ra["road_eta_minutes"] == 6.0
        assert ra["eta_minutes"] == 6
        assert ra["estimated_arrival_at"] is not None
        assert ra["travel_distance_method"] == "OSRM_ROAD_NETWORK"
        assert ra["gps_available"] is True
        assert ra["gps_source"] == "REAL_BROWSER_GPS"
        assert ra["last_location_update"] is not None
        assert len(ra["route_coordinates"]) == 3
        # Privacy redaction checks
        assert "assigned_officer_badge" not in ra
        assert "assigned_officer_name" not in ra
        assert "internal_notes" not in pub_a
        assert "reporter_name" not in pub_a
        assert "reporter_contact" not in pub_a

        # Complaint B remains unaffected
        pub_b = client.get(f"/api/v1/complaints/{ref_b}/tracking").json()
        assert pub_b["response"] is None

        # 5. Move officer to new location -> route, distance, ETA update
        with patch("app.agents.pathway_agent.requests.get", side_effect=_fake_osrm) as mock_get2:
            loc2 = client.post(
                f"/api/v1/complaints/{ref_a}/location",
                headers=headers,
                json={
                    "latitude": 13.0260,
                    "longitude": 80.2270,
                    "is_simulated": False,
                    "mode": "REAL_GPS",
                    "use_osrm": True,
                },
            )
            assert loc2.status_code == 200
            assert mock_get2.call_count == 1

        pub_a2 = client.get(f"/api/v1/complaints/{ref_a}/tracking").json()["response"]
        assert pub_a2["current_latitude"] == 13.0260
        assert pub_a2["road_travel_distance_km"] == 1.1
        assert pub_a2["road_eta_minutes"] == 2.5
        assert pub_a2["eta_minutes"] == 3
        assert len(pub_a2["route_coordinates"]) == 2
    finally:
        main_module.app.dependency_overrides.clear()


def test_osrm_timeout_does_not_block_gps_and_avoids_fake_eta(tmp_path):
    clear_osrm_cache()
    client = _make_isolated_client(tmp_path)
    try:
        headers = _login_officer(client)
        ref = _submit_complaint(client, lat=13.0228, lng=80.2245)
        client.post(f"/api/v1/complaints/{ref}/dispatch", headers=headers, json={"assigned_unit_label": "Unit Beta"})

        with patch("app.agents.pathway_agent.requests.get", side_effect=requests.Timeout("OSRM timed out")):
            loc_res = client.post(
                f"/api/v1/complaints/{ref}/location",
                headers=headers,
                json={
                    "latitude": 13.0310,
                    "longitude": 80.2310,
                    "is_simulated": False,
                    "mode": "REAL_GPS",
                    "use_osrm": True,
                },
            )
        assert loc_res.status_code == 200
        body = loc_res.json()
        assert body["gps_available"] is True
        assert body["current_latitude"] == 13.0310
        assert body["current_longitude"] == 80.2310
        assert body["travel_distance_method"] == "OSRM_UNAVAILABLE"
        assert body["road_travel_distance_km"] is None
        assert body["road_eta_minutes"] is None
        assert body["eta_minutes"] is None
        assert body["estimated_arrival_at"] is None
        assert body["route_coordinates"] == []

        pub = client.get(f"/api/v1/complaints/{ref}/tracking").json()["response"]
        assert pub["gps_available"] is True
        assert pub["travel_distance_method"] == "OSRM_UNAVAILABLE"
        assert pub["road_eta_minutes"] is None
    finally:
        main_module.app.dependency_overrides.clear()


def test_complaint_scoped_websocket_isolation(tmp_path):
    clear_osrm_cache()
    with _make_isolated_client(tmp_path) as client:
        try:
            headers = _login_officer(client)
            ref_a = _submit_complaint(client, lat=13.0228, lng=80.2245)
            ref_b = _submit_complaint(client, lat=13.0600, lng=80.2600)
            client.post(f"/api/v1/complaints/{ref_a}/dispatch", headers=headers, json={"assigned_unit_label": "Unit A"})
            client.post(f"/api/v1/complaints/{ref_b}/dispatch", headers=headers, json={"assigned_unit_label": "Unit B"})

            with client.websocket_connect(f"/ws/complaints/{ref_a}/tracking") as ws_a:
                snap = ws_a.receive_json()
                assert snap["type"] == "tracking_snapshot"
                assert snap["data"]["complaint_ref"] == ref_a
                assert "assigned_officer_badge" not in (snap["data"].get("response") or {})

                # Update complaint B — must NOT appear on complaint A's socket
                client.post(
                    f"/api/v1/complaints/{ref_b}/location",
                    headers=headers,
                    json={"latitude": 13.062, "longitude": 80.262, "mode": "REAL_GPS", "use_osrm": False},
                )
                # Update complaint A — MUST appear on complaint A's socket
                client.post(
                    f"/api/v1/complaints/{ref_a}/location",
                    headers=headers,
                    json={"latitude": 13.028, "longitude": 80.229, "mode": "REAL_GPS", "use_osrm": False},
                )

                event_msg = ws_a.receive_json()
                assert event_msg["type"] == "response_location_update"
                assert event_msg["data"]["complaint_ref"] == ref_a
                assert event_msg["data"]["response"]["current_latitude"] == 13.028
                assert "assigned_officer_badge" not in event_msg["data"]["response"]
        finally:
            main_module.app.dependency_overrides.clear()
