import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FastForward,
  Flame,
  FlaskConical,
  Hospital,
  MapPin,
  Pause,
  Play,
  Radio,
  RotateCcw,
  Route as RouteIcon,
  Satellite,
  School,
  ShieldAlert,
  Square,
  StepForward,
  Truck,
} from 'lucide-react';
import {
  MapContainer,
  TileLayer,
  useMap,
} from 'react-leaflet';
import { api } from '../services/api';
import { ActionButton, MetricTile, Panel, StatusBadge } from '../components/ui/CommandPrimitives';
import { MapResizeObserver } from '../components/map/MapViewportUtils';
import SimulationOverlayLayer from '../components/map/SimulationOverlayLayer';
import CitizenLiveTrackingMap from '../citizen/CitizenLiveTrackingMap';
import { getHazardRiskStyle } from '../utils/simulationLabHelpers';

const SCENARIO_DEFAULT_LOCATIONS = {
  urban_flood: 'adyar_kotturpuram',
  flash_flood: 'velachery_drain',
  fire_emergency: 'guindy_estate',
  cyclone_impact: 'marina_santhome',
  multi_hazard: 'tnagar_usman',
};

const FALLBACK_LOCATION_PRESETS = [
  { key: 'adyar_kotturpuram', label: 'Adyar / Kotturpuram Basin' },
  { key: 'velachery_drain', label: 'Velachery / Pallikaranai' },
  { key: 'guindy_estate', label: 'Guindy Industrial Estate' },
  { key: 'marina_santhome', label: 'Marina Coast & Santhome' },
  { key: 'tnagar_usman', label: 'T. Nagar / Mambalam' },
  { key: 'ennore_creek', label: 'Ennore Industrial Coast' },
  { key: 'ambattur_lake', label: 'Ambattur Lake Basin' },
  { key: 'porur_chembarambakkam', label: 'Porur / Chembarambakkam' },
];

function SimMapCenterer({ center, triggerKey }) {
  const map = useMap();
  const lastKeyRef = useRef(null);
  useEffect(() => {
    if (!center || !Number.isFinite(center[0]) || !Number.isFinite(center[1])) return;
    if (lastKeyRef.current === triggerKey) return;
    lastKeyRef.current = triggerKey;
    map.flyTo(center, 15, { duration: 1.0, easeLinearity: 0.25 });
  }, [center, triggerKey, map]);
  return null;
}

const EXPOSURE_TABS = [
  { key: 'schools', label: 'Schools & Colleges' },
  { key: 'hospitals', label: 'Hospitals' },
  { key: 'public_gathering_venues', label: 'Public Venues' },
  { key: 'transport_hubs', label: 'Transport Hubs' },
  { key: 'government_buildings', label: 'Govt Buildings' },
  { key: 'industrial_utilities', label: 'Industrial & Util' },
  { key: 'fire_stations', label: 'Fire Stns' },
  { key: 'police_stations', label: 'Police Stns' },
  { key: 'shelters', label: 'Shelters' },
  { key: 'localities', label: 'Localities' },
  { key: 'waterbodies', label: 'Waterbodies' },
  { key: 'roads', label: 'Roads' },
  { key: 'assembly_points', label: 'Assembly' },
];

