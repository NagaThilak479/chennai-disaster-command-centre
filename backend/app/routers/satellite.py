"""Officer-only Satellite & Disaster Intelligence API router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Operator
from app.routers.complaints import _find_complaint, _serialize_officer
from app.services.auth_service import require_officer
from app.services.satellite_alerts import (
    list_satellite_alerts,
    scan_and_ingest_satellite_alerts,
    verify_satellite_alert,
)
from app.services.satellite_intel import (
    build_operational_timeline,
    get_satellite_overview,
    validate_coordinates,
)

router = APIRouter(prefix="/api/v1", tags=["Satellite & Disaster Intelligence"])


class SatelliteAlertVerifyRequest(BaseModel):
    action: str = Field(..., pattern="^(VERIFY|ACKNOWLEDGE|DISMISS)$")
    escalate_to_incident: bool = False
    note: Optional[str] = Field(default=None, max_length=1000)


@router.get("/satellite/alerts")
def get_satellite_alerts(
    status: Optional[str] = Query(default=None),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint returning real automated satellite detections separately from citizen & demo alerts."""
    _ = officer
    return list_satellite_alerts(db=db, status_filter=status)


@router.post("/satellite/alerts/scan")
def trigger_satellite_alert_scan(
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Scan NASA FIRMS, Copernicus Sentinel-1 / EMS, GDACS & EONET for real Chennai hazard alerts."""
    _ = officer
    return scan_and_ingest_satellite_alerts(db=db)


@router.post("/satellite/alerts/{alert_ref}/verify")
def verify_satellite_alert_route(
    alert_ref: str,
    payload: SatelliteAlertVerifyRequest,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer verification / acknowledgement / dismissal for an automated satellite detection."""
    try:
        return verify_satellite_alert(
            db=db,
            alert_ref=alert_ref,
            action=payload.action,
            officer=officer,
            escalate_to_incident=payload.escalate_to_incident,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/satellite/overview")
def satellite_overview(
    lat: float = Query(..., description="Incident latitude (WGS84)"),
    lng: float = Query(..., description="Incident longitude (WGS84)"),
    imagery_date: Optional[str] = Query(default=None, description="Optional YYYY-MM-DD for historical GIBS comparison"),
    disaster_category: Optional[str] = Query(default=None),
    severity_reported: Optional[str] = Query(default=None),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint retrieving NASA GIBS, RainViewer, FIRMS/EONET, Copernicus EMS, weather, and GIS context."""
    _ = officer
    try:
        vlat, vlng = validate_coordinates(lat, lng)
        return get_satellite_overview(
            db=db,
            lat=vlat,
            lng=vlng,
            imagery_date=imagery_date,
            disaster_category=disaster_category,
            severity_reported=severity_reported,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/complaints/{complaint_id}/satellite-intelligence")
def complaint_satellite_intelligence(
    complaint_id: str,
    imagery_date: Optional[str] = Query(default=None, description="Optional YYYY-MM-DD for historical imagery comparison"),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint fusing citizen complaint location, live response timeline, and satellite intelligence."""
    _ = officer
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    serialized = _serialize_officer(complaint).model_dump(mode="json")
    timeline = build_operational_timeline(complaint)

    has_coords = complaint.latitude is not None and complaint.longitude is not None
    if not has_coords:
        return {
            "complaint": serialized,
            "coordinates_available": False,
            "coordinate_status_message": "Emergency coordinates unavailable on this report.",
            "operational_timeline": timeline,
            "satellite_intelligence": None,
        }

    try:
        vlat, vlng = validate_coordinates(complaint.latitude, complaint.longitude)
    except ValueError as exc:
        return {
            "complaint": serialized,
            "coordinates_available": False,
            "coordinate_status_message": f"Invalid stored coordinates: {exc}",
            "operational_timeline": timeline,
            "satellite_intelligence": None,
        }

    try:
        intel = get_satellite_overview(
            db=db,
            lat=vlat,
            lng=vlng,
            imagery_date=imagery_date,
            disaster_category=complaint.disaster_category,
            severity_reported=complaint.urgency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "complaint": serialized,
        "coordinates_available": True,
        "coordinate_status_message": "Report coordinates verified.",
        "operational_timeline": timeline,
        "satellite_intelligence": intel,
    }
