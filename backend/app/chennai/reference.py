"""Chennai reference knowledge shared by the six agents.

Everything here is Chennai-specific: hazard taxonomy, flood-prone localities, the historical
event record, response-unit catalogue, road speeds and the city's traffic profile.
Datasets live in backend/data/chennai/ so they can be inspected and replaced.
"""

from __future__ import annotations

import csv
import datetime
import json
import math
from collections import Counter
from functools import lru_cache
from typing import Any, Dict, List, Optional

from app.config import BACKEND_DIR

CHENNAI_DATA_DIR = BACKEND_DIR / "data" / "chennai"
PROCESSED_DIR = BACKEND_DIR / "data" / "processed"

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

# Greater Chennai Corporation reference point (Ripon Building) and CMA extent.
CHENNAI_CENTER = (13.0827, 80.2707)
CHENNAI_CMA_BBOX = {"south": 12.70, "west": 79.90, "north": 13.40, "east": 80.40}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def in_chennai_region(lat: Optional[float], lng: Optional[float]) -> bool:
    if lat is None or lng is None:
        return False
    b = CHENNAI_CMA_BBOX
    return b["south"] <= float(lat) <= b["north"] and b["west"] <= float(lng) <= b["east"]


def now_ist() -> datetime.datetime:
    return datetime.datetime.now(IST)


# ---------------------------------------------------------------------------
# Hazard taxonomy (what citizens report in Chennai)
# ---------------------------------------------------------------------------

HAZARDS: Dict[str, Dict[str, Any]] = {
    "FLOOD": {"label": "Flooding / Inundation", "base": 24, "water": True,
              "aliases": ["flood", "inundation", "overflow", "river", "lake breach", "surplus"]},
    "WATERLOGGING": {"label": "Waterlogging", "base": 14, "water": True,
                     "aliases": ["waterlog", "water logging", "stagnant", "subway", "drain block", "drainage"]},
    "CYCLONE": {"label": "Cyclone / Storm", "base": 26, "water": True,
                "aliases": ["cyclone", "storm", "gale", "high wind"]},
    "TREE_FALL": {"label": "Tree fall / Debris", "base": 16, "water": False,
                  "aliases": ["tree", "branch", "uproot", "debris"]},
    "FIRE": {"label": "Fire", "base": 28, "water": False,
             "aliases": ["fire", "smoke", "burn", "blaze", "short circuit fire"]},
    "BUILDING_COLLAPSE": {"label": "Building / Wall collapse", "base": 30, "water": False,
                          "aliases": ["collapse", "wall", "roof", "structural", "crack", "building"]},
    "CHEMICAL": {"label": "Chemical / Gas leak", "base": 30, "water": False,
                 "aliases": ["chemical", "gas", "leak", "toxic", "ammonia", "oil spill", "lab"]},
    "ELECTRICAL": {"label": "Electrical hazard", "base": 22, "water": False,
                   "aliases": ["electric", "live wire", "transformer", "power line", "electrocution", "shock"]},
    "STAMPEDE": {"label": "Crowd crush / Stampede", "base": 26, "water": False,
                 "aliases": ["stampede", "crowd", "crush"]},
    "MEDICAL": {"label": "Medical emergency", "base": 18, "water": False,
                "aliases": ["medical", "injur", "faint", "unconscious", "heat stroke", "heatstroke"]},
    "OTHER": {"label": "Other emergency", "base": 15, "water": False, "aliases": []},
}


def normalize_hazard(disaster_type: str, description: str = "") -> str:
    """Map free-text categories (from citizens or officers) onto the Chennai hazard taxonomy."""
    text = f"{disaster_type or ''}".lower()
    for key, spec in HAZARDS.items():
        if key == "OTHER":
            continue  # a generic "Other" category must not hide a specific hazard in the description
        if key.lower().replace("_", " ") in text or any(a in text for a in spec["aliases"]):
            return key
    desc = (description or "").lower()
    for key, spec in HAZARDS.items():
        if key != "OTHER" and any(a in desc for a in spec["aliases"]):
            return key
    return "OTHER"


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def flood_prone_localities() -> List[Dict[str, Any]]:
    path = CHENNAI_DATA_DIR / "flood_prone_localities.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [f["properties"] for f in data.get("features", [])]


