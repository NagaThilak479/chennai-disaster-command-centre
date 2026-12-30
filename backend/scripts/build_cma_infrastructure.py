"""Multi-source Chennai Metropolitan Area (CMA) Infrastructure ETL, Deduplication & Completeness Audit.

Combines official Tamil Nadu Government TNGIS WFS layers (schools/UDISE+, engineering & polytechnic colleges,
health facilities/PHC/CHC, collectorate/taluk/registrar/municipal/TNEB govt offices, police, fire, TNSDMA shelters,
and official taluk/district boundaries) with OpenStreetMap Overpass (maps.mail.ru mirror) and existing GCC datasets.

Preserves all valid existing Chennai records, never fabricates missing coordinates, avoids duplicate campuses, and
writes an objective Completeness & Duplicate Audit report.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from _gis_common import (  # noqa: E402
    METADATA_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    centroid_of_coords,
    ensure_data_directories,
    haversine_m,
    iter_geojson_lon_lat,
    point_in_geojson_polygon,
    read_json,
    write_json,
)

TNGIS_WFS_URL = "https://tngis.tn.gov.in/tngismaps/ows"
OVERPASS_MIRROR_URLS = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)

# Expanded 5,904 sq km CMDA / Chennai Region outer bounding box (south, west, north, east)
# Spans from northern Gummidipoondi / Kavaraipettai / Tiruvallur belt (~13.56N) to Chengalpattu / Kancheepuram (~12.56N)
EXPANDED_CMA_BBOX: Tuple[float, float, float, float] = (12.56, 79.72, 13.56, 80.38)
EXPANDED_CMA_BBOX_WFS = "79.72,12.56,80.38,13.56,EPSG:4326"

# Official Districts and Taluks falling inside / adjacent to the expanded Chennai Metropolitan Area (5,904 sq km)
CMA_DISTRICTS = {"Chennai", "Tiruvallur", "Thiruvallur", "Chengalpattu", "Chengelpet", "Kancheepuram", "Kanchipuram"}
CMA_TALUKS = {
    # Chennai District (all taluks)
    "alandur", "ambattur", "aminjikarai", "ayanavaram", "egmore", "guindy", "madhavaram",
    "maduravoyal", "mambalam", "mylapore", "perambur", "purasaivakkam", "sholinganallur",
    "thiruvottiyur", "tondiarpet", "velacheri", "velachery",
    # Tiruvallur District CMA & Northern Corridor
    "avadi", "gummidipoondi", "ponneri", "poonamallee", "tiruvallur", "thiruvallur", "uthukottai", "uthukkottai",
    # Chengalpattu District CMA
    "chengalpattu", "pallavaram", "tambaram", "thiruporur", "thirupporur", "vandalur", "tirukalukundram",
    # Kancheepuram District CMA
    "kundrathur", "sriperumbudur", "walajabad", "kancheepuram",
}

TNGIS_RAW_DIR = RAW_DIR / "tngis_cma"
OSM_CMA_RAW_DIR = RAW_DIR / "osm_cma"

# Verified UDISE+ / Official Institution supplement for institutions confirmed absent or needing verified aliases
RMK_VERIFIED_INSTITUTION_SUPPLEMENTS = [
    {
        "geo_id": "udise:33010804006",
        "facility_id": "UDISE-33010804006",
        "layer": "schools",
        "name": "R.M.K. Residential Senior Secondary School",
        "alt_names": ["RMK Residential Senior Secondary School", "RMK Residential School Kavaraipettai"],
        "category": "school",
        "subcategory": "Private CBSE Higher Secondary School",
        "address": "NH-5, RSM Nagar, Kavaraipettai, Gummidipoondi Taluk, Tiruvallur District, Tamil Nadu 601206",
        "latitude": 13.360169,
        "longitude": 80.144612,
        "district": "Tiruvallur",
        "taluk": "Gummidipoondi",
        "locality": "Kavaraipettai",
        "management_type": "Private Unaided (CBSE)",
        "source": "UDISE+ / Official School Directory",
        "source_record_id": "33010804006",
        "license": "Public Government Education Record / Official Directory",
        "verification_status": "OFFICIAL_DIRECTORY_VERIFIED",
    },
]

# Known alternative searchable names attached ONLY during canonical reconciliation (never duplicates a campus)
CANONICAL_ALT_NAMES = {
    "r m k college of engineering and technology": [
        "RMKCET",
        "RMK College of Engineering and Technology",
        "RMK Institute of Technology",
        "R.M.K. Institute of Technology",
        "RMKIT",
    ],
    "r m k engineering college": [
        "RMKEC",
        "RMK Engineering College",
        "R.M.K. Engineering College Kavaraipettai",
    ],
    "r m d engineering college": [
        "RMDEC",
        "RMD Engineering College",
        "RMD College",
    ],
    "r m k patashaala cbse": [
        "RMK Patashala",
        "R.M.K. Patashaala",
    ],
    "rmk cbse school": [
        "R.M.K. Senior Secondary School Thiruverkadu",
        "RMK School Thiruverkadu",
    ],
}


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _normalize_district(raw: Any) -> Optional[str]:
    if not raw:
        return None
    val = str(raw).strip()
    low = val.lower()
    if not low or low in {"none", "null", "na"}:
        return None
    if "chennai" in low:
        return "Chennai"
    if "tiruvallur" in low or "thiruvallur" in low:
        return "Tiruvallur"
    if "chengal" in low:
        return "Chengalpattu"
    if "kancheepuram" in low or "kanchipuram" in low:
        return "Kancheepuram"
    if "ranipet" in low:
        return "Ranipet"
    if "tiruvannamalai" in low:
        return "Tiruvannamalai"
    return val.title()


def _norm_name(name: str, *, strip_trailing_admin: bool = False) -> str:
    s = (name or "").lower().strip()
    if strip_trailing_admin:
        # Remove trailing ", Taluk, District" suffixes appended in TNGIS college directories
        s = re.sub(
            r",\s*(gummidipoondi|ponneri|poonamallee|avadi|tiruvallur|thiruvallur|uthukottai|sriperumbudur|kundrathur|tambaram|pallavaram|vandalur|chengalpattu|thiruporur|kancheepuram|chennai|alandur|ambattur|sholinganallur|madhavaram|guindy|mylapore|egmore|perambur|t\.\s*nagar)(?:\s*,\s*(thiruvallur|tiruvallur|chennai|chengalpattu|kancheepuram|kanchipuram))?$",
            "",
            s,
        )
    s = re.sub(r"\br\.\s*m\.\s*k\.?", "r m k", s)
    s = re.sub(r"\br\.\s*m\.\s*d\.?", "r m d", s)
    s = re.sub(r"\brmk\b", "r m k", s)
    s = re.sub(r"\brmd\b", "r m d", s)
    s = re.sub(r"\bgovt\.?\b", "government", s)
    s = re.sub(r"\bhr\.?\s*sec\.?\b", "higher secondary", s)
    s = re.sub(r"\bhss\b", "higher secondary school", s)
    s = re.sub(r"\bpups\b", "panchayat union primary school", s)
    s = re.sub(r"\bpums\b", "panchayat union middle school", s)
    s = re.sub(r"\bghss\b", "government higher secondary school", s)
    s = re.sub(r"\bphc\b", "primary health centre", s)
    s = re.sub(r"\bchc\b", "community health centre", s)
    s = re.sub(r"\buphc\b", "urban primary health centre", s)
    s = re.sub(r"\bsro\b", "sub registrar office", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _token_similarity(a: str, b: str) -> float:
    ta = {w for w in a.split() if len(w) > 1 and w not in {"the", "of", "and", "at", "in", "school", "college"}}
    tb = {w for w in b.split() if len(w) > 1 and w not in {"the", "of", "and", "at", "in", "school", "college"}}
    if not ta or not tb:
        return 1.0 if a == b else 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / max(1, union)


def _geom_bbox(geom: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
    pts = iter_geojson_lon_lat(geom)
    if not pts:
        return None
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    return min(lats), min(lons), max(lats), max(lons)


def fetch_tngis_layer(type_name: str, out_file: Path, *, bbox: Optional[str] = EXPANDED_CMA_BBOX_WFS, force: bool = False) -> Dict[str, Any]:
    if out_file.exists() and not force:
        return read_json(out_file)
    params: Dict[str, str] = {
        "service": "WFS",
        "version": "1.0.0",
        "request": "GetFeature",
        "typeName": type_name,
        "outputFormat": "application/json",
    }
    if bbox:
        params["bbox"] = bbox
    for attempt in range(3):
        try:
            resp = requests.get(TNGIS_WFS_URL, params=params, timeout=45, headers={"User-Agent": "ChennaiDCC-CMA-ETL/2.0"})
            if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
                data = resp.json()
                write_json(out_file, data)
                return data
        except Exception:
            time.sleep(2.0 * (attempt + 1))
    return {"type": "FeatureCollection", "features": []}


def fetch_osm_overpass_chunked(force: bool = False) -> List[Dict[str, Any]]:
    """Fetch expanded CMA OSM features across 4 quadrant tiles to capture all places & infrastructure without Overpass timeouts."""
    quadrants = [
        ("nw", (13.06, 79.72, 13.56, 80.05)),
        ("ne", (13.06, 80.05, 13.56, 80.38)),
        ("sw", (12.56, 79.72, 13.06, 80.05)),
        ("se", (12.56, 80.05, 13.06, 80.38)),
    ]
    by_uid: Dict[str, Dict[str, Any]] = {}

    # Preserve previously cached north/south base files if already present
    for legacy_name in ("north", "south"):
        legacy_path = OSM_CMA_RAW_DIR / f"osm_cma_{legacy_name}_facilities.json"
        if legacy_path.exists() and not force:
            for el in read_json(legacy_path).get("elements") or []:
                uid = f"{el.get('type')}/{el.get('id')}"
                by_uid.setdefault(uid, el)

    for tile_name, (s, w, n, e) in quadrants:
        out_path = OSM_CMA_RAW_DIR / f"osm_cma_{tile_name}_places.json"
        if out_path.exists() and not force:
            for el in read_json(out_path).get("elements") or []:
                uid = f"{el.get('type')}/{el.get('id')}"
                by_uid[uid] = el
            continue
        query = (
            "[out:json][timeout:60];("
            f'nwr["name"]["amenity"~"^(school|college|university|kindergarten|hospital|clinic|doctors|fire_station|police|shelter|community_centre|social_facility|townhall|courthouse|public_building|cinema|theatre|events_venue|conference_centre|exhibition_centre|marketplace|place_of_worship|bus_station|ferry_terminal|ambulance_station)$"]({s},{w},{n},{e});'
            f'nwr["name"]["office"="government"]({s},{w},{n},{e});'
            f'nwr["name"]["healthcare"~"^(hospital|clinic|laboratory|birthing_centre|blood_bank|centre)$"]({s},{w},{n},{e});'
            f'nwr["emergency"~"^(assembly_point|ambulance_station)$"]({s},{w},{n},{e});'
            f'nwr["name"]["shop"="mall"]({s},{w},{n},{e});'
            f'nwr["name"]["leisure"~"^(stadium|sports_centre|park|water_park)$"]({s},{w},{n},{e});'
            f'nwr["name"]["tourism"~"^(zoo|theme_park|attraction|museum)$"]({s},{w},{n},{e});'
            f'nwr["natural"="beach"]["name"]({s},{w},{n},{e});'
            f'nwr["name"]["railway"~"^(station|halt)$"]({s},{w},{n},{e});'
            f'nwr["name"]["station"~"^(subway|light_rail)$"]({s},{w},{n},{e});'
            f'nwr["name"]["aeroway"~"^(aerodrome|terminal)$"]({s},{w},{n},{e});'
            f'nwr["name"]["harbour"="yes"]({s},{w},{n},{e});'
            f'nwr["name"]["power"~"^(plant|substation)$"]({s},{w},{n},{e});'
            f'nwr["name"]["landuse"="industrial"]({s},{w},{n},{e});'
            f'nwr["name"]["man_made"~"^(works|water_works|wastewater_plant|pumping_station)$"]({s},{w},{n},{e});'
            f'nwr["name"]["building"="warehouse"]({s},{w},{n},{e});'
            f'nwr["name"]["water"="reservoir"]({s},{w},{n},{e});'
            ");out center tags;"
        )
        ok = False
        for endpoint in OVERPASS_MIRROR_URLS:
            for attempt in range(3):
                try:
                    resp = requests.post(
                        endpoint,
                        data={"data": query},
                        timeout=(12, 65),
                        headers={"User-Agent": "ChennaiDCC-CMA-ETL/2.1"},
                    )
                    if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
                        data = resp.json()
                        if isinstance(data.get("elements"), list):
                            write_json(out_path, data)
                            for el in data["elements"]:
                                uid = f"{el.get('type')}/{el.get('id')}"
                                by_uid[uid] = el
                            ok = True
                            break
                except Exception:
                    pass
                time.sleep(2.5 * (attempt + 1))
            if ok:
                break
    return list(by_uid.values())


def build_spatial_indexes() -> Dict[str, Any]:
    """Load GCC wards/zones + expanded TNGIS official taluk polygons + DataMeet CMA."""
    zones_idx: List[Dict[str, Any]] = []
    wards_idx: List[Dict[str, Any]] = []
    taluks_idx: List[Dict[str, Any]] = []
    cma_feats: List[Dict[str, Any]] = []

    wards_file = RAW_DIR / "wards" / "datameet_chennai_wards.geojson"
    zone_no_to_name: Dict[str, str] = {}
    if wards_file.exists():
        for idx, feat in enumerate(read_json(wards_file).get("features") or []):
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
        for feat in read_json(zones_file).get("features") or []:
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            bbox = _geom_bbox(geom) if geom else None
            if not bbox:
                continue
            zno = str(props.get("Zone_No") or "").strip()
            zname = zone_no_to_name.get(zno) or str(props.get("Zone Name") or props.get("Zone_Name") or "").strip()
            zones_idx.append({"zone_no": zno or "-", "zone_name": zname, "is_gcc": zno != "-", "geometry": geom, "bbox": bbox})

    # Official TNGIS Taluk boundaries across CMA bbox
    taluk_raw = fetch_tngis_layer("generic_viewer:taluk_boundary", TNGIS_RAW_DIR / "tngis_taluk_boundary.json")
    for feat in taluk_raw.get("features") or []:
        props = feat.get("properties") or {}
        geom = feat.get("geometry")
        bbox = _geom_bbox(geom) if geom else None
        if not bbox:
            continue
        dist_name = _normalize_district(props.get("district_name")) or "Unknown"
        taluk_name = str(props.get("taluk_name") or "").strip()
        in_cma_taluk = (taluk_name.lower() in CMA_TALUKS) or (dist_name == "Chennai")
        lgd_d = props.get("lgd_district_code") or props.get("district_code")
        lgd_t = props.get("lgd_taluk_code") or props.get("taluk_code")
        admin_id = f"LGD-{lgd_d}-{lgd_t}" if lgd_d and lgd_t else None
        entry = {
            "district": dist_name,
            "taluk": taluk_name,
            "admin_boundary_id": admin_id,
            "in_cma": in_cma_taluk,
            "geometry": geom,
            "bbox": bbox,
        }
        taluks_idx.append(entry)
        if in_cma_taluk:
            cma_feats.append(
                {
                    "type": "Feature",
                    "geometry": geom,
                    "properties": {
                        "geo_id": f"tngis:taluk:{lgd_t or taluk_name}",
                        "layer": "cma",
                        "name": f"{taluk_name} Taluk ({dist_name} District — Expanded CMA)",
                        "district": dist_name,
                        "taluk": taluk_name,
                        "admin_boundary_id": admin_id,
                        "boundary_scope": "CMA",
                        "category": "cma_taluk",
                        "source": "Tamil Nadu State Spatial Data Infrastructure (TNGIS)",
                        "license": "Government of Tamil Nadu Open Spatial Data",
                        "verification_status": "OFFICIAL_TNGIS_BOUNDARY",
                    },
                }
            )

    cma_raw_path = RAW_DIR / "cma" / "datameet_chennai_cma.geojson"
    if cma_raw_path.exists():
        for feat in read_json(cma_raw_path).get("features") or []:
            geom = feat.get("geometry")
            if geom:
                cma_feats.insert(
                    0,
                    {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "geo_id": "datameet:cma:chennai",
                            "layer": "cma",
                            "name": "Chennai Metropolitan Area (Core DataMeet Reference)",
                            "boundary_scope": "CMA",
                            "category": "cma",
                            "source": "DataMeet Chennai Municipal Spatial Data",
                            "license": "CC-BY-2.5 India / Open Civic Data",
                            "verification_status": "CIVIC_BOUNDARY_IMPORTED",
                        },
                    },
                )

    return {"zones": zones_idx, "wards": wards_idx, "taluks": taluks_idx, "cma_features": cma_feats}


def _in_indexed(lon: float, lat: float, poly: Dict[str, Any]) -> bool:
    s, w, n, e = poly["bbox"]
    return (s <= lat <= n and w <= lon <= e) and point_in_geojson_polygon(lon, lat, poly["geometry"])


def enrich_location_metadata(
    lon: float,
    lat: float,
    idx: Dict[str, Any],
    *,
    hint_district: Optional[str] = None,
    hint_taluk: Optional[str] = None,
) -> Dict[str, Any]:
    zone_label = None
    ward_label = None
    boundary_scope = None
    district = _normalize_district(hint_district)
    taluk = str(hint_taluk).strip().title() if hint_taluk else None
    admin_id = None
    inside_cma_taluk = False

    for w in idx["wards"]:
        if _in_indexed(lon, lat, w):
            ward_label = f"Ward {w['ward_no']}"
            zone_label = f"Zone {w['zone_no']} - {w['zone_name']}" if w["zone_no"] and w["zone_name"] else w["zone_name"]
            boundary_scope = "GCC"
            admin_id = f"GCC-Z{w['zone_no']}-W{w['ward_no']}"
            break

    if not boundary_scope:
        for z in idx["zones"]:
            if _in_indexed(lon, lat, z):
                zone_label = f"Zone {z['zone_no']} - {z['zone_name']}" if z["zone_no"] != "-" else z["zone_name"]
                boundary_scope = "GCC" if z["is_gcc"] else "CMA_OUTSIDE_GCC"
                admin_id = f"GCC-Z{z['zone_no']}" if z["is_gcc"] else None
                break

    for t in idx["taluks"]:
        if _in_indexed(lon, lat, t):
            district = t["district"]
            taluk = t["taluk"]
            admin_id = admin_id or t["admin_boundary_id"]
            inside_cma_taluk = bool(t["in_cma"])
            break

    if not boundary_scope:
        if inside_cma_taluk:
            boundary_scope = "CMA_OUTSIDE_GCC"
        elif lon >= 80.12 and 12.60 <= lat <= 13.45:
            # Preserve coastal harbour piers, beaches, and islands right along the Bay of Bengal CMA shoreline
            if 12.88 <= lat <= 13.22:
                boundary_scope = "GCC"
                district = district or "Chennai"
            else:
                boundary_scope = "CMA_OUTSIDE_GCC"
                district = district or ("Tiruvallur" if lat > 13.22 else "Chengalpattu")
        else:
            boundary_scope = "OUTSIDE_CMA"

    if boundary_scope == "GCC" and not district:
        district = "Chennai"

    return {
        "zone": zone_label,
        "ward": ward_label,
        "boundary_scope": boundary_scope,
        "district": district,
        "taluk": taluk,
        "admin_boundary_id": admin_id,
    }


def _classify_tngis_education_subcat(layer: str, props: Dict[str, Any]) -> Tuple[str, str]:
    if layer == "engineering_college":
        return "engineering_college", "Engineering College"
    if layer == "poly_technical_college":
        return "polytechnic", "Polytechnic Institution"
    if layer in ("community_skill_school", "community_farm_schools"):
        return "vocational", "Technical / Vocational Skill School"
    raw_cat = str(props.get("category_group") or props.get("category") or "").lower()
    raw_dir = str(props.get("directorate") or "").lower()
    raw_mgmt = str(props.get("managing_department") or props.get("management") or "").lower()
    mgmt_prefix = "Government" if "gov" in raw_mgmt or "panchayat" in raw_mgmt or "corp" in raw_mgmt else ("Aided" if "aided" in raw_mgmt else "Private Unaided")
    board = "CBSE" if "cbse" in raw_dir else ("ICSE" if "icse" in raw_dir else ("Matriculation" if "matric" in raw_dir else "State Board"))
    if "higher secondary" in raw_cat or "hr.sec" in raw_cat:
        return "school", f"{mgmt_prefix} {board} Higher Secondary School"
    if "high" in raw_cat:
        return "school", f"{mgmt_prefix} {board} High School"
    if "middle" in raw_cat or "upper" in raw_cat:
        return "school", f"{mgmt_prefix} Middle School"
    if "primary" in raw_cat:
        return "school", f"{mgmt_prefix} Primary School"
    return "school", f"{mgmt_prefix} {board} School"


def _classify_osm_education_subcat(name: str, tags: Dict[str, Any]) -> Tuple[str, str]:
    low = name.lower()
    am = (tags.get("amenity") or "").lower()
    if am == "university" or "university" in low or "iit madras" in low:
        return "university", "University / Institute of National Importance"
    if "medical college" in low or "dental college" in low:
        return "medical_college", "Medical / Dental College"
    if "engineering" in low or "institute of technology" in low:
        return "engineering_college", "Engineering / Technology College"
    if "iti" in low.split() or "industrial training" in low or "vocational" in low:
        return "vocational", "ITI / Vocational Training Institute"
    if "polytechnic" in low:
        return "polytechnic", "Polytechnic Institution"
    if am == "college" or "college" in low:
        if "arts" in low or "science" in low or "commerce" in low:
            return "college", "Arts & Science College"
        return "college", "College / Higher Education"
    if "cbse" in low:
        return "school", "CBSE School"
    if "icse" in low:
        return "school", "ICSE School"
    if "matric" in low:
        return "school", "Matriculation School"
    return "school", "School"


def _classify_health_subcat(layer: str, name: str, props: Dict[str, Any]) -> Tuple[str, str]:
    low = (name or "").lower()
    raw_type = str(props.get("health_fac") or props.get("category") or props.get("facility_type") or props.get("healthcare") or "").lower()
    if props.get("emergency") == "ambulance_station" or raw_type == "ambulance_station" or "ambulance" in low:
        return "ambulance_station", "Emergency Ambulance Station / Base"
    if "medical college" in low or "medical college" in raw_type:
        return "medical_college_hospital", "Medical College Hospital"
    if layer in ("phc", "tn_phc") or "uphc" in low or "primary health" in raw_type or "primary health" in low:
        return "phc", "Primary Health Centre (PHC / UPHC)"
    if layer == "chc" or "uchc" in low or "community health" in raw_type or "community health" in low:
        return "chc", "Community Health Centre (CHC)"
    if "maternity" in low or "birthing" in raw_type:
        return "maternity_centre", "Maternity / Child Care Hospital"
    if "diagnostic" in low or "laboratory" in raw_type or "scan" in low or "blood_bank" in raw_type:
        return "diagnostic_centre", "Diagnostic / Laboratory Centre"
    if "government" in low or "govt" in low or "taluk hospital" in low or "district hospital" in low or "general hospital" in low:
        return "government_hospital", "Government Hospital"
    if "clinic" in raw_type or "clinic" in low or "doctors" in raw_type:
        return "clinic", "Clinic / Outpatient Healthcare"
    return "hospital", "Hospital / Healthcare Facility"


def _parse_optional_capacity(raw_val: Any) -> Optional[int]:
    if raw_val is None:
        return None
    m = re.search(r"(\d{1,6})", str(raw_val))
    if not m:
        return None
    val = int(m.group(1))
    return val if 1 <= val <= 500000 else None


def _classify_osm_extended(name: str, tags: Dict[str, Any]) -> Optional[Tuple[str, str, str, Dict[str, Any]]]:
    low = (name or "").lower()
    am = (tags.get("amenity") or "").lower()
    office = (tags.get("office") or "").lower()
    emerg = (tags.get("emergency") or "").lower()
    hc = (tags.get("healthcare") or "").lower()
    shop = (tags.get("shop") or "").lower()
    leisure = (tags.get("leisure") or "").lower()
    tourism = (tags.get("tourism") or "").lower()
    natural = (tags.get("natural") or "").lower()
    railway = (tags.get("railway") or "").lower()
    station = (tags.get("station") or "").lower()
    aeroway = (tags.get("aeroway") or "").lower()
    harbour = (tags.get("harbour") or "").lower()
    power = (tags.get("power") or "").lower()
    man_made = (tags.get("man_made") or "").lower()
    landuse = (tags.get("landuse") or "").lower()
    bld = (tags.get("building") or "").lower()
    water = (tags.get("water") or "").lower()

    if am in ("school", "college", "university", "kindergarten"):
        cat, subcat = _classify_osm_education_subcat(name, tags)
        return "schools", cat, subcat, {}
    if am in ("hospital", "clinic", "doctors", "ambulance_station") or hc in ("hospital", "clinic", "laboratory", "birthing_centre", "blood_bank", "centre") or emerg == "ambulance_station":
        cat, subcat = _classify_health_subcat("osm", name, {"facility_type": am, "healthcare": hc, "emergency": emerg})
        return "hospitals", cat, subcat, {}
    if am == "fire_station":
        return "fire_stations", "fire_station", "Fire Station", {}
    if am == "police":
        return "police_stations", "police_station", "Police Station", {}
    if am in ("shelter", "social_facility") or emerg == "assembly_point":
        return "shelters", "shelter", "Disaster Shelter / Relief Assembly Point", {}
    if am in ("townhall", "courthouse", "public_building") or office == "government":
        cat, subcat = _classify_govt_subcat("osm", name, tags)
        return "government_buildings", cat, subcat, {}

    # Transport Hubs
    if aeroway in ("aerodrome", "terminal") or "airport" in low:
        return "transport_hubs", "airport", "Airport / Air Terminal", {
            "transit_mode": "AIRPORT",
            "operator_name": tags.get("operator") or "Airports Authority of India",
            "access_info": tags.get("iata") or tags.get("icao") or tags.get("addr:street"),
        }
    if am == "ferry_terminal" or harbour == "yes" or "port" in low and ("chennai port" in low or "kamarajar" in low or "ennore" in low or "harbour" in low or "ferry" in low):
        return "transport_hubs", "port_ferry", "Port / Harbour / Ferry Terminal", {
            "transit_mode": "PORT_FERRY",
            "operator_name": tags.get("operator"),
            "access_info": tags.get("addr:street"),
        }
    if station in ("subway", "light_rail") or tags.get("subway") == "yes" or ("metro" in low and railway in ("station", "halt")):
        return "transport_hubs", "metro_station", "Chennai Metro (CMRL) Station", {
            "transit_mode": "METRO",
            "operator_name": tags.get("operator") or "CMRL",
            "access_info": tags.get("network") or tags.get("line") or tags.get("addr:street"),
        }
    if railway in ("station", "halt"):
        return "transport_hubs", "railway_station", "Railway Station / Suburban Halt", {
            "transit_mode": "RAILWAY",
            "operator_name": tags.get("operator") or "Southern Railway",
            "access_info": tags.get("network") or tags.get("addr:street"),
        }
    if am == "bus_station":
        is_interchange = any(k in low for k in ("terminus", "cmbt", "kilambakkam", "kcbt", "mofussil", "interchange"))
        return "transport_hubs", "transport_interchange" if is_interchange else "bus_terminal", "Major Bus Terminus / Interchange" if is_interchange else "Bus Terminal / Depot", {
            "transit_mode": "INTERCHANGE" if is_interchange else "BUS_TERMINAL",
            "operator_name": tags.get("operator") or "MTC / TNSTC",
            "access_info": tags.get("addr:street"),
        }

    # Industrial & Utilities
    if power in ("plant", "substation"):
        return "industrial_utilities", "power_substation", "Power Generation Plant" if power == "plant" else "Electrical Substation", {
            "operator_name": tags.get("operator") or "TANGEDCO / TANTRANSCO",
            "hazard_classification": "HIGH_VOLTAGE",
            "voltage_or_capacity_info": tags.get("voltage") or tags.get("plant:output:electricity"),
        }
    if man_made in ("water_works", "wastewater_plant"):
        return "industrial_utilities", "water_treatment", "Water / Wastewater Treatment Plant", {
            "operator_name": tags.get("operator") or "CMWSSB / MetroWater",
            "hazard_classification": "WATER_TREATMENT_INFRA",
        }
    if man_made == "pumping_station" or water == "reservoir":
        return "industrial_utilities", "reservoir_pumping", "Reservoir / Pumping Station", {
            "operator_name": tags.get("operator") or "CMWSSB / PWD WRD",
            "hazard_classification": "WATER_INFRA",
        }
    if landuse == "industrial" or "sipcot" in low or "sidco" in low or "industrial estate" in low:
        return "industrial_utilities", "industrial_estate", "Industrial Estate / Manufacturing Park", {
            "operator_name": tags.get("operator"),
        }
    if bld == "warehouse" or "warehouse" in low or "cold storage" in low or "logistics" in low:
        return "industrial_utilities", "warehouse", "Warehouse / Logistics Facility", {
            "operator_name": tags.get("operator"),
        }
    if man_made == "works":
        return "industrial_utilities", "factory", "Manufacturing Plant / Factory", {
            "operator_name": tags.get("operator"),
        }

    # Crowded & Public Gathering Venues
    cap = _parse_optional_capacity(tags.get("capacity") or tags.get("seats"))
    op_status = "DISUSED" if (tags.get("disused") == "yes" or tags.get("abandoned") == "yes") else "OPERATIONAL"
    acc_info = _build_address([tags.get("opening_hours"), f"Wheelchair: {tags['wheelchair']}" if tags.get("wheelchair") else None, tags.get("addr:street")])
    cap_note = "Static design/listed capacity from source only — NOT real-time occupancy" if cap is not None else "No verified capacity record; never assume real-time occupancy"
    venue_extra_base = {"capacity": cap, "operating_status": op_status, "access_info": acc_info, "capacity_source_note": cap_note}

    if shop == "mall" or "mall" in low:
        return "public_gathering_venues", "mall", "Shopping Mall", {**venue_extra_base, "venue_type": "Shopping Mall"}
    if am in ("cinema", "theatre"):
        return "public_gathering_venues", "cinema_theatre", "Cinema / Multiplex" if am == "cinema" else "Theatre / Performing Arts", {**venue_extra_base, "venue_type": "Cinema / Theatre"}
    if leisure in ("stadium", "sports_centre"):
        return "public_gathering_venues", "stadium", "Cricket / Sports Stadium" if leisure == "stadium" else "Sports Complex / Arena", {**venue_extra_base, "venue_type": "Stadium / Sports Venue"}
    if am in ("conference_centre", "exhibition_centre"):
        return "public_gathering_venues", "convention_auditorium", "Convention / Exhibition Centre", {**venue_extra_base, "venue_type": "Convention / Exhibition Centre"}
    if am == "events_venue" or (am == "community_centre" and any(k in low for k in ("mahal", "mandapam", "wedding", "marriage", "kalyana", "banquet", "auditorium", "hall", "sabha"))):
        if "auditorium" in low or "sabha" in low:
            return "public_gathering_venues", "convention_auditorium", "Auditorium / Cultural Sabha", {**venue_extra_base, "venue_type": "Auditorium / Cultural Venue"}
        return "public_gathering_venues", "wedding_hall", "Wedding Hall / Kalyana Mandapam", {**venue_extra_base, "venue_type": "Wedding Hall / Event Venue"}
    if am == "community_centre":
        return "public_gathering_venues", "convention_auditorium", "Community Gathering Hall", {**venue_extra_base, "venue_type": "Community Gathering Hall"}
    if natural == "beach":
        return "public_gathering_venues", "park_beach_zoo", "Public Beach / Coastal Gathering Zone", {**venue_extra_base, "venue_type": "Beach / Coastal Zone"}
    if tourism in ("zoo", "theme_park") or leisure == "water_park":
        return "public_gathering_venues", "park_beach_zoo", "Zoo / Amusement Park", {**venue_extra_base, "venue_type": "Zoo / Amusement Park"}
    if leisure == "park":
        return "public_gathering_venues", "park_beach_zoo", "Public Park / Open Ground", {**venue_extra_base, "venue_type": "Public Park / Open Ground"}
    if tourism in ("attraction", "museum"):
        return "public_gathering_venues", "tourist_attraction", "Tourist Attraction / Museum", {**venue_extra_base, "venue_type": "Tourist Attraction / Museum"}
    if am == "marketplace":
        return "public_gathering_venues", "market", "Public Market / Shopping Bazaar", {**venue_extra_base, "venue_type": "Major Market / Bazaar"}
    if am == "place_of_worship":
        rel = (tags.get("religion") or "").title()
        sub = f"{rel} Place of Worship".strip() if rel else "Place of Worship"
        return "public_gathering_venues", "place_of_worship", sub, {**venue_extra_base, "venue_type": sub}
    return None


def _classify_govt_subcat(layer: str, name: str, props: Dict[str, Any]) -> Tuple[str, str]:
    low = (name or "").lower()
    cat = str(props.get("office_category") or props.get("cat") or props.get("office_type") or "").lower()
    if "collector" in low or "collector" in cat:
        return "collectorate", "District Collectorate / DRO Office"
    if "taluk office" in low or layer == "taluk_office" or "tahsildar" in low:
        return "taluk_office", "Taluk Office"
    if "secretariat" in low or "fort st" in low:
        return "secretariat", "State Secretariat / Administrative HQ"
    if "court" in low or "tribunal" in low or "magistrate" in low:
        return "court", "Court / Judicial Complex"
    if "municipal" in low or "corporation" in low or "ward office" in low or "zone office" in low or "ripon" in low or layer in ("gcc_zone_office", "gcc_ward_office", "gcc_region_office", "gcc_office_buildings"):
        return "municipal_office", "Municipal / Corporation Office"
    if "registrar" in low or layer == "registration_office" or "sro" in cat:
        return "registration_office", "Sub-Registrar / Revenue Office"
    if "tneb" in low or "tangedco" in low or layer == "tneb_section_office_gis":
        return "utility", "TANGEDCO / Public Utility Office"
    if "panchayat" in low or layer in ("village_panchayat_office", "block_office_tanfinet"):
        return "local_body_office", "Block / Panchayat Office"
    return "government_office", "Government Administrative Office"


def _build_address(parts: Iterable[Any]) -> Optional[str]:
    out = [str(p).strip() for p in parts if p is not None and str(p).strip() and str(p).strip().lower() not in {"none", "null", "na"}]
    return ", ".join(dict.fromkeys(out)) if out else None


def _valid_coord(lat: Any, lon: Any) -> bool:
    try:
        lf, gf = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return math.isfinite(lf) and math.isfinite(gf) and -90.0 <= lf <= 90.0 and -180.0 <= gf <= 180.0 and not (abs(lf) < 1e-5 and abs(gf) < 1e-5)


def run_cma_etl(*, force_download: bool = False) -> Dict[str, Any]:
    ensure_data_directories()
    TNGIS_RAW_DIR.mkdir(parents=True, exist_ok=True)
    OSM_CMA_RAW_DIR.mkdir(parents=True, exist_ok=True)

    now_ts = _now_iso()
    idx = build_spatial_indexes()

    # Load existing processed records per layer so valid historical records are never lost
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    missing_coords_audit: List[Dict[str, Any]] = []
    outside_cma_skipped: int = 0

    existing_layers = (
        "schools",
        "hospitals",
        "fire_stations",
        "police_stations",
        "shelters",
        "government_buildings",
        "public_gathering_venues",
        "transport_hubs",
        "industrial_utilities",
    )
    sources_by_category: Dict[str, set] = defaultdict(set)
    for lyr in existing_layers:
        existing_path = PROCESSED_DIR / f"{lyr}.geojson"
        if existing_path.exists():
            for feat in read_json(existing_path).get("features") or []:
                props = feat.get("properties") or {}
                geom = feat.get("geometry") or {"type": "Point", "coordinates": [props.get("longitude"), props.get("latitude")]}
                if _valid_coord(props.get("latitude"), props.get("longitude")):
                    buckets[lyr].append({"geometry": geom, "properties": dict(props)})

    # 1. Fetch & ingest TNGIS official WFS facility datasets across CMA
    tngis_specs = [
        # Educational
        ("schools", "schools", "generic_viewer:schools", "Tamil Nadu TNGIS / UDISE+ School Education", "Government of Tamil Nadu TNGIS Open Data"),
        ("schools", "gcc_schools", "generic_viewer:gcc_schools", "Tamil Nadu TNGIS / GCC Education Department", "Government of Tamil Nadu TNGIS Open Data"),
        ("schools", "engineering_college", "generic_viewer:engineering_college", "Tamil Nadu TNGIS / DOTE-Anna University", "Government of Tamil Nadu TNGIS Open Data"),
        ("schools", "poly_technical_college", "generic_viewer:poly_technical_college", "Tamil Nadu TNGIS / DOTE Polytechnic Directory", "Government of Tamil Nadu TNGIS Open Data"),
        ("schools", "community_skill_school", "generic_viewer:community_skill_school", "Tamil Nadu TNGIS / Skill Development", "Government of Tamil Nadu TNGIS Open Data"),
        ("schools", "community_farm_schools", "generic_viewer:community_farm_schools", "Tamil Nadu TNGIS / Agriculture Dept", "Government of Tamil Nadu TNGIS Open Data"),
        # Hospitals & Healthcare
        ("hospitals", "all_health_facilities", "generic_viewer:all_health_facilities", "Tamil Nadu TNGIS / Health & Family Welfare (NIN)", "Government of Tamil Nadu TNGIS Open Data"),
        ("hospitals", "health_facilities_nin", "generic_viewer:health_facilities", "Tamil Nadu TNGIS / Health NIN Directory", "Government of Tamil Nadu TNGIS Open Data"),
        ("hospitals", "phc", "generic_viewer:phc", "Tamil Nadu TNGIS / Primary Health Centres", "Government of Tamil Nadu TNGIS Open Data"),
        ("hospitals", "chc", "generic_viewer:chc", "Tamil Nadu TNGIS / Community Health Centres", "Government of Tamil Nadu TNGIS Open Data"),
        ("hospitals", "tn_phc", "generic_viewer:tn_phc", "Tamil Nadu TNGIS / DPH Rural & Urban PHCs", "Government of Tamil Nadu TNGIS Open Data"),
        # Emergency & Shelters
        ("fire_stations", "fire_stations", "generic_viewer:fire_stations", "Tamil Nadu TNGIS / TNFRS Fire & Rescue", "Government of Tamil Nadu TNGIS Open Data"),
        ("police_stations", "police_stations", "generic_viewer:police_stations", "Tamil Nadu TNGIS / TN Police Locations", "Government of Tamil Nadu TNGIS Open Data"),
        ("shelters", "multipurpose_evacuation_shelter", "generic_viewer:multipurpose_evacuation_shelter", "Tamil Nadu TNGIS / TNSDMA MPES Shelters", "Government of Tamil Nadu TNGIS Open Data"),
        # Government Buildings & Utilities
        ("government_buildings", "government_offices_location", "generic_viewer:government_offices_location", "Tamil Nadu TNGIS / Government Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "district_headquarters", "generic_viewer:district_headquarters", "Tamil Nadu TNGIS / District HQs", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "taluk_office", "generic_viewer:taluk_office", "Tamil Nadu TNGIS / Revenue Dept Taluk Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "revenue_divisional_office", "generic_viewer:revenue_divisional_office", "Tamil Nadu TNGIS / Revenue Divisional Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "registration_office", "tngis_basemap:basemap_registrar_offices_gis", "Tamil Nadu TNGIS / Registration Dept", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "block_office_tanfinet", "generic_viewer:block_office_tanfinet", "Tamil Nadu TNGIS / TANFINET Block Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "village_panchayat_office", "generic_viewer:village_panchayat_office", "Tamil Nadu TNGIS / RDPR Panchayat Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "gcc_office_buildings", "Pm_Gati_Sakthi:gcc_office_buildings", "Tamil Nadu TNGIS / PM Gati Shakti GCC Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "gcc_zone_office", "generic_viewer:gcc_zone_office", "Tamil Nadu TNGIS / GCC Zone Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "gcc_ward_office", "generic_viewer:gcc_ward_office", "Tamil Nadu TNGIS / GCC Ward Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "gcc_region_office", "generic_viewer:gcc_region_office", "Tamil Nadu TNGIS / GCC Region Offices", "Government of Tamil Nadu TNGIS Open Data"),
        ("government_buildings", "tneb_section_office_gis", "generic_viewer:tneb_section_office_gis", "Tamil Nadu TNGIS / TANGEDCO-TNEB Offices", "Government of Tamil Nadu TNGIS Open Data"),
        # Transport Hubs
        ("transport_hubs", "cmrl_metro_stations", "tngis_basemap:basemap_cmrl_metro_stations", "Tamil Nadu TNGIS / CMRL Metro Stations", "Government of Tamil Nadu TNGIS Open Data"),
        ("transport_hubs", "tnrd_bus_stands", "tngis_basemap:basemap_bus_stops", "Tamil Nadu TNGIS / TNRD Bus Stands & Stops", "Government of Tamil Nadu TNGIS Open Data"),
        ("transport_hubs", "tncsc_railheads", "generic_viewer:tncsc_railhead", "Tamil Nadu TNGIS / TNCSC Railheads", "Government of Tamil Nadu TNGIS Open Data"),
        ("transport_hubs", "pmgs_airport", "Pm_Gati_Sakthi:sipcot_pm_gatishakthi_airport_point", "Tamil Nadu TNGIS / PM Gati Shakti Airport", "Government of Tamil Nadu TNGIS Open Data"),
        ("transport_hubs", "pmgs_ports", "Pm_Gati_Sakthi:sipcot_pm_gatishakthi_port_point", "Tamil Nadu TNGIS / PM Gati Shakti Ports", "Government of Tamil Nadu TNGIS Open Data"),
        # Crowded & Public Gathering Places
        ("public_gathering_venues", "tngis_stadiums", "generic_viewer:stadiums", "Tamil Nadu TNGIS / SDAT Stadiums", "Government of Tamil Nadu TNGIS Open Data"),
        ("public_gathering_venues", "tngis_tourisms", "generic_viewer:tourisms", "Tamil Nadu TNGIS / TN Tourism Places", "Government of Tamil Nadu TNGIS Open Data"),
        ("public_gathering_venues", "gcc_community_halls", "Pm_Gati_Sakthi:gcc_community_hall", "Tamil Nadu TNGIS / GCC Community Halls", "Government of Tamil Nadu TNGIS Open Data"),
        ("public_gathering_venues", "regulated_markets", "generic_viewer:regulated_market", "Tamil Nadu TNGIS / Agricultural Marketing", "Government of Tamil Nadu TNGIS Open Data"),
        ("public_gathering_venues", "gcc_parks", "generic_viewer:gcc_parks", "Tamil Nadu TNGIS / GCC Parks", "Government of Tamil Nadu TNGIS Open Data"),
        # Industrial & Utilities
        ("industrial_utilities", "sipcot_outer", "generic_viewer:sipcot_estate_outer_boundary", "Tamil Nadu TNGIS / SIPCOT Industrial Estates", "Government of Tamil Nadu TNGIS Open Data"),
        ("industrial_utilities", "tn_substations", "generic_viewer:tn_substation", "Tamil Nadu TNGIS / TANGEDCO Substations", "Government of Tamil Nadu TNGIS Open Data"),
        ("industrial_utilities", "metro_water_wtp", "generic_viewer:metro_water_stations", "Tamil Nadu TNGIS / CMWSSB Water Treatment Plants", "Government of Tamil Nadu TNGIS Open Data"),
        ("industrial_utilities", "cmwssb_wds", "land_stack:water_distribution_stations", "Tamil Nadu TNGIS / CMWSSB Water Distribution Stations", "Government of Tamil Nadu TNGIS Open Data"),
        ("industrial_utilities", "pwd_reservoirs", "generic_viewer:reservoir", "Tamil Nadu TNGIS / WRD Major Reservoirs", "Government of Tamil Nadu TNGIS Open Data"),
    ]

    for target_layer, slug, wfs_name, src_label, license_label in tngis_specs:
        raw_data = fetch_tngis_layer(wfs_name, TNGIS_RAW_DIR / f"tngis_{slug}.json", force=force_download)
        feats = raw_data.get("features") or []
        for idx_i, f in enumerate(feats):
            props = f.get("properties") or {}
            geom = f.get("geometry")
            raw_name = (
                props.get("name")
                or props.get("name_of_th")
                or props.get("facility_n")
                or props.get("office_name")
                or props.get("offcname1")
                or props.get("ps_name")
                or props.get("section_name")
                or props.get("tourism_spot_name")
                or props.get("sub_station")
                or props.get("plant_name")
                or props.get("name_of_the_wds_hw")
                or props.get("reservoir_name")
                or props.get("sipcot_name")
                or props.get("railhead_name")
                or props.get("facility_description")
                or props.get("location")
                or props.get("panchayat_name")
                or props.get("block_name")
                or props.get("cat")
            )
            name = str(raw_name).strip() if raw_name else ""
            if not name:
                if slug == "gcc_ward_office" and props.get("ward_no"):
                    name = f"GCC Ward {props.get('ward_no')} Office ({props.get('area_name') or 'Chennai'})"
                elif slug == "gcc_zone_office" and props.get("zone_no"):
                    name = f"GCC Zone {props.get('zone_no')} Office ({props.get('area_name') or 'Chennai'})"
                elif slug == "gcc_region_office" and props.get("region"):
                    name = f"GCC {props.get('region')} Regional Office"
                elif slug == "gcc_community_halls":
                    name = f"GCC Community Hall (Zone {props.get('zone_no') or '-'}, Ward {props.get('ward_no') or '-'})"
                elif slug == "gcc_parks":
                    park_loc = props.get("area_name") or props.get("street_name") or props.get("locality_name")
                    if not park_loc:
                        continue
                    name = f"GCC Park — {park_loc}"
                elif slug == "regulated_markets":
                    addr_r = str(props.get("address") or "").strip()
                    name = addr_r.split(",")[0].strip() if addr_r else f"Regulated Market ({props.get('district') or 'CMA'})"
                    if "market" not in name.lower():
                        name = f"Regulated Market — {name}"
                elif slug == "taluk_office" and props.get("name"):
                    name = f"Taluk Office, {props.get('name')}"
                else:
                    continue

            if slug == "taluk_office" and "taluk" not in name.lower():
                name = f"{name} Taluk Office"
            if slug == "village_panchayat_office" and "panchayat" not in name.lower():
                name = f"{name} Village Panchayat Office"
            if slug == "block_office_tanfinet" and "block" not in name.lower():
                name = f"{name} Block Development Office"
            if slug == "police_stations" and "police" not in name.lower():
                name = f"{name} Police Station"
            if slug == "fire_stations" and "fire" not in name.lower():
                name = f"{name} Fire & Rescue Station"

            pts = iter_geojson_lon_lat(geom) if isinstance(geom, dict) else []
            cent = centroid_of_coords(pts) if pts else None
            if not cent and _valid_coord(props.get("latitude") or props.get("latitute"), props.get("longitude") or props.get("longtitude")):
                cent = (float(props.get("longitude") or props.get("longtitude")), float(props.get("latitude") or props.get("latitute")))
                geom = {"type": "Point", "coordinates": [cent[0], cent[1]]}

            if not cent or not _valid_coord(cent[1], cent[0]):
                missing_coords_audit.append({"layer": target_layer, "source_slug": slug, "name": name, "source_record_id": str(props.get("dept_code") or props.get("object_id") or idx_i), "reason": "Missing/invalid coordinates in TNGIS"})
                continue

            lon, lat = cent
            if not (EXPANDED_CMA_BBOX[0] <= lat <= EXPANDED_CMA_BBOX[2] and EXPANDED_CMA_BBOX[1] <= lon <= EXPANDED_CMA_BBOX[3]):
                continue

            hint_dist = props.get("district") or props.get("d_name") or props.get("district_name") or props.get("district_n") or props.get("distname1") or props.get("corporation")
            hint_taluk = props.get("block") or props.get("block_name") or props.get("sub_district_name")
            loc_meta = enrich_location_metadata(lon, lat, idx, hint_district=hint_dist, hint_taluk=hint_taluk)
            if loc_meta["boundary_scope"] == "OUTSIDE_CMA":
                outside_cma_skipped += 1
                continue

            src_rec_id = str(props.get("dept_code") or props.get("nin_no") or props.get("nin_id") or props.get("sub_station_id") or props.get("wds_id") or props.get("railhead_id") or props.get("facility_id") or props.get("object_id") or props.get("objectid") or props.get("gid") or props.get("id") or f"{slug}-{idx_i}")
            geo_id = f"tngis:{slug}:{src_rec_id}"

            extra_fields: Dict[str, Any] = {}
            if target_layer == "schools":
                cat, subcat = _classify_tngis_education_subcat(slug, props)
            elif target_layer == "hospitals":
                cat, subcat = _classify_health_subcat(slug, name, props)
            elif target_layer == "government_buildings":
                cat, subcat = _classify_govt_subcat(slug, name, props)
            elif target_layer == "fire_stations":
                cat, subcat = "fire_station", "Fire & Rescue Station"
            elif target_layer == "police_stations":
                cat, subcat = "police_station", "Police Station"
            elif target_layer == "transport_hubs":
                if slug == "cmrl_metro_stations":
                    cat, subcat = "metro_station", "CMRL Metro Rail Station"
                    extra_fields = {"transit_mode": "METRO", "operator_name": "CMRL"}
                elif slug == "tncsc_railheads":
                    cat, subcat = "railway_station", "TNCSC Freight / Railway Head"
                    extra_fields = {"transit_mode": "RAILWAY", "operator_name": "Southern Railway / TNCSC"}
                elif slug == "pmgs_airport":
                    cat, subcat = "airport", "International Airport"
                    extra_fields = {"transit_mode": "AIRPORT", "operator_name": "Airports Authority of India"}
                elif slug == "pmgs_ports":
                    cat, subcat = "port_ferry", "Major Seaport Terminal"
                    extra_fields = {"transit_mode": "PORT_FERRY", "operator_name": "Chennai Port / Kamarajar Port"}
                else:
                    cat, subcat = "bus_terminal", "TNRD / MTC Bus Stand"
                    extra_fields = {"transit_mode": "BUS_TERMINAL", "operator_name": "MTC / TNSTC"}
            elif target_layer == "public_gathering_venues":
                if slug == "tngis_stadiums":
                    cat, subcat = "stadium", "Sports Stadium / Academy"
                    vtype = "Stadium / Sports Venue"
                elif slug == "gcc_community_halls":
                    cat, subcat = "wedding_hall", "GCC Community / Event Hall"
                    vtype = "Community / Wedding Hall"
                elif slug == "regulated_markets":
                    cat, subcat = "market", "TN Regulated Agricultural Market"
                    vtype = "Major Market"
                elif slug == "gcc_parks":
                    cat, subcat = "park_beach_zoo", "GCC Public Park"
                    vtype = "Public Park / Open Ground"
                else:
                    tlow = name.lower()
                    if any(k in tlow for k in ("temple", "church", "mosque", "masjid", "kovil", "perumal", "amman")):
                        cat, subcat, vtype = "place_of_worship", "Heritage Temple / Place of Worship", "Place of Worship"
                    elif "beach" in tlow:
                        cat, subcat, vtype = "park_beach_zoo", "Tourist Beachfront", "Beach / Coastal Zone"
                    else:
                        cat, subcat, vtype = "tourist_attraction", "Official TN Tourism Attraction", "Tourist Attraction"
                extra_fields = {
                    "venue_type": vtype,
                    "capacity": None,
                    "operating_status": "OPERATIONAL",
                    "access_info": _build_address([props.get("street_name"), props.get("area_name"), props.get("address")]),
                    "capacity_source_note": "No verified capacity record; never assume real-time occupancy",
                }
            elif target_layer == "industrial_utilities":
                if slug == "sipcot_outer":
                    cat, subcat = "industrial_estate", "SIPCOT Industrial Estate"
                    extra_fields = {"operator_name": "SIPCOT"}
                elif slug == "tn_substations":
                    cat, subcat = "power_substation", "TANGEDCO Electrical Substation"
                    vr = str(props.get("volt_ratio") or "").strip()
                    extra_fields = {
                        "operator_name": props.get("circle_name") or "TANGEDCO / TANTRANSCO",
                        "hazard_classification": "HIGH_VOLTAGE",
                        "voltage_or_capacity_info": f"{vr} kV" if vr else None,
                    }
                elif slug == "metro_water_wtp":
                    cat, subcat = "water_treatment", "CMWSSB Water Treatment / MetroWater Plant"
                    extra_fields = {
                        "operator_name": "CMWSSB / MetroWater",
                        "hazard_classification": "WATER_TREATMENT_INFRA",
                        "voltage_or_capacity_info": props.get("pipe_type"),
                    }
                elif slug == "cmwssb_wds":
                    cat, subcat = "reservoir_pumping", "CMWSSB Water Distribution / Pumping Station"
                    extra_fields = {
                        "operator_name": "CMWSSB / MetroWater",
                        "hazard_classification": "WATER_INFRA",
                        "voltage_or_capacity_info": f"Source: {props.get('name_of_the_source')}" if props.get("name_of_the_source") else None,
                    }
                else:
                    cat, subcat = "reservoir_pumping", "Major Reservoir (PWD / WRD)"
                    extra_fields = {"operator_name": "Tamil Nadu WRD", "hazard_classification": "RESERVOIR_FLOOD_NODE"}
            else:
                cat, subcat = "shelter", "Multipurpose Evacuation Shelter (TNSDMA)"

            capacity = None
            if target_layer == "shelters" and props.get("buildings"):
                m = re.search(r"\((\d+)\)", str(props.get("buildings")))
                if m:
                    capacity = int(m.group(1))

            address = _build_address([
                props.get("address"),
                props.get("streetname") or props.get("street_name") or props.get("road_name"),
                props.get("area_name") or props.get("habitation") or props.get("location") or props.get("town_municipality"),
                props.get("block") or props.get("block_name") or loc_meta["taluk"],
                loc_meta["district"],
            ])

            buckets[target_layer].append({
                "geometry": geom,
                "properties": {
                    "geo_id": geo_id,
                    "facility_id": f"TNGIS-{slug.upper()}-{src_rec_id}",
                    "layer": target_layer,
                    "name": name[:240],
                    "alt_names": None,
                    "address": address,
                    "latitude": round(lat, 6),
                    "longitude": round(lon, 6),
                    "district": loc_meta["district"],
                    "taluk": loc_meta["taluk"],
                    "locality": str(props.get("habitation") or props.get("area_name") or props.get("town_municipality") or props.get("location") or "").strip() or None,
                    "admin_boundary_id": loc_meta["admin_boundary_id"],
                    "zone": loc_meta["zone"],
                    "ward": loc_meta["ward"],
                    "boundary_scope": loc_meta["boundary_scope"],
                    "category": cat,
                    "subcategory": subcat,
                    "geometry_type": geom.get("type") if isinstance(geom, dict) else "Point",
                    "management_type": props.get("managing_department") or props.get("management") or props.get("type"),
                    "capacity": capacity,
                    **extra_fields,
                    "source": src_label,
                    "source_record_id": src_rec_id,
                    "license": license_label,
                    "collection_date": now_ts,
                    "last_verified_date": now_ts[:10],
                    "data_classification": "REAL DATA (OFFICIAL_TNGIS)",
                    "verification_status": "OFFICIAL_TNGIS_VERIFIED",
                },
            })

    # 1B. Specialized TNGIS Multi-Category Layers: Sensitive Places (Arts/Science Colleges, Temples, Mosques, Churches, Bus Stands)
    sens_raw = fetch_tngis_layer("generic_viewer:sensitive_places_institution_religious_bus_stand", TNGIS_RAW_DIR / "tngis_sensitive_places.json", force=force_download)
    for idx_i, f in enumerate(sens_raw.get("features") or []):
        props = f.get("properties") or {}
        geom = f.get("geometry")
        name = str(props.get("name") or "").strip()
        if not name:
            continue
        pts = iter_geojson_lon_lat(geom) if isinstance(geom, dict) else []
        cent = centroid_of_coords(pts) if pts else None
        if not cent or not _valid_coord(cent[1], cent[0]):
            continue
        lon, lat = cent
        if not (EXPANDED_CMA_BBOX[0] <= lat <= EXPANDED_CMA_BBOX[2] and EXPANDED_CMA_BBOX[1] <= lon <= EXPANDED_CMA_BBOX[3]):
            continue
        loc_meta = enrich_location_metadata(lon, lat, idx)
        if loc_meta["boundary_scope"] == "OUTSIDE_CMA":
            outside_cma_skipped += 1
            continue
        slayer = str(props.get("layer") or "").lower()
        stype = str(props.get("type") or "").strip()
        src_rec_id = str(props.get("code") or props.get("object_id") or props.get("id") or idx_i)
        extra_s: Dict[str, Any] = {}
        if "arts" in slayer:
            target_l, cat_s, sub_s = "schools", "college", "Arts & Science College"
        elif "engineering" in slayer:
            target_l, cat_s, sub_s = "schools", "engineering_college", "Engineering College"
        elif "polytechnic" in slayer:
            target_l, cat_s, sub_s = "schools", "polytechnic", "Polytechnic Institution"
        elif slayer == "school":
            target_l, cat_s, sub_s = "schools", "school", stype or "School"
        elif "bus stand" in slayer:
            target_l, cat_s, sub_s = "transport_hubs", "bus_terminal", "Bus Terminal / Stand"
            extra_s = {"transit_mode": "BUS_TERMINAL", "operator_name": "MTC / TNSTC"}
        elif slayer in ("waqf", "temple", "church"):
            target_l, cat_s = "public_gathering_venues", "place_of_worship"
            sub_s = "Mosque / Waqf Institution" if slayer == "waqf" else ("Temple" if slayer == "temple" else "Church")
            extra_s = {
                "venue_type": sub_s,
                "capacity": None,
                "operating_status": "OPERATIONAL",
                "capacity_source_note": "No verified capacity record; never assume real-time occupancy",
            }
        else:
            continue
        buckets[target_l].append({
            "geometry": geom,
            "properties": {
                "geo_id": f"tngis:sens:{src_rec_id}:{idx_i}",
                "facility_id": f"TNGIS-SENS-{src_rec_id}",
                "layer": target_l,
                "name": name[:240],
                "alt_names": None,
                "address": _build_address([loc_meta["taluk"], loc_meta["district"]]),
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "district": loc_meta["district"],
                "taluk": loc_meta["taluk"],
                "locality": None,
                "admin_boundary_id": loc_meta["admin_boundary_id"],
                "zone": loc_meta["zone"],
                "ward": loc_meta["ward"],
                "boundary_scope": loc_meta["boundary_scope"],
                "category": cat_s,
                "subcategory": sub_s,
                "geometry_type": geom.get("type") if isinstance(geom, dict) else "Point",
                **extra_s,
                "source": "Tamil Nadu TNGIS / State Sensitive Places Directory",
                "source_record_id": src_rec_id,
                "license": "Government of Tamil Nadu TNGIS Open Data",
                "collection_date": now_ts,
                "last_verified_date": now_ts[:10],
                "data_classification": "REAL DATA (OFFICIAL_TNGIS)",
                "verification_status": "OFFICIAL_TNGIS_VERIFIED",
            },
        })

    # 1C. TNGIS Major Manufacturing Factories (RED/ORANGE Large/Medium non-healthcare) + Distinct SIPCOT Estates
    sip_raw = fetch_tngis_layer("generic_viewer:sipcot_estate", TNGIS_RAW_DIR / "tngis_sipcot_plots.json", force=force_download)
    sip_groups: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
    for f in sip_raw.get("features") or []:
        props = f.get("properties") or {}
        sname = str(props.get("sipcot_name") or "").strip()
        pts = iter_geojson_lon_lat(f.get("geometry") or {})
        cent = centroid_of_coords(pts) if pts else None
        if sname and cent and _valid_coord(cent[1], cent[0]):
            sip_groups[sname].append(cent)
    for sname, pts_list in sip_groups.items():
        avg_lon = sum(p[0] for p in pts_list) / len(pts_list)
        avg_lat = sum(p[1] for p in pts_list) / len(pts_list)
        loc_meta = enrich_location_metadata(avg_lon, avg_lat, idx)
        if loc_meta["boundary_scope"] != "OUTSIDE_CMA":
            buckets["industrial_utilities"].append({
                "geometry": {"type": "Point", "coordinates": [round(avg_lon, 6), round(avg_lat, 6)]},
                "properties": {
                    "geo_id": f"tngis:sipcot_agg:{_norm_name(sname)}",
                    "facility_id": f"TNGIS-SIPCOT-{_norm_name(sname).upper().replace(' ', '_')}",
                    "layer": "industrial_utilities",
                    "name": f"SIPCOT Industrial Estate — {sname}" if "sipcot" not in sname.lower() else sname,
                    "alt_names": None,
                    "address": _build_address([loc_meta["taluk"], loc_meta["district"]]),
                    "latitude": round(avg_lat, 6),
                    "longitude": round(avg_lon, 6),
                    "district": loc_meta["district"],
                    "taluk": loc_meta["taluk"],
                    "locality": sname,
                    "admin_boundary_id": loc_meta["admin_boundary_id"],
                    "zone": loc_meta["zone"],
                    "ward": loc_meta["ward"],
                    "boundary_scope": loc_meta["boundary_scope"],
                    "category": "industrial_estate",
                    "subcategory": "SIPCOT Industrial Park",
                    "geometry_type": "Point",
                    "operator_name": "SIPCOT",
                    "source": "Tamil Nadu TNGIS / SIPCOT Industrial Estates",
                    "source_record_id": sname,
                    "license": "Government of Tamil Nadu TNGIS Open Data",
                    "collection_date": now_ts,
                    "last_verified_date": now_ts[:10],
                    "data_classification": "REAL DATA (OFFICIAL_TNGIS)",
                    "verification_status": "OFFICIAL_TNGIS_VERIFIED",
                },
            })

    ind_raw = fetch_tngis_layer("generic_viewer:industry_cad_matched", TNGIS_RAW_DIR / "tngis_industry_cad.json", force=force_download)
    seen_ind_keys = set()
    for idx_i, f in enumerate(ind_raw.get("features") or []):
        props = f.get("properties") or {}
        iname = str(props.get("industry_name") or "").strip()
        cls_size = str(props.get("classification") or "").strip()
        ind_cat = str(props.get("category") or "").strip().upper()
        ind_type = str(props.get("industry_type") or "").strip()
        if not iname or cls_size not in ("Large", "Medium"):
            continue
        if "health" in ind_type.lower() or "hospital" in iname.lower():
            continue
        pts = iter_geojson_lon_lat(f.get("geometry") or {})
        cent = centroid_of_coords(pts) if pts else None
        if not cent or not _valid_coord(cent[1], cent[0]):
            continue
        lon, lat = cent
        if not (EXPANDED_CMA_BBOX[0] <= lat <= EXPANDED_CMA_BBOX[2] and EXPANDED_CMA_BBOX[1] <= lon <= EXPANDED_CMA_BBOX[3]):
            continue
        loc_meta = enrich_location_metadata(lon, lat, idx, hint_district=props.get("revenue_district"), hint_taluk=props.get("tname"))
        if loc_meta["boundary_scope"] == "OUTSIDE_CMA":
            continue
        dk = (_norm_name(iname), loc_meta["taluk"])
        if dk in seen_ind_keys:
            continue
        seen_ind_keys.add(dk)
        src_rec_id = str(props.get("ind_id") or props.get("object_id") or idx_i)
        buckets["industrial_utilities"].append({
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            "properties": {
                "geo_id": f"tngis:ind:{src_rec_id}",
                "facility_id": f"TNGIS-IND-{src_rec_id}",
                "layer": "industrial_utilities",
                "name": iname[:240],
                "alt_names": None,
                "address": str(props.get("industry_address") or "")[:300] or _build_address([props.get("vname"), loc_meta["taluk"], loc_meta["district"]]),
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "district": loc_meta["district"],
                "taluk": loc_meta["taluk"],
                "locality": str(props.get("vname") or "").strip() or None,
                "admin_boundary_id": loc_meta["admin_boundary_id"],
                "zone": loc_meta["zone"],
                "ward": loc_meta["ward"],
                "boundary_scope": loc_meta["boundary_scope"],
                "category": "factory",
                "subcategory": f"{cls_size} Scale Industry ({ind_cat or 'REGULATED'})",
                "geometry_type": "Point",
                "hazard_classification": ind_cat or None,
                "operator_name": iname[:120],
                "source": "Tamil Nadu TNGIS / TNPCB Industrial Registry",
                "source_record_id": src_rec_id,
                "license": "Government of Tamil Nadu TNGIS Open Data",
                "collection_date": now_ts,
                "last_verified_date": now_ts[:10],
                "data_classification": "REAL DATA (OFFICIAL_TNGIS)",
                "verification_status": "OFFICIAL_TNGIS_VERIFIED",
            },
        })

    # 2. Fetch & ingest OSM Overpass features across full 4-quadrant CMA envelope
    osm_elements = fetch_osm_overpass_chunked(force=force_download)
    for el in osm_elements:
        tags = el.get("tags") or {}
        name = str(tags.get("name:en") or tags.get("name") or "").strip()
        if not name:
            continue
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if not _valid_coord(lat, lon):
            continue
        lat_f, lon_f = float(lat), float(lon)
        if not (EXPANDED_CMA_BBOX[0] <= lat_f <= EXPANDED_CMA_BBOX[2] and EXPANDED_CMA_BBOX[1] <= lon_f <= EXPANDED_CMA_BBOX[3]):
            continue

        loc_meta = enrich_location_metadata(lon_f, lat_f, idx, hint_district=tags.get("addr:district"))
        if loc_meta["boundary_scope"] == "OUTSIDE_CMA":
            outside_cma_skipped += 1
            continue

        classified = _classify_osm_extended(name, tags)
        if not classified:
            continue
        target_layer, cat, subcat, extra_osm = classified

        osm_ref = f"{el['type']}/{el['id']}"
        addr = _build_address([tags.get("addr:full"), tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb") or tags.get("addr:city"), tags.get("addr:postcode")])
        buckets[target_layer].append({
            "geometry": {"type": "Point", "coordinates": [round(lon_f, 6), round(lat_f, 6)]},
            "properties": {
                "geo_id": f"osm:{osm_ref}",
                "facility_id": f"OSM-{el['type'].upper()}-{el['id']}",
                "layer": target_layer,
                "name": name[:240],
                "alt_names": tags.get("alt_name") or tags.get("short_name"),
                "address": addr,
                "latitude": round(lat_f, 6),
                "longitude": round(lon_f, 6),
                "district": loc_meta["district"],
                "taluk": loc_meta["taluk"],
                "locality": tags.get("addr:suburb") or tags.get("addr:neighbourhood") or tags.get("addr:city"),
                "admin_boundary_id": loc_meta["admin_boundary_id"],
                "zone": loc_meta["zone"],
                "ward": loc_meta["ward"],
                "boundary_scope": loc_meta["boundary_scope"],
                "category": cat,
                "subcategory": subcat,
                "geometry_type": "Point",
                **extra_osm,
                "source": "OpenStreetMap Contributors (Overpass CMA)",
                "source_record_id": osm_ref,
                "license": "ODbL 1.0",
                "collection_date": now_ts,
                "last_verified_date": None,
                "data_classification": "REAL DATA (COMMUNITY_MAPPED)",
                "verification_status": "COMMUNITY_MAPPED_UNVERIFIED",
            },
        })

    # 3. Add verified official UDISE+ institutional supplement records (e.g. R.M.K. Residential SSS)
    for sup in RMK_VERIFIED_INSTITUTION_SUPPLEMENTS:
        loc_meta = enrich_location_metadata(sup["longitude"], sup["latitude"], idx, hint_district=sup["district"], hint_taluk=sup["taluk"])
        buckets[sup["layer"]].append({
            "geometry": {"type": "Point", "coordinates": [sup["longitude"], sup["latitude"]]},
            "properties": {
                **sup,
                "alt_names": json.dumps(sup["alt_names"]),
                "admin_boundary_id": loc_meta["admin_boundary_id"],
                "zone": loc_meta["zone"],
                "ward": loc_meta["ward"],
                "boundary_scope": loc_meta["boundary_scope"] if loc_meta["boundary_scope"] != "OUTSIDE_CMA" else "CMA_OUTSIDE_GCC",
                "geometry_type": "Point",
                "collection_date": now_ts,
                "last_verified_date": now_ts[:10],
                "data_classification": "REAL DATA (OFFICIAL_DIRECTORY)",
            },
        })

    # 4. Spatial Cross-Source Reconciliation & Deduplication (preserves distinct nearby campuses!)
    dedup_stats: Dict[str, Dict[str, int]] = {}
    layer_reports: Dict[str, Any] = {}
    audit_unverified: List[Dict[str, Any]] = []
    district_dist: Dict[str, Counter] = defaultdict(Counter)

    district_rollup: Dict[str, Counter] = defaultdict(Counter)

    VERIF_RANK = {
        "MULTI_SOURCE_VERIFIED": 4,
        "OFFICIAL_TNGIS_VERIFIED": 3,
        "OFFICIAL_DIRECTORY_VERIFIED": 2,
        "CIVIC_BOUNDARY_IMPORTED": 2,
        "COMMUNITY_MAPPED_UNVERIFIED": 1,
    }

    for lyr in existing_layers:
        raw_feats = buckets[lyr]
        # Prefer higher-authority verification entries first
        raw_feats.sort(key=lambda ft: VERIF_RANK.get(ft["properties"].get("verification_status"), 0), reverse=True)

        accepted: List[Dict[str, Any]] = []
        grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        seen_geo_ids = set()
        merged_count = 0

        for feat in raw_feats:
            p = dict(feat["properties"])
            gid = str(p.get("geo_id"))
            if not gid or gid in seen_geo_ids:
                merged_count += 1
                continue

            lat_f, lon_f = float(p["latitude"]), float(p["longitude"])
            # Backfill district/taluk/admin_id for pre-existing GCC rows if missing
            if not p.get("district") or not p.get("admin_boundary_id"):
                meta = enrich_location_metadata(lon_f, lat_f, idx, hint_district=p.get("district"), hint_taluk=p.get("taluk"))
                p["district"] = p.get("district") or meta["district"]
                p["taluk"] = p.get("taluk") or meta["taluk"]
                p["admin_boundary_id"] = p.get("admin_boundary_id") or meta["admin_boundary_id"]
                p["zone"] = p.get("zone") or meta["zone"]
                p["ward"] = p.get("ward") or meta["ward"]
                if p.get("boundary_scope") != "GCC" and meta["boundary_scope"] != "OUTSIDE_CMA":
                    p["boundary_scope"] = meta["boundary_scope"]

            norm = _norm_name(p.get("name") or "", strip_trailing_admin=True)
            gx, gy = int(round(lat_f / 0.002)), int(round(lon_f / 0.002))

            matched_idx = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for cand_i in grid.get((gx + dx, gy + dy), []):
                        cp = accepted[cand_i]["properties"]
                        dist_m = haversine_m(lat_f, lon_f, cp["latitude"], cp["longitude"])
                        if dist_m > 180.0:
                            continue
                        cnorm = _norm_name(cp.get("name") or "", strip_trailing_admin=True)
                        sim = _token_similarity(norm, cnorm)
                        # Merge same facility across sources, NEVER collapse distinct campuses like RMK Engg vs RMD Engg
                        if norm == cnorm or sim >= 0.78:
                            matched_idx = cand_i
                            break
                    if matched_idx is not None:
                        break
                if matched_idx is not None:
                    break

            if matched_idx is not None:
                merged_count += 1
                cp = accepted[matched_idx]["properties"]
                if cp.get("source") and p.get("source") and p["source"] != cp["source"]:
                    cp["verification_status"] = "MULTI_SOURCE_VERIFIED"
                    cp["last_verified_date"] = now_ts[:10]
                # Collect alt names cleanly
                existing_alts = []
                if cp.get("alt_names"):
                    try:
                        parsed = json.loads(cp["alt_names"]) if str(cp["alt_names"]).startswith("[") else [cp["alt_names"]]
                        existing_alts.extend(parsed)
                    except Exception:
                        existing_alts.append(str(cp["alt_names"]))
                if p.get("name") and p["name"] != cp.get("name") and p["name"] not in existing_alts:
                    existing_alts.append(p["name"])
                if p.get("alt_names") and str(p["alt_names"]) not in existing_alts:
                    existing_alts.append(str(p["alt_names"]))
                if existing_alts:
                    cp["alt_names"] = json.dumps(list(dict.fromkeys(existing_alts)))
                if not cp.get("address") and p.get("address"):
                    cp["address"] = p["address"]
                if not cp.get("source_record_id") and p.get("source_record_id"):
                    cp["source_record_id"] = p["source_record_id"]
                continue

            # Attach canonical searchable aliases if registered
            canon_alts = CANONICAL_ALT_NAMES.get(norm)
            if canon_alts:
                cur_alts = []
                if p.get("alt_names"):
                    try:
                        cur_alts = json.loads(p["alt_names"]) if str(p["alt_names"]).startswith("[") else [p["alt_names"]]
                    except Exception:
                        cur_alts = [str(p["alt_names"])]
                p["alt_names"] = json.dumps(list(dict.fromkeys([*cur_alts, *canon_alts])))

            seen_geo_ids.add(gid)
            accepted.append({"type": "Feature", "geometry": feat["geometry"], "properties": p})
            grid[(gx, gy)].append(len(accepted) - 1)

        out_fc = {
            "type": "FeatureCollection",
            "name": f"chennai_{lyr}",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
            "features": accepted,
        }
        write_json(PROCESSED_DIR / f"{lyr}.geojson", out_fc)

        cat_counts = Counter()
        subcat_counts = Counter()
        verif_counts = Counter()
        for ft in accepted:
            pr = ft["properties"]
            cat = pr.get("category") or lyr
            cat_counts[cat] += 1
            subcat_counts[pr.get("subcategory") or cat] += 1
            vs = pr.get("verification_status") or "COMMUNITY_MAPPED_UNVERIFIED"
            verif_counts[vs] += 1
            dist_k = pr.get("district") or "Unspecified"
            district_dist[dist_k][lyr] += 1
            if pr.get("source"):
                sources_by_category[lyr].add(str(pr.get("source")))
            if lyr == "schools":
                if cat == "school":
                    district_rollup[dist_k]["total_schools"] += 1
                else:
                    district_rollup[dist_k]["total_colleges"] += 1
            elif lyr == "hospitals":
                if cat == "ambulance_station":
                    district_rollup[dist_k]["total_emergency_facilities"] += 1
                else:
                    district_rollup[dist_k]["total_hospitals"] += 1
            elif lyr == "public_gathering_venues":
                district_rollup[dist_k]["total_public_gathering_places"] += 1
                if cat in ("mall", "cinema_theatre"):
                    district_rollup[dist_k]["total_malls_and_theatres"] += 1
                elif cat == "stadium":
                    district_rollup[dist_k]["total_stadiums_and_sports"] += 1
            elif lyr == "transport_hubs":
                district_rollup[dist_k]["total_transport_hubs"] += 1
            elif lyr == "government_buildings":
                district_rollup[dist_k]["total_government_facilities"] += 1
            elif lyr in ("fire_stations", "police_stations", "shelters"):
                district_rollup[dist_k]["total_emergency_facilities"] += 1
            elif lyr == "industrial_utilities":
                district_rollup[dist_k]["total_industrial_and_utilities"] += 1
            if vs == "COMMUNITY_MAPPED_UNVERIFIED" and len(audit_unverified) < 500:
                audit_unverified.append({
                    "layer": lyr,
                    "name": pr.get("name"),
                    "district": pr.get("district"),
                    "taluk": pr.get("taluk"),
                    "latitude": pr.get("latitude"),
                    "longitude": pr.get("longitude"),
                    "source": pr.get("source"),
                })

        dedup_stats[lyr] = {"raw_candidates": len(raw_feats), "duplicates_merged": merged_count, "unique_total": len(accepted)}
        layer_reports[lyr] = {
            "total": len(accepted),
            "by_category": dict(cat_counts),
            "by_verification_status": dict(verif_counts),
        }

    # Write expanded CMA boundary GeoJSON combining DataMeet CMA + TNGIS CMA Taluks
    if idx["cma_features"]:
        write_json(
            PROCESSED_DIR / "cma.geojson",
            {
                "type": "FeatureCollection",
                "name": "chennai_cma_expanded",
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
                "features": idx["cma_features"],
            },
        )

    # RMK verification extract
    rmk_records = []
    for lyr in ("schools", "hospitals"):
        for ft in read_json(PROCESSED_DIR / f"{lyr}.geojson").get("features") or []:
            pr = ft["properties"]
            blob = f"{pr.get('name', '')} {pr.get('alt_names', '')}".lower()
            if any(k in blob for k in ("r.m.k", "rmk", "r.m.d", "rmd engineering")):
                rmk_records.append({
                    "layer": lyr,
                    "name": pr.get("name"),
                    "alt_names": pr.get("alt_names"),
                    "category": pr.get("category"),
                    "district": pr.get("district"),
                    "taluk": pr.get("taluk"),
                    "latitude": pr.get("latitude"),
                    "longitude": pr.get("longitude"),
                    "verification_status": pr.get("verification_status"),
                    "source": pr.get("source"),
                })

    audit_report = {
        "generated_at": now_ts,
        "coverage_envelope_bbox": EXPANDED_CMA_BBOX,
        "cma_taluk_count": sum(1 for t in idx["taluks"] if t["in_cma"]),
        "outside_cma_skipped": outside_cma_skipped,
        "layer_summary": layer_reports,
        "deduplication": dedup_stats,
        "district_wise_distribution": {d: dict(c) for d, c in sorted(district_dist.items())},
        "district_wise_required_audit": {d: dict(c) for d, c in sorted(district_rollup.items())},
        "sources_used_by_category": {k: sorted(v) for k, v in sorted(sources_by_category.items())},
        "rmk_institutions": rmk_records,
        "missing_coordinates_count": len(missing_coords_audit),
        "missing_coordinates_sample": missing_coords_audit[:100],
        "unverified_records_sample": audit_unverified[:150],
    }
    write_json(METADATA_DIR / "cma_completeness_audit.json", audit_report)
    return audit_report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build expanded Chennai Metropolitan Area multi-source GIS dataset.")
    parser.add_argument("--force-download", action="store_true", help="Re-download TNGIS & OSM raw datasets even if cached.")
    args = parser.parse_args(argv)
    report = run_cma_etl(force_download=args.force_download)
    print(json.dumps({
        "cma_taluk_count": report["cma_taluk_count"],
        "layer_summary": report["layer_summary"],
        "district_wise_distribution": report["district_wise_distribution"],
        "rmk_count": len(report["rmk_institutions"]),
        "missing_coordinates_count": report["missing_coordinates_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
