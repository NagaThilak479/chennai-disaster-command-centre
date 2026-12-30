"""Agent 4 — Pathway Agent.

Finds the fastest road path on the Chennai OSM road graph for:
  * every unit assigned by the Planning agent (base → incident),
  * casualty transfer (incident → nearest hospital),
  * evacuation for water hazards (incident → nearest relief shelter).

Routing order: local Chennai road graph (A*) → public OSRM (only if ENABLE_OSRM=true) →
straight-line estimate × 1.35. During water hazards with heavy rain, roads through
flood-prone localities are penalised so units approach on higher ground where possible.
Officers can mark roads as blocked; blocked roads are avoided unless they are the only link.
"""

from __future__ import annotations

import datetime
import json
import math
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

from app.agents.base import AgentTimer, agent_result
from app.chennai import reference as ref
from app.config import ENABLE_OSRM, OSRM_BASE_URL, OSRM_CACHE_TTL_SECONDS, OSRM_TIMEOUT_SECONDS, logger
from app.services.road_graph import get_road_graph

STRAIGHT_LINE_DETOUR = 1.35
_OSRM_CACHE_LOCK = threading.Lock()
_OSRM_CACHE: Dict[Tuple[float, float, float, float], Tuple[float, Dict[str, Any]]] = {}
_OSRM_CACHE_MAX_ENTRIES = 256


def _validate(lat: float, lng: float, label: str) -> None:
    if lat is None or lng is None or not (math.isfinite(lat) and math.isfinite(lng)):
        raise ValueError(f"{label} coordinates must be finite numbers.")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError(f"{label} coordinates out of WGS84 range.")


def hazard_avoid_zones(intel: Optional[Dict[str, Any]], dest: Tuple[float, float]) -> List[Tuple[float, float, float, float]]:
    """Flood-prone localities to steer around (never the destination's own locality)."""
    if not intel or not intel.get("is_water_hazard"):
        return []
    rain = float((intel.get("weather") or {}).get("rain_mm_hr") or 0.0)
    if rain < 20 and intel.get("hazard") not in {"FLOOD", "CYCLONE"}:
        return []
    zones = []
    for loc in ref.flood_prone_localities():
        if ref.haversine_km(dest[0], dest[1], loc["latitude"], loc["longitude"]) <= 1.0:
            continue
        if loc["hazard_level"] == "HIGH":
            zones.append((loc["latitude"], loc["longitude"], 0.6, 4.0))
        else:
            zones.append((loc["latitude"], loc["longitude"], 0.5, 2.0))
    return zones


def query_osrm(
    start: Tuple[float, float],
    end: Tuple[float, float],
    timeout_s: float = OSRM_TIMEOUT_SECONDS,
) -> Optional[Dict[str, Any]]:
    _validate(float(start[0]), float(start[1]), "Start")
    _validate(float(end[0]), float(end[1]), "End")

    start_lat, start_lng = float(start[0]), float(start[1])
    end_lat, end_lng = float(end[0]), float(end[1])

    cache_key = (round(start_lat, 5), round(start_lng, 5), round(end_lat, 5), round(end_lng, 5))
    now_mono = time.monotonic()
    if OSRM_CACHE_TTL_SECONDS > 0:
        with _OSRM_CACHE_LOCK:
            cached = _OSRM_CACHE.get(cache_key)
            if cached and (now_mono - cached[0]) <= OSRM_CACHE_TTL_SECONDS:
                return dict(cached[1])

    # OSRM requires longitude,latitude order.
    url = f"{OSRM_BASE_URL.rstrip('/')}/route/v1/driving/{start_lng},{start_lat};{end_lng},{end_lat}"
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            timeout=timeout_s,
        )
        if resp.status_code != 200:
            logger.info("OSRM HTTP %s for %s -> %s", resp.status_code, start, end)
            return None
        payload = resp.json()
        if not isinstance(payload, dict):
            return None
        if payload.get("code") not in (None, "Ok"):
            return None
        routes = payload.get("routes") or []
        if not routes or not isinstance(routes[0], dict):
            return None
        r = routes[0]
        raw_distance = r.get("distance")
        raw_duration = r.get("duration")
        if raw_distance is None or raw_duration is None:
            return None
        distance_m = float(raw_distance)
        duration_s = float(raw_duration)
        if not (math.isfinite(distance_m) and math.isfinite(duration_s)) or distance_m < 0 or duration_s < 0:
            return None

        raw_coords = (r.get("geometry") or {}).get("coordinates") or []
        coords: List[List[float]] = []
        for c in raw_coords:
            if isinstance(c, (list, tuple)) and len(c) >= 2:
                lng_v, lat_v = float(c[0]), float(c[1])
                if math.isfinite(lat_v) and math.isfinite(lng_v):
                    coords.append([round(lat_v, 6), round(lng_v, 6)])
        if len(coords) < 2:
            return None

        legs = r.get("legs") or []
        summary = legs[0].get("summary") if legs and isinstance(legs[0], dict) else None
        road_name = str(summary).strip() if isinstance(summary, str) and summary.strip() else "Road route (OSRM)"

        distance_km = round(distance_m / 1000.0, 3)
        osrm_minutes = round(duration_s / 60.0, 1)
        eta_minutes = max(1, int(math.ceil(duration_s / 60.0))) if duration_s > 0 else 0

        result = {
            "coordinates": coords,
            "distance_km": distance_km,
            "osrm_minutes": osrm_minutes,
            "eta_minutes": eta_minutes,
            "duration_seconds": round(duration_s, 1),
            "road_name": road_name,
        }
        if OSRM_CACHE_TTL_SECONDS > 0:
            with _OSRM_CACHE_LOCK:
                if len(_OSRM_CACHE) >= _OSRM_CACHE_MAX_ENTRIES:
                    oldest_key = min(_OSRM_CACHE.items(), key=lambda item: item[1][0])[0]
                    _OSRM_CACHE.pop(oldest_key, None)
                _OSRM_CACHE[cache_key] = (now_mono, dict(result))
        return result
    except Exception as exc:
        logger.info("OSRM unavailable (%s)", type(exc).__name__)
        return None


