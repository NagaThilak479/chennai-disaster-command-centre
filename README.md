# Chennai Disaster Command Centre — Schools & Colleges

A multi-agent disaster response system focused entirely on **Chennai** (Greater Chennai Corporation + metro area), built to protect **schools and colleges**. Citizens report an emergency; six agents work out what is happening, how serious it is, which troops to send, which roads to take, when they arrive, and when the site will be clear. Officers see, override and debug everything.

**Stack:** FastAPI · SQLAlchemy · SQLite · React 19 · Vite · Tailwind · Leaflet

---

## 1. The six agents

The **Command Orchestrator** runs them in order. Each one returns `OK`, `DEGRADED` or `FAILED`; a failure is isolated, so the rest of the pipeline keeps running and the failure shows up in Diagnostics.

| # | Agent | What it does | Chennai data used |
|---|-------|--------------|-------------------|
| 1 | **Disaster Intel** | Classifies the hazard, resolves zone/ward, finds nearby schools/colleges/hospitals/critical venues, flood-prone localities, nearest fire/police/shelters, other reports within 1.5 km in the last 24 h, live rainfall, time of day / school hours / monsoon phase | GCC zones (15 + 1 CMA) & 201 wards, 7,350 schools/colleges, 2,944 hospitals/clinics, 3,142 public gathering venues, 2,009 government buildings, 586 transport hubs, 2,574 industrial/utility sites, 29 flood-prone localities, simulated/Open-Meteo weather |
| 2 | **Risk Scoring** | Transparent 0–100 score from 8 explained factors (hazard, people exposed, schools & colleges, location vulnerability, live conditions, escalation cues, corroboration, Chennai history). ≥80 CRITICAL · ≥60 HIGH · ≥35 MEDIUM | Chennai disaster history (EM-DAT rows for Chennai/metro districts + 2015 floods, Vardah, Nivar, Michaung, Fengal …) |
| 3 | **Planning & Troop Assignment** | Hazard × severity requirement matrix → picks the nearest *available* units per agency, prefers specialists (boats, HAZMAT, USAR, paediatric ambulances for schools), draws equipment from stock, flags shortfalls / mutual aid, writes an action plan | Sample responder roster: TNFRS, 108 EMRI, Greater Chennai Police, GCC storm-water & tree crews, TANGEDCO, SDRF, NDRF |
| 4 | **Pathway** | A* shortest path on the Chennai OSM road graph, treats officer-reported blocked roads as near-impassable, softly avoids flood-prone localities for water hazards, adds casualty-transfer and evacuation-to-shelter routes (with optional OSRM driving-route fallback) | `backend/data/processed/roads.geojson` (offline — no internet needed) |
| 5 | **ETA** | Mobilisation + Σ(road km ÷ road-class speed) × Chennai hour-of-day traffic factor ÷ rain factor, with emergency priority; per-unit ranges and live OSRM road ETA during active GPS dispatch | Chennai traffic profile (IST, weekday/weekend) & OSRM driving durations |
| 6 | **Clearance Time** | Arrival + workload ÷ deployed capacity: dewatering volume ÷ pump rate, trees ÷ crews, fire knock-down by tender count, collapse search by teams … Reports phases, bottleneck, a what-if, confidence and caveats | Typical inundation depth per locality |

Agent code: `backend/app/agents/` (`intel_agent.py`, `risk_agent.py`, `planning_agent.py`, `pathway_agent.py`, `eta_agent.py`, `clearance_agent.py`, orchestrator in `coordination_agent.py`).

## 2. Two interfaces

**Citizen portal** (`http://localhost:5173/`)
- Raise a complaint: map pin or GPS, category, urgency, photos. Instant AI triage shows the priority and GCC zone.
- Track it with the reference + PIN: status timeline, live responder map, and the **Chennai response plan** (agencies coming, first-help ETA, expected clearance time, "what you should do now" advice). No officer identities are shown.

**Officer command centre** (`http://localhost:5173/officer`)
- **Six-Agent Pipeline:** per-incident agent cards, risk breakdown, units + ETAs, route map, clearance phases; re-run, re-plan, or re-route around a blocked road
- **Troops & Units:** every unit by agency, status and distance to the incident; assign, release, mark on/off duty
- **Schools & Colleges:** vulnerability ranking; a what-if drill runs all six agents for any institution without dispatching anyone
- **System Diagnostics:** database/GIS/road-graph/dataset checks, a live self-test of all six agents, data-integrity problems (stuck units, double bookings, negative stock …) with one-click **Repair**, plus recent agent failures (with traceback) and backend errors
- Plus: complaint verification (verifying creates an incident and auto-dispatches), incident lifecycle, scenario simulation (road block, hazard spread, trapped people, unit breakdown, heavy rain on the Chennai gauges), live map, evacuation planner, assembly points, student head-count.

