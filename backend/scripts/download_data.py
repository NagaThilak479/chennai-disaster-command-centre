"""Phase 3 Step 1: Download real DataMeet Chennai GCC/CMA boundaries & OSM Overpass layers."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _gis_common import (  # noqa: E402
    CHENNAI_GCC_BBOX,
    DATAMEET_CHENNAI_URLS,
    METADATA_DIR,
    OVERPASS_ENDPOINTS,
    RAW_DIR,
    RAW_LAYERS,
    ensure_data_directories,
    sha256_bytes,
    sha256_file,
    write_json,
)


def build_overpass_query(layer: str, bbox: Tuple[float, float, float, float], timeout: int = 45) -> str:
    south, west, north, east = bbox
    b = f"{south},{west},{north},{east}"
    queries = {
        "localities": f'[out:json][timeout:{timeout}];(nwr["place"~"^(suburb|neighbourhood|quarter|locality|town)$"]({b}););out center;',
        "schools": f'[out:json][timeout:{timeout}];(nwr["amenity"~"^(school|college|kindergarten)$"]({b}););out center geom;',
        "roads": f'[out:json][timeout:{timeout}];(way["highway"~"^(primary|secondary|tertiary|trunk)$"]({b}););out geom;',
        "hospitals": f'[out:json][timeout:{timeout}];(nwr["amenity"~"^(hospital|clinic|doctors)$"]({b}););out center geom;',
        "fire_stations": f'[out:json][timeout:{timeout}];(nwr["amenity"="fire_station"]({b}););out center geom;',
        "police_stations": f'[out:json][timeout:{timeout}];(nwr["amenity"="police"]({b}););out center geom;',
        "waterbodies": f'[out:json][timeout:{timeout}];(nwr["natural"="water"]({b});way["waterway"~"^(river|canal)$"]({b}););out center;',
        "drainage": f'[out:json][timeout:{timeout}];(way["waterway"~"^(drain|ditch|stream)$"]({b});nwr["man_made"~"^(storm_drain|pumping_station)$"]({b}););out center;',
        "shelters": f'[out:json][timeout:{timeout}];(nwr["amenity"~"^(shelter|community_centre|social_facility)$"]({b});nwr["emergency"="assembly_point"]({b}););out center;',
        "parks": f'[out:json][timeout:{timeout}];(nwr["leisure"~"^(park|playground|recreation_ground)$"]({b}););out center;',
        "osm_flood_tags": f'[out:json][timeout:{timeout}];(nwr["flood_prone"]({b});nwr["hazard"="flood"]({b}););out center;',
    }
    return queries[layer]


def parse_bbox(raw_bbox: str) -> Tuple[float, float, float, float]:
    parts = [float(x.strip()) for x in raw_bbox.split(",")]
    if len(parts) != 4:
        raise ValueError("Expected --bbox south,west,north,east")
    south, west, north, east = parts
    if south >= north or west >= east:
        raise ValueError("Invalid bbox bounds")
    return south, west, north, east


def download_datameet_layer(layer: str, force: bool = False) -> Dict[str, Any]:
    url = DATAMEET_CHENNAI_URLS[layer]
    target = RAW_DIR / layer / f"datameet_chennai_{layer}.geojson"
    if target.exists() and not force:
        parsed = json.loads(target.read_text(encoding="utf-8"))
        return {
            "layer": layer,
            "status": "LOCAL_CACHED",
            "file": str(target.relative_to(RAW_DIR.parent)),
            "source_organization": "DataMeet / Greater Chennai Corporation Civic Archive",
            "url": url,
            "file_format": "GeoJSON",
            "license": "CC-BY-2.5 India / Open Civic Data",
            "feature_count": len(parsed.get("features") or []),
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
        }

    try:
        resp = requests.get(url, headers={"User-Agent": "SchoolSafe-CORS-GIS/1.0"}, timeout=30)
        if resp.status_code != 200:
            return {"layer": layer, "status": "FAILED", "url": url, "error": f"HTTP {resp.status_code}"}
        raw_bytes = resp.content
        parsed = json.loads(raw_bytes.decode("utf-8"))
        target.write_bytes(raw_bytes)
        return {
            "layer": layer,
            "status": "DOWNLOADED",
            "file": str(target.relative_to(RAW_DIR.parent)),
            "source_organization": "DataMeet / Greater Chennai Corporation Civic Archive",
            "url": url,
            "file_format": "GeoJSON",
            "license": "CC-BY-2.5 India / Open Civic Data",
            "feature_count": len(parsed.get("features") or []),
            "bytes": len(raw_bytes),
            "sha256": sha256_bytes(raw_bytes),
        }
    except Exception as exc:
        return {"layer": layer, "status": "FAILED", "url": url, "error": str(exc)}


def download_overpass_layer(
    layer: str,
    bbox: Tuple[float, float, float, float],
    timeout: int = 45,
    force: bool = False,
) -> Dict[str, Any]:
    layer_dir = RAW_DIR / layer
    target = layer_dir / f"osm_{layer}_chennai.json"
    existing = [
        p for p in layer_dir.iterdir()
        if p.is_file() and p.suffix.lower() in (".json", ".geojson") and not p.name.startswith(".")
    ]
    if existing and not force:
        chosen = existing[0]
        count = None
        try:
            payload = json.loads(chosen.read_text(encoding="utf-8"))
            count = len(payload.get("elements") or payload.get("features") or [])
        except Exception:
            pass
        return {
            "layer": layer,
            "status": "LOCAL_CACHED",
            "file": str(chosen.relative_to(RAW_DIR.parent)),
            "source_organization": "OpenStreetMap Contributors (Community-Mapped)",
            "url": OVERPASS_ENDPOINTS[0],
            "file_format": "OSM JSON",
            "license": "ODbL 1.0",
            "element_count": count,
            "bytes": chosen.stat().st_size,
            "sha256": sha256_file(chosen),
        }

    query = build_overpass_query(layer, bbox, timeout=timeout)
    errors: List[str] = []
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(3):
            try:
                resp = requests.post(
                    endpoint,
                    data={"data": query},
                    headers={"User-Agent": "SchoolSafe-CORS-GIS/1.0 (Chennai Preparedness)"},
                    timeout=(10, timeout + 10),
                )
                if resp.status_code in (429, 502, 503, 504):
                    errors.append(f"{endpoint} HTTP {resp.status_code} (try {attempt + 1})")
                    time.sleep(4.0 * (attempt + 1))
                    continue
                if resp.status_code != 200:
                    errors.append(f"{endpoint} HTTP {resp.status_code}")
                    break
                raw_bytes = resp.content
                parsed = resp.json()
                elements = parsed.get("elements")
                if not isinstance(elements, list):
                    errors.append(f"{endpoint} missing elements")
                    break
                target.write_bytes(raw_bytes)
                return {
                    "layer": layer,
                    "status": "DOWNLOADED",
                    "file": str(target.relative_to(RAW_DIR.parent)),
                    "source_organization": "OpenStreetMap Contributors (Community-Mapped)",
                    "url": endpoint,
                    "file_format": "OSM JSON",
                    "license": "ODbL 1.0",
                    "element_count": len(elements),
                    "bytes": len(raw_bytes),
                    "sha256": sha256_bytes(raw_bytes),
                }
            except Exception as exc:
                errors.append(f"{endpoint}: {exc}")
                time.sleep(3.0)

    return {"layer": layer, "status": "FAILED", "source_organization": "OpenStreetMap Overpass", "error": "; ".join(errors)}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download Chennai GCC/CMA boundaries and OSM GIS layers.")
    parser.add_argument("--bbox", default=",".join(str(v) for v in CHENNAI_GCC_BBOX))
    parser.add_argument("--layers", default=",".join(RAW_LAYERS))
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--delay", type=float, default=3.5)
    args = parser.parse_args(argv)

    ensure_data_directories()
    bbox = parse_bbox(args.bbox)
    requested = [x.strip().lower() for x in args.layers.split(",") if x.strip()]
    for layer in requested:
        if layer not in RAW_LAYERS:
            raise SystemExit(f"Unsupported layer '{layer}'")

    results: List[Dict[str, Any]] = []
    overpass_calls = 0
    for layer in requested:
        if layer in DATAMEET_CHENNAI_URLS:
            res = download_datameet_layer(layer, force=args.force)
        else:
            if overpass_calls > 0 and args.delay > 0:
                time.sleep(args.delay)
            overpass_calls += 1
            res = download_overpass_layer(layer, bbox=bbox, timeout=args.timeout, force=args.force)
        results.append(res)
        print(f"[{layer}] {res['status']} — {res.get('file') or res.get('error')}")

    write_json(
        METADATA_DIR / "download_manifest.json",
        {
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "operational_boundary": "Greater Chennai Corporation (GCC)",
            "extended_reference_boundary": "Chennai Metropolitan Area (CMA)",
            "overpass_bbox_south_west_north_east": list(bbox),
            "crs": "EPSG:4326",
            "layers": results,
        },
    )
    return 1 if any(r["status"] == "FAILED" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
