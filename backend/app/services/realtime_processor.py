from __future__ import annotations

import math
import time
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session, selectinload

from app.config import SENSOR_ML_COOLDOWN_SECONDS
from app.models import (
    AgentEvent,
    Incident,
    IncidentResourceAllocation,
    IncidentTeamAssignment,
    RiskAssessmentHistory,
    SensorReading,
)
from app.schemas import IncidentSchema
from app.services.sensor_simulator import classify_alert_level, sensor_simulator, validate_sensor_reading
from app.services.ws_manager import ws_manager

_ALERT_RANK = {"NORMAL": 0, "WARNING": 1, "CRITICAL": 2}


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def record_risk_history(
    db: Session,
    incident_id: int,
    risk_score: int,
    severity: str,
    trigger_source: str,
    ml_integrated: bool,
    summary: str = "",
) -> RiskAssessmentHistory:
    entry = RiskAssessmentHistory(
        incident_id=incident_id,
        risk_score=int(risk_score),
        severity=str(severity),
        trigger_source=trigger_source,
        ml_integrated=bool(ml_integrated),
        summary=summary,
    )
    db.add(entry)
    return entry


def broadcast_incident_update(db: Session, incident_id: int, event_type: str = "incident_update") -> None:
    """Serialize incident state and push via WebSocket from sync routes or async processors."""
    incident = (
        db.query(Incident)
        .options(
            selectinload(Incident.events),
            selectinload(Incident.routes),
            selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
            selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
            selectinload(Incident.risk_history),
        )
        .filter(Incident.id == incident_id)
        .first()
    )
    if not incident:
        return
    serialized = IncidentSchema.model_validate(incident).model_dump(mode="json")
    ws_manager.broadcast_from_sync(event_type, serialized, is_simulated=False)


