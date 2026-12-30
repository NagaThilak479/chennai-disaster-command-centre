"""Phase 3 Step 2: Standardize raw Chennai datasets into WGS84 GeoJSON with GCC/CMA provenance."""

from __future__ import annotations

import argparse
import datetime
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _gis_common import (  # noqa: E402
    CHENNAI_CMA_BBOX,
    DATAMEET_CHENNAI_URLS,
    METADATA_DIR,
    OVERPASS_ENDPOINTS,
    PROCESSED_DIR,
    RAW_DIR,
    RAW_LAYERS,
    centroid_of_coords,
    ensure_data_directories,
    iter_geojson_lon_lat,
    overpass_to_geojson_features,
    point_in_geojson_polygon,
    read_json,
    write_json,
)


def _geom_bbox(geom: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
    pts = iter_geojson_lon_lat(geom)
    if not pts:
        return None
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    return min(lats), min(lons), max(lats), max(lons)


def _collection_date_map() -> Dict[str, str]:
    manifest_path = METADATA_DIR / "download_manifest.json"
    out: Dict[str, str] = {}
    if manifest_path.exists():
        m = read_json(manifest_path)
        ts = m.get("generated_at") or datetime.datetime.now(datetime.timezone.utc).isoformat()
        for item in m.get("layers") or []:
            if item.get("layer"):
                out[item["layer"]] = ts
    return out


def _build_zone_ward_index() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, str]]:
    zones_idx: List[Dict[str, Any]] = []
    wards_idx: List[Dict[str, Any]] = []
    cma_idx: List[Dict[str, Any]] = []
    zone_no_to_name: Dict[str, str] = {}

    wards_file = RAW_DIR / "wards" / "datameet_chennai_wards.geojson"
    if wards_file.exists():
        wdata = read_json(wards_file)
        for idx, feat in enumerate(wdata.get("features") or []):
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            bbox = _geom_bbox(geom) if geom else None
            if not bbox:
                continue
            zno = str(props.get("Zone_No") or "").strip()
            zname = str(props.get("Zone_Name") or "").strip()
            wno = props.get("Ward_No")
            if zno and zname:
                zone_no_to_name[zno] = zname
            wards_idx.append({"ward_no": str(wno) if wno is not None else f"UNK-{idx}", "zone_no": zno or None, "zone_name": zname or None, "geometry": geom, "bbox": bbox})

    zones_file = RAW_DIR / "zones" / "datameet_chennai_zones.geojson"
    if zones_file.exists():
        zdata = read_json(zones_file)
        for feat in zdata.get("features") or []:
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            bbox = _geom_bbox(geom) if geom else None
            if not bbox:
                continue
            zno = str(props.get("Zone_No") or "").strip()
            raw_zname = str(props.get("Zone Name") or props.get("Zone_Name") or "").strip()
            resolved_name = zone_no_to_name.get(zno) or raw_zname
            zones_idx.append({"zone_no": zno or "-", "zone_name": resolved_name, "is_gcc": zno != "-", "geometry": geom, "bbox": bbox})

    cma_file = RAW_DIR / "cma" / "datameet_chennai_cma.geojson"
    if cma_file.exists():
        cdata = read_json(cma_file)
        for feat in cdata.get("features") or []:
            geom = feat.get("geometry")
            bbox = _geom_bbox(geom) if geom else None
            if bbox:
                cma_idx.append({"geometry": geom, "bbox": bbox})

    return zones_idx, wards_idx, cma_idx, zone_no_to_name


def _point_in_indexed(lon: float, lat: float, poly_item: Dict[str, Any]) -> bool:
    s, w, n, e = poly_item["bbox"]
    return (s <= lat <= n and w <= lon <= e) and point_in_geojson_polygon(lon, lat, poly_item["geometry"])


