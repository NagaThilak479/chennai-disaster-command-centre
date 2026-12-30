"""Shared types for the six Chennai response agents."""

from __future__ import annotations

import datetime
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

AGENT_NAMES = {
    1: "Disaster Intel Agent",
    2: "Risk Scoring Agent",
    3: "Planning & Troop Assignment Agent",
    4: "Pathway Agent",
    5: "ETA Agent",
    6: "Clearance Time Agent",
}
ORCHESTRATOR_NAME = "Command Orchestrator"


@dataclass
class IncidentInput:
    """What every agent knows about the emergency, independent of the DB model."""

    hazard_text: str
    latitude: float
    longitude: float
    location: str = "Chennai"
    description: str = ""
    people_affected: int = 0
    reported_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    incident_id: Optional[int] = None
    complaint_id: Optional[int] = None
    school_id: Optional[int] = None
    blocked_roads: tuple = ()

    @classmethod
    def from_incident(cls, inc: Any, blocked_roads: tuple = ()) -> "IncidentInput":
        ts = inc.created_at or datetime.datetime.now(datetime.timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=datetime.timezone.utc)
        return cls(
            hazard_text=inc.disaster_type or "Other",
            latitude=float(inc.latitude),
            longitude=float(inc.longitude),
            location=inc.location or "Chennai",
            description=inc.description or "",
            people_affected=int(inc.people_affected or 0),
            reported_at=ts,
            incident_id=inc.id,
            blocked_roads=tuple(blocked_roads),
        )


class AgentTimer:
    def __init__(self) -> None:
        self._t0 = time.perf_counter()

    def ms(self) -> int:
        return int((time.perf_counter() - self._t0) * 1000)


def agent_result(step: int, status: str, summary: str, data: Dict[str, Any], timer: AgentTimer) -> Dict[str, Any]:
    return {
        "step": step,
        "agent": AGENT_NAMES[step],
        "status": status,  # OK | DEGRADED | FAILED
        "summary": summary,
        "elapsed_ms": timer.ms(),
        "data": data,
    }
