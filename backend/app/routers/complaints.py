from __future__ import annotations

import base64
import datetime
import json
import math
import re
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session, selectinload

from app.agents.base import IncidentInput
from app.agents.coordination_agent import coordinate_incident_response, triage_preview
from app.agents.navigation_agent import calculate_route
from app.agents.planning_agent import release_incident_resources
from app.chennai.reference import haversine_km
from app.config import UPLOAD_DIR, logger
from app.database import get_db
from app.models import (
    AgentEvent,
    Complaint,
    ComplaintResponseTrack,
    ComplaintStatusHistory,
    Incident,
    IncidentTeamAssignment,
    Operator,
    School,
)
from app.schemas import (
    ComplaintOfficerResponse,
    ComplaintPublicResponse,
    ComplaintStatusHistoryPublicSchema,
    ComplaintStatusUpdateRequest,
    ComplaintTrackingPublicResponse,
    ComplaintVerifyRequest,
    PublicResponseSummary,
    PublicSchoolSummarySchema,
    PublicUnitSummary,
    ResponseDispatchRequest,
    ResponseLocationUpdateRequest,
    ResponseStatusActionRequest,
    ResponseTrackOfficerSchema,
    ResponseTrackPublicSchema,
)
from app.services.auth_service import require_officer
from app.services.geocoding import reverse_geocode_location, search_chennai_locations
from app.services.realtime_processor import broadcast_incident_update
from app.services.realtime_processor import broadcast_incident_update
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Citizen Complaints & Officer Verification"])

_ALLOWED_IMAGE_SIGNATURES = {
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".webp": (b"RIFF",),
}
_MAX_PHOTO_BYTES = 4 * 1024 * 1024  # 4 MB per photo
_MAX_PHOTOS = 4


class PhotoUploadItem(BaseModel):
    filename: str = Field(..., min_length=1, max_length=120)
    content_type: str = Field(default="image/jpeg", max_length=64)
    data_base64: str = Field(..., min_length=10, max_length=6_000_000)


class ComplaintCreateRequest(BaseModel):
    school_id: Optional[int] = None
    disaster_category: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=3, max_length=2500)
    urgency: str = Field(default="MODERATE", pattern="^(LOW|MODERATE|HIGH|CRITICAL)$")
    location_label: Optional[str] = Field(default=None, max_length=200)
    formatted_address: Optional[str] = Field(default=None, max_length=400)
    place_name: Optional[str] = Field(default=None, max_length=200)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    location_source: str = Field(
        default="MAP_PIN",
        pattern="^(SEARCH|GPS|MAP_PIN|BROWSER_GPS|MANUAL_MAP_PIN)$",
    )
    location_accuracy_m: Optional[float] = Field(default=None, ge=0.0, le=50000.0)
    reporter_name: Optional[str] = Field(default=None, max_length=120)
    reporter_contact: Optional[str] = Field(default=None, max_length=120)
    reporter_role: str = Field(default="CITIZEN", max_length=40)
    photos: List[PhotoUploadItem] = Field(default_factory=list, max_length=_MAX_PHOTOS)

    @field_validator("disaster_category", "description")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned

    @field_validator("location_label", "formatted_address", "place_name")
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("latitude", "longitude")
    @classmethod
    def _finite_coord(cls, v: float) -> float:
        if not math.isfinite(float(v)):
            raise ValueError("Coordinates must be finite numbers.")
        return float(v)

    @model_validator(mode="after")
    def _ensure_location_label(self) -> "ComplaintCreateRequest":
        if not self.location_label:
            fallback = self.place_name or self.formatted_address
            if not fallback:
                raise ValueError("Location description, place name, or address is required.")
            self.location_label = fallback[:200]
        return self


def _save_validated_photos(items: List[PhotoUploadItem]) -> List[str]:
    if not items:
        return []
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored: List[str] = []
    for item in items[:_MAX_PHOTOS]:
        ext = Path(item.filename).suffix.lower()
        if ext not in _ALLOWED_IMAGE_SIGNATURES:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported photo extension '{ext}'. Allowed: .jpg, .jpeg, .png, .webp",
            )
        raw_b64 = item.data_base64.strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            binary = base64.b64decode(raw_b64, validate=True)
        except Exception:
            raise HTTPException(status_code=422, detail=f"Invalid base64 image data for '{item.filename}'.")

        if len(binary) == 0 or len(binary) > _MAX_PHOTO_BYTES:
            raise HTTPException(status_code=422, detail=f"Photo '{item.filename}' exceeds 4 MB size limit.")

        valid_sigs = _ALLOWED_IMAGE_SIGNATURES[ext]
        if not any(binary.startswith(sig) for sig in valid_sigs):
            raise HTTPException(
                status_code=422,
                detail=f"File content for '{item.filename}' does not match '{ext}' image signature.",
            )

        safe_name = f"cmp_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(6)}{ext}"
        target = (UPLOAD_DIR / safe_name).resolve()
        if target.parent != UPLOAD_DIR:
            raise HTTPException(status_code=422, detail="Invalid upload path.")
        target.write_bytes(binary)
        stored.append(safe_name)
    return stored


