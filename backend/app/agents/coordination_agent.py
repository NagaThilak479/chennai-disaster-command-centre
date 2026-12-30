"""Command Orchestrator — runs the six Chennai agents in order and records the result.

    1 Disaster Intel  →  2 Risk Scoring  →  3 Planning & Troop Assignment
      →  4 Pathway  →  5 ETA  →  6 Clearance Time

Each agent is isolated: if one raises, the orchestrator records a FAILED step with the error
(visible in the officer Diagnostics view) and continues with safe defaults where possible.
"""

from __future__ import annotations

import datetime
import json
import traceback
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.agents.base import AGENT_NAMES, ORCHESTRATOR_NAME, AgentTimer, IncidentInput
from app.agents.clearance_agent import run_clearance_agent
from app.agents.eta_agent import run_eta_agent
from app.agents.intel_agent import run_intel_agent
from app.agents.pathway_agent import run_pathway_agent
from app.agents.planning_agent import run_planning_agent
from app.agents.risk_agent import run_risk_agent
from app.config import logger
from app.models import IncidentTeamAssignment

STATUS_ORDER = {"REPORTED": 0, "ANALYZING": 1, "PRIORITIZED": 2, "ASSIGNED": 3, "EN_ROUTE": 4, "ARRIVED": 5, "RESOLVED": 6}

# In-memory record of recent agent failures for the Diagnostics view.
AGENT_FAILURES: List[Dict[str, Any]] = []


def _failed(step: int, exc: Exception) -> Dict[str, Any]:
    tb = traceback.format_exc(limit=4)
    AGENT_FAILURES.insert(0, {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "agent": AGENT_NAMES[step],
                              "error": f"{type(exc).__name__}: {exc}", "traceback": tb})
    del AGENT_FAILURES[50:]
    logger.exception("%s failed", AGENT_NAMES[step])
    return {"step": step, "agent": AGENT_NAMES[step], "status": "FAILED", "summary": f"{type(exc).__name__}: {exc}",
            "elapsed_ms": 0, "data": {}}


def run_agents(db: Optional[Session], inp: IncidentInput, incident: Any = None, persist: bool = False,
               reassign: bool = False, upto: int = 6) -> List[Dict[str, Any]]:
    """Run agents 1..upto. Pure computation unless persist=True (then Planning writes assignments)."""
    results: List[Dict[str, Any]] = []
    try:
        intel = run_intel_agent(db, inp)
    except Exception as exc:  # Intel is required by everyone else
        return [_failed(1, exc)]
    results.append(intel)
    if upto < 2:
        return results

    try:
        risk = run_risk_agent(intel)
    except Exception as exc:
        risk = _failed(2, exc)
        risk["data"] = {"risk_score": 50, "severity": "MEDIUM", "factors": [], "recommendation": "Manual triage required."}
    results.append(risk)
    if upto < 3:
        return results

    try:
        plan = run_planning_agent(db, intel, risk, incident=incident, persist=persist, reassign=reassign)
    except Exception as exc:
        plan = _failed(3, exc)
        plan["data"] = {"assigned_units": [], "equipment": [], "shortfalls": [], "total_personnel": 0, "action_plan": []}
    results.append(plan)

    try:
        path = run_pathway_agent(intel, plan, blocked_roads=inp.blocked_roads)
    except Exception as exc:
        path = _failed(4, exc)
        path["data"] = {"unit_routes": [], "support_routes": []}
    results.append(path)

    try:
        eta = run_eta_agent(intel, plan, path)
    except Exception as exc:
        eta = _failed(5, exc)
        eta["data"] = {"per_unit": [], "first_on_scene": None, "primary_on_scene": None}
    results.append(eta)

    try:
        clr = run_clearance_agent(intel, risk, plan, eta)
    except Exception as exc:
        clr = _failed(6, exc)
        clr["data"] = {}
    results.append(clr)
    return results


def triage_preview(db: Optional[Session], inp: IncidentInput) -> Dict[str, Any]:
    """Intel + Risk only (no writes). Used to auto-prioritise citizen complaints on submission."""
    res = run_agents(db, inp, upto=2)
    intel = res[0]
    risk = res[1] if len(res) > 1 else None
    return {
        "risk_score": (risk or {}).get("data", {}).get("risk_score"),
        "severity": (risk or {}).get("data", {}).get("severity"),
        "summary": (risk or intel)["summary"],
        "zone": intel.get("data", {}).get("location", {}).get("zone"),
        "agents": res,
    }


