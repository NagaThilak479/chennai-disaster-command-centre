"""Agent 6 — Clearance Time Agent (time to clear the destruction).

Estimates how long until the site is safe and handed back, as
    arrival (from the ETA agent) + operation time + clean-up/handover,
where operation time = workload ÷ capacity of the units and equipment actually assigned.

Hazard workload models (planning estimates, not guarantees):
  FLOOD / WATERLOGGING  water volume = affected area × depth × street fraction;
                        dewatering at ~400 m³/h per GCC motor pump; continuing rain adds inflow.
  CYCLONE / TREE_FALL   fallen trees × 45 crew-minutes each, plus power restoration if TANGEDCO is needed.
  FIRE                  knock-down time by severity, shortened by extra tenders; then overhaul/cooling.
  BUILDING_COLLAPSE     search time per trapped person ÷ rescue teams, plus debris removal.
  CHEMICAL              containment + decontamination, scaled by HAZMAT capacity.
  ELECTRICAL / MEDICAL / STAMPEDE / OTHER  fixed phase durations by severity.
"""

from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List

from app.agents.base import AgentTimer, agent_result
from app.chennai import reference as ref

SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
PUMP_M3_PER_HOUR = 400.0
STREET_FRACTION = 0.35
MAX_PUMPED_DEPTH_M = 0.6  # deeper water recedes with the river, pumping only handles the residual  # share of the affected area that is road/open ground holding water


def _count(units: List[Dict[str, Any]], cat: str) -> int:
    return sum(1 for u in units if u["unit_category"] == cat)


def _equip(eq: List[Dict[str, Any]], key: str) -> int:
    return sum(int(e["quantity"]) for e in eq if e["key"] == key)


def _flood(intel, sev, units, eq) -> Dict[str, Any]:
    # Footprint the deployed units are responsible for (campus + approach streets),
    # not the whole neighbourhood: river-scale recession is governed by Adyar/Cooum
    # levels, so pumped depth is capped and the rest is reported as a caveat.
    radius_m = [60, 120, 200, 300][sev]
    fp = intel.get("flood_prone_nearby") or []
    local_depth = fp[0]["typical_inundation_depth_m"] if fp and fp[0]["distance_km"] <= 1.0 else [0.25, 0.4, 0.7, 1.1][sev]
    depth = min(local_depth, MAX_PUMPED_DEPTH_M)
    if intel["hazard"] == "WATERLOGGING":
        radius_m, depth = radius_m * 0.5, min(depth, 0.5)
    area = math.pi * radius_m ** 2
    volume = area * depth * STREET_FRACTION
    pumps = max(1, _equip(eq, "pumps"))
    rain = float(intel["weather"].get("rain_mm_hr") or 0.0)
    inflow = area * (rain / 1000.0) * 0.6  # m³/h still arriving (60 % runoff)
    net = max(PUMP_M3_PER_HOUR * pumps - inflow, PUMP_M3_PER_HOUR * pumps * 0.25)
    hours = volume / net
    rescue = 0.0
    if sev >= 2 and (_count(units, "SDRF") + _count(units, "NDRF")):
        rescue = 30.0 + 2.0 * min(300, intel.get("people_affected", 0)) / max(1, _count(units, "SDRF") + _count(units, "NDRF"))
    phases = []
    if rescue:
        phases.append({"phase": "Boat rescue / evacuation", "minutes": round(rescue)})
    phases.append({"phase": f"Dewatering ~{int(volume):,} m³ with {pumps} pump(s)", "minutes": round(hours * 60)})
    phases.append({"phase": "Drain de-silting & road check", "minutes": [20, 30, 60, 120][sev]})
    caveat = (f"Locality typically floods to ~{local_depth} m; water above {MAX_PUMPED_DEPTH_M} m recedes only as river/lake "
              "levels fall, which can add many hours." if local_depth > MAX_PUMPED_DEPTH_M else None)
    more = round(volume / max(PUMP_M3_PER_HOUR * (pumps + 4) - inflow, 1) * 60)
    return {"phases": phases, "inputs": {"area_m2": round(area), "depth_m": depth, "volume_m3": round(volume),
            "pumps": pumps, "rain_inflow_m3_h": round(inflow), "typical_local_depth_m": local_depth},
            "caveat": caveat,
            "what_if": f"+4 pumps → dewatering ≈ {more} min instead of {round(hours * 60)} min",
            "bottleneck": "pump capacity" if inflow < PUMP_M3_PER_HOUR * pumps else "continuing rainfall exceeds pumping"}


