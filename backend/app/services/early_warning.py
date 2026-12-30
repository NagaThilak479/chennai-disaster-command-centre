from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from app.config import EARLY_WARNING_THRESHOLDS

_LEVEL_RANK = {"NORMAL": 0, "ADVISORY": 1, "WARNING": 2, "CRITICAL": 3}


def evaluate_early_warning(
    sensor_nodes: Optional[List[Dict[str, Any]]] = None,
    external_context: Optional[Dict[str, Any]] = None,
    incident: Optional[Dict[str, Any]] = None,
    ml_prediction: Optional[Dict[str, Any]] = None,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Explainable multi-signal Early Warning Engine combining:
    - Sensor telemetry (tagged SIMULATED or EXTERNAL_API, including stale check)
    - External environmental APIs (Open-Meteo rain & river discharge, tagged LIVE/CACHED)
    - Incident severity & Chennai historical record for this hazard/month (tagged CHENNAI_HISTORY)
    Never generates alerts without an explicit threshold breach and traceable evidence.
    """
    cfg = thresholds or EARLY_WARNING_THRESHOLDS
    rules: List[Dict[str, Any]] = []
    highest_level = "NORMAL"

    def _raise_level(lvl: str) -> None:
        nonlocal highest_level
        if _LEVEL_RANK.get(lvl, 0) > _LEVEL_RANK.get(highest_level, 0):
            highest_level = lvl

    # 1. Sensor Telemetry Inputs (explicitly marked SIMULATED when simulated)
    stale_nodes: List[str] = []
    for s in sensor_nodes or []:
        src = s.get("data_source", "SIMULATED")
        sid = s.get("sensor_id", "UNKNOWN")
        loc = s.get("location_name", "Unknown Sector")
        if s.get("connection_status") == "STALE":
            stale_nodes.append(sid)

        rain = float(s.get("rainfall_mm_hr", 0.0) or 0.0)
        water = float(s.get("water_level_m", 0.0) or 0.0)
        temp = float(s.get("temperature_c", 0.0) or 0.0)
        soil = float(s.get("soil_moisture_pct", 0.0) or 0.0)

        if rain >= cfg["rainfall_critical_mm_hr"]:
            _raise_level("CRITICAL")
            rules.append({
                "level": "CRITICAL",
                "source": src,
                "metric": "rainfall_mm_hr",
                "value": rain,
                "threshold": cfg["rainfall_critical_mm_hr"],
                "message": f"Critical rainfall intensity ({rain} mm/h >= {cfg['rainfall_critical_mm_hr']}) at {loc} ({sid}).",
            })
        elif rain >= cfg["rainfall_warning_mm_hr"]:
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": src,
                "metric": "rainfall_mm_hr",
                "value": rain,
                "threshold": cfg["rainfall_warning_mm_hr"],
                "message": f"Elevated rainfall ({rain} mm/h >= {cfg['rainfall_warning_mm_hr']}) at {loc} ({sid}).",
            })

        if water >= cfg["water_level_critical_m"]:
            _raise_level("CRITICAL")
            rules.append({
                "level": "CRITICAL",
                "source": src,
                "metric": "water_level_m",
                "value": water,
                "threshold": cfg["water_level_critical_m"],
                "message": f"Critical water level ({water} m >= {cfg['water_level_critical_m']}) at {loc} ({sid}).",
            })
        elif water >= cfg["water_level_warning_m"]:
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": src,
                "metric": "water_level_m",
                "value": water,
                "threshold": cfg["water_level_warning_m"],
                "message": f"Rising water level ({water} m >= {cfg['water_level_warning_m']}) at {loc} ({sid}).",
            })

        if temp >= cfg["temperature_critical_c"]:
            _raise_level("CRITICAL")
            rules.append({
                "level": "CRITICAL",
                "source": src,
                "metric": "temperature_c",
                "value": temp,
                "threshold": cfg["temperature_critical_c"],
                "message": f"Critical thermal spike ({temp}°C >= {cfg['temperature_critical_c']}°C) at {loc} ({sid}).",
            })
        elif temp >= cfg["temperature_warning_c"]:
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": src,
                "metric": "temperature_c",
                "value": temp,
                "threshold": cfg["temperature_warning_c"],
                "message": f"Elevated temperature ({temp}°C >= {cfg['temperature_warning_c']}°C) at {loc} ({sid}).",
            })

        if soil >= cfg["soil_moisture_critical_pct"]:
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": src,
                "metric": "soil_moisture_pct",
                "value": soil,
                "threshold": cfg["soil_moisture_critical_pct"],
                "message": f"Soil saturation ({soil}% >= {cfg['soil_moisture_critical_pct']}%) raises flash-flood/slide runoff risk at {loc}.",
            })

        if s.get("rate_of_change_alert"):
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": src,
                "metric": "rate_of_change",
                "value": s.get("rate_of_change_detail"),
                "threshold": "rapid_delta",
                "message": f"Rapid sensor anomaly at {loc} ({sid}): {s.get('rate_of_change_detail')}.",
            })

    if stale_nodes:
        _raise_level("ADVISORY")
        rules.append({
            "level": "ADVISORY",
            "source": "TELEMETRY_HEALTH",
            "metric": "stale_sensors",
            "value": stale_nodes,
            "threshold": "heartbeat_timeout",
            "message": f"Stale telemetry detected on node(s): {', '.join(stale_nodes)}.",
        })

    # 2. Real External Weather & River Discharge Inputs (LIVE / CACHED)
    if external_context:
        weather = external_context.get("weather") or {}
        if weather.get("data_status") in {"LIVE", "CACHED"}:
            ext_rain = weather.get("rain_mm")
            peak_6h = weather.get("next_6h_peak_precip_mm")
            if ext_rain is not None and float(ext_rain) >= cfg["rainfall_warning_mm_hr"]:
                lvl = "CRITICAL" if float(ext_rain) >= cfg["rainfall_critical_mm_hr"] else "WARNING"
                _raise_level(lvl)
                rules.append({
                    "level": lvl,
                    "source": weather["data_status"],
                    "metric": "external_live_rain_mm",
                    "value": ext_rain,
                    "threshold": cfg["rainfall_warning_mm_hr"],
                    "message": f"Public weather station reports {ext_rain} mm live rain ({weather['data_status']}).",
                })
            elif peak_6h is not None and float(peak_6h) >= 15.0:
                _raise_level("ADVISORY")
                rules.append({
                    "level": "ADVISORY",
                    "source": weather["data_status"],
                    "metric": "next_6h_peak_precip_mm",
                    "value": peak_6h,
                    "threshold": 15.0,
                    "message": f"Open-Meteo 6h forecast peak precipitation reaches {peak_6h} mm ({weather['data_status']}).",
                })

        flood = external_context.get("flood") or {}
        if flood.get("data_status") in {"LIVE", "CACHED"}:
            disch = flood.get("forecast_3d_max_discharge_m3s") or flood.get("current_river_discharge_m3s")
            if disch is not None and float(disch) >= cfg["river_discharge_critical_m3s"]:
                _raise_level("CRITICAL")
                rules.append({
                    "level": "CRITICAL",
                    "source": flood["data_status"],
                    "metric": "river_discharge_m3s",
                    "value": disch,
                    "threshold": cfg["river_discharge_critical_m3s"],
                    "message": f"GloFAS river discharge projection {disch} m³/s exceeds critical threshold.",
                })
            elif disch is not None and float(disch) >= cfg["river_discharge_warning_m3s"]:
                _raise_level("WARNING")
                rules.append({
                    "level": "WARNING",
                    "source": flood["data_status"],
                    "metric": "river_discharge_m3s",
                    "value": disch,
                    "threshold": cfg["river_discharge_warning_m3s"],
                    "message": f"GloFAS river discharge projection elevated at {disch} m³/s.",
                })

    # 3. Active Incident & Historical ML Input (HISTORICAL / ML)
    if incident:
        sev = (incident.get("severity") or "").upper()
        rscore = int(incident.get("risk_score") or 0)
        if sev == "CRITICAL" or rscore >= 80:
            _raise_level("CRITICAL")
            rules.append({
                "level": "CRITICAL",
                "source": "INCIDENT_OPERATIONAL",
                "metric": "risk_score",
                "value": rscore,
                "threshold": 80,
                "message": f"Active {incident.get('disaster_type')} incident at {incident.get('location')} scored {rscore}/100 ({sev}).",
            })
        elif sev == "HIGH" or rscore >= 60:
            _raise_level("WARNING")
            rules.append({
                "level": "WARNING",
                "source": "INCIDENT_OPERATIONAL",
                "metric": "risk_score",
                "value": rscore,
                "threshold": 60,
                "message": f"High-priority incident risk score {rscore}/100 at {incident.get('location')}.",
            })

    hist = (ml_prediction or {}).get("chennai_history") if ml_prediction else None
    if hist and hist.get("events_in_same_month"):
        _raise_level("ADVISORY")
        notable = hist.get("notable_events") or []
        rules.append({
            "level": "ADVISORY",
            "source": "CHENNAI_HISTORY",
            "metric": "historical_events_same_month",
            "value": hist["events_in_same_month"],
            "threshold": 1,
            "message": (f"Chennai has {hist['events_in_same_month']} recorded {ml_prediction.get('hazard', '').lower()} "
                        f"event(s) in this month historically"
                        + (f" (latest: {notable[0]['name']} {notable[0]['year']})." if notable else ".")),
        })

    if not rules:
        reason = "All monitored simulated sensors, external weather/flood checks, and active risk indices are within nominal thresholds."
        recommended_action = "Continue routine telemetry monitoring and readiness checks."
    else:
        reason = " | ".join(r["message"] for r in rules[:4])
        if highest_level == "CRITICAL":
            recommended_action = (
                "Activate immediate emergency containment, dispatch primary & medical rescue units, "
                "issue evacuation advisory, and monitor detour corridors."
            )
        elif highest_level == "WARNING":
            recommended_action = (
                "Place specialist rescue units on standby, verify access corridor clearance, and increase telemetry polling."
            )
        else:
            recommended_action = "Verify sensor heartbeat / monitor 6h forecast evolution and historical context."

    return {
        "warning_level": highest_level,
        "reason": reason,
        "triggered_rules": rules,
        "supporting_data": {
            "thresholds": cfg,
            "external_weather": (external_context or {}).get("weather"),
            "external_flood": (external_context or {}).get("flood"),
            "external_elevation": (external_context or {}).get("elevation"),
            "sensor_count": len(sensor_nodes or []),
            "stale_sensors": stale_nodes,
        },
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "recommended_action": recommended_action,
    }
