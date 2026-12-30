from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.database import Base, get_db
from app.models_chennai import ChennaiHospital, ChennaiLocality, ChennaiSchool
from app.seed import seed_initial_data
from app.services.geocoding import clear_geocoding_cache


def _make_isolated_client(tmp_path: Path):
    db_file = tmp_path / "test_location_search.db"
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
                ChennaiSchool(
                    geo_id="node/sch1",
                    name="Anna University College of Engineering Guindy",
                    address="Sardar Patel Road, Guindy",
                    latitude=13.0108,
                    longitude=80.2354,
                    zone="Adyar",
                    ward="170",
                    boundary_scope="GCC",
                    category="college",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiHospital(
                    geo_id="node/hosp1",
                    name="Apollo Speciality Hospital",
                    address="OMR, Perungudi",
                    latitude=12.9631,
                    longitude=80.2464,
                    zone="Perungudi",
                    ward="184",
                    boundary_scope="GCC",
                    category="hospital",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiLocality(
                    geo_id="node/loc1",
                    name="Saidapet",
                    latitude=13.0213,
                    longitude=80.2231,
                    zone="Adyar",
                    ward="170",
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
    return TestClient(main_module.app)


def test_public_location_search_local_and_nominatim_chennai_priority(tmp_path):
    clear_geocoding_cache()
    client = _make_isolated_client(tmp_path)
    try:
        # Local Chennai DB matches even when external geocoder disabled
        res_school = client.get("/api/v1/public/locations/search?q=Anna%20University")
        assert res_school.status_code == 200
        body_school = res_school.json()
        assert body_school["count"] >= 1
        assert body_school["results"][0]["place_name"] == "Anna University College of Engineering Guindy"
        assert body_school["results"][0]["latitude"] == 13.0108

        res_hosp = client.get("/api/v1/public/locations/search?q=Apollo")
        assert res_hosp.status_code == 200
        assert any("Apollo" in item["place_name"] for item in res_hosp.json()["results"])

        res_loc = client.get("/api/v1/public/locations/search?q=Saidapet")
        assert res_loc.status_code == 200
        assert any(item["place_name"] == "Saidapet" for item in res_loc.json()["results"])

        # Nominatim search prioritizes Chennai & sends User-Agent header
        clear_geocoding_cache()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "osm_type": "node",
                "osm_id": 1001,
                "name": "T Nagar Bus Terminus",
                "display_name": "T Nagar Bus Terminus, Usman Road, Chennai, Tamil Nadu",
                "lat": "13.0418",
                "lon": "80.2341",
                "type": "bus_station",
            },
            {
                "osm_type": "node",
                "osm_id": 1002,
                "name": "Faraway Landmark",
                "display_name": "Faraway Landmark, Other State, India",
                "lat": "28.6139",
                "lon": "77.2090",
                "type": "attraction",
            },
        ]
        with (
            patch("app.services.geocoding.ENABLE_EXTERNAL_DATA", True),
            patch("app.services.geocoding.requests.get", return_value=mock_resp) as mock_get,
        ):
            res_nom = client.get("/api/v1/public/locations/search?q=T%20Nagar")
        assert res_nom.status_code == 200
        assert "User-Agent" in mock_get.call_args[1]["headers"]
        nom_items = res_nom.json()["results"]
        assert nom_items[0]["place_name"] == "T Nagar Bus Terminus"
        assert nom_items[0]["latitude"] == 13.0418
        assert nom_items[0]["source"] == "NOMINATIM_OSM"
    finally:
        main_module.app.dependency_overrides.clear()


def test_public_reverse_geocode_live_and_local_fallback(tmp_path):
    clear_geocoding_cache()
    client = _make_isolated_client(tmp_path)
    try:
        # Invalid coordinates rejected
        assert client.get("/api/v1/public/locations/reverse?lat=95.0&lng=80.2").status_code == 422

        # Fallback to nearby Chennai OSM DB feature when external disabled
        fb = client.get("/api/v1/public/locations/reverse?lat=13.0213&lng=80.2231")
        assert fb.status_code == 200
        assert fb.json()["place_name"] == "Saidapet"
        assert "Chennai" in fb.json()["formatted_address"]

        # Live Nominatim reverse geocode
        clear_geocoding_cache()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "name": "Guindy",
            "display_name": "Sardar Patel Road, Guindy, Chennai, Tamil Nadu, 600025, India",
        }
        with (
            patch("app.services.geocoding.ENABLE_EXTERNAL_DATA", True),
            patch("app.services.geocoding.requests.get", return_value=mock_resp),
        ):
            live = client.get("/api/v1/public/locations/reverse?lat=13.0109&lng=80.2355")
        assert live.status_code == 200
        assert live.json()["source"] == "NOMINATIM_OSM"
        assert "Guindy" in live.json()["formatted_address"]
    finally:
        main_module.app.dependency_overrides.clear()


def test_submit_report_preserves_search_gps_and_map_pin_locations(tmp_path):
    client = _make_isolated_client(tmp_path)
    try:
        # 1. Submit via SEARCH
        r_search = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Flood",
                "description": "Waterlogging outside main campus gate.",
                "urgency": "HIGH",
                "place_name": "Anna University College of Engineering Guindy",
                "formatted_address": "Sardar Patel Road, Guindy, Chennai, Tamil Nadu",
                "latitude": 13.0108,
                "longitude": 80.2354,
                "location_source": "SEARCH",
            },
        )
        assert r_search.status_code == 200
        d_search = r_search.json()
        assert d_search["latitude"] == 13.0108
        assert d_search["longitude"] == 80.2354
        assert d_search["location_source"] == "SEARCH"
        assert d_search["place_name"] == "Anna University College of Engineering Guindy"
        assert d_search["formatted_address"] == "Sardar Patel Road, Guindy, Chennai, Tamil Nadu"

        # 2. Submit via GPS with accuracy
        r_gps = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Fire",
                "description": "Transformer spark on street corner.",
                "urgency": "CRITICAL",
                "location_label": "Near West Saidapet Bus Stop",
                "formatted_address": "West Saidapet, Chennai, Tamil Nadu",
                "latitude": 13.021312,
                "longitude": 80.223145,
                "location_source": "GPS",
                "location_accuracy_m": 14.0,
            },
        )
        assert r_gps.status_code == 200
        d_gps = r_gps.json()
        assert d_gps["location_source"] == "GPS"
        assert d_gps["location_accuracy_m"] == 14.0

        # Refresh / tracking endpoint preserves exact saved location
        ref = d_gps["complaint_ref"]
        tr = client.get(f"/api/v1/complaints/{ref}/tracking")
        assert tr.status_code == 200
        tr_json = tr.json()
        assert tr_json["destination_latitude"] == 13.021312
        assert tr_json["destination_longitude"] == 80.223145
        assert tr_json["formatted_address"] == "West Saidapet, Chennai, Tamil Nadu"
        assert tr_json["location_source"] == "GPS"
        assert tr_json["location_accuracy_m"] == 14.0

        # 3. Missing location label/place/address or invalid coords rejected
        bad_empty = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Fire",
                "description": "Missing label test.",
                "urgency": "LOW",
                "latitude": 13.02,
                "longitude": 80.22,
                "location_source": "MAP_PIN",
            },
        )
        assert bad_empty.status_code == 422

        bad_coord = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Fire",
                "description": "Invalid latitude.",
                "urgency": "LOW",
                "location_label": "Somewhere",
                "latitude": 99.0,
                "longitude": 80.22,
                "location_source": "MAP_PIN",
            },
        )
        assert bad_coord.status_code == 422
    finally:
        main_module.app.dependency_overrides.clear()
