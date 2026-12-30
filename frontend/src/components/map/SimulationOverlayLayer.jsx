import React, { memo, useEffect, useMemo, useRef, useState } from 'react';
import {
  Circle,
  CircleMarker,
  GeoJSON,
  Marker,
  Polygon,
  Polyline,
  Popup,
} from 'react-leaflet';
import L from 'leaflet';
import EmergencyTruckMarker from './EmergencyTruckMarker';
import { getHazardRiskStyle, ringLngLatToLatLng } from '../../utils/simulationLabHelpers';

const SAT_FOOTPRINT_STYLE = { color: '#7C3AED', fillColor: '#A855F7', fillOpacity: 0.05, weight: 1.5, dashArray: '6 5' };
const INTERSECT_ROAD_STYLE = { color: '#EF4444', weight: 3.5, opacity: 0.9 };
const NEARBY_ROAD_STYLE = { color: '#F59E0B', weight: 2, opacity: 0.6 };
const SCHOOL_INTERSECT_STYLE = { color: '#991B1B', fillColor: '#EF4444', fillOpacity: 0.95, weight: 2 };
const SCHOOL_NEARBY_STYLE = { color: '#0F766E', fillColor: '#14B8A6', fillOpacity: 0.85, weight: 1.5 };
const HOSPITAL_INTERSECT_STYLE = { color: '#9F1239', fillColor: '#F43F5E', fillOpacity: 0.95, weight: 2.5 };
const HOSPITAL_NEARBY_STYLE = { color: '#E11D48', fillColor: '#FB7185', fillOpacity: 0.85, weight: 1.5 };
const SHELTER_STYLE = { color: '#15803D', fillColor: '#22C55E', fillOpacity: 0.9, weight: 1.5 };
const FIRE_STN_STYLE = { color: '#6D28D9', fillColor: '#8B5CF6', fillOpacity: 0.9, weight: 1.5 };
const SIM_ROUTE_STYLE = { color: '#0F766E', weight: 4.5, dashArray: '8 6', opacity: 0.95 };

function makeSatIcon() {
  return L.divIcon({
    className: 'cdcc-sim-marker-shell',
    html: `<div style="display:flex;align-items:center;justify-content:center;padding:2px 6px;border-radius:999px;background:#7C3AED;border:2px solid #F3E8FF;color:#fff;font-weight:800;font-size:10px;box-shadow:0 2px 6px rgba(91,33,182,0.4);">SAT*</div>`,
    iconSize: [38, 22],
    iconAnchor: [19, 11],
  });
}

function makeTeamIcon() {
  return L.divIcon({
    className: 'cdcc-sim-marker-shell',
    html: `<div style="display:flex;align-items:center;justify-content:center;padding:2px 6px;border-radius:999px;background:#0F766E;border:2px solid #CCFBF1;color:#fff;font-weight:800;font-size:10px;box-shadow:0 2px 6px rgba(15,118,110,0.35);">UNIT</div>`,
    iconSize: [38, 22],
    iconAnchor: [19, 11],
  });
}

function makeEpicenterPulseIcon(scenarioKey, severity) {
  const isFlood = scenarioKey?.includes('flood');
  const isFire = scenarioKey === 'fire_emergency';
  const baseColor = isFlood
    ? severity === 'CRITICAL'
      ? '#1D4ED8'
      : '#0284C7'
    : isFire
      ? '#DC2626'
      : '#7C3AED';
  const ringClass = isFlood ? 'cdcc-sim-rain-ring' : 'cdcc-sim-pulse-ring';
  return L.divIcon({
    className: 'cdcc-sim-marker-shell',
    html: `
      <div style="position:relative;width:44px;height:44px;display:flex;align-items:center;justify-content:center;">
        <div class="${ringClass}" style="position:absolute;inset:2px;border-radius:9999px;border:3px solid ${baseColor};background:${baseColor}22;"></div>
        <div style="position:relative;z-index:2;padding:2px 7px;border-radius:9999px;background:${baseColor};border:2px solid #ffffff;color:#fff;font-size:10px;font-weight:900;letter-spacing:0.03em;box-shadow:0 3px 10px rgba(15,23,42,0.4);">SIM</div>
      </div>`,
    iconSize: [44, 44],
    iconAnchor: [22, 22],
    popupAnchor: [0, -20],
  });
}

