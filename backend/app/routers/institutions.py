"""Chennai schools & colleges: vulnerability ranking and six-agent "what if" previews."""

from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import IncidentInput
from app.agents.coordination_agent import run_agents
from app.chennai import reference as ref
from app.database import get_db
from app.models import Incident, Operator
from app.services.auth_service import require_officer

router = APIRouter(prefix="/api/v1/institutions", tags=["Chennai Schools & Colleges"])


def _vulnerability(inst: Dict[str, Any], open_incidents: List[Incident]) -> Dict[str, Any]:
    lat, lng = inst["latitude"], inst["longitude"]
    pts, reasons = 0, []
    fp = ref.nearest_flood_prone(lat, lng, radius_km=2.0)
    if fp:
        top = fp[0]
        p = (30 if top["hazard_level"] == "HIGH" else 18) * (1.0 if top["distance_km"] <= 1.0 else 0.5)
        pts += p
        reasons.append(f"{top['name']} flood-prone ({top['hazard_level']}) {top['distance_km']} km — flooded "
                       f"{', '.join(map(str, top['flood_event_years']))}")
    wb = ref.nearest_in_layer("waterbodies", lat, lng, limit=1, radius_km=0.5)
    if wb and wb[0]["distance_km"] <= 0.3:
        pts += 10
        reasons.append(f"water body '{wb[0]['name']}' {int(wb[0]['distance_km'] * 1000)} m away")
    fs = ref.nearest_in_layer("fire_stations", lat, lng, limit=1, radius_km=30)
    if fs:
        if fs[0]["distance_km"] > 4:
            pts += 15
            reasons.append(f"nearest fire station {fs[0]['distance_km']} km")
        elif fs[0]["distance_km"] > 2:
            pts += 8
            reasons.append(f"nearest fire station {fs[0]['distance_km']} km")
    hs = ref.nearest_in_layer("hospitals", lat, lng, limit=1, radius_km=10)
    if not hs or hs[0]["distance_km"] > 3:
        pts += 10
        reasons.append("no hospital within 3 km")
    elif hs[0]["distance_km"] > 1.5:
        pts += 5
        reasons.append(f"nearest hospital {hs[0]['distance_km']} km")
    near_inc = [i for i in open_incidents if ref.haversine_km(lat, lng, i.latitude, i.longitude) <= 1.0]
    if near_inc:
        pts += min(30, 15 * len(near_inc))
        reasons.append(f"{len(near_inc)} active incident(s) within 1 km")
    sh = ref.nearest_in_layer("shelters", lat, lng, limit=1, radius_km=5)
    score = int(min(100, round(pts)))
    return {
        **inst,
        "vulnerability_score": score,
        "vulnerability_level": "HIGH" if score >= 45 else ("MEDIUM" if score >= 20 else "LOW"),
        "reasons": reasons,
        "active_incidents_nearby": [{"id": i.id, "title": i.title, "severity": i.severity} for i in near_inc],
        "nearest_fire_station": fs[0] if fs else None,
        "nearest_hospital": hs[0] if hs else None,
        "nearest_shelter": sh[0] if sh else None,
    }


@router.get("")
def list_institutions(
    category: Optional[str] = Query(default=None, pattern="^(school|college|engineering_college|university|medical_college|polytechnic|vocational)$"),
    district: Optional[str] = Query(default=None),
    zone: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=250, ge=1, le=500),
    db: Session = Depends(get_db),
    _o: Operator = Depends(require_officer),
):
    """All mapped CMA schools & colleges ranked by static + live vulnerability (highest first)."""
    open_inc = db.query(Incident).filter(Incident.status != "RESOLVED").all()
    college_cats = {"college", "engineering_college", "university", "medical_college", "polytechnic", "vocational"}
    rows = []
    for inst in ref.institutions():
        if category == "college":
            if inst["category"] not in college_cats:
                continue
        elif category and inst["category"] != category:
            continue
        if district and district.lower() not in (inst.get("district") or "").lower():
            continue
        if zone and zone.lower() not in (inst.get("zone") or "").lower():
            continue
        if q:
            haystack = " ".join(
                str(inst.get(k) or "")
                for k in ("name", "alt_names", "district", "taluk", "locality", "zone")
            ).lower()
            if q.lower() not in haystack:
                continue
        rows.append(_vulnerability(inst, open_inc))
    rows.sort(key=lambda r: r["vulnerability_score"], reverse=True)
    return {
        "count": len(rows),
        "source": "TNGIS + UDISE+ + OpenStreetMap (ODbL) full CMA schools & colleges layer.",
        "items": rows[:limit],
    }


class PreviewRequest(BaseModel):
    geo_id: str = Field(..., min_length=3, max_length=60)
    hazard: str = Field(default="Flood", max_length=60)
    people_affected: int = Field(default=200, ge=0, le=20000)
    description: str = Field(default="", max_length=500)


@router.post("/preview")
def preview_scenario(payload: PreviewRequest, db: Session = Depends(get_db), _o: Operator = Depends(require_officer)):
    """Run all six agents for a hypothetical hazard at this school/college (nothing is saved or assigned)."""
    inst = next((i for i in ref.institutions() if i["geo_id"] == payload.geo_id), None)
    if not inst:
        raise HTTPException(status_code=404, detail="Institution not found")
    inp = IncidentInput(hazard_text=payload.hazard, latitude=inst["latitude"], longitude=inst["longitude"],
                        location=inst["name"], description=payload.description,
                        people_affected=payload.people_affected,
                        reported_at=datetime.datetime.now(datetime.timezone.utc))
    agents = run_agents(db, inp, persist=False)
    return {"institution": inst, "preview": True, "agents": agents}
