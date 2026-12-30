"""Shared configuration, spatial geometry helpers, and provenance constants for Chennai GIS ETL."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
METADATA_DIR = DATA_DIR / "metadata"

RAW_LAYERS = (
    "zones",
    "wards",
    "cma",
    "localities",
    "schools",
    "roads",
    "hospitals",
    "fire_stations",
    "police_stations",
    "waterbodies",
    "drainage",
    "shelters",
    "parks",
    "osm_flood_tags",
)

# Default Greater Chennai Corporation (GCC) bounding box (south, west, north, east)
CHENNAI_GCC_BBOX: Tuple[float, float, float, float] = (12.9000, 80.1400, 13.2350, 80.3350)

# Wider Chennai Metropolitan Area (CMA) outer envelope
CHENNAI_CMA_BBOX: Tuple[float, float, float, float] = (12.7000, 79.9000, 13.4500, 80.4000)

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
)

DATAMEET_CHENNAI_URLS = {
    "zones": "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Chennai/Zones.geojson",
    "wards": "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Chennai/Wards.geojson",
    "cma": "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Chennai/CMA.geojson",
}


def ensure_data_directories() -> None:
    """Create raw/<layer>, raw/disaster_data, processed, and metadata directories if absent."""
    for layer in RAW_LAYERS:
        (RAW_DIR / layer).mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "disaster_data").mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def in_bbox(lat: float, lon: float, bbox: Tuple[float, float, float, float]) -> bool:
    south, west, north, east = bbox
    return math.isfinite(lat) and math.isfinite(lon) and south <= lat <= north and west <= lon <= east


def centroid_of_coords(coords: Iterable[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
    pts = list(coords)
    if not pts:
        return None
    lon = sum(p[0] for p in pts) / len(pts)
    lat = sum(p[1] for p in pts) / len(pts)
    return round(lon, 6), round(lat, 6)


def iter_geojson_lon_lat(geometry: Dict[str, Any]) -> List[Tuple[float, float]]:
    gtype = (geometry or {}).get("type")
    coords = (geometry or {}).get("coordinates")
    if not gtype or coords is None:
        return []
    out: List[Tuple[float, float]] = []

    def _walk(node: Any) -> None:
        if isinstance(node, (list, tuple)):
            if len(node) >= 2 and isinstance(node[0], (int, float)) and isinstance(node[1], (int, float)):
                out.append((float(node[0]), float(node[1])))
            else:
                for child in node:
                    _walk(child)

    _walk(coords)
    return out


def point_in_ring(lon: float, lat: float, ring: List[List[float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) if (yj - yi) != 0 else 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def point_in_geojson_polygon(lon: float, lat: float, geometry: Dict[str, Any]) -> bool:
    gtype = (geometry or {}).get("type")
    coords = (geometry or {}).get("coordinates")
    if not coords:
        return False
    if gtype == "Polygon":
        if not point_in_ring(lon, lat, coords[0]):
            return False
        return not any(point_in_ring(lon, lat, hole) for hole in coords[1:])
    if gtype == "MultiPolygon":
        for poly in coords:
            if poly and point_in_ring(lon, lat, poly[0]):
                if not any(point_in_ring(lon, lat, hole) for hole in poly[1:]):
                    return True
    return False


def overpass_to_geojson_features(overpass_payload: Dict[str, Any], layer: str) -> List[Dict[str, Any]]:
    elements = overpass_payload.get("elements") or []
    features: List[Dict[str, Any]] = []
    polygon_layers = {"schools", "wards", "hospitals", "waterbodies", "shelters", "parks", "fire_stations", "police_stations"}

    for el in elements:
        el_type = el.get("type")
        el_id = el.get("id")
        tags = el.get("tags") or {}
        if not tags and el_type == "node":
            continue

        geometry: Optional[Dict[str, Any]] = None
        if el_type == "node" and "lat" in el and "lon" in el:
            geometry = {"type": "Point", "coordinates": [round(float(el["lon"]), 6), round(float(el["lat"]), 6)]}
        elif el_type == "way":
            geom_pts = el.get("geometry") or []
            ring = [
                [round(float(p["lon"]), 6), round(float(p["lat"]), 6)]
                for p in geom_pts
                if isinstance(p, dict) and "lat" in p and "lon" in p
            ]
            if len(ring) >= 4 and ring[0] == ring[-1] and layer in polygon_layers:
                geometry = {"type": "Polygon", "coordinates": [ring]}
            elif len(ring) >= 2:
                geometry = {"type": "LineString", "coordinates": ring}
            elif isinstance(el.get("center"), dict) and "lat" in el["center"] and "lon" in el["center"]:
                geometry = {"type": "Point", "coordinates": [round(float(el["center"]["lon"]), 6), round(float(el["center"]["lat"]), 6)]}
        elif el_type == "relation" and isinstance(el.get("center"), dict):
            c = el["center"]
            if "lat" in c and "lon" in c:
                geometry = {"type": "Point", "coordinates": [round(float(c["lon"]), 6), round(float(c["lat"]), 6)]}

        if geometry is None:
            continue

        name = tags.get("name:en") or tags.get("name") or tags.get("official_name") or f"Unnamed {layer.rstrip('s')} ({el_type}/{el_id})"
        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": {"osm_id": f"{el_type}/{el_id}", "layer": layer, "name": name, "tags": tags},
        })
    return features


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
