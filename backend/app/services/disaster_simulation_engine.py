"""Interactive Disaster Detection & Officer Alert Simulation Engine.

All outputs are strictly synthetic and labelled SIMULATED. Operational citizen
complaints and real incidents remain completely isolated from this sandbox.
"""

from __future__ import annotations

import datetime
import json
import math
import random
import threading
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.agents.coordination_agent import run_pipeline
from app.agents.pathway_agent import find_path
from app.agents.planning_agent import release_incident_resources
from app.chennai.reference import haversine_km
from app.models import (
    AgentEvent,
    AssemblyPoint,
    Complaint,
    ComplaintStatusHistory,
    Incident,
    IncidentResourceAllocation,
    IncidentTeamAssignment,
    Operator,
    RescueTeam,
    RouteData,
)
from app.models_chennai import (
    ChennaiFireStation,
    ChennaiGovernmentBuilding,
    ChennaiHospital,
    ChennaiIndustrialUtility,
    ChennaiLocality,
    ChennaiPoliceStation,
    ChennaiPublicGatheringVenue,
    ChennaiRoad,
    ChennaiSchool,
    ChennaiShelter,
    ChennaiTransportHub,
    ChennaiWaterbody,
)
from app.routers import geography
from app.services.realtime_processor import broadcast_incident_update
from app.services.ws_manager import ws_manager

ENGINE_DISCLAIMER = (
    "SIMULATED RULE-BASED DETECTION ENGINE — NOT A TRAINED OR VALIDATED AI MODEL. "
    "All telemetry, satellite footprints, and detections in this lab are synthetic."
)

LOCATION_PRESETS: Dict[str, Dict[str, Any]] = {
    "adyar_kotturpuram": {
        "key": "adyar_kotturpuram",
        "label": "Adyar / Kotturpuram Basin",
        "location": "Kotturpuram & Adyar Riverbank, Chennai 600085",
        "zone": "Zone XIII - ADYAR",
        "latitude": 13.0185,
        "longitude": 80.2412,
    },
    "velachery_drain": {
        "key": "velachery_drain",
        "label": "Velachery / Pallikaranai",
        "location": "Velachery Main Road & Pallikaranai Marsh Edge, Chennai 600042",
        "zone": "Zone XIV - PERUNGUDI",
        "latitude": 12.9756,
        "longitude": 80.2215,
    },
    "guindy_estate": {
        "key": "guindy_estate",
        "label": "Guindy Industrial Estate",
        "location": "Guindy Industrial Estate & Sardar Patel Rd Buffer, Chennai 600032",
        "zone": "Zone XIII - ADYAR",
        "latitude": 13.0098,
        "longitude": 80.2122,
    },
    "marina_santhome": {
        "key": "marina_santhome",
        "label": "Marina Coast & Santhome",
        "location": "Santhome Foreshore Estate & Marina Coastline, Chennai 600004",
        "zone": "Zone IX - TEYNAMPET",
        "latitude": 13.0338,
        "longitude": 80.2788,
    },
    "tnagar_usman": {
        "key": "tnagar_usman",
        "label": "T. Nagar / Mambalam",
        "location": "Mambalam Subway & Usman Road Corridor, T. Nagar, Chennai 600017",
        "zone": "Zone X - KODAMBAKKAM",
        "latitude": 13.0382,
        "longitude": 80.2286,
    },
    "ennore_creek": {
        "key": "ennore_creek",
        "label": "Ennore Industrial Coast",
        "location": "Ennore Creek & Kamarajar Port Corridor, North Chennai 600057",
        "zone": "Zone I - THIRUVOTTIYUR",
        "latitude": 13.2145,
        "longitude": 80.3230,
    },
    "ambattur_lake": {
        "key": "ambattur_lake",
        "label": "Ambattur Lake Basin",
        "location": "Ambattur Lake & Industrial Estate Buffer, Chennai 600053",
        "zone": "Zone VII - AMBATTUR",
        "latitude": 13.1143,
        "longitude": 80.1548,
    },
    "porur_chembarambakkam": {
        "key": "porur_chembarambakkam",
        "label": "Porur / Chembarambakkam",
        "location": "Mount Poonamallee Rd & Porur Lake Catchment, Chennai 600116",
        "zone": "Zone XI - VALASARAVAKKAM",
        "latitude": 13.0358,
        "longitude": 80.1575,
    },
}

SCENARIOS: Dict[str, Dict[str, Any]] = {
    "urban_flood": {
        "key": "urban_flood",
        "title": "Urban Flooding — Adyar / Kotturpuram Basin",
        "disaster_type": "Flood",
        "location_key": "adyar_kotturpuram",
        "location": "Kotturpuram & Adyar Riverbank, Chennai 600085",
        "zone": "Zone XIII - ADYAR",
        "latitude": 13.0185,
        "longitude": 80.2412,
        "seed": 202601,
        "people_affected_base": 140,
        "summary": "Heavy monsoon cloudband raises Adyar levels and inundates low-lying residential streets & schools.",
    },
    "flash_flood": {
        "key": "flash_flood",
        "title": "Flash Flood — Velachery / Pallikaranai Drain",
        "disaster_type": "Flash Flood",
        "location_key": "velachery_drain",
        "location": "Velachery Main Road & Pallikaranai Marsh Edge, Chennai 600042",
        "zone": "Zone XIV - PERUNGUDI",
        "latitude": 12.9756,
        "longitude": 80.2215,
        "seed": 202602,
        "people_affected_base": 95,
        "summary": "Sudden convective downpour overwhelms storm drains causing rapid surge inundation.",
    },
    "fire_emergency": {
        "key": "fire_emergency",
        "title": "Fire Emergency — Guindy Estate & Campus Buffer",
        "disaster_type": "Fire",
        "location_key": "guindy_estate",
        "location": "Guindy Industrial Estate & Sardar Patel Rd Buffer, Chennai 600032",
        "zone": "Zone XIII - ADYAR",
        "latitude": 13.0098,
        "longitude": 80.2122,
        "seed": 202603,
        "people_affected_base": 65,
        "summary": "Synthetic VIIRS thermal cluster intensifies with persistent FRP spikes near educational facilities.",
    },
    "cyclone_impact": {
        "key": "cyclone_impact",
        "title": "Cyclone Impact — Marina Coast & Santhome Foreshore",
        "disaster_type": "Cyclone",
        "location_key": "marina_santhome",
        "location": "Santhome Foreshore Estate & Marina Coastline, Chennai 600004",
        "zone": "Zone IX - TEYNAMPET",
        "latitude": 13.0338,
        "longitude": 80.2788,
        "seed": 202604,
        "people_affected_base": 220,
        "summary": "Severe cyclonic squall brings damaging wind gusts, coastal surge rain & road blockage exposure.",
    },
    "multi_hazard": {
        "key": "multi_hazard",
        "title": "Multi-Hazard Emergency — T. Nagar Subway & Substation",
        "disaster_type": "Multi-Hazard",
        "location_key": "tnagar_usman",
        "location": "Mambalam Subway & Usman Road Corridor, T. Nagar, Chennai 600017",
        "zone": "Zone X - KODAMBAKKAM",
        "latitude": 13.0382,
        "longitude": 80.2286,
        "seed": 202605,
        "people_affected_base": 175,
        "summary": "Combined urban waterlogging and electrical substation thermal anomaly threatening nearby hospitals.",
    },
}