def nearest_flood_prone(lat: float, lng: float, radius_km: float = 2.0) -> List[Dict[str, Any]]:
    out = []
    for loc in flood_prone_localities():
        d = haversine_km(lat, lng, loc["latitude"], loc["longitude"])
        if d <= radius_km:
            out.append({**loc, "distance_km": round(d, 2)})
    out.sort(key=lambda x: x["distance_km"])
    return out


@lru_cache(maxsize=1)
def response_unit_catalogue() -> Dict[str, Any]:
    path = CHENNAI_DATA_DIR / "response_units.json"
    if not path.exists():
        return {"units": [], "resources": [], "roster_note": "response_units.json missing"}
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def disaster_history() -> List[Dict[str, Any]]:
    path = CHENNAI_DATA_DIR / "chennai_disaster_history.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


_HISTORY_TYPE_MAP = {
    "FLOOD": ("Flood",), "WATERLOGGING": ("Flood",), "CYCLONE": ("Storm",), "TREE_FALL": ("Storm",),
    "BUILDING_COLLAPSE": ("Collapse", "Building collapse"), "FIRE": ("Fire",),
    "CHEMICAL": ("Gas leak", "Explosion"),
}


def history_summary(hazard: str, month: Optional[int] = None) -> Dict[str, Any]:
    """Historical frequency of this hazard in Chennai records, and how many occurred in this month."""
    keys = _HISTORY_TYPE_MAP.get(hazard, ())
    rows = [r for r in disaster_history() if any(r["disaster_type"].startswith(k) for k in keys)]
    by_month = Counter(int(r["month"]) for r in rows if (r.get("month") or "").isdigit())
    same_month = by_month.get(month, 0) if month else 0
    direct = [r for r in rows if r["relevance"] == "DIRECT_CHENNAI"]
    notable = sorted(direct, key=lambda r: int(r["year"] or 0), reverse=True)[:4]
    return {
        "matching_events": len(rows),
        "direct_chennai_events": len(direct),
        "events_in_same_month": same_month,
        "peak_months": [m for m, _ in by_month.most_common(3)],
        "notable_events": [
            {"year": r["year"], "month": r["month"], "name": r["event_name"] or r["disaster_type"],
             "deaths": r["total_deaths"], "affected": r["total_affected"]}
            for r in notable
        ],
    }


# ---------------------------------------------------------------------------
# Season & traffic
# ---------------------------------------------------------------------------

def monsoon_phase(month: int) -> str:
    if month in (10, 11, 12):
        return "NORTH_EAST_MONSOON"  # Chennai's main rainy & cyclone season
    if month in (6, 7, 8, 9):
        return "SOUTH_WEST_MONSOON"
    if month in (4, 5):
        return "SUMMER_HEAT"
    return "DRY"


# Congestion multiplier on free-flow travel time by hour (IST), from typical Chennai
# peak patterns (morning 8–11, evening 17–21). Emergency vehicles still feel congestion.
_TRAFFIC_BY_HOUR = {
    0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.05, 6: 1.15, 7: 1.3, 8: 1.6, 9: 1.75,
    10: 1.6, 11: 1.4, 12: 1.35, 13: 1.35, 14: 1.3, 15: 1.35, 16: 1.45, 17: 1.7, 18: 1.85,
    19: 1.8, 20: 1.6, 21: 1.35, 22: 1.15, 23: 1.05,
}


