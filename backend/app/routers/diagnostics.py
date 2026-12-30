"""Officer diagnostics: health of every subsystem, agent self-test, data-integrity checks, recent errors."""

from __future__ import annotations

import datetime
import platform
import sys
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.agents.base import IncidentInput
from app.agents.coordination_agent import AGENT_FAILURES, run_agents
from app.chennai import reference as ref
from app.config import COMMAND_API_KEY, ENABLE_EXTERNAL_DATA, ENABLE_OSRM, OFFICER_AUTH_SECRET
from app.database import get_db
from app.models import (
    Complaint,
    Incident,
    IncidentResourceAllocation,
    IncidentTeamAssignment,
    Operator,
    RescueTeam,
    Resource,
)
from app.models_chennai import (
    ChennaiFireStation,
    ChennaiHospital,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiWard,
    ChennaiZone,
)
from app.services.auth_service import require_officer
from app.services.diagnostics_log import clear_records, recent_records
from app.services.road_graph import get_road_graph
from app.services.sensor_simulator import sensor_simulator
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/diagnostics", tags=["Officer Diagnostics"])

SELF_TEST_INPUT = dict(hazard_text="Flood", latitude=13.0228, longitude=80.2245, location="Self-test: Saidapet",
                       description="water rising, children stuck", people_affected=50)


def _integrity(db: Session) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    active = {a.team_id for a in db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.status != "RELEASED").all()}
    for t in db.query(RescueTeam).all():
        if t.status in {"ASSIGNED", "EN_ROUTE", "ON_SCENE"} and t.id not in active:
            issues.append({"severity": "WARNING", "code": "ORPHAN_BUSY_UNIT", "fixable": True,
                           "message": f"{t.name} is {t.status} but has no active assignment (stuck unit)."})
        if t.status == "AVAILABLE" and t.id in active:
            issues.append({"severity": "WARNING", "code": "AVAILABLE_BUT_ASSIGNED", "fixable": True,
                           "message": f"{t.name} is AVAILABLE but still has an open assignment."})
    for a in (db.query(IncidentTeamAssignment).join(Incident).filter(IncidentTeamAssignment.status != "RELEASED",
                                                                     Incident.status == "RESOLVED").all()):
        issues.append({"severity": "WARNING", "code": "ASSIGNMENT_ON_RESOLVED_INCIDENT", "fixable": True,
                       "message": f"Unit #{a.team_id} still assigned to resolved incident #{a.incident_id}."})
    for r in db.query(Resource).filter(Resource.quantity < 0).all():
        issues.append({"severity": "ERROR", "code": "NEGATIVE_STOCK", "fixable": True,
                       "message": f"{r.name} has negative quantity {r.quantity}."})
    stale = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=30)
    for i in db.query(Incident).filter(Incident.status.in_(["REPORTED", "ANALYZING", "PRIORITIZED"])).all():
        created = i.created_at if i.created_at.tzinfo else i.created_at.replace(tzinfo=datetime.timezone.utc)
        if created < stale:
            issues.append({"severity": "WARNING", "code": "UNSTAFFED_INCIDENT", "fixable": False,
                           "message": f"Incident #{i.id} '{i.title}' has had no units for over 30 min."})
    for c in db.query(Complaint).filter(Complaint.status == "SUBMITTED").all():
        sub = c.submitted_at if c.submitted_at.tzinfo else c.submitted_at.replace(tzinfo=datetime.timezone.utc)
        if sub < stale and (c.ai_severity in {"HIGH", "CRITICAL"}):
            issues.append({"severity": "WARNING", "code": "URGENT_COMPLAINT_UNREVIEWED", "fixable": False,
                           "message": f"{c.complaint_ref} ({c.ai_severity}) waiting over 30 min for review."})
    return issues


