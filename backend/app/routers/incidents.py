"""Incidents: create, run the six-agent pipeline, manual troop assignment, and lifecycle (officer only)."""

import datetime
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.agents.coordination_agent import lifecycle_message, run_agents, run_pipeline
from app.agents.base import IncidentInput, ORCHESTRATOR_NAME
from app.agents.planning_agent import release_incident_resources
from app.config import CHENNAI_DEFAULT_LAT, CHENNAI_DEFAULT_LNG, logger
from app.database import get_db
from app.models import (
    AgentEvent,
    Complaint,
    ComplaintStatusHistory,
    Incident,
    IncidentResourceAllocation,
    IncidentTeamAssignment,
    Operator,
    RescueTeam,
    RiskAssessmentHistory,
)
from app.schemas import (
    CoordinateWorkflowRequest,
    IncidentCreate,
    IncidentSchema,
    RiskAssessmentHistorySchema,
    SimulationRequest,
)
from app.services.auth_service import require_officer
from app.services.disaster_simulation_engine import disaster_simulation_manager
from app.services.realtime_processor import broadcast_incident_update
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/incidents", tags=["Incidents & Six-Agent Pipeline"])


def _load(db: Session, incident_id: int) -> Incident:
    incident = (
        db.query(Incident)
        .options(
            selectinload(Incident.events),
            selectinload(Incident.routes),
            selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
            selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
            selectinload(Incident.risk_history),
        )
        .filter(Incident.id == incident_id)
        .first()
    )
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


def _run(db: Session, incident: Incident, **kw: Any) -> Dict[str, Any]:
    try:
        return run_pipeline(db, incident, **kw)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        db.rollback()
        logger.exception("Six-agent pipeline failed on incident_id=%s", incident.id)
        raise HTTPException(status_code=500, detail="Six-agent pipeline encountered an internal error (see Diagnostics).")


def _not_resolved(incident: Incident) -> None:
    if (incident.status or "").upper() == "RESOLVED":
        raise HTTPException(status_code=409, detail=f"Incident #{incident.id} is already RESOLVED.")


@router.post("", response_model=IncidentSchema)
def create_incident(
    payload: IncidentCreate,
    run_agents_now: bool = Query(default=True, description="Run the six-agent pipeline immediately"),
    db: Session = Depends(get_db),
    officer: Operator = Depends(require_officer),
):
    incident = Incident(
        title=payload.title or f"{payload.disaster_type.strip()} — {payload.location.strip()}",
        disaster_type=payload.disaster_type.strip(),
        location=payload.location.strip(),
        people_affected=payload.people_affected,
        description=payload.description,
        latitude=payload.latitude if payload.latitude is not None else CHENNAI_DEFAULT_LAT,
        longitude=payload.longitude if payload.longitude is not None else CHENNAI_DEFAULT_LNG,
        status="REPORTED",
        record_origin=payload.record_origin or "operational",
    )
    db.add(incident)
    db.flush()
    db.add(AgentEvent(incident_id=incident.id, agent_name=ORCHESTRATOR_NAME, title="Incident Logged",
                      message=f"{incident.disaster_type} at {incident.location} logged by {officer.badge_number}.",
                      severity="INFO"))
    db.commit()
    if run_agents_now:
        _run(db, _load(db, incident.id))
    else:
        broadcast_incident_update(db, incident.id, "incident_update")
    return _load(db, incident.id)


@router.get("", response_model=List[IncidentSchema])
def list_incidents(
    origin: Optional[str] = Query(default=None),
    include_test: bool = Query(default=True),
    status: Optional[str] = Query(default=None, description="e.g. OPEN for all non-resolved"),
    db: Session = Depends(get_db),
    _officer: Operator = Depends(require_officer),
):
    q = db.query(Incident).options(
        selectinload(Incident.events),
        selectinload(Incident.routes),
        selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
        selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
        selectinload(Incident.risk_history),
    )
    if origin:
        q = q.filter(Incident.record_origin == origin.strip().lower())
    elif not include_test:
        q = q.filter((Incident.record_origin != "test") | (Incident.record_origin.is_(None)))
    if status:
        q = q.filter(Incident.status != "RESOLVED") if status.upper() == "OPEN" else q.filter(Incident.status == status.upper())
    return q.order_by(Incident.created_at.desc()).all()


