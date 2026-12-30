"""Officer-only API routes for Disaster Simulation Lab & Alert Sandbox."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Operator
from app.services.auth_service import require_officer
from app.services.disaster_simulation_engine import disaster_simulation_manager

router = APIRouter(prefix="/api/v1/simulation", tags=["Disaster Simulation Lab"])


class SimulationStartRequest(BaseModel):
    scenario_key: str = Field(default="urban_flood")
    speed: float = Field(default=1.0, ge=0.5, le=10.0)
    radius_m: float = Field(default=2000.0, ge=500.0, le=5000.0)
    location_key: Optional[str] = None
    location_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class SimulationDispatchRequest(BaseModel):
    team_id: Optional[int] = None


class SimulationStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(EN_ROUTE|ARRIVED|RESOLVED)$")


@router.get("/state")
def get_simulation_state(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.get_state(db)


@router.post("/start")
def start_simulation(
    payload: SimulationStartRequest = SimulationStartRequest(),
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.start(
            db,
            scenario_key=payload.scenario_key,
            speed=payload.speed,
            radius_m=payload.radius_m,
            location_key=payload.location_key,
            location_name=payload.location_name,
            latitude=payload.latitude,
            longitude=payload.longitude,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/pause")
def pause_simulation(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.pause(db)


@router.post("/resume")
def resume_simulation(
    speed: Optional[float] = Query(default=None, ge=0.5, le=10.0),
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.resume(db, speed=speed)


@router.post("/stop")
def stop_simulation(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.stop(db)


@router.post("/replay")
def replay_simulation(
    speed: Optional[float] = Query(default=None, ge=0.5, le=10.0),
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.replay(db, speed=speed)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/speed")
def set_simulation_speed(
    speed: float = Query(..., ge=0.5, le=10.0),
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.set_speed(db, speed=speed)


@router.post("/step")
def step_simulation(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.step_forward(db)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/vehicle/step")
def step_simulated_vehicle(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.advance_vehicle_step(db)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/reset")
def reset_simulation(
    _officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    return disaster_simulation_manager.reset(db)


@router.post("/incidents/{incident_id}/acknowledge")
def acknowledge_simulated_incident(
    incident_id: int,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.acknowledge_incident(db, incident_id, officer)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/verify")
def verify_simulated_incident_route(
    incident_id: int,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.verify_incident(db, incident_id, officer)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/assign")
def assign_simulated_incident_route(
    incident_id: int,
    payload: SimulationDispatchRequest = SimulationDispatchRequest(),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.assign_team_simulated(db, incident_id, payload.team_id, officer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/public-track")
def public_demo_tracking_preview(db: Session = Depends(get_db)):
    """Read-only public Citizen Tracking preview for active DEMO simulation ONLY (isolated from real complaints)."""
    snap = disaster_simulation_manager.get_snapshot_lightweight(db)
    veh = snap.get("simulated_vehicle")
    sc = snap.get("scenario") or {}
    is_resolved = snap.get("status") == "RESOLVED" or snap.get("resolved") is True
    if not snap.get("simulation_id") or not veh:
        return {
            "active": False,
            "is_simulated": True,
            "simulation_id": snap.get("simulation_id"),
            "status": snap.get("status"),
            "response": None,
        }
    return {
        "active": True,
        "is_simulated": True,
        "label": "SIMULATED DEMO TRACKING — NOT REAL EMERGENCY",
        "complaint_ref": f"DEMO-{snap.get('simulation_id')}",
        "status": "RESOLVED" if is_resolved else (veh.get("tracking_status") or "DISPATCHED"),
        "disaster_category": sc.get("disaster_type") or "Simulated Disaster",
        "location_label": sc.get("location") or "Chennai",
        "simulation_id": snap.get("simulation_id"),
        "scenario_title": sc.get("title"),
        "location": sc.get("location"),
        "destination_latitude": veh.get("destination_latitude"),
        "destination_longitude": veh.get("destination_longitude"),
        "response": {
            "response_status": "RESOLVED" if is_resolved else veh.get("tracking_status"),
            "assigned_unit_label": f"{veh.get('unit_name')} (SIMULATED DEMO)",
            "current_latitude": veh.get("current_latitude"),
            "current_longitude": veh.get("current_longitude"),
            "destination_latitude": veh.get("destination_latitude"),
            "destination_longitude": veh.get("destination_longitude"),
            "gps_source": "SIMULATED_DEMO",
            "is_simulated": True,
            "gps_available": not is_resolved,
            "travel_distance_method": "CHENNAI_OSM_ROAD_GRAPH_ASTAR",
            "eta_minutes": 0 if is_resolved else veh.get("eta_minutes"),
            "road_eta_minutes": 0 if is_resolved else veh.get("eta_minutes"),
            "distance_remaining_km": 0.0 if is_resolved else veh.get("remaining_distance_km"),
            "road_travel_distance_km": 0.0 if is_resolved else veh.get("remaining_distance_km"),
            "routing_source": "CHENNAI_OSM_ROAD_GRAPH_ASTAR",
            "route_road_name": veh.get("road_name"),
            "route_coordinates": [] if is_resolved else veh.get("route_coordinates"),
            "heading_deg": veh.get("heading_deg"),
            "progress": veh.get("progress"),
            "last_gps_at": veh.get("last_updated_sim_clock"),
            "last_location_update": veh.get("last_updated_sim_clock"),
        },
    }


@router.post("/incidents/{incident_id}/dispatch")
def dispatch_simulated_incident(
    incident_id: int,
    payload: SimulationDispatchRequest = SimulationDispatchRequest(),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.dispatch_team_simulated(db, incident_id, payload.team_id, officer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/status")
def update_simulated_incident_status(
    incident_id: int,
    payload: SimulationStatusUpdateRequest,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    try:
        return disaster_simulation_manager.update_simulated_incident_status(db, incident_id, payload.status, officer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