Demo login: **badge `GCC-EOC-101`, PIN `Officer@2026`** (also `GCC-Z10-201`, `EDU-CHN-301`). Change `DEFAULT_OFFICER_PIN` and `OFFICER_AUTH_SECRET` before any real use.

## 3. Setup & Running Locally

Requires **Python 3.11+** and **Node 20+**.

### Backend

```bash
cd backend
python -m venv .venv
# Linux/macOS:
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On Windows PowerShell:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On first startup (`app/main.py` lifespan), the backend automatically:
1. Creates all SQLite tables (`Base.metadata.create_all`) and applies missing column/index migrations (`_ensure_sqlite_migrations`).
2. Runs `scripts/import_data.py:import_all()` if `chennai_schools` is empty (`_ensure_chennai_gis_imported`), loading the 17 GeoJSON layers from `backend/data/processed/`.
3. Seeds initial response units, equipment stock, demo officer accounts, and reference data (`seed_initial_data`).
4. Loads the Chennai road graph into memory (`get_road_graph`).

API docs: `http://127.0.0.1:8000/docs`

### Frontend

```bash
cd frontend
npm install
cp .env.example .env          # Windows: Copy-Item .env.example .env
npm run dev
```

Quick demo: log in as an officer → *Satellite & Disaster Intelligence / Simulation Lab* → **Simulate a Demo** (Urban Flood, Flash Flood, Fire, Cyclone, or Multi-Hazard) or inspect **Six-Agent Pipeline**.

### Verification Checks

```bash
cd backend && .venv/bin/python -m pytest -q        # 57 tests (Windows: .venv\Scripts\python -m pytest -q)
cd frontend && npm test && npx eslint src && npm run build   # 16 unit tests + lint + production bundle
```

---

## 4. Database Setup & Rebuild

The SQLite database (`backend/disaster_command.db`) is excluded from git (`.gitignore`) and is built automatically on first backend startup from the committed datasets in `backend/data/processed/` and `backend/data/chennai/`.

### Option A — Rebuild SQLite DB from existing processed GeoJSONs (fast, offline)

```bash
cd backend
# Remove old local database files if doing a clean reset
rm -f disaster_command.db disaster_command.db-wal disaster_command.db-shm

# Option 1: Let FastAPI startup create tables, import all 17 GIS layers, and seed initial operational data:
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Option 2: Run the idempotent GIS importer standalone (supports --layers comma-separated subset):
.venv/bin/python scripts/import_data.py
```

Current imported CMA GIS layer counts recorded in `backend/data/metadata/import_report.json`:
- `schools` (schools, colleges, universities, polytechnics): **7,350** (`3,250` GCC + `4,100` outer CMA)
- `hospitals`: **2,944** (`1,430` GCC + `1,514` outer CMA)
- `public_gathering_venues` (malls, cinemas, stadiums, auditoriums, venues): **3,142**
- `industrial_utilities`: **2,574** · `government_buildings`: **2,009** · `roads`: **1,349**
- `waterbodies`: **711** · `localities`: **638** · `transport_hubs`: **586** · `parks`: **542**
- `drainage`: **337** · `police_stations`: **321** · `wards`: **201** · `shelters`: **200** · `fire_stations`: **84** · `zones`: **16**

### Option B — Full ETL rebuild from upstream raw & source data

Run these scripts from `backend/` when regenerating processed datasets:

```bash
cd backend
# 1. Optional: rebuild historical disaster CSV from ../data/public_emdat_project.csv + curated events
.venv/bin/python scripts/build_chennai_history.py

# 2. Optional: download & standardize GCC/OSM base layers (DataMeet + Overpass; accepts --bbox, --layers, --force)
.venv/bin/python scripts/download_data.py
.venv/bin/python scripts/process_data.py

# 3. Rebuild full CMA multi-source GIS GeoJSONs (TNGIS WFS + OSM Overpass deduplication & audit report)
#    Add --force-download to re-fetch upstream raw files instead of using backend/data/raw/ cache
.venv/bin/python scripts/build_cma_infrastructure.py
```