@router.get("")
def run_diagnostics(db: Session = Depends(get_db), _o: Operator = Depends(require_officer)) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str, level: str = "ERROR") -> None:
        checks.append({"check": name, "status": "PASS" if ok else level, "detail": detail})

    try:
        db.execute(text("SELECT 1"))
        check("Database", True, "SQLite reachable")
    except Exception as exc:
        check("Database", False, str(exc))

    gis = {m.__tablename__: db.query(m).count() for m in
           (ChennaiZone, ChennaiWard, ChennaiSchool, ChennaiRoad, ChennaiHospital, ChennaiFireStation, ChennaiShelter)}
    check("Chennai GIS tables", gis["chennai_schools"] > 0 and gis["chennai_wards"] > 0,
          ", ".join(f"{k.replace('chennai_', '')}={v}" for k, v in gis.items()))
    g = get_road_graph().status()
    check("Road graph (Pathway agent)", g["loaded"], f"{g['nodes']} nodes / {g['edges']} edges" if g["loaded"] else str(g["error"]))
    check("Flood-prone localities dataset", len(ref.flood_prone_localities()) > 0, f"{len(ref.flood_prone_localities())} localities")
    check("Chennai disaster history", len(ref.disaster_history()) > 0, f"{len(ref.disaster_history())} events")
    check("Schools & colleges layer", len(ref.institutions()) > 0, f"{len(ref.institutions())} institutions")
    n_units = db.query(RescueTeam).count()
    n_avail = db.query(RescueTeam).filter(RescueTeam.status == "AVAILABLE").count()
    check("Response units", n_units > 0, f"{n_avail}/{n_units} available", level="ERROR" if n_units == 0 else "WARNING")
    if n_units and n_avail == 0:
        checks[-1]["status"] = "WARNING"
    check("Officer auth secret", "change-me" not in OFFICER_AUTH_SECRET,
          "Custom OFFICER_AUTH_SECRET set" if "change-me" not in OFFICER_AUTH_SECRET else
          "Using the development default — set OFFICER_AUTH_SECRET in backend/.env before deployment", level="WARNING")

    self_test = run_agents(db, IncidentInput(**SELF_TEST_INPUT), persist=False)
    for r in self_test:
        check(f"Agent {r['step']}: {r['agent']}", r["status"] != "FAILED",
              f"{r['status']} in {r['elapsed_ms']} ms — {r['summary'][:160]}", level="ERROR")

    integrity = _integrity(db)
    status = "HEALTHY"
    if any(c["status"] == "ERROR" for c in checks) or any(i["severity"] == "ERROR" for i in integrity):
        status = "ERROR"
    elif any(c["status"] == "WARNING" for c in checks) or integrity:
        status = "WARNING"

    return {
        "overall": status,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "checks": checks,
        "integrity_issues": integrity,
        "agent_self_test": [{k: r[k] for k in ("step", "agent", "status", "summary", "elapsed_ms")} for r in self_test],
        "recent_agent_failures": AGENT_FAILURES[:20],
        "recent_log_errors": recent_records(60),
        "runtime": {
            "python": sys.version.split()[0], "platform": platform.platform(),
            "websocket_clients": ws_manager.active_count, "sensor_simulation": sensor_simulator.enabled,
            "sensor_loop_running": sensor_simulator.running, "external_weather": ENABLE_EXTERNAL_DATA,
            "osrm_enabled": ENABLE_OSRM, "api_key_guard": bool(COMMAND_API_KEY),
        },
        "counts": {
            "incidents_open": db.query(Incident).filter(Incident.status != "RESOLVED").count(),
            "complaints_pending": db.query(Complaint).filter(Complaint.status.in_(["SUBMITTED", "UNDER_REVIEW"])).count(),
            "active_assignments": db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.status != "RELEASED").count(),
            "active_equipment_allocations": db.query(IncidentResourceAllocation).filter(IncidentResourceAllocation.status != "RELEASED").count(),
        },
    }


@router.post("/repair")
def repair_integrity(db: Session = Depends(get_db), officer: Operator = Depends(require_officer)) -> Dict[str, Any]:
    """Fix the auto-fixable integrity issues (stuck units, assignments on resolved incidents, negative stock)."""
    fixed: List[str] = []
    for a in (db.query(IncidentTeamAssignment).join(Incident).filter(IncidentTeamAssignment.status != "RELEASED",
                                                                     Incident.status == "RESOLVED").all()):
        a.status = "RELEASED"
        fixed.append(f"Released unit #{a.team_id} from resolved incident #{a.incident_id}")
    db.flush()
    active = {a.team_id for a in db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.status != "RELEASED").all()}
    for t in db.query(RescueTeam).all():
        if t.status in {"ASSIGNED", "EN_ROUTE", "ON_SCENE"} and t.id not in active:
            t.status = "AVAILABLE"
            fixed.append(f"{t.name} → AVAILABLE")
        elif t.status == "AVAILABLE" and t.id in active:
            t.status = "ASSIGNED"
            fixed.append(f"{t.name} → ASSIGNED (has open assignment)")
    for r in db.query(Resource).filter(Resource.quantity < 0).all():
        r.quantity, r.status = 0, "DEPLETED"
        fixed.append(f"{r.name} stock reset to 0")
    db.commit()
    return {"repaired_by": officer.badge_number, "fixed": fixed, "count": len(fixed)}


@router.post("/clear-logs")
def clear_logs(_o: Operator = Depends(require_officer)) -> Dict[str, str]:
    clear_records()
    AGENT_FAILURES.clear()
    return {"status": "cleared"}
