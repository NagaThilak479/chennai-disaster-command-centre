from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Incident, RiskAssessmentHistory, SensorReading
from app.seed import seed_initial_data
from app.services.realtime_processor import realtime_processor
from app.services.sensor_simulator import (
    SensorSimulator,
    classify_alert_level,
    sensor_simulator,
    validate_sensor_reading,
)
from app.services.ws_manager import ws_manager


def _make_test_client(tmp_path: Path):
    db_file = tmp_path / "test_phase4.db"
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

    def override_get_db():
        db = SessionMaker()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    realtime_processor.reset_state()
    sensor_simulator.set_scenario("normal")
    return SessionMaker


def test_sensor_simulator_scenarios_and_validation():
    sim = SensorSimulator(interval_seconds=1.5)
    assert sim.interval_seconds == 1.5
    assert len(sim.nodes) >= 3

    for scenario, expected_alert in (("normal", "NORMAL"), ("warning", "WARNING"), ("critical", "CRITICAL")):
        sim.set_scenario(scenario)
        readings = sim.generate_tick()
        assert len(readings) == len(sim.nodes)
        for r in readings:
            assert r["is_simulated"] is True
            assert r["data_source"] == "SIMULATED"
            assert r["alert_level"] == expected_alert
            assert "SIMULATED" in r["disclaimer"]

    # Validation checks
    with pytest.raises(ValueError):
        validate_sensor_reading(
            {
                "sensor_id": "S1",
                "location_name": "Zone A",
                "latitude": 12.9,
                "longitude": 77.5,
                "rainfall_mm_hr": -5.0,
                "water_level_m": 1.0,
                "temperature_c": 25.0,
                "soil_moisture_pct": 40.0,
                "incident_activity": 0.1,
            }
        )
    with pytest.raises(ValueError):
        validate_sensor_reading(
            {
                "sensor_id": "S1",
                "location_name": "Zone A",
                "latitude": 12.9,
                "longitude": 77.5,
                "rainfall_mm_hr": 10.0,
                "water_level_m": 1.0,
                "temperature_c": 25.0,
                "soil_moisture_pct": 120.0,  # > 100 invalid
                "incident_activity": 0.1,
            }
        )

    assert (
        classify_alert_level(
            {
                "rainfall_mm_hr": 5.0,
                "water_level_m": 1.0,
                "temperature_c": 28.0,
                "soil_moisture_pct": 35.0,
                "incident_activity": 0.1,
            }
        )
        == "NORMAL"
    )


def test_websocket_multiple_clients_invalid_messages_and_disconnect(tmp_path):
    _make_test_client(tmp_path)
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/ws/command") as ws1:
                snap1 = ws1.receive_json()
                assert snap1["type"] == "telemetry_snapshot"
                assert snap1["is_simulated"] is True
                assert ws_manager.active_count == 1

                # Invalid JSON must return error frame without dropping connection
                ws1.send_text("{not-valid-json")
                err_frame = ws1.receive_json()
                assert err_frame["type"] == "error"

                # Unknown action returns error frame
                ws1.send_json({"action": "unknown_cmd"})
                err_frame2 = ws1.receive_json()
                assert err_frame2["type"] == "error"

                # Valid ping still works after error handling
                ws1.send_json({"action": "ping"})
                pong = ws1.receive_json()
                assert pong["type"] == "pong"

                # Connect a second concurrent client and verify broadcast reaches both
                with client.websocket_connect("/ws/command") as ws2:
                    snap2 = ws2.receive_json()
                    assert snap2["type"] == "telemetry_snapshot"
                    assert ws_manager.active_count == 2

                    ws1.send_json({"action": "set_scenario", "sensor_id": "SIM-CHN-ADYAR-SAIDAPET", "scenario": "warning"})
                    b1 = ws1.receive_json()
                    b2 = ws2.receive_json()
                    assert b1["type"] == "scenario_updated"
                    assert b2["type"] == "scenario_updated"

                # ws2 exited cleanly
                assert ws_manager.active_count == 1

            assert ws_manager.active_count == 0
    finally:
        app.dependency_overrides.clear()


