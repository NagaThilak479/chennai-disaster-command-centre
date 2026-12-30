# SchoolSafe CORS — Implementation Audit (Phase 1)

**Audit Date:** 2026-12-11
**Project Root:** `RMK_Innovate_AI_Disaster_Command_Center_Upgraded/`

---

## 1. Existing Architecture Overview

- **Backend:** FastAPI (`app/main.py`), SQLAlchemy 2.0 + SQLite (`disaster_command.db`, WAL mode + `PRAGMA foreign_keys=ON` in `app/database.py`), Pydantic schemas (`app/schemas.py`), 5 modular AI agents (`app/agents/`), EM-DAT Random Forest ML predictor (`app/ml/`), WebSocket command hub (`app/services/ws_manager.py`), and PBKDF2/HMAC Bearer RBAC (`app/services/auth_service.py`).
- **Frontend:** React 19 + Vite 8 (`frontend/src/`), Leaflet + React-Leaflet (`LiveMap.jsx`, `TileLayerWithFallback.jsx`), dual portals (`CitizenPortal.jsx` and `OfficerCommandCenter.jsx`), unified `#F8FAFC` / `#FFFFFF` / `#0F766E` light design system.
- **Python Environment:** `backend/.venv` (Python 3.11.9, FastAPI, SQLAlchemy, Pandas, NumPy, SciPy, scikit-learn, Requests, Pytest). Notice `geopandas`/`shapely` are not installed; spatial point-in-polygon and GeoJSON handling are implemented with pure Python math.

---

## 2. Existing Operational Functionality (Preserved)

- **Core Tables in `disaster_command.db` (20 existing operational tables):** `incidents`, `rescue_teams`, `resources`, `operators`, `incident_team_assignments`, `incident_resource_allocations`, `routes`, `agent_events`, `sensor_readings`, `risk_assessment_history`, `schools`, `school_buildings`, `assembly_points`, `classroom_accountability`, `evacuation_route_plans`, `cors_reference_stations`, `positioning_readings`, `complaints`, `complaint_status_history`, `complaint_response_tracks`.
- **Existing Routers Registered in `app/main.py`:** `incidents`, `resources`, `demo`, `ml`, `realtime`, `school`, `auth`, `complaints`.
- **Existing Frontend Flows:** Citizen emergency reporting, complaint tracking, Swiggy/Rapido-style live responder tracking (`CitizenLiveTrackingMap.jsx`), Officer authentication & 5-category navigation (`DashboardView`, `ComplaintsView`, `IncidentsView`, `MapView`, `EvacuationPlannerView`, `AssemblyPointsView`, `StudentAccountabilityView`, `ResourcesView`, `ResponseTrackingView`, `AIRiskView`, `AIAgentActivityView`, `SimulationView`, `SchoolConfigView`).

---

## 3. Chennai Geospatial Integration Status (Actual Disk Audit)

### Present on Disk
- **Raw Datasets (`backend/data/raw/`):**
  - `zones/datameet_chennai_zones.geojson` (201,186 bytes)
  - `wards/datameet_chennai_wards.geojson` (608,157 bytes)
  - `cma/datameet_chennai_cma.geojson` (42,452 bytes)
  - `localities/osm_localities_chennai.json` (163,356 bytes)
  - `schools/osm_schools_chennai.json` (172,052 bytes)
  - `roads/osm_roads_chennai.json` (1,055,647 bytes)
  - `hospitals/osm_hospitals_chennai.json` (314,480 bytes)
  - `fire_stations/osm_fire_stations_chennai.json` (8,063 bytes)
  - `police_stations/osm_police_stations_chennai.json` (42,023 bytes)
  - `waterbodies/osm_waterbodies_chennai.json` (1,520,045 bytes)
  - `drainage/osm_drainage_chennai.json` (118,374 bytes)
  - `shelters/osm_shelters_chennai.json` (52,698 bytes)
  - `parks/osm_parks_chennai.json` (176,448 bytes)
  - `osm_flood_tags/osm_osm_flood_tags_chennai.json` (1,643 bytes)
- **Processed Datasets (`backend/data/processed/`):** Standardized WGS84 `.geojson` files for all 14 layers plus empty `flood_zones.geojson` notice.
- **Metadata (`backend/data/metadata/`):** `download_manifest.json`, `processing_manifest.json`, `validation_report.json`, `rejected_and_questionable_records.json`, `import_report.json`, `chennai_data_integration_report.json`/`.md`.
- **SQLite Tables in `disaster_command.db` (13 tables populated earlier):** `chennai_zones` (16), `chennai_wards` (201), `chennai_localities` (638), `chennai_schools` (208), `chennai_roads` (1349), `chennai_hospitals` (687), `chennai_fire_stations` (13), `chennai_police_stations` (102), `chennai_waterbodies` (711), `chennai_drains` (337), `chennai_flood_zones` (0), `chennai_shelters` (164), `chennai_parks` (542).
- **Geography Router & UI Helper Components:** `backend/app/routers/geography.py` (451 lines), `frontend/src/components/map/ChennaiGisOverlay.jsx` (270 lines), `frontend/src/components/map/ChennaiSchoolPreparednessCard.jsx` (134 lines).

