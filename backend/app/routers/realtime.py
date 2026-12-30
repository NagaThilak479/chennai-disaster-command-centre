from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.config import CHENNAI_DEFAULT_LAT, CHENNAI_DEFAULT_LNG
from app.database import get_db
from app.models import Incident, SensorReading
from app.schemas import (
    SensorIngestRequest,
    SensorReadingSchema,
    SensorScenarioRequest,
)
from app.services.early_warning import evaluate_early_warning
from app.services.external_data import external_data_service
from app.services.realtime_processor import realtime_processor
from app.services.sensor_simulator import SIMULATION_DISCLAIMER, sensor_simulator
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["Real-Time WebSockets, External Data & Early Warnings"])


@router.websocket("/ws/command")
async def websocket_command_center(websocket: WebSocket):
    """
    Bidirectional WebSocket channel streaming simulated sensor readings,
    incident updates, risk score changes, agent events, and resource changes.
    """
    await ws_manager.connect(websocket)
    try:
        snapshot = sensor_simulator.get_snapshot()
        snapshot["active_clients"] = ws_manager.active_count
        await ws_manager.send_personal(websocket, "telemetry_snapshot", snapshot, is_simulated=True)

        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
                if not isinstance(msg, dict):
                    raise ValueError("WebSocket message must be a JSON object.")
            except Exception:
                await ws_manager.send_personal(
                    websocket,
                    "error",
                    {"message": "Invalid JSON message format."},
                    is_simulated=False,
                )
                continue

            action = str(msg.get("action", "")).strip().lower()
            if action == "ping":
                await ws_manager.send_personal(
                    websocket,
                    "pong",
                    {"active_clients": ws_manager.active_count},
                    is_simulated=False,
                )
            elif action == "get_snapshot":
                snap = sensor_simulator.get_snapshot()
                snap["active_clients"] = ws_manager.active_count
                await ws_manager.send_personal(websocket, "telemetry_snapshot", snap, is_simulated=True)
            elif action == "set_scenario":
                scenario = str(msg.get("scenario", "")).strip().lower()
                sensor_id = msg.get("sensor_id")
                try:
                    updated = sensor_simulator.set_scenario(scenario, sensor_id=sensor_id)
                    await ws_manager.broadcast(
                        "scenario_updated",
                        {"scenario": scenario, "updated_sensors": updated},
                        is_simulated=True,
                    )
                except ValueError as exc:
                    await ws_manager.send_personal(
                        websocket,
                        "error",
                        {"message": str(exc)},
                        is_simulated=False,
                    )
            else:
                await ws_manager.send_personal(
                    websocket,
                    "error",
                    {"message": f"Unsupported action '{action}'."},
                    is_simulated=False,
                )
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


