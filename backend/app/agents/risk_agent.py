"""Agent 2 — Risk Scoring Agent.

A transparent, Chennai-calibrated 0–100 risk score built from the Intel agent's findings.
Every point is attributed to a named factor so officers can see *why* a report is urgent.

Factor (max points)
  hazard_base            (30)  inherent danger of the hazard type
  people_exposed         (20)  log-scaled count of people affected
  schools_and_colleges   (15)  institutions at/near the site, weighted by school hours
  location_vulnerability (12)  flood-prone locality / water body for water hazards;
                               fire-station distance for fire & collapse
  live_conditions        (12)  rainfall intensity, NE-monsoon season
  escalation_cues        (10)  trapped / children / spreading / electrocution...
  corroboration           (6)  other reports nearby in last 24 h
  chennai_history         (5)  how often this hazard has hit Chennai, esp. this month
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from app.agents.base import AgentTimer, agent_result
from app.chennai import reference as ref

MAX_POINTS = {
    "hazard_base": 30, "people_exposed": 20, "schools_and_colleges": 15, "location_vulnerability": 12,
    "live_conditions": 12, "escalation_cues": 10, "corroboration": 6, "chennai_history": 5,
}

_CUE_WEIGHT = {
    "People reported trapped": 5, "People reported stuck": 4, "Children involved": 4, "Students involved": 4,
    "Unconscious casualty reported": 4, "Injuries reported": 3, "Hazard is spreading": 4,
    "Electrocution risk": 4, "Live wire exposed": 4, "Gas/chemical odour reported": 3,
    "Structural collapse": 4, "Structural cracks": 2, "Water level rising": 3,
    "Deep water (neck level)": 5, "Deep water (waist level)": 3, "Elderly people involved": 2,
    "Hostel / residential block involved": 2,
}


def _factor(name: str, points: float, reason: str) -> Dict[str, Any]:
    pts = round(max(0.0, min(float(MAX_POINTS[name]), points)), 1)
    return {"factor": name, "points": pts, "max": MAX_POINTS[name], "reason": reason}


def score_from_intel(intel: Dict[str, Any]) -> Dict[str, Any]:
    hazard = intel["hazard"]
    spec = ref.HAZARDS[hazard]
    water = spec["water"]
    factors: List[Dict[str, Any]] = []

    factors.append(_factor("hazard_base", spec["base"], f"{spec['label']} baseline danger"))

    people = max(0, int(intel.get("people_affected") or 0))
    pe = 20.0 * min(1.0, math.log10(1 + people) / math.log10(1 + 500))
    factors.append(_factor("people_exposed", pe, f"{people} people affected (log scale, 500+ = max)"))

    t = intel["time"]
    at_inst = intel.get("at_institution")
    n_inst = int(intel.get("institutions_count_1km") or 0)
    if at_inst:
        pts = 15 if t["school_hours"] else 9
        why = f"Incident is at '{at_inst['name']}' ({at_inst['category']})" + (" during school hours" if t["school_hours"] else " outside school hours")
    elif n_inst:
        pts = min(10.0, 2.0 + 1.2 * n_inst) * (1.0 if t["school_hours"] else 0.5)
        why = f"{n_inst} school/college(s) within 1 km" + ("" if t["school_hours"] else " (outside school hours, halved)")
    else:
        pts, why = 0, "No schools or colleges within 1 km"
    factors.append(_factor("schools_and_colleges", pts, why))

    lv, lv_why = 0.0, []
    fp = intel.get("flood_prone_nearby") or []
    if water:
        if fp:
            top = fp[0]
            lv += (9 if top["hazard_level"] == "HIGH" else 6) * (1.0 if top["distance_km"] <= 1.0 else 0.6)
            lv_why.append(f"flood-prone locality {top['name']} ({top['hazard_level']}, flooded in {', '.join(map(str, top['flood_event_years']))})")
        wb = intel.get("nearest_waterbodies") or []
        if wb and wb[0]["distance_km"] <= 0.3:
            lv += 3
            lv_why.append(f"water body '{wb[0]['name']}' {int(wb[0]['distance_km'] * 1000)} m away")
    else:
        fs = intel.get("nearest_fire_stations") or []
        if hazard in {"FIRE", "BUILDING_COLLAPSE", "CHEMICAL"}:
            if not fs or fs[0]["distance_km"] > 4:
                lv += 8
                lv_why.append("nearest fire station is more than 4 km away" if fs else "no fire station found nearby")
            elif fs[0]["distance_km"] > 2:
                lv += 4
                lv_why.append(f"nearest fire station {fs[0]['distance_km']} km away")
        if fp and hazard == "ELECTRICAL":
            lv += 4
            lv_why.append("electrical hazard in a flood-prone area")
    factors.append(_factor("location_vulnerability", lv, "; ".join(lv_why) or "No location-specific vulnerability"))

    rain = float(intel["weather"].get("rain_mm_hr") or 0.0)
    lc, lc_why = 0.0, []
    if water or hazard in {"TREE_FALL", "ELECTRICAL", "BUILDING_COLLAPSE"}:
        if rain >= 50:
            lc += 10
            lc_why.append(f"extreme rain {rain} mm/h")
        elif rain >= 20:
            lc += 6
            lc_why.append(f"heavy rain {rain} mm/h")
        elif rain >= 7.5:
            lc += 3
            lc_why.append(f"moderate rain {rain} mm/h")
        if t["monsoon_phase"] == "NORTH_EAST_MONSOON":
            lc += 2
            lc_why.append("North-East monsoon season (Oct–Dec)")
    if hazard == "MEDICAL" and t["monsoon_phase"] == "SUMMER_HEAT":
        lc += 4
        lc_why.append("Chennai summer heat season")
    factors.append(_factor("live_conditions", lc, "; ".join(lc_why) or f"No adverse live conditions ({intel['weather']['source']})"))

    cues = intel.get("escalation_cues") or []
    factors.append(_factor("escalation_cues", sum(_CUE_WEIGHT.get(c, 2) for c in cues), ", ".join(cues) or "No escalation cues in report"))

    nr = int((intel.get("nearby_reports") or {}).get("count") or 0)
    factors.append(_factor("corroboration", 2 * nr, f"{nr} other report(s) within 1.5 km in last 24 h"))

    hist = intel.get("history") or {}
    hp = min(3.0, 0.25 * hist.get("matching_events", 0)) + (2 if hist.get("events_in_same_month") else 0)
    factors.append(_factor("chennai_history", hp,
                           f"{hist.get('matching_events', 0)} past Chennai/TN events of this type, "
                           f"{hist.get('events_in_same_month', 0)} in the same month"))

    total = sum(f["points"] for f in factors)
    score = int(max(1, min(99, round(total))))
    return {"risk_score": score, "severity": ref.severity_from_score(score), "factors": factors}


def _recommendation(sev: str, intel: Dict[str, Any]) -> str:
    loc = intel["location"]["label"]
    inst = intel.get("at_institution")
    base = {
        "CRITICAL": f"Immediate multi-agency response to {loc}; begin evacuation and casualty care now.",
        "HIGH": f"Dispatch primary and support units to {loc}; set up a safety perimeter.",
        "MEDIUM": f"Send the nearest suitable unit to {loc} and monitor for escalation.",
        "LOW": f"Log and send a field check to {loc}; advise residents.",
    }[sev]
    if inst:
        base += f" Notify the head of '{inst['name']}' and start the campus head-count."
    return base


def run_risk_agent(intel_result: Dict[str, Any]) -> Dict[str, Any]:
    timer = AgentTimer()
    intel = intel_result["data"]
    scored = score_from_intel(intel)
    top = sorted(scored["factors"], key=lambda f: f["points"], reverse=True)[:3]
    data = {
        **scored,
        "top_drivers": [f"{f['factor']} (+{f['points']})" for f in top],
        "recommendation": _recommendation(scored["severity"], intel),
        "model": "Chennai transparent additive risk model v1 (see risk_agent.py docstring)",
    }
    summary = (f"Risk {scored['risk_score']}/100 → {scored['severity']}. "
               f"Main drivers: {', '.join(data['top_drivers'])}.")
    return agent_result(2, "OK", summary, data, timer)