def _classify_point(lon: float, lat: float, zones_idx: List[Dict[str, Any]], wards_idx: List[Dict[str, Any]], cma_idx: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str], str]:
    for w in wards_idx:
        if _point_in_indexed(lon, lat, w):
            ward_label = f"Ward {w['ward_no']}"
            zone_label = f"Zone {w['zone_no']} - {w['zone_name']}" if w["zone_no"] and w["zone_name"] else w["zone_name"]
            return zone_label, ward_label, "GCC"
    for z in zones_idx:
        if _point_in_indexed(lon, lat, z):
            zone_label = f"Zone {z['zone_no']} - {z['zone_name']}" if z["zone_no"] != "-" else z["zone_name"]
            return zone_label, None, ("GCC" if z["is_gcc"] else "CMA_OUTSIDE_GCC")
    for c in cma_idx:
        if _point_in_indexed(lon, lat, c):
            return None, None, "CMA_OUTSIDE_GCC"
    return None, None, "OUTSIDE_CMA"


def _extract_address(orig_props: Dict[str, Any], tags: Dict[str, Any]) -> Optional[str]:
    parts = [orig_props.get("address") or tags.get("addr:full"), tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb") or tags.get("addr:neighbourhood"), tags.get("addr:postcode")]
    cleaned = [str(p).strip() for p in parts if p is not None and str(p).strip()]
    return ", ".join(cleaned) if cleaned else None


def _extract_category(layer: str, orig_props: Dict[str, Any], tags: Dict[str, Any]) -> Optional[str]:
    for key in ("amenity", "highway", "waterway", "natural", "leisure", "place", "man_made", "flood_prone", "hazard"):
        val = orig_props.get(key) or tags.get(key)
        if val:
            return str(val)
    return layer


def _load_layer_raw(layer: str) -> Tuple[List[Any], List[str]]:
    layer_dir = RAW_DIR / layer
    if not layer_dir.exists():
        return [], []
    files = sorted(p for p in layer_dir.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".geojson") and not p.name.startswith("."))
    items: List[Any] = []
    filenames: List[str] = []
    for path in files:
        filenames.append(path.name)
        payload = read_json(path)
        if isinstance(payload, dict) and payload.get("type") == "FeatureCollection":
            for feat in payload.get("features") or []:
                items.append((feat, path.name))
        elif isinstance(payload, dict) and isinstance(payload.get("elements"), list):
            for feat in overpass_to_geojson_features(payload, layer=layer):
                items.append((feat, path.name))
    return items, filenames