def _photo_urls_from_json(raw_json: Optional[str]) -> List[str]:
    if not raw_json:
        return []
    try:
        names = json.loads(raw_json)
        if not isinstance(names, list):
            return []
        return [f"/api/v1/complaints/photos/{name}" for name in names if isinstance(name, str)]
    except Exception:
        return []


_AGENCY_LABEL = {
    "TNFRS": "Tamil Nadu Fire & Rescue", "EMRI_108": "108 Ambulance", "GCP": "Greater Chennai Police",
    "GCC_SWD": "GCC Storm-Water Drain team", "GCC_TREE": "GCC Tree-clearance team", "TANGEDCO": "TANGEDCO (electricity)",
    "SDRF": "State Disaster Response Force", "NDRF": "National Disaster Response Force",
}

_CITIZEN_ADVICE = {
    "FLOOD": "Move to upper floors; switch off mains power; do not walk or drive through moving water.",
    "WATERLOGGING": "Avoid subways and underpasses; keep children away from open drains.",
    "CYCLONE": "Stay indoors away from windows and trees; keep phones charged.",
    "TREE_FALL": "Keep away from the fallen tree and any wires; do not try to cut it yourself.",
    "FIRE": "Leave the building by stairs, not lifts; stay low under smoke; assemble outside.",
    "BUILDING_COLLAPSE": "Keep clear of the structure; tell rescuers where people were last seen.",
    "CHEMICAL": "Move upwind and away; cover nose and mouth; do not touch spilled material.",
    "ELECTRICAL": "Stay at least 10 m from the wire or transformer; do not touch anything in contact with it.",
    "STAMPEDE": "Move sideways out of the crowd; help children and elderly to open space.",
    "MEDICAL": "Keep the patient still and breathing freely; do not give food or water.",
}


def _public_response_summary(db: Session, incident_id: Optional[int]) -> Optional[PublicResponseSummary]:
    if not incident_id:
        return None
    inc = (
        db.query(Incident)
        .options(selectinload(Incident.team_assignments).selectinload(IncidentTeamAssignment.team))
        .filter(Incident.id == incident_id)
        .first()
    )
    if not inc:
        return None
    units = [
        PublicUnitSummary(unit=a.team.name, agency=_AGENCY_LABEL.get(a.team.unit_category or "", a.team.team_type or "Responder"),
                          status=a.status, eta_minutes=a.eta_minutes)
        for a in inc.team_assignments if a.team and a.status != "RELEASED"
    ]
    return PublicResponseSummary(
        severity=inc.severity, incident_status=inc.status, units=units, total_personnel=inc.total_personnel,
        eta_minutes=inc.eta_minutes, estimated_arrival_at=inc.estimated_arrival_at,
        clearance_minutes=inc.clearance_minutes, estimated_clear_at=inc.estimated_clear_at,
        advice=_CITIZEN_ADVICE.get(inc.hazard_code or ""),
    )


def _serialize_public(complaint: Complaint, db: Session, include_tracking_code: bool = False) -> ComplaintPublicResponse:
    linked_status = None
    if complaint.linked_incident_id:
        inc = db.query(Incident.status).filter(Incident.id == complaint.linked_incident_id).first()
        if inc:
            linked_status = inc[0]

    return ComplaintPublicResponse(
        complaint_ref=complaint.complaint_ref,
        tracking_code=complaint.tracking_code if include_tracking_code else None,
        disaster_category=complaint.disaster_category,
        urgency=complaint.urgency,
        location_label=complaint.location_label,
        formatted_address=complaint.formatted_address,
        place_name=complaint.place_name,
        latitude=complaint.latitude,
        longitude=complaint.longitude,
        location_source=complaint.location_source,
        location_accuracy_m=complaint.location_accuracy_m,
        status=complaint.status,
        public_note=complaint.public_note,
        photo_urls=_photo_urls_from_json(complaint.photo_paths_json),
        linked_incident_id=complaint.linked_incident_id,
        linked_incident_status=linked_status,
        ai_severity=complaint.ai_severity,
        zone=complaint.zone,
        response_summary=_public_response_summary(db, complaint.linked_incident_id),
        submitted_at=complaint.submitted_at,
        updated_at=complaint.updated_at,
        status_history=[
            ComplaintStatusHistoryPublicSchema(
                status=h.status,
                public_message=h.public_message,
                changed_by_role=h.changed_by_role,
                changed_at=h.changed_at,
            )
            for h in (complaint.status_history or [])
        ],
    )


def _parse_route_coords(raw_json: Optional[str]) -> List[List[float]]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, list):
            return []
        return [
            [float(p[0]), float(p[1])]
            for p in parsed
            if isinstance(p, list) and len(p) >= 2
        ]
    except Exception:
        return []


