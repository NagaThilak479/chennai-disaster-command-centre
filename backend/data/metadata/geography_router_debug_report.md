# Targeted Debugging Report — Chennai Geography Router (`backend/app/routers/geography.py`)

---

## 1. Actual Errors & Defects Discovered

1. **Unpaired Nearby Coordinates Silently Ignored:** Supplying `near_lat` without `near_lng` (or vice versa) bypassed nearby filtering silently and returned unfiltered layer records instead of raising HTTP 422.
2. **Incomplete `_parse_bbox()` Validation:** Rejected only `south > north`, `west > east`, and non-numeric strings; allowed `NaN`/`inf` (`float("nan")`) and out-of-range WGS84 values (`|lat| > 90`, `|lng| > 180`), returning misleading empty HTTP 200 results instead of HTTP 422.
3. **Haversine Numerical Domain Risk & Missing Coordinate Guards:** `_haversine_m()` did not clamp `a` to `[0.0, 1.0]` (risking `math.sqrt(1.0 - a)` domain error near antipodal precision boundaries), and nearby distance loops lacked `None`/`isfinite` checks on row coordinates.
4. **Incomplete Feature Serialization (`_serialize_feature()`):** Omitted valid model-specific optional columns (`area_deg2`, `management_type`, `oneway`, `flood_event_year`, `hazard_level`, `capacity`) and did not flag malformed `geometry_json` (`geometry_valid: False`) or validate non-dict GeoJSON payloads.
5. **Direct Unchecked Attribute Filtering in `_query_layer()`:** Accessed `.boundary_scope`, `.name`, `.zone`, `.ward`, `.category`, `.latitude`, `.longitude` directly without verifying column existence on `model_cls` (`_model_has_col()`).
6. **Misleading Boundary Scope Response Metadata:** `_query_layer()` always returned `"operational_boundary": "Greater Chennai Corporation (GCC)"` even when `scope` was `CMA`, `CMA_OUTSIDE_GCC`, or `ALL`, and used `pass` instead of explicit boundary filtering for `CMA`.
7. **Fragile GeoJSON File Loading (`/cma-boundary`, `/flood-zones`, Preparedness):** Unhandled `json.loads()` on `/cma-boundary` would return HTTP 500 on malformed JSON or non-`FeatureCollection` files, and missing GeoJSON files lacked explicit `dataset_status` (`MISSING_FILE` / `INVALID_GEOJSON`).
8. **School Preparedness Coordinate & Query Hardening Gaps:** `get_chennai_school_preparedness()` lacked an explicit HTTP 422 guard for missing/invalid school coordinates, ran an extra `COUNT(*)` on `ChennaiFloodZone` instead of an existence check, and relied on inline `osm_flood_tags` parsing rather than unified validation.
9. **Static Hardcoded Missing Dataset Reporting in `/provenance`:** Returned a static hardcoded `missing_official_datasets` list rather than computing lifecycle status dynamically from live database tables, `data/raw/`, `data/processed/`, and `download_manifest.json`.

---

## 2. Root Causes & Repairs Implemented

