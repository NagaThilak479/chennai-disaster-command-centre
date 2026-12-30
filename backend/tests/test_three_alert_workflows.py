"""Independent verification of the 3 separated Officer Portal alert workflows:
1. Automated Satellite Alerts (NASA FIRMS / Sentinel-1 SAR / EMS / GDACS) -> Officer Verification
2. Genuine Citizen Reports -> Dispatch & Tracking
3. Simulate a Demo -> Detection -> Alert -> Selective Reset (preserving real records)
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app import config
from app.database import Base, get_db
from app.models import Complaint, Incident, SatelliteAlert
from app.models_chennai import (
    ChennaiHospital,
    ChennaiLocality,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiZone,
)
from app.seed import seed_initial_data
from app.services.disaster_simulation_engine import disaster_simulation_manager
from app.services.satellite_intel import clear_satellite_cache


def _make_isolated_client(tmp_path: Path):
    clear_satellite_cache()
    db_file = tmp_path / "test_three_workflows.db"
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
        db.add_all(
            [
                ChennaiZone(
                    geo_id="zone/13",
                    name="Zone XIII - ADYAR",
                    zone_no="XIII",
                    latitude=13.016,
                    longitude=80.242,
                    boundary_scope="GCC",
                    geometry_type="Point",
                    source="DataMeet",
                    license="ODbL",
                    data_classification="REAL_DATA",
                    verification_status="OFFICIAL_PUBLIC_BOUNDARY",
                ),
                ChennaiLocality(
                    geo_id="loc/kotturpuram",
                    name="Kotturpuram",
                    latitude=13.0185,
                    longitude=80.2412,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    geometry_type="Point",
                    source="OSM",
                    license="ODbL",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiSchool(
                    geo_id="sch/kottur1",
                    name="Anna University College of Engineering",
                    latitude=13.0108,
                    longitude=80.2354,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    geometry_type="Point",
                    source="OSM",
                    license="ODbL",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiHospital(
                    geo_id="hosp/adyar1",
                    name="Adyar Medical Centre",
                    latitude=13.0145,
                    longitude=80.2385,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    geometry_type="Point",
                    source="OSM",
                    license="ODbL",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiShelter(
                    geo_id="sh/adyar1",
                    name="Kotturpuram Cyclone Relief Centre",
                    latitude=13.0195,
                    longitude=80.2435,
                    zone="Zone XIII - ADYAR",
                    boundary_scope="GCC",
                    geometry_type="Point",
                    source="OSM",
                    license="ODbL",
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


def test_satellite_alerts_citizen_reports_and_demo_reset_isolation(tmp_path, monkeypatch):
    client, SessionMaker = _make_isolated_client(tmp_path)
    try:
        # Officer RBAC guard on new satellite alert routes
        assert client.get("/api/v1/satellite/alerts").status_code == 401
        assert client.post("/api/v1/satellite/alerts/scan").status_code == 401
        headers = _officer_headers(client)

        monkeypatch.setattr(config, "ENABLE_EXTERNAL_DATA", True)

        # --- WORKFLOW 1: Real Satellite Observation -> Detection -> Officer Alert & Verification ---
        mock_firms = {
            "provider": "NASA FIRMS (VIIRS SNPP NRT)",
            "status": "AVAILABLE",
            "hotspots": [
                # Inside Chennai CMA bbox -> must create SatelliteAlert
                {
                    "latitude": 13.0185,
                    "longitude": 80.2412,
                    "brightness_k": 348.2,
                    "frp_mw": 24.5,
                    "confidence": "high",
                    "satellite": "VIIRS-SNPP",
                    "instrument": "VIIRS",
                    "daynight": "D",
                    "observation_time": "2026-12-12T05:10:00Z",
                    "provider": "NASA FIRMS (VIIRS SNPP NRT)",
                },
                # Outside Chennai monitoring area (16.5 N, 82.0 E) -> must be filtered out
                {
                    "latitude": 16.5,
                    "longitude": 82.0,
                    "brightness_k": 360.0,
                    "frp_mw": 30.0,
                    "confidence": "high",
                    "satellite": "VIIRS-SNPP",
                    "observation_time": "2026-12-12T05:10:00Z",
                    "provider": "NASA FIRMS (VIIRS SNPP NRT)",
                },
            ],
        }
        mock_gibs = {
            "status": "AVAILABLE",
            "layers": [
                {
                    "id": "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1",
                    "status": "AVAILABLE",
                    "selected_observation_date": "2026-12-11",
                    "tile_url_template": "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1/default/2026-12-11/GoogleMapsCompatible_Level12/{z}/{y}/{x}.png",
                }
            ],
        }

        with (
            patch("app.services.satellite_alerts.fetch_firms_hotspots", return_value=mock_firms),
            patch("app.services.satellite_alerts.fetch_gibs_catalog", return_value=mock_gibs),
            patch("app.services.satellite_alerts.fetch_copernicus_ems", return_value={"status": "AVAILABLE", "regional_india_activations": []}),
            patch("app.services.satellite_alerts.fetch_gdacs_cyclones_and_floods", return_value={"status": "AVAILABLE", "cyclones": [], "floods": []}),
            patch("app.services.satellite_alerts.fetch_eonet_events", return_value={"status": "AVAILABLE", "events": []}),
            patch("app.services.satellite_alerts.fetch_open_meteo_rainfall_summary", return_value={"status": "AVAILABLE", "past_24h_precip_mm": 64.0}),
            patch("app.services.external_data.external_data_service.fetch_flood_discharge", return_value={"current_river_discharge_m3s": 185.0}),
        ):
            scan1 = client.post("/api/v1/satellite/alerts/scan", headers=headers)
            assert scan1.status_code == 200
            sdata = scan1.json()
            assert sdata["new_alerts_created"] == 2  # 1 FIRMS in Chennai + 1 Sentinel-1/Hydro Flood

            # Repeat scan with identical observations -> deduplication prevents duplicate alerts
            scan2 = client.post("/api/v1/satellite/alerts/scan", headers=headers)
            assert scan2.status_code == 200
            assert scan2.json()["new_alerts_created"] == 0

        alerts_res = client.get("/api/v1/satellite/alerts", headers=headers).json()
        assert alerts_res["counts"]["total"] == 2
        assert alerts_res["counts"]["unverified"] == 2
        firms_alert = next(a for a in alerts_res["alerts"] if a["source_type"] == "NASA_FIRMS")
        assert firms_alert["is_simulated"] is False
        assert firms_alert["verification_status"] == "UNVERIFIED"
        assert firms_alert["locality"] == "Kotturpuram"
        assert firms_alert["nearby_infrastructure"]["counts"]["schools"] >= 1
        assert firms_alert["nearby_infrastructure"]["counts"]["hospitals"] >= 1
        assert firms_alert["nearby_infrastructure"]["counts"]["shelters"] >= 1

        # Officer verifies & escalates FIRMS alert into a real operational Incident
        ver = client.post(
            f"/api/v1/satellite/alerts/{firms_alert['alert_ref']}/verify",
            headers=headers,
            json={"action": "VERIFY", "escalate_to_incident": True, "note": "Field drone confirmed vegetation burn."},
        )
        assert ver.status_code == 200
        verified_alert = ver.json()
        assert verified_alert["verification_status"] == "VERIFIED"
        verified_inc_id = verified_alert["linked_incident_id"]
        assert verified_inc_id is not None

        # --- WORKFLOW 2: Citizen Report -> Officer Alert -> Dispatch ---
        cmp_res = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Urban Flood",
                "description": "Real citizen waterlogging report at Anna University gate.",
                "urgency": "HIGH",
                "location_label": "Main Gate",
                "place_name": "Anna University, Guindy",
                "formatted_address": "Sardar Patel Rd, Guindy, Chennai",
                "latitude": 13.0108,
                "longitude": 80.2354,
                "location_source": "SEARCH",
            },
        )
        assert cmp_res.status_code == 200
        cmp_ref = cmp_res.json()["complaint_ref"]

        with patch("app.agents.navigation_agent._query_osrm_route", return_value=None):
            disp_cmp = client.post(
                f"/api/v1/complaints/{cmp_ref}/dispatch",
                headers=headers,
                json={"assigned_unit_label": "Unit Delta-4", "origin_latitude": 13.02, "origin_longitude": 80.24},
            )
            assert disp_cmp.status_code == 200
        assert len(client.get("/api/v1/complaints", headers=headers).json()) == 1
        # Citizen complaint must NEVER pollute satellite_alerts
        assert client.get("/api/v1/satellite/alerts", headers=headers).json()["counts"]["total"] == 2

        # --- WORKFLOW 3: Simulate a Demo -> Detection -> Officer Alert -> Reset Demo ---
        demo_start = client.post(
            "/api/v1/simulation/start",
            headers=headers,
            json={"scenario_key": "fire_emergency", "speed": 5.0},
        )
        assert demo_start.status_code == 200
        st = demo_start.json()
        for _ in range(5):
            if st["alert_emitted"]:
                break
            st = client.post("/api/v1/simulation/step", headers=headers).json()
        assert st["alert_emitted"] is True
        demo_inc_id = st["created_incident_id"]
        assert demo_inc_id is not None

        # Reset Demo clears ONLY the simulated incident, preserving BOTH real satellite alerts + linked incident AND citizen complaint!
        reset = client.post("/api/v1/simulation/reset", headers=headers)
        assert reset.status_code == 200
        assert reset.json()["deleted_simulated_incidents"] >= 1

        with SessionMaker() as db:
            assert db.query(Incident).filter(Incident.is_simulated.is_(True)).count() == 0
            assert db.query(Incident).filter(Incident.id == verified_inc_id).first() is not None
            assert db.query(SatelliteAlert).count() == 2
            assert db.query(Complaint).filter(Complaint.complaint_ref == cmp_ref).first() is not None
    finally:
        with SessionMaker() as db:
            disaster_simulation_manager.reset(db)
        clear_satellite_cache()
        main_module.app.dependency_overrides.clear()