@router.get("/{incident_id}", response_model=IncidentSchema)
def get_incident(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    return _load(db, incident_id)


@router.get("/{incident_id}/agent-report")
def get_agent_report(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    """Full output of the last six-agent run (per-agent status, data, timings)."""
    inc = _load(db, incident_id)
    if not inc.agent_report_json:
        raise HTTPException(status_code=404, detail="Agents have not run for this incident yet.")
    return json.loads(inc.agent_report_json)


@router.get("/{incident_id}/risk-history", response_model=List[RiskAssessmentHistorySchema])
def get_incident_risk_history(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    _load(db, incident_id)
    return (db.query(RiskAssessmentHistory).filter(RiskAssessmentHistory.incident_id == incident_id)
            .order_by(RiskAssessmentHistory.recorded_at.desc()).all())


@router.post("/{incident_id}/coordinate")
def coordinate_incident(
    incident_id: int,
    payload: CoordinateWorkflowRequest = CoordinateWorkflowRequest(),
    db: Session = Depends(get_db),
    _o: Operator = Depends(require_officer),
):
    """Run all six agents (Intel → Risk → Planning → Pathway → ETA → Clearance) and persist the plan."""
    inc = _load(db, incident_id)
    roads = list(payload.blocked_roads or [])
    if payload.is_blocked and not roads:
        prim = next((r for r in inc.routes if r.road_name and "→" in r.road_name), None) or next(iter(inc.routes), None)
        if prim and prim.road_name:
            roads = [prim.road_name.split(" → ")[0]]
    report = _run(db, inc, blocked_roads=roads, reassign=payload.reassign, auto_deploy=payload.auto_deploy)
    updated = _load(db, incident_id)
    ws_manager.broadcast_from_sync("risk_update", {"incident_id": updated.id, "risk_score": updated.risk_score,
                                                   "severity": updated.severity, "trigger_source": "COORDINATE_WORKFLOW"},
                                   is_simulated=False)
    return {"incident": IncidentSchema.model_validate(updated), "workflow": report}


@router.post("/{incident_id}/analyze", response_model=IncidentSchema)
def analyze_incident(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    """Agents 1–2 only: refresh intel and risk score without changing assignments."""
    inc = _load(db, incident_id)
    _not_resolved(inc)
    res = run_agents(db, IncidentInput.from_incident(inc), upto=2)
    if len(res) < 2 or res[1]["status"] == "FAILED":
        raise HTTPException(status_code=500, detail=res[-1]["summary"])
    risk = res[1]["data"]
    inc.risk_score, inc.severity = int(risk["risk_score"]), risk["severity"]
    inc.hazard_code = res[0]["data"]["hazard"]
    inc.zone = res[0]["data"]["location"].get("zone")
    if inc.status == "REPORTED":
        inc.status = "PRIORITIZED"
    for r in res:
        db.add(AgentEvent(incident_id=inc.id, agent_name=r["agent"], title=f"Step {r['step']} — {r['status']}",
                          message=r["summary"][:1500], severity="INFO"))
    db.add(RiskAssessmentHistory(incident_id=inc.id, risk_score=inc.risk_score, severity=inc.severity,
                                 trigger_source="ANALYSIS", ml_integrated=False, summary=res[1]["summary"][:500]))
    db.commit()
    broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


@router.post("/{incident_id}/allocate", response_model=IncidentSchema)
def allocate_resources(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    inc = _load(db, incident_id)
    _run(db, inc)
    return _load(db, incident_id)


class RouteRequest(BaseModel):
    is_blocked: bool = False
    blocked_roads: List[str] = Field(default_factory=list, max_length=10)


@router.post("/{incident_id}/route", response_model=IncidentSchema)
def recompute_routes(
    incident_id: int,
    is_blocked: bool = Query(default=False),
    payload: Optional[RouteRequest] = None,
    db: Session = Depends(get_db),
    _o: Operator = Depends(require_officer),
):
    """Re-run Pathway/ETA/Clearance (assignments are kept). Optionally block roads by name."""
    inc = _load(db, incident_id)
    roads = list(payload.blocked_roads) if payload else []
    if (is_blocked or (payload and payload.is_blocked)) and not roads:
        prim = next(iter(inc.routes), None)
        if prim and prim.road_name and "→" in prim.road_name:
            roads = [prim.road_name.split(" → ")[0]]
    _run(db, inc, blocked_roads=roads, trigger="REROUTE")
    return _load(db, incident_id)


class AssignTeamRequest(BaseModel):
    team_id: int
    role: str = Field(default="SUPPORT", pattern="^(PRIMARY|SUPPORT|TRAFFIC|MEDICAL|RESCUE)$")
    rerun_agents: bool = True


@router.post("/{incident_id}/assign-team", response_model=IncidentSchema)
def assign_team(incident_id: int, payload: AssignTeamRequest, db: Session = Depends(get_db),
                officer: Operator = Depends(require_officer)):
    """Officer override: add a specific unit. ETA/clearance are recomputed with it included."""
    inc = _load(db, incident_id)
    _not_resolved(inc)
    team = db.query(RescueTeam).filter(RescueTeam.id == payload.team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    existing = next((a for a in inc.team_assignments if a.team_id == team.id), None)
    if existing and existing.status != "RELEASED":
        raise HTTPException(status_code=409, detail=f"{team.name} is already assigned to this incident.")
    busy = (db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.team_id == team.id,
                                                    IncidentTeamAssignment.status != "RELEASED",
                                                    IncidentTeamAssignment.incident_id != inc.id).first())
    if busy or team.status not in {"AVAILABLE"}:
        raise HTTPException(status_code=409, detail=f"{team.name} is {team.status}"
                            + (f" (on incident #{busy.incident_id})" if busy else "") + "; release it first.")
    if existing:  # previously released on this incident: re-activate the same row (unique constraint)
        existing.status, existing.role, existing.assigned_by = "ASSIGNED", payload.role, officer.badge_number
    else:
        db.add(IncidentTeamAssignment(incident_id=inc.id, team_id=team.id, role=payload.role, status="ASSIGNED",
                                      assigned_by=officer.badge_number))
    team.status = "ASSIGNED"
    db.add(AgentEvent(incident_id=inc.id, agent_name="Officer Override", title="Unit Assigned",
                      message=f"{officer.badge_number} assigned {team.name} as {payload.role}.", severity="INFO"))
    db.commit()
    if payload.rerun_agents:
        _run(db, _load(db, incident_id), trigger="OFFICER_ASSIGNMENT")
    else:
        broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


class ReleaseTeamRequest(BaseModel):
    team_id: int
    reason: Optional[str] = Field(default=None, max_length=300)


@router.post("/{incident_id}/release-team", response_model=IncidentSchema)
def release_team(incident_id: int, payload: ReleaseTeamRequest, db: Session = Depends(get_db),
                 officer: Operator = Depends(require_officer)):
    inc = _load(db, incident_id)
    a = next((x for x in inc.team_assignments if x.team_id == payload.team_id and x.status != "RELEASED"), None)
    if not a:
        raise HTTPException(status_code=404, detail="That unit is not active on this incident.")
    a.status = "RELEASED"
    if a.team:
        a.team.status = "AVAILABLE"
    db.add(AgentEvent(incident_id=inc.id, agent_name="Officer Override", title="Unit Released",
                      message=f"{officer.badge_number} released {a.team.name if a.team else payload.team_id}"
                              + (f": {payload.reason}" if payload.reason else "."), severity="INFO"))
    db.commit()
    broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


@router.post("/{incident_id}/deploy", response_model=IncidentSchema)
def deploy_teams(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    inc = _load(db, incident_id)
    _not_resolved(inc)
    active = [a for a in inc.team_assignments if a.status != "RELEASED" and a.team]
    if not active:
        raise HTTPException(status_code=409, detail="No units assigned. Run the agents or assign a unit first.")
    for a in active:
        if a.status == "ASSIGNED":
            a.status = "EN_ROUTE"
            a.team.status = "EN_ROUTE"
    inc.status = "EN_ROUTE"
    msg = lifecycle_message("DEPLOY", inc)
    db.add(AgentEvent(incident_id=inc.id, agent_name=ORCHESTRATOR_NAME, title="Units Dispatched", **msg))
    db.commit()
    ws_manager.broadcast_from_sync("resource_update", {"incident_id": inc.id, "status": "EN_ROUTE"}, is_simulated=False)
    broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


@router.post("/{incident_id}/arrive", response_model=IncidentSchema)
def mark_arrived(incident_id: int, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    inc = _load(db, incident_id)
    _not_resolved(inc)
    for a in inc.team_assignments:
        if a.status != "RELEASED" and a.team:
            a.status = "ON_SCENE"
            a.team.status = "ON_SCENE"
    inc.status = "ARRIVED"
    msg = lifecycle_message("ARRIVE", inc)
    db.add(AgentEvent(incident_id=inc.id, agent_name=ORCHESTRATOR_NAME, title="Units On Scene", **msg))
    db.commit()
    ws_manager.broadcast_from_sync("resource_update", {"incident_id": inc.id, "status": "ON_SCENE"}, is_simulated=False)
    broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


@router.post("/{incident_id}/resolve", response_model=IncidentSchema)
def mark_resolved(incident_id: int, db: Session = Depends(get_db), officer: Operator = Depends(require_officer)):
    inc = _load(db, incident_id)
    if (inc.status or "").upper() == "RESOLVED":
        if inc.is_simulated or inc.record_origin == "simulated_detection":
            disaster_simulation_manager.resolve_simulated_incident(db, inc, officer=officer, already_committed=True)
        return _load(db, incident_id)

    inc.evacuated_count = inc.people_affected
    inc.resolved_at = datetime.datetime.now(datetime.timezone.utc)
    inc.eta_minutes = 0
    release_incident_resources(db, inc)
    inc.status = "RESOLVED"
    msg = lifecycle_message("RESOLVE", inc)
    db.add(AgentEvent(incident_id=inc.id, agent_name=ORCHESTRATOR_NAME, title="Incident Resolved", **msg))

    linked = db.query(Complaint).filter(Complaint.linked_incident_id == inc.id, Complaint.status != "RESOLVED").all()
    for c in linked:
        c.status = "RESOLVED"
        c.public_note = f"The site has been cleared by response teams (incident #{inc.id})."
        db.add(ComplaintStatusHistory(complaint_id=c.id, status="RESOLVED", public_message=c.public_note,
                                      changed_by_role="COMMAND_SYSTEM"))
        if c.response_track and c.response_track.response_status not in {"RESOLVED", "CANCELLED"}:
            c.response_track.response_status = "RESOLVED"
            c.response_track.eta_minutes = 0
            c.response_track.road_eta_minutes = 0.0
    db.commit()
    for c in linked:
        payload = {
            "complaint_ref": c.complaint_ref,
            "status": c.status,
            "public_note": c.public_note,
            "linked_incident_id": c.linked_incident_id,
        }
        ws_manager.broadcast_from_sync("complaint_updated", payload, is_simulated=False)
        ws_manager.broadcast_complaint_from_sync(c.complaint_ref, "complaint_updated", payload, is_simulated=False)
    ws_manager.broadcast_from_sync("resource_update", {"incident_id": inc.id, "status": "AVAILABLE"}, is_simulated=False)
    if inc.is_simulated or inc.record_origin == "simulated_detection":
        disaster_simulation_manager.resolve_simulated_incident(db, inc, officer=officer, already_committed=True)
    else:
        broadcast_incident_update(db, inc.id, "incident_update")
    return _load(db, incident_id)


@router.post("/{incident_id}/simulate", response_model=IncidentSchema)
def run_simulation(incident_id: int, payload: SimulationRequest, db: Session = Depends(get_db),
                   _o: Operator = Depends(require_officer)):
    """What-if drills. Each condition changes the scenario, then the agents re-plan."""
    inc = _load(db, incident_id)
    _not_resolved(inc)
    cond = payload.condition
    roads: List[str] = []
    note = ""
    reassign = False
    if cond == "road_blockage":
        prim = next((r for r in inc.routes if r.road_name and "→" in r.road_name), None) or next(iter(inc.routes), None)
        roads = [prim.road_name.split(" → ")[0]] if prim and prim.road_name else []
        note = f"Road blocked: {', '.join(roads) or 'primary corridor'}."
    elif cond == "clear_blockage":
        note = "Road blockage cleared."
    elif cond == "fire_spread":
        inc.people_affected = int(round((inc.people_affected or 0) * 1.5)) + 5
        inc.description = f"{inc.description or ''} Hazard is spreading to adjacent blocks.".strip()
        note = f"Hazard spreading; people affected now {inc.people_affected}."
    elif cond == "trapped_people":
        inc.description = f"{inc.description or ''} People reported trapped.".strip()
        note = "People reported trapped."
    elif cond == "heavy_rain":
        from app.services.sensor_simulator import sensor_simulator

        sensor_simulator.set_scenario("critical")
        sensor_simulator.generate_tick()
        note = "All Chennai gauges switched to CRITICAL rainfall scenario (simulated)."
    elif cond == "resource_outage":
        prim = next((a for a in inc.team_assignments if a.status != "RELEASED" and a.role == "PRIMARY" and a.team), None)
        if prim:
            prim.status = "RELEASED"
            prim.team.status = "OFF_DUTY"
            note = f"{prim.team.name} went out of service (OFF_DUTY); agents re-plan."
        reassign = False
    elif cond != "none":
        raise HTTPException(status_code=422, detail=f"Unknown condition '{cond}'.")
    db.add(AgentEvent(incident_id=inc.id, agent_name="Scenario Simulator", title=f"Simulation: {cond}",
                      message=note or "No change.", severity="WARNING"))
    db.commit()
    _run(db, _load(db, incident_id), blocked_roads=roads, reassign=reassign, trigger=f"SIMULATION_{cond.upper()}")
    return _load(db, incident_id)
