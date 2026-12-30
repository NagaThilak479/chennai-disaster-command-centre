"""Automatic Satellite Disaster Detection & Officer Verification Engine.

Retrieves real external observations (NASA FIRMS, NASA GIBS / OPERA Sentinel-1 SAR,
Copernicus EMS, GDACS, NASA EONET, Open-Meteo/GloFAS), filters strictly for the
Chennai monitoring boundary, deduplicates against persistent SQLite records,
enriches with nearby Chennai schools/hospitals/shelters, and notifies officers via WS.
"""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, selectinload

from app import config
from app.agents.coordination_agent import run_pipeline
from app.chennai.reference import haversine_km
from app.models import (
    AgentEvent,
    Incident,
    IncidentResourceAllocation,
    IncidentTeamAssignment,
    Operator,
    SatelliteAlert,
)
from app.models_chennai import (
    ChennaiHospital,
    ChennaiLocality,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiZone,
)
from app.routers import geography
from app.services.external_data import external_data_service
from app.services.satellite_intel import (
    fetch_copernicus_ems,
    fetch_eonet_events,
    fetch_firms_hotspots,
    fetch_gdacs_cyclones_and_floods,
    fetch_gibs_catalog,
    fetch_open_meteo_rainfall_summary,
)
from app.services.ws_manager import ws_manager

CHENNAI_CENTER_LAT = 13.0827
CHENNAI_CENTER_LNG = 80.2707

# Chennai CMA bounding box
MIN_LAT, MAX_LAT = 12.65, 13.45
MIN_LNG, MAX_LNG = 79.85, 80.45

FLOOD_SENTINEL_BASINS: List[Tuple[str, float, float]] = [
    ("Adyar River Basin (Kotturpuram)", 13.0185, 80.2412),
    ("Velachery / Pallikaranai Marsh Drain", 12.9756, 80.2215),
    ("Cooum River Estuary (Chepauk)", 13.0695, 80.2855),
]


def _in_chennai_bbox(lat: float, lng: float) -> bool:
    return MIN_LAT <= lat <= MAX_LAT and MIN_LNG <= lng <= MAX_LNG


def _parse_iso_dt(raw: Optional[str]) -> datetime.datetime:
    if not raw:
        return datetime.datetime.now(datetime.timezone.utc)
    cleaned = str(raw).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(cleaned)
    except ValueError:
        try:
            dt = datetime.datetime.strptime(cleaned[:10], "%Y-%m-%d")
        except ValueError:
            return datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _lookup_chennai_context_and_exposure(db: Session, lat: float, lng: float, radius_m: float = 2000.0) -> Dict[str, Any]:
    loc_res = geography._query_layer(
        db,
        ChennaiLocality,
        layer_name="localities",
        scope="ALL",
        near_lat=lat,
        near_lng=lng,
        radius_m=8000.0,
        include_geometry=False,
        limit=1,
    )
    zone_res = geography._query_layer(
        db,
        ChennaiZone,
        layer_name="zones",
        scope="ALL",
        near_lat=lat,
        near_lng=lng,
        radius_m=20000.0,
        include_geometry=False,
        limit=1,
    )
    sch_res = geography._query_layer(
        db,
        ChennaiSchool,
        layer_name="schools",
        scope="ALL",
        near_lat=lat,
        near_lng=lng,
        radius_m=radius_m,
        include_geometry=False,
        limit=10,
    )
    hosp_res = geography._query_layer(
        db,
        ChennaiHospital,
        layer_name="hospitals",
        scope="ALL",
        near_lat=lat,
        near_lng=lng,
        radius_m=radius_m,
        include_geometry=False,
        limit=10,
    )
    sh_res = geography._query_layer(
        db,
        ChennaiShelter,
        layer_name="shelters",
        scope="ALL",
        near_lat=lat,
        near_lng=lng,
        radius_m=radius_m,
        include_geometry=False,
        limit=10,
    )
    loc_items = loc_res.get("items") or []
    zone_items = zone_res.get("items") or []
    return {
        "locality": loc_items[0]["name"] if loc_items else "Chennai Monitoring Area",
        "zone": zone_items[0]["name"] if zone_items else None,
        "schools": sch_res.get("items") or [],
        "hospitals": hosp_res.get("items") or [],
        "shelters": sh_res.get("items") or [],
        "counts": {
            "schools": int(sch_res.get("total") or len(sch_res.get("items") or [])),
            "hospitals": int(hosp_res.get("total") or len(hosp_res.get("items") or [])),
            "shelters": int(sh_res.get("total") or len(sh_res.get("items") or [])),
        },
    }