def process_all(layers: List[str]) -> Dict[str, Any]:
    ensure_data_directories()
    zones_idx, wards_idx, cma_idx, zone_no_to_name = _build_zone_ward_index()
    collection_dates = _collection_date_map()
    fallback_ts = datetime.datetime.now(datetime.timezone.utc).isoformat()

    rejected_and_questionable: List[Dict[str, Any]] = []
    layer_summaries: Dict[str, Any] = {}

    for layer in layers:
        raw_items, raw_files = _load_layer_raw(layer)
        valid_features: List[Dict[str, Any]] = []
        seen_ids = set()
        seen_name_coord = set()
        stats = {"raw_count": len(raw_items), "valid_count": 0, "gcc_count": 0, "cma_outside_gcc_count": 0, "duplicate_rejected": 0, "invalid_coord_rejected": 0, "outside_cma_rejected": 0, "raw_files": raw_files}
        is_civic = layer in ("zones", "wards", "cma")
        is_flood_tag = layer == "osm_flood_tags"

        for idx, (raw_feat, src_file) in enumerate(raw_items):
            geom = raw_feat.get("geometry") if isinstance(raw_feat, dict) else None
            orig_props = (raw_feat.get("properties") or {}) if isinstance(raw_feat, dict) else {}
            tags = orig_props.get("tags") if isinstance(orig_props.get("tags"), dict) else {}

            if not isinstance(geom, dict) or not geom.get("type"):
                stats["invalid_coord_rejected"] += 1
                rejected_and_questionable.append({"layer": layer, "geo_id": f"{layer}:idx-{idx}", "status": "REJECTED", "reason": "Missing/invalid geometry"})
                continue

            pts = iter_geojson_lon_lat(geom)
            if not pts or any((not math.isfinite(lon) or not math.isfinite(lat)) for lon, lat in pts):
                stats["invalid_coord_rejected"] += 1
                rejected_and_questionable.append({"layer": layer, "geo_id": orig_props.get("osm_id") or f"{layer}:idx-{idx}", "status": "REJECTED", "reason": "Non-finite/empty coordinates"})
                continue

            cent = centroid_of_coords(pts)
            if not cent:
                stats["invalid_coord_rejected"] += 1
                continue
            cent_lon, cent_lat = cent

            if not (CHENNAI_CMA_BBOX[0] <= cent_lat <= CHENNAI_CMA_BBOX[2] and CHENNAI_CMA_BBOX[1] <= cent_lon <= CHENNAI_CMA_BBOX[3]):
                stats["outside_cma_rejected"] += 1
                rejected_and_questionable.append({"layer": layer, "geo_id": orig_props.get("osm_id") or f"{layer}:idx-{idx}", "name": orig_props.get("name"), "latitude": cent_lat, "longitude": cent_lon, "status": "REJECTED", "reason": "Outside Chennai CMA envelope"})
                continue

            if layer == "zones":
                zno = str(orig_props.get("Zone_No") or "-").strip()
                zname = zone_no_to_name.get(zno) or str(orig_props.get("Zone Name") or "").strip()
                geo_id = f"datameet:zone:{zno}:{zname}"
                name = f"Zone {zno} - {zname}" if zno != "-" else zname
                zone_label, ward_label, boundary_scope = name, None, ("GCC" if zno != "-" else "CMA_OUTSIDE_GCC")
            elif layer == "wards":
                wno = orig_props.get("Ward_No")
                zno = str(orig_props.get("Zone_No") or "").strip()
                zname = str(orig_props.get("Zone_Name") or zone_no_to_name.get(zno) or "").strip()
                geo_id = f"datameet:ward:{wno}:{idx}"
                name = f"Ward {wno}" if wno is not None else f"Ward Feature {idx}"
                ward_label = name
                zone_label = f"Zone {zno} - {zname}" if zno and zname else zname or None
                boundary_scope = "GCC"
            elif layer == "cma":
                geo_id, name, zone_label, ward_label, boundary_scope = "datameet:cma:chennai", str(orig_props.get("NAME") or "Chennai Metropolitan Area"), None, None, "CMA"
            else:
                osm_id = orig_props.get("osm_id") or orig_props.get("id") or f"{layer}:{cent_lat}:{cent_lon}"
                geo_id = f"osm:{osm_id}" if not str(osm_id).startswith("osm:") else str(osm_id)
                name = str(orig_props.get("name") or tags.get("name:en") or tags.get("name") or f"Unnamed {layer[:-1]}").strip()
                zone_label, ward_label, boundary_scope = _classify_point(cent_lon, cent_lat, zones_idx, wards_idx, cma_idx)
                if boundary_scope == "OUTSIDE_CMA":
                    stats["outside_cma_rejected"] += 1
                    rejected_and_questionable.append({"layer": layer, "geo_id": geo_id, "name": name, "latitude": cent_lat, "longitude": cent_lon, "status": "REJECTED", "reason": "Centroid outside CMA polygon"})
                    continue

            if geo_id in seen_ids:
                stats["duplicate_rejected"] += 1
                rejected_and_questionable.append({"layer": layer, "geo_id": geo_id, "name": name, "status": "REJECTED", "reason": "Duplicate geo_id"})
                continue

            if not is_civic and layer != "roads" and not name.startswith("Unnamed "):
                sig = (name.lower(), round(cent_lat, 4), round(cent_lon, 4))
                if sig in seen_name_coord:
                    stats["duplicate_rejected"] += 1
                    rejected_and_questionable.append({"layer": layer, "geo_id": geo_id, "name": name, "status": "REJECTED", "reason": "Duplicate name + coordinate (~11m)"})
                    continue
                seen_name_coord.add(sig)

            seen_ids.add(geo_id)
            if boundary_scope == "CMA_OUTSIDE_GCC":
                stats["cma_outside_gcc_count"] += 1
                rejected_and_questionable.append({"layer": layer, "geo_id": geo_id, "name": name, "latitude": cent_lat, "longitude": cent_lon, "status": "QUESTIONABLE_OUTSIDE_DEFAULT_GCC", "reason": "Inside CMA but outside default GCC boundary"})
            elif boundary_scope == "GCC":
                stats["gcc_count"] += 1

            props = {
                "geo_id": geo_id,
                "layer": layer,
                "name": name,
                "address": _extract_address(orig_props, tags),
                "latitude": cent_lat,
                "longitude": cent_lon,
                "zone": zone_label,
                "ward": ward_label,
                "boundary_scope": boundary_scope,
                "category": _extract_category(layer, orig_props, tags),
                "geometry_type": geom["type"],
                "source": "DataMeet Chennai Municipal Spatial Data" if is_civic else "OpenStreetMap Overpass API",
                "source_url": DATAMEET_CHENNAI_URLS.get(layer, OVERPASS_ENDPOINTS[0]),
                "license": "CC-BY-2.5 India / Open Civic Data" if is_civic else "ODbL 1.0",
                "collection_date": collection_dates.get(layer, fallback_ts),
                "data_type": "UNVERIFIED_DATA" if is_flood_tag else "REAL_DATA",
                "data_classification": "REAL DATA (OPEN_CIVIC_BOUNDARY)" if is_civic else ("COMMUNITY_MAPPED_FLOOD_TAG" if is_flood_tag else "REAL DATA (COMMUNITY_MAPPED)"),
                "verification_status": "CIVIC_BOUNDARY_IMPORTED" if is_civic else ("UNVERIFIED_FLOOD_TAG" if is_flood_tag else "COMMUNITY_MAPPED_UNVERIFIED"),
                "raw_source_file": src_file,
            }
            if layer == "wards" and orig_props.get("AREA") is not None:
                props["area_deg2"] = orig_props.get("AREA")
            if layer == "roads" and tags.get("oneway"):
                props["oneway"] = tags.get("oneway")

            valid_features.append({"type": "Feature", "geometry": geom, "properties": props})

        stats["valid_count"] = len(valid_features)
        layer_summaries[layer] = stats
        write_json(PROCESSED_DIR / f"{layer}.geojson", {"type": "FeatureCollection", "name": f"chennai_{layer}", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}, "features": valid_features})
        print(f"[processed/{layer}.geojson] valid={stats['valid_count']} (GCC={stats['gcc_count']}, CMA_OUTSIDE_GCC={stats['cma_outside_gcc_count']})")

    write_json(
        PROCESSED_DIR / "flood_zones.geojson",
        {
            "type": "FeatureCollection",
            "name": "chennai_official_flood_zones",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
            "features": [],
            "metadata": {"status": "MISSING_OFFICIAL_DATASET", "note": "Official GCC/TNSDMA flood inundation datasets unavailable automatically (OpenCity HTTP 403). Zero synthetic flood zones generated."},
        },
    )
    write_json(METADATA_DIR / "rejected_and_questionable_records.json", {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "total_flagged": len(rejected_and_questionable), "records": rejected_and_questionable})
    manifest = {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "crs": "EPSG:4326", "operational_boundary": "Greater Chennai Corporation (GCC)", "extended_boundary": "Chennai Metropolitan Area (CMA)", "layers": layer_summaries}
    write_json(METADATA_DIR / "processing_manifest.json", manifest)
    return manifest


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Standardize Chennai GIS layers into WGS84 GeoJSON.")
    parser.add_argument("--layers", default=",".join(RAW_LAYERS))
    args = parser.parse_args(argv)
    process_all([x.strip().lower() for x in args.layers.split(",") if x.strip()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
