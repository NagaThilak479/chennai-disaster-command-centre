from __future__ import annotations

import datetime
import math
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional

from app.config import (
    EARLY_WARNING_THRESHOLDS,
    ENABLE_SENSOR_SIMULATION,
    SENSOR_SIM_INTERVAL_SECONDS,
    SENSOR_STALE_SECONDS,
)

SIMULATION_DISCLAIMER = "SIMULATED SENSOR DATA — Software telemetry generator; not connected to physical IoT hardware."

_SCENARIO_BOUNDS: Dict[str, Dict[str, tuple[float, float]]] = {
    "normal": {
        "rainfall_mm_hr": (0.0, 8.0),
        "water_level_m": (0.4, 1.4),
        "temperature_c": (24.0, 33.0),
        "soil_moisture_pct": (25.0, 50.0),
        "incident_activity": (0.02, 0.25),
    },
    "warning": {
        "rainfall_mm_hr": (22.0, 45.0),
        "water_level_m": (2.1, 3.2),
        "temperature_c": (41.0, 52.0),
        "soil_moisture_pct": (66.0, 82.0),
        "incident_activity": (0.48, 0.70),
    },
    "critical": {
        "rainfall_mm_hr": (55.0, 125.0),
        "water_level_m": (3.7, 6.2),
        "temperature_c": (58.0, 88.0),
        "soil_moisture_pct": (86.0, 98.0),
        "incident_activity": (0.78, 0.98),
    },
}


