"""Agent 3 — Planning & Troop Assignment Agent.

Turns the hazard + severity into a Chennai multi-agency plan:
  * which agencies are needed (TNFRS, 108 ambulance, Greater Chennai Police, GCC storm-water
    and tree crews, TANGEDCO, SDRF, NDRF) and how many units of each,
  * the nearest AVAILABLE units of each kind (officers can override later),
  * equipment drawn from the shared stockpile (pumps, boats, chainsaws...),
  * shortfalls and mutual-aid escalation,
  * a phased action plan.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.agents.base import AgentTimer, agent_result
from app.chennai import reference as ref

SEV_INDEX = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

# (unit_category, counts by [LOW, MEDIUM, HIGH, CRITICAL], role, why)
REQUIREMENTS: Dict[str, List[Tuple[str, List[int], str, str]]] = {
    "FLOOD": [("GCC_SWD", [1, 1, 2, 3], "PRIMARY", "dewatering pumps"), ("SDRF", [0, 0, 1, 1], "RESCUE", "boat rescue"),
              ("NDRF", [0, 0, 0, 1], "RESCUE", "large-scale evacuation"), ("EMRI_108", [0, 1, 1, 2], "MEDICAL", "casualty care"),
              ("GCP", [0, 1, 1, 1], "TRAFFIC", "traffic diversion")],
    "WATERLOGGING": [("GCC_SWD", [1, 1, 2, 2], "PRIMARY", "dewatering pumps"), ("GCP", [0, 0, 1, 1], "TRAFFIC", "traffic diversion"),
                     ("EMRI_108", [0, 0, 0, 1], "MEDICAL", "standby")],
    "CYCLONE": [("GCC_TREE", [1, 2, 2, 3], "PRIMARY", "fallen trees & debris"), ("TNFRS", [0, 1, 1, 2], "RESCUE", "rescue"),
                ("TANGEDCO", [0, 1, 1, 1], "SUPPORT", "power-line isolation"), ("GCC_SWD", [0, 0, 1, 2], "SUPPORT", "dewatering"),
                ("SDRF", [0, 0, 0, 1], "RESCUE", "search & rescue"), ("EMRI_108", [0, 1, 1, 2], "MEDICAL", "casualty care"),
                ("GCP", [0, 1, 1, 1], "TRAFFIC", "road closure")],
    "TREE_FALL": [("GCC_TREE", [1, 1, 2, 2], "PRIMARY", "tree cutting"), ("TNFRS", [0, 0, 1, 1], "RESCUE", "extrication"),
                  ("TANGEDCO", [0, 1, 1, 1], "SUPPORT", "power lines"), ("GCP", [0, 0, 1, 1], "TRAFFIC", "road closure"),
                  ("EMRI_108", [0, 0, 1, 1], "MEDICAL", "casualty care")],
    "FIRE": [("TNFRS", [1, 1, 2, 3], "PRIMARY", "fire suppression"), ("EMRI_108", [0, 1, 1, 2], "MEDICAL", "burns & smoke"),
             ("GCP", [0, 1, 1, 1], "TRAFFIC", "cordon"), ("TANGEDCO", [0, 0, 1, 1], "SUPPORT", "power isolation")],
    "BUILDING_COLLAPSE": [("TNFRS", [1, 1, 1, 2], "PRIMARY", "rescue"), ("SDRF", [0, 0, 1, 1], "RESCUE", "search & rescue"),
                          ("NDRF", [0, 0, 1, 1], "RESCUE", "urban search & rescue (USAR)"),
                          ("EMRI_108", [1, 1, 2, 3], "MEDICAL", "trauma care"), ("GCP", [0, 1, 1, 1], "TRAFFIC", "cordon")],
    "CHEMICAL": [("TNFRS", [1, 1, 2, 2], "PRIMARY", "HAZMAT containment"), ("EMRI_108", [0, 1, 1, 2], "MEDICAL", "exposure care"),
                 ("GCP", [0, 1, 1, 1], "TRAFFIC", "evacuation cordon")],
    "ELECTRICAL": [("TANGEDCO", [1, 1, 1, 2], "PRIMARY", "power isolation"), ("TNFRS", [0, 0, 1, 1], "RESCUE", "rescue"),
                   ("EMRI_108", [0, 1, 1, 1], "MEDICAL", "electrical injury")],
    "STAMPEDE": [("GCP", [1, 2, 2, 3], "PRIMARY", "crowd control"), ("EMRI_108", [1, 1, 2, 3], "MEDICAL", "casualty care")],
    "MEDICAL": [("EMRI_108", [1, 1, 2, 2], "PRIMARY", "patient care"), ("GCP", [0, 0, 0, 1], "TRAFFIC", "green corridor")],
    "OTHER": [("GCP", [1, 1, 1, 1], "PRIMARY", "field verification"), ("TNFRS", [0, 0, 1, 1], "RESCUE", "rescue"),
              ("EMRI_108", [0, 0, 1, 1], "MEDICAL", "standby")],
}

RESOURCE_NAMES = {
    "pumps": "Dewatering motor pumps (GCC)", "boats": "Inflatable rescue boats", "life_jackets": "Life jackets",
    "chainsaws": "Chainsaws / tree cutters", "jcb": "Earth movers (JCB)", "hazmat_suits": "HAZMAT suits",
    "breathing": "Breathing apparatus sets", "sandbags": "Sandbags", "lighting": "Portable lighting towers / generators",
    "trauma_kits": "Trauma & first-aid kits", "food": "Relief food packets",
}

EQUIPMENT: Dict[str, List[Tuple[str, List[int]]]] = {
    "FLOOD": [("pumps", [2, 4, 8, 14]), ("boats", [0, 0, 2, 4]), ("life_jackets", [0, 0, 20, 40]), ("sandbags", [0, 100, 300, 600])],
    "WATERLOGGING": [("pumps", [1, 2, 4, 6]), ("sandbags", [0, 50, 100, 200])],
    "CYCLONE": [("chainsaws", [2, 4, 6, 10]), ("jcb", [0, 1, 2, 3]), ("pumps", [0, 2, 4, 8]), ("lighting", [0, 1, 2, 4])],
    "TREE_FALL": [("chainsaws", [1, 2, 3, 4]), ("jcb", [0, 0, 1, 1])],
    "FIRE": [("breathing", [2, 4, 6, 10]), ("trauma_kits", [1, 2, 4, 8])],
    "BUILDING_COLLAPSE": [("jcb", [0, 1, 2, 3]), ("lighting", [0, 1, 2, 3]), ("trauma_kits", [2, 4, 8, 16])],
    "CHEMICAL": [("hazmat_suits", [2, 4, 8, 12]), ("breathing", [2, 4, 6, 10])],
    "ELECTRICAL": [("lighting", [0, 1, 1, 2])],
    "STAMPEDE": [("trauma_kits", [2, 4, 8, 12])],
    "MEDICAL": [("trauma_kits", [1, 2, 4, 6])],
    "OTHER": [("trauma_kits", [1, 1, 2, 4])],
}

MUTUAL_AID = {
    "TNFRS": "Request additional tenders from TNFRS Chennai control room (101)",
    "EMRI_108": "Request ambulances from 108 EMRI district control",
    "GCP": "Request patrol vehicles from Greater Chennai Police control room (100)",
    "GCC_SWD": "Request pump crews from adjacent GCC zone via the GCC EOC (1913)",
    "GCC_TREE": "Request tree crews from adjacent GCC zone via the GCC EOC (1913)",
    "TANGEDCO": "Request emergency line crew via TANGEDCO 94987 94987 helpline",
    "SDRF": "Request SDRF reinforcement via TNSDMA State EOC (1070)",
    "NDRF": "Request NDRF 4th Bn Arakkonam via TNSDMA",
}


def _team_caps(team: Any) -> List[str]:
    try:
        return json.loads(team.capabilities or "[]")
    except Exception:
        return []


def _pick_units(db: Session, category: str, count: int, lat: float, lng: float, exclude: set,
                prefer_caps: List[str], avoid_caps: Optional[List[str]] = None) -> List[Tuple[Any, float]]:
    from app.models import RescueTeam

    pool = db.query(RescueTeam).filter(RescueTeam.unit_category == category, RescueTeam.status == "AVAILABLE").all()
    ranked = []
    for t in pool:
        if t.id in exclude:
            continue
        d = ref.haversine_km(lat, lng, t.latitude, t.longitude)
        caps = _team_caps(t)
        bonus = -2.0 if any(c in caps for c in prefer_caps) else 0.0  # prefer specialists unless far away
        if avoid_caps and any(c in caps for c in avoid_caps):
            bonus += 6.0  # e.g. a children's hospital ambulance for an adult casualty: last resort only
        ranked.append((d + bonus, d, t))
    ranked.sort(key=lambda x: x[0])
    return [(t, d) for _, d, t in ranked[:count]]


def plan_requirements(hazard: str, severity: str, intel: Dict[str, Any]) -> List[Dict[str, Any]]:
    idx = SEV_INDEX.get(severity, 1)
    cues = set(intel.get("escalation_cues") or [])
    reqs = []
    for cat, counts, role, why in REQUIREMENTS.get(hazard, REQUIREMENTS["OTHER"]):
        n = counts[idx]
        if cat == "TNFRS" and n == 0 and ({"People reported trapped", "People reported stuck"} & cues):
            n, why = 1, why + " (people trapped)"
        if cat == "EMRI_108" and n == 0 and ({"Injuries reported", "Unconscious casualty reported"} & cues):
            n, why = 1, why + " (casualties reported)"
        if n > 0:
            reqs.append({"unit_category": cat, "count": n, "role": role, "why": why})
    return reqs


def run_planning_agent(
    db: Optional[Session],
    intel_result: Dict[str, Any],
    risk_result: Dict[str, Any],
    incident: Any = None,
    persist: bool = False,
    reassign: bool = False,
) -> Dict[str, Any]:
    """Select units and equipment. When persist=True, writes assignments & stock changes for `incident`."""
    timer = AgentTimer()
    intel, risk = intel_result["data"], risk_result["data"]
    hazard, severity = intel["hazard"], risk["severity"]
    lat, lng = intel["location"]["latitude"], intel["location"]["longitude"]
    idx = SEV_INDEX.get(severity, 1)
    reqs = plan_requirements(hazard, severity, intel)

    if db is None:
        data = {"requirements": reqs, "assigned_units": [], "equipment": [], "shortfalls": [],
                "total_personnel": 0, "action_plan": [], "note": "No database session; plan not staffed."}
        return agent_result(3, "DEGRADED", "Requirements computed without unit roster.", data, timer)

    from app.models import IncidentResourceAllocation, IncidentTeamAssignment, Resource

    # Keep units already working this incident (idempotent re-runs, officer overrides respected).
    existing: List[Any] = []
    if incident is not None:
        if reassign:
            release_incident_resources(db, incident, only_agent_assigned=True)
            db.flush()
        existing = [a for a in incident.team_assignments if a.status != "RELEASED" and a.team]

    have_by_cat: Dict[str, int] = {}
    for a in existing:
        have_by_cat[a.team.unit_category] = have_by_cat.get(a.team.unit_category, 0) + 1

    prefer = {"CHEMICAL": ["chemical", "gas"], "BUILDING_COLLAPSE": ["usar"], "FLOOD": ["boat_rescue"]}.get(hazard, [])
    at_school = (intel.get("at_institution") or {}).get("category") == "school"
    avoid = [] if at_school else ["paediatric"]

    assigned: List[Dict[str, Any]] = []
    shortfalls: List[Dict[str, Any]] = []
    used = {a.team_id for a in existing}

    for a in existing:
        d = ref.haversine_km(lat, lng, a.team.latitude, a.team.longitude)
        assigned.append(_unit_dict(a.team, a.role, d, kept=True, assigned_by=a.assigned_by or "AGENT"))

    for r in reqs:
        need = r["count"] - have_by_cat.get(r["unit_category"], 0)
        if need <= 0:
            continue
        picks = _pick_units(db, r["unit_category"], need, lat, lng, used,
                            prefer + (["paediatric"] if at_school and r["unit_category"] == "EMRI_108" else []), avoid)
        for team, d in picks:
            used.add(team.id)
            assigned.append(_unit_dict(team, r["role"], d, kept=False, assigned_by="AGENT"))
            if persist and incident is not None:
                db.add(IncidentTeamAssignment(incident_id=incident.id, team_id=team.id, role=r["role"],
                                              status="ASSIGNED", assigned_by="AGENT"))
                team.status = "ASSIGNED"
        if len(picks) < need:
            shortfalls.append({"unit_category": r["unit_category"], "missing": need - len(picks),
                               "escalation": MUTUAL_AID.get(r["unit_category"], "Escalate to State EOC")})

    # Equipment
    equipment: List[Dict[str, Any]] = []
    existing_alloc = {}
    if incident is not None:
        existing_alloc = {al.resource_id: al for al in incident.resource_allocations if al.status != "RELEASED"}
    eq_list = list(EQUIPMENT.get(hazard, []))
    if intel["is_water_hazard"] and intel.get("people_affected", 0) >= 20:
        eq_list.append(("food", [0, 0, 0, 0]))
    for key, counts in eq_list:
        want = counts[idx] if key != "food" else min(2000, int(intel["people_affected"]) * 2)
        if want <= 0:
            continue
        res = db.query(Resource).filter(Resource.name == RESOURCE_NAMES[key]).first()
        if res is None:
            shortfalls.append({"unit_category": f"EQUIPMENT:{key}", "missing": want, "escalation": "Item not in stockpile"})
            continue
        already = existing_alloc.get(res.id)
        if already:
            equipment.append({"key": key, "name": res.name, "quantity": already.quantity_allocated, "unit": res.unit, "kept": True})
            continue
        give = min(want, max(0, res.quantity))
        if give < want:
            shortfalls.append({"unit_category": f"EQUIPMENT:{key}", "missing": want - give,
                               "escalation": "Request from TNSDMA state warehouse"})
        if give > 0:
            equipment.append({"key": key, "name": res.name, "quantity": give, "unit": res.unit, "kept": False})
            if persist and incident is not None:
                res.quantity -= give
                res.status = "DEPLETED" if res.quantity == 0 else ("LOW" if res.quantity <= 2 else "READY")
                db.add(IncidentResourceAllocation(incident_id=incident.id, resource_id=res.id,
                                                  quantity_allocated=give, status="ALLOCATED"))

    total_personnel = sum(u["personnel"] for u in assigned)
    action_plan = _action_plan(hazard, severity, intel, assigned, shortfalls)
    data = {
        "requirements": reqs,
        "assigned_units": assigned,
        "equipment": equipment,
        "shortfalls": shortfalls,
        "mutual_aid_required": bool(shortfalls),
        "total_personnel": total_personnel,
        "action_plan": action_plan,
        "roster_note": ref.response_unit_catalogue().get("roster_note"),
    }
    primary = next((u for u in assigned if u["role"] == "PRIMARY"), assigned[0] if assigned else None)
    summary = (f"{len(assigned)} unit(s), {total_personnel} personnel"
               + (f"; primary {primary['name']} ({primary['straight_km']} km)" if primary else "; NO primary unit available")
               + (f"; {len(shortfalls)} shortfall(s) → mutual aid" if shortfalls else ""))
    status = "OK" if primary and not shortfalls else "DEGRADED"
    return agent_result(3, status, summary, data, timer)


def _unit_dict(team: Any, role: str, d: float, kept: bool, assigned_by: str) -> Dict[str, Any]:
    return {
        "team_id": team.id, "name": team.name, "unit_category": team.unit_category, "team_type": team.team_type,
        "role": role, "personnel": int(team.personnel or 0), "base": team.location_name,
        "latitude": team.latitude, "longitude": team.longitude, "straight_km": round(d, 2),
        "mobilisation_minutes": int(team.mobilisation_minutes or 3), "kept_from_previous_plan": kept,
        "assigned_by": assigned_by,
    }


def _action_plan(hazard: str, severity: str, intel: Dict[str, Any], units: List[Dict[str, Any]],
                 shortfalls: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    steps = [{"phase": "0–10 min", "action": f"Dispatch {len(units)} unit(s); alert {intel['location'].get('zone') or 'zone'} control room."}]
    inst = intel.get("at_institution")
    if inst:
        steps.append({"phase": "0–10 min", "action": f"Call head of '{inst['name']}': stop classes, start head-count, move students to assembly point."})
    elif intel.get("institutions_count_1km") and intel["time"]["school_hours"]:
        steps.append({"phase": "0–10 min", "action": f"Warn {intel['institutions_count_1km']} nearby school(s)/college(s); hold dismissal until area is safe."})
    if intel["is_water_hazard"]:
        sh = intel.get("nearest_shelters") or []
        if sh:
            steps.append({"phase": "10–30 min", "action": f"Open relief centre '{sh[0]['name']}' ({sh[0]['distance_km']} km) — verify it is above water first."})
        steps.append({"phase": "10–60 min", "action": "Start dewatering; clear drain inlets; divert traffic away from flooded subways."})
    if hazard in {"FIRE", "CHEMICAL"}:
        steps.append({"phase": "0–30 min", "action": "Establish 100 m cordon upwind; evacuate adjacent blocks."})
    if hazard in {"TREE_FALL", "CYCLONE", "ELECTRICAL"}:
        steps.append({"phase": "0–30 min", "action": "TANGEDCO to isolate feeders before cutting work starts."})
    hs = intel.get("nearest_hospitals") or []
    if hs:
        steps.append({"phase": "as needed", "action": f"Casualties to {hs[0]['name']} ({hs[0]['distance_km']} km)."})
    for s in shortfalls:
        steps.append({"phase": "immediately", "action": s["escalation"]})
    steps.append({"phase": "after clearance", "action": "Officer verifies site, updates complaint status, releases units."})
    return steps


def release_incident_resources(db: Session, incident: Any, only_agent_assigned: bool = False) -> None:
    """Release teams (back to AVAILABLE) and return allocated stock. Officer-assigned units are kept
    when only_agent_assigned=True (used when the agents re-plan)."""
    for a in list(incident.team_assignments):
        if a.status == "RELEASED":
            continue
        if only_agent_assigned and (a.assigned_by or "AGENT") != "AGENT":
            continue
        a.status = "RELEASED"
        if a.team and a.team.status != "OFF_DUTY":
            a.team.status = "AVAILABLE"
    if only_agent_assigned:
        return
    for al in list(incident.resource_allocations):
        if al.status != "RELEASED":
            al.status = "RELEASED"
            if al.resource:
                al.resource.quantity += al.quantity_allocated
                al.resource.status = "READY" if al.resource.quantity > 2 else "LOW"