def clear_osrm_cache() -> None:
    with _OSRM_CACHE_LOCK:
        _OSRM_CACHE.clear()


# Back-compat shim used by geography router (accepts 2 tuples or 4 floats).
def _query_osrm_route(*args: Any, **kwargs: Any) -> Optional[Dict[str, Any]]:
    timeout_s = float(kwargs.pop("timeout_s", OSRM_TIMEOUT_SECONDS))
    if len(args) == 2 and isinstance(args[0], (tuple, list)) and isinstance(args[1], (tuple, list)):
        return query_osrm((float(args[0][0]), float(args[0][1])), (float(args[1][0]), float(args[1][1])), timeout_s=timeout_s)
    if len(args) == 4:
        return query_osrm((float(args[0]), float(args[1])), (float(args[2]), float(args[3])), timeout_s=timeout_s)
    raise TypeError("_query_osrm_route expects (start, end) or (start_lat, start_lng, end_lat, end_lng)")


def find_path(start: Tuple[float, float], end: Tuple[float, float], blocked_roads: Sequence[str] = (),
              avoid_zones: Sequence[Tuple[float, float, float, float]] = (), use_osrm: Optional[bool] = None) -> Dict[str, Any]:
    _validate(start[0], start[1], "Start")
    _validate(end[0], end[1], "End")
    straight = ref.haversine_km(start[0], start[1], end[0], end[1])
    graph = get_road_graph()

    # Already on site (within ~80 m): walking distance, no road routing needed.
    if straight <= 0.08:
        return {"method": "ON_SITE", "distance_km": round(straight, 3), "km_by_class": {"offroad": round(straight, 3)},
                "road_names": [], "coordinates": [[start[0], start[1]], [end[0], end[1]]], "blocked_roads_used": [],
                "estimated_legs_km": round(straight, 3), "straight_line_km": round(straight, 3)}

    # Graph routing is meaningful when at least one end is near the mapped network.
    if graph.loaded:
        res = graph.shortest_path(start, end, blocked_road_names=blocked_roads, hazard_zones=avoid_zones)
        segs: Dict[str, float] = {}
        total = 0.0
        if res is not None:
            segs = dict(res["km_by_class"])
            for leg in (res["approach_leg"], res["final_leg"]):
                segs[leg["road_class"]] = round(segs.get(leg["road_class"], 0.0) + leg["km"], 3)
            total = round(sum(segs.values()), 2)
        # Reject graph paths that detour through the mapped core when both ends lie outside it.
        if res is not None and total <= straight * 2.5 + 1.0:
            return {
                "method": "CHENNAI_OSM_ROAD_GRAPH_ASTAR",
                "distance_km": total,
                "km_by_class": segs,
                "road_names": res["road_names"][:12],
                "coordinates": res["coordinates"],
                "blocked_roads_used": res["blocked_roads_used"],
                "estimated_legs_km": round(res["approach_leg"]["km"] + res["final_leg"]["km"], 2),
                "straight_line_km": round(straight, 2),
            }

    if use_osrm if use_osrm is not None else ENABLE_OSRM:
        o = query_osrm(start, end)
        if o:
            return {"method": "OSRM_PUBLIC", "distance_km": o["distance_km"],
                    "km_by_class": {"secondary": o["distance_km"]}, "road_names": [], "coordinates": o["coordinates"],
                    "blocked_roads_used": [], "estimated_legs_km": 0.0, "straight_line_km": round(straight, 2)}

    km = round(max(0.05, straight * STRAIGHT_LINE_DETOUR), 2)
    cls = "trunk" if km > 15 else "secondary"
    return {"method": "STRAIGHT_LINE_ESTIMATE", "distance_km": km, "km_by_class": {cls: km}, "road_names": [],
            "coordinates": [[round(start[0], 6), round(start[1], 6)], [round(end[0], 6), round(end[1], 6)]],
            "blocked_roads_used": [], "estimated_legs_km": km, "straight_line_km": round(straight, 2)}