class RealtimeEventProcessor:
    """
    Connects validated sensor readings to selective ML/multi-agent reassessment
    while preventing redundant DB writes and avoiding expensive ML calls on routine readings.
    """

    def __init__(self, cooldown_seconds: float = SENSOR_ML_COOLDOWN_SECONDS) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._last_node_alert: Dict[str, str] = {}
        self._last_incident_ml_eval: Dict[int, Dict[str, Any]] = {}

    def reset_state(self) -> None:
        self._last_node_alert.clear()
        self._last_incident_ml_eval.clear()

    def _find_target_incident(self, db: Session, reading: Dict[str, Any]) -> Optional[Incident]:
        open_statuses = {"REPORTED", "ANALYZING", "PRIORITIZED", "ASSIGNED", "EN_ROUTE", "ARRIVED"}
        if reading.get("incident_id") is not None:
            inc = (
                db.query(Incident)
                .options(
                    selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
                    selectinload(Incident.routes),
                )
                .filter(Incident.id == reading["incident_id"])
                .first()
            )
            if inc and inc.status in open_statuses:
                return inc

        candidates = (
            db.query(Incident)
            .options(
                selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
                selectinload(Incident.routes),
            )
            .filter(Incident.status.in_(open_statuses))
            .all()
        )
        if not candidates:
            return None

        best_inc = None
        best_dist = 9999.0
        for inc in candidates:
            dist = _haversine_km(reading["latitude"], reading["longitude"], inc.latitude, inc.longitude)
            if dist <= 3.5 and dist < best_dist:
                best_dist = dist
                best_inc = inc
        return best_inc

    def _should_trigger_ml_and_agents(self, incident_id: int, alert_level: str, now_ts: float) -> tuple[bool, str]:
        if alert_level == "NORMAL":
            return False, "normal_reading_no_escalation"

        prev = self._last_incident_ml_eval.get(incident_id)
        if prev is None:
            return True, "first_elevated_alert"

        prev_rank = _ALERT_RANK.get(prev["alert_level"], 0)
        curr_rank = _ALERT_RANK.get(alert_level, 0)
        if curr_rank > prev_rank:
            return True, f"escalated_{prev['alert_level']}_to_{alert_level}"

        elapsed = now_ts - prev["ts"]
        if elapsed >= self.cooldown_seconds:
            return True, "cooldown_elapsed"

        return False, f"cooldown_active ({round(self.cooldown_seconds - elapsed, 1)}s remaining)"

    def process_sensor_reading(
        self,
        db: Session,
        raw_payload: Dict[str, Any],
        force_persist: bool = False,
        broadcast: bool = True,
    ) -> Dict[str, Any]:
        """
        Validate a sensor reading, selectively store alerts in DB, selectively trigger
        ML + multi-agent reassessment, and broadcast updates over WebSockets.
        """
        reading = validate_sensor_reading(raw_payload)
        alert_level = classify_alert_level(reading)
        reading["alert_level"] = alert_level
        sensor_simulator.record_latest(reading)

        sensor_id = reading["sensor_id"]
        prev_alert = self._last_node_alert.get(sensor_id, "NORMAL")
        self._last_node_alert[sensor_id] = alert_level

        target_inc = self._find_target_incident(db, reading) if (alert_level != "NORMAL" or force_persist) else None

        # Persist only WARNING/CRITICAL alerts, recovery transitions, or explicit forced ingest
        should_persist = force_persist or alert_level in {"WARNING", "CRITICAL"} or (prev_alert != "NORMAL" and alert_level == "NORMAL")
        persisted_id: Optional[int] = None
        if should_persist:
            db_row = SensorReading(
                sensor_id=sensor_id,
                location_name=reading["location_name"],
                latitude=reading["latitude"],
                longitude=reading["longitude"],
                incident_id=target_inc.id if target_inc else reading.get("incident_id"),
                rainfall_mm_hr=reading["rainfall_mm_hr"],
                water_level_m=reading["water_level_m"],
                temperature_c=reading["temperature_c"],
                soil_moisture_pct=reading["soil_moisture_pct"],
                incident_activity=reading["incident_activity"],
                alert_level=alert_level,
                scenario=reading["scenario"],
                is_simulated=reading["is_simulated"],
                data_source=reading["data_source"],
            )
            db.add(db_row)
            db.flush()
            persisted_id = db_row.id
            reading["id"] = persisted_id

        if broadcast:
            ws_manager.broadcast_from_sync("sensor_update", reading, is_simulated=reading["is_simulated"])

        # Selective ML + Multi-Agent Reassessment
        now_ts = time.monotonic()
        if target_inc is None:
            if should_persist:
                db.commit()
            return {
                "reading": reading,
                "persisted": should_persist,
                "ml_triggered": False,
                "agents_triggered": [],
                "reason": "no_active_incident_near_sensor" if alert_level != "NORMAL" else "normal_reading_skipped",
            }

        should_run, reason = self._should_trigger_ml_and_agents(target_inc.id, alert_level, now_ts)
        if not should_run:
            if should_persist:
                db.commit()
            return {
                "reading": reading,
                "persisted": should_persist,
                "incident_id": target_inc.id,
                "ml_triggered": False,
                "agents_triggered": [],
                "reason": reason,
            }

        # Re-run the six-agent pipeline for the nearby incident (keeps existing assignments).
        sensor_summary = (
            f"[{reading['data_source']} gauge {reading['location_name']}: alert={alert_level}, "
            f"rain={reading['rainfall_mm_hr']} mm/h, water={reading['water_level_m']} m]"
        )
        old_score = target_inc.risk_score
        if should_persist:
            db.commit()
        from app.agents.coordination_agent import run_pipeline  # local import: avoids import cycle

        try:
            report = run_pipeline(db, target_inc, trigger="SENSOR_ALERT", broadcast=broadcast)
        except Exception as exc:
            db.rollback()
            return {"reading": reading, "persisted": should_persist, "incident_id": target_inc.id,
                    "ml_triggered": False, "agents_triggered": [], "reason": f"pipeline_error: {exc}"}
        db.add(AgentEvent(incident_id=target_inc.id, agent_name="Command Orchestrator",
                          title=f"Sensor-triggered reassessment ({alert_level})",
                          message=f"{sensor_summary} → risk {old_score}→{target_inc.risk_score}/100 ({target_inc.severity}).",
                          severity="CRITICAL" if target_inc.severity == "CRITICAL" else "WARNING"))
        db.commit()
        self._last_incident_ml_eval[target_inc.id] = {"alert_level": alert_level, "ts": now_ts}
        agents_triggered = [a["agent"] for a in report["agents"]]
        if broadcast:
            ws_manager.broadcast_from_sync(
                "risk_update",
                {"incident_id": target_inc.id, "previous_risk_score": old_score, "risk_score": target_inc.risk_score,
                 "severity": target_inc.severity, "trigger_source": "SENSOR_ALERT", "sensor_id": sensor_id,
                 "alert_level": alert_level},
                is_simulated=reading["is_simulated"],
            )
        return {
            "reading": reading,
            "persisted": should_persist,
            "incident_id": target_inc.id,
            "ml_triggered": True,  # kept for API compatibility: "agents re-ran"
            "risk_score": target_inc.risk_score,
            "severity": target_inc.severity,
            "agents_triggered": agents_triggered,
            "reason": reason,
        }


realtime_processor = RealtimeEventProcessor()