def _advance(incident: Any, target: str) -> None:
    if STATUS_ORDER.get(target, 0) > STATUS_ORDER.get((incident.status or "REPORTED").upper(), 0):
        incident.status = target


def run_pipeline(db: Session, incident: Any, blocked_roads: Sequence[str] = (), reassign: bool = False,
                 auto_deploy: bool = False, trigger: str = "COORDINATE_WORKFLOW", broadcast: bool = True) -> Dict[str, Any]:
    """Run all six agents for a stored incident and persist everything."""
    from app.models import AgentEvent, RiskAssessmentHistory, RouteData

    if (incident.status or "").upper() == "RESOLVED":
        raise ValueError(f"Incident #{incident.id} is already RESOLVED and cannot be re-coordinated.")

    timer = AgentTimer()
    inp = IncidentInput.from_incident(incident, blocked_roads=tuple(blocked_roads))
    results = run_agents(db, inp, incident=incident, persist=True, reassign=reassign)
    db.flush()
    by_step = {r["step"]: r for r in results}

    intel = by_step.get(1, {}).get("data", {})
    risk = by_step.get(2, {}).get("data", {})
    plan = by_step.get(3, {}).get("data", {})
    path = by_step.get(4, {}).get("data", {})
    eta = by_step.get(5, {}).get("data", {})
    clr = by_step.get(6, {}).get("data", {})

    if intel:
        loc = intel.get("location", {})
        incident.hazard_code = intel.get("hazard")
        incident.zone = loc.get("zone")
        incident.ward = loc.get("ward")
        incident.institution_name = (intel.get("at_institution") or {}).get("name")
        _advance(incident, "ANALYZING")
    if risk:
        incident.risk_score = int(risk.get("risk_score", 0))
        incident.severity = str(risk.get("severity", "MEDIUM"))
        incident.risk_factors = json.dumps([f"{f['factor']}: +{f['points']} — {f['reason']}" for f in risk.get("factors", [])])
        _advance(incident, "PRIORITIZED")
        last = (db.query(RiskAssessmentHistory).filter(RiskAssessmentHistory.incident_id == incident.id)
                .order_by(RiskAssessmentHistory.id.desc()).first())
        if not (last and last.risk_score == incident.risk_score and last.trigger_source == trigger):
            db.add(RiskAssessmentHistory(incident_id=incident.id, risk_score=incident.risk_score, severity=incident.severity,
                                         trigger_source=trigger, ml_integrated=False,
                                         summary=by_step[2]["summary"][:500]))

    if plan.get("assigned_units"):
        _advance(incident, "ASSIGNED")
    incident.total_personnel = int(plan.get("total_personnel") or 0)

    # Routes: one row per unit, refreshed on each run.
    for old in list(incident.routes):
        db.delete(old)
    db.flush()
    eta_by_team = {e["team_id"]: e for e in eta.get("per_unit", [])}
    blocked_req = set(path.get("blocked_roads_requested") or [])
    for r in path.get("unit_routes", []):
        e = eta_by_team.get(r["team_id"], {})
        db.add(RouteData(incident_id=incident.id, route_name=r["unit"], road_name=" → ".join(r["road_names"][:3]) or r["method"],
                         distance_km=r["distance_km"], eta_minutes=e.get("eta_minutes"), is_blocked=bool(blocked_req),
                         geometry_json=json.dumps(r["coordinates"])))
    db.flush()
    live_assignments = db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.incident_id == incident.id).all()
    for a in live_assignments:
        e = eta_by_team.get(a.team_id)
        if e and a.status != "RELEASED":
            a.eta_minutes = e["eta_minutes"]
            a.route_km = e["distance_km"]

    first = eta.get("first_on_scene") or {}
    if first:
        incident.eta_minutes = first.get("eta_minutes")
        incident.estimated_arrival_at = datetime.datetime.fromisoformat(first["arrival_at"])
    if clr.get("total_minutes") is not None:
        incident.clearance_minutes = int(clr["total_minutes"])
        incident.estimated_clear_at = datetime.datetime.fromisoformat(clr["estimated_clear_at"])

    recs = [risk.get("recommendation", "")] + [f"[{s['phase']}] {s['action']}" for s in plan.get("action_plan", [])[:6]]
    incident.recommendations = " ".join(x for x in recs if x)

    if auto_deploy:
        _advance(incident, "EN_ROUTE")
        for a in incident.team_assignments:
            if a.status == "ASSIGNED" and a.team:
                a.status = "EN_ROUTE"
                a.team.status = "EN_ROUTE"

    for r in results:
        sev = {"FAILED": "CRITICAL", "DEGRADED": "WARNING"}.get(r["status"], "INFO")
        if r["step"] == 2 and r["status"] == "OK" and incident.severity in {"CRITICAL", "HIGH"}:
            sev = "CRITICAL" if incident.severity == "CRITICAL" else "WARNING"
        db.add(AgentEvent(incident_id=incident.id, agent_name=r["agent"], title=f"Step {r['step']} — {r['status']}",
                          message=r["summary"][:1500], severity=sev))

    statuses = [r["status"] for r in results]
    overall = "FAILED" if "FAILED" in statuses else ("DEGRADED" if "DEGRADED" in statuses else "OK")
    headline = (f"{incident.severity} ({incident.risk_score}/100) · {len(plan.get('assigned_units', []))} units / "
                f"{incident.total_personnel} personnel · first ETA {incident.eta_minutes or '?'} min · "
                f"clear in ~{clr.get('human_readable', '?')}")
    db.add(AgentEvent(incident_id=incident.id, agent_name=ORCHESTRATOR_NAME, title=f"Pipeline {overall}",
                      message=headline, severity="SUCCESS" if overall == "OK" else "WARNING"))

    report = {
        "incident_id": incident.id,
        "trigger": trigger,
        "overall_status": overall,
        "headline": headline,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "elapsed_ms": timer.ms(),
        "agents": results,
    }
    incident.agent_report_json = json.dumps(report, default=str)
    incident.pipeline_runs = int(incident.pipeline_runs or 0) + 1
    db.commit()

    if broadcast:
        try:
            from app.services.realtime_processor import broadcast_incident_update
            from app.services.ws_manager import ws_manager

            ws_manager.broadcast_from_sync("agent_event", {"incident_id": incident.id, "agent_name": ORCHESTRATOR_NAME,
                                                           "title": f"Pipeline {overall}", "message": headline,
                                                           "severity": "INFO"}, is_simulated=False)
            broadcast_incident_update(db, incident.id, "incident_update")
        except Exception as exc:  # broadcasting must never break the pipeline
            logger.warning("Pipeline broadcast failed: %s", exc)
    return report