def _trees(intel, sev, units, eq) -> Dict[str, Any]:
    trees = [1, 3, 8, 25][sev] * (2 if intel["hazard"] == "CYCLONE" else 1)
    crews = max(1, _count(units, "GCC_TREE") + 0.5 * _count(units, "TNFRS"))
    saws = _equip(eq, "chainsaws")
    rate = 45.0 if saws >= crews else 70.0
    phases = [{"phase": f"Cut & remove ~{trees} fallen tree(s) with {crews:g} crew(s)", "minutes": round(trees * rate / crews)}]
    if _count(units, "TANGEDCO"):
        phases.insert(0, {"phase": "Isolate & restore power lines (TANGEDCO)", "minutes": [30, 60, 120, 240][sev]})
    if intel["hazard"] == "CYCLONE":
        phases.append({"phase": "Dewater low-lying streets", "minutes": [30, 60, 180, 480][sev]})
    phases.append({"phase": "Debris haul & road reopening", "minutes": [15, 30, 60, 180][sev]})
    return {"phases": phases, "inputs": {"estimated_trees": trees, "crews": crews, "chainsaws": saws},
            "what_if": f"+1 tree crew → cutting ≈ {round(trees * rate / (crews + 1))} min",
            "bottleneck": "tree crews"}


def _fire(intel, sev, units, eq) -> Dict[str, Any]:
    tenders = max(1, _count(units, "TNFRS"))
    knock = [25, 50, 110, 240][sev] / math.sqrt(tenders)
    phases = [{"phase": f"Fire knock-down with {tenders} tender(s)", "minutes": round(knock)},
              {"phase": "Overhaul, cooling & smoke ventilation", "minutes": [15, 30, 60, 120][sev]},
              {"phase": "Structural safety check & handover", "minutes": [10, 20, 45, 90][sev]}]
    return {"phases": phases, "inputs": {"tenders": tenders},
            "what_if": f"+1 tender → knock-down ≈ {round([25, 50, 110, 240][sev] / math.sqrt(tenders + 1))} min",
            "bottleneck": "fire tenders"}


def _collapse(intel, sev, units, eq) -> Dict[str, Any]:
    trapped = max(1, int(intel.get("people_affected") or 1))
    teams = max(1, _count(units, "NDRF") * 2 + _count(units, "SDRF") + _count(units, "TNFRS"))
    search = 45.0 * min(trapped, 200) / teams
    phases = [{"phase": f"Search & rescue ({trapped} people, {teams} rescue team-equivalents)", "minutes": round(search)},
              {"phase": "Shoring & debris removal", "minutes": [60, 180, 480, 1440][sev] / max(1, _equip(eq, "jcb") or 1) ** 0.5},
              {"phase": "Structural assessment & cordon handover", "minutes": [30, 60, 120, 240][sev]}]
    for p in phases:
        p["minutes"] = round(p["minutes"])
    return {"phases": phases, "inputs": {"people": trapped, "rescue_team_equivalents": teams},
            "what_if": f"+1 NDRF team → search ≈ {round(45.0 * min(trapped, 200) / (teams + 2))} min",
            "bottleneck": "USAR capacity"}


def _chemical(intel, sev, units, eq) -> Dict[str, Any]:
    suits = _equip(eq, "hazmat_suits")
    cap = max(1.0, suits / 4.0)
    phases = [{"phase": "Identify substance & isolate source", "minutes": [15, 30, 45, 60][sev]},
              {"phase": f"Containment ({suits} HAZMAT suits)", "minutes": round([30, 60, 150, 300][sev] / math.sqrt(cap))},
              {"phase": "Decontamination & air-quality all-clear", "minutes": [20, 45, 90, 180][sev]}]
    return {"phases": phases, "inputs": {"hazmat_suits": suits}, "what_if": "More HAZMAT suits shorten containment",
            "bottleneck": "HAZMAT-trained personnel"}