def _serialize_track_public(track: Optional[ComplaintResponseTrack]) -> Optional[ResponseTrackPublicSchema]:
    if not track:
        return None
    return ResponseTrackPublicSchema(
        response_status=track.response_status,
        assigned_unit_label=track.assigned_unit_label,
        current_latitude=track.current_latitude,
        current_longitude=track.current_longitude,
        destination_latitude=track.destination_latitude,
        destination_longitude=track.destination_longitude,
        accuracy_m=track.accuracy_m,
        gps_source=track.gps_source,
        is_simulated=bool(track.is_simulated),
        gps_available=bool(track.gps_available),
        eta_minutes=track.eta_minutes,
        distance_remaining_km=track.distance_remaining_km,
        road_travel_distance_km=track.road_travel_distance_km,
        road_eta_minutes=track.road_eta_minutes,
        estimated_arrival_at=track.estimated_arrival_at,
        travel_distance_method=track.travel_distance_method,
        routing_source=track.routing_source,
        route_road_name=track.route_road_name,
        route_coordinates=_parse_route_coords(track.route_geometry_json),
        last_gps_at=track.last_gps_at,
        last_location_update=track.last_location_update or track.last_gps_at,
        updated_at=track.updated_at,
    )


def _serialize_track_officer(track: Optional[ComplaintResponseTrack]) -> Optional[ResponseTrackOfficerSchema]:
    if not track:
        return None
    return ResponseTrackOfficerSchema(
        response_status=track.response_status,
        assigned_unit_label=track.assigned_unit_label,
        current_latitude=track.current_latitude,
        current_longitude=track.current_longitude,
        destination_latitude=track.destination_latitude,
        destination_longitude=track.destination_longitude,
        accuracy_m=track.accuracy_m,
        gps_source=track.gps_source,
        is_simulated=bool(track.is_simulated),
        gps_available=bool(track.gps_available),
        eta_minutes=track.eta_minutes,
        distance_remaining_km=track.distance_remaining_km,
        road_travel_distance_km=track.road_travel_distance_km,
        road_eta_minutes=track.road_eta_minutes,
        estimated_arrival_at=track.estimated_arrival_at,
        travel_distance_method=track.travel_distance_method,
        routing_source=track.routing_source,
        route_road_name=track.route_road_name,
        route_coordinates=_parse_route_coords(track.route_geometry_json),
        last_gps_at=track.last_gps_at,
        last_location_update=track.last_location_update or track.last_gps_at,
        updated_at=track.updated_at,
        assigned_officer_badge=track.assigned_officer_badge,
        assigned_officer_name=track.assigned_officer_name,
        origin_latitude=track.origin_latitude,
        origin_longitude=track.origin_longitude,
    )


def _serialize_officer(complaint: Complaint) -> ComplaintOfficerResponse:
    return ComplaintOfficerResponse(
        id=complaint.id,
        complaint_ref=complaint.complaint_ref,
        tracking_code=complaint.tracking_code,
        school_id=complaint.school_id,
        disaster_category=complaint.disaster_category,
        description=complaint.description,
        urgency=complaint.urgency,
        location_label=complaint.location_label,
        formatted_address=complaint.formatted_address,
        place_name=complaint.place_name,
        latitude=complaint.latitude,
        longitude=complaint.longitude,
        location_source=complaint.location_source,
        location_accuracy_m=complaint.location_accuracy_m,
        reporter_name=complaint.reporter_name,
        reporter_contact=complaint.reporter_contact,
        reporter_role=complaint.reporter_role,
        photo_urls=_photo_urls_from_json(complaint.photo_paths_json),
        status=complaint.status,
        public_note=complaint.public_note,
        internal_notes=complaint.internal_notes,
        reviewed_by_badge=complaint.reviewed_by_badge,
        linked_incident_id=complaint.linked_incident_id,
        ai_risk_score=complaint.ai_risk_score,
        ai_severity=complaint.ai_severity,
        ai_summary=complaint.ai_summary,
        zone=complaint.zone,
        submitted_at=complaint.submitted_at,
        updated_at=complaint.updated_at,
        status_history=list(complaint.status_history or []),
        response_track=_serialize_track_officer(complaint.response_track),
    )


def _generate_complaint_ref(db: Session) -> str:
    year = datetime.datetime.now(datetime.timezone.utc).year
    for _ in range(10):
        candidate = f"CMP-{year}-{secrets.token_hex(3).upper()}"
        if not db.query(Complaint.id).filter(Complaint.complaint_ref == candidate).first():
            return candidate
    return f"CMP-{year}-{secrets.token_hex(4).upper()}"


def _find_complaint(db: Session, complaint_id_or_ref: str) -> Optional[Complaint]:
    query = db.query(Complaint).options(
        selectinload(Complaint.status_history),
        selectinload(Complaint.response_track),
    )
    cleaned = complaint_id_or_ref.strip()
    if cleaned.isdigit():
        return query.filter(Complaint.id == int(cleaned)).first()
    return query.filter(Complaint.complaint_ref == cleaned.upper()).first()


@router.get("/public/emergency-info", response_model=List[PublicSchoolSummarySchema])
def get_public_emergency_info(db: Session = Depends(get_db)):
    """Public-safe school campus summary & emergency contacts (no student records or internal operational data)."""
    schools = db.query(School).order_by(School.id.asc()).all()
    return [
        PublicSchoolSummarySchema(
            id=s.id,
            name=s.name,
            code=s.code,
            address=s.address,
            latitude=s.latitude,
            longitude=s.longitude,
            emergency_contact=s.emergency_contact,
        )
        for s in schools
    ]