export default function DisasterSimulationLabView({
  incidents = [],
  teams = [],
  wsStatus = 'disconnected',
  liveSimState = null,
  onSyncCoreData,
  onSelectIncidentAndOpenMap,
}) {
  const [simState, setSimState] = useState(liveSimState);
  const [selectedScenario, setSelectedScenario] = useState('urban_flood');
  const [selectedLocationKey, setSelectedLocationKey] = useState('adyar_kotturpuram');
  const [speed, setSpeed] = useState(1.0);
  const [radiusM, setRadiusM] = useState(2000);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [baseStyle, setBaseStyle] = useState('natural'); // 'natural' | 'street'
  const [activeExposureTab, setActiveExposureTab] = useState('schools');
  const [selectedTeamId, setSelectedTeamId] = useState('');
  const [showCitizenPreview, setShowCitizenPreview] = useState(false);
  const [publicDemoTrack, setPublicDemoTrack] = useState(null);

  const refreshState = useCallback(async () => {
    try {
      const data = await api.getSimulationLabState();
      setSimState(data);
      if (data?.scenario_key && !data?.simulation_id) {
        setSelectedScenario((prev) => prev || data.scenario_key);
      }
      setError('');
    } catch (e) {
      setError(e?.message || 'Unable to load Disaster Simulation Lab state.');
    }
  }, []);

  useEffect(() => {
    refreshState();
  }, [refreshState]);

  useEffect(() => {
    if (liveSimState) {
      setSimState((prev) => ({ ...(prev || {}), ...liveSimState }));
    }
  }, [liveSimState]);

  // Safe polling fallback while simulation or simulated vehicle dispatch is active
  const simIsResolved = Boolean(
    simState?.status === 'RESOLVED' ||
      simState?.resolved ||
      linkedIncident?.status === 'RESOLVED'
  );
  const vehicleActive = Boolean(
    !simIsResolved &&
      simState?.simulated_vehicle &&
      simState?.simulated_vehicle?.tracking_status !== 'ARRIVED' &&
      simState?.simulated_vehicle?.tracking_status !== 'RESOLVED'
  );
  useEffect(() => {
    if (simIsResolved) return undefined;
    if (simState?.status !== 'RUNNING' && !vehicleActive) return undefined;
    const intervalMs = wsStatus === 'connected' ? 3000 : 1800;
    const t = setInterval(refreshState, intervalMs);
    return () => clearInterval(t);
  }, [simIsResolved, simState?.status, vehicleActive, wsStatus, refreshState]);

  useEffect(() => {
    if (!showCitizenPreview || simIsResolved) return undefined;
    let active = true;
    const pullPreview = async () => {
      try {
        const res = await api.getPublicDemoTrackPreview();
        if (active) setPublicDemoTrack(res);
      } catch {
        // Ignore transient preview errors
      }
    };
    pullPreview();
    const t = setInterval(pullPreview, 2500);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, [showCitizenPreview, simIsResolved, simState?.simulated_vehicle?.last_updated_sim_clock, simState?.status]);

  const runAction = async (fn) => {
    setBusy(true);
    setError('');
    try {
      const updated = await fn();
      setSimState(updated);
      await onSyncCoreData?.();
    } catch (e) {
      setError(e?.message || 'Simulation action failed.');
    } finally {
      setBusy(false);
    }
  };

  const scenarios = simState?.scenarios || [
    { key: 'urban_flood', title: 'Urban Flooding — Adyar / Kotturpuram Basin' },
    { key: 'flash_flood', title: 'Flash Flood — Velachery / Pallikaranai Drain' },
    { key: 'fire_emergency', title: 'Fire Emergency — Guindy Estate & Campus Buffer' },
    { key: 'cyclone_impact', title: 'Cyclone Impact — Marina Coast & Santhome Foreshore' },
    { key: 'multi_hazard', title: 'Multi-Hazard Emergency — T. Nagar Subway & Substation' },
  ];

  const scenario = simState?.scenario || null;
  const telemetry = simState?.telemetry || null;
  const detection = simState?.detection || null;
  const satObs = simState?.satellite_observation || null;
  const impact = simState?.impact || null;
  const metrics = simState?.metrics || {};
  const timeline = simState?.timeline || [];

  const linkedIncident = useMemo(() => {
    if (!simState?.created_incident_id) return null;
    return incidents.find((i) => i.id === simState.created_incident_id) || null;
  }, [incidents, simState?.created_incident_id]);

  const riskStyle = getHazardRiskStyle(detection?.severity || linkedIncident?.severity || 'LOW');

  const center = useMemo(() => {
    if (linkedIncident && Number.isFinite(Number(linkedIncident.latitude)) && Number.isFinite(Number(linkedIncident.longitude))) {
      return [Number(linkedIncident.latitude), Number(linkedIncident.longitude)];
    }
    if (scenario && Number.isFinite(Number(scenario.latitude)) && Number.isFinite(Number(scenario.longitude))) {
      return [Number(scenario.latitude), Number(scenario.longitude)];
    }
    return [13.0827, 80.2707];
  }, [linkedIncident, scenario]);

  const simVehicle = simState?.simulated_vehicle || null;

  const routeCoordinates = useMemo(() => {
    if (Array.isArray(simVehicle?.route_coordinates) && simVehicle.route_coordinates.length >= 2) {
      return simVehicle.route_coordinates;
    }
    const raw = linkedIncident?.routes?.[0]?.geometry_json;
    if (!raw) return [];
    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }, [simVehicle?.route_coordinates, linkedIncident]);

  const demoVehiclePos = useMemo(() => {
    if (
      simVehicle &&
      Number.isFinite(Number(simVehicle.current_latitude)) &&
      Number.isFinite(Number(simVehicle.current_longitude))
    ) {
      return [Number(simVehicle.current_latitude), Number(simVehicle.current_longitude)];
    }
    return null;
  }, [simVehicle]);

  const citizenPreviewResponse = useMemo(() => {
    if (publicDemoTrack?.response) return publicDemoTrack.response;
    if (!simVehicle || !demoVehiclePos) return null;
    return {
      response_status: simVehicle.tracking_status || linkedIncident?.status || 'EN_ROUTE',
      gps_available: true,
      gps_source: 'SIMULATED_DEMO',
      is_simulated: true,
      travel_distance_method: 'CHENNAI_OSM_ROAD_GRAPH_ASTAR',
      current_latitude: demoVehiclePos[0],
      current_longitude: demoVehiclePos[1],
      eta_minutes: simVehicle.eta_minutes,
      road_eta_minutes: simVehicle.eta_minutes,
      distance_remaining_km: simVehicle.remaining_distance_km,
      road_travel_distance_km: simVehicle.remaining_distance_km,
      last_location_update: simVehicle.last_updated_sim_clock,
      route_coordinates: routeCoordinates,
      assigned_unit_label: `${simVehicle.unit_name || 'SIM-RESPONSE'} (SIMULATED DEMO)`,
    };
  }, [publicDemoTrack, simVehicle, demoVehiclePos, linkedIncident?.status, routeCoordinates]);

  const availableTeams = useMemo(
    () => teams.filter((t) => t.status === 'AVAILABLE' || t.status === 'ASSIGNED' || t.status === 'EN_ROUTE'),
    [teams]
  );

  useEffect(() => {
    if (!selectedTeamId && availableTeams.length > 0) {
      setSelectedTeamId(String(availableTeams[0].id));
    }
  }, [availableTeams, selectedTeamId]);

  const impactNearbyList = useMemo(
    () => (impact?.nearby?.[activeExposureTab] || []).slice(0, 20),
    [impact, activeExposureTab]
  );

  return (
    <div className="space-y-5">
      {/* Prominent Non-Real Safety Banner */}
      <div className="p-3 rounded-xl bg-[#FAF5FF] border border-[#DDD6FE] text-xs flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[#5B21B6] font-semibold">
          <FlaskConical className="w-4 h-4 shrink-0" />
          <span>
            SIMULATED DATA SANDBOX — Synthetic telemetry, satellite observations & rule-based alerts are explicitly tagged{' '}
            <code>is_simulated=true</code> and isolated from genuine citizen emergency reports.
          </span>
        </div>
        <StatusBadge tone="warning">SIMULATED ENGINE (RULE-BASED)</StatusBadge>
      </div>

      {/* 1. SIMULATION CONTROL CENTRE */}
      <Panel
        title="DISASTER SIMULATION LAB"
        subtitle="Deterministic scenario generator -> rule-based threshold detection -> synthetic satellite footprint -> automated Officer Portal alert & dispatch"
        icon={FlaskConical}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-1 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-xs font-bold tabular-nums text-[#0F172A]">
              Sim Clock: {simState?.current_sim_hhmm ? `${simState.current_sim_hhmm} UTC` : 'Idle'} (Step {simState?.step_index ?? 0}/{simState?.max_steps ?? 7})
            </span>
            <StatusBadge tone={detection?.detected ? 'danger' : simState?.status === 'RUNNING' ? 'warning' : 'neutral'}>
              Engine: {detection?.detection_status || simState?.status || 'IDLE'}
            </StatusBadge>
          </div>
        }
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 text-xs pb-4 border-b border-[#E2E8F0]">
          <div className="lg:col-span-3 space-y-1">
            <label className="block text-[10px] font-bold uppercase text-[#64748B]">Scenario</label>
            <select
              aria-label="Disaster simulation scenario"
              value={selectedScenario}
              disabled={simState?.status === 'RUNNING' || busy}
              onChange={(e) => {
                const next = e.target.value;
                setSelectedScenario(next);
                if (SCENARIO_DEFAULT_LOCATIONS[next]) setSelectedLocationKey(SCENARIO_DEFAULT_LOCATIONS[next]);
              }}
              className="w-full px-3 py-2 rounded-lg border border-[#CBD5E1] bg-white text-[#0F172A] font-medium"
            >
              {scenarios.map((sc) => (
                <option key={sc.key} value={sc.key}>
                  {sc.title}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3 space-y-1">
            <label className="block text-[10px] font-bold uppercase text-[#64748B]">Chennai Location</label>
            <select
              aria-label="Chennai simulation location"
              value={selectedLocationKey}
              disabled={simState?.status === 'RUNNING' || busy}
              onChange={(e) => setSelectedLocationKey(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[#CBD5E1] bg-white text-[#0F172A] font-medium"
            >
              {(simState?.location_presets?.length ? simState.location_presets : FALLBACK_LOCATION_PRESETS).map((loc) => (
                <option key={loc.key} value={loc.key}>
                  {loc.label}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1">
            <label className="block text-[10px] font-bold uppercase text-[#64748B]">Speed</label>
            <select
              aria-label="Simulation speed"
              value={speed}
              onChange={(e) => {
                const v = Number(e.target.value);
                setSpeed(v);
                if (simState?.simulation_id) {
                  runAction(() => api.setSimulationLabSpeed(v));
                }
              }}
              className="w-full px-2.5 py-2 rounded-lg border border-[#CBD5E1] bg-white text-[#0F172A]"
            >
              <option value={1}>1x Normal</option>
              <option value={2}>2x Fast</option>
              <option value={4}>4x Rapid</option>
            </select>
          </div>

          <div className="lg:col-span-1 space-y-1">
            <label className="block text-[10px] font-bold uppercase text-[#64748B]">Radius</label>
            <select
              aria-label="Exposure assessment radius"
              value={radiusM}
              disabled={simState?.status === 'RUNNING'}
              onChange={(e) => setRadiusM(Number(e.target.value))}
              className="w-full px-2 py-2 rounded-lg border border-[#CBD5E1] bg-white text-[#0F172A]"
            >
              <option value={1000}>1 km</option>
              <option value={2000}>2 km</option>
              <option value={3000}>3 km</option>
            </select>
          </div>

          <div className="lg:col-span-3 flex flex-wrap items-end gap-1.5">
            {simState?.status !== 'RUNNING' && simState?.status !== 'PAUSED' ? (
              <ActionButton
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() =>
                  runAction(() =>
                    api.startSimulationLab({
                      scenario_key: selectedScenario,
                      location_key: selectedLocationKey,
                      speed,
                      radius_m: radiusM,
                    })
                  )
                }
              >
                <Play className="w-3.5 h-3.5" />
                <span>Start Demo</span>
              </ActionButton>
            ) : simState?.status === 'RUNNING' ? (
              <ActionButton variant="warning" size="sm" disabled={busy} onClick={() => runAction(() => api.pauseSimulationLab())}>
                <Pause className="w-3.5 h-3.5" />
                <span>Pause</span>
              </ActionButton>
            ) : (
              <ActionButton variant="primary" size="sm" disabled={busy} onClick={() => runAction(() => api.resumeSimulationLab(speed))}>
                <FastForward className="w-3.5 h-3.5" />
                <span>Resume</span>
              </ActionButton>
            )}

            {simState?.simulation_id && (
              <ActionButton variant="secondary" size="sm" disabled={busy} onClick={() => runAction(() => api.replaySimulationLab(speed))}>
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Replay</span>
              </ActionButton>
            )}

            {simState?.simulation_id && !simIsResolved && simState?.status !== 'COMPLETED' && simState?.status !== 'STOPPED' && (
              <ActionButton variant="secondary" size="sm" disabled={busy} onClick={() => runAction(() => api.stepSimulationLab())}>
                <StepForward className="w-3.5 h-3.5" />
                <span>Step +1m</span>
              </ActionButton>
            )}

            {simState?.simulation_id && !simIsResolved && simState?.status !== 'STOPPED' && simState?.status !== 'IDLE' && (
              <ActionButton variant="secondary" size="sm" disabled={busy} onClick={() => runAction(() => api.stopSimulationLab())}>
                <Square className="w-3.5 h-3.5" />
                <span>Stop</span>
              </ActionButton>
            )}

            <ActionButton variant="danger" size="sm" disabled={busy} onClick={() => runAction(() => api.resetSimulationLab())}>
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset</span>
            </ActionButton>
          </div>
        </div>

        {error && (
          <div className="mt-3 p-2.5 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* 2. SIMULATION DASHBOARD METRIC CARDS */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 mt-4">
          <MetricTile label="Active Simulated" value={metrics.active_simulated_disasters ?? 0} tone="warning" icon={Activity} />
          <MetricTile label="Total Detections" value={metrics.total_detections ?? 0} tone="info" icon={ShieldAlert} />
          <MetricTile label="Critical Alerts" value={metrics.critical_alerts ?? 0} tone="danger" icon={Flame} />
          <MetricTile label="Schools Exposed" value={metrics.affected_schools ?? 0} tone="info" icon={School} />
          <MetricTile label="Hospitals Exposed" value={metrics.affected_hospitals ?? 0} tone="danger" icon={Hospital} />
          <MetricTile label="Teams Assigned" value={metrics.response_teams_assigned ?? 0} tone="safe" icon={Truck} />
          <MetricTile
            label="Avg Detection Time"
            value={metrics.avg_simulated_detection_min != null ? `${metrics.avg_simulated_detection_min}m` : '—'}
            tone="neutral"
            icon={Clock}
          />
        </div>
      </Panel>

      {/* Main Workspace: Interactive Map + Telemetry/Evidence/Workflow/Timeline */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left: Simulation Incident Map + Infrastructure Exposure Inspector */}
        <div className="xl:col-span-7 space-y-4">
          <div className="bg-white border border-[#E2E8F0] rounded-xl overflow-hidden shadow-2xs">
            <div className="p-3 bg-[#F8FAFC] border-b border-[#E2E8F0] flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 font-bold text-[#0F172A]">
                <MapPin className="w-4 h-4 text-[#DC2626]" />
                <span>{scenario?.title || 'Select and start a Chennai disaster scenario'}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setBaseStyle('natural')}
                  className={`px-2 py-1 rounded text-[11px] font-semibold border cursor-pointer ${
                    baseStyle === 'natural' ? 'bg-[#0F766E] text-white border-[#0F766E]' : 'bg-white text-[#334155] border-[#CBD5E1]'
                  }`}
                >
                  Natural Satellite
                </button>
                <button
                  type="button"
                  onClick={() => setBaseStyle('street')}
                  className={`px-2 py-1 rounded text-[11px] font-semibold border cursor-pointer ${
                    baseStyle === 'street' ? 'bg-[#0F766E] text-white border-[#0F766E]' : 'bg-white text-[#334155] border-[#CBD5E1]'
                  }`}
                >
                  Street Map
                </button>
              </div>
            </div>

            <div className="relative h-[440px] w-full">
              <MapContainer
                center={center}
                zoom={14}
                preferCanvas={true}
                zoomAnimation={true}
                markerZoomAnimation={true}
                bounceAtZoomLimits={false}
                className="h-full w-full z-0"
              >
                <MapResizeObserver />
                <SimMapCenterer center={center} triggerKey={simState?.simulation_id || selectedScenario} />

                <TileLayer
                  key={baseStyle}
                  url={
                    baseStyle === 'natural'
                      ? 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg'
                      : 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
                  }
                  maxNativeZoom={baseStyle === 'natural' ? 15 : 19}
                  maxZoom={19}
                  keepBuffer={6}
                  updateWhenZooming={false}
                  updateWhenIdle={true}
                  crossOrigin="anonymous"
                />

                <SimulationOverlayLayer
                  simulationState={
                    simIsResolved && simState
                      ? { ...simState, status: 'RESOLVED', resolved: true }
                      : simState
                  }
                  teams={teams}
                />
              </MapContainer>
            </div>

            {/* Hazard Colour & Symbology Legend */}
            <div className="p-3 bg-[#F8FAFC] border-t border-[#E2E8F0] flex flex-wrap items-center gap-3 text-[11px]">
              <span className="font-bold text-[#475569]">Hazard Legend:</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#EAB308]" /> Low</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#EA580C]" /> Moderate</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#DC2626]" /> High</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#991B1B]" /> Critical</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#7C3AED]" /> Synthetic Satellite Footprint (SIMULATED)</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#15803D]" /> Shelters & Teams</span>
            </div>
          </div>

          {/* 7. INFRASTRUCTURE EXPOSURE ASSESSMENT */}
          {impact && (
            <Panel
              title="Simulated Infrastructure Impact Assessment (Real Chennai GIS Assets)"
              subtitle={`Assets within ${impact.radius_m} m radius — highlights exact polygon intersection vs nearby exposure`}
              icon={School}
            >
              <div className="flex flex-wrap gap-1.5 mb-3">
                {EXPOSURE_TABS.map((t) => {
                  const total = impact.counts?.[t.key] ?? 0;
                  const inter = impact.intersecting_counts?.[t.key] ?? 0;
                  return (
                    <button
                      key={t.key}
                      type="button"
                      onClick={() => setActiveExposureTab(t.key)}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold border cursor-pointer ${
                        activeExposureTab === t.key
                          ? 'bg-[#0F766E] text-white border-[#0F766E]'
                          : 'bg-[#F8FAFC] text-[#334155] border-[#CBD5E1]'
                      }`}
                    >
                      {t.label}: {total} {inter > 0 ? `(${inter} inside)` : ''}
                    </button>
                  );
                })}
              </div>

              {impactNearbyList.length === 0 ? (
                <div className="text-xs text-[#64748B] py-4 text-center">
                  No matching {activeExposureTab} assets found inside this radius.
                </div>
              ) : (
                <div className="max-h-56 overflow-y-auto divide-y divide-[#E2E8F0] border border-[#E2E8F0] rounded-lg text-xs">
                  {impactNearbyList.map((item, i) => (
                    <div key={`${item.geo_id || item.id || i}`} className="px-3 py-2 flex items-center justify-between gap-2 bg-white">
                      <div className="min-w-0">
                        <div className="font-semibold text-[#0F172A] truncate">{item.name || 'Unnamed Feature'}</div>
                        <div className="text-[11px] text-[#64748B] truncate">
                          {[item.venue_type || item.transit_mode || item.subcategory, item.taluk ? `${item.taluk} Taluk` : null, item.district || item.zone || 'Chennai'].filter(Boolean).join(' • ')} • {item.distance_m} m from simulation epicenter
                          {item.capacity != null ? ` • Listed cap: ${item.capacity} (not live occupancy)` : ''}
                        </div>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 border ${
                          item.intersects_polygon
                            ? 'bg-[#DC2626]/12 text-[#B91C1C] border-[#DC2626]/30'
                            : 'bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]'
                        }`}
                      >
                        {item.intersects_polygon ? 'INTERSECTS POLYGON' : 'NEARBY'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          )}
        </div>

        {/* Right: Rule Engine Evidence, Synthetic Satellite Obs, Automated Response Workflow & Timeline */}
        <div className="xl:col-span-5 space-y-4">
          {/* 3. DETECTION ENGINE & TELEMETRY */}
          <div className="p-4 rounded-xl bg-white border border-[#E2E8F0] space-y-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="font-bold text-[#0F172A] flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-[#D97706]" />
                <span>Rule-Based Detection Engine</span>
              </div>
              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${riskStyle.badgeClass}`}>
                {detection ? `${detection.severity} • ${Math.round(detection.confidence_score * 100)}% Conf` : 'STANDBY'}
              </span>
            </div>

            {telemetry && (
              <div className="grid grid-cols-3 gap-2">
                <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B]">Rainfall</div>
                  <div className="font-bold text-[#0F172A]">{telemetry.rainfall_mm_hr} mm/h</div>
                </div>
                <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B]">Water Level</div>
                  <div className="font-bold text-[#0F172A]">{telemetry.water_level_m} m (+{telemetry.water_rise_m_per_step})</div>
                </div>
                <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B]">Wind / Thermal</div>
                  <div className="font-bold text-[#0F172A]">
                    {telemetry.thermal_hotspots_count > 0
                      ? `${telemetry.thermal_hotspots_count} px (${telemetry.max_frp_mw}MW)`
                      : `${telemetry.wind_speed_kmh} km/h`}
                  </div>
                </div>
              </div>
            )}

            {detection && (
              <div className="space-y-1.5">
                <div className="text-[10px] font-bold uppercase text-[#64748B]">{detection.engine_label}</div>
                <ul className="list-disc pl-4 space-y-0.5 text-[#334155]">
                  {detection.evidence.map((ev, idx) => (
                    <li key={idx}>{ev}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* 4. SIMULATED SATELLITE OBSERVATION */}
          {satObs && (
            <div className="p-4 rounded-xl bg-[#FAF5FF] border border-[#DDD6FE] space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="font-bold text-[#5B21B6] flex items-center gap-1.5">
                  <Satellite className="w-4 h-4" />
                  <span>Simulated Satellite Observation</span>
                </div>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#7C3AED] text-white">
                  SIMULATED DATA
                </span>
              </div>
              <div className="text-[#4C1D95] space-y-0.5 text-[11px]">
                <div>Sensor: <strong>{satObs.sensor}</strong> ({satObs.pass_id})</div>
                <div>Classification: <strong>{satObs.hazard_classification}</strong></div>
                <div>Sim Timestamp: <strong>{satObs.observation_timestamp}</strong> • Freshness: {satObs.freshness}</div>
                <div className="text-[10px] font-semibold pt-1">{satObs.data_label}</div>
              </div>
            </div>
          )}

          {/* 8. AUTOMATED OFFICER RESPONSE WORKFLOW */}
          <div className="p-4 rounded-xl bg-white border border-[#E2E8F0] space-y-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="font-bold text-[#0F172A] flex items-center gap-1.5">
                <RouteIcon className="w-4 h-4 text-[#0F766E]" />
                <span>Automated Alert & Officer Response</span>
              </div>
              {linkedIncident && (
                <StatusBadge tone={linkedIncident.status === 'RESOLVED' ? 'safe' : 'danger'}>
                  #{linkedIncident.id} • {linkedIncident.status}
                </StatusBadge>
              )}
            </div>

            {!linkedIncident ? (
              <div className="text-[#64748B] text-[11px]">
                When the simulation crosses detection thresholds, an automatic simulated alert and Incident record appear here and on the Officer Portal in real time.
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] space-y-1">
                  <div className="font-bold text-[#0F172A]">{linkedIncident.title}</div>
                  <div className="text-[#475569]">
                    Severity: <strong>{linkedIncident.severity}</strong> • Risk: <strong>{linkedIncident.risk_score}/100</strong> • ETA: <strong>{linkedIncident.eta_minutes ? `${linkedIncident.eta_minutes} min (DEMO)` : 'Pending Dispatch'}</strong>
                  </div>
                  <div className="text-[#64748B]">
                    {linkedIncident.acknowledged_at
                      ? `Acknowledged by ${linkedIncident.acknowledged_by}`
                      : 'Awaiting officer acknowledgement'}
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {!linkedIncident.acknowledged_at && (
                    <ActionButton
                      variant="primary"
                      size="xs"
                      disabled={busy}
                      onClick={() => runAction(() => api.acknowledgeSimulatedIncident(linkedIncident.id))}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Acknowledge Alert</span>
                    </ActionButton>
                  )}

                  {!timeline.some((t) => t.label === 'Detection verified by officer') && (
                    <ActionButton
                      variant="warning"
                      size="xs"
                      disabled={busy}
                      onClick={() => runAction(() => api.verifySimulatedIncident(linkedIncident.id))}
                    >
                      <ShieldAlert className="w-3.5 h-3.5" />
                      <span>Verify Detection</span>
                    </ActionButton>
                  )}

                  {onSelectIncidentAndOpenMap && (
                    <ActionButton
                      variant="secondary"
                      size="xs"
                      onClick={() => onSelectIncidentAndOpenMap(linkedIncident)}
                    >
                      <MapPin className="w-3.5 h-3.5 text-[#0F766E]" />
                      <span>Open Live Chennai Map</span>
                    </ActionButton>
                  )}
                </div>

                <div className="pt-2 border-t border-[#E2E8F0] space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Select rescue team for dispatch"
                      value={selectedTeamId}
                      onChange={(e) => setSelectedTeamId(e.target.value)}
                      className="flex-1 min-w-[160px] px-2.5 py-1.5 rounded border border-[#CBD5E1] bg-white text-[11px]"
                    >
                      {availableTeams.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.team_type} • {t.status})
                        </option>
                      ))}
                    </select>
                    <ActionButton
                      variant="secondary"
                      size="xs"
                      disabled={busy || linkedIncident.status === 'RESOLVED'}
                      onClick={() =>
                        runAction(() =>
                          api.assignSimulatedIncident(
                            linkedIncident.id,
                            selectedTeamId ? Number(selectedTeamId) : null
                          )
                        )
                      }
                    >
                      <span>Assign Team</span>
                    </ActionButton>
                    <ActionButton
                      variant="primary"
                      size="xs"
                      disabled={busy || linkedIncident.status === 'RESOLVED'}
                      onClick={() =>
                        runAction(() =>
                          api.dispatchSimulatedIncident(
                            linkedIncident.id,
                            selectedTeamId ? Number(selectedTeamId) : null
                          )
                        )
                      }
                    >
                      <Truck className="w-3.5 h-3.5" />
                      <span>Dispatch (DEMO)</span>
                    </ActionButton>
                  </div>

                  {simVehicle && (
                    <div className="p-2.5 rounded-lg bg-[#FFFBEB] border border-[#FDE68A] text-[11px] space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-[#92400E]">SIMULATED TRACKING — {simVehicle.unit_name}</span>
                        <span className="px-1.5 py-0.5 rounded bg-[#F59E0B]/20 text-[#92400E] font-bold">
                          {simVehicle.tracking_status}
                        </span>
                      </div>
                      <div className="text-[#78350F] tabular-nums">
                        Pos: {Number(simVehicle.current_latitude).toFixed(5)}, {Number(simVehicle.current_longitude).toFixed(5)} • Heading{' '}
                        {simVehicle.heading_deg ?? 0}° • Remaining: <strong>{simVehicle.remaining_distance_km ?? '—'} km</strong> • ETA:{' '}
                        <strong>{simVehicle.eta_minutes ?? '—'} min</strong> ({Math.round((simVehicle.progress || 0) * 100)}%)
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {simVehicle.tracking_status !== 'ARRIVED' && simVehicle.tracking_status !== 'RESOLVED' && (
                          <ActionButton
                            variant="secondary"
                            size="xs"
                            disabled={busy}
                            onClick={() => runAction(() => api.stepSimulatedVehicle())}
                          >
                            <StepForward className="w-3 h-3" />
                            <span>Step Truck Along Route</span>
                          </ActionButton>
                        )}
                        <ActionButton
                          variant="secondary"
                          size="xs"
                          onClick={() => setShowCitizenPreview((v) => !v)}
                        >
                          <MapPin className="w-3 h-3 text-[#0F766E]" />
                          <span>{showCitizenPreview ? 'Hide Citizen Preview' : 'Citizen Demo Tracking View'}</span>
                        </ActionButton>
                      </div>
                    </div>
                  )}

                  {showCitizenPreview && citizenPreviewResponse && (
                    <div className="rounded-lg border-2 border-[#C084FC] bg-[#FAF5FF] p-2.5 space-y-2">
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="font-bold text-[#5B21B6]">
                          CITIZEN VIEW SYNC PREVIEW (SIMULATED TRACKING — NOT REAL EMERGENCY)
                        </span>
                        <span className="font-semibold text-[#0F766E]">
                          ETA {citizenPreviewResponse.road_eta_minutes} min • {citizenPreviewResponse.road_travel_distance_km} km
                        </span>
                      </div>
                      <CitizenLiveTrackingMap
                        destinationLat={center[0]}
                        destinationLng={center[1]}
                        locationLabel={scenario?.location || 'Simulated Incident'}
                        response={citizenPreviewResponse}
                        isGpsStale={false}
                      />
                    </div>
                  )}

                  {linkedIncident.team_assignments?.length > 0 && linkedIncident.status !== 'RESOLVED' && (
                    <div className="flex flex-wrap gap-1.5">
                      <ActionButton
                        variant="secondary"
                        size="xs"
                        disabled={busy}
                        onClick={() => runAction(() => api.updateSimulatedIncidentStatus(linkedIncident.id, 'EN_ROUTE'))}
                      >
                        Mark En Route
                      </ActionButton>
                      <ActionButton
                        variant="warning"
                        size="xs"
                        disabled={busy}
                        onClick={() => runAction(() => api.updateSimulatedIncidentStatus(linkedIncident.id, 'ARRIVED'))}
                      >
                        Mark Arrived
                      </ActionButton>
                      <ActionButton
                        variant="safe"
                        size="xs"
                        disabled={busy}
                        onClick={() => runAction(() => api.updateSimulatedIncidentStatus(linkedIncident.id, 'RESOLVED'))}
                      >
                        Complete Response
                      </ActionButton>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* 9. DYNAMIC SIMULATION CLOCK TIMELINE */}
          <div className="p-4 rounded-xl bg-white border border-[#E2E8F0] space-y-2.5 text-xs">
            <div className="flex items-center justify-between">
              <div className="font-bold text-[#0F172A] flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-[#0F766E]" />
                <span>Simulation Event Timeline (Clock-Derived)</span>
              </div>
              <span className="text-[10px] text-[#64748B]">All times from Sim Clock</span>
            </div>

            {timeline.length === 0 ? (
              <div className="text-[11px] text-[#64748B] py-3 text-center">
                Start a simulation to record live chronological clock milestones.
              </div>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {timeline.map((item) => (
                  <div key={item.id} className="flex items-start gap-2.5">
                    <span className="px-1.5 py-0.5 rounded bg-[#F1F5F9] border border-[#CBD5E1] text-[10px] font-bold tabular-nums text-[#0F172A] shrink-0">
                      {item.sim_time_hhmm}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="font-semibold text-[#0F172A] flex items-center gap-1.5">
                        <Radio className="w-3 h-3 text-[#0F766E] shrink-0" />
                        <span>{item.label}</span>
                      </div>
                      <div className="text-[11px] text-[#64748B]">{item.detail}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