function makeThermalHotspotIcon() {
  return L.divIcon({
    className: 'cdcc-sim-marker-shell',
    html: `
      <div style="position:relative;width:28px;height:28px;display:flex;align-items:center;justify-content:center;">
        <div class="cdcc-sim-hotspot-ring" style="position:absolute;inset:1px;border-radius:9999px;background:rgba(249,115,22,0.45);border:2px solid #EA580C;"></div>
        <div style="position:relative;width:11px;height:11px;border-radius:9999px;background:#DC2626;border:2px solid #FEF3C7;"></div>
      </div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

const satIcon = makeSatIcon();
const teamIcon = makeTeamIcon();
const hotspotIcon = makeThermalHotspotIcon();

function interpolatePolygonRings(prevRing, nextRing, t) {
  if (!Array.isArray(nextRing) || nextRing.length < 4) return [];
  if (!Array.isArray(prevRing) || prevRing.length !== nextRing.length || t >= 1) {
    return nextRing;
  }
  return nextRing.map((pt, i) => {
    const p0 = prevRing[i] || pt;
    return [
      p0[0] + (pt[0] - p0[0]) * t,
      p0[1] + (pt[1] - p0[1]) * t,
    ];
  });
}

/**
 * Isolated Leaflet overlay rendering animated simulated hazard spread,
 * pulsing synthetic detections, highlighted real Chennai GIS exposure,
 * and animated 3D DEMO vehicle movement on top of an existing MapContainer.
 */
const SimulationOverlayLayer = memo(function SimulationOverlayLayer({
  simulationState,
  teams = [],
}) {
  const simId = simulationState?.simulation_id || null;
  const simStatus = simulationState?.status || 'IDLE';
  const isResolved = simStatus === 'RESOLVED' || Boolean(simulationState?.resolved);
  const scenario = simulationState?.scenario || null;
  const scenarioKey = simulationState?.scenario_key || 'urban_flood';
  const telemetry = simulationState?.telemetry || null;
  const detection = simulationState?.detection || null;
  const satObs = simulationState?.satellite_observation || null;
  const impact = simulationState?.impact || null;
  const simVehicle = simulationState?.simulated_vehicle || null;

  const targetRing = useMemo(() => {
    if (isResolved) return [];
    const coords = simulationState?.affected_polygon?.coordinates?.[0];
    return ringLngLatToLatLng(coords);
  }, [simulationState?.affected_polygon, isResolved]);

  const targetRadius = isResolved ? 0 : Number(telemetry?.affected_radius_m || 0);
  const isAnimating = simStatus === 'RUNNING' && !isResolved;

  const [animatedRing, setAnimatedRing] = useState(targetRing);
  const [animatedRadius, setAnimatedRadius] = useState(targetRadius);
  const prevRingRef = useRef(targetRing);
  const prevRadiusRef = useRef(targetRadius);
  const rafRef = useRef(null);

  useEffect(() => {
    if (!simId || simStatus === 'IDLE' || isResolved) {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      prevRingRef.current = [];
      prevRadiusRef.current = 0;
      setAnimatedRing([]);
      setAnimatedRadius(0);
      return undefined;
    }

    const fromRing = prevRingRef.current;
    const fromRadius = prevRadiusRef.current || targetRadius;
    if (!isAnimating || !fromRing.length || fromRing.length !== targetRing.length) {
      prevRingRef.current = targetRing;
      prevRadiusRef.current = targetRadius;
      setAnimatedRing(targetRing);
      setAnimatedRadius(targetRadius);
      return undefined;
    }

    const durationMs = 750;
    const startedAt = performance.now();
    const tick = (now) => {
      const elapsed = Math.min(1, (now - startedAt) / durationMs);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      setAnimatedRing(interpolatePolygonRings(fromRing, targetRing, eased));
      setAnimatedRadius(Math.round(fromRadius + (targetRadius - fromRadius) * eased));
      if (elapsed < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        prevRingRef.current = targetRing;
        prevRadiusRef.current = targetRadius;
        rafRef.current = null;
      }
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [simId, simStatus, isResolved, isAnimating, targetRing, targetRadius]);

  const satFootprint = useMemo(
    () => ringLngLatToLatLng(satObs?.footprint_polygon),
    [satObs?.footprint_polygon]
  );

  const epicenterIcon = useMemo(
    () => makeEpicenterPulseIcon(scenarioKey, detection?.severity || 'LOW'),
    [scenarioKey, detection?.severity]
  );

  const hazardPolygonStyle = useMemo(() => {
    const sev = (detection?.severity || 'LOW').toUpperCase();
    const risk = getHazardRiskStyle(sev);
    if (scenarioKey === 'urban_flood' || scenarioKey === 'flash_flood') {
      // Blue flood inundation fill with severity-escalating perimeter
      const fill = sev === 'CRITICAL' ? '#1D4ED8' : sev === 'HIGH' ? '#0284C7' : '#38BDF8';
      const stroke = sev === 'CRITICAL' ? '#991B1B' : sev === 'HIGH' ? '#DC2626' : '#0369A1';
      return {
        color: stroke,
        fillColor: fill,
        fillOpacity: sev === 'CRITICAL' ? 0.34 : 0.25,
        weight: 2.5,
      };
    }
    if (scenarioKey === 'cyclone_impact') {
      return {
        color: '#6D28D9',
        fillColor: sev === 'CRITICAL' ? '#DC2626' : '#8B5CF6',
        fillOpacity: 0.2,
        weight: 2.5,
        dashArray: '8 5',
      };
    }
    return {
      color: risk.color,
      fillColor: risk.fillColor,
      fillOpacity: 0.28,
      weight: 2.5,
    };
  }, [scenarioKey, detection?.severity]);

  const detectionRingStyle = useMemo(() => {
    const color =
      scenarioKey.includes('flood')
        ? '#0284C7'
        : scenarioKey === 'cyclone_impact'
          ? '#7C3AED'
          : '#EA580C';
    return {
      color,
      fillColor: color,
      fillOpacity: 0.05,
      weight: 1.5,
      dashArray: '5 6',
    };
  }, [scenarioKey]);

  const roadsGeoJson = useMemo(() => {
    const roads = (impact?.nearby?.roads || []).filter((r) => r.geometry);
    if (roads.length === 0) return null;
    return {
      type: 'FeatureCollection',
      features: roads.slice(0, 14).map((r) => ({
        type: 'Feature',
        properties: { name: r.name || 'Road', intersects: Boolean(r.intersects_polygon) },
        geometry: r.geometry,
      })),
    };
  }, [impact?.nearby?.roads]);

  if (
    !simId ||
    isResolved ||
    !scenario ||
    !Number.isFinite(Number(scenario.latitude)) ||
    !Number.isFinite(Number(scenario.longitude))
  ) {
    return null;
  }

  const center = [Number(scenario.latitude), Number(scenario.longitude)];
  const routeCoords = Array.isArray(simVehicle?.route_coordinates) ? simVehicle.route_coordinates : [];
  const hasVehicle =
    simVehicle &&
    Number.isFinite(Number(simVehicle.current_latitude)) &&
    Number.isFinite(Number(simVehicle.current_longitude));
  const vehiclePos = hasVehicle
    ? [Number(simVehicle.current_latitude), Number(simVehicle.current_longitude)]
    : null;

  return (
    <>
      {/* Animated Detection Radius */}
      {animatedRadius > 0 && (
        <Circle center={center} radius={animatedRadius} pathOptions={detectionRingStyle} />
      )}

      {/* Smoothly Expanding Hazard Extent Polygon */}
      {animatedRing.length >= 4 && (
        <Polygon positions={animatedRing} pathOptions={hazardPolygonStyle}>
          <Popup>
            <div className="text-xs text-[#1E293B] space-y-1">
              <div className="font-bold text-[#0F172A]">
                [SIMULATED] {scenario.disaster_type} Extent — {detection?.severity || 'MONITORING'}
              </div>
              <div>
                Radius: ~{animatedRadius} m • Area: {telemetry?.affected_area_km2 ?? telemetry?.inundation_area_km2 ?? '—'} km²
              </div>
              {telemetry?.water_level_m > 0 && scenarioKey !== 'fire_emergency' && (
                <div>Rain: {telemetry.rainfall_mm_hr} mm/h • Water Level: {telemetry.water_level_m} m</div>
              )}
              {telemetry?.thermal_hotspots_count > 0 && (
                <div>Hotspots: {telemetry.thermal_hotspots_count} clusters • {telemetry.max_frp_mw} MW</div>
              )}
              {scenarioKey === 'cyclone_impact' && (
                <div>Wind: {telemetry?.wind_speed_kmh} km/h • Rain: {telemetry?.rainfall_mm_hr} mm/h</div>
              )}
            </div>
          </Popup>
        </Polygon>
      )}

      {/* Synthetic Satellite Observation Swath */}
      {satFootprint.length >= 4 && (
        <Polygon positions={satFootprint} pathOptions={SAT_FOOTPRINT_STYLE}>
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#6D28D9]">SIMULATED SATELLITE FOOTPRINT</div>
              <div>{satObs?.sensor} ({satObs?.pass_id})</div>
              <div>Sim Timestamp: {satObs?.observation_timestamp}</div>
              <div className="text-[10px] font-semibold text-[#7C3AED]">{satObs?.data_label}</div>
            </div>
          </Popup>
        </Polygon>
      )}

      {/* Highlighted Affected Roads (stable key preserves Leaflet layer across ticks) */}
      {roadsGeoJson && (
        <GeoJSON
          key={`sim-overlay-roads-${simId}`}
          data={roadsGeoJson}
          style={(feature) =>
            feature?.properties?.intersects ? INTERSECT_ROAD_STYLE : NEARBY_ROAD_STYLE
          }
        />
      )}

      {/* Synthetic Thermal / Satellite Points */}
      {(satObs?.synthetic_observations || []).map((pt, idx) => (
        <Marker
          key={`sim-sat-pt-${idx}`}
          position={[pt.latitude, pt.longitude]}
          icon={scenarioKey === 'fire_emergency' || scenarioKey === 'multi_hazard' ? hotspotIcon : satIcon}
        >
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#7C3AED]">[SIMULATED] {pt.label}</div>
              <div>{pt.type}</div>
            </div>
          </Popup>
        </Marker>
      ))}

      {/* Real Chennai GIS Exposed Schools & Hospitals (Intersect highlighted red vs nearby teal) */}
      {(impact?.nearby?.schools || []).slice(0, 18).map((s, idx) => (
        <CircleMarker
          key={`sim-ov-sc-${s.geo_id || idx}`}
          center={[s.latitude, s.longitude]}
          radius={s.intersects_polygon ? 6.5 : 4.5}
          pathOptions={s.intersects_polygon ? SCHOOL_INTERSECT_STYLE : SCHOOL_NEARBY_STYLE}
        >
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold">{s.name}</div>
              <div>{s.intersects_polygon ? 'INTERSECTS SIMULATED HAZARD' : `${s.distance_m} m away`}</div>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {(impact?.nearby?.hospitals || []).slice(0, 15).map((h, idx) => (
        <CircleMarker
          key={`sim-ov-hp-${h.geo_id || idx}`}
          center={[h.latitude, h.longitude]}
          radius={h.intersects_polygon ? 7 : 5.5}
          pathOptions={h.intersects_polygon ? HOSPITAL_INTERSECT_STYLE : HOSPITAL_NEARBY_STYLE}
        >
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#E11D48]">Hospital: {h.name}</div>
              <div>{h.intersects_polygon ? 'INTERSECTS SIMULATED HAZARD' : `${h.distance_m} m away`}</div>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {(impact?.nearby?.shelters || []).slice(0, 12).map((sh, idx) => (
        <CircleMarker
          key={`sim-ov-sh-${sh.geo_id || idx}`}
          center={[sh.latitude, sh.longitude]}
          radius={5}
          pathOptions={SHELTER_STYLE}
        >
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#15803D]">Shelter: {sh.name}</div>
              <div>{sh.distance_m} m away</div>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {(impact?.nearby?.fire_stations || []).slice(0, 8).map((fs, idx) => (
        <CircleMarker
          key={`sim-ov-fs-${fs.geo_id || idx}`}
          center={[fs.latitude, fs.longitude]}
          radius={5}
          pathOptions={FIRE_STN_STYLE}
        >
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#6D28D9]">Fire Station: {fs.name}</div>
              <div>{fs.distance_m} m away</div>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {/* Available Response Units */}
      {teams.slice(0, 12).map((t) => (
        <Marker key={`sim-ov-tm-${t.id}`} position={[t.latitude, t.longitude]} icon={teamIcon}>
          <Popup>
            <div className="text-xs text-[#1E293B]">
              <div className="font-bold text-[#0F766E]">{t.name}</div>
              <div>{t.team_type} • Status: {t.status}</div>
            </div>
          </Popup>
        </Marker>
      ))}

      {/* Road Route & Animated 3D Simulated Truck */}
      {routeCoords.length >= 2 && (
        <Polyline positions={routeCoords} pathOptions={SIM_ROUTE_STYLE} />
      )}
      {vehiclePos && (
        <EmergencyTruckMarker
          position={vehiclePos}
          routeCoordinates={routeCoords}
          destinationPos={center}
          isSimulated={true}
          isStale={false}
          lastTimestamp={simVehicle?.last_updated_sim_clock || simulationState?.current_sim_clock}
          popupContent={
            <div className="text-xs text-[#1E293B] space-y-0.5">
              <div className="font-bold text-[#D97706]">
                SIMULATED TRACKING — {simVehicle.unit_name || 'DEMO UNIT'}
              </div>
              <div>
                Status: <strong>{simVehicle.tracking_status}</strong> •{' '}
                {Math.round((simVehicle.progress || 0) * 100)}% complete
              </div>
              <div>
                ETA: <strong>{simVehicle.eta_minutes} min</strong> • Remaining:{' '}
                <strong>{simVehicle.remaining_distance_km} km</strong>
              </div>
            </div>
          }
        />
      )}

      {/* Pulsing Geographically-Anchored Disaster Location Marker */}
      <Marker position={center} icon={epicenterIcon} zIndexOffset={950}>
        <Popup>
          <div className="text-xs text-[#1E293B] space-y-1">
            <div className="font-bold text-[#DC2626]">
              [SIMULATED] {scenario.disaster_type} Epicenter
            </div>
            <div>{scenario.location}</div>
            <div className="text-[11px] text-[#64748B] tabular-nums">
              {center[0].toFixed(5)}, {center[1].toFixed(5)} • Status: {simStatus}
            </div>
          </div>
        </Popup>
      </Marker>
    </>
  );
});

export default SimulationOverlayLayer;
