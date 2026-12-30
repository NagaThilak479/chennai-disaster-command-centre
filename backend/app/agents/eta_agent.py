"""Agent 5 — ETA Agent (time to reach).

ETA per unit = mobilisation time (turn-out time of that agency)
             + Σ road-class distance / road-class speed
               × Chennai time-of-day congestion factor
               ÷ rain slowdown factor (waterlogged roads)
               ÷ emergency-vehicle priority bonus
             + last-mile wading time if the site is in a flooded flood-prone locality.

Outputs a central estimate and an 80 % range (±20 %, wider for straight-line estimates).
"""

from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List

from app.agents.base import AgentTimer, agent_result
from app.chennai import reference as ref

EMERGENCY_PRIORITY = 1.2  # sirens, green corridor


def rain_speed_factor(rain_mm_hr: float) -> float:
    if rain_mm_hr >= 50:
        return 0.5
    if rain_mm_hr >= 20:
        return 0.7
    if rain_mm_hr >= 7.5:
        return 0.85
    return 1.0


def travel_minutes(km_by_class: Dict[str, float], when: datetime.datetime, rain_mm_hr: float = 0.0,
                   emergency: bool = True) -> Dict[str, Any]:
    local = when.astimezone(ref.IST)
    tf = ref.traffic_factor(local.hour, local.weekday())
    rf = rain_speed_factor(rain_mm_hr)
    pri = EMERGENCY_PRIORITY if emergency else 1.0
    free = sum(km / ref.ROAD_SPEED_KMH.get(cls, ref.ROAD_SPEED_KMH["tertiary"]) * 60.0 for cls, km in km_by_class.items())
    minutes = free * tf / rf / pri
    return {"minutes": round(minutes, 1), "free_flow_minutes": round(free, 1), "traffic_factor": tf,
            "rain_factor": rf, "priority_factor": pri}


def run_eta_agent(intel_result: Dict[str, Any], plan_result: Dict[str, Any], path_result: Dict[str, Any],
                  now: datetime.datetime | None = None) -> Dict[str, Any]:
    timer = AgentTimer()
    intel = intel_result["data"]
    now = now or datetime.datetime.now(datetime.timezone.utc)
    rain = float(intel["weather"].get("rain_mm_hr") or 0.0)
    units = {u["team_id"]: u for u in plan_result["data"].get("assigned_units", [])}

    wading = 0.0
    fp = intel.get("flood_prone_nearby") or []
    if intel["is_water_hazard"] and fp and fp[0]["distance_km"] <= 1.0 and rain >= 20:
        wading = 6.0 if fp[0]["hazard_level"] == "HIGH" else 3.0

    per_unit: List[Dict[str, Any]] = []
    for r in path_result["data"].get("unit_routes", []):
        u = units.get(r["team_id"], {})
        t = travel_minutes(r["km_by_class"], now, rain)
        mob = float(u.get("mobilisation_minutes", 3))
        total = mob + t["minutes"] + wading
        spread = 0.35 if r["method"] == "STRAIGHT_LINE_ESTIMATE" else 0.2
        arrive = now + datetime.timedelta(minutes=total)
        per_unit.append({
            "team_id": r["team_id"], "unit": r["unit"], "unit_category": r["unit_category"], "role": r["role"],
            "distance_km": r["distance_km"], "mobilisation_minutes": mob, "travel_minutes": t["minutes"],
            "last_mile_wading_minutes": wading, "eta_minutes": int(math.ceil(total)),
            "eta_range_minutes": [int(math.floor(total * (1 - spread))), int(math.ceil(total * (1 + spread)))],
            "arrival_at": arrive.isoformat(), "arrival_ist": arrive.astimezone(ref.IST).strftime("%H:%M"),
            "factors": t, "route_method": r["method"],
        })
    per_unit.sort(key=lambda x: x["eta_minutes"])

    first = per_unit[0] if per_unit else None
    primary = next((p for p in per_unit if p["role"] == "PRIMARY"), first)
    full = per_unit[-1] if per_unit else None
    local = now.astimezone(ref.IST)
    data = {
        "per_unit": per_unit,
        "first_on_scene": first,
        "primary_on_scene": primary,
        "full_team_on_scene_minutes": full["eta_minutes"] if full else None,
        "conditions": {"hour_ist": local.hour, "traffic_factor": ref.traffic_factor(local.hour, local.weekday()),
                       "rain_mm_hr": rain, "rain_factor": rain_speed_factor(rain), "weather_source": intel["weather"]["source"]},
        "model": "mobilisation + road-class speeds × Chennai congestion ÷ rain ÷ priority (+ wading)",
    }
    if first:
        summary = (f"First unit {first['unit']} in ~{first['eta_minutes']} min ({first['arrival_ist']} IST); "
                   f"primary in ~{primary['eta_minutes']} min; full team in ~{data['full_team_on_scene_minutes']} min "
                   f"(traffic ×{data['conditions']['traffic_factor']}, rain ×{data['conditions']['rain_factor']}).")
        status = "OK"
    else:
        summary, status = "No units routed — ETA unavailable.", "DEGRADED"
    return agent_result(5, status, summary, data, timer)