def run_pathway_agent(intel_result: Dict[str, Any], plan_result: Dict[str, Any],
                      blocked_roads: Sequence[str] = ()) -> Dict[str, Any]:
    timer = AgentTimer()
    intel = intel_result["data"]
    dest = (intel["location"]["latitude"], intel["location"]["longitude"])
    zones = hazard_avoid_zones(intel, dest)
    unit_routes: List[Dict[str, Any]] = []
    methods = set()
    for u in plan_result["data"].get("assigned_units", []):
        p = find_path((u["latitude"], u["longitude"]), dest, blocked_roads, zones)
        methods.add(p["method"])
        unit_routes.append({"team_id": u["team_id"], "unit": u["name"], "unit_category": u["unit_category"],
                            "role": u["role"], **p})

    support_routes: List[Dict[str, Any]] = []
    hs = intel.get("nearest_hospitals") or []
    if hs:
        p = find_path(dest, (hs[0]["latitude"], hs[0]["longitude"]), blocked_roads, zones)
        support_routes.append({"purpose": "CASUALTY_TRANSFER", "to": hs[0]["name"], **p})
    sh = intel.get("nearest_shelters") or []
    if intel["is_water_hazard"] and sh:
        p = find_path(dest, (sh[0]["latitude"], sh[0]["longitude"]), blocked_roads, zones)
        support_routes.append({"purpose": "EVACUATION_TO_SHELTER", "to": sh[0]["name"], **p})

    blocked_used = sorted({b for r in unit_routes for b in r["blocked_roads_used"]})
    data = {
        "unit_routes": unit_routes,
        "support_routes": support_routes,
        "avoided_flood_zones": len(zones),
        "blocked_roads_requested": list(blocked_roads),
        "blocked_roads_still_used": blocked_used,
        "graph_status": get_road_graph().status(),
        "notes": [
            "Road graph = OpenStreetMap primary/secondary/tertiary roads (central Chennai extract). "
            "Legs outside the mapped area are straight-line × 1.3 estimates.",
            "No live traffic feed: the ETA agent applies Chennai time-of-day congestion factors.",
        ],
    }
    fastest = min(unit_routes, key=lambda r: r["distance_km"]) if unit_routes else None
    summary = (f"{len(unit_routes)} unit route(s) via {', '.join(sorted(methods)) or 'n/a'}"
               + (f"; shortest {fastest['unit']} {fastest['distance_km']} km" + (f" via {fastest['road_names'][0]}" if fastest and fastest['road_names'] else "") if fastest else "")
               + (f"; avoiding {len(zones)} flood-prone localities" if zones else "")
               + (f"; WARNING blocked road still used: {', '.join(blocked_used)}" if blocked_used else ""))
    status = "OK" if unit_routes and "STRAIGHT_LINE_ESTIMATE" not in methods else "DEGRADED"
    return agent_result(4, status, summary, data, timer)


