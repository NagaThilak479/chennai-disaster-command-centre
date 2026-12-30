"""Phase 5: Idempotently import validated Chennai WGS84 GeoJSONs into the 13 SQLite tables."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Type

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text

from _gis_common import METADATA_DIR, PROCESSED_DIR, read_json, write_json  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models_chennai import (  # noqa: E402
    ChennaiDrain,
    ChennaiFireStation,
    ChennaiFloodZone,
    ChennaiGovernmentBuilding,
    ChennaiHospital,
    ChennaiIndustrialUtility,
    ChennaiLocality,
    ChennaiPark,
    ChennaiPoliceStation,
    ChennaiPublicGatheringVenue,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiTransportHub,
    ChennaiWard,
    ChennaiWaterbody,
    ChennaiZone,
)

LAYER_TO_MODEL: Dict[str, Type[Any]] = {
    "zones": ChennaiZone,
    "wards": ChennaiWard,
    "localities": ChennaiLocality,
    "schools": ChennaiSchool,
    "roads": ChennaiRoad,
    "hospitals": ChennaiHospital,
    "fire_stations": ChennaiFireStation,
    "police_stations": ChennaiPoliceStation,
    "waterbodies": ChennaiWaterbody,
    "drainage": ChennaiDrain,
    "flood_zones": ChennaiFloodZone,
    "shelters": ChennaiShelter,
    "parks": ChennaiPark,
    "government_buildings": ChennaiGovernmentBuilding,
    "public_gathering_venues": ChennaiPublicGatheringVenue,
    "transport_hubs": ChennaiTransportHub,
    "industrial_utilities": ChennaiIndustrialUtility,
}


def ensure_chennai_tables_and_columns() -> None:
    """Safely create missing tables/columns/indexes without altering or deleting existing SQLite data."""
    Base.metadata.create_all(bind=engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not table.name.startswith("chennai_"):
                continue
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                coltype = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {coltype}'))
            existing_indexes = {idx["name"] for idx in insp.get_indexes(table.name)}
            for idx in table.indexes:
                if idx.name and idx.name not in existing_indexes:
                    cols_sql = ", ".join(f'"{c.name}"' for c in idx.columns)
                    unique_sql = "UNIQUE " if idx.unique else ""
                    conn.execute(
                        text(f'CREATE {unique_sql}INDEX IF NOT EXISTS "{idx.name}" ON "{table.name}" ({cols_sql})')
                    )


def _upsert_feature(
    db,
    model_cls: Type[Any],
    feat: Dict[str, Any],
    layer: str,
    existing_map: Optional[Dict[str, Any]] = None,
) -> str:
    props = feat.get("properties") or {}
    geom = feat.get("geometry") or {}
    geo_id = str(props["geo_id"])

    existing = (
        existing_map.get(geo_id)
        if existing_map is not None
        else db.query(model_cls).filter(model_cls.geo_id == geo_id).first()
    )
    is_new = existing is None
    obj = existing or model_cls(geo_id=geo_id)

    obj.facility_id = props.get("facility_id") or obj.facility_id or geo_id
    obj.name = str(props.get("name") or geo_id)[:250]
    obj.alt_names = props.get("alt_names") or obj.alt_names
    obj.address = props.get("address") or obj.address
    obj.latitude = float(props["latitude"])
    obj.longitude = float(props["longitude"])
    obj.district = props.get("district") or obj.district
    obj.taluk = props.get("taluk") or obj.taluk
    obj.locality = props.get("locality") or obj.locality
    obj.admin_boundary_id = props.get("admin_boundary_id") or obj.admin_boundary_id
    obj.zone = props.get("zone") or obj.zone
    obj.ward = props.get("ward") or obj.ward
    obj.boundary_scope = props.get("boundary_scope") or obj.boundary_scope or "GCC"
    obj.category = props.get("category") or obj.category
    obj.subcategory = props.get("subcategory") or obj.subcategory
    obj.geometry_type = geom.get("type") or props.get("geometry_type") or "Point"
    obj.geometry_json = json.dumps(geom, separators=(",", ":"))
    obj.source = props.get("source") or obj.source or "Unknown"
    obj.source_record_id = props.get("source_record_id") or obj.source_record_id
    obj.license = props.get("license") or obj.license or "Unknown"
    obj.collection_date = props.get("collection_date") or obj.collection_date
    obj.last_verified_date = props.get("last_verified_date") or obj.last_verified_date
    obj.data_classification = props.get("data_classification") or "REAL DATA (COMMUNITY_MAPPED)"
    obj.verification_status = props.get("verification_status") or "COMMUNITY_MAPPED_UNVERIFIED"

    if layer == "zones":
        obj.zone_no = obj.name.split(" - ", 1)[0].replace("Zone ", "").strip() if obj.name.startswith("Zone ") and " - " in obj.name else "-"
    elif layer == "wards":
        obj.ward_no = obj.name.replace("Ward ", "").strip() if obj.name.startswith("Ward ") else obj.name
        if obj.zone and obj.zone.startswith("Zone ") and " - " in obj.zone:
            obj.zone_no = obj.zone.split(" - ", 1)[0].replace("Zone ", "").strip()
        obj.area_deg2 = props.get("area_deg2")
    elif layer == "schools":
        if props.get("management_type"):
            obj.management_type = props.get("management_type")
    elif layer == "shelters":
        if props.get("capacity") is not None:
            obj.capacity = int(props.get("capacity"))
    elif layer == "roads":
        obj.oneway = props.get("oneway")
    elif layer == "flood_zones":
        obj.is_official_flood_data = True
    elif layer == "public_gathering_venues":
        obj.venue_type = props.get("venue_type") or obj.venue_type
        if props.get("capacity") is not None:
            try:
                obj.capacity = int(props.get("capacity"))
            except (TypeError, ValueError):
                pass
        obj.operating_status = props.get("operating_status") or obj.operating_status
        obj.access_info = props.get("access_info") or obj.access_info
        obj.capacity_source_note = props.get("capacity_source_note") or obj.capacity_source_note
    elif layer == "transport_hubs":
        obj.transit_mode = props.get("transit_mode") or obj.transit_mode
        obj.operator_name = props.get("operator_name") or obj.operator_name
        obj.access_info = props.get("access_info") or obj.access_info
    elif layer == "industrial_utilities":
        obj.hazard_classification = props.get("hazard_classification") or obj.hazard_classification
        obj.operator_name = props.get("operator_name") or obj.operator_name
        obj.voltage_or_capacity_info = props.get("voltage_or_capacity_info") or obj.voltage_or_capacity_info

    if is_new:
        db.add(obj)
        if existing_map is not None:
            existing_map[geo_id] = obj
        return "inserted"
    return "updated"


def import_all(layers: List[str] | None = None) -> Dict[str, Any]:
    ensure_chennai_tables_and_columns()
    target_layers = layers or list(LAYER_TO_MODEL.keys())
    summary: Dict[str, Any] = {}

    with SessionLocal() as db:
        for layer in target_layers:
            model_cls = LAYER_TO_MODEL[layer]
            path = PROCESSED_DIR / f"{layer}.geojson"
            if not path.exists():
                summary[layer] = {"status": "MISSING_FILE", "inserted": 0, "updated": 0, "total_in_db": db.query(model_cls).count()}
                continue

            fc = read_json(path)
            features = fc.get("features") or []
            existing_map = {row.geo_id: row for row in db.query(model_cls).all()}
            inserted = updated = 0
            for feat in features:
                if _upsert_feature(db, model_cls, feat, layer, existing_map) == "inserted":
                    inserted += 1
                else:
                    updated += 1
            db.commit()

            total_db = db.query(model_cls).count()
            gcc_db = db.query(model_cls).filter(model_cls.boundary_scope == "GCC").count()
            cma_db = db.query(model_cls).filter(model_cls.boundary_scope == "CMA_OUTSIDE_GCC").count()
            summary[layer] = {
                "status": "IMPORTED" if total_db > 0 else "EMPTY_NO_OFFICIAL_DATA",
                "inserted": inserted,
                "updated": updated,
                "total_in_db": total_db,
                "gcc_in_db": gcc_db,
                "cma_outside_gcc_in_db": cma_db,
            }
            print(f"[{model_cls.__tablename__}] inserted={inserted}, updated={updated}, total={total_db} (GCC={gcc_db}, CMA_OUTSIDE_GCC={cma_db})")

    report = {"imported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "operational_boundary": "Chennai Metropolitan Area (CMA)", "tables": summary}
    write_json(METADATA_DIR / "import_report.json", report)
    return report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Idempotently import Chennai GIS GeoJSON layers into SQLite.")
    parser.add_argument("--layers", default=",".join(LAYER_TO_MODEL.keys()))
    args = parser.parse_args(argv)
    import_all([x.strip().lower() for x in args.layers.split(",") if x.strip()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