def test_realtime_risk_monitoring_cooldown_and_db_persistence(tmp_path):
    SessionMaker = _make_test_client(tmp_path)
    try:
        with TestClient(app) as client:
            # 1. Normal tick must NOT write unnecessary rows to sensor_readings or trigger ML
            sensor_simulator.set_scenario("normal")
            tick_res = client.post("/api/v1/sensors/tick")
            assert tick_res.status_code == 200
            for item in tick_res.json()["results"]:
                assert item["persisted"] is False
                assert item["ml_triggered"] is False

            with SessionMaker() as db:
                assert db.query(SensorReading).count() == 0
                # The Chennai seed has no incidents: create one beside the Adyar gauge at Saidapet.
                db.add(Incident(title="Saidapet school flooding", disaster_type="Flood",
                                location="Govt. school, Saidapet", latitude=13.0228, longitude=80.2245,
                                people_affected=150, status="REPORTED"))
                db.commit()

            # 2. Invalid REST sensor ingest returns 422
            bad_ingest = client.post(
                "/api/v1/sensors/ingest",
                json={
                    "sensor_id": "SIM-CHN-ADYAR-SAIDAPET",
                    "location_name": "Adyar River — Saidapet Bridge",
                    "latitude": 13.0235,
                    "longitude": 80.2265,
                    "rainfall_mm_hr": 10.0,
                    "water_level_m": 1.0,
                    "temperature_c": 28.0,
                    "soil_moisture_pct": 40.0,
                    "incident_activity": 2.5,  # invalid > 1.0
                },
            )
            assert bad_ingest.status_code == 422

            # 3. Connect WebSocket and ingest CRITICAL sensor alert near the Saidapet test incident
            with client.websocket_connect("/ws/command") as ws:
                _ = ws.receive_json()  # telemetry_snapshot

                crit_res = client.post(
                    "/api/v1/sensors/ingest",
                    json={
                        "sensor_id": "SIM-CHN-ADYAR-SAIDAPET",
                        "location_name": "Adyar River — Saidapet Bridge",
                        "latitude": 13.0235,
                        "longitude": 80.2265,
                        "incident_id": 1,
                        "rainfall_mm_hr": 65.0,
                        "water_level_m": 3.8,  # triggers flood-detour navigation too
                        "temperature_c": 60.0,
                        "soil_moisture_pct": 90.0,
                        "incident_activity": 0.9,
                        "scenario": "critical",
                        "is_simulated": True,
                    },
                )
                assert crit_res.status_code == 200
                crit_body = crit_res.json()
                assert crit_body["persisted"] is True
                assert crit_body["ml_triggered"] is True
                for agent in ("Disaster Intel Agent", "Risk Scoring Agent", "Planning & Troop Assignment Agent",
                              "Pathway Agent", "ETA Agent", "Clearance Time Agent"):
                    assert agent in crit_body["agents_triggered"]

                # Collect broadcast messages delivered over WebSocket
                received_types = set()
                for _ in range(4):
                    msg = ws.receive_json()
                    received_types.add(msg["type"])
                assert {"sensor_update", "risk_update", "agent_event", "incident_update"}.issubset(received_types)

            # 4. Immediate repeat CRITICAL tick should respect cooldown and skip redundant ML inference
            repeat_res = client.post(
                "/api/v1/sensors/ingest",
                json={
                    "sensor_id": "SIM-CHN-ADYAR-SAIDAPET",
                    "location_name": "Adyar River — Saidapet Bridge",
                    "latitude": 13.0235,
                    "longitude": 80.2265,
                    "incident_id": 1,
                    "rainfall_mm_hr": 68.0,
                    "water_level_m": 3.9,
                    "temperature_c": 61.0,
                    "soil_moisture_pct": 91.0,
                    "incident_activity": 0.92,
                    "scenario": "critical",
                    "is_simulated": True,
                },
            )
            assert repeat_res.status_code == 200
            assert repeat_res.json()["ml_triggered"] is False
            assert "cooldown_active" in repeat_res.json()["reason"]

            # 5. Verify DB persistence for SensorReading and RiskAssessmentHistory + REST history endpoints
            hist_res = client.get("/api/v1/sensors/history")
            assert hist_res.status_code == 200
            assert len(hist_res.json()) == 2
            assert hist_res.json()[0]["data_source"] == "SIMULATED"

            token = client.post("/api/v1/auth/login",
                                json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"}).json()["access_token"]
            risk_hist_res = client.get("/incidents/1/risk-history", headers={"Authorization": f"Bearer {token}"})
            assert risk_hist_res.status_code == 200
            assert len(risk_hist_res.json()) == 1
            assert risk_hist_res.json()[0]["trigger_source"] == "SENSOR_ALERT"

            status_res = client.get("/api/v1/realtime/status")
            assert status_res.status_code == 200
            assert status_res.json()["is_simulated"] is True
            assert status_res.json()["live_traffic_available"] is False
    finally:
        app.dependency_overrides.clear()
