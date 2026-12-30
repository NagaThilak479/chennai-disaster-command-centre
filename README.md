# Chennai Disaster Command Centre

A satellite-assisted disaster detection, geospatial intelligence, and multi-agent emergency response platform for the **Chennai Metropolitan Area (CMA)**, with special focus on protecting **schools and colleges**.

> **Important honesty note:** This repository contains a working local prototype with verified offline backend (`57/57` pytest) and frontend (`16/16` unit) tests. Live third-party satellite feeds, OSRM external routing, live field GPS devices, and production deployment hardening have **not** been end-to-end verified in this environment — see [Implementation Status & Limitations](#15-implementation-status--limitations).

---

## 1. Problem Statement

During urban floods, cyclones, heavy rainfall, and structural fires in Chennai, emergency responders face fragmented citizen reports, outdated infrastructure awareness, flooded/blocked road corridors, and high exposure around schools, colleges, and hospitals. Command staff need a unified workspace that links citizen reporting, geospatial vulnerability, hazard intelligence, dispatch planning, routing, and live tracking while remaining transparent about what is verified, simulated, or estimated.

## 2. Key Features

- **Six-Agent Emergency Response Pipeline** (`backend/app/agents/`) — sequential orchestrated pipeline returning `OK`, `DEGRADED`, or `FAILED` per agent with failure isolation and diagnostics.
- **Citizen Emergency Portal (`/`)** — pin/GPS reporting, category & urgency selection, photo upload, AI triage summary, reference + PIN tracking, live map, and public Chennai response plan (no officer identities exposed).
- **Officer Command Centre (`/officer`)** — authenticated portal with incident lifecycle, Six-Agent view, Troops & Units roster, Schools & Colleges vulnerability drills, Satellite & Disaster Intelligence, Disaster Simulation Lab, Evacuation Planner, Assembly Points, Student Accountability, and System Diagnostics.
- **Geographic Infrastructure Database** — 17 CMA GeoJSON layers (schools, hospitals, public venues, industrial utilities, government buildings, roads, waterbodies, drainage, wards, zones, shelters, fire & police stations, transport hubs, parks, localities).
- **Satellite & Earth Observation Intelligence** — integration code for NASA GIBS, RainViewer, NASA EONET, optional NASA FIRMS, Copernicus EMS, GDACS, and Open-Meteo with explicit epistemic labels separating satellite signals, citizen reports, official EMS activations, and advisory model estimates.
- **Real-Time Tracking & WebSockets** — `/ws/command` bidirectional WebSocket stream with polling fallback, Chennai OSM A* offline routing, and optional OSRM road routing.
- **Disaster Simulation Lab** — controlled demo scenarios (Urban Flood, Flash Flood, Fire, Cyclone, Multi-Hazard) and simulated sensor gauges for training/demos.

## 3. System Architecture

```mermaid
flowchart LR
    Citizen["Citizen Portal (React 19 + Leaflet)"] --> API["FastAPI Backend"]
    Officer["Officer Portal (React 19 + Leaflet)"] --> API
    API --> WS["WebSocket (/ws/command)"]
    API --> Orch["6-Agent Orchestrator"]
    Orch --> DB[("SQLite + 17 CMA GIS Layers")]
    Orch --> Graph["Offline OSM Road Graph (A*)"]
    API --> Sat["Satellite Intel & Alerts"]
    Sat --> Ext["External APIs (Optional / Internet)"]
    API --> Sim["Sensor Simulator & Simulation Lab"]
```

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy, SQLite, Pydantic, httpx, Uvicorn, Pytest |
| **Frontend** | React 19, Vite 8, Tailwind CSS v4, Leaflet / React-Leaflet, Axios, Lucide icons, Node built-in test runner |
| **Geospatial & Routing** | Processed WGS84 GeoJSON (TNGIS + OpenStreetMap + DataMeet), local A* road graph, optional OSRM fallback |
| **External Data Clients** | Open-Meteo, USGS, NASA GIBS/EONET/FIRMS (key required), RainViewer, Copernicus EMS, GDACS |

## 5. Backend Installation & Startup

Requires **Python 3.11+**.

**Windows PowerShell:**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Linux / macOS:**
```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On first startup (`app/main.py` lifespan), the backend automatically:
1. Creates SQLite tables (`Base.metadata.create_all`) and applies incremental column/index migrations.
2. Imports the processed CMA GIS GeoJSON layers from `backend/data/processed/` if `chennai_schools` is empty.
3. Seeds initial sample response units, equipment stock, demo officer accounts, and reference data.
4. Loads the offline Chennai road graph into memory.

Interactive API docs: `http://127.0.0.1:8000/docs`

## 6. Frontend Installation & Startup

Requires **Node 20+**.

```bash
cd frontend
npm install
cp .env.example .env          # Windows: Copy-Item .env.example .env
npm run dev
```

- Citizen Portal: `http://localhost:5173/`
- Officer Portal: `http://localhost:5173/officer`
- Demo officer login (change defaults before real use): badge **`GCC-EOC-101`**, PIN **`Officer@2026`** (also `GCC-Z10-201`, `EDU-CHN-301`).

## 7. Environment Variable Configuration

Copy `backend/.env.example` → `backend/.env` and `frontend/.env.example` → `frontend/.env`. Never commit `.env` files.

### Backend (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./disaster_command.db` | SQLite connection string (resolved relative to `backend/`) |
| `OFFICER_AUTH_SECRET` | dev placeholder | **Must change before any real deployment** |
| `DEFAULT_OFFICER_PIN` | `Officer@2026` | **Must change before any real deployment** |
| `COMMAND_API_KEY` | empty | Optional extra API key guard for non-health endpoints |
| `GEMINI_API_KEY` | empty | Optional legacy placeholder (not required by the 6-agent pipeline) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `LOG_LEVEL` | `INFO` | Backend logging level |
| `ENABLE_EXTERNAL_DATA` | `true` | Enables Open-Meteo / USGS network fetches (`false` = offline fallback) |
| `ENABLE_OSRM` | `false` | Optional external OSRM routing fallback (`OSRM_BASE_URL`, `OSRM_TIMEOUT_SECONDS`, `OSRM_CACHE_TTL_SECONDS`) |
| `NASA_FIRMS_MAP_KEY` | empty | Optional server-side NASA FIRMS VIIRS/MODIS thermal hotspot key |
| `SATELLITE_CACHE_TTL_SECONDS` | `300` | Cache TTL for satellite feed responses |
| `SATELLITE_TIMEOUT_SECONDS` | `6.0` | Timeout for external satellite requests |
| `ENABLE_SENSOR_SIMULATION` | `true` | Enables simulated background gauge readings |
| `EW_*` | see `.env.example` | Optional early-warning threshold overrides |

### Frontend (`frontend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `/api` | API base URL (proxied to `127.0.0.1:8000` by Vite in dev) |
| `VITE_WS_URL` | optional | WebSocket URL override (defaults to `/ws/command` proxy) |
| `VITE_API_KEY` | empty | Optional; only needed if `COMMAND_API_KEY` is set on the backend |

## 8. Satellite Data Integrations

Implemented in `backend/app/services/satellite_intel.py`, `backend/app/services/satellite_alerts.py`, and `backend/app/routers/satellite.py` (officer-only endpoints under `/api/v1/satellite/`):

- **NASA GIBS WMTS** (`WMTSCapabilities.xml` & imagery layer catalog)
- **EOX Sentinel-2 Cloudless 2024** basemap tiles
- **RainViewer** radar weather-map tiles
- **NASA EONET v3** events feed
- **NASA FIRMS** thermal hotspots (requires `NASA_FIRMS_MAP_KEY`)
- **Copernicus EMS** activations feed
- **GDACS** global disaster alerts search API
- **Open-Meteo** weather, rainfall, flood, and elevation endpoints

Alerts ingested by `/api/v1/satellite/alerts/scan` are stored separately from citizen reports and demo simulations and require officer verification (`VERIFY`, `ACKNOWLEDGE`, `DISMISS`) before escalating to an incident.

## 9. Disaster Detection & Six-Agent Workflow

Code: `backend/app/agents/`

| # | Agent | Responsibility |
|---|---|---|
| 1 | **Disaster Intel** (`intel_agent.py`) | Hazard classification, GCC zone/ward lookup, nearby schools/hospitals/venues, flood-prone localities, corroboration within 1.5 km / 24 h, weather & time context |
| 2 | **Risk Scoring** (`risk_agent.py`) | Transparent 0–100 score across 8 factors (`>=80` CRITICAL, `>=60` HIGH, `>=35` MEDIUM) using Chennai historical disaster records |
| 3 | **Planning & Troop Assignment** (`planning_agent.py`) | Hazard × severity resource matrix, nearest available unit dispatch, specialist preferences (boats, HAZMAT, USAR, paediatric ambulances), shortfall flagging |
| 4 | **Pathway** (`pathway_agent.py`) | Offline A* shortest path on `roads.geojson` with blocked-road avoidance, soft flood avoidance, evacuation routes, and optional OSRM fallback |
| 5 | **ETA** (`eta_agent.py`) | Mobilisation + road-class travel time × Chennai IST traffic factor ÷ rain factor (optional live OSRM duration during dispatch) |
| 6 | **Clearance Time** (`clearance_agent.py`) | Arrival + workload ÷ deployed capacity with phases, bottlenecks, confidence, and caveats |

Orchestrator: `backend/app/agents/coordination_agent.py`.

## 10. Citizen Emergency Reporting

- Submit complaints from `/` with map pin or browser GPS, category, urgency, description, and optional photo attachments (stored locally under `backend/uploads/`, excluded from Git).
- Returns instant triage summary, reference code, and tracking PIN.
- Track status timeline, responder route map, agency response summary, estimated first-help ETA, clearance estimate, and safety guidance without exposing officer identities.

## 11. Officer Portal

Authenticated via officer JWT/token (`require_officer`):
- Verify/reject complaints (verification creates an incident and runs dispatch).
- Inspect, re-run, re-plan, or re-route the Six-Agent Pipeline (e.g., around blocked roads).
- Manage Troops & Units (assign, release, on/off duty) and Equipment stock.
- Run **Schools & Colleges** what-if preparedness drills without real dispatch.
- Review **Satellite Alerts**, **Simulation Lab**, **Evacuation Planner**, **Assembly Points**, **Student Accountability**, and **System Diagnostics**.

## 12. Geographic Infrastructure Database

The runtime SQLite database (`backend/disaster_command.db`) is gitignored and built automatically from `backend/data/processed/` on startup (or via `backend/scripts/import_data.py`).

Counts recorded in `backend/data/metadata/import_report.json`:

| Layer | Total | GCC | Outer CMA | Status |
|---|---:|---:|---:|---|
| `schools` | 7,350 | 3,250 | 4,100 | `IMPORTED` |
| `public_gathering_venues` | 3,142 | 2,238 | 904 | `IMPORTED` |
| `hospitals` | 2,944 | 1,430 | 1,514 | `IMPORTED` |
| `industrial_utilities` | 2,574 | 613 | 1,961 | `IMPORTED` |
| `government_buildings` | 2,009 | 811 | 1,198 | `IMPORTED` |
| `roads` | 1,349 | 1,341 | 8 | `IMPORTED` |
| `waterbodies` | 711 | 544 | 167 | `IMPORTED` |
| `localities` | 638 | 559 | 79 | `IMPORTED` |
| `transport_hubs` | 586 | 343 | 243 | `IMPORTED` |
| `parks` | 542 | 495 | 47 | `IMPORTED` |
| `drainage` | 337 | 261 | 76 | `IMPORTED` |
| `police_stations` | 321 | 209 | 112 | `IMPORTED` |
| `wards` | 201 | 201 | 0 | `IMPORTED` |
| `shelters` | 200 | 144 | 56 | `IMPORTED` |
| `fire_stations` | 84 | 52 | 32 | `IMPORTED` |
| `zones` | 16 | 15 | 1 | `IMPORTED` |
| `flood_zones` | 0 | 0 | 0 | `EMPTY_NO_OFFICIAL_DATA` |

> **Excluded large raw file:** `backend/data/raw/tngis_cma/tngis_industry_cad.json` (`94.79 MB`) is excluded via `.gitignore`. Normal DB setup and `scripts/import_data.py` do **not** require it because they load the pre-built `backend/data/processed/industrial_utilities.geojson` (`4.18 MB`). Running `backend/scripts/build_cma_infrastructure.py` downloads it from TNGIS WFS if missing.

Historical disaster CSV: `backend/data/chennai/chennai_disaster_history.csv` (generated from `data/public_emdat_project.csv` + curated Chennai events via `backend/scripts/build_chennai_history.py`).

## 13. Live Tracking & Demo Simulation

- **Live tracking:** implemented via WebSocket (`/ws/command` in `backend/app/routers/realtime.py`), frontend hook (`useCommandWebSocket.js`), polling fallback, and Leaflet vehicle heading/route interpolation (`frontend/src/utils/tracking.js`, `vehicleTracking.js`). During demo runs, vehicle coordinates are simulated along routes.
- **Demo simulation:** `backend/app/services/disaster_simulation_engine.py`, `backend/app/routers/simulation_lab.py`, and `backend/app/services/sensor_simulator.py` provide simulated Urban Flood, Flash Flood, Fire, Cyclone, and Multi-Hazard scenarios plus simulated gauge readings.

## 14. Testing Instructions

**Backend (offline & deterministic via `backend/tests/conftest.py`):**
```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q
```
Verified result: **`57 passed, 1 warning in 49.00s`** (`StarletteDeprecationWarning` for `httpx` vs `httpx2` in `TestClient`).

**Frontend:**
```powershell
cd frontend
npm test
npm run build
```
Verified unit test result: **`16 pass, 0 fail`**.

## 15. Implementation Status & Limitations

| Area | Status | Notes |
|---|---|---|
| Six-agent pipeline, API & offline road graph | Implemented & unit/API tested | Verified offline with `pytest` (`57 passed`) |
| Citizen Portal, Officer Portal, Auth & RBAC | Implemented & API tested | Change `OFFICER_AUTH_SECRET` and `DEFAULT_OFFICER_PIN` before real deployment |
| CMA GIS processed datasets (16 populated layers) | Committed & validated | `flood_zones` intentionally empty (`EMPTY_NO_OFFICIAL_DATA`); OSM/TNGIS data requires official field verification |
| Frontend tracking, heading, legend & epistemic helpers | Implemented & unit tested | Verified with `node --test` (`16/16`) |
| Live third-party satellite feeds (GIBS, RainViewer, EONET, FIRMS, Copernicus, GDACS, Open-Meteo) | Integration code implemented — **not live-verified in this session** | Disabled in offline test suite; `NASA_FIRMS_MAP_KEY` required for FIRMS thermal hotspots |
| External OSRM routing | Optional integration — **not live-verified in this session** | Disabled by default (`ENABLE_OSRM=false`); offline A* road graph used by default |
| Live field GPS hardware & physical sensor network | Simulated / not connected | Sensor gauges and demo dispatch vehicles are **simulated**, not real IoT hardware |
| Production hardening (TLS, secret management, PostgreSQL/PostGIS, persistent object storage) | Planned / not included | Current stack uses local SQLite and local filesystem photo uploads |
| Presentation generator scripts (`build_*.py`, `generate_*.py`) | Included at repo root | Standalone slide-generation utilities (not part of the runtime web app) |

## 16. Data Attribution & Safety

- OpenStreetMap data is © OpenStreetMap contributors (ODbL); community-mapped and not officially certified.
- Flood-prone locality lists and response unit rosters are curated/illustrative reference data, not official GCC operational records.
- ETAs and clearance times are planning estimates only.