@router.websocket("/ws/complaints/{complaint_ref}/tracking")
async def websocket_complaint_tracking(
    websocket: WebSocket,
    complaint_ref: str,
    code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    Public complaint-scoped WebSocket channel for Citizen Portal live tracking.
    Streams ONLY updates for the requested complaint reference (no other complaints,
    no officer PII/credentials, and no internal notes).
    """
    from app.routers.complaints import _build_tracking_public_response, _find_complaint

    ref = complaint_ref.strip().upper()
    complaint = _find_complaint(db, ref)
    if not complaint:
        await websocket.accept()
        await websocket.close(code=4404)
        return
    if code is not None and code.strip() and code.strip().upper() != complaint.tracking_code:
        await websocket.accept()
        await websocket.close(code=4403)
        return

    await ws_manager.connect_complaint(websocket, complaint.complaint_ref)
    try:
        snapshot = _build_tracking_public_response(complaint, db).model_dump(mode="json")
        is_sim = bool(complaint.response_track and complaint.response_track.is_simulated)
        await ws_manager.send_personal(websocket, "tracking_snapshot", snapshot, is_simulated=is_sim)

        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
                if not isinstance(msg, dict):
                    continue
            except Exception:
                continue
            action = str(msg.get("action", "")).strip().lower()
            if action == "ping":
                await ws_manager.send_personal(
                    websocket,
                    "pong",
                    {"complaint_ref": complaint.complaint_ref},
                    is_simulated=False,
                )
    except WebSocketDisconnect:
        await ws_manager.disconnect_complaint(websocket, complaint.complaint_ref)
    except Exception:
        await ws_manager.disconnect_complaint(websocket, complaint.complaint_ref)


@router.get("/api/v1/realtime/status")
def get_realtime_status():
    snap = sensor_simulator.get_snapshot()
    return {
        "status": "ONLINE",
        "ws_connections": ws_manager.active_count,
        "simulation_enabled": sensor_simulator.enabled,
        "simulation_running": sensor_simulator.running,
        "interval_seconds": sensor_simulator.interval_seconds,
        "stale_nodes_count": snap.get("stale_nodes_count", 0),
        "stale_threshold_seconds": snap.get("stale_threshold_seconds", 20.0),
        "is_simulated": True,
        "data_source": "SIMULATED",
        "live_traffic_available": False,
        "disclaimer": SIMULATION_DISCLAIMER,
    }


@router.get("/api/v1/sensors/latest")
def get_latest_sensors():
    return sensor_simulator.get_snapshot()


@router.get("/api/v1/sensors/history", response_model=List[SensorReadingSchema])
def get_sensor_history(
    sensor_id: Optional[str] = Query(default=None),
    alert_level: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(SensorReading)
    if sensor_id:
        query = query.filter(SensorReading.sensor_id == sensor_id)
    if alert_level:
        query = query.filter(SensorReading.alert_level == alert_level.upper())
    return query.order_by(SensorReading.recorded_at.desc()).limit(limit).all()


@router.post("/api/v1/sensors/ingest")
def ingest_sensor_reading(payload: SensorIngestRequest, db: Session = Depends(get_db)):
    try:
        result = realtime_processor.process_sensor_reading(
            db=db,
            raw_payload=payload.model_dump(),
            force_persist=True,
            broadcast=True,
        )
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/api/v1/sensors/scenario")
def update_sensor_scenario(payload: SensorScenarioRequest, db: Session = Depends(get_db)):
    try:
        updated_ids = sensor_simulator.set_scenario(payload.scenario, sensor_id=payload.sensor_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    results: List[Dict[str, Any]] = []
    for sid in updated_ids:
        reading = sensor_simulator.nodes[sid].step()
        res = realtime_processor.process_sensor_reading(db=db, raw_payload=reading, broadcast=True)
        results.append(res)

    return {
        "scenario": payload.scenario,
        "updated_sensors": updated_ids,
        "is_simulated": True,
        "results": results,
    }


@router.post("/api/v1/sensors/tick")
def trigger_sensor_tick(db: Session = Depends(get_db)):
    readings = sensor_simulator.generate_tick()
    results = [
        realtime_processor.process_sensor_reading(db=db, raw_payload=r, broadcast=True)
        for r in readings
    ]
    return {
        "is_simulated": True,
        "data_source": "SIMULATED",
        "count": len(results),
        "results": results,
    }


@router.get("/api/v1/external/context")
def get_external_hazard_context(
    lat: float = Query(default=CHENNAI_DEFAULT_LAT, ge=-90.0, le=90.0),
    lng: float = Query(default=CHENNAI_DEFAULT_LNG, ge=-180.0, le=180.0),
):
    """Fetch public environmental & hazard telemetry (Open-Meteo Weather/Flood/Elevation + USGS Quakes)."""
    try:
        return external_data_service.get_location_context(lat, lng)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/api/v1/warnings/active")
def get_active_early_warning(
    incident_id: Optional[int] = Query(default=None),
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    db: Session = Depends(get_db),
):
    """Explainable early warning combining Chennai gauges, external weather, incident risk and Chennai history."""
    snap = sensor_simulator.get_snapshot()
    target_inc_dict: Optional[Dict[str, Any]] = None
    ml_pred: Optional[Dict[str, Any]] = None

    inc_obj = None
    if incident_id is not None:
        inc_obj = db.query(Incident).filter(Incident.id == incident_id).first()
    else:
        inc_obj = (
            db.query(Incident)
            .filter(Incident.status != "RESOLVED")
            .order_by(Incident.risk_score.desc())
            .first()
        )

    eff_lat = lat if lat is not None else (inc_obj.latitude if inc_obj else CHENNAI_DEFAULT_LAT)
    eff_lng = lng if lng is not None else (inc_obj.longitude if inc_obj else CHENNAI_DEFAULT_LNG)

    if inc_obj:
        target_inc_dict = {
            "id": inc_obj.id,
            "disaster_type": inc_obj.disaster_type,
            "location": inc_obj.location,
            "severity": inc_obj.severity,
            "risk_score": inc_obj.risk_score,
            "status": inc_obj.status,
        }
        from app.chennai.reference import history_summary, normalize_hazard, now_ist

        hz = inc_obj.hazard_code or normalize_hazard(inc_obj.disaster_type or "", inc_obj.description or "")
        ml_pred = {"chennai_history": history_summary(hz, now_ist().month), "hazard": hz}

    ext_ctx = external_data_service.get_location_context(eff_lat, eff_lng)
    return evaluate_early_warning(
        sensor_nodes=snap.get("nodes", []),
        external_context=ext_ctx,
        incident=target_inc_dict,
        ml_prediction=ml_pred,
    )