def serialize_satellite_alert(row: SatelliteAlert) -> Dict[str, Any]:
    raw_attrs = {}
    infra = {}
    try:
        raw_attrs = json.loads(row.raw_attributes_json) if row.raw_attributes_json else {}
    except Exception:
        raw_attrs = {}
    try:
        infra = json.loads(row.nearby_infrastructure_json) if row.nearby_infrastructure_json else {}
    except Exception:
        infra = {}

    return {
        "id": row.id,
        "alert_ref": row.alert_ref,
        "source_type": row.source_type,
        "disaster_type": row.disaster_type,
        "title": row.title,
        "locality": row.locality,
        "zone": row.zone,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "satellite_source": row.satellite_source,
        "observation_timestamp": row.observation_timestamp.isoformat() if row.observation_timestamp else None,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
        "confidence": row.confidence,
        "confidence_score": row.confidence_score,
        "raw_attributes": raw_attrs,
        "nearby_infrastructure": infra,
        "verification_status": row.verification_status,
        "verified_by_badge": row.verified_by_badge,
        "officer_note": row.officer_note,
        "linked_incident_id": row.linked_incident_id,
        "is_simulated": False,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _create_alert_if_new(
    db: Session,
    *,
    dedup_key: str,
    source_type: str,
    disaster_type: str,
    title: str,
    lat: float,
    lng: float,
    satellite_source: str,
    observation_timestamp: datetime.datetime,
    confidence: str,
    confidence_score: float,
    raw_attributes: Dict[str, Any],
) -> Optional[SatelliteAlert]:
    if db.query(SatelliteAlert.id).filter(SatelliteAlert.dedup_key == dedup_key).first() is not None:
        return None

    expo = _lookup_chennai_context_and_exposure(db, lat, lng, radius_m=2000.0)
    alert_ref = f"SAT-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    row = SatelliteAlert(
        alert_ref=alert_ref,
        dedup_key=dedup_key,
        source_type=source_type,
        disaster_type=disaster_type,
        title=title,
        locality=expo["locality"],
        zone=expo["zone"],
        latitude=round(float(lat), 6),
        longitude=round(float(lng), 6),
        satellite_source=satellite_source,
        observation_timestamp=observation_timestamp,
        confidence=confidence,
        confidence_score=round(float(confidence_score), 2),
        raw_attributes_json=json.dumps(raw_attributes),
        nearby_infrastructure_json=json.dumps(
            {
                "counts": expo["counts"],
                "schools": expo["schools"][:5],
                "hospitals": expo["hospitals"][:5],
                "shelters": expo["shelters"][:5],
            }
        ),
        verification_status="UNVERIFIED",
        is_simulated=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    payload = serialize_satellite_alert(row)
    ws_manager.broadcast_from_sync("new_satellite_alert", payload, is_simulated=False)
    return row


def _confidence_to_score(conf: str) -> float:
    c = str(conf or "").strip().lower()
    if c in {"high", "h"}:
        return 0.88
    if c in {"nominal", "n", "medium", "moderate"}:
        return 0.68
    if c in {"low", "l"}:
        return 0.42
    try:
        val = float(c)
        return round(min(1.0, max(0.0, val / 100.0 if val > 1.0 else val)), 2)
    except ValueError:
        return 0.55


def scan_and_ingest_satellite_alerts(db: Session) -> Dict[str, Any]:
    """Fetch configured satellite/hydro providers, evaluate Chennai detection rules & emit deduplicated alerts."""
    created_alerts: List[Dict[str, Any]] = []
    provider_status: Dict[str, str] = {}

    # 1. NASA FIRMS Thermal Anomalies inside Chennai CMA bbox
    firms = fetch_firms_hotspots(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    provider_status["nasa_firms"] = firms.get("status", "UNAVAILABLE")
    if firms.get("status") == "AVAILABLE":
        for hs in firms.get("hotspots") or []:
            hlat = float(hs["latitude"])
            hlng = float(hs["longitude"])
            if not _in_chennai_bbox(hlat, hlng):
                continue
            obs_str = hs.get("observation_time") or ""
            obs_dt = _parse_iso_dt(obs_str)
            dkey = f"FIRMS:{round(hlat, 4)}:{round(hlng, 4)}:{obs_str}"
            conf_label = str(hs.get("confidence") or "nominal")
            row = _create_alert_if_new(
                db,
                dedup_key=dkey,
                source_type="NASA_FIRMS",
                disaster_type="Fire Thermal Anomaly",
                title=f"NASA FIRMS {hs.get('satellite', 'VIIRS')} Thermal Anomaly",
                lat=hlat,
                lng=hlng,
                satellite_source=hs.get("provider") or "NASA FIRMS (VIIRS SNPP NRT)",
                observation_timestamp=obs_dt,
                confidence=conf_label,
                confidence_score=_confidence_to_score(conf_label),
                raw_attributes={
                    "brightness_k": hs.get("brightness_k"),
                    "frp_mw": hs.get("frp_mw"),
                    "daynight": hs.get("daynight"),
                    "instrument": hs.get("instrument"),
                    "verification_required_note": "Satellite thermal detection only — not confirmed emergency until officer verifies.",
                },
            )
            if row:
                created_alerts.append(serialize_satellite_alert(row))

    # 2. Copernicus Sentinel-1 SAR / Flood Hydro Evaluation
    gibs = fetch_gibs_catalog()
    provider_status["nasa_gibs"] = gibs.get("status", "UNAVAILABLE")
    sar_layer = next(
        (l for l in (gibs.get("layers") or []) if l["id"] == "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1"),
        None,
    )
    provider_status["copernicus_sentinel1_sar"] = sar_layer.get("status", "UNAVAILABLE") if sar_layer else "UNAVAILABLE"

    cop_ems = fetch_copernicus_ems(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    provider_status["copernicus_ems"] = cop_ems.get("status", "UNAVAILABLE")
    for act in cop_ems.get("regional_india_activations") or []:
        dist_km = act.get("distance_km")
        if act.get("closed") or dist_km is None or dist_km > 150.0:
            continue
        obs_dt = _parse_iso_dt(act.get("last_update") or act.get("activation_time"))
        dkey = f"CEMS:{act.get('code')}:{obs_dt.date().isoformat()}"
        row = _create_alert_if_new(
            db,
            dedup_key=dkey,
            source_type="COPERNICUS_EMS",
            disaster_type=f"{act.get('category') or 'Flood'} Mapping Activation",
            title=f"Copernicus EMS {act.get('code')}: {act.get('name')}",
            lat=CHENNAI_CENTER_LAT,
            lng=CHENNAI_CENTER_LNG,
            satellite_source="Copernicus EMS Rapid Mapping / Sentinel-1",
            observation_timestamp=obs_dt,
            confidence="Official EMS",
            confidence_score=0.9,
            raw_attributes={
                "code": act.get("code"),
                "drm_phase": act.get("drm_phase"),
                "distance_km": dist_km,
                "source_url": act.get("source_url"),
            },
        )
        if row:
            created_alerts.append(serialize_satellite_alert(row))

    # Check Copernicus Sentinel-1 SAR + GloFAS river discharge / heavy 24h rain threshold inside Chennai basins
    rain_24h = fetch_open_meteo_rainfall_summary(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    flood_hydro = external_data_service.fetch_flood_discharge(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    discharge = flood_hydro.get("current_river_discharge_m3s") or 0.0
    rain_past = rain_24h.get("past_24h_precip_mm") or 0.0
    if sar_layer and sar_layer.get("status") == "AVAILABLE" and (float(discharge) >= 150.0 or float(rain_past) >= 50.0):
        obs_dt = _parse_iso_dt(sar_layer.get("selected_observation_date"))
        basin_name, blat, blng = FLOOD_SENTINEL_BASINS[0]
        dkey = f"S1SAR:{obs_dt.date().isoformat()}:{round(blat, 3)}:{round(blng, 3)}"
        row = _create_alert_if_new(
            db,
            dedup_key=dkey,
            source_type="COPERNICUS_SENTINEL1",
            disaster_type="Flood / Surface Water Anomaly",
            title=f"Sentinel-1 SAR Water Extent + Heavy Rain/Hydro Trigger ({basin_name})",
            lat=blat,
            lng=blng,
            satellite_source="Copernicus Sentinel-1 SAR (NASA/JPL OPERA DSWx) + GloFAS",
            observation_timestamp=obs_dt,
            confidence="MODERATE" if float(rain_past) < 80.0 else "HIGH",
            confidence_score=0.72 if float(rain_past) < 80.0 else 0.86,
            raw_attributes={
                "sar_observation_date": sar_layer.get("selected_observation_date"),
                "past_24h_precip_mm": rain_past,
                "river_discharge_m3s": discharge,
                "tile_url_template": sar_layer.get("tile_url_template"),
            },
        )
        if row:
            created_alerts.append(serialize_satellite_alert(row))

    # 3. GDACS Current Regional Floods / Cyclones & NASA EONET (< 500 km / in bbox)
    gdacs = fetch_gdacs_cyclones_and_floods(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    provider_status["gdacs"] = gdacs.get("status", "UNAVAILABLE")
    for ev in [*(gdacs.get("cyclones") or []), *(gdacs.get("floods") or [])]:
        dist_km = ev.get("distance_km")
        if not ev.get("is_current") or dist_km is None or dist_km > 500.0:
            continue
        elat = ev.get("latitude") or CHENNAI_CENTER_LAT
        elng = ev.get("longitude") or CHENNAI_CENTER_LNG
        obs_dt = _parse_iso_dt(ev.get("modified_at") or ev.get("from_date"))
        dkey = f"GDACS:{ev.get('event_type')}:{ev.get('event_id')}:{obs_dt.date().isoformat()}"
        dtype = "Cyclone Squall" if ev.get("event_type") == "TC" else "Regional Flood Alert"
        row = _create_alert_if_new(
            db,
            dedup_key=dkey,
            source_type="GDACS",
            disaster_type=dtype,
            title=f"GDACS {ev.get('alert_level') or ''} {ev.get('name')}",
            lat=float(elat),
            lng=float(elng),
            satellite_source=f"GDACS / {ev.get('source') or 'JTWC'}",
            observation_timestamp=obs_dt,
            confidence=str(ev.get("alert_level") or "MODERATE"),
            confidence_score=0.84 if str(ev.get("alert_level") or "").lower() == "red" else 0.7,
            raw_attributes={
                "severity_text": ev.get("severity_text"),
                "distance_km": dist_km,
                "report_url": ev.get("report_url"),
            },
        )
        if row:
            created_alerts.append(serialize_satellite_alert(row))

    eonet = fetch_eonet_events(CHENNAI_CENTER_LAT, CHENNAI_CENTER_LNG)
    provider_status["nasa_eonet"] = eonet.get("status", "UNAVAILABLE")
    for ev in eonet.get("events") or []:
        ev_lat = ev.get("latitude")
        ev_lng = ev.get("longitude")
        if ev_lat is None or ev_lng is None or not _in_chennai_bbox(float(ev_lat), float(ev_lng)):
            continue
        obs_dt = _parse_iso_dt(ev.get("observation_time"))
        dkey = f"EONET:{ev.get('id')}:{obs_dt.date().isoformat()}"
        row = _create_alert_if_new(
            db,
            dedup_key=dkey,
            source_type="NASA_EONET",
            disaster_type=", ".join(ev.get("categories") or ["Natural Hazard"]),
            title=f"NASA EONET: {ev.get('title')}",
            lat=float(ev_lat),
            lng=float(ev_lng),
            satellite_source="NASA EONET v3",
            observation_timestamp=obs_dt,
            confidence="Satellite Event",
            confidence_score=0.65,
            raw_attributes={"event_id": ev.get("id"), "sources": ev.get("sources"), "link": ev.get("link")},
        )
        if row:
            created_alerts.append(serialize_satellite_alert(row))

    return {
        "scanned_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "external_data_enabled": config.ENABLE_EXTERNAL_DATA,
        "provider_status": provider_status,
        "new_alerts_created": len(created_alerts),
        "created_alerts": created_alerts,
    }


def list_satellite_alerts(db: Session, status_filter: Optional[str] = None) -> Dict[str, Any]:
    q = db.query(SatelliteAlert).filter(SatelliteAlert.is_simulated.is_(False))
    if status_filter and status_filter.strip().upper() != "ALL":
        q = q.filter(SatelliteAlert.verification_status == status_filter.strip().upper())
    rows = q.order_by(SatelliteAlert.observation_timestamp.desc(), SatelliteAlert.created_at.desc()).limit(100).all()

    all_rows = db.query(SatelliteAlert).filter(SatelliteAlert.is_simulated.is_(False)).all()
    counts = {
        "total": len(all_rows),
        "unverified": sum(1 for r in all_rows if r.verification_status == "UNVERIFIED"),
        "acknowledged": sum(1 for r in all_rows if r.verification_status == "ACKNOWLEDGED"),
        "verified": sum(1 for r in all_rows if r.verification_status == "VERIFIED"),
        "dismissed": sum(1 for r in all_rows if r.verification_status == "DISMISSED"),
    }
    return {
        "alerts": [serialize_satellite_alert(r) for r in rows],
        "counts": counts,
        "providers": {
            "nasa_firms": "CONFIGURED" if config.NASA_FIRMS_MAP_KEY else "KEY_REQUIRED",
            "copernicus_sentinel1_sar": "CONNECTED (NASA/JPL OPERA via GIBS)" if config.ENABLE_EXTERNAL_DATA else "DISABLED",
            "nasa_gibs": "CONNECTED" if config.ENABLE_EXTERNAL_DATA else "DISABLED",
            "copernicus_ems": "CONNECTED" if config.ENABLE_EXTERNAL_DATA else "DISABLED",
            "gdacs": "CONNECTED" if config.ENABLE_EXTERNAL_DATA else "DISABLED",
        },
    }


def verify_satellite_alert(
    db: Session,
    alert_ref: str,
    action: str,
    officer: Operator,
    escalate_to_incident: bool = False,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    row = db.query(SatelliteAlert).filter(SatelliteAlert.alert_ref == alert_ref).first()
    if not row:
        raise ValueError(f"Satellite alert '{alert_ref}' not found.")

    act = action.strip().upper()
    mapping = {"VERIFY": "VERIFIED", "ACKNOWLEDGE": "ACKNOWLEDGED", "DISMISS": "DISMISSED"}
    if act not in mapping:
        raise ValueError("Action must be VERIFY, ACKNOWLEDGE, or DISMISS.")

    row.verification_status = mapping[act]
    row.verified_by_badge = officer.badge_number
    if note:
        row.officer_note = note.strip()

    if act == "VERIFY" and escalate_to_incident and row.linked_incident_id is None:
        inc = Incident(
            title=f"[SATELLITE VERIFIED] {row.title}",
            disaster_type=row.disaster_type,
            location=f"{row.locality or 'Chennai'} ({row.latitude:.4f}, {row.longitude:.4f})",
            latitude=row.latitude,
            longitude=row.longitude,
            zone=row.zone,
            people_affected=50,
            description=f"Verified from {row.satellite_source} ({row.alert_ref}). {row.officer_note or ''}".strip(),
            severity="HIGH",
            risk_score=int(round((row.confidence_score or 0.75) * 100)),
            status="REPORTED",
            record_origin="operational",
            is_simulated=False,
            detection_source=row.satellite_source,
            detection_confidence=row.confidence_score,
        )
        db.add(inc)
        db.flush()
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name=f"Officer ({officer.badge_number})",
                title="Satellite Alert Verified & Escalated",
                message=f"Verified {row.alert_ref} from {row.satellite_source}.",
                severity="HIGH",
            )
        )
        db.commit()
        loaded = (
            db.query(Incident)
            .options(
                selectinload(Incident.events),
                selectinload(Incident.routes),
                selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
                selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
                selectinload(Incident.risk_history),
            )
            .filter(Incident.id == inc.id)
            .first()
        )
        try:
            run_pipeline(db, loaded, auto_deploy=False, trigger="SATELLITE_VERIFIED")
        except Exception:
            db.rollback()
        row.linked_incident_id = inc.id

    db.commit()
    db.refresh(row)
    payload = serialize_satellite_alert(row)
    ws_manager.broadcast_from_sync("satellite_alert_updated", payload, is_simulated=False)
    return payload
