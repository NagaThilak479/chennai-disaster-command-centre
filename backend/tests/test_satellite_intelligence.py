"""Tests for Officer Portal real report coordinates & Satellite-Assisted Disaster Intelligence."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app import config
from app.database import Base, get_db
from app.models_chennai import (
    ChennaiFireStation,
    ChennaiHospital,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiWaterbody,
)
from app.seed import seed_initial_data
from app.services.satellite_intel import (
    clear_satellite_cache,
    parse_firms_csv,
    parse_gibs_capabilities_xml,
)

SAMPLE_GIBS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Capabilities xmlns="http://www.opengis.net/wmts/1.0" xmlns:ows="http://www.opengis.net/ows/1.1">
  <Contents>
    <Layer>
      <ows:Identifier>OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1</ows:Identifier>
      <Dimension>
        <ows:Identifier>time</ows:Identifier>
        <Default>2026-12-11</Default>
      </Dimension>
      <TileMatrixSetLink>
        <TileMatrixSet>GoogleMapsCompatible_Level12</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>MODIS_Combined_Flood_3-Day</ows:Identifier>
      <Dimension>
        <ows:Identifier>time</ows:Identifier>
        <Default>2026-12-12</Default>
      </Dimension>
      <TileMatrixSetLink>
        <TileMatrixSet>GoogleMapsCompatible_Level9</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>VIIRS_NOAA20_CorrectedReflectance_TrueColor</ows:Identifier>
      <Dimension>
        <ows:Identifier>time</ows:Identifier>
        <Default>2026-12-12</Default>
      </Dimension>
      <TileMatrixSetLink>
        <TileMatrixSet>GoogleMapsCompatible_Level9</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>MODIS_Terra_CorrectedReflectance_TrueColor</ows:Identifier>
      <Dimension>
        <ows:Identifier>time</ows:Identifier>
        <Default>2026-12-02</Default>
      </Dimension>
      <TileMatrixSetLink>
        <TileMatrixSet>GoogleMapsCompatible_Level9</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>IMERG_Precipitation_Rate_30min</ows:Identifier>
      <Dimension>
        <ows:Identifier>time</ows:Identifier>
        <Default>2026-12-11T23:30:00Z</Default>
      </Dimension>
      <TileMatrixSetLink>
        <TileMatrixSet>GoogleMapsCompatible_Level6</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
  </Contents>
</Capabilities>
"""

SAMPLE_FIRMS_CSV = """latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight
13.0650,80.2350,331.4,0.4,0.4,2026-12-12,0745,N,VIIRS,nominal,2.0NRT,298.1,6.2,D
13.06501,80.23501,329.0,0.4,0.4,2026-12-12,0745,N,VIIRS,nominal,2.0NRT,297.0,8.9,D
"""