@router.get("/public/locations/search")
def public_location_search(
    q: str = Query(..., min_length=2, max_length=200, description="Search query for Chennai place, school, street, or landmark"),
    limit: int = Query(default=8, ge=1, le=15),
    db: Session = Depends(get_db),
):
    """Public real-world location autocomplete prioritized for Chennai, Tamil Nadu (Nominatim + Chennai OSM DB)."""
    return search_chennai_locations(db, q, limit=limit)


@router.get("/public/locations/reverse")
def public_reverse_geocode(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    db: Session = Depends(get_db),
):
    """Public reverse geocoder converting GPS or pinned coordinates into a readable address."""
    try:
        return reverse_geocode_location(db, lat, lng)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/complaints", response_model=ComplaintPublicResponse)
def submit_complaint(payload: ComplaintCreateRequest, db: Session = Depends(get_db)):
    """Public endpoint for students, teachers, and citizens to submit an emergency report."""
    stored_photos = _save_validated_photos(payload.photos)
    ref = _generate_complaint_ref(db)
    tracking_code = secrets.token_hex(3).upper()

    complaint = Complaint(
        complaint_ref=ref,
        tracking_code=tracking_code,
        school_id=payload.school_id,
        disaster_category=payload.disaster_category,
        description=payload.description,
        urgency=payload.urgency,
        location_label=payload.location_label,
        formatted_address=payload.formatted_address,
        place_name=payload.place_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_source=payload.location_source,
        location_accuracy_m=payload.location_accuracy_m,
        reporter_name=payload.reporter_name.strip() if payload.reporter_name else None,
        reporter_contact=payload.reporter_contact.strip() if payload.reporter_contact else None,
        reporter_role=payload.reporter_role.strip() if payload.reporter_role else "CITIZEN",
        photo_paths_json=json.dumps(stored_photos),
        status="SUBMITTED",
        public_note="Report received by the Chennai Disaster Command Centre and queued for officer review.",
    )
    db.add(complaint)
    db.flush()

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            status="SUBMITTED",
            public_message="Emergency report received and logged for immediate triage.",
            changed_by_role="CITIZEN_PORTAL",
        )
    )
    db.commit()

    # Automatic triage (Intel + Risk agents) so officers see the most urgent reports first.
    try:
        people_hint = {"LOW": 1, "MODERATE": 5, "HIGH": 15, "CRITICAL": 40}.get(payload.urgency, 5)
        tri = triage_preview(db, IncidentInput(
            hazard_text=payload.disaster_category, latitude=payload.latitude, longitude=payload.longitude,
            location=payload.location_label, description=payload.description, people_affected=people_hint,
            complaint_id=complaint.id, school_id=payload.school_id,
        ))
        complaint.ai_risk_score = tri["risk_score"]
        complaint.ai_severity = tri["severity"]
        complaint.ai_summary = (tri["summary"] or "")[:1000]
        complaint.zone = tri["zone"]
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Complaint auto-triage failed for %s: %s", ref, exc)
    complaint = _find_complaint(db, complaint.complaint_ref)

    ws_manager.broadcast_from_sync(
        "new_complaint",
        {
            "complaint_ref": complaint.complaint_ref,
            "disaster_category": complaint.disaster_category,
            "urgency": complaint.urgency,
            "location_label": complaint.location_label,
            "status": complaint.status,
            "ai_severity": complaint.ai_severity,
            "ai_risk_score": complaint.ai_risk_score,
            "submitted_at": complaint.submitted_at.isoformat(),
        },
        is_simulated=False,
    )
    return _serialize_public(complaint, db, include_tracking_code=True)


@router.get("/complaints/photos/{filename}")
def get_complaint_photo(filename: str):
    if not re.match(r"^cmp_[0-9]{14}_[a-f0-9]{12}\.(jpg|jpeg|png|webp)$", filename):
        raise HTTPException(status_code=400, detail="Invalid photo filename.")
    target = (UPLOAD_DIR / filename).resolve()
    if target.parent != UPLOAD_DIR or not target.exists():
        raise HTTPException(status_code=404, detail="Photo not found.")
    return FileResponse(path=str(target))


@router.get("/complaints/{complaint_id}", response_model=ComplaintPublicResponse)
def track_complaint_public(
    complaint_id: str,
    code: Optional[str] = Query(default=None, description="Optional verification tracking code"),
    db: Session = Depends(get_db),
):
    """
    Public complaint tracker. Accepts unique complaint reference ID (e.g. CMP-2026-XXXXXX).
    Sequential numeric ID lookups require matching tracking code to prevent enumeration.
    Never exposes reporter PII, student data, or internal officer notes.
    """
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint reference not found.")

    if complaint_id.strip().isdigit() and (not code or code.strip().upper() != complaint.tracking_code):
        raise HTTPException(status_code=403, detail="Verification tracking code required for numeric ID lookup.")
    if code is not None and code.strip() and code.strip().upper() != complaint.tracking_code:
        raise HTTPException(status_code=403, detail="Invalid verification tracking code.")

    return _serialize_public(complaint, db, include_tracking_code=False)