def _iso(dt: datetime.datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    else:
        dt = dt.astimezone(datetime.timezone.utc)
    return dt.isoformat()


def _clock_hhmm(dt: datetime.datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.strftime("%H:%M")


def _circle_polygon(lat: float, lng: float, radius_m: float, points: int = 20, wobble_seed: int = 0) -> List[List[float]]:
    """Build deterministic non-perfect hazard GeoJSON polygon coordinates [[lng, lat], ...]."""
    rng = random.Random(wobble_seed)
    dlat = radius_m / 111320.0
    dlng = radius_m / (111320.0 * max(0.2, math.cos(math.radians(lat))))
    ring: List[List[float]] = []
    for idx in range(points):
        ang = (2.0 * math.pi * idx) / points
        scale = 0.86 + 0.26 * rng.random()
        plat = round(lat + dlat * scale * math.sin(ang), 6)
        plng = round(lng + dlng * scale * math.cos(ang), 6)
        ring.append([plng, plat])
    ring.append(ring[0])
    return ring


def _point_in_ring(lat: float, lng: float, ring_lng_lat: List[List[float]]) -> bool:
    """Ray-casting check for (lat, lng) inside GeoJSON linear ring [[lng, lat], ...]."""
    if len(ring_lng_lat) < 4:
        return False
    inside = False
    j = len(ring_lng_lat) - 1
    for i in range(len(ring_lng_lat)):
        xi, yi = ring_lng_lat[i][0], ring_lng_lat[i][1]
        xj, yj = ring_lng_lat[j][0], ring_lng_lat[j][1]
        intersect = ((yi > lat) != (yj > lat)) and (
            lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersect:
            inside = not inside
        j = i
    return inside


def _generate_step_telemetry(scenario_key: str, step: int, seed: int) -> Dict[str, Any]:
    """Deterministic progression curves from normal baseline -> warning -> disaster detection -> peak."""
    rng = random.Random(seed + step * 31)
    s = min(max(step, 0), 7)

    # Normal step 0, ramp 1, threshold crossing 2-3, escalation 4-7
    rain_curve = [4.0, 28.0, 56.0, 78.0, 94.0, 102.0, 96.0, 88.0]
    water_curve = [1.05, 1.80, 2.65, 3.35, 3.85, 4.15, 4.10, 3.95]
    wind_curve = [18.0, 44.0, 72.0, 94.0, 114.0, 122.0, 108.0, 92.0]
    temp_curve = [302.0, 326.0, 354.0, 378.0, 396.0, 405.0, 392.0, 376.0]
    frp_curve = [2.5, 14.0, 36.0, 62.0, 88.0, 95.0, 74.0, 58.0]

    jitter = lambda span: round(rng.uniform(-span, span), 2)

    if scenario_key == "urban_flood":
        rain = max(0.0, round(rain_curve[s] + jitter(2.5), 1))
        water = max(0.5, round(water_curve[s] + jitter(0.05), 2))
        prev_water = water_curve[max(0, s - 1)]
        rise = round(max(0.0, water - prev_water), 2)
        radius_m = int([180, 320, 560, 840, 1050, 1200, 1220, 1220][s])
        return {
            "rainfall_mm_hr": rain,
            "water_level_m": water,
            "water_rise_m_per_step": rise,
            "wind_speed_kmh": round(24.0 + s * 3.5, 1),
            "thermal_hotspots_count": 0,
            "max_brightness_k": 301.0,
            "max_frp_mw": 0.0,
            "persistence_steps": 0,
            "affected_radius_m": radius_m,
            "affected_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
            "inundation_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
        }

    if scenario_key == "flash_flood":
        rain = round([12.0, 68.0, 98.0, 114.0, 118.0, 92.0, 70.0, 52.0][s] + jitter(2.0), 1)
        water = round([0.95, 2.05, 3.20, 4.15, 4.45, 4.30, 3.95, 3.60][s] + jitter(0.05), 2)
        prev_water = [0.95, 2.05, 3.20, 4.15, 4.45, 4.30, 3.95, 3.60][max(0, s - 1)]
        rise = round(max(0.0, water - prev_water), 2)
        radius_m = int([150, 380, 680, 960, 1150, 1180, 1180, 1150][s])
        return {
            "rainfall_mm_hr": rain,
            "water_level_m": water,
            "water_rise_m_per_step": rise,
            "wind_speed_kmh": round(28.0 + s * 4.0, 1),
            "thermal_hotspots_count": 0,
            "max_brightness_k": 300.0,
            "max_frp_mw": 0.0,
            "persistence_steps": 0,
            "affected_radius_m": radius_m,
            "affected_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
            "inundation_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
        }

    if scenario_key == "fire_emergency":
        clusters = [0, 2, 4, 6, 8, 9, 8, 6][s]
        persist = max(0, s - 1) if clusters >= 3 else (1 if clusters >= 2 else 0)
        radius_m = int([120, 240, 410, 620, 780, 860, 860, 820][s])
        return {
            "rainfall_mm_hr": 0.0,
            "water_level_m": 0.4,
            "water_rise_m_per_step": 0.0,
            "wind_speed_kmh": round(16.0 + s * 2.2, 1),
            "thermal_hotspots_count": clusters,
            "max_brightness_k": round(temp_curve[s] + jitter(1.5), 1),
            "max_frp_mw": round(frp_curve[s] + jitter(1.5), 1),
            "persistence_steps": persist,
            "affected_radius_m": radius_m,
            "affected_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
            "inundation_area_km2": 0.0,
        }

    if scenario_key == "cyclone_impact":
        wind = round(wind_curve[s] + jitter(2.0), 1)
        rain = round([14.0, 42.0, 74.0, 96.0, 112.0, 108.0, 86.0, 64.0][s], 1)
        pressure = round(1006.0 - s * 4.5, 1)
        radius_m = int([260, 520, 820, 1150, 1450, 1550, 1550, 1450][s])
        return {
            "rainfall_mm_hr": rain,
            "water_level_m": round(1.2 + s * 0.34, 2),
            "water_rise_m_per_step": 0.34 if s > 0 else 0.0,
            "wind_speed_kmh": wind,
            "pressure_hpa": pressure,
            "thermal_hotspots_count": 0,
            "max_brightness_k": 299.0,
            "max_frp_mw": 0.0,
            "persistence_steps": 0,
            "affected_radius_m": radius_m,
            "affected_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
            "inundation_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
        }

    # multi_hazard: flooding + electrical thermal cluster
    rain = round([10.0, 38.0, 64.0, 82.0, 88.0, 76.0, 64.0, 50.0][s], 1)
    water = round([1.15, 1.95, 2.75, 3.45, 3.75, 3.80, 3.60, 3.30][s], 2)
    clusters = [0, 1, 3, 4, 5, 5, 4, 3][s]
    radius_m = int([200, 390, 640, 920, 1120, 1160, 1160, 1100][s])
    return {
        "rainfall_mm_hr": rain,
        "water_level_m": water,
        "water_rise_m_per_step": 0.7 if s in {1, 2, 3} else 0.15,
        "wind_speed_kmh": round(32.0 + s * 4.5, 1),
        "thermal_hotspots_count": clusters,
        "max_brightness_k": round([304.0, 329.0, 356.0, 372.0, 382.0, 379.0, 365.0, 352.0][s], 1),
        "max_frp_mw": round([1.0, 11.0, 32.0, 48.0, 56.0, 52.0, 42.0, 30.0][s], 1),
        "persistence_steps": max(0, s - 1) if clusters >= 3 else 0,
        "affected_radius_m": radius_m,
        "affected_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
        "inundation_area_km2": round((math.pi * (radius_m / 1000.0) ** 2), 2),
    }


def evaluate_detection_rules(
    scenario_key: str,
    telemetry: Dict[str, Any],
    impact_summary: Dict[str, Any],
    sim_clock: datetime.datetime,
) -> Dict[str, Any]:
    """Explicit deterministic rule engine — never disguised as a trained AI/ML model."""
    evidence: List[str] = []
    counts = impact_summary.get("counts") or {}
    schools_exposed = int(counts.get("schools", 0))
    hospitals_exposed = int(counts.get("hospitals", 0))
    water_lvl = float(telemetry.get("water_level_m") or 0.0)
    rain = float(telemetry.get("rainfall_mm_hr") or 0.0)
    rise = float(telemetry.get("water_rise_m_per_step") or 0.0)
    wind = float(telemetry.get("wind_speed_kmh") or 0.0)
    hotspots = int(telemetry.get("thermal_hotspots_count") or 0)
    frp = float(telemetry.get("max_frp_mw") or 0.0)
    persist = int(telemetry.get("persistence_steps") or 0)

    flood_detected = False
    fire_detected = False
    cyclone_detected = False
    confidence = 0.25
    risk_score = 18

    if scenario_key in {"urban_flood", "flash_flood", "multi_hazard"}:
        if water_lvl >= 2.5 or rain >= 50.0 or rise >= 0.75:
            flood_detected = True
            confidence = min(0.96, 0.58 + (water_lvl - 2.2) * 0.12 + (rain / 250.0))
            risk_score = min(98, int(52 + water_lvl * 10 + rain * 0.2))
            evidence.append(f"Flood rule triggered: water_level={water_lvl}m (>=2.5m), rain={rain}mm/h, rate=+{rise}m/step")
            evidence.append(f"Simulated inundation footprint {telemetry.get('inundation_area_km2')} km2 exposes {schools_exposed} schools & {hospitals_exposed} hospitals")
        elif water_lvl >= 1.7 or rain >= 25.0:
            confidence = 0.44
            risk_score = 38
            evidence.append(f"Rising gauge watch: water_level={water_lvl}m, rainfall={rain}mm/h (approaching threshold)")

    if scenario_key in {"fire_emergency", "multi_hazard"}:
        if hotspots >= 3 and (frp >= 30.0 or persist >= 1):
            fire_detected = True
            confidence = max(confidence, min(0.95, 0.60 + hotspots * 0.04 + (persist * 0.05)))
            risk_score = max(risk_score, min(96, int(54 + hotspots * 5 + frp * 0.3)))
            evidence.append(f"Thermal rule triggered: {hotspots} clustered hotspots, FRP={frp}MW, persistence={persist} step(s)")
            evidence.append(f"Thermal buffer proximity: {schools_exposed} school(s) & {counts.get('localities', 0)} residential localities within exposure radius")
        elif hotspots >= 1:
            confidence = max(confidence, 0.42)
            risk_score = max(risk_score, 36)
            evidence.append(f"Elevated simulated thermal pixels detected ({hotspots} cluster(s); awaiting persistence)")

    if scenario_key == "cyclone_impact":
        if wind >= 70.0 and rain >= 60.0:
            cyclone_detected = True
            confidence = min(0.95, 0.62 + (wind - 65.0) * 0.005)
            risk_score = min(97, int(55 + wind * 0.3 + rain * 0.12))
            evidence.append(f"Cyclone threshold crossed: wind={wind}km/h (>=70km/h), rain={rain}mm/h, exposure radius={telemetry.get('affected_radius_m')}m")
            evidence.append(f"Coastal exposure includes {schools_exposed} school(s), {hospitals_exposed} hospital(s), {counts.get('shelters', 0)} shelter(s)")
        elif wind >= 40.0:
            confidence = 0.46
            risk_score = 40
            evidence.append(f"Gale winds building: wind={wind}km/h, rainfall={rain}mm/h")

    detected = bool(flood_detected or fire_detected or cyclone_detected)

    if risk_score >= 82:
        severity = "CRITICAL"
    elif risk_score >= 62:
        severity = "HIGH"
    elif risk_score >= 38:
        severity = "MODERATE"
    else:
        severity = "LOW"

    status = "DISASTER_DETECTED" if detected else ("WARNING_WATCH" if risk_score >= 35 else "MONITORING")
    if not evidence:
        evidence.append("Baseline telemetry within normal operating bounds.")

    return {
        "detected": detected,
        "detection_status": status,
        "severity": severity,
        "risk_score": int(risk_score),
        "confidence_score": round(float(confidence), 2),
        "evidence": evidence,
        "detection_timestamp": _iso(sim_clock),
        "engine_label": "RULE_BASED_SIMULATION_ENGINE (Not a trained/validated AI model)",
        "is_simulated": True,
    }


def build_simulated_satellite_observation(
    scenario_spec: Dict[str, Any],
    telemetry: Dict[str, Any],
    sim_clock: datetime.datetime,
    step: int,
    sim_id: str,
) -> Dict[str, Any]:
    """Generate clearly labelled synthetic satellite footprint & hazard points."""
    lat = float(scenario_spec["latitude"])
    lng = float(scenario_spec["longitude"])
    scenario_key = scenario_spec["key"]

    # Footprint swath ~ 3.5 km x 2.8 km around scenario center
    footprint_ring = [
        [round(lng - 0.018, 6), round(lat - 0.014, 6)],
        [round(lng + 0.018, 6), round(lat - 0.014, 6)],
        [round(lng + 0.018, 6), round(lat + 0.014, 6)],
        [round(lng - 0.018, 6), round(lat + 0.014, 6)],
        [round(lng - 0.018, 6), round(lat - 0.014, 6)],
    ]

    rng = random.Random(int(scenario_spec["seed"]) + step * 17)
    synthetic_points: List[Dict[str, Any]] = []
    if scenario_key in {"fire_emergency", "multi_hazard"} and telemetry.get("thermal_hotspots_count", 0) > 0:
        for i in range(int(telemetry["thermal_hotspots_count"])):
            synthetic_points.append(
                {
                    "type": "SYNTHETIC_THERMAL_HOTSPOT",
                    "latitude": round(lat + rng.uniform(-0.004, 0.004), 6),
                    "longitude": round(lng + rng.uniform(-0.004, 0.004), 6),
                    "brightness_k": round(float(telemetry.get("max_brightness_k", 350.0)) - i * 3.5, 1),
                    "frp_mw": round(max(8.0, float(telemetry.get("max_frp_mw", 40.0)) - i * 4.2), 1),
                    "is_simulated": True,
                    "label": "SIMULATED DATA — Synthetic Hotspot",
                }
            )
    elif scenario_key in {"urban_flood", "flash_flood", "cyclone_impact"} and step >= 1:
        for i in range(min(6, step + 1)):
            synthetic_points.append(
                {
                    "type": "SYNTHETIC_WATER_CELL",
                    "latitude": round(lat + rng.uniform(-0.005, 0.005), 6),
                    "longitude": round(lng + rng.uniform(-0.005, 0.005), 6),
                    "backscatter_db": round(-18.5 - rng.uniform(0.5, 3.0), 1),
                    "is_simulated": True,
                    "label": "SIMULATED DATA — Synthetic Flood Extent Cell",
                }
            )

    sensor_name = (
        "SYNTHETIC VIIRS 375m Thermal Overpass (SIMULATED)"
        if scenario_key == "fire_emergency"
        else "SYNTHETIC Sentinel-1 SAR Flood Mask (SIMULATED)"
    )

    return {
        "is_simulated": True,
        "data_label": "SIMULATED DATA — NOT ACTUAL SATELLITE DETECTION",
        "simulation_id": sim_id,
        "sensor": sensor_name,
        "observation_timestamp": _iso(sim_clock),
        "freshness": "SIMULATED_OVERPASS",
        "pass_id": f"{sim_id}-PASS-{step:02d}",
        "hazard_classification": (
            "SYNTHETIC_THERMAL_ANOMALY"
            if scenario_key == "fire_emergency"
            else "SYNTHETIC_INUNDATION_CLUSTER"
            if "flood" in scenario_key
            else "SYNTHETIC_STORM_EXPOSURE"
        ),
        "footprint_polygon": footprint_ring,
        "synthetic_observations": synthetic_points,
        "metadata": {
            "seed": scenario_spec["seed"],
            "step": step,
            "simulated_resolution_m": 375 if scenario_key == "fire_emergency" else 30,
        },
    }


def assess_simulated_impact(
    db: Session,
    lat: float,
    lng: float,
    affected_ring_lng_lat: List[List[float]],
    radius_m: float = 2000.0,
) -> Dict[str, Any]:
    """Identify REAL Chennai GIS assets intersecting the synthetic polygon vs merely nearby."""
    specs = [
        ("hospitals", ChennaiHospital, 25),
        ("schools", ChennaiSchool, 30),
        ("public_gathering_venues", ChennaiPublicGatheringVenue, 20),
        ("transport_hubs", ChennaiTransportHub, 15),
        ("government_buildings", ChennaiGovernmentBuilding, 15),
        ("fire_stations", ChennaiFireStation, 12),
        ("police_stations", ChennaiPoliceStation, 15),
        ("shelters", ChennaiShelter, 15),
        ("industrial_utilities", ChennaiIndustrialUtility, 15),
        ("localities", ChennaiLocality, 20),
        ("waterbodies", ChennaiWaterbody, 15),
        ("roads", ChennaiRoad, 20),
    ]

    nearby: Dict[str, List[Dict[str, Any]]] = {}
    intersecting: Dict[str, List[Dict[str, Any]]] = {}
    counts: Dict[str, int] = {}
    intersecting_counts: Dict[str, int] = {}

    for key, model_cls, lim in specs:
        res = geography._query_layer(
            db,
            model_cls,
            layer_name=key,
            scope="ALL",
            near_lat=lat,
            near_lng=lng,
            radius_m=radius_m,
            include_geometry=(key == "roads"),
            limit=lim,
        )
        items = res.get("items") or []
        enriched: List[Dict[str, Any]] = []
        inter_list: List[Dict[str, Any]] = []
        for item in items:
            ilat = item.get("latitude")
            ilng = item.get("longitude")
            inside = bool(
                ilat is not None and ilng is not None and _point_in_ring(float(ilat), float(ilng), affected_ring_lng_lat)
            )
            entry = {**item, "intersects_polygon": inside}
            enriched.append(entry)
            if inside:
                inter_list.append(entry)

        nearby[key] = enriched
        intersecting[key] = inter_list
        counts[key] = int(res.get("total") or len(enriched))
        intersecting_counts[key] = len(inter_list)

    # Assembly points within 5 km
    ap_items: List[Dict[str, Any]] = []
    for ap in db.query(AssemblyPoint).all():
        if ap.latitude is None or ap.longitude is None:
            continue
        d_m = haversine_km(lat, lng, float(ap.latitude), float(ap.longitude)) * 1000.0
        if d_m <= max(radius_m, 5000.0):
            inside = _point_in_ring(float(ap.latitude), float(ap.longitude), affected_ring_lng_lat)
            ap_items.append(
                {
                    "id": ap.id,
                    "name": ap.name,
                    "zone_code": ap.zone_code,
                    "latitude": round(float(ap.latitude), 6),
                    "longitude": round(float(ap.longitude), 6),
                    "capacity": ap.capacity,
                    "readiness_status": ap.readiness_status,
                    "distance_m": round(d_m, 1),
                    "intersects_polygon": inside,
                }
            )
    ap_items.sort(key=lambda x: x["distance_m"])
    nearby["assembly_points"] = ap_items[:12]
    counts["assembly_points"] = len(ap_items)

    venues_all = nearby.get("public_gathering_venues") or []
    venues_inside = intersecting.get("public_gathering_venues") or []
    return {
        "radius_m": radius_m,
        "counts": counts,
        "intersecting_counts": intersecting_counts,
        "crowd_exposure_summary": {
            "total_venues_nearby": len(venues_all),
            "inside_hazard_polygon": len(venues_inside),
            "listed_capacity_known_count": sum(1 for v in venues_all if v.get("capacity") is not None),
            "note": "Listed structural capacities only when available; real-time crowd occupancy is NOT assumed.",
        },
        "nearby": nearby,
        "intersecting": intersecting,
    }


def _densify_route(coords: List[List[float]], target_points: int = 18) -> List[List[float]]:
    """Interpolate intermediate waypoints along a road route so vehicle movement steps smoothly along roads."""
    valid = [
        [round(float(p[0]), 6), round(float(p[1]), 6)]
        for p in (coords or [])
        if isinstance(p, (list, tuple)) and len(p) >= 2 and math.isfinite(float(p[0])) and math.isfinite(float(p[1]))
    ]
    if len(valid) < 2:
        return valid
    cum = [0.0]
    for idx in range(1, len(valid)):
        cum.append(cum[-1] + max(1e-5, haversine_km(valid[idx - 1][0], valid[idx - 1][1], valid[idx][0], valid[idx][1])))
    total = cum[-1]
    if total <= 0:
        return valid
    count = max(target_points, len(valid))
    out: List[List[float]] = []
    seg_idx = 0
    for step_i in range(count):
        dist = (total * step_i) / max(1, count - 1)
        while seg_idx < len(cum) - 2 and dist > cum[seg_idx + 1]:
            seg_idx += 1
        d0, d1 = cum[seg_idx], cum[seg_idx + 1]
        span = max(1e-9, d1 - d0)
        frac = max(0.0, min(1.0, (dist - d0) / span))
        p0, p1 = valid[seg_idx], valid[seg_idx + 1]
        out.append([
            round(p0[0] + (p1[0] - p0[0]) * frac, 6),
            round(p0[1] + (p1[1] - p0[1]) * frac, 6),
        ])
    return out


def _compute_bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlng = math.radians(lng2 - lng1)
    y = math.sin(dlng) * math.cos(rlat2)
    x = math.cos(rlat1) * math.sin(rlat2) - math.sin(rlat1) * math.cos(rlat2) * math.cos(dlng)
    return round((math.degrees(math.atan2(y, x)) + 360.0) % 360.0, 1)


def _severity_color(sev: str) -> str:
    s = (sev or "").upper()
    if s == "CRITICAL":
        return "#991B1B"  # Dark red
    if s == "HIGH":
        return "#DC2626"  # Red
    if s == "MODERATE":
        return "#EA580C"  # Orange
    return "#EAB308"  # Yellow


class DisasterSimulationLabManager:
    """Thread-safe controller managing reproducible simulation playback, detections & alerts."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.status: str = "IDLE"  # IDLE, RUNNING, PAUSED, COMPLETED
        self.simulation_id: Optional[str] = None
        self.scenario_key: str = "urban_flood"
        self.speed: float = 1.0
        self.step_index: int = 0
        self.max_steps: int = 7
        self.radius_m: float = 2000.0
        self.started_at_sim_clock: Optional[datetime.datetime] = None
        self.current_sim_clock: Optional[datetime.datetime] = None
        self.detected_sim_clock: Optional[datetime.datetime] = None
        self.alert_emitted: bool = False
        self.created_incident_id: Optional[int] = None
        self.timeline: List[Dict[str, Any]] = []
        self.last_telemetry: Optional[Dict[str, Any]] = None
        self.last_detection: Optional[Dict[str, Any]] = None
        self.last_satellite_obs: Optional[Dict[str, Any]] = None
        self.last_affected_polygon: Optional[List[List[float]]] = None
        self.last_impact: Optional[Dict[str, Any]] = None
        self.total_detections: int = 0
        self.detection_durations_min: List[float] = []
        self.simulated_vehicle: Optional[Dict[str, Any]] = None
        self.active_scenario_spec: Optional[Dict[str, Any]] = None
        self.resolved_incident_ids: set[int] = set()
        self.resolved_simulation_ids: set[str] = set()
        self.resolved_at_iso: Optional[str] = None
        self.last_start_params: Dict[str, Any] = {
            "scenario_key": "urban_flood",
            "speed": 1.0,
            "radius_m": 2000.0,
            "location_key": None,
            "location_name": None,
            "latitude": None,
            "longitude": None,
        }

    def _get_active_spec(self) -> Dict[str, Any]:
        if self.active_scenario_spec:
            return self.active_scenario_spec
        return SCENARIOS.get(self.scenario_key, SCENARIOS["urban_flood"])

    def _append_timeline(self, sim_clock: datetime.datetime, label: str, detail: str, tone: str = "info") -> None:
        self.timeline.append(
            {
                "id": f"ev-{len(self.timeline) + 1}",
                "sim_time_hhmm": _clock_hhmm(sim_clock),
                "sim_timestamp": _iso(sim_clock),
                "label": label,
                "detail": detail,
                "tone": tone,
                "is_simulated": True,
            }
        )

    def start(
        self,
        db: Session,
        scenario_key: str = "urban_flood",
        speed: float = 1.0,
        radius_m: float = 2000.0,
        location_key: Optional[str] = None,
        location_name: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> Dict[str, Any]:
        if scenario_key not in SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario_key}'. Choose one of {list(SCENARIOS)}.")
        base_spec = dict(SCENARIOS[scenario_key])
        if location_key and location_key in LOCATION_PRESETS:
            lp = LOCATION_PRESETS[location_key]
            base_spec["location_key"] = lp["key"]
            base_spec["location"] = lp["location"]
            base_spec["zone"] = lp["zone"]
            base_spec["latitude"] = lp["latitude"]
            base_spec["longitude"] = lp["longitude"]
            base_spec["title"] = f"{base_spec['disaster_type']} Demo — {lp['label']}"
        elif latitude is not None and longitude is not None:
            lat_f, lng_f = float(latitude), float(longitude)
            if not (math.isfinite(lat_f) and math.isfinite(lng_f) and -90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
                raise ValueError("Invalid simulation coordinates.")
            base_spec["location_key"] = "custom"
            base_spec["latitude"] = round(lat_f, 6)
            base_spec["longitude"] = round(lng_f, 6)
            if location_name:
                base_spec["location"] = location_name.strip()[:200]
                base_spec["title"] = f"{base_spec['disaster_type']} Demo — {base_spec['location']}"

        with self._lock:
            now_clock = datetime.datetime.now(datetime.timezone.utc).replace(second=0, microsecond=0)
            self.simulation_id = f"SIM-{now_clock.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            self.scenario_key = scenario_key
            self.active_scenario_spec = base_spec
            self.last_start_params = {
                "scenario_key": scenario_key,
                "speed": speed,
                "radius_m": radius_m,
                "location_key": location_key,
                "location_name": location_name,
                "latitude": latitude,
                "longitude": longitude,
            }
            self.speed = max(0.5, min(float(speed), 10.0))
            self.radius_m = max(500.0, min(float(radius_m), 5000.0))
            self.step_index = 0
            self.status = "RUNNING"
            self.started_at_sim_clock = now_clock
            self.current_sim_clock = now_clock
            self.detected_sim_clock = None
            self.alert_emitted = False
            self.created_incident_id = None
            self.simulated_vehicle = None
            self.resolved_at_iso = None
            self.timeline = []
            self._append_timeline(now_clock, "Scenario started", f"{base_spec['title']} (seed={base_spec['seed']})", "info")

        self._evaluate_step(db, step=0)
        return self.get_state(db)

    def replay(self, db: Session, speed: Optional[float] = None) -> Dict[str, Any]:
        """Clear previous simulation records and deterministically replay the active/last scenario."""
        with self._lock:
            params = dict(self.last_start_params)
        self.reset(db)
        if speed is not None:
            params["speed"] = speed
        return self.start(db, **params)

    def pause(self, db: Session) -> Dict[str, Any]:
        with self._lock:
            if self.status == "RUNNING":
                self.status = "PAUSED"
                if self.current_sim_clock:
                    self._append_timeline(self.current_sim_clock, "Simulation paused", "Paused by command operator", "neutral")
        return self.get_state(db)

    def resume(self, db: Session, speed: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            if self.status == "PAUSED":
                if speed is not None:
                    self.speed = max(0.5, min(float(speed), 10.0))
                self.status = "RUNNING"
                if self.current_sim_clock:
                    self._append_timeline(self.current_sim_clock, "Simulation resumed", f"Playback speed {self.speed}x", "info")
        return self.get_state(db)

    def stop(self, db: Session) -> Dict[str, Any]:
        with self._lock:
            if self.status in {"RUNNING", "PAUSED"}:
                self.status = "STOPPED"
                if self.current_sim_clock:
                    self._append_timeline(self.current_sim_clock, "Simulation stopped", "Playback halted by operator (records retained for review)", "neutral")
        return self.get_state(db)

    def set_speed(self, db: Session, speed: float) -> Dict[str, Any]:
        with self._lock:
            self.speed = max(0.5, min(float(speed), 10.0))
        return self.get_state(db)

    def _advance_vehicle_tick(self, db: Session, sim_clock: datetime.datetime, delta_progress: float = 0.16) -> bool:
        """Advance DEMO response vehicle along its dense road route and broadcast live coordinates & ETA."""
        with self._lock:
            veh = self.simulated_vehicle
            if (
                not veh
                or self.status in {"RESOLVED", "STOPPED"}
                or (self.simulation_id and self.simulation_id in self.resolved_simulation_ids)
                or veh.get("tracking_status") not in {"EN_ROUTE", "APPROACHING"}
            ):
                return False
            route_pts = veh.get("route_coordinates") or []
            if len(route_pts) < 2:
                return False

            prev_lat = float(veh["current_latitude"])
            prev_lng = float(veh["current_longitude"])
            next_prog = min(1.0, float(veh.get("progress") or 0.0) + delta_progress)
            idx = min(len(route_pts) - 1, int(round(next_prog * (len(route_pts) - 1))))
            new_lat, new_lng = float(route_pts[idx][0]), float(route_pts[idx][1])
            heading = (
                _compute_bearing_deg(prev_lat, prev_lng, new_lat, new_lng)
                if abs(new_lat - prev_lat) > 1e-6 or abs(new_lng - prev_lng) > 1e-6
                else float(veh.get("heading_deg") or 0.0)
            )
            total_km = float(veh.get("total_distance_km") or 1.0)
            rem_km = 0.0 if next_prog >= 1.0 else round(max(0.05, total_km * (1.0 - next_prog)), 2)
            eta_min = 0 if next_prog >= 1.0 else max(1, int(round((rem_km / 28.0) * 60.0)))
            new_status = "ARRIVED" if next_prog >= 1.0 else ("APPROACHING" if next_prog >= 0.78 else "EN_ROUTE")

            veh["progress"] = round(next_prog, 3)
            veh["waypoint_index"] = idx
            veh["current_latitude"] = round(new_lat, 6)
            veh["current_longitude"] = round(new_lng, 6)
            veh["heading_deg"] = heading
            veh["remaining_distance_km"] = rem_km
            veh["eta_minutes"] = eta_min
            veh["speed_kmh"] = 0.0 if next_prog >= 1.0 else 28.0
            veh["tracking_status"] = new_status
            veh["last_updated_sim_clock"] = _iso(sim_clock)
            inc_id = veh.get("incident_id")
            if new_status == "ARRIVED":
                self._append_timeline(
                    sim_clock,
                    "Response vehicle arrived at scene (SIMULATED)",
                    f"{veh['unit_name']} reached destination • 0.0 km remaining",
                    "safe",
                )
            elif new_status == "APPROACHING" and eta_min <= 2:
                self._append_timeline(
                    sim_clock,
                    "Response vehicle approaching incident (SIMULATED)",
                    f"{veh['unit_name']} {rem_km} km away • ETA {eta_min} min",
                    "info",
                )
            veh_snapshot = {**veh}

        # Persist updated ETA & arrival onto the simulated Incident without touching operational/citizen GPS
        if inc_id:
            inc = (
                db.query(Incident)
                .options(selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team))
                .filter(Incident.id == inc_id)
                .first()
            )
            if inc and inc.status != "RESOLVED":
                inc.eta_minutes = veh_snapshot["eta_minutes"]
                if veh_snapshot["tracking_status"] == "ARRIVED":
                    inc.status = "ARRIVED"
                    for ta in inc.team_assignments:
                        ta.status = "ON_SCENE"
                        if ta.team:
                            ta.team.status = "ON_SCENE"
                elif inc.status in {"ASSIGNED", "PRIORITIZED", "REPORTED"}:
                    inc.status = "EN_ROUTE"
                db.commit()
                broadcast_incident_update(db, inc.id)

        ws_manager.broadcast_from_sync(
            "simulation_vehicle_update",
            {
                "simulation_id": veh_snapshot["simulation_id"],
                "incident_id": inc_id,
                "vehicle": veh_snapshot,
                "current_sim_clock": _iso(sim_clock),
            },
            is_simulated=True,
        )
        return True

    def advance_vehicle_step(self, db: Session) -> Dict[str, Any]:
        with self._lock:
            if not self.simulation_id:
                raise ValueError("No simulation active.")
            if self.status in {"RESOLVED", "STOPPED"} or self.simulation_id in self.resolved_simulation_ids:
                return self.get_state(db)
            if not self.simulated_vehicle:
                raise ValueError("No simulated response vehicle dispatched yet.")
            sim_clock = (self.current_sim_clock or datetime.datetime.now(datetime.timezone.utc)) + datetime.timedelta(minutes=1)
            self.current_sim_clock = sim_clock
        self._advance_vehicle_tick(db, sim_clock)
        ws_manager.broadcast_from_sync("simulation_tick", self.get_snapshot_lightweight(db), is_simulated=True)
        return self.get_state(db)

    def step_forward(self, db: Session) -> Dict[str, Any]:
        early_return = False
        with self._lock:
            if not self.simulation_id:
                raise ValueError("No simulation started yet.")
            if self.status in {"RESOLVED", "STOPPED"} or self.simulation_id in self.resolved_simulation_ids:
                early_return = True
            elif self.created_incident_id and self.created_incident_id in self.resolved_incident_ids:
                self.status = "RESOLVED"
                early_return = True
            else:
                hazard_done = self.step_index >= self.max_steps
                vehicle_active = bool(self.simulated_vehicle and self.simulated_vehicle.get("tracking_status") in {"EN_ROUTE", "APPROACHING"})
                if hazard_done and not vehicle_active:
                    self.status = "COMPLETED"
                    early_return = True
                else:
                    next_clock = (self.current_sim_clock or self.started_at_sim_clock or datetime.datetime.now(datetime.timezone.utc)) + datetime.timedelta(minutes=1)
                    self.current_sim_clock = next_clock
                    if not hazard_done:
                        self.step_index += 1
                    next_step = self.step_index
        if early_return:
            return self.get_state(db)

        if not hazard_done:
            self._evaluate_step(db, step=next_step)
        if vehicle_active:
            self._advance_vehicle_tick(db, next_clock)
            ws_manager.broadcast_from_sync("simulation_tick", self.get_snapshot_lightweight(db), is_simulated=True)

        with self._lock:
            if self.status in {"RESOLVED", "STOPPED"} or self.simulation_id in self.resolved_simulation_ids:
                return self.get_state(db)
            veh_done = not (self.simulated_vehicle and self.simulated_vehicle.get("tracking_status") in {"EN_ROUTE", "APPROACHING"})
            if next_step >= self.max_steps and veh_done and self.status == "RUNNING":
                self.status = "COMPLETED"
                if self.current_sim_clock:
                    self._append_timeline(self.current_sim_clock, "Scenario peak progression reached", "Awaiting resolution / reset", "safe")
        return self.get_state(db)

    def _evaluate_step(self, db: Session, step: int) -> None:
        with self._lock:
            if self.status in {"RESOLVED", "STOPPED"} or (self.simulation_id and self.simulation_id in self.resolved_simulation_ids):
                return
            spec = self._get_active_spec()
            sim_id = self.simulation_id or "SIM-UNSET"
            sim_clock = self.current_sim_clock or datetime.datetime.now(datetime.timezone.utc)
            radius_m = self.radius_m
            already_alerted = self.alert_emitted
            inc_id = self.created_incident_id

        telemetry = _generate_step_telemetry(spec["key"], step, spec["seed"])
        ring = _circle_polygon(
            spec["latitude"],
            spec["longitude"],
            radius_m=float(telemetry["affected_radius_m"]),
            points=20,
            wobble_seed=spec["seed"] + step,
        )
        impact = assess_simulated_impact(db, spec["latitude"], spec["longitude"], ring, radius_m=radius_m)
        detection = evaluate_detection_rules(spec["key"], telemetry, impact, sim_clock)
        sat_obs = build_simulated_satellite_observation(spec, telemetry, sim_clock, step, sim_id)

        # Narrative timeline milestones derived dynamically from telemetry deltas + clock
        with self._lock:
            if step == 1:
                if "flood" in spec["key"] or spec["key"] == "multi_hazard":
                    self._append_timeline(
                        sim_clock,
                        "Rainfall increased",
                        f"Rainfall {telemetry['rainfall_mm_hr']} mm/h • water level {telemetry['water_level_m']} m",
                        "warning",
                    )
                elif spec["key"] == "fire_emergency":
                    self._append_timeline(
                        sim_clock,
                        "Thermal anomalies detected",
                        f"{telemetry['thermal_hotspots_count']} hotspot pixels • max {telemetry['max_brightness_k']} K",
                        "warning",
                    )
                else:
                    self._append_timeline(
                        sim_clock,
                        "Squall winds strengthening",
                        f"Winds {telemetry['wind_speed_kmh']} km/h • rain {telemetry['rainfall_mm_hr']} mm/h",
                        "warning",
                    )

            if step >= 1 and not detection["detected"] and detection["detection_status"] == "WARNING_WATCH":
                self._append_timeline(
                    sim_clock,
                    "Satellite observation simulated",
                    f"{sat_obs['sensor']} ({sat_obs['pass_id']})",
                    "info",
                )

        # Trigger automatic incident + officer alert ONCE per simulation run when threshold crosses
        if detection["detected"] and not already_alerted:
            with self._lock:
                self._append_timeline(
                    sim_clock,
                    "Threshold crossed & satellite pass simulated",
                    detection["evidence"][0],
                    "warning",
                )
                self._append_timeline(
                    sim_clock,
                    f"{spec['disaster_type']} detected (SIMULATED)",
                    f"Severity {detection['severity']} • confidence {int(detection['confidence_score'] * 100)}%",
                    "danger",
                )
                self.detected_sim_clock = sim_clock
                if self.started_at_sim_clock:
                    diff_min = max(0.5, (sim_clock - self.started_at_sim_clock).total_seconds() / 60.0)
                    self.detection_durations_min.append(round(diff_min, 2))
                self.total_detections += 1

            created_id = self._emit_simulated_incident_and_alert(
                db=db,
                sim_id=sim_id,
                spec=spec,
                sim_clock=sim_clock,
                telemetry=telemetry,
                detection=detection,
                sat_obs=sat_obs,
                ring=ring,
                impact=impact,
            )
            with self._lock:
                self.alert_emitted = True
                self.created_incident_id = created_id
                self._append_timeline(
                    sim_clock,
                    "Officer alert generated",
                    f"Simulated Incident #{created_id} pushed to Officer Portal & WebSocket hub",
                    "danger",
                )
        elif detection["detected"] and already_alerted and inc_id:
            # Update expanding polygon, risk & telemetry on existing simulated incident cleanly
            inc = db.query(Incident).filter(Incident.id == inc_id).first()
            if inc and inc.status != "RESOLVED":
                inc.severity = detection["severity"]
                inc.risk_score = detection["risk_score"]
                inc.detection_confidence = detection["confidence_score"]
                inc.affected_polygon_json = json.dumps({"type": "Polygon", "coordinates": [ring], "hazard_color": _severity_color(detection["severity"])})
                inc.detection_evidence_json = json.dumps(
                    {
                        "is_simulated": True,
                        "simulation_id": sim_id,
                        "telemetry": telemetry,
                        "detection": detection,
                        "satellite_observation": sat_obs,
                        "impact_counts": impact["counts"],
                        "intersecting_counts": impact["intersecting_counts"],
                    }
                )
                db.commit()
                broadcast_incident_update(db, inc.id)

        with self._lock:
            self.last_telemetry = telemetry
            self.last_detection = detection
            self.last_satellite_obs = sat_obs
            self.last_affected_polygon = ring
            self.last_impact = impact

        ws_manager.broadcast_from_sync("simulation_tick", self.get_snapshot_lightweight(db), is_simulated=True)

    def _emit_simulated_incident_and_alert(
        self,
        *,
        db: Session,
        sim_id: str,
        spec: Dict[str, Any],
        sim_clock: datetime.datetime,
        telemetry: Dict[str, Any],
        detection: Dict[str, Any],
        sat_obs: Dict[str, Any],
        ring: List[List[float]],
        impact: Dict[str, Any],
    ) -> int:
        # Strict duplicate-alert prevention by simulation_id
        existing = db.query(Incident).filter(Incident.simulation_id == sim_id).first()
        if existing:
            return existing.id

        polygon_payload = {
            "type": "Polygon",
            "coordinates": [ring],
            "hazard_color": _severity_color(detection["severity"]),
            "radius_m": telemetry["affected_radius_m"],
        }
        evidence_payload = {
            "is_simulated": True,
            "simulation_id": sim_id,
            "scenario_type": spec["key"],
            "engine_label": detection["engine_label"],
            "telemetry": telemetry,
            "detection": detection,
            "satellite_observation": sat_obs,
            "impact_counts": impact["counts"],
            "intersecting_counts": impact["intersecting_counts"],
            "nearby_highlights": {
                "schools": [s["name"] for s in (impact["nearby"].get("schools") or [])[:5]],
                "hospitals": [h["name"] for h in (impact["nearby"].get("hospitals") or [])[:5]],
                "shelters": [sh["name"] for sh in (impact["nearby"].get("shelters") or [])[:5]],
                "fire_stations": [fs["name"] for fs in (impact["nearby"].get("fire_stations") or [])[:5]],
            },
        }

        inc = Incident(
            title=f"[SIMULATED] {spec['title']}",
            disaster_type=spec["disaster_type"],
            location=spec["location"],
            latitude=spec["latitude"],
            longitude=spec["longitude"],
            zone=spec["zone"],
            people_affected=spec["people_affected_base"],
            description=f"[SIMULATED DETECTION — {sim_id}] {spec['summary']} {' | '.join(detection['evidence'])}",
            severity=detection["severity"],
            risk_score=detection["risk_score"],
            risk_factors=json.dumps(detection["evidence"]),
            status="REPORTED",
            record_origin="simulated_detection",
            is_simulated=True,
            simulation_id=sim_id,
            scenario_type=spec["key"],
            simulated_timestamp=sim_clock,
            detection_source="RULE_BASED_SIMULATION_ENGINE",
            detection_confidence=detection["confidence_score"],
            affected_polygon_json=json.dumps(polygon_payload),
            detection_evidence_json=json.dumps(evidence_payload),
        )
        db.add(inc)
        db.flush()
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name="Simulated Detection Engine",
                title=f"[SIMULATED] {spec['disaster_type']} Threshold Crossed",
                message=f"Sim {sim_id}: {detection['evidence'][0]} (Confidence {int(detection['confidence_score']*100)}%)",
                severity=detection["severity"],
            )
        )
        db.commit()

        # Run 6-agent pipeline WITHOUT auto-deploying teams so officer performs acknowledge/assign/dispatch!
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
            run_pipeline(db, loaded, auto_deploy=False, trigger="SIMULATED_DETECTION")
        except Exception:
            # Never fail alert creation if pipeline routing degrades
            db.rollback()

        alert_payload = {
            "incident_id": inc.id,
            "simulation_id": sim_id,
            "scenario_type": spec["key"],
            "is_simulated": True,
            "title": inc.title,
            "disaster_type": inc.disaster_type,
            "severity": detection["severity"],
            "confidence_score": detection["confidence_score"],
            "latitude": inc.latitude,
            "longitude": inc.longitude,
            "location": inc.location,
            "zone": inc.zone,
            "detection_timestamp": detection["detection_timestamp"],
            "evidence": detection["evidence"],
            "telemetry": telemetry,
            "affected_polygon": polygon_payload,
            "impact_counts": impact["counts"],
            "intersecting_counts": impact["intersecting_counts"],
            "nearby_highlights": evidence_payload["nearby_highlights"],
        }
        broadcast_incident_update(db, inc.id)
        ws_manager.broadcast_from_sync("simulation_alert", alert_payload, is_simulated=True)
        return inc.id

    def acknowledge_incident(self, db: Session, incident_id: int, officer: Operator) -> Dict[str, Any]:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc or not inc.is_simulated:
            raise ValueError(f"Simulated Incident #{incident_id} not found.")
        now = datetime.datetime.now(datetime.timezone.utc)
        inc.acknowledged_at = now
        inc.acknowledged_by = officer.badge_number
        if inc.status in {"REPORTED", "ANALYZING"}:
            inc.status = "PRIORITIZED"
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name=f"Officer ({officer.badge_number})",
                title="[SIMULATED] Alert Acknowledged",
                message=f"Officer {officer.name} acknowledged simulated alert {inc.simulation_id}.",
                severity="INFO",
            )
        )
        db.commit()
        with self._lock:
            sim_clk = self.current_sim_clock or now
            if self.simulation_id == inc.simulation_id:
                self._append_timeline(
                    sim_clk,
                    "Officer acknowledged incident",
                    f"{officer.name} ({officer.badge_number}) acknowledged #{inc.id}",
                    "safe",
                )
        broadcast_incident_update(db, inc.id)
        return self.get_state(db)

    def verify_incident(self, db: Session, incident_id: int, officer: Operator) -> Dict[str, Any]:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc or not inc.is_simulated:
            raise ValueError(f"Simulated Incident #{incident_id} not found.")
        now = datetime.datetime.now(datetime.timezone.utc)
        inc.acknowledged_at = inc.acknowledged_at or now
        inc.acknowledged_by = inc.acknowledged_by or officer.badge_number
        if inc.status in {"REPORTED", "ANALYZING"}:
            inc.status = "PRIORITIZED"
        try:
            ev = json.loads(inc.detection_evidence_json) if inc.detection_evidence_json else {}
        except Exception:
            ev = {}
        ev["verified_by_badge"] = officer.badge_number
        ev["verified_at"] = _iso(now)
        inc.detection_evidence_json = json.dumps(ev)
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name=f"Officer ({officer.badge_number})",
                title="[SIMULATED] Detection Verified",
                message=f"Officer {officer.name} verified simulated flood/hazard detection rules & exposure.",
                severity="INFO",
            )
        )
        db.commit()
        with self._lock:
            sim_clk = self.current_sim_clock or now
            if self.simulation_id == inc.simulation_id:
                self._append_timeline(
                    sim_clk,
                    "Detection verified by officer",
                    f"{officer.name} ({officer.badge_number}) verified detection #{inc.id}",
                    "safe",
                )
        broadcast_incident_update(db, inc.id)
        return self.get_state(db)

    def assign_team_simulated(self, db: Session, incident_id: int, team_id: Optional[int], officer: Operator) -> Dict[str, Any]:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc or not inc.is_simulated:
            raise ValueError(f"Simulated Incident #{incident_id} not found.")
        if team_id is not None:
            team = db.query(RescueTeam).filter(RescueTeam.id == team_id).first()
        else:
            team = db.query(RescueTeam).filter(RescueTeam.status == "AVAILABLE").first() or db.query(RescueTeam).first()
        if not team:
            raise ValueError("No rescue team available to assign.")

        route_info = find_path(
            start=(float(team.latitude or 13.0827), float(team.longitude or 80.2707)),
            end=(float(inc.latitude), float(inc.longitude)),
        )
        raw_coords = route_info.get("coordinates") or [
            [float(team.latitude or 13.0827), float(team.longitude or 80.2707)],
            [float(inc.latitude), float(inc.longitude)],
        ]
        dense_coords = _densify_route(raw_coords, target_points=18)
        dist_km = round(float(route_info.get("distance_km") or haversine_km(team.latitude or 13.0827, team.longitude or 80.2707, inc.latitude, inc.longitude) or 2.0), 2)
        eta_min = max(1, int(round((dist_km / 28.0) * 60.0)))
        road_name = (route_info.get("road_names") or ["Chennai Arterial Corridor"])[0]

        existing = (
            db.query(IncidentTeamAssignment)
            .filter(IncidentTeamAssignment.incident_id == inc.id, IncidentTeamAssignment.team_id == team.id)
            .first()
        )
        if existing:
            existing.status = "ASSIGNED"
            existing.assigned_by = officer.badge_number
            existing.eta_minutes = eta_min
            existing.route_km = dist_km
        else:
            db.add(
                IncidentTeamAssignment(
                    incident_id=inc.id,
                    team_id=team.id,
                    role="PRIMARY",
                    status="ASSIGNED",
                    assigned_by=officer.badge_number,
                    eta_minutes=eta_min,
                    route_km=dist_km,
                )
            )
        team.status = "ASSIGNED"
        inc.status = "ASSIGNED"
        inc.eta_minutes = eta_min
        inc.acknowledged_at = inc.acknowledged_at or datetime.datetime.now(datetime.timezone.utc)
        inc.acknowledged_by = inc.acknowledged_by or officer.badge_number

        db.add(
            RouteData(
                incident_id=inc.id,
                route_name=f"Simulated Dispatch ({team.name})",
                distance_km=dist_km,
                eta_minutes=eta_min,
                is_blocked=False,
                road_name=road_name,
                geometry_json=json.dumps(dense_coords),
            )
        )
        db.commit()

        start_pt = dense_coords[0]
        next_pt = dense_coords[1] if len(dense_coords) > 1 else [float(inc.latitude), float(inc.longitude)]
        heading = _compute_bearing_deg(start_pt[0], start_pt[1], next_pt[0], next_pt[1])
        with self._lock:
            sim_clk = self.current_sim_clock or datetime.datetime.now(datetime.timezone.utc)
            self.simulated_vehicle = {
                "is_simulated": True,
                "gps_source": "SIMULATED_DEMO",
                "label": "SIMULATED TRACKING (DEMO VEHICLE)",
                "simulation_id": inc.simulation_id,
                "incident_id": inc.id,
                "team_id": team.id,
                "unit_name": team.name,
                "team_type": team.team_type,
                "tracking_status": "ASSIGNED",
                "route_coordinates": dense_coords,
                "road_name": road_name,
                "total_distance_km": dist_km,
                "remaining_distance_km": dist_km,
                "eta_minutes": eta_min,
                "speed_kmh": 0.0,
                "progress": 0.0,
                "waypoint_index": 0,
                "current_latitude": start_pt[0],
                "current_longitude": start_pt[1],
                "destination_latitude": round(float(inc.latitude), 6),
                "destination_longitude": round(float(inc.longitude), 6),
                "heading_deg": heading,
                "last_updated_sim_clock": _iso(sim_clk),
            }
            if self.simulation_id == inc.simulation_id:
                self._append_timeline(
                    sim_clk,
                    "Response team assigned",
                    f"{team.name} assigned ({dist_km} km road route prepared • SIMULATED)",
                    "info",
                )
        broadcast_incident_update(db, inc.id)
        return self.get_state(db)

    def dispatch_team_simulated(self, db: Session, incident_id: int, team_id: Optional[int], officer: Operator) -> Dict[str, Any]:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc or not inc.is_simulated:
            raise ValueError(f"Simulated Incident #{incident_id} not found.")

        if not self.simulated_vehicle or (team_id is not None and self.simulated_vehicle.get("team_id") != team_id):
            self.assign_team_simulated(db, incident_id, team_id, officer)
            inc = db.query(Incident).filter(Incident.id == incident_id).first()

        with self._lock:
            veh = self.simulated_vehicle
            sim_clk = self.current_sim_clock or datetime.datetime.now(datetime.timezone.utc)
            if veh:
                veh["tracking_status"] = "EN_ROUTE"
                veh["speed_kmh"] = 28.0
                veh["last_updated_sim_clock"] = _iso(sim_clk)
                unit_name = veh["unit_name"]
                dist_km = veh["total_distance_km"]
                eta_min = veh["eta_minutes"]
            else:
                unit_name = "Rescue Unit"
                dist_km = 2.0
                eta_min = 5
            if self.status in {"COMPLETED", "PAUSED"}:
                self.status = "RUNNING"

        for ta in (
            db.query(IncidentTeamAssignment)
            .options(selectinload(IncidentTeamAssignment.team))
            .filter(IncidentTeamAssignment.incident_id == inc.id)
            .all()
        ):
            ta.status = "EN_ROUTE"
            if ta.team:
                ta.team.status = "EN_ROUTE"

        inc.status = "EN_ROUTE"
        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name=f"Officer ({officer.badge_number})",
                title="[SIMULATED] Response Team Dispatched (DEMO)",
                message=f"{unit_name} dispatched (SIMULATED TRACKING) • {dist_km} km • ETA ~{eta_min} min.",
                severity="SUCCESS",
            )
        )
        db.commit()

        with self._lock:
            if self.simulation_id == inc.simulation_id:
                self._append_timeline(
                    sim_clk,
                    "Response team dispatched (live movement started)",
                    f"{unit_name} • ETA {eta_min} min ({dist_km} km • SIMULATED TRACKING)",
                    "safe",
                )
        broadcast_incident_update(db, inc.id)
        # Advance first step immediately so truck starts rolling without delay
        self._advance_vehicle_tick(db, sim_clk, delta_progress=0.12)
        return self.get_state(db)

    def resolve_simulated_incident(
        self,
        db: Session,
        inc: Incident,
        officer: Optional[Operator] = None,
        already_committed: bool = False,
    ) -> Dict[str, Any]:
        """Idempotently resolve a simulated incident, halt its simulation loop & clear active map overlays."""
        now = datetime.datetime.now(datetime.timezone.utc)
        already_resolved = inc.status == "RESOLVED" and inc.id in self.resolved_incident_ids

        if not already_committed and inc.status != "RESOLVED":
            inc.status = "RESOLVED"
            inc.resolved_at = inc.resolved_at or now
            inc.eta_minutes = 0
            inc.evacuated_count = inc.people_affected
            release_incident_resources(db, inc)
            for ta in inc.team_assignments:
                ta.status = "RELEASED"

            linked_complaints = (
                db.query(Complaint)
                .filter(Complaint.linked_incident_id == inc.id, Complaint.status != "RESOLVED")
                .all()
            )
            for cmp in linked_complaints:
                cmp.status = "RESOLVED"
                cmp.public_note = f"The site has been cleared by response teams (incident #{inc.id})."
                db.add(
                    ComplaintStatusHistory(
                        complaint_id=cmp.id,
                        status="RESOLVED",
                        public_message=cmp.public_note,
                        changed_by_role=f"OFFICER ({officer.badge_number})" if officer else "COMMAND_SYSTEM",
                    )
                )
                if cmp.response_track and cmp.response_track.response_status not in {"RESOLVED", "CANCELLED"}:
                    cmp.response_track.response_status = "RESOLVED"
                    cmp.response_track.eta_minutes = 0
                    cmp.response_track.road_eta_minutes = 0.0

            actor = f"Officer ({officer.badge_number})" if officer else "Officer"
            db.add(
                AgentEvent(
                    incident_id=inc.id,
                    agent_name=actor,
                    title="[SIMULATED] Incident Resolved",
                    message=f"{actor} resolved simulated incident #{inc.id} and cleared active overlays.",
                    severity="SUCCESS",
                )
            )
            db.commit()

            for cmp in linked_complaints:
                cmp_payload = {
                    "complaint_ref": cmp.complaint_ref,
                    "status": cmp.status,
                    "public_note": cmp.public_note,
                    "linked_incident_id": cmp.linked_incident_id,
                }
                ws_manager.broadcast_from_sync("complaint_updated", cmp_payload, is_simulated=False)
                ws_manager.broadcast_complaint_from_sync(cmp.complaint_ref, "complaint_updated", cmp_payload, is_simulated=False)

        matches_active_sim = False
        with self._lock:
            self.resolved_incident_ids.add(inc.id)
            if inc.simulation_id:
                self.resolved_simulation_ids.add(inc.simulation_id)
            matches_active_sim = bool(
                self.simulation_id
                and (self.simulation_id == inc.simulation_id or self.created_incident_id == inc.id)
            )
            if matches_active_sim:
                self.status = "RESOLVED"
                self.resolved_at_iso = _iso(inc.resolved_at or now)
                self.last_affected_polygon = None
                self.last_satellite_obs = None
                if self.simulated_vehicle:
                    self.simulated_vehicle["tracking_status"] = "RESOLVED"
                    self.simulated_vehicle["eta_minutes"] = 0
                    self.simulated_vehicle["remaining_distance_km"] = 0.0
                    self.simulated_vehicle["speed_kmh"] = 0.0
                if not already_resolved:
                    sim_clk = self.current_sim_clock or now
                    self._append_timeline(
                        sim_clk,
                        "Incident resolved & overlays cleared",
                        f"Incident #{inc.id} moved to Resolved History • timers & tracking stopped",
                        "safe",
                    )

        if not already_resolved:
            broadcast_incident_update(db, inc.id)
            ws_manager.broadcast_from_sync(
                "simulation_resolved",
                {
                    "incident_id": inc.id,
                    "simulation_id": inc.simulation_id,
                    "status": "RESOLVED",
                    "resolved_at": _iso(inc.resolved_at or now),
                },
                is_simulated=True,
            )
            if matches_active_sim:
                ws_manager.broadcast_from_sync("simulation_tick", self.get_snapshot_lightweight(db), is_simulated=True)

        return self.get_state(db)

    def update_simulated_incident_status(self, db: Session, incident_id: int, new_status: str, officer: Operator) -> Dict[str, Any]:
        inc = (
            db.query(Incident)
            .options(
                selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
                selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
            )
            .filter(Incident.id == incident_id)
            .first()
        )
        if not inc or not inc.is_simulated:
            raise ValueError(f"Simulated Incident #{incident_id} not found.")
        st = new_status.strip().upper()
        if st not in {"EN_ROUTE", "ARRIVED", "RESOLVED"}:
            raise ValueError("Status must be EN_ROUTE, ARRIVED, or RESOLVED.")

        if st == "RESOLVED":
            return self.resolve_simulated_incident(db, inc, officer=officer, already_committed=False)

        if inc.status == "RESOLVED":
            raise ValueError(f"Simulated Incident #{incident_id} is already RESOLVED.")

        inc.status = st
        with self._lock:
            veh = self.simulated_vehicle
        if st == "ARRIVED":
            inc.eta_minutes = 0
            if veh:
                pts = veh.get("route_coordinates") or []
                if pts:
                    veh["current_latitude"] = pts[-1][0]
                    veh["current_longitude"] = pts[-1][1]
                veh["progress"] = 1.0
                veh["remaining_distance_km"] = 0.0
                veh["eta_minutes"] = 0
                veh["speed_kmh"] = 0.0
                veh["tracking_status"] = "ARRIVED"
            for ta in inc.team_assignments:
                ta.status = "ON_SCENE"
                if ta.team:
                    ta.team.status = "ON_SCENE"
        else:
            for ta in inc.team_assignments:
                ta.status = "EN_ROUTE"
                if ta.team:
                    ta.team.status = "EN_ROUTE"

        db.add(
            AgentEvent(
                incident_id=inc.id,
                agent_name=f"Officer ({officer.badge_number})",
                title=f"[SIMULATED] Incident Status -> {st}",
                message=f"Officer {officer.name} updated simulated incident #{inc.id} status to {st}.",
                severity="INFO",
            )
        )
        db.commit()
        with self._lock:
            sim_clk = self.current_sim_clock or datetime.datetime.now(datetime.timezone.utc)
            if self.simulation_id == inc.simulation_id:
                self._append_timeline(sim_clk, f"Response status: {st}", f"Incident #{inc.id} marked {st}", "safe")
        broadcast_incident_update(db, inc.id)
        return self.get_state(db)

    def reset(self, db: Session) -> Dict[str, Any]:
        """Clear ONLY simulated-detection incidents & sandbox state; preserve real complaints & incidents."""
        sim_incidents = (
            db.query(Incident)
            .options(
                selectinload(Incident.team_assignments).joinedload(IncidentTeamAssignment.team),
                selectinload(Incident.resource_allocations).joinedload(IncidentResourceAllocation.resource),
            )
            .filter(or_(Incident.is_simulated.is_(True), Incident.record_origin == "simulated_detection"))
            .all()
        )
        deleted_count = 0
        for inc in sim_incidents:
            release_incident_resources(db, inc)
            db.delete(inc)
            deleted_count += 1
        db.commit()

        with self._lock:
            self.status = "IDLE"
            self.simulation_id = None
            self.step_index = 0
            self.started_at_sim_clock = None
            self.current_sim_clock = None
            self.detected_sim_clock = None
            self.alert_emitted = False
            self.created_incident_id = None
            self.simulated_vehicle = None
            self.resolved_at_iso = None
            self.timeline = []
            self.last_telemetry = None
            self.last_detection = None
            self.last_satellite_obs = None
            self.last_affected_polygon = None
            self.last_impact = None
            self.total_detections = 0
            self.detection_durations_min = []
            self.simulated_vehicle = None
            self.active_scenario_spec = None
            self.resolved_at_iso = None

        state = self.get_state(db)
        state["deleted_simulated_incidents"] = deleted_count
        ws_manager.broadcast_from_sync("simulation_reset", {"deleted_simulated_incidents": deleted_count}, is_simulated=True)
        return state

    def get_snapshot_lightweight(self, db: Session) -> Dict[str, Any]:
        with self._lock:
            sim_incs = (
                db.query(Incident)
                .filter(or_(Incident.is_simulated.is_(True), Incident.record_origin == "simulated_detection"))
                .order_by(Incident.created_at.desc())
                .all()
            )
            active_sims = [i for i in sim_incs if i.status != "RESOLVED"]
            crit_sims = [i for i in active_sims if (i.severity or "").upper() == "CRITICAL"]
            teams_assigned = (
                db.query(IncidentTeamAssignment)
                .join(Incident, IncidentTeamAssignment.incident_id == Incident.id)
                .filter(
                    or_(Incident.is_simulated.is_(True), Incident.record_origin == "simulated_detection"),
                    Incident.status != "RESOLVED",
                    IncidentTeamAssignment.status != "RELEASED",
                )
                .count()
            )
            avg_det_min = (
                round(sum(self.detection_durations_min) / len(self.detection_durations_min), 2)
                if self.detection_durations_min
                else None
            )
            impact_counts = (self.last_impact or {}).get("counts") or {}
            spec = self._get_active_spec()
            is_resolved = self.status == "RESOLVED" or bool(
                self.simulation_id and self.simulation_id in self.resolved_simulation_ids
            )
            return {
                "is_simulated": True,
                "engine_disclaimer": ENGINE_DISCLAIMER,
                "status": "RESOLVED" if is_resolved else self.status,
                "resolved": is_resolved,
                "resolved_at": self.resolved_at_iso,
                "simulation_id": self.simulation_id,
                "scenario_key": self.scenario_key,
                "scenario": spec,
                "speed": self.speed,
                "radius_m": self.radius_m,
                "step_index": self.step_index,
                "max_steps": self.max_steps,
                "elapsed_minutes": self.step_index,
                "started_at_sim_clock": _iso(self.started_at_sim_clock) if self.started_at_sim_clock else None,
                "current_sim_clock": _iso(self.current_sim_clock) if self.current_sim_clock else None,
                "current_sim_hhmm": _clock_hhmm(self.current_sim_clock) if self.current_sim_clock else None,
                "alert_emitted": self.alert_emitted,
                "created_incident_id": self.created_incident_id,
                "metrics": {
                    "active_simulated_disasters": len(active_sims),
                    "total_detections": max(self.total_detections, len(sim_incs)),
                    "critical_alerts": len(crit_sims),
                    "affected_schools": 0 if is_resolved else (int(impact_counts.get("schools", 0)) if self.last_detection else 0),
                    "affected_hospitals": 0 if is_resolved else (int(impact_counts.get("hospitals", 0)) if self.last_detection else 0),
                    "response_teams_assigned": teams_assigned,
                    "avg_simulated_detection_min": avg_det_min,
                },
                "telemetry": self.last_telemetry,
                "detection": self.last_detection,
                "satellite_observation": None if is_resolved else self.last_satellite_obs,
                "simulated_vehicle": dict(self.simulated_vehicle) if self.simulated_vehicle else None,
                "impact": self.last_impact,
                "affected_polygon": None
                if is_resolved or not self.last_affected_polygon
                else {
                    "type": "Polygon",
                    "coordinates": [self.last_affected_polygon],
                    "hazard_color": _severity_color((self.last_detection or {}).get("severity", "LOW")),
                    "is_simulated": True,
                },
                "timeline": list(self.timeline),
            }

    def get_state(self, db: Session) -> Dict[str, Any]:
        snap = self.get_snapshot_lightweight(db)
        snap["scenarios"] = [
            {
                "key": k,
                "title": v["title"],
                "disaster_type": v["disaster_type"],
                "location_key": v.get("location_key"),
                "location": v["location"],
                "zone": v["zone"],
                "latitude": v["latitude"],
                "longitude": v["longitude"],
                "seed": v["seed"],
                "summary": v["summary"],
            }
            for k, v in SCENARIOS.items()
        ]
        snap["location_presets"] = list(LOCATION_PRESETS.values())
        snap["impact"] = self.last_impact
        return snap


disaster_simulation_manager = DisasterSimulationLabManager()