def _make_isolated_client(tmp_path: Path):
    clear_satellite_cache()
    db_file = tmp_path / "test_sat_intel.db"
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
                ChennaiHospital(
                    geo_id="node/sat_hosp1",
                    name="Royapettah Govt Hospital",
                    address="West Cott Rd, Royapettah",
                    latitude=13.0542,
                    longitude=80.2640,
                    zone="Teynampet",
                    boundary_scope="GCC",
                    category="hospital",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiFireStation(
                    geo_id="node/sat_fire1",
                    name="Teynampet Fire & Rescue Station",
                    address="Anna Salai, Chennai",
                    latitude=13.0445,
                    longitude=80.2512,
                    zone="Teynampet",
                    boundary_scope="GCC",
                    category="fire_station",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiSchool(
                    geo_id="node/sat_sch1",
                    name="Loyola College Campus",
                    address="Nungambakkam",
                    latitude=13.0618,
                    longitude=80.2337,
                    zone="Kodambakkam",
                    boundary_scope="GCC",
                    category="college",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiShelter(
                    geo_id="node/sat_sh1",
                    name="Nungambakkam Relief Center",
                    address="Valluvar Kottam High Rd",
                    latitude=13.0558,
                    longitude=80.2419,
                    zone="Kodambakkam",
                    boundary_scope="GCC",
                    category="shelter",
                    geometry_type="Point",
                    source="OpenStreetMap",
                    license="ODbL 1.0",
                    data_classification="REAL_DATA",
                    verification_status="COMMUNITY_MAPPED_UNVERIFIED",
                ),
                ChennaiWaterbody(
                    geo_id="node/sat_wb1",
                    name="Chetpet Eco Lake",
                    address="Chetpet",
                    latitude=13.0714,
                    longitude=80.2408,
                    zone="Teynampet",
                    boundary_scope="GCC",
                    category="water",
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


def _officer_headers(client: TestClient) -> dict:
    res = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_satellite_unit_parsers_gibs_and_firms():
    caps = parse_gibs_capabilities_xml(SAMPLE_GIBS_XML)
    assert caps["OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1"]["default_time"] == "2026-12-11"
    assert caps["MODIS_Combined_Flood_3-Day"]["default_time"] == "2026-12-12"
    assert caps["VIIRS_NOAA20_CorrectedReflectance_TrueColor"]["default_time"] == "2026-12-12"
    assert caps["MODIS_Terra_CorrectedReflectance_TrueColor"]["default_time"] == "2026-12-02"
    assert caps["IMERG_Precipitation_Rate_30min"]["default_time"] == "2026-12-11T23:30:00Z"

    hotspots = parse_firms_csv(SAMPLE_FIRMS_CSV, 13.0618, 80.2337)
    assert len(hotspots) == 1  # Co-located rows deduplicated, keeping higher FRP
    assert hotspots[0]["frp_mw"] == 8.9
    assert hotspots[0]["observation_time"] == "2026-12-12T07:45:00Z"
    assert hotspots[0]["is_verified_emergency"] is False
    assert hotspots[0]["distance_km"] < 1.0


def test_satellite_endpoints_require_officer_auth_and_validate_coords(tmp_path):
    client = _make_isolated_client(tmp_path)
    try:
        assert client.get("/api/v1/satellite/overview?lat=13.06&lng=80.23").status_code == 401
        assert client.get("/api/v1/complaints/CMP-2026-000001/satellite-intelligence").status_code == 401

        headers = _officer_headers(client)
        bad = client.get("/api/v1/satellite/overview?lat=199&lng=80.23", headers=headers)
        assert bad.status_code == 422
    finally:
        main_module.app.dependency_overrides.clear()


def test_complaint_satellite_intel_preserves_real_locations_and_freshness(tmp_path, monkeypatch):
    client = _make_isolated_client(tmp_path)
    try:
        # Submit real citizen report via SEARCH at Loyola College (distinct from any demo school)
        sub = client.post(
            "/api/v1/complaints",
            json={
                "disaster_category": "Urban Flood",
                "description": "Severe knee-deep flooding near Sterling Road entrance.",
                "urgency": "HIGH",
                "location_label": "Sterling Road Main Gate",
                "place_name": "Loyola College, Nungambakkam",
                "formatted_address": "Sterling Road, Nungambakkam, Chennai 600034",
                "latitude": 13.0618,
                "longitude": 80.2337,
                "location_source": "SEARCH",
                "reporter_name": "Citizen Arun",
                "reporter_contact": "9840012345",
            },
        )
        assert sub.status_code == 200
        ref = sub.json()["complaint_ref"]
        headers = _officer_headers(client)

        monkeypatch.setattr(config, "ENABLE_EXTERNAL_DATA", True)
        monkeypatch.setattr(config, "NASA_FIRMS_MAP_KEY", "")

        def _fake_http_get(url, *args, **kwargs):
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            if "WMTSCapabilities" in url:
                resp.text = SAMPLE_GIBS_XML
            elif "rainviewer" in url:
                resp.json.return_value = {
                    "host": "https://tilecache.rainviewer.com",
                    "radar": {"past": [{"time": 1797052200, "path": "/v2/radar/1797052200"}]},
                }
            elif "eonet" in url:
                resp.json.return_value = {
                    "events": [
                        {
                            "id": "EONET_BAY_1",
                            "title": "Bay of Bengal Severe Storm",
                            "categories": [{"title": "Severe Storms"}],
                            "sources": [{"id": "JTWC"}],
                            "geometry": [{"date": "2026-12-12T06:00:00Z", "coordinates": [81.2, 13.1]}],
                            "link": "https://eonet.gsfc.nasa.gov/api/v3/events/EONET_BAY_1",
                        }
                    ]
                }
            elif "copernicus" in url:
                resp.json.return_value = {
                    "results": [
                        {
                            "code": "EMSR901",
                            "name": "Tamil Nadu Coastal Flooding",
                            "category": {"name": "Flood"},
                            "countries": [{"short_name": "IN", "name": "India"}],
                            "centroid": "POINT (80.25 13.05)",
                            "activationTime": "2026-12-12T04:00:00Z",
                            "lastUpdate": "2026-12-12T08:00:00Z",
                            "drmPhase": "Response",
                            "closed": False,
                            "n_aois": 2,
                            "n_products": 3,
                        }
                    ]
                }
            elif "geteventlist" in url:
                resp.json.return_value = {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "geometry": {"type": "Point", "coordinates": [81.0, 12.9]},
                            "properties": {
                                "eventtype": "TC",
                                "eventid": 1001346,
                                "episodeid": 10,
                                "eventname": "TEST-TC",
                                "name": "Tropical Cyclone TEST-TC",
                                "alertlevel": "Orange",
                                "iscurrent": "true",
                                "country": "India",
                                "iso3": "IND",
                                "source": "JTWC",
                                "fromdate": "2026-12-11T00:00:00",
                                "todate": "2026-12-13T00:00:00",
                                "datemodified": "2026-12-12T05:00:00",
                                "severitydata": {"severity": 110.0, "severityunit": "km/h", "severitytext": "110 km/h"},
                                "url": {"geometry": "https://www.gdacs.org/gdacsapi/api/polygons/getgeometry?eventtype=TC&eventid=1001346&episodeid=10"},
                            },
                        }
                    ],
                }
            elif "polygons/getgeometry" in url:
                resp.json.return_value = {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"Class": "Poly_Cones"},
                            "geometry": {"type": "Polygon", "coordinates": [[[80.1, 12.8], [81.2, 12.8], [81.2, 13.4], [80.1, 12.8]]]},
                        },
                        {
                            "type": "Feature",
                            "properties": {"Class": "Line_Line_0"},
                            "geometry": {"type": "LineString", "coordinates": [[81.2, 12.9], [80.5, 13.0]]},
                        },
                    ],
                }
            elif "open-meteo" in url:
                resp.json.return_value = {
                    "hourly": {
                        "time": ["2020-01-01T00:00", "2020-01-02T00:00", "2099-01-01T00:00"],
                        "precipitation": [10.0, 12.5, 22.0],
                        "precipitation_probability": [80, 90, 95],
                        "wind_gusts_10m": [32.0, 48.0, 62.0],
                    }
                }
            else:
                raise RuntimeError(f"Unexpected URL in mock: {url}")
            return resp

        fake_client = MagicMock()
        fake_client.__enter__.return_value = fake_client
        fake_client.get.side_effect = _fake_http_get

        with (
            patch("app.services.satellite_intel.httpx.Client", return_value=fake_client),
            patch(
                "app.services.external_data.external_data_service.get_location_context",
                return_value={
                    "weather": {"temperature_c": 29.4, "precipitation_mm": 12.2, "wind_speed_kmh": 24.0},
                    "flood": {"current_river_discharge_m3s": 88.5},
                    "elevation": {"elevation_m": 8.4},
                },
            ),
        ):
            res = client.get(f"/api/v1/complaints/{ref}/satellite-intelligence", headers=headers)
            assert res.status_code == 200
            body = res.json()

        assert body["coordinates_available"] is True
        assert body["complaint"]["place_name"] == "Loyola College, Nungambakkam"
        assert body["complaint"]["latitude"] == 13.0618
        assert body["complaint"]["longitude"] == 80.2337
        assert body["complaint"]["location_source"] == "SEARCH"

        si = body["satellite_intelligence"]
        assert si["target"]["latitude"] == 13.0618
        assert si["target"]["longitude"] == 80.2337
        assert si["satellite_imagery"]["is_live"] is False
        viirs = next(l for l in si["satellite_imagery"]["layers"] if l["id"] == "VIIRS_NOAA20_CorrectedReflectance_TrueColor")
        assert viirs["latest_observation_date"] == "2026-12-12"
        assert viirs["freshness_tier"] == "NEAR_REAL_TIME_SATELLITE"
        assert viirs["is_live"] is False

        assert si["weather_radar"]["status"] == "AVAILABLE"
        assert si["weather_radar"]["is_live"] is False
        assert si["thermal_hotspots"]["status"] == "KEY_REQUIRED"
        assert si["thermal_hotspots"]["hotspots"] == []
        assert si["natural_hazard_events"]["regional_count"] == 1
        assert si["copernicus_ems"]["has_active_chennai_activation"] is True

        # Nearby Chennai GIS exposure collected around actual incident coords (13.0618, 80.2337)
        assert si["infrastructure_exposure"]["counts"]["schools"] >= 1
        assert si["infrastructure_exposure"]["counts"]["shelters"] >= 1
        assert si["infrastructure_exposure"]["counts"]["waterbodies"] >= 1
        assert si["model_assessment"]["is_official_confirmation"] is False
        assert "NOT AN OFFICIAL DISASTER CONFIRMATION" in si["model_assessment"]["epistemic_label"]

        # Upgraded Basemaps, Sentinel-1 SAR Flood, GDACS Cyclone Cone, 24h Rain & Evidence Panel
        assert [b["id"] for b in si["basemaps"]] == ["natural_sentinel2", "highres_esri", "street_osm"]
        assert si["flood_detection"]["sar_layer"]["id"] == "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1"
        assert si["flood_detection"]["sar_layer"]["selected_observation_date"] == "2026-12-11"
        assert si["flood_detection"]["optical_flood_layer"]["id"] == "MODIS_Combined_Flood_3-Day"
        assert si["cyclone_and_rainfall"]["has_authoritative_cyclone_cone"] is True
        assert si["cyclone_and_rainfall"]["rainfall_accumulation"]["past_24h_precip_mm"] == 22.5
        assert si["cyclone_and_rainfall"]["rainfall_accumulation"]["next_24h_precip_mm"] == 22.0
        assert si["evidence_panel"]["reported_emergency_type"] == "Urban Flood"
        assert si["evidence_panel"]["actual_coordinates"] == {"latitude": 13.0618, "longitude": 80.2337}

        # Historical imagery date switches freshness_tier to HISTORICAL_SATELLITE
        clear_satellite_cache()
        with (
            patch("app.services.satellite_intel.httpx.Client", return_value=fake_client),
            patch("app.services.external_data.external_data_service.get_location_context", return_value={}),
        ):
            hist_res = client.get(
                f"/api/v1/complaints/{ref}/satellite-intelligence?imagery_date=2026-12-05",
                headers=headers,
            )
            assert hist_res.status_code == 200
            hist_viirs = next(
                l
                for l in hist_res.json()["satellite_intelligence"]["satellite_imagery"]["layers"]
                if l["id"] == "VIIRS_NOAA20_CorrectedReflectance_TrueColor"
            )
            assert hist_viirs["selected_observation_date"] == "2026-12-05"
            assert hist_viirs["freshness_tier"] == "HISTORICAL_SATELLITE"
            assert hist_viirs["is_live"] is False

        # Dispatch & live officer GPS keep vehicle separate from emergency pin and populate timeline
        with patch("app.agents.navigation_agent._query_osrm_route", return_value=None):
            disp = client.post(
                f"/api/v1/complaints/{ref}/dispatch",
                headers=headers,
                json={"assigned_unit_label": "Unit Alpha-7", "origin_latitude": 13.04, "origin_longitude": 80.22},
            )
            assert disp.status_code == 200
            loc = client.post(
                f"/api/v1/complaints/{ref}/location",
                headers=headers,
                json={
                    "latitude": 13.05,
                    "longitude": 80.23,
                    "accuracy_m": 9.5,
                    "gps_source": "REAL_BROWSER_GPS",
                    "is_simulated": False,
                },
            )
            assert loc.status_code == 200

        clear_satellite_cache()
        with (
            patch("app.services.satellite_intel.httpx.Client", return_value=fake_client),
            patch("app.services.external_data.external_data_service.get_location_context", return_value={}),
        ):
            after = client.get(f"/api/v1/complaints/{ref}/satellite-intelligence", headers=headers).json()

        track = after["complaint"]["response_track"]
        assert track["destination_latitude"] == 13.0618
        assert track["destination_longitude"] == 80.2337
        assert track["current_latitude"] == 13.05
        assert track["current_longitude"] == 80.23
        timeline_by_key = {s["key"]: s for s in after["operational_timeline"]}
        assert timeline_by_key["EMERGENCY_REPORTED"]["completed"] is True
        assert timeline_by_key["OFFICER_ASSIGNED"]["completed"] is True
        assert timeline_by_key["DISPATCH_INITIATED"]["completed"] is True
        assert timeline_by_key["VEHICLE_GPS_ACTIVE"]["completed"] is True
    finally:
        clear_satellite_cache()
        main_module.app.dependency_overrides.clear()