def _fixed(intel, sev, units, eq) -> Dict[str, Any]:
    h = intel["hazard"]
    table = {"ELECTRICAL": [("Isolate supply & make safe", [20, 40, 60, 120]), ("Repair / restore", [30, 60, 120, 240])],
             "MEDICAL": [("Treat & stabilise on site", [10, 15, 25, 40]), ("Transfer to hospital", [15, 20, 30, 45])],
             "STAMPEDE": [("Disperse crowd & triage", [15, 30, 60, 90]), ("Casualty transfer & area reopening", [20, 40, 90, 180])],
             "OTHER": [("Field assessment", [15, 20, 30, 45]), ("Mitigation & handover", [20, 45, 90, 180])]}
    rows = table.get(h, table["OTHER"])
    return {"phases": [{"phase": n, "minutes": v[sev]} for n, v in rows], "inputs": {}, "what_if": None,
            "bottleneck": "on-site assessment"}


MODELS = {"FLOOD": _flood, "WATERLOGGING": _flood, "CYCLONE": _trees, "TREE_FALL": _trees, "FIRE": _fire,
          "BUILDING_COLLAPSE": _collapse, "CHEMICAL": _chemical}


def run_clearance_agent(intel_result: Dict[str, Any], risk_result: Dict[str, Any], plan_result: Dict[str, Any],
                        eta_result: Dict[str, Any], now: datetime.datetime | None = None) -> Dict[str, Any]:
    timer = AgentTimer()
    now = now or datetime.datetime.now(datetime.timezone.utc)
    intel = intel_result["data"]
    sev = SEV.get(risk_result["data"]["severity"], 1)
    units = plan_result["data"].get("assigned_units", [])
    eq = plan_result["data"].get("equipment", [])

    model = MODELS.get(intel["hazard"], _fixed)(intel, sev, units, eq)
    op_minutes = sum(p["minutes"] for p in model["phases"])
    primary = eta_result["data"].get("primary_on_scene") or {}
    arrival = int(primary.get("eta_minutes") or 0)
    total = arrival + op_minutes

    confidence = "MEDIUM"
    if not units:
        confidence = "LOW"
    elif intel["hazard"] in {"BUILDING_COLLAPSE", "CYCLONE"} or sev == 3:
        confidence = "LOW"
    elif intel["hazard"] in {"MEDICAL", "FIRE", "TREE_FALL", "WATERLOGGING"}:
        confidence = "MEDIUM-HIGH"
    spread = {"LOW": (0.6, 1.8), "MEDIUM": (0.75, 1.5), "MEDIUM-HIGH": (0.8, 1.3)}[confidence]
    clear_at = now + datetime.timedelta(minutes=total)

    def fmt(m: float) -> str:
        m = int(round(m))
        return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"

    data = {
        "arrival_minutes": arrival,
        "operation_minutes": op_minutes,
        "total_minutes": total,
        "range_minutes": [int(total * spread[0]), int(total * spread[1])],
        "human_readable": fmt(total),
        "estimated_clear_at": clear_at.isoformat(),
        "estimated_clear_ist": clear_at.astimezone(ref.IST).strftime("%d %b %H:%M"),
        "phases": [{"phase": "Units reach site (ETA agent)", "minutes": arrival}] + model["phases"],
        "inputs": model["inputs"],
        "bottleneck": model["bottleneck"],
        "what_if": model["what_if"],
        "caveat": model.get("caveat"),
        "confidence": confidence,
        "disclaimer": "Planning estimate from workload ÷ assigned capacity; officers should update it from the field.",
    }
    summary = (f"Site expected clear in ~{fmt(total)} (by {data['estimated_clear_ist']} IST, range "
               f"{fmt(data['range_minutes'][0])}–{fmt(data['range_minutes'][1])}, confidence {confidence}); "
               f"bottleneck: {model['bottleneck']}.")
    return agent_result(6, "OK" if units else "DEGRADED", summary, data, timer)
