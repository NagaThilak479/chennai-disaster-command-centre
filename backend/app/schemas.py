import datetime
import math
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Any, Dict, List, Optional


class IncidentCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    disaster_type: str = Field(..., min_length=1, max_length=100)
    location: str = Field(..., min_length=1, max_length=200)
    people_affected: int = Field(..., ge=0, le=10000000)
    description: Optional[str] = Field(default=None, max_length=2000)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    record_origin: str = Field(default="operational", pattern="^(operational|demo|test)$")

    @field_validator("disaster_type", "location")
    @classmethod
    def _not_blank_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace.")
        return cleaned

    @field_validator("latitude", "longitude")
    @classmethod
    def _finite_coord(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not math.isfinite(float(v)):
            raise ValueError("Coordinates must be finite numbers.")
        return v


class AgentEventSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_name: str
    title: str
    message: str
    severity: str
    timestamp: datetime.datetime


class RouteSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    route_name: str
    distance_km: float
    eta_minutes: Optional[int] = None
    is_blocked: bool
    road_name: str
    geometry_json: Optional[str] = None


class RescueTeamSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    team_type: str
    unit_category: Optional[str] = None
    status: str
    distance_km: Optional[float] = None
    location_name: str
    zone: Optional[str] = None
    latitude: float
    longitude: float
    personnel: Optional[int] = None
    mobilisation_minutes: Optional[int] = None
    coordinate_source: Optional[str] = None
    contact: Optional[str] = None


class RescueTeamUpdate(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(AVAILABLE|ASSIGNED|DISPATCHED|EN_ROUTE|ON_SCENE|ON_SITE|BUSY|OFF_DUTY)$")
    personnel: Optional[int] = Field(default=None, ge=0, le=500)
    location_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    distance_km: Optional[float] = Field(default=None, ge=0.0, le=20000.0)

    @field_validator("latitude", "longitude")
    @classmethod
    def _finite_team_coord(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not math.isfinite(float(v)):
            raise ValueError("Coordinates must be finite numbers.")
        return v


class IncidentTeamAssignmentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    team_id: int
    role: str
    status: str
    assigned_by: Optional[str] = None
    eta_minutes: Optional[int] = None
    route_km: Optional[float] = None
    assigned_at: datetime.datetime
    team: Optional[RescueTeamSchema] = None


class ResourceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    quantity: int
    unit: str
    status: str


class IncidentResourceAllocationSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    resource_id: int
    quantity_allocated: int
    status: str
    allocated_at: datetime.datetime
    resource: Optional[ResourceSchema] = None


class RiskAssessmentHistorySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    risk_score: int
    severity: str
    trigger_source: str
    ml_integrated: bool
    summary: Optional[str] = None
    recorded_at: datetime.datetime


class IncidentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    disaster_type: str
    location: str
    latitude: float
    longitude: float
    people_affected: int
    evacuated_count: int = 0
    description: Optional[str] = None
    severity: str
    risk_score: int
    risk_factors: Optional[str] = None
    recommendations: Optional[str] = None
    status: str
    record_origin: Optional[str] = "operational"
    is_simulated: Optional[bool] = False
    simulation_id: Optional[str] = None
    scenario_type: Optional[str] = None
    simulated_timestamp: Optional[datetime.datetime] = None
    detection_source: Optional[str] = None
    detection_confidence: Optional[float] = None
    affected_polygon_json: Optional[str] = None
    detection_evidence_json: Optional[str] = None
    acknowledged_at: Optional[datetime.datetime] = None
    acknowledged_by: Optional[str] = None
    zone: Optional[str] = None
    ward: Optional[str] = None
    hazard_code: Optional[str] = None
    institution_name: Optional[str] = None
    eta_minutes: Optional[int] = None
    clearance_minutes: Optional[int] = None
    estimated_arrival_at: Optional[datetime.datetime] = None
    estimated_clear_at: Optional[datetime.datetime] = None
    total_personnel: Optional[int] = None
    pipeline_runs: Optional[int] = 0
    created_at: datetime.datetime
    updated_at: Optional[datetime.datetime] = None
    resolved_at: Optional[datetime.datetime] = None
    events: List[AgentEventSchema] = []
    routes: List[RouteSchema] = []
    team_assignments: List[IncidentTeamAssignmentSchema] = []
    resource_allocations: List[IncidentResourceAllocationSchema] = []
    risk_history: List[RiskAssessmentHistorySchema] = []


class ResourceUpdate(BaseModel):
    quantity: Optional[int] = Field(default=None, ge=0, le=100000)
    status: Optional[str] = Field(default=None, pattern="^(READY|AVAILABLE|DEPLOYED|LOW|DEPLETED)$")


class OperatorSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    badge_number: str
    status: str


class SimulationRequest(BaseModel):
    condition: str  # "road_blockage", "clear_blockage", "none", "fire_spread", "trapped_people", "resource_outage"


class CoordinateWorkflowRequest(BaseModel):
    is_blocked: bool = False  # block the main road of the current primary route
    blocked_roads: List[str] = Field(default_factory=list, max_length=10)
    reassign: bool = False  # drop agent-picked units and re-plan from scratch (officer picks are kept)
    auto_deploy: bool = False


class SensorReadingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    sensor_id: str
    location_name: str
    latitude: float
    longitude: float
    incident_id: Optional[int] = None
    rainfall_mm_hr: float
    water_level_m: float
    temperature_c: float
    soil_moisture_pct: float
    incident_activity: float
    alert_level: str
    scenario: str
    is_simulated: bool = True
    data_source: str = "SIMULATED"
    recorded_at: datetime.datetime


class SensorIngestRequest(BaseModel):
    sensor_id: str = Field(..., min_length=1, max_length=64)
    location_name: str = Field(..., min_length=1, max_length=120)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    incident_id: Optional[int] = None
    rainfall_mm_hr: float = Field(..., ge=0.0, le=500.0)
    water_level_m: float = Field(..., ge=0.0, le=30.0)
    temperature_c: float = Field(..., ge=-30.0, le=150.0)
    soil_moisture_pct: float = Field(..., ge=0.0, le=100.0)
    incident_activity: float = Field(..., ge=0.0, le=1.0)
    scenario: str = Field(default="custom", max_length=32)
    is_simulated: bool = True


class SensorScenarioRequest(BaseModel):
    sensor_id: Optional[str] = None
    scenario: str = Field(..., pattern="^(normal|warning|critical)$")


class MLPredictRequest(BaseModel):
    disaster_type: str = Field(..., min_length=1, max_length=100)
    country: str = Field(..., min_length=1, max_length=100)
    region: Optional[str] = Field(default=None, max_length=100)
    subregion: Optional[str] = Field(default=None, max_length=100)
    disaster_subtype: Optional[str] = Field(default=None, max_length=100)
    start_month: Optional[int] = Field(default=6, ge=1, le=12)

    @field_validator("disaster_type", "country")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace.")
        return cleaned


# --- School Preparedness & CORS Positioning Additive Schemas ---

class SchoolBuildingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    name: str
    block_code: str
    floors: int
    occupancy: int
    latitude: float
    longitude: float
    primary_exit_lat: Optional[float] = None
    primary_exit_lng: Optional[float] = None
    status: str
    footprint_json: Optional[str] = None


class SchoolBuildingCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    block_code: str = Field(..., min_length=1, max_length=32)
    floors: int = Field(default=2, ge=1, le=30)
    occupancy: int = Field(default=100, ge=0, le=50000)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    primary_exit_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    primary_exit_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    status: str = Field(default="OPERATIONAL", pattern="^(OPERATIONAL|EVACUATING|HAZARD_AFFECTED|CLEARED)$")
    footprint_json: Optional[str] = None


class SchoolBuildingUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    floors: Optional[int] = Field(default=None, ge=1, le=30)
    occupancy: Optional[int] = Field(default=None, ge=0, le=50000)
    status: Optional[str] = Field(default=None, pattern="^(OPERATIONAL|EVACUATING|HAZARD_AFFECTED|CLEARED)$")


class AssemblyPointSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    name: str
    zone_code: str
    latitude: float
    longitude: float
    capacity: int
    elevation_m: Optional[float] = None
    is_covered: bool
    readiness_status: str
    notes: Optional[str] = None


class AssemblyPointCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    zone_code: str = Field(..., min_length=1, max_length=32)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    capacity: int = Field(default=250, ge=1, le=50000)
    elevation_m: Optional[float] = None
    is_covered: bool = False
    readiness_status: str = Field(default="READY", pattern="^(READY|CAUTION|COMPROMISED|OCCUPIED)$")
    notes: Optional[str] = Field(default=None, max_length=500)


class AssemblyPointUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    capacity: Optional[int] = Field(default=None, ge=1, le=50000)
    readiness_status: Optional[str] = Field(default=None, pattern="^(READY|CAUTION|COMPROMISED|OCCUPIED)$")
    notes: Optional[str] = Field(default=None, max_length=500)


class ClassroomAccountabilitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    building_id: Optional[int] = None
    assembly_point_id: Optional[int] = None
    incident_id: Optional[int] = None
    room_name: str
    grade_or_dept: str
    teacher_name: Optional[str] = None
    expected_students: int
    accounted_students: int
    missing_students: int
    status: str
    verified_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None


class ClassroomAccountabilityCreate(BaseModel):
    building_id: Optional[int] = None
    assembly_point_id: Optional[int] = None
    room_name: str = Field(..., min_length=1, max_length=80)
    grade_or_dept: str = Field(..., min_length=1, max_length=80)
    teacher_name: Optional[str] = Field(default=None, max_length=100)
    expected_students: int = Field(default=30, ge=0, le=1000)


class ClassroomAccountabilityUpdate(BaseModel):
    assembly_point_id: Optional[int] = None
    incident_id: Optional[int] = None
    expected_students: Optional[int] = Field(default=None, ge=0, le=1000)
    accounted_students: Optional[int] = Field(default=None, ge=0, le=1000)
    missing_students: Optional[int] = Field(default=None, ge=0, le=1000)
    status: Optional[str] = Field(
        default=None,
        pattern="^(UNVERIFIED|EVACUATING|SAFE_AT_ASSEMBLY|MISSING_REPORTED)$",
    )
    verified_by: Optional[str] = Field(default=None, max_length=100)


class EvacuationRoutePlanSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    building_id: int
    assembly_point_id: int
    incident_id: Optional[int] = None
    route_name: str
    distance_m: float
    estimated_walk_sec: int
    status: str
    avoided_hazard: Optional[str] = None
    geometry_json: Optional[str] = None
    computed_at: datetime.datetime


class CorsReferenceStationSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: Optional[int] = None
    station_code: str
    name: str
    network_name: str
    latitude: float
    longitude: float
    mountpoint: Optional[str] = None
    connection_status: str
    is_simulated: bool
    last_heartbeat_at: datetime.datetime


class PositioningReadingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: Optional[int] = None
    station_id: Optional[str] = None
    source: str
    fix_quality: str
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    hdop: Optional[float] = None
    baseline_km: Optional[float] = None
    satellites_used: Optional[int] = None
    is_simulated: bool
    is_validated: bool
    notes: Optional[str] = None
    recorded_at: datetime.datetime


class PositioningIngestRequest(BaseModel):
    school_id: Optional[int] = None
    station_id: Optional[str] = Field(default=None, max_length=64)
    source: str = Field(..., pattern="^(NTRIP_RTCM|BROWSER_GPS_FALLBACK|SIMULATED_CORS|STATIC_CAMPUS_SURVEY)$")
    fix_quality: str = Field(
        default="AUTONOMOUS_GPS",
        pattern="^(RTK_FIXED|RTK_FLOAT|DGPS|AUTONOMOUS_GPS|SIMULATED|STATIC)$",
    )
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    accuracy_m: Optional[float] = Field(default=None, ge=0.0, le=50000.0)
    hdop: Optional[float] = Field(default=None, ge=0.1, le=50.0)
    baseline_km: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    satellites_used: Optional[int] = Field(default=None, ge=0, le=80)
    is_simulated: bool = True
    notes: Optional[str] = Field(default=None, max_length=300)


class SchoolSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    address: Optional[str] = None
    latitude: float
    longitude: float
    total_students: int
    total_staff: int
    emergency_contact: Optional[str] = None
    created_at: datetime.datetime
    buildings: List[SchoolBuildingSchema] = []
    assembly_points: List[AssemblyPointSchema] = []
    classrooms: List[ClassroomAccountabilitySchema] = []
    evacuation_routes: List[EvacuationRoutePlanSchema] = []
    cors_stations: List[CorsReferenceStationSchema] = []


class SchoolCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    code: str = Field(..., min_length=1, max_length=32)
    address: Optional[str] = Field(default=None, max_length=250)
    latitude: float = Field(default=13.0827, ge=-90.0, le=90.0)
    longitude: float = Field(default=80.2707, ge=-180.0, le=180.0)
    total_students: int = Field(default=0, ge=0, le=100000)
    total_staff: int = Field(default=0, ge=0, le=20000)
    emergency_contact: Optional[str] = Field(default=None, max_length=80)


class SchoolUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    address: Optional[str] = Field(default=None, max_length=250)
    total_students: Optional[int] = Field(default=None, ge=0, le=100000)
    total_staff: Optional[int] = Field(default=None, ge=0, le=20000)
    emergency_contact: Optional[str] = Field(default=None, max_length=80)


class EvacuationPlanRequest(BaseModel):
    incident_id: Optional[int] = None
    hazard_buffer_m: float = Field(default=65.0, ge=10.0, le=2000.0)


# --- Dual-Interface Auth & Complaint Additive Schemas ---

class OfficerLoginRequest(BaseModel):
    badge_number: str = Field(..., min_length=1, max_length=64)
    pin: str = Field(..., min_length=4, max_length=128)


class OfficerLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    operator: OperatorSchema


class ComplaintStatusHistoryPublicSchema(BaseModel):
    status: str
    public_message: str
    changed_by_role: str
    changed_at: datetime.datetime


class ComplaintPublicResponse(BaseModel):
    complaint_ref: str
    tracking_code: Optional[str] = None
    disaster_category: str
    urgency: str
    location_label: str
    formatted_address: Optional[str] = None
    place_name: Optional[str] = None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: Optional[float] = None
    status: str
    public_note: Optional[str] = None
    photo_urls: List[str] = []
    linked_incident_id: Optional[int] = None
    linked_incident_status: Optional[str] = None
    ai_severity: Optional[str] = None
    zone: Optional[str] = None
    response_summary: Optional["PublicResponseSummary"] = None
    submitted_at: datetime.datetime
    updated_at: Optional[datetime.datetime] = None
    status_history: List[ComplaintStatusHistoryPublicSchema] = []


class PublicUnitSummary(BaseModel):
    unit: str
    agency: str
    status: str
    eta_minutes: Optional[int] = None


class PublicResponseSummary(BaseModel):
    """What a citizen may see about the response (no internal notes or officer identities)."""

    severity: Optional[str] = None
    incident_status: Optional[str] = None
    units: List[PublicUnitSummary] = []
    total_personnel: Optional[int] = None
    eta_minutes: Optional[int] = None
    estimated_arrival_at: Optional[datetime.datetime] = None
    clearance_minutes: Optional[int] = None
    estimated_clear_at: Optional[datetime.datetime] = None
    advice: Optional[str] = None


class ComplaintStatusHistoryOfficerSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    public_message: str
    internal_note: Optional[str] = None
    changed_by_role: str
    changed_at: datetime.datetime


class ComplaintOfficerResponse(BaseModel):
    id: int
    complaint_ref: str
    tracking_code: str
    school_id: Optional[int] = None
    disaster_category: str
    description: str
    urgency: str
    location_label: str
    formatted_address: Optional[str] = None
    place_name: Optional[str] = None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: Optional[float] = None
    reporter_name: Optional[str] = None
    reporter_contact: Optional[str] = None
    reporter_role: str
    photo_urls: List[str] = []
    status: str
    public_note: Optional[str] = None
    internal_notes: Optional[str] = None
    reviewed_by_badge: Optional[str] = None
    linked_incident_id: Optional[int] = None
    ai_risk_score: Optional[int] = None
    ai_severity: Optional[str] = None
    ai_summary: Optional[str] = None
    zone: Optional[str] = None
    submitted_at: datetime.datetime
    updated_at: Optional[datetime.datetime] = None
    status_history: List[ComplaintStatusHistoryOfficerSchema] = []
    response_track: Optional["ResponseTrackOfficerSchema"] = None


class ComplaintStatusUpdateRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(SUBMITTED|UNDER_REVIEW|VERIFIED|RESPONSE_DISPATCHED|RESOLVED|REJECTED)$",
    )
    public_note: Optional[str] = Field(default=None, max_length=600)
    internal_note: Optional[str] = Field(default=None, max_length=1000)


class ComplaintVerifyRequest(BaseModel):
    create_incident: bool = True
    run_ai_coordination: bool = True
    people_affected: int = Field(default=15, ge=0, le=100000)
    public_note: Optional[str] = Field(
        default="Verified by the command centre. Response teams are being assigned.",
        max_length=600,
    )
    internal_note: Optional[str] = Field(default=None, max_length=1000)


class PublicSchoolSummarySchema(BaseModel):
    id: int
    name: str
    code: str
    address: Optional[str] = None
    latitude: float
    longitude: float
    emergency_contact: Optional[str] = None


# --- Live Responder Tracking & Dynamic ETA Schemas ---

class ResponseTrackPublicSchema(BaseModel):
    response_status: str
    assigned_unit_label: str
    current_latitude: Optional[float] = None
    current_longitude: Optional[float] = None
    destination_latitude: float
    destination_longitude: float
    accuracy_m: Optional[float] = None
    gps_source: str
    is_simulated: bool
    gps_available: bool
    eta_minutes: Optional[int] = None
    distance_remaining_km: Optional[float] = None
    road_travel_distance_km: Optional[float] = None
    road_eta_minutes: Optional[float] = None
    estimated_arrival_at: Optional[datetime.datetime] = None
    travel_distance_method: Optional[str] = None
    routing_source: Optional[str] = None
    route_road_name: Optional[str] = None
    route_coordinates: List[List[float]] = []
    last_gps_at: Optional[datetime.datetime] = None
    last_location_update: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None


class ResponseTrackOfficerSchema(ResponseTrackPublicSchema):
    assigned_officer_badge: str
    assigned_officer_name: Optional[str] = None
    origin_latitude: Optional[float] = None
    origin_longitude: Optional[float] = None


class ComplaintTrackingPublicResponse(BaseModel):
    complaint_ref: str
    status: str
    disaster_category: str
    urgency: str
    location_label: str
    formatted_address: Optional[str] = None
    place_name: Optional[str] = None
    location_source: Optional[str] = None
    location_accuracy_m: Optional[float] = None
    destination_latitude: float
    destination_longitude: float
    public_note: Optional[str] = None
    photo_urls: List[str] = []
    linked_incident_id: Optional[int] = None
    submitted_at: datetime.datetime
    updated_at: Optional[datetime.datetime] = None
    response: Optional[ResponseTrackPublicSchema] = None
    response_summary: Optional[PublicResponseSummary] = None
    status_history: List[ComplaintStatusHistoryPublicSchema] = []


class ResponseDispatchRequest(BaseModel):
    assigned_unit_label: str = Field(default="Field Response Officer", min_length=2, max_length=120)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    accuracy_m: Optional[float] = Field(default=None, ge=0.0, le=50000.0)
    is_simulated: bool = False
    public_note: Optional[str] = Field(
        default="Officer assigned and dispatched to emergency location.",
        max_length=500,
    )

    @field_validator("latitude", "longitude")
    @classmethod
    def _finite_dispatch_coord(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not math.isfinite(float(v)):
            raise ValueError("Coordinates must be finite numbers.")
        return v


class ResponseLocationUpdateRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    accuracy_m: Optional[float] = Field(default=None, ge=0.0, le=50000.0)
    is_simulated: bool = False
    mode: str = Field(default="REAL_GPS", pattern="^(REAL_GPS|SIMULATED_DEMO)$")
    use_osrm: bool = True
    recorded_at: Optional[datetime.datetime] = None

    @field_validator("latitude", "longitude")
    @classmethod
    def _finite_loc_coord(cls, v: float) -> float:
        if not math.isfinite(float(v)):
            raise ValueError("Coordinates must be finite numbers.")
        return float(v)


class ResponseStatusActionRequest(BaseModel):
    response_status: str = Field(
        ...,
        pattern="^(ASSIGNED|DISPATCHED|EN_ROUTE|APPROACHING|ARRIVED|RESOLVED|CANCELLED)$",
    )
    public_note: Optional[str] = Field(default=None, max_length=500)



