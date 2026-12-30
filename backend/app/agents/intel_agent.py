"""Agent 1 — Disaster Intel Agent.

Collects everything known about the emergency and its surroundings in Chennai:
  * hazard classification and escalation cues in the report text,
  * GCC zone / ward and nearest locality (Chennai GIS tables),
  * schools and colleges nearby (vulnerable population),
  * flood-prone localities, water bodies, hospitals, fire stations, relief shelters,
  * other reports nearby in the last 24 h (corroboration / clustering),
  * current rainfall: live Open-Meteo when reachable, otherwise the nearest simulated gauge,
  * Chennai's historical record for this hazard and month.
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.base import AgentTimer, IncidentInput, agent_result
from app.chennai import reference as ref
from app.config import ENABLE_EXTERNAL_DATA, logger

ESCALATION_CUES = {
    "trapped": "People reported trapped",
    "stuck": "People reported stuck",
    "children": "Children involved",
    "students": "Students involved",
    "kids": "Children involved",
    "unconscious": "Unconscious casualty reported",
    "injur": "Injuries reported",
    "bleeding": "Injuries reported",
    "spreading": "Hazard is spreading",
    "electrocut": "Electrocution risk",
    "live wire": "Live wire exposed",
    "smell": "Gas/chemical odour reported",
    "collapse": "Structural collapse",
    "crack": "Structural cracks",
    "rising": "Water level rising",
    "neck": "Deep water (neck level)",
    "waist": "Deep water (waist level)",
    "elderly": "Elderly people involved",
    "hostel": "Hostel / residential block involved",
}


def _cues(text: str) -> List[str]:
    t = (text or "").lower()
    seen: List[str] = []
    for k, label in ESCALATION_CUES.items():
        if k in t and label not in seen:
            seen.append(label)
    return seen


def _nearby_reports(db: Optional[Session], inp: IncidentInput, radius_km: float = 1.5) -> Dict[str, Any]:
    if db is None:
        return {"incidents": [], "complaints": [], "count": 0}
    from app.models import Complaint, Incident  # local import keeps agent importable without DB

    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)
    dlat = radius_km / 111.0
    out_inc, out_cmp = [], []
    try:
        incs = (
            db.query(Incident)
            .filter(Incident.status != "RESOLVED", Incident.created_at >= since,
                    Incident.latitude.between(inp.latitude - dlat, inp.latitude + dlat),
                    Incident.longitude.between(inp.longitude - dlat, inp.longitude + dlat))
            .all()
        )
        for i in incs:
            if inp.incident_id and i.id == inp.incident_id:
                continue
            d = ref.haversine_km(inp.latitude, inp.longitude, i.latitude, i.longitude)
            if d <= radius_km:
                out_inc.append({"id": i.id, "title": i.title, "type": i.disaster_type, "distance_km": round(d, 2),
                                "severity": i.severity})
        cmps = (
            db.query(Complaint)
            .filter(Complaint.submitted_at >= since, Complaint.status != "REJECTED",
                    Complaint.latitude.between(inp.latitude - dlat, inp.latitude + dlat),
                    Complaint.longitude.between(inp.longitude - dlat, inp.longitude + dlat))
            .all()
        )
        for c in cmps:
            if inp.complaint_id and c.id == inp.complaint_id:
                continue
            if c.linked_incident_id and inp.incident_id and c.linked_incident_id == inp.incident_id:
                continue
            d = ref.haversine_km(inp.latitude, inp.longitude, c.latitude, c.longitude)
            if d <= radius_km:
                out_cmp.append({"ref": c.complaint_ref, "category": c.disaster_category, "distance_km": round(d, 2)})
    except Exception as exc:
        logger.warning("Intel agent: nearby report query failed: %s", exc)
    return {"incidents": out_inc, "complaints": out_cmp, "count": len(out_inc) + len(out_cmp)}


def _rainfall(inp: IncidentInput) -> Dict[str, Any]:
    """Live rainfall first, then the nearest simulated Chennai gauge (clearly labelled)."""
    if ENABLE_EXTERNAL_DATA:
        try:
            from app.services.external_data import external_data_service

            w = external_data_service.fetch_weather(inp.latitude, inp.longitude)
            if w.get("data_status") in {"LIVE", "CACHED"}:
                return {
                    "rain_mm_hr": float(w.get("rain_mm") or w.get("precipitation_mm") or 0.0),
                    "wind_kmh": float(w.get("wind_speed_kmh") or 0.0),
                    "next_6h_peak_mm": w.get("next_6h_peak_precip_mm"),
                    "source": f"Open-Meteo ({w['data_status']})",
                    "is_simulated": False,
                }
        except Exception as exc:
            logger.info("Intel agent: live weather unavailable (%s)", exc)
    try:
        from app.services.sensor_simulator import sensor_simulator

        nodes = sensor_simulator.get_snapshot().get("nodes", [])
        if nodes:
            best = min(nodes, key=lambda n: ref.haversine_km(inp.latitude, inp.longitude, n["latitude"], n["longitude"]))
            return {
                "rain_mm_hr": float(best.get("rainfall_mm_hr") or 0.0),
                "water_level_m": best.get("water_level_m"),
                "wind_kmh": None,
                "source": f"SIMULATED gauge {best.get('location_name')}",
                "is_simulated": True,
            }
    except Exception as exc:
        logger.info("Intel agent: sensor snapshot unavailable (%s)", exc)
    return {"rain_mm_hr": 0.0, "wind_kmh": None, "source": "UNAVAILABLE", "is_simulated": True}


def _registered_school(db: Optional[Session], inp: IncidentInput) -> Optional[Dict[str, Any]]:
    """Schools onboarded in the school-safety module (with student counts) take precedence."""
    if db is None:
        return None
    try:
        from app.models import School

        rows = [db.get(School, inp.school_id)] if inp.school_id else db.query(School).all()
        best = None
        for s in rows:
            if s is None:
                continue
            d = ref.haversine_km(inp.latitude, inp.longitude, s.latitude, s.longitude)
            if (inp.school_id or d <= 0.15) and (best is None or d < best["distance_km"]):
                best = {"name": s.name, "category": "school", "distance_km": round(d, 3), "school_id": s.id,
                        "students": s.total_students, "staff": s.total_staff, "source": "REGISTERED_SCHOOL"}
        return best
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Registered school lookup failed: %s", exc)
        return None


def run_intel_agent(db: Optional[Session], inp: IncidentInput) -> Dict[str, Any]:
    timer = AgentTimer()
    hazard = ref.normalize_hazard(inp.hazard_text, inp.description)
    in_region = ref.in_chennai_region(inp.latitude, inp.longitude)
    local_ts = inp.reported_at.astimezone(ref.IST)
    degraded: List[str] = []

    gis: Dict[str, Any] = {}
    if db is not None and in_region:
        try:
            from app.services.chennai_gis_service import get_chennai_location_context

            gis = get_chennai_location_context(db, inp.latitude, inp.longitude, inp.location, radius_m=1500.0)
        except Exception as exc:
            degraded.append(f"GIS lookup failed: {exc}")

    institutions = ref.institutions_near(inp.latitude, inp.longitude, radius_km=1.0)
    at_institution = institutions[0] if institutions and institutions[0]["distance_km"] <= 0.15 else None
    registered = _registered_school(db, inp)
    if registered and (at_institution is None or registered["distance_km"] <= at_institution["distance_km"]):
        at_institution = registered
    flood_prone = ref.nearest_flood_prone(inp.latitude, inp.longitude, radius_km=2.0)
    weather = _rainfall(inp)
    if weather["source"] == "UNAVAILABLE":
        degraded.append("No rainfall signal available")

    data = {
        "hazard": hazard,
        "hazard_label": ref.HAZARDS[hazard]["label"],
        "is_water_hazard": ref.HAZARDS[hazard]["water"],
        "escalation_cues": _cues(f"{inp.hazard_text} {inp.description}"),
        "people_affected": inp.people_affected,
        "location": {
            "label": inp.location,
            "latitude": inp.latitude,
            "longitude": inp.longitude,
            "in_chennai_region": in_region,
            "zone": gis.get("zone") or (institutions[0]["zone"] if institutions else None)
                    or (flood_prone[0]["zone"] if flood_prone else None),
            "ward": gis.get("ward") or (institutions[0]["ward"] if institutions else None),
            "nearest_locality": gis.get("nearest_locality"),
        },
        "institutions_nearby": institutions[:8],
        "institutions_count_1km": len(institutions),
        "colleges_count_1km": sum(1 for i in institutions if i["category"] == "college"),
        "at_institution": at_institution,
        "flood_prone_nearby": flood_prone[:4],
        "nearest_hospitals": ref.nearest_in_layer("hospitals", inp.latitude, inp.longitude, limit=3),
        "nearest_fire_stations": ref.nearest_in_layer("fire_stations", inp.latitude, inp.longitude, limit=2, radius_km=25),
        "nearest_shelters": ref.nearest_in_layer("shelters", inp.latitude, inp.longitude, limit=3),
        "nearest_waterbodies": ref.nearest_in_layer("waterbodies", inp.latitude, inp.longitude, limit=2, radius_km=3),
        "nearby_reports": _nearby_reports(db, inp),
        "weather": weather,
        "time": {
            "reported_at_ist": local_ts.isoformat(),
            "hour_ist": local_ts.hour,
            "weekday": local_ts.weekday(),
            "school_hours": ref.is_school_hours(inp.reported_at),
            "monsoon_phase": ref.monsoon_phase(local_ts.month),
        },
        "history": ref.history_summary(hazard, local_ts.month),
        "degraded_signals": degraded,
    }

    if not in_region:
        degraded.append("Location is outside the Chennai Metropolitan Area")
    loc_bits = [b for b in (data["location"]["zone"], data["location"]["ward"]) if b]
    summary = (
        f"{data['hazard_label']} at {inp.location}"
        + (f" ({', '.join(loc_bits)})" if loc_bits else "")
        + f": {len(institutions)} school/college(s) within 1 km"
        + (f", at '{at_institution['name']}'" if at_institution else "")
        + (f", flood-prone locality '{flood_prone[0]['name']}' {flood_prone[0]['distance_km']} km away" if flood_prone else "")
        + f", {data['nearby_reports']['count']} other report(s) nearby, rain {weather['rain_mm_hr']} mm/h ({weather['source']})."
    )
    return agent_result(1, "DEGRADED" if degraded else "OK", summary, data, timer)