> **Note on `tngis_industry_cad.json`:** `backend/data/raw/tngis_cma/tngis_industry_cad.json` (`94.79 MB`) is excluded via `.gitignore`. Normal SQLite database setup and `scripts/import_data.py` work completely without it because they load the pre-built `backend/data/processed/industrial_utilities.geojson` (`4.18 MB`). If you run `scripts/build_cma_infrastructure.py` without that local raw file, it automatically re-downloads `generic_viewer:industry_cad_matched` from TNGIS WFS (`https://tngis.tn.gov.in/tngismaps/ows`).

# 4. Validate processed WGS84 GeoJSONs before importing
.venv/bin/python scripts/validate_data.py

# 5. Re-import validated layers into SQLite and generate backend/data/metadata/import_report.json
.venv/bin/python scripts/import_data.py
```

---

## 5. Configuration (`backend/.env` and `frontend/.env`)

**Backend (`backend/.env` copied from `backend/.env.example`):**

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./disaster_command.db` | SQLite connection URL (relative paths resolve against `backend/`) |
| `ENABLE_EXTERNAL_DATA` | `true` | Open-Meteo weather/flood/elevation & USGS fetches; with `false` (or offline) Intel uses simulated Chennai gauges |
| `ENABLE_OSRM` | `false` | Public OSRM routing (`OSRM_BASE_URL`, `OSRM_TIMEOUT_SECONDS`, `OSRM_CACHE_TTL_SECONDS`) |
| `NASA_FIRMS_MAP_KEY` | empty | Optional server-side NASA FIRMS VIIRS/MODIS API key for live thermal hotspot ingestion |
| `OFFICER_AUTH_SECRET` / `DEFAULT_OFFICER_PIN` | dev values | **Change both for deployment**; Diagnostics warns while the default secret is in use |
| `COMMAND_API_KEY` | empty | Optional extra `X-API-Key` / Bearer guard on all non-health API endpoints |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `ENABLE_SENSOR_SIMULATION` | `true` | Background simulated gauge readings (`SENSOR_SIM_INTERVAL_SECONDS`, `SENSOR_ML_COOLDOWN_SECONDS`) |

**Frontend (`frontend/.env` copied from `frontend/.env.example`):**

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | `/api` | Backend API base path proxied by Vite in dev or set for production builds |
| `VITE_API_KEY` | empty | Must match `COMMAND_API_KEY` only if optional API-key enforcement is enabled |

All incident, troop, resource, demo, institution and diagnostics endpoints require an officer token. Only complaint submission/tracking and public emergency info are open.

## 6. Data and honesty notes

- **Road graph, schools/colleges, hospitals, fire & police stations, shelters, water bodies:** OpenStreetMap (ODbL), community-mapped and not officially verified.
- **Flood-prone localities:** curated from public reporting of the 2015 / 2021 / 2023 floods, with approximate centroids. This is not the official GCC flood map.
- **Response units:** a *sample roster*. Agency names and most base locations are real (fire stations, police stations and govt hospitals from OSM; GCC zone offices approximate), but unit counts, crew sizes and equipment stock are illustrative.
- **Sensors** are simulated. **ETA and clearance** are planning estimates; officers should update them from the field.
- **Disaster history:** `backend/data/chennai/chennai_disaster_history.csv`, built by `backend/scripts/build_chennai_history.py` from `data/public_emdat_project.csv` plus curated recent events.

## 7. What changed from the original project

- Everything is now Chennai-specific. Bengaluru coordinates/defaults are gone; units, gauges, the demo school and the scenarios are all in Chennai.
- The old 5 generic agents and the EM-DAT Random-Forest ML (53 MB of models that no longer loaded) were replaced by the six agents above. scikit-learn, pandas and Gemini are no longer dependencies.
- Bugs fixed:
  - `geography.py` had an indentation error that stopped the backend from starting.
  - Incident, team, resource and demo write endpoints had no authentication.
  - Eager-loading created a cartesian-product query, so incident pages froze after a few re-plans.
  - "Other" category reports ignored the description.
  - Optional GIS fields were dropped for non-ORM rows.
  - The officer login form pre-filled a badge that didn't exist.
  - Responders standing at the site never showed as "arrived".
  - Officer API calls from the UI didn't send the auth token. An expired session now returns to the login screen.