def coordinate_incident_response(db: Session, incident: Any, is_blocked: bool = False, auto_deploy: bool = False,
                                 blocked_roads: Optional[Sequence[str]] = None, reassign: bool = False,
                                 **_legacy: Any) -> Dict[str, Any]:
    """Router entry point (kept for existing callers)."""
    roads = list(blocked_roads or [])
    if is_blocked and not roads:
        # Legacy "simulate blockage" flag: block the main road of the current primary route.
        prim = next((r for r in incident.routes if r.road_name), None)
        if prim and prim.road_name:
            roads = [prim.road_name.split(" → ")[0]]
    return run_pipeline(db, incident, blocked_roads=roads, reassign=reassign, auto_deploy=auto_deploy)


def lifecycle_message(action: str, incident: Any) -> Dict[str, str]:
    """Human-readable event for manual lifecycle actions (deploy / arrive / resolve)."""
    teams = ", ".join(a.team.name for a in incident.team_assignments if a.team and a.status != "RELEASED") or "Assigned units"
    msgs = {
        "DEPLOY": (f"{teams} dispatched to {incident.location}.", "SUCCESS"),
        "ARRIVE": (f"Units on scene at {incident.location}. Operations started.", "SUCCESS"),
        "RESOLVE": (f"{incident.disaster_type} at {incident.location} cleared; units released.", "SUCCESS"),
    }
    text, sev = msgs.get(action.upper(), (f"{action} recorded for {incident.location}.", "INFO"))
    return {"message": text, "severity": sev}
