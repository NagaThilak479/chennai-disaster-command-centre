"""Phase 4 Validation: Verify processed Chennai WGS84 GeoJSONs, boundaries, and provenance."""

from __future__ import annotations

import argparse
import datetime
import math
import sys
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _gis_common import (  # noqa: E402
    CHENNAI_CMA_BBOX,
    METADATA_DIR,
    PROCESSED_DIR,
    RAW_LAYERS,
    iter_geojson_lon_lat,
    read_json,
    write_json,
)

VALID_GEOM_TYPES = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}
REQUIRED_PROPS = {"geo_id", "layer", "name", "latitude", "longitude", "boundary_scope", "source", "verification_status", "data_classification"}


def validate_layer(layer: str, require_nonempty: bool = False) -> Dict[str, Any]:
    path = PROCESSED_DIR / f"{layer}.geojson"
    errors: List[str] = []
    warnings: List[str] = []
    if not path.exists():
        return {"layer": layer, "valid": False, "feature_count": 0, "gcc_count": 0, "cma_outside_gcc_count": 0, "errors": [f"Missing {path.name}"], "warnings": []}

    data = read_json(path)
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        return {"layer": layer, "valid": False, "feature_count": 0, "gcc_count": 0, "cma_outside_gcc_count": 0, "errors": ["Invalid FeatureCollection"], "warnings": []}

    features = data["features"]
    if require_nonempty and len(features) == 0:
        errors.append(f"Required layer '{layer}' contains 0 features.")
    elif len(features) == 0:
        warnings.append(f"Layer '{layer}' contains 0 features.")

    seen_ids = set()
    duplicate_ids = invalid_geoms = missing_props = out_of_cma = gcc_count = cma_outside_gcc = 0

    for idx, feat in enumerate(features):
        geom = feat.get("geometry") if isinstance(feat, dict) else None
        props = (feat.get("properties") or {}) if isinstance(feat, dict) else {}
        if not isinstance(geom, dict) or geom.get("type") not in VALID_GEOM_TYPES:
            invalid_geoms += 1
            continue
        pts = iter_geojson_lon_lat(geom)
        if not pts or any((not math.isfinite(lon) or not math.isfinite(lat)) for lon, lat in pts):
            invalid_geoms += 1
            continue
        if not REQUIRED_PROPS.issubset(set(props.keys())):
            missing_props += 1
        lat, lon = float(props.get("latitude", 0)), float(props.get("longitude", 0))
        if not (CHENNAI_CMA_BBOX[0] <= lat <= CHENNAI_CMA_BBOX[2] and CHENNAI_CMA_BBOX[1] <= lon <= CHENNAI_CMA_BBOX[3]):
            out_of_cma += 1
        fid = props.get("geo_id") or f"idx-{idx}"
        if fid in seen_ids:
            duplicate_ids += 1
        seen_ids.add(fid)
        if props.get("boundary_scope") == "GCC":
            gcc_count += 1
        elif props.get("boundary_scope") == "CMA_OUTSIDE_GCC":
            cma_outside_gcc += 1

    if invalid_geoms:
        errors.append(f"{invalid_geoms} invalid geometries.")
    if missing_props:
        errors.append(f"{missing_props} missing provenance properties.")
    if out_of_cma:
        errors.append(f"{out_of_cma} outside CMA envelope.")
    if duplicate_ids:
        errors.append(f"{duplicate_ids} duplicate geo_id.")

    return {"layer": layer, "valid": len(errors) == 0, "feature_count": len(features), "gcc_count": gcc_count, "cma_outside_gcc_count": cma_outside_gcc, "errors": errors, "warnings": warnings}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate processed Chennai GeoJSON datasets.")
    parser.add_argument("--require-nonempty", default="zones,wards,cma,schools,roads,hospitals,fire_stations,police_stations,waterbodies,drainage,shelters,parks")
    args = parser.parse_args(argv)
    required = {x.strip().lower() for x in args.require_nonempty.split(",") if x.strip()}
    results = []
    for layer in RAW_LAYERS:
        res = validate_layer(layer, require_nonempty=(layer in required))
        results.append(res)
        print(f"[{layer}] {'PASS' if res['valid'] else 'FAIL'} — total={res['feature_count']}, GCC={res['gcc_count']}, CMA_OUTSIDE_GCC={res['cma_outside_gcc_count']}")
    all_valid = all(r["valid"] for r in results)
    write_json(METADATA_DIR / "validation_report.json", {"validated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "operational_boundary": "Greater Chennai Corporation (GCC)", "overall_valid": all_valid, "layers": results})
    return 0 if all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