def traffic_factor(hour: int, weekday: int) -> float:
    f = _TRAFFIC_BY_HOUR.get(hour % 24, 1.3)
    if weekday >= 5:  # weekend: lighter peaks
        f = 1.0 + (f - 1.0) * 0.6
    return round(f, 2)


# Free-flow emergency driving speeds on Chennai road classes (km/h).
ROAD_SPEED_KMH = {"trunk": 45.0, "primary": 38.0, "secondary": 32.0, "tertiary": 26.0,
                  "residential": 18.0, "connector": 22.0, "offroad": 18.0}


def is_school_hours(ts: datetime.datetime) -> bool:
    local = ts.astimezone(IST)
    return local.weekday() < 6 and 8 <= local.hour < 17


def severity_from_score(score: float) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 35:
        return "MEDIUM"
    return "LOW"


@lru_cache(maxsize=1)
def institutions() -> List[Dict[str, Any]]:
    """Chennai schools & colleges from the OSM processed layer (no DB needed)."""
    path = PROCESSED_DIR / "schools.geojson"
    if not path.exists():
        return []
    feats = json.loads(path.read_text(encoding="utf-8")).get("features", [])
    out = []
    for f in feats:
        p = f.get("properties") or {}
        if p.get("latitude") is None:
            continue
        out.append({
            "geo_id": p.get("geo_id"),
            "name": (p.get("name") if p.get("name") and not str(p.get("name")).lower().startswith("unnamed")
                     else f"{(p.get('category') or 'school').title()} (name not in OSM, {p.get('ward') or p.get('zone') or 'Chennai'})"),
            "alt_names": p.get("alt_names"),
            "category": p.get("category") or "school",
            "subcategory": p.get("subcategory"),
            "district": p.get("district"),
            "taluk": p.get("taluk"),
            "locality": p.get("locality"),
            "latitude": float(p["latitude"]), "longitude": float(p["longitude"]),
            "zone": p.get("zone"), "ward": p.get("ward"),
        })
    return out


def institutions_near(lat: float, lng: float, radius_km: float = 1.0) -> List[Dict[str, Any]]:
    out = []
    for inst in institutions():
        d = haversine_km(lat, lng, inst["latitude"], inst["longitude"])
        if d <= radius_km:
            out.append({**inst, "distance_km": round(d, 3)})
    out.sort(key=lambda x: x["distance_km"])
    return out


_GENERIC_NAMES = {"waterbodies": "Water body", "fire_stations": "Fire station", "hospitals": "Hospital",
                  "shelters": "Relief shelter", "police_stations": "Police station", "parks": "Park"}


@lru_cache(maxsize=16)
def _point_layer(name: str) -> List[Dict[str, Any]]:
    path = PROCESSED_DIR / f"{name}.geojson"
    if not path.exists():
        return []
    out = []
    generic = _GENERIC_NAMES.get(name, name.rstrip("s").replace("_", " "))
    for f in json.loads(path.read_text(encoding="utf-8")).get("features", []):
        p = f.get("properties") or {}
        if p.get("latitude") is not None:
            raw = (p.get("name") or "").strip()
            label = raw if raw and not raw.lower().startswith("unnamed") else f"{generic} ({p.get('ward') or p.get('zone') or 'unnamed'})"
            out.append({"name": label, "latitude": float(p["latitude"]),
                        "longitude": float(p["longitude"]), "zone": p.get("zone"), "ward": p.get("ward")})
    return out


def nearest_in_layer(layer: str, lat: float, lng: float, limit: int = 3,
                     radius_km: float = 10.0) -> List[Dict[str, Any]]:
    """Nearest features from a processed OSM layer (hospitals, fire_stations, shelters, waterbodies...)."""
    ranked = []
    for f in _point_layer(layer):
        d = haversine_km(lat, lng, f["latitude"], f["longitude"])
        if d <= radius_km:
            ranked.append({**f, "distance_km": round(d, 3)})
    ranked.sort(key=lambda x: x["distance_km"])
    return ranked[:limit]