def test_satellite_provider_failures_do_not_break_officer_endpoint(tmp_path, monkeypatch):
    client = _make_isolated_client(tmp_path)
    try:
        headers = _officer_headers(client)
        monkeypatch.setattr(config, "ENABLE_EXTERNAL_DATA", True)
        monkeypatch.setattr(config, "NASA_FIRMS_MAP_KEY", "SECRET_KEY_SHOULD_NEVER_LEAK")

        failing_client = MagicMock()
        failing_client.__enter__.return_value = failing_client
        failing_client.get.side_effect = RuntimeError("Upstream timeout including SECRET_KEY_SHOULD_NEVER_LEAK")

        with (
            patch("app.services.satellite_intel.httpx.Client", return_value=failing_client),
            patch(
                "app.services.external_data.external_data_service.get_location_context",
                side_effect=RuntimeError("Weather offline"),
            ),
        ):
            res = client.get("/api/v1/satellite/overview?lat=13.0618&lng=80.2337", headers=headers)
            assert res.status_code == 200
            data = res.json()

        assert "SECRET_KEY_SHOULD_NEVER_LEAK" not in res.text
        assert data["satellite_imagery"]["status"] == "UNAVAILABLE"
        assert data["weather_radar"]["status"] == "UNAVAILABLE"
        assert data["thermal_hotspots"]["status"] == "UNAVAILABLE"
        assert data["thermal_hotspots"]["hotspots"] == []
        assert data["natural_hazard_events"]["status"] == "UNAVAILABLE"
        assert data["copernicus_ems"]["status"] == "UNAVAILABLE"
    finally:
        clear_satellite_cache()
        main_module.app.dependency_overrides.clear()
