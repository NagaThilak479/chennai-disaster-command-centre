"""Demo scenarios set in real Chennai locations (records are tagged record_origin='demo')."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.agents.coordination_agent import run_pipeline
from app.agents.planning_agent import release_incident_resources
from app.database import get_db
from app.models import AgentEvent, Incident, IncidentResourceAllocation, IncidentTeamAssignment, Operator
from app.schemas import IncidentSchema
from app.services.auth_service import require_officer

router = APIRouter(prefix="/demo", tags=["Demo Scenarios (Chennai)"])

SCENARIOS = {
    "saidapet_school_flood": dict(
        title="Flooding at school — Saidapet (Adyar bank)",
        disaster_type="Flood", location="Govt. school area, Saidapet",
        latitude=13.0228, longitude=80.2245, people_affected=180,
        description="Adyar water entering ground-floor classrooms after heavy rain; water rising, students moved "
                    "to first floor, some children stuck in primary wing.",
    ),
    "teynampet_college_lab_fire": dict(
        title="Lab fire — college, Teynampet",
        disaster_type="Fire", location="Science block, Stella Maris College area, Teynampet",
        latitude=13.0461, longitude=80.2532, people_affected=60,
        description="Smoke and fire in chemistry lab, chemical smell, students evacuating, one student injured.",
    ),
    "velachery_tree_fall": dict(
        title="Tree fall blocking school gate — Velachery",
        disaster_type="Tree fall", location="Velachery Main Road, near school gate",
        latitude=12.9791, longitude=80.2209, people_affected=12,
        description="Large tree uprooted in cyclone winds, blocking school gate; live wire on road.",
    ),
}


def _load(db: Session, incident_id: int) -> Incident:
    return (db.query(Incident).options(
        selectinload(Incident.events), selectinload(Incident.routes),
        selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
        selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
        selectinload(Incident.risk_history)).filter(Incident.id == incident_id).first())


@router.get("/scenarios")
def list_scenarios():
    return [{"key": k, "title": v["title"], "location": v["location"]} for k, v in SCENARIOS.items()]


@router.post("/run", response_model=IncidentSchema)
def run_demo_scenario(
    scenario: str = Query(default="saidapet_school_flood"),
    reset_previous: bool = Query(default=True),
    db: Session = Depends(get_db),
    _o: Operator = Depends(require_officer),
):
    """Create a demo Chennai incident and run all six agents on it."""
    spec = SCENARIOS.get(scenario)
    if not spec:
        raise HTTPException(status_code=422, detail=f"Unknown scenario. Choose one of {list(SCENARIOS)}.")
    if reset_previous:
        prev: List[Incident] = (db.query(Incident).options(
            selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
            selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource))
            .filter(Incident.record_origin == "demo", Incident.title == spec["title"]).all())
        for p in prev:
            release_incident_resources(db, p)
            db.delete(p)
        db.commit()

    inc = Incident(status="REPORTED", record_origin="demo", **spec)
    db.add(inc)
    db.flush()
    db.add(AgentEvent(incident_id=inc.id, agent_name="Command Orchestrator", title="Demo scenario created",
                      message=f"{spec['title']} ({scenario}).", severity="INFO"))
    db.commit()
    run_pipeline(db, _load(db, inc.id), auto_deploy=True, trigger="DEMO")
    return _load(db, inc.id)