def calculate_route(start_lat: float, start_lng: float, end_lat: float, end_lng: float, is_blocked: bool = False,
                    use_osrm: bool = True, blocked_roads: Optional[List[str]] = None, include_elevation: bool = False,
                    chennai_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Single-route helper (responder live tracking, manual reroute)."""
    from app.agents.eta_agent import travel_minutes

    _validate(float(start_lat), float(start_lng), "Start")
    _validate(float(end_lat), float(end_lng), "End")
    s_lat, s_lng = float(start_lat), float(start_lng)
    e_lat, e_lng = float(end_lat), float(end_lng)
    straight_km = round(ref.haversine_km(s_lat, s_lng, e_lat, e_lng), 3)

    if straight_km <= 0.06:
        coords = [[round(s_lat, 6), round(s_lng, 6)], [round(e_lat, 6), round(e_lng, 6)]]
        return {
            "route_name": "Primary Route",
            "road_name": "At emergency location",
            "distance_km": 0.0,
            "road_travel_distance_km": 0.0,
            "eta_minutes": 0,
            "road_eta_minutes": 0.0,
            "duration_seconds": 0.0,
            "is_blocked": bool(is_blocked or blocked_roads),
            "is_simulated_blockage": bool(is_blocked),
            "has_live_traffic_data": False,
            "routing_source": "ON_SITE",
            "travel_distance_method": "ON_SITE",
            "routing_notice": "Responder is on site.",
            "alternative_routes": [],
            "coordinates": coords,
            "geometry_json": json.dumps(coords),
            "straight_line_km": straight_km,
            "status": "ON_SITE",
        }

    if use_osrm:
        osrm_res = query_osrm((s_lat, s_lng), (e_lat, e_lng))
        if osrm_res:
            return {
                "route_name": "Detour Route" if (is_blocked or blocked_roads) else "Primary Route",
                "road_name": osrm_res["road_name"],
                "distance_km": osrm_res["distance_km"],
                "road_travel_distance_km": osrm_res["distance_km"],
                "eta_minutes": osrm_res["eta_minutes"],
                "road_eta_minutes": osrm_res["osrm_minutes"],
                "duration_seconds": osrm_res["duration_seconds"],
                "is_blocked": bool(is_blocked or blocked_roads),
                "is_simulated_blockage": bool(is_blocked),
                "has_live_traffic_data": False,
                "routing_source": "OSRM_PUBLIC",
                "travel_distance_method": "OSRM_ROAD_NETWORK",
                "routing_notice": "Live road routing via OSRM.",
                "alternative_routes": [],
                "coordinates": osrm_res["coordinates"],
                "geometry_json": json.dumps(osrm_res["coordinates"]),
                "straight_line_km": straight_km,
                "status": "ROUTE COMPUTED",
            }
        return {
            "route_name": "Primary Route",
            "road_name": None,
            "distance_km": None,
            "road_travel_distance_km": None,
            "eta_minutes": None,
            "road_eta_minutes": None,
            "duration_seconds": None,
            "is_blocked": bool(is_blocked or blocked_roads),
            "is_simulated_blockage": bool(is_blocked),
            "has_live_traffic_data": False,
            "routing_source": "OSRM_UNAVAILABLE",
            "travel_distance_method": "OSRM_UNAVAILABLE",
            "routing_notice": "Live road routing (OSRM) temporarily unavailable.",
            "alternative_routes": [],
            "coordinates": [],
            "geometry_json": None,
            "straight_line_km": straight_km,
            "status": "OSRM_UNAVAILABLE",
        }

    blocked = list(blocked_roads or [])
    p = find_path((s_lat, s_lng), (e_lat, e_lng), blocked, (), use_osrm=False)
    eta = travel_minutes(p["km_by_class"], ref.now_ist(), rain_mm_hr=0.0, emergency=True)
    eta_int = max(1, int(math.ceil(eta["minutes"])))
    is_road_graph = p["method"] == "CHENNAI_OSM_ROAD_GRAPH_ASTAR"
    road = " → ".join(p["road_names"][:3]) or ("Estimated corridor" if p["method"] == "STRAIGHT_LINE_ESTIMATE" else "Mapped roads")
    return {
        "route_name": "Detour Route" if (is_blocked or blocked) else "Primary Route",
        "road_name": road,
        "distance_km": p["distance_km"],
        "road_travel_distance_km": p["distance_km"] if is_road_graph else None,
        "eta_minutes": eta_int,
        "road_eta_minutes": round(float(eta["minutes"]), 1) if is_road_graph else None,
        "duration_seconds": round(float(eta["minutes"]) * 60.0, 1) if is_road_graph else None,
        "is_blocked": bool(is_blocked or blocked),
        "is_simulated_blockage": bool(is_blocked),
        "has_live_traffic_data": False,
        "routing_source": p["method"],
        "travel_distance_method": p["method"],
        "routing_notice": "Chennai OSM road graph with time-of-day congestion factors (no live traffic feed).",
        "alternative_routes": [],
        "coordinates": p["coordinates"],
        "geometry_json": json.dumps(p["coordinates"]),
        "straight_line_km": straight_km,
        "status": "ROUTE COMPUTED",
    }