| Area | Root Cause | Repair Applied |
|---|---|---|
| Bbox & Nearby Validation | Missing `math.isfinite`, WGS84 range checks, and paired parameter validation | Upgraded `_parse_bbox()`, `_make_layer_params()`, and `_query_layer()` with `_is_valid_lat_lng()` + paired `near_lat`/`near_lng` HTTP 422 enforcement |
| Haversine Accuracy | Unclamped spherical excess factor `a` and unvalidated inputs | Clamped `a = min(1.0, max(0.0, a))` and enforced finite WGS84 validation in `_haversine_m()` |
| Feature Serialization | Narrow allowlist of optional columns and silent `geometry_json` parse fallback | Added all schema-supported optional columns via `hasattr(type(row), col)`, added finite lat/lng guards, and flagged invalid geometry JSON (`geometry_valid: False`) |
| Model Filter Safety | Assumed identical columns across all models | Added `_model_has_col()` checks before building SQLAlchemy `.ilike()` / bbox / nearby filters; raises HTTP 422 when unsupported |
| Boundary Scope Clarity | Hardcoded `operational_boundary` string regardless of query `scope` | Added `_scope_metadata()` returning scope-accurate `operational_boundary` + `scope_description` for `GCC`, `CMA`, `CMA_OUTSIDE_GCC`, `ALL`, and explicit SQL filter for `CMA` |
| GeoJSON File Handling | Raw `json.loads()` in `/cma-boundary` and inline try/except blocks | Introduced `_load_geojson_file()` + `_is_valid_geojson_feature()`, returning explicit `dataset_status` (`AVAILABLE`, `MISSING_FILE`, `INVALID_GEOJSON`, `EMPTY_FEATURE_COLLECTION`) |
| School Preparedness | Unvalidated school lat/lng + redundant full-table `COUNT(*)` | Added finite WGS84 check (HTTP 422 if missing), switched flood existence check to `.first()`, clarified `nearby_search_scope: "CMA"`, kept `CANDIDATE — REQUIRES SAFETY VERIFICATION`, and preserved OSRM fallback (`OSRM_UNAVAILABLE`) |
| Provenance Endpoint | Hardcoded missing dataset list | Implemented `_safe_load_json_file()` + per-layer lifecycle introspection (`IMPORTED_AND_AVAILABLE`, `AVAILABLE_UNVERIFIED`, `PROCESSED_NOT_IMPORTED`, `DOWNLOADED_NOT_PROCESSED`, `OFFICIAL_DATASET_UNAVAILABLE`, `MISSING_SOURCE`) |

---

## 3. Files Modified

