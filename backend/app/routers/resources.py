"""Troops (response units), equipment stockpile and operators — officer only."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import AgentEvent, IncidentTeamAssignment, Operator, RescueTeam, Resource
from app.schemas import OperatorSchema, RescueTeamSchema, RescueTeamUpdate, ResourceSchema, ResourceUpdate
from app.services.auth_service import require_officer
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="", tags=["Troops, Equipment & Operators"])

AGENCY_LABELS = {
    "TNFRS": "Tamil Nadu Fire & Rescue Services", "EMRI_108": "108 Ambulance (EMRI)",
    "GCP": "Greater Chennai Police", "GCC_SWD": "GCC Storm-Water Drain crews", "GCC_TREE": "GCC Tree-clearance crews",
    "TANGEDCO": "TANGEDCO electrical crews", "SDRF": "State Disaster Response Force", "NDRF": "National Disaster Response Force",
}


@router.get("/teams", response_model=List[RescueTeamSchema])
def get_teams(category: Optional[str] = Query(default=None), db: Session = Depends(get_db),
              _o: Operator = Depends(require_officer)):
    q = db.query(RescueTeam)
    if category:
        q = q.filter(RescueTeam.unit_category == category.upper())
    return q.order_by(RescueTeam.unit_category, RescueTeam.name).all()


@router.get("/teams/overview")
def teams_overview(db: Session = Depends(get_db), _o: Operator = Depends(require_officer)) -> Dict[str, Any]:
    """Every unit with its live assignment (which incident, role, ETA) plus per-agency totals."""
    active = (db.query(IncidentTeamAssignment).options(joinedload(IncidentTeamAssignment.incident))
              .filter(IncidentTeamAssignment.status != "RELEASED").all())
    by_team = {a.team_id: a for a in active}
    units, agencies = [], {}
    for t in db.query(RescueTeam).order_by(RescueTeam.unit_category, RescueTeam.name).all():
        a = by_team.get(t.id)
        units.append({
            **RescueTeamSchema.model_validate(t).model_dump(mode="json"),
            "agency": AGENCY_LABELS.get(t.unit_category or "", t.unit_category),
            "assignment": None if not a else {
                "incident_id": a.incident_id, "incident_title": a.incident.title if a.incident else None,
                "role": a.role, "status": a.status, "eta_minutes": a.eta_minutes, "assigned_by": a.assigned_by,
            },
        })
        ag = agencies.setdefault(t.unit_category, {"agency": AGENCY_LABELS.get(t.unit_category or "", t.unit_category),
                                                   "units": 0, "available": 0, "deployed": 0, "off_duty": 0,
                                                   "personnel_total": 0, "personnel_available": 0})
        ag["units"] += 1
        ag["personnel_total"] += int(t.personnel or 0)
        if t.status == "AVAILABLE":
            ag["available"] += 1
            ag["personnel_available"] += int(t.personnel or 0)
        elif t.status == "OFF_DUTY":
            ag["off_duty"] += 1
        else:
            ag["deployed"] += 1
    return {"units": units, "agencies": agencies}


@router.patch("/teams/{team_id}", response_model=RescueTeamSchema)
def update_team(team_id: int, payload: RescueTeamUpdate, db: Session = Depends(get_db),
                officer: Operator = Depends(require_officer)):
    team = db.query(RescueTeam).filter(RescueTeam.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Rescue team not found")
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("status") in {"AVAILABLE", "OFF_DUTY"}:
        # Setting a unit free / out of service also closes any open assignment, so the roster stays consistent.
        for a in db.query(IncidentTeamAssignment).filter(IncidentTeamAssignment.team_id == team.id,
                                                         IncidentTeamAssignment.status != "RELEASED").all():
            a.status = "RELEASED"
            db.add(AgentEvent(incident_id=a.incident_id, agent_name="Officer Override", title="Unit Released",
                              message=f"{officer.badge_number} set {team.name} to {changes['status']}.", severity="WARNING"))
    for field, value in changes.items():
        setattr(team, field, value)
    db.commit()
    db.refresh(team)
    ws_manager.broadcast_from_sync("resource_update", {"entity": "team", "team": RescueTeamSchema.model_validate(team).model_dump(mode="json")},
                                   is_simulated=False)
    return team


@router.get("/resources", response_model=List[ResourceSchema])
def get_resources(db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    return db.query(Resource).order_by(Resource.category, Resource.name).all()


@router.patch("/resources/{resource_id}", response_model=ResourceSchema)
def update_resource(resource_id: int, payload: ResourceUpdate, db: Session = Depends(get_db),
                    _o: Operator = Depends(require_officer)):
    resource = db.query(Resource).filter(Resource.id == resource_id).first()
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(resource, field, value)
    db.commit()
    db.refresh(resource)
    ws_manager.broadcast_from_sync("resource_update", {"entity": "resource", "resource": ResourceSchema.model_validate(resource).model_dump(mode="json")},
                                   is_simulated=False)
    return resource


@router.get("/operators", response_model=List[OperatorSchema])
def get_operators(db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    return db.query(Operator).all()
