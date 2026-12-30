import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base


def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True)
    disaster_type = Column(String)  # Fire, Flood, Cyclone, Building Collapse, Accident, Other
    location = Column(String)
    latitude = Column(Float, default=13.0827)
    longitude = Column(Float, default=80.2707)
    people_affected = Column(Integer, default=0)
    evacuated_count = Column(Integer, default=0)
    description = Column(Text, nullable=True)

    # AI Processed fields
    severity = Column(String, default="PENDING")  # CRITICAL, HIGH, MEDIUM, LOW
    risk_score = Column(Integer, default=0)       # 0 - 100
    risk_factors = Column(Text, nullable=True)     # JSON string or bullet text
    recommendations = Column(Text, nullable=True)

    # Status Pipeline: REPORTED -> ANALYZING -> PRIORITIZED -> ASSIGNED -> EN_ROUTE -> ARRIVED -> RESOLVED
    status = Column(String, default="REPORTED")
    record_origin = Column(String, default="operational", index=True)  # operational, demo, simulated_detection, test

    # Simulation Lab isolation & audit tags (NULL / False on operational records)
    is_simulated = Column(Boolean, default=False, nullable=True, index=True)
    simulation_id = Column(String, nullable=True, index=True)
    scenario_type = Column(String, nullable=True)
    simulated_timestamp = Column(DateTime(timezone=True), nullable=True)
    detection_source = Column(String, nullable=True)
    detection_confidence = Column(Float, nullable=True)
    affected_polygon_json = Column(Text, nullable=True)
    detection_evidence_json = Column(Text, nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by = Column(String, nullable=True)

    # Chennai context + outputs of the six-agent pipeline
    zone = Column(String, nullable=True, index=True)
    ward = Column(String, nullable=True)
    hazard_code = Column(String, nullable=True, index=True)  # FLOOD, FIRE, TREE_FALL ...
    institution_name = Column(String, nullable=True)  # school/college at the site, if any
    eta_minutes = Column(Integer, nullable=True)  # first unit on scene
    clearance_minutes = Column(Integer, nullable=True)  # total time until site cleared
    estimated_arrival_at = Column(DateTime(timezone=True), nullable=True)
    estimated_clear_at = Column(DateTime(timezone=True), nullable=True)
    total_personnel = Column(Integer, nullable=True)
    agent_report_json = Column(Text, nullable=True)  # last full pipeline output (for UI/debug)
    pipeline_runs = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    events = relationship("AgentEvent", back_populates="incident", cascade="all, delete-orphan")
    routes = relationship("RouteData", back_populates="incident", cascade="all, delete-orphan")
    team_assignments = relationship(
        "IncidentTeamAssignment",
        back_populates="incident",
        cascade="all, delete-orphan",
    )
    resource_allocations = relationship(
        "IncidentResourceAllocation",
        back_populates="incident",
        cascade="all, delete-orphan",
    )
    risk_history = relationship(
        "RiskAssessmentHistory",
        back_populates="incident",
        cascade="all, delete-orphan",
    )
    sensor_readings = relationship(
        "SensorReading",
        back_populates="incident",
    )


class RescueTeam(Base):
    __tablename__ = "rescue_teams"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    team_type = Column(String)  # Fire & Rescue, HAZMAT, Medical (108), Police, Dewatering, Tree Clearance, USAR...
    # Chennai agency: TNFRS, EMRI_108, GCP, GCC_SWD, GCC_TREE, TANGEDCO, SDRF, NDRF
    unit_category = Column(String, default="TNFRS", index=True)
    status = Column(String, default="AVAILABLE")  # AVAILABLE, ASSIGNED, EN_ROUTE, ON_SCENE, OFF_DUTY
    distance_km = Column(Float, default=1.0)
    location_name = Column(String, default="Base Station")
    zone = Column(String, nullable=True)
    latitude = Column(Float, default=13.0827)
    longitude = Column(Float, default=80.2707)
    personnel = Column(Integer, default=4)
    mobilisation_minutes = Column(Integer, default=3)
    capabilities = Column(Text, nullable=True)  # JSON list
    coordinate_source = Column(String, nullable=True)
    contact = Column(String, nullable=True)

    incident_assignments = relationship(
        "IncidentTeamAssignment",
        back_populates="team",
        cascade="all, delete-orphan",
    )


class IncidentTeamAssignment(Base):
    __tablename__ = "incident_team_assignments"
    __table_args__ = (
        UniqueConstraint("incident_id", "team_id", name="uq_incident_team"),
    )

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id = Column(Integer, ForeignKey("rescue_teams.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String, default="PRIMARY")  # PRIMARY, SUPPORT, TRAFFIC, MEDICAL, RESCUE
    status = Column(String, default="ASSIGNED")  # ASSIGNED, EN_ROUTE, ON_SCENE, RELEASED
    assigned_by = Column(String, default="AGENT")  # AGENT or officer badge number
    eta_minutes = Column(Integer, nullable=True)
    route_km = Column(Float, nullable=True)
    assigned_at = Column(DateTime(timezone=True), default=_utcnow)

    incident = relationship("Incident", back_populates="team_assignments")
    team = relationship("RescueTeam", back_populates="incident_assignments")


class Resource(Base):
    __tablename__ = "resources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    category = Column(String)  # Vehicle, Equipment, Medical, Personnel
    quantity = Column(Integer, default=1)
    unit = Column(String, default="Units")
    status = Column(String, default="READY")

    incident_allocations = relationship(
        "IncidentResourceAllocation",
        back_populates="resource",
        cascade="all, delete-orphan",
    )


class IncidentResourceAllocation(Base):
    __tablename__ = "incident_resource_allocations"
    __table_args__ = (
        UniqueConstraint("incident_id", "resource_id", name="uq_incident_resource"),
    )

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id = Column(Integer, ForeignKey("resources.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_allocated = Column(Integer, default=1, nullable=False)
    status = Column(String, default="ALLOCATED")  # ALLOCATED, RELEASED
    allocated_at = Column(DateTime(timezone=True), default=_utcnow)

    incident = relationship("Incident", back_populates="resource_allocations")
    resource = relationship("Resource", back_populates="incident_allocations")


class RouteData(Base):
    __tablename__ = "routes"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    route_name = Column(String, default="Primary Route")
    distance_km = Column(Float, default=1.2)
    eta_minutes = Column(Integer, default=4)
    is_blocked = Column(Boolean, default=False)
    road_name = Column(String, default="Main Road")
    geometry_json = Column(Text, nullable=True)  # GeoJSON path coordinates

    incident = relationship("Incident", back_populates="routes")


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String)  # Incident Understanding, Risk Assessment, Resource Allocation, Navigation, Response Coordination
    title = Column(String)
    message = Column(Text)
    severity = Column(String, default="INFO")  # INFO, WARNING, CRITICAL, SUCCESS
    timestamp = Column(DateTime(timezone=True), default=_utcnow)

    incident = relationship("Incident", back_populates="events")


class Operator(Base):
    __tablename__ = "operators"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    role = Column(String, default="Commander")
    badge_number = Column(String, unique=True)
    status = Column(String, default="ACTIVE")
    pin_hash = Column(String, nullable=True)


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id = Column(Integer, primary_key=True, index=True)
    sensor_id = Column(String, index=True, nullable=False)
    location_name = Column(String, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)

    rainfall_mm_hr = Column(Float, nullable=False)
    water_level_m = Column(Float, nullable=False)
    temperature_c = Column(Float, nullable=False)
    soil_moisture_pct = Column(Float, nullable=False)
    incident_activity = Column(Float, nullable=False)

    alert_level = Column(String, default="NORMAL", index=True)  # NORMAL, WARNING, CRITICAL
    scenario = Column(String, default="normal")
    is_simulated = Column(Boolean, default=True, nullable=False)
    data_source = Column(String, default="SIMULATED", nullable=False)
    recorded_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    incident = relationship("Incident", back_populates="sensor_readings")


class RiskAssessmentHistory(Base):
    __tablename__ = "risk_assessment_history"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    risk_score = Column(Integer, nullable=False)
    severity = Column(String, nullable=False)
    trigger_source = Column(String, default="ANALYSIS")  # INITIAL_ANALYSIS, COORDINATE_WORKFLOW, SENSOR_ALERT, SIMULATION
    ml_integrated = Column(Boolean, default=False)
    summary = Column(Text, nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    incident = relationship("Incident", back_populates="risk_history")


class School(Base):
    __tablename__ = "schools"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    code = Column(String, unique=True, nullable=False)
    address = Column(String, nullable=True)
    latitude = Column(Float, nullable=False, default=13.0827)
    longitude = Column(Float, nullable=False, default=80.2707)
    total_students = Column(Integer, default=0)
    total_staff = Column(Integer, default=0)
    emergency_contact = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    buildings = relationship("SchoolBuilding", back_populates="school", cascade="all, delete-orphan")
    assembly_points = relationship("AssemblyPoint", back_populates="school", cascade="all, delete-orphan")
    classrooms = relationship("ClassroomAccountability", back_populates="school", cascade="all, delete-orphan")
    evacuation_routes = relationship("EvacuationRoutePlan", back_populates="school", cascade="all, delete-orphan")
    cors_stations = relationship("CorsReferenceStation", back_populates="school", cascade="all, delete-orphan")


class SchoolBuilding(Base):
    __tablename__ = "school_buildings"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    block_code = Column(String, nullable=False)
    floors = Column(Integer, default=2)
    occupancy = Column(Integer, default=0)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    primary_exit_lat = Column(Float, nullable=True)
    primary_exit_lng = Column(Float, nullable=True)
    status = Column(String, default="OPERATIONAL")  # OPERATIONAL, EVACUATING, HAZARD_AFFECTED, CLEARED
    footprint_json = Column(Text, nullable=True)

    school = relationship("School", back_populates="buildings")


class AssemblyPoint(Base):
    __tablename__ = "assembly_points"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    zone_code = Column(String, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    capacity = Column(Integer, default=200)
    elevation_m = Column(Float, nullable=True)
    is_covered = Column(Boolean, default=False)
    readiness_status = Column(String, default="READY")  # READY, CAUTION, COMPROMISED, OCCUPIED
    notes = Column(Text, nullable=True)

    school = relationship("School", back_populates="assembly_points")


class ClassroomAccountability(Base):
    __tablename__ = "classroom_accountability"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    building_id = Column(Integer, ForeignKey("school_buildings.id", ondelete="SET NULL"), nullable=True)
    assembly_point_id = Column(Integer, ForeignKey("assembly_points.id", ondelete="SET NULL"), nullable=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    room_name = Column(String, nullable=False)
    grade_or_dept = Column(String, nullable=False)
    teacher_name = Column(String, nullable=True)
    expected_students = Column(Integer, default=0)
    accounted_students = Column(Integer, default=0)
    missing_students = Column(Integer, default=0)
    status = Column(String, default="UNVERIFIED")  # UNVERIFIED, EVACUATING, SAFE_AT_ASSEMBLY, MISSING_REPORTED
    verified_by = Column(String, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    school = relationship("School", back_populates="classrooms")


class EvacuationRoutePlan(Base):
    __tablename__ = "evacuation_route_plans"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    building_id = Column(Integer, ForeignKey("school_buildings.id", ondelete="CASCADE"), nullable=False)
    assembly_point_id = Column(Integer, ForeignKey("assembly_points.id", ondelete="CASCADE"), nullable=False)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    route_name = Column(String, nullable=False)
    distance_m = Column(Float, default=0.0)
    estimated_walk_sec = Column(Integer, default=0)
    status = Column(String, default="SAFE")  # SAFE, CAUTION, BLOCKED
    avoided_hazard = Column(String, nullable=True)
    geometry_json = Column(Text, nullable=True)
    computed_at = Column(DateTime(timezone=True), default=_utcnow)

    school = relationship("School", back_populates="evacuation_routes")


class CorsReferenceStation(Base):
    __tablename__ = "cors_reference_stations"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=True, index=True)
    station_code = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    network_name = Column(String, default="Local Reference Network")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    mountpoint = Column(String, nullable=True)
    connection_status = Column(String, default="SIMULATED")  # OFFLINE, SIMULATED, CONNECTED
    is_simulated = Column(Boolean, default=True, nullable=False)
    last_heartbeat_at = Column(DateTime(timezone=True), default=_utcnow)

    school = relationship("School", back_populates="cors_stations")


class PositioningReading(Base):
    __tablename__ = "positioning_readings"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="SET NULL"), nullable=True, index=True)
    station_id = Column(String, nullable=True)
    source = Column(String, nullable=False)  # NTRIP_RTCM, BROWSER_GPS_FALLBACK, SIMULATED_CORS, STATIC_CAMPUS_SURVEY
    fix_quality = Column(String, nullable=False)  # RTK_FIXED, RTK_FLOAT, DGPS, AUTONOMOUS_GPS, SIMULATED, STATIC
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    accuracy_m = Column(Float, nullable=True)
    hdop = Column(Float, nullable=True)
    baseline_km = Column(Float, nullable=True)
    satellites_used = Column(Integer, nullable=True)
    is_simulated = Column(Boolean, default=True, nullable=False)
    is_validated = Column(Boolean, default=False, nullable=False)
    notes = Column(Text, nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=_utcnow, index=True)


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True, index=True)
    complaint_ref = Column(String, unique=True, nullable=False, index=True)
    tracking_code = Column(String, nullable=False)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="SET NULL"), nullable=True, index=True)
    disaster_category = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    urgency = Column(String, default="MODERATE", nullable=False)  # LOW, MODERATE, HIGH, CRITICAL
    location_label = Column(String, nullable=False)
    formatted_address = Column(String, nullable=True)
    place_name = Column(String, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    location_source = Column(String, default="MANUAL_MAP_PIN", nullable=False)
    location_accuracy_m = Column(Float, nullable=True)
    reporter_name = Column(String, nullable=True)
    reporter_contact = Column(String, nullable=True)
    reporter_role = Column(String, default="CITIZEN")
    photo_paths_json = Column(Text, default="[]")
    status = Column(String, default="SUBMITTED", index=True)  # SUBMITTED, UNDER_REVIEW, VERIFIED, RESPONSE_DISPATCHED, RESOLVED, REJECTED
    # Automatic triage by Intel + Risk agents at submission time
    ai_risk_score = Column(Integer, nullable=True)
    ai_severity = Column(String, nullable=True)
    ai_summary = Column(Text, nullable=True)
    zone = Column(String, nullable=True)
    public_note = Column(Text, nullable=True)
    internal_notes = Column(Text, nullable=True)
    reviewed_by_badge = Column(String, nullable=True)
    linked_incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)
    submitted_at = Column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    status_history = relationship(
        "ComplaintStatusHistory",
        back_populates="complaint",
        cascade="all, delete-orphan",
        order_by="ComplaintStatusHistory.changed_at.asc()",
    )
    response_track = relationship(
        "ComplaintResponseTrack",
        back_populates="complaint",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ComplaintStatusHistory(Base):
    __tablename__ = "complaint_status_history"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String, nullable=False)
    public_message = Column(Text, nullable=False)
    internal_note = Column(Text, nullable=True)
    changed_by_role = Column(String, default="SYSTEM")
    changed_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    complaint = relationship("Complaint", back_populates="status_history")


class ComplaintResponseTrack(Base):
    __tablename__ = "complaint_response_tracks"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    assigned_officer_badge = Column(String, nullable=False)
    assigned_officer_name = Column(String, nullable=True)
    assigned_unit_label = Column(String, default="Campus Emergency Responder", nullable=False)
    response_status = Column(String, default="ASSIGNED", nullable=False)  # ASSIGNED, DISPATCHED, EN_ROUTE, APPROACHING, ARRIVED, RESOLVED, CANCELLED

    origin_latitude = Column(Float, nullable=True)
    origin_longitude = Column(Float, nullable=True)
    current_latitude = Column(Float, nullable=True)
    current_longitude = Column(Float, nullable=True)
    destination_latitude = Column(Float, nullable=False)
    destination_longitude = Column(Float, nullable=False)

    accuracy_m = Column(Float, nullable=True)
    gps_source = Column(String, default="UNAVAILABLE", nullable=False)  # REAL_BROWSER_GPS, SIMULATED_DEMO, UNAVAILABLE
    is_simulated = Column(Boolean, default=False, nullable=False)
    gps_available = Column(Boolean, default=False, nullable=False)

    eta_minutes = Column(Integer, nullable=True)
    distance_remaining_km = Column(Float, nullable=True)
    road_travel_distance_km = Column(Float, nullable=True)
    road_eta_minutes = Column(Float, nullable=True)
    estimated_arrival_at = Column(DateTime(timezone=True), nullable=True)
    travel_distance_method = Column(String, nullable=True)
    routing_source = Column(String, nullable=True)
    route_road_name = Column(String, nullable=True)
    route_geometry_json = Column(Text, nullable=True)

    last_gps_at = Column(DateTime(timezone=True), nullable=True)
    last_location_update = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    complaint = relationship("Complaint", back_populates="response_track")


class SatelliteAlert(Base):
    """Real satellite hazard detections ingested automatically for officer verification."""

    __tablename__ = "satellite_alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_ref = Column(String, unique=True, nullable=False, index=True)
    dedup_key = Column(String, unique=True, nullable=False, index=True)
    source_type = Column(String, nullable=False, index=True)  # NASA_FIRMS, COPERNICUS_SENTINEL1, COPERNICUS_EMS, GDACS, NASA_EONET
    disaster_type = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    locality = Column(String, nullable=True)
    zone = Column(String, nullable=True)
    latitude = Column(Float, nullable=False, index=True)
    longitude = Column(Float, nullable=False, index=True)

    satellite_source = Column(String, nullable=False)
    observation_timestamp = Column(DateTime(timezone=True), nullable=False)
    fetched_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    confidence = Column(String, nullable=True)
    confidence_score = Column(Float, nullable=True)

    raw_attributes_json = Column(Text, nullable=True)
    nearby_infrastructure_json = Column(Text, nullable=True)

    verification_status = Column(String, default="UNVERIFIED", nullable=False, index=True)  # UNVERIFIED, ACKNOWLEDGED, VERIFIED, DISMISSED
    verified_by_badge = Column(String, nullable=True)
    officer_note = Column(Text, nullable=True)
    linked_incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)

    is_simulated = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


# Register additive Chennai Master Geospatial ORM models cleanly without modifying existing tables.
from app.models_chennai import (  # noqa: E402, F401
    ChennaiDrain,
    ChennaiFireStation,
    ChennaiFloodZone,
    ChennaiHospital,
    ChennaiLocality,
    ChennaiPark,
    ChennaiPoliceStation,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiWard,
    ChennaiWaterbody,
    ChennaiZone,
)