- [geography.py](file:///D:/IIT%20Tirupathi/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/backend/app/routers/geography.py): Repaired validation, serialization, boundary scope metadata, GeoJSON loading, school preparedness guards, and dynamic `/provenance`.
- [test_chennai_geography.py](file:///D:/IIT%20Tirupathi/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/backend/tests/test_chennai_geography.py): Added comprehensive validation, Haversine, scope, isolated DB, OSRM failure, malformed GeoJSON, missing file, and dynamic provenance tests.
- [geography_router_debug_report.md](file:///D:/IIT%20Tirupathi/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/backend/data/metadata/geography_router_debug_report.md): Created this verification report.

---

## 4. Model Compatibility Matrix

All 13 models in [models_chennai.py](file:///D:/IIT%20Tirupathi/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/RMK_Innovate_AI_Disaster_Command_Center_Upgraded/backend/app/models_chennai.py) inherit `_ChennaiFeatureMixin`:
- **Common columns on all 13 models (`Y`):** `id`, `geo_id`, `name`, `address`, `latitude`, `longitude`, `zone`, `ward`, `boundary_scope`, `category`, `geometry_type`, `geometry_json`, `source`, `license`, `collection_date`, `data_classification`, `verification_status`, `imported_at`.

| Model Class | Table | Extra Columns (`_OPTIONAL_MODEL_COLUMNS`) |
|---|---|---|
| `ChennaiZone` | `chennai_zones` | `zone_no` |
| `ChennaiWard` | `chennai_wards` | `ward_no`, `zone_no`, `area_deg2` |
| `ChennaiLocality` | `chennai_localities` | — |
| `ChennaiSchool` | `chennai_schools` | `student_count`, `management_type` |
| `ChennaiRoad` | `chennai_roads` | `oneway` |
| `ChennaiHospital` | `chennai_hospitals` | — |
| `ChennaiFireStation` | `chennai_fire_stations` | — |
| `ChennaiPoliceStation` | `chennai_police_stations` | — |
| `ChennaiWaterbody` | `chennai_waterbodies` | — |
| `ChennaiDrain` | `chennai_drains` | — |
| `ChennaiFloodZone` | `chennai_flood_zones` | `flood_event_year`, `hazard_level`, `is_official_flood_data` |
| `ChennaiShelter` | `chennai_shelters` | `capacity` |
| `ChennaiPark` | `chennai_parks` | — |

---

## 5. Endpoint & OpenAPI Verification Results

- **OpenAPI Registration (`app.openapi()['paths']`):** All **16** `/api/v1/geography/*` endpoints registered cleanly (`/zones`, `/wards`, `/localities`, `/schools`, `/hospitals`, `/fire-stations`, `/police-stations`, `/waterbodies`, `/drainage`, `/shelters`, `/parks`, `/roads`, `/flood-zones`, `/cma-boundary`, `/schools/{school_id}/preparedness`, `/provenance`).
- **Live & Isolated Endpoint Test Coverage (`test_chennai_geography.py`):** Verified all 13 layers, text search `q`, `zone`, `ward`, `category`, pagination, bbox filtering + 422 rejection of malformed/nan/out-of-bounds boxes, single vs paired `near_lat`/`near_lng` 422 validation, sorted distance ordering, 404 on nonexistent school, malformed GeoJSON graceful handling, OSRM timeout fallback, and dynamic provenance statuses.

---

## 6. Database Integrity & Boundary Validation Results

- **SQLite Integrity (`PRAGMA integrity_check;`):** `ok`
- **Observed Boundary Distribution in `disaster_command.db`:**
  - `chennai_zones`: `15 GCC`, `1 CMA_OUTSIDE_GCC`
  - `chennai_wards`: `201 GCC`
  - `chennai_localities`: `559 GCC`, `79 CMA_OUTSIDE_GCC`
  - `chennai_schools`: `208 GCC`
  - `chennai_roads`: `1,341 GCC`, `8 CMA_OUTSIDE_GCC`
  - `chennai_hospitals`: `687 GCC`
  - `chennai_fire_stations`: `13 GCC`
  - `chennai_police_stations`: `96 GCC`, `6 CMA_OUTSIDE_GCC`
  - `chennai_waterbodies`: `544 GCC`, `167 CMA_OUTSIDE_GCC`
  - `chennai_drains`: `261 GCC`, `76 CMA_OUTSIDE_GCC`
  - `chennai_shelters`: `142 GCC`, `22 CMA_OUTSIDE_GCC`
  - `chennai_parks`: `495 GCC`, `47 CMA_OUTSIDE_GCC`
  - `chennai_flood_zones`: `0` rows (honest empty state)
- **Boundary Validation:** Confirmed `GCC` returns only `GCC` rows, `CMA_OUTSIDE_GCC` excludes `GCC`, `CMA` spans declared `GCC + CMA_OUTSIDE_GCC`, and invalid `scope` raises HTTP 422.

---

## 7. Regression & Build Test Results

- **`.\.venv\Scripts\python.exe -m compileall -q app`:** Exited `0` (`COMPILE_EXIT=0`).
- **`.\.venv\Scripts\python.exe -m pytest -q`:** **42 passed, 1 warning in 31.73s** (`0` failures; 1 upstream Starlette `TestClient` `httpx2` deprecation warning; includes all `test_chennai_geography.py`, Phase 1–4, ML, RBAC/Complaints, School/CORS, and Advanced Improvement suites).

---

## 8. Remaining Limitations

- **Official Flood & Enrollment Data:** Automated downloads from OpenCity GCC (`HTTP 403`), UDISE+ (timeout/auth), and TNSDMA (`SSL`) remain unavailable; `chennai_flood_zones` contains `0` rows and `ChennaiSchool.student_count` remains `NULL` until official datasets are imported.
- **External OSRM Connectivity:** Depends on live network access to `router.project-osrm.org`; when unavailable or slow (>2.0s), primary emergency facilities explicitly report `travel_distance_method: "OSRM_UNAVAILABLE"` and `road_travel_distance_km: null` rather than falling back to straight-line labels.