@router.get("/complaints", response_model=List[ComplaintOfficerResponse])
def list_complaints_officer(
    status: Optional[str] = Query(default=None),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint returning full complaint queue including reporter details and internal notes."""
    _ = officer
    query = db.query(Complaint).options(
        selectinload(Complaint.status_history),
        selectinload(Complaint.response_track),
    )
    if status:
        query = query.filter(Complaint.status == status.strip().upper())
    rows = query.order_by(Complaint.submitted_at.desc()).all()
    return [_serialize_officer(c) for c in rows]


@router.patch("/complaints/{complaint_id}/status", response_model=ComplaintOfficerResponse)
def update_complaint_status(
    complaint_id: str,
    payload: ComplaintStatusUpdateRequest,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    new_status = payload.status.upper()
    default_msg = {
        "SUBMITTED": "Report logged in queue.",
        "UNDER_REVIEW": "Officer is currently reviewing the reported emergency details.",
        "VERIFIED": "Report verified by emergency command officer.",
        "RESPONSE_DISPATCHED": "Response teams have been dispatched.",
        "RESOLVED": "Emergency resolved and the site has been cleared.",
        "REJECTED": "Report closed as duplicate or non-actionable after officer review.",
    }.get(new_status, f"Status updated to {new_status}.")

    public_msg = payload.public_note.strip() if payload.public_note else default_msg
    complaint.status = new_status
    complaint.public_note = public_msg
    complaint.reviewed_by_badge = officer.badge_number
    if payload.internal_note:
        complaint.internal_notes = payload.internal_note.strip()

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            status=new_status,
            public_message=public_msg,
            internal_note=payload.internal_note.strip() if payload.internal_note else None,
            changed_by_role=f"OFFICER ({officer.badge_number})",
        )
    )
    db.commit()
    if resolved_inc_id is not None:
        broadcast_incident_update(db, resolved_inc_id, "incident_update")
    complaint = _find_complaint(db, complaint.complaint_ref)

    _broadcast_complaint_updated(complaint)
    return _serialize_officer(complaint)


@router.post("/complaints/{complaint_id}/verify", response_model=ComplaintOfficerResponse)
def verify_complaint_and_escalate(
    complaint_id: str,
    payload: ComplaintVerifyRequest = ComplaintVerifyRequest(),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """
    Officer-only verification endpoint. Marks the complaint VERIFIED, optionally converts it
    into a formal Incident, and runs the six-agent pipeline (Intel → Risk → Planning → Pathway → ETA → Clearance).
    """
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if complaint.status == "REJECTED":
        raise HTTPException(status_code=409, detail="Rejected complaints cannot be verified without reopening.")

    complaint.status = "VERIFIED"
    complaint.reviewed_by_badge = officer.badge_number
    public_msg = payload.public_note or "Verified by command officer."
    complaint.public_note = public_msg
    if payload.internal_note:
        complaint.internal_notes = payload.internal_note.strip()

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            status="VERIFIED",
            public_message=public_msg,
            internal_note=payload.internal_note,
            changed_by_role=f"OFFICER ({officer.badge_number})",
        )
    )

    if payload.create_incident and not complaint.linked_incident_id:
        inc = Incident(
            title=f"{complaint.disaster_category} — {complaint.location_label}",
            disaster_type=complaint.disaster_category,
            location=complaint.location_label,
            latitude=complaint.latitude,
            longitude=complaint.longitude,
            people_affected=payload.people_affected,
            description=f"[Citizen Ref {complaint.complaint_ref}] {complaint.description}",
            status="REPORTED",
            record_origin="operational",
        )
        db.add(inc)
        db.flush()
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name="Incident Understanding Agent",
                title="Converted from Citizen Report",
                message=f"Officer {officer.badge_number} verified complaint {complaint.complaint_ref} at {complaint.location_label}.",
                severity="INFO",
            )
        )
        complaint.linked_incident_id = inc.id
        db.commit()
        db.refresh(inc)

        if payload.run_ai_coordination:
            try:
                coordinate_incident_response(db=db, incident=inc, auto_deploy=True)
                db.refresh(inc)
                complaint.status = "RESPONSE_DISPATCHED"
                n_units = sum(1 for a in inc.team_assignments if a.status != "RELEASED")
                dispatch_msg = (
                    f"{n_units} response unit(s) dispatched (severity {inc.severity})."
                    + (f" Expected arrival in about {inc.eta_minutes} min." if inc.eta_minutes else "")
                    + (f" Estimated time to clear the site: about {round(inc.clearance_minutes / 60, 1)} h."
                       if inc.clearance_minutes else "")
                )
                complaint.public_note = dispatch_msg
                db.add(
                    ComplaintStatusHistory(
                        complaint_id=complaint.id,
                        status="RESPONSE_DISPATCHED",
                        public_message=dispatch_msg,
                        changed_by_role=f"COMMAND_SYSTEM ({officer.badge_number})",
                    )
                )
                db.commit()
            except Exception as exc:
                db.rollback()
                logger.warning("AI coordination after complaint verify failed: %s", exc)

        broadcast_incident_update(db, inc.id, "incident_update")
    else:
        db.commit()

    complaint = _find_complaint(db, complaint.complaint_ref)
    _broadcast_complaint_updated(complaint)
    return _serialize_officer(complaint)


def _broadcast_complaint_updated(complaint: Complaint) -> None:
    payload = {
        "complaint_ref": complaint.complaint_ref,
        "status": complaint.status,
        "public_note": complaint.public_note,
        "linked_incident_id": complaint.linked_incident_id,
        "updated_at": complaint.updated_at.isoformat() if complaint.updated_at else None,
    }
    ws_manager.broadcast_from_sync("complaint_updated", payload, is_simulated=False)
    ws_manager.broadcast_complaint_from_sync(
        complaint.complaint_ref, "complaint_updated", payload, is_simulated=False
    )


def _broadcast_response_track(complaint: Complaint, track: Optional[ComplaintResponseTrack]) -> None:
    pub = _serialize_track_public(track)
    payload = {
        "complaint_ref": complaint.complaint_ref,
        "complaint_status": complaint.status,
        "public_note": complaint.public_note,
        "response": pub.model_dump(mode="json") if pub else None,
    }
    is_sim = bool(track and track.is_simulated)
    ws_manager.broadcast_from_sync("response_location_update", payload, is_simulated=is_sim)
    ws_manager.broadcast_complaint_from_sync(
        complaint.complaint_ref, "response_location_update", payload, is_simulated=is_sim
    )


def _apply_route_result_to_track(
    track: ComplaintResponseTrack, route_res: Dict[str, Any], now: datetime.datetime
) -> None:
    track.eta_minutes = route_res.get("eta_minutes")
    track.distance_remaining_km = route_res.get("distance_km")
    track.road_travel_distance_km = route_res.get("road_travel_distance_km")
    track.road_eta_minutes = route_res.get("road_eta_minutes")
    track.travel_distance_method = route_res.get("travel_distance_method") or route_res.get("routing_source")
    track.routing_source = route_res.get("routing_source")
    track.route_road_name = route_res.get("road_name")
    track.route_geometry_json = route_res.get("geometry_json")

    dur_s = route_res.get("duration_seconds")
    if dur_s is not None:
        track.estimated_arrival_at = now + datetime.timedelta(seconds=float(dur_s))
    elif route_res.get("eta_minutes") is not None:
        track.estimated_arrival_at = now + datetime.timedelta(minutes=int(route_res["eta_minutes"]))
    else:
        track.estimated_arrival_at = None


def _build_tracking_public_response(complaint: Complaint, db: Session) -> ComplaintTrackingPublicResponse:
    return ComplaintTrackingPublicResponse(
        complaint_ref=complaint.complaint_ref,
        status=complaint.status,
        disaster_category=complaint.disaster_category,
        urgency=complaint.urgency,
        location_label=complaint.location_label,
        formatted_address=complaint.formatted_address,
        place_name=complaint.place_name,
        location_source=complaint.location_source,
        location_accuracy_m=complaint.location_accuracy_m,
        destination_latitude=complaint.latitude,
        destination_longitude=complaint.longitude,
        public_note=complaint.public_note,
        photo_urls=_photo_urls_from_json(complaint.photo_paths_json),
        linked_incident_id=complaint.linked_incident_id,
        submitted_at=complaint.submitted_at,
        updated_at=complaint.updated_at,
        response=_serialize_track_public(complaint.response_track),
        response_summary=_public_response_summary(db, complaint.linked_incident_id),
        status_history=[
            ComplaintStatusHistoryPublicSchema(
                status=h.status,
                public_message=h.public_message,
                changed_by_role=h.changed_by_role,
                changed_at=h.changed_at,
            )
            for h in (complaint.status_history or [])
        ],
    )


def _append_history_if_new(
    db: Session,
    complaint: Complaint,
    status: str,
    public_message: str,
    actor_role: str,
) -> None:
    last = complaint.status_history[-1] if complaint.status_history else None
    if last and last.status == status and last.public_message == public_message:
        return
    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            status=status,
            public_message=public_message,
            changed_by_role=actor_role,
        )
    )


@router.get("/complaints/{complaint_id}/tracking", response_model=ComplaintTrackingPublicResponse)
def get_complaint_live_tracking(
    complaint_id: str,
    code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    Public complaint-scoped Swiggy/Rapido-style live response tracking.
    Restricts visibility strictly to the requested complaint reference and never exposes
    officer personal identities, student records, or other complaints.
    """
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint reference not found.")
    if complaint_id.strip().isdigit() and (not code or code.strip().upper() != complaint.tracking_code):
        raise HTTPException(status_code=403, detail="Verification tracking code required for numeric ID lookup.")
    if code is not None and code.strip() and code.strip().upper() != complaint.tracking_code:
        raise HTTPException(status_code=403, detail="Invalid verification tracking code.")

    return _build_tracking_public_response(complaint, db)


@router.post("/complaints/{complaint_id}/dispatch", response_model=ComplaintOfficerResponse)
def dispatch_officer_response(
    complaint_id: str,
    payload: ResponseDispatchRequest = ResponseDispatchRequest(),
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint to accept dispatch and initiate responder tracking."""
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if complaint.status == "REJECTED":
        raise HTTPException(status_code=409, detail="Rejected complaints cannot be dispatched.")

    now = datetime.datetime.now(datetime.timezone.utc)
    if complaint.status in {"SUBMITTED", "UNDER_REVIEW"}:
        complaint.status = "VERIFIED"
        _append_history_if_new(
            db,
            complaint,
            "VERIFIED",
            "Complaint verified by safety command officer.",
            f"OFFICER ({officer.badge_number})",
        )

    track = complaint.response_track
    if not track:
        track = ComplaintResponseTrack(
            complaint_id=complaint.id,
            assigned_officer_badge=officer.badge_number,
            assigned_officer_name=officer.name,
            assigned_unit_label=payload.assigned_unit_label.strip(),
            destination_latitude=complaint.latitude,
            destination_longitude=complaint.longitude,
        )
        db.add(track)
    else:
        track.assigned_officer_badge = officer.badge_number
        track.assigned_officer_name = officer.name
        track.assigned_unit_label = payload.assigned_unit_label.strip()
        track.destination_latitude = complaint.latitude
        track.destination_longitude = complaint.longitude

    has_coords = payload.latitude is not None and payload.longitude is not None
    if has_coords:
        route_res = calculate_route(
            float(payload.latitude),
            float(payload.longitude),
            complaint.latitude,
            complaint.longitude,
            is_blocked=False,
            use_osrm=True,
        )
        track.origin_latitude = float(payload.latitude)
        track.origin_longitude = float(payload.longitude)
        track.current_latitude = float(payload.latitude)
        track.current_longitude = float(payload.longitude)
        track.accuracy_m = payload.accuracy_m
        track.gps_source = "SIMULATED_DEMO" if payload.is_simulated else "REAL_BROWSER_GPS"
        track.is_simulated = bool(payload.is_simulated)
        track.gps_available = True
        _apply_route_result_to_track(track, route_res, now)
        track.last_gps_at = now
        track.last_location_update = now
        track.response_status = "EN_ROUTE"
    else:
        track.gps_source = "UNAVAILABLE"
        track.is_simulated = False
        track.gps_available = False
        track.eta_minutes = None
        track.distance_remaining_km = None
        track.road_travel_distance_km = None
        track.road_eta_minutes = None
        track.estimated_arrival_at = None
        track.travel_distance_method = "AWAITING_GPS"
        track.routing_source = "awaiting_gps"
        track.last_location_update = None
        track.response_status = "DISPATCHED"

    complaint.status = "RESPONSE_DISPATCHED"
    complaint.reviewed_by_badge = officer.badge_number
    complaint.public_note = payload.public_note or "Officer assigned and dispatched to emergency location."

    _append_history_if_new(
        db,
        complaint,
        "RESPONSE_DISPATCHED",
        f"Officer assigned ({payload.assigned_unit_label.strip()}) & dispatched to {complaint.location_label}.",
        f"OFFICER ({officer.badge_number})",
    )
    db.commit()

    complaint = _find_complaint(db, complaint.complaint_ref)
    _broadcast_response_track(complaint, complaint.response_track)
    _broadcast_complaint_updated(complaint)
    return _serialize_officer(complaint)


@router.post("/complaints/{complaint_id}/location", response_model=ResponseTrackOfficerSchema)
def update_responder_location(
    complaint_id: str,
    payload: ResponseLocationUpdateRequest,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """
    Officer-only endpoint receiving real browser watchPosition updates (or explicitly tagged
    SIMULATED_DEMO updates), recomputing dynamic road ETA & distance remaining.
    """
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    track = complaint.response_track
    if not track:
        raise HTTPException(
            status_code=409,
            detail="Dispatch must be accepted before sharing responder GPS location.",
        )
    if track.response_status in {"RESOLVED", "CANCELLED"}:
        raise HTTPException(
            status_code=409,
            detail=f"Response already {track.response_status}; GPS sharing is closed.",
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    effective_gps_ts = payload.recorded_at or now
    if effective_gps_ts.tzinfo is None:
        effective_gps_ts = effective_gps_ts.replace(tzinfo=datetime.timezone.utc)

    # Prevent out-of-order / stale GPS packets from overwriting newer readings.
    if track.last_gps_at is not None:
        prev_ts = track.last_gps_at
        if prev_ts.tzinfo is None:
            prev_ts = prev_ts.replace(tzinfo=datetime.timezone.utc)
        if effective_gps_ts < prev_ts:
            return _serialize_track_officer(track)

    is_sim = bool(payload.is_simulated or payload.mode == "SIMULATED_DEMO")

    same_coords = (
        track.current_latitude is not None
        and track.current_longitude is not None
        and abs(float(track.current_latitude) - float(payload.latitude)) < 1e-5
        and abs(float(track.current_longitude) - float(payload.longitude)) < 1e-5
    )
    has_cached_osrm = (
        payload.use_osrm
        and track.travel_distance_method == "OSRM_ROAD_NETWORK"
        and track.road_eta_minutes is not None
        and bool(track.route_geometry_json)
    )

    if track.origin_latitude is None:
        track.origin_latitude = payload.latitude
        track.origin_longitude = payload.longitude

    track.current_latitude = payload.latitude
    track.current_longitude = payload.longitude
    track.accuracy_m = payload.accuracy_m
    track.gps_source = "SIMULATED_DEMO" if is_sim else "REAL_BROWSER_GPS"
    track.is_simulated = is_sim
    track.gps_available = True
    track.last_gps_at = effective_gps_ts
    track.last_location_update = now

    if same_coords and has_cached_osrm:
        track.estimated_arrival_at = now + datetime.timedelta(minutes=float(track.road_eta_minutes))
    else:
        route_res = calculate_route(
            payload.latitude,
            payload.longitude,
            track.destination_latitude,
            track.destination_longitude,
            is_blocked=False,
            use_osrm=payload.use_osrm,
        )
        _apply_route_result_to_track(track, route_res, now)

    straight_km = haversine_km(
        payload.latitude,
        payload.longitude,
        track.destination_latitude,
        track.destination_longitude,
    )
    if straight_km <= 0.06:
        if track.response_status != "ARRIVED":
            track.response_status = "ARRIVED"
            complaint.public_note = "Responding officer has arrived at the emergency location."
            _append_history_if_new(
                db,
                complaint,
                "RESPONSE_DISPATCHED",
                "Officer arrived at emergency location.",
                f"RESPONDER ({officer.badge_number})",
            )
        track.eta_minutes = 0
        track.road_eta_minutes = 0.0
        track.distance_remaining_km = 0.0
        track.road_travel_distance_km = 0.0
        track.estimated_arrival_at = now
        track.travel_distance_method = "ON_SITE"
    elif straight_km <= 0.25:
        if track.response_status not in {"APPROACHING", "ARRIVED"}:
            track.response_status = "APPROACHING"
            complaint.public_note = "Responding officer is approaching the emergency location."
            _append_history_if_new(
                db,
                complaint,
                "RESPONSE_DISPATCHED",
                "Officer approaching emergency location (< 250 m).",
                f"RESPONDER ({officer.badge_number})",
            )
    elif track.response_status in {"ASSIGNED", "DISPATCHED"}:
        track.response_status = "EN_ROUTE"

    db.commit()
    db.refresh(track)
    _broadcast_response_track(complaint, track)
    return _serialize_track_officer(track)


@router.post("/complaints/{complaint_id}/response-status", response_model=ComplaintOfficerResponse)
def update_response_lifecycle_status(
    complaint_id: str,
    payload: ResponseStatusActionRequest,
    officer: Operator = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Officer-only endpoint to mark EN_ROUTE, APPROACHING, ARRIVED, RESOLVED, or CANCELLED."""
    complaint = _find_complaint(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    track = complaint.response_track
    if not track:
        raise HTTPException(status_code=409, detail="No active dispatch record for this complaint.")

    now = datetime.datetime.now(datetime.timezone.utc)
    new_resp = payload.response_status.upper()
    track.response_status = new_resp
    if new_resp == "ARRIVED":
        track.eta_minutes = 0
        track.road_eta_minutes = 0.0
        track.distance_remaining_km = 0.0
        track.road_travel_distance_km = 0.0
        track.estimated_arrival_at = now
        track.travel_distance_method = "ON_SITE"
        track.last_location_update = now

    default_notes = {
        "EN_ROUTE": "Officer en route to emergency location.",
        "APPROACHING": "Officer approaching emergency location.",
        "ARRIVED": "Officer arrived at emergency scene.",
        "RESOLVED": "Emergency resolved and campus area declared safe.",
        "CANCELLED": "Dispatch cancelled by command center.",
    }
    msg = payload.public_note.strip() if payload.public_note else default_notes.get(new_resp, f"Response status: {new_resp}")
    complaint.public_note = msg

    resolved_inc_id: Optional[int] = None
    if new_resp == "RESOLVED":
        complaint.status = "RESOLVED"
        _append_history_if_new(db, complaint, "RESOLVED", msg, f"OFFICER ({officer.badge_number})")
        if complaint.linked_incident_id:
            inc = db.query(Incident).filter(Incident.id == complaint.linked_incident_id).first()
            if inc and inc.status != "RESOLVED":
                inc.status = "RESOLVED"
                inc.resolved_at = now
                inc.eta_minutes = 0
                release_incident_resources(db, inc)
                resolved_inc_id = inc.id
    elif new_resp == "CANCELLED":
        track.gps_available = False
        track.gps_source = "UNAVAILABLE"
        track.eta_minutes = None
        track.road_eta_minutes = None
        track.estimated_arrival_at = None
        track.travel_distance_method = "CANCELLED"
        _append_history_if_new(db, complaint, complaint.status, msg, f"OFFICER ({officer.badge_number})")
    else:
        _append_history_if_new(db, complaint, "RESPONSE_DISPATCHED", msg, f"OFFICER ({officer.badge_number})")

    db.commit()
    if resolved_inc_id is not None:
        broadcast_incident_update(db, resolved_inc_id, "incident_update")
    complaint = _find_complaint(db, complaint.complaint_ref)
    _broadcast_response_track(complaint, complaint.response_track)
    _broadcast_complaint_updated(complaint)
    return _serialize_officer(complaint)