def validate_sensor_reading(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate incoming or simulated sensor reading ranges and types."""
    sensor_id = str(payload.get("sensor_id", "")).strip()
    location_name = str(payload.get("location_name", "")).strip()
    if not sensor_id:
        raise ValueError("sensor_id must not be empty.")
    if not location_name:
        raise ValueError("location_name must not be empty.")

    def _num(key: str, low: float, high: float) -> float:
        raw = payload.get(key)
        if raw is None:
            raise ValueError(f"{key} is required.")
        val = float(raw)
        if not math.isfinite(val):
            raise ValueError(f"{key} must be a finite number.")
        if val < low or val > high:
            raise ValueError(f"{key} ({val}) out of valid range [{low}, {high}].")
        return round(val, 2)

    lat = _num("latitude", -90.0, 90.0)
    lng = _num("longitude", -180.0, 180.0)
    rainfall = _num("rainfall_mm_hr", 0.0, 500.0)
    water_level = _num("water_level_m", 0.0, 30.0)
    temperature = _num("temperature_c", -30.0, 150.0)
    soil_moisture = _num("soil_moisture_pct", 0.0, 100.0)
    activity = _num("incident_activity", 0.0, 1.0)

    scenario = str(payload.get("scenario", "custom")).strip().lower() or "custom"
    recorded_at = payload.get("recorded_at") or datetime.datetime.now(datetime.timezone.utc).isoformat()

    return {
        "sensor_id": sensor_id,
        "location_name": location_name,
        "latitude": lat,
        "longitude": lng,
        "incident_id": payload.get("incident_id"),
        "rainfall_mm_hr": rainfall,
        "water_level_m": water_level,
        "temperature_c": temperature,
        "soil_moisture_pct": soil_moisture,
        "incident_activity": activity,
        "scenario": scenario,
        "is_simulated": bool(payload.get("is_simulated", True)),
        "data_source": "SIMULATED" if bool(payload.get("is_simulated", True)) else "EXTERNAL_API",
        "disclaimer": SIMULATION_DISCLAIMER if bool(payload.get("is_simulated", True)) else None,
        "recorded_at": recorded_at,
    }


def classify_alert_level(reading: Dict[str, Any]) -> str:
    """Configurable threshold classifier for disaster-monitoring parameters."""
    th = EARLY_WARNING_THRESHOLDS
    if (
        reading["rainfall_mm_hr"] >= th["rainfall_critical_mm_hr"]
        or reading["water_level_m"] >= th["water_level_critical_m"]
        or reading["temperature_c"] >= th["temperature_critical_c"]
        or reading["soil_moisture_pct"] >= th["soil_moisture_critical_pct"]
        or reading["incident_activity"] >= 0.75
    ):
        return "CRITICAL"
    if (
        reading["rainfall_mm_hr"] >= th["rainfall_warning_mm_hr"]
        or reading["water_level_m"] >= th["water_level_warning_m"]
        or reading["temperature_c"] >= th["temperature_warning_c"]
        or reading["soil_moisture_pct"] >= th["soil_moisture_warning_pct"]
        or reading["incident_activity"] >= 0.45
    ):
        return "WARNING"
    return "NORMAL"


def _compute_staleness(recorded_at_iso: str, stale_after_s: float = SENSOR_STALE_SECONDS) -> Dict[str, Any]:
    try:
        dt = datetime.datetime.fromisoformat(str(recorded_at_iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        age_s = max(0.0, (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds())
    except Exception:
        age_s = 0.0
    is_stale = age_s > stale_after_s
    return {
        "age_seconds": round(age_s, 1),
        "is_stale": is_stale,
        "connection_status": "STALE" if is_stale else "ONLINE",
    }


def detect_rate_of_change_anomaly(prev: Optional[Dict[str, Any]], curr: Dict[str, Any]) -> Dict[str, Any]:
    """Flag abrupt parameter jumps across consecutive readings from the same sensor."""
    if not prev:
        return {"rate_of_change_alert": False, "rate_of_change_detail": None}
    diffs = []
    if curr["rainfall_mm_hr"] - float(prev.get("rainfall_mm_hr", 0)) >= 15.0:
        diffs.append(f"+{round(curr['rainfall_mm_hr'] - float(prev['rainfall_mm_hr']), 1)} mm/h rain surge")
    if curr["water_level_m"] - float(prev.get("water_level_m", 0)) >= 0.8:
        diffs.append(f"+{round(curr['water_level_m'] - float(prev['water_level_m']), 2)} m water rise")
    if curr["temperature_c"] - float(prev.get("temperature_c", 0)) >= 10.0:
        diffs.append(f"+{round(curr['temperature_c'] - float(prev['temperature_c']), 1)}°C heat jump")
    return {
        "rate_of_change_alert": bool(diffs),
        "rate_of_change_detail": "; ".join(diffs) if diffs else None,
    }


@dataclass
class SimulatedSensorNode:
    sensor_id: str
    location_name: str
    latitude: float
    longitude: float
    scenario: str = "normal"
    state: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.state:
            self.reset_for_scenario(self.scenario)

    def reset_for_scenario(self, scenario: str) -> None:
        if scenario not in _SCENARIO_BOUNDS:
            raise ValueError(f"Unsupported scenario '{scenario}'. Expected normal, warning, or critical.")
        self.scenario = scenario
        bounds = _SCENARIO_BOUNDS[scenario]
        self.state = {
            k: round((lo + hi) / 2.0 + random.uniform(-(hi - lo) * 0.1, (hi - lo) * 0.1), 2)
            for k, (lo, hi) in bounds.items()
        }

    def step(self) -> Dict[str, Any]:
        bounds = _SCENARIO_BOUNDS[self.scenario]
        # Advance primary drivers with smooth random walk
        r_lo, r_hi = bounds["rainfall_mm_hr"]
        self.state["rainfall_mm_hr"] = round(
            max(r_lo, min(r_hi, self.state["rainfall_mm_hr"] + random.uniform(-(r_hi - r_lo) * 0.1, (r_hi - r_lo) * 0.1))),
            2,
        )
        rain_ratio = (self.state["rainfall_mm_hr"] - r_lo) / max(1e-6, (r_hi - r_lo))

        # Hydrologically consistent coupling: water level & soil moisture track rainfall intensity trend
        w_lo, w_hi = bounds["water_level_m"]
        target_water = w_lo + rain_ratio * (w_hi - w_lo)
        self.state["water_level_m"] = round(
            max(w_lo, min(w_hi, 0.7 * self.state["water_level_m"] + 0.3 * target_water + random.uniform(-0.08, 0.08))),
            2,
        )

        s_lo, s_hi = bounds["soil_moisture_pct"]
        target_soil = s_lo + rain_ratio * (s_hi - s_lo)
        self.state["soil_moisture_pct"] = round(
            max(s_lo, min(s_hi, 0.7 * self.state["soil_moisture_pct"] + 0.3 * target_soil + random.uniform(-0.8, 0.8))),
            2,
        )

        t_lo, t_hi = bounds["temperature_c"]
        self.state["temperature_c"] = round(
            max(t_lo, min(t_hi, self.state["temperature_c"] + random.uniform(-(t_hi - t_lo) * 0.08, (t_hi - t_lo) * 0.08))),
            2,
        )

        a_lo, a_hi = bounds["incident_activity"]
        self.state["incident_activity"] = round(
            max(a_lo, min(a_hi, self.state["incident_activity"] + random.uniform(-(a_hi - a_lo) * 0.08, (a_hi - a_lo) * 0.08))),
            2,
        )

        raw = {
            "sensor_id": self.sensor_id,
            "location_name": self.location_name,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "rainfall_mm_hr": self.state["rainfall_mm_hr"],
            "water_level_m": self.state["water_level_m"],
            "temperature_c": self.state["temperature_c"],
            "soil_moisture_pct": self.state["soil_moisture_pct"],
            "incident_activity": self.state["incident_activity"],
            "scenario": self.scenario,
            "is_simulated": True,
        }
        validated = validate_sensor_reading(raw)
        validated["alert_level"] = classify_alert_level(validated)
        return validated


class SensorSimulator:
    """Configurable multi-node disaster sensor simulator with staleness & anomaly tracking."""

    def __init__(self, interval_seconds: float = SENSOR_SIM_INTERVAL_SECONDS) -> None:
        self.enabled: bool = ENABLE_SENSOR_SIMULATION
        self.interval_seconds: float = max(0.2, float(interval_seconds))
        self.running: bool = False
        # Simulated gauges at real Chennai flood hot-spots (river bridges, lakes, marshes).
        _chennai_nodes = [
            ("SIM-CHN-ADYAR-SAIDAPET", "Adyar River — Saidapet Bridge", 13.0235, 80.2265),
            ("SIM-CHN-COOUM-CHETPET", "Cooum River — Chetpet", 13.0716, 80.2415),
            ("SIM-CHN-VELACHERY-LAKE", "Velachery Lake outlet", 12.9775, 80.2195),
            ("SIM-CHN-PALLIKARANAI", "Pallikaranai Marsh", 12.9349, 80.2137),
            ("SIM-CHN-BUCKINGHAM-MYL", "Buckingham Canal — Mylapore", 13.0330, 80.2640),
        ]
        self.nodes: Dict[str, SimulatedSensorNode] = {
            sid: SimulatedSensorNode(sensor_id=sid, location_name=name, latitude=lat, longitude=lng, scenario="normal")
            for sid, name, lat, lng in _chennai_nodes
        }
        self.latest_readings: Dict[str, Dict[str, Any]] = {}
        self.recent_buffer: Deque[Dict[str, Any]] = deque(maxlen=60)

    def set_scenario(self, scenario: str, sensor_id: Optional[str] = None) -> List[str]:
        if scenario not in _SCENARIO_BOUNDS:
            raise ValueError(f"Unsupported scenario '{scenario}'.")
        updated_ids: List[str] = []
        if sensor_id:
            node = self.nodes.get(sensor_id)
            if not node:
                raise ValueError(f"Unknown sensor_id '{sensor_id}'.")
            node.reset_for_scenario(scenario)
            updated_ids.append(sensor_id)
        else:
            for sid, node in self.nodes.items():
                node.reset_for_scenario(scenario)
                updated_ids.append(sid)
        return updated_ids

    def record_latest(self, reading: Dict[str, Any]) -> Dict[str, Any]:
        prev = self.latest_readings.get(reading["sensor_id"])
        roc = detect_rate_of_change_anomaly(prev, reading)
        stale_info = _compute_staleness(reading.get("recorded_at", ""))
        enriched = {**reading, **roc, **stale_info}
        self.latest_readings[reading["sensor_id"]] = enriched
        self.recent_buffer.appendleft(enriched)
        return enriched

    def generate_tick(self) -> List[Dict[str, Any]]:
        readings: List[Dict[str, Any]] = []
        for node in self.nodes.values():
            reading = node.step()
            enriched = self.record_latest(reading)
            readings.append(enriched)
        return readings

    def get_snapshot(self) -> Dict[str, Any]:
        if not self.latest_readings:
            self.generate_tick()
        refreshed_nodes: List[Dict[str, Any]] = []
        stale_count = 0
        for item in self.latest_readings.values():
            stale_info = _compute_staleness(item.get("recorded_at", ""))
            if stale_info["is_stale"]:
                stale_count += 1
            refreshed_nodes.append({**item, **stale_info})
        return {
            "is_simulated": True,
            "data_source": "SIMULATED",
            "disclaimer": SIMULATION_DISCLAIMER,
            "simulation_enabled": self.enabled,
            "simulation_running": self.running,
            "interval_seconds": self.interval_seconds,
            "stale_threshold_seconds": SENSOR_STALE_SECONDS,
            "stale_nodes_count": stale_count,
            "nodes": refreshed_nodes,
        }


sensor_simulator = SensorSimulator()