### Critical Disconnected, Empty, or Incomplete Files Found on Disk

| File | Actual State on Disk | Impact |
|---|---|---|
| `backend/app/models_chennai.py` | **0 bytes (EMPTY)** | `geography.py` raises `ImportError` on all 13 `Chennai*` ORM models. |
| `backend/app/models.py` | **Missing import** of `models_chennai` | `Base.metadata.create_all` does not know about the 13 `chennai_*` tables on fresh/test DBs. |
| `backend/app/main.py` | **Missing `geography.router`** | All `/api/v1/geography/*` endpoints return `404` on live ASGI app. |
| `backend/app/__init__.py` | 37 bytes (`# AI Disaster Command Center Package`) | Healthy non-empty package initializer (not broken). |
| `backend/tests/test_chennai_geography.py` | **0 bytes (EMPTY)** | Zero automated test coverage for Chennai GIS tables, APIs, bounds, or preparedness. |
| `backend/scripts/generate_integration_report.py` | **0 bytes (EMPTY)** | Integration report cannot be regenerated from live DB & manifests. |
| `backend/scripts/` (`download_data.py`, `process_data.py`, `validate_data.py`, `import_data.py`) | **Older/mismatched versions** on disk vs `data/processed/` schema | `import_data.py` currently imports into `schools` instead of the 13 `chennai_*` tables; `raw/disaster_data/` directory missing; manifests lack standardized `data_type` (`REAL_DATA` / `HISTORICAL_DATA` / `SIMULATED_DATA` / `UNVERIFIED_DATA`) fields. |
| `frontend/src/services/api.js` | **Missing** `/api/v1/geography/*` helper methods | Frontend cannot fetch Chennai GIS layers, CMA boundary, or school preparedness. |
| `frontend/src/components/LiveMap.jsx` | Still defaults to `[12.9716, 77.5946]` (Bengaluru); does **not** import or render `ChennaiGisOverlay` or `ChennaiSchoolPreparednessCard` | Chennai GIS layers, search, zone filters, clustering, and school preparedness UI are disconnected. |
| `backend/app/agents/*.py` | **No Chennai GIS integration** | 5 AI agents do not yet incorporate Chennai zone/ward/road/waterbody/drainage/hospital/fire-station context. |

---

## 4. Missing Dependencies & External Data Access Gaps

- **No missing Python packages** in `backend/.venv` for core ETL/GeoJSON/SQLite work (pure Python + `requests` + `sqlalchemy` + `pydantic`). No GIS binary wheels (`geopandas`) needed.
- **External Official Data Constraints (Preserved Honestly):**
  1. **OpenCity GCC (`data.opencity.in`)**: Automated HTTP requests blocked with `HTTP 403` anti-bot challenge; official flood inundation polygons, GCC SWD maps, and official relief-centre lists remain unavailable automatically.
  2. **UDISE+ (`udiseplus.gov.in` / `kys.udiseplus.gov.in`)**: Public bulk CSV/API unavailable (`ConnectTimeoutError` + portal authentication); verified student enrollment counts remain `NULL` (`UNVERIFIED_DATA`).
  3. **TNSDMA (`tnsdma.tn.gov.in`)**: TLS certificate verification error (`CERTIFICATE_VERIFY_FAILED`) + web-GIS portal access restrictions.

---

## 5. Remediation Sequence (Phases 2–10)

1. Restore & align `backend/app/models_chennai.py` + `models.py` + `backend/scripts/*` (preserving existing `backend/data/raw/` intact while adding `raw/disaster_data/`, standard classification enums, and idempotent 13-table `import_data.py`).
2. Wire & upgrade `backend/app/main.py` and `backend/app/routers/geography.py` (including straight-line vs road travel distance context and `CANDIDATE — REQUIRES SAFETY VERIFICATION` labels).
3. Wire & enhance `frontend/src/services/api.js`, `LiveMap.jsx`, `ChennaiGisOverlay.jsx` (all 12 layers + grid clustering + Chennai `13.04, 80.24` default + GCC vs CMA boundaries + search/zone filters + error/loading/empty states), and `ChennaiSchoolPreparednessCard.jsx`.
4. Build `backend/app/services/chennai_gis_service.py` and connect it cleanly into all 5 agents (`incident_agent.py`, `risk_agent.py`, `resource_agent.py`, `navigation_agent.py`, `coordination_agent.py`) without altering non-Chennai compatibility.
5. Implement comprehensive tests in `backend/tests/test_chennai_geography.py`, run `npm run build`, `npm run lint:eslint`, full `pytest -v`, and regenerate `chennai_data_integration_report.json`/`.md`.
