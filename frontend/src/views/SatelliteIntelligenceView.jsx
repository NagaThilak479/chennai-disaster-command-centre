import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  CloudRain,
  Compass,
  Droplets,
  FastForward,
  Flame,
  FlaskConical,
  Globe,
  MapPin,
  Navigation,
  Pause,
  Play,
  Radio,
  RefreshCw,
  RotateCcw,
  Satellite,
  ShieldAlert,
  Square,
  StepForward,
  Truck,
} from 'lucide-react';
import { api } from '../services/api';
import SatelliteIntelMap from '../components/map/SatelliteIntelMap';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';
import {
  EPISTEMIC_LABELS,
  classifyFeedFreshness,
  formatUtcTimestamp,
} from '../utils/satelliteIntelHelpers';

const CLIENT_INTEL_TTL_MS = 30000;

const DEMO_QUICK_SCENARIOS = [
  { key: 'urban_flood', label: 'Flood — Urban Flooding', defaultLocationKey: 'adyar_kotturpuram' },
  { key: 'flash_flood', label: 'Flash Flood — Surge Drain', defaultLocationKey: 'velachery_drain' },
  { key: 'fire_emergency', label: 'Fire — Thermal Hotspot Cluster', defaultLocationKey: 'guindy_estate' },
  { key: 'cyclone_impact', label: 'Cyclone — Coastal Storm Impact', defaultLocationKey: 'marina_santhome' },
  { key: 'multi_hazard', label: 'Multi-Hazard — Flood + Thermal', defaultLocationKey: 'tnagar_usman' },
];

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

export default function SatelliteIntelligenceView({
  incidents = [],
  complaints = [],
  satelliteAlerts = [],
  teams = [],
  focusedSatAlertRef = null,
  initialSelectedRef = null,
  liveSimState = null,
  onSyncCoreData,
  onVerifySatelliteAlert,
  onSelectIncidentAndOpenMap,
  onJumpToTracking,
}) {
  const orderedComplaints = useMemo(
    () =>
      [...complaints]
        .filter((c) => c.status !== 'REJECTED')
        .sort((a, b) => new Date(b.submitted_at || 0) - new Date(a.submitted_at || 0)),
    [complaints]
  );

  const [selectedRef, setSelectedRef] = useState(initialSelectedRef);
  useEffect(() => {
    if (initialSelectedRef) setSelectedRef(initialSelectedRef);
  }, [initialSelectedRef]);

  const focusedSatAlert = useMemo(() => {
    if (!focusedSatAlertRef) return null;
    return satelliteAlerts.find((a) => a.alert_ref === focusedSatAlertRef) || null;
  }, [satelliteAlerts, focusedSatAlertRef]);

  const activeComplaint = useMemo(() => {
    if (orderedComplaints.length === 0) return null;
    return orderedComplaints.find((c) => c.complaint_ref === selectedRef) || orderedComplaints[0];
  }, [orderedComplaints, selectedRef]);

  // Quick "Simulate a Demo" embedded interactive controls inside Satellite Intelligence
  const [showDemoPanel, setShowDemoPanel] = useState(Boolean(liveSimState?.simulation_id));
  const [demoScenario, setDemoScenario] = useState('urban_flood');
  const [demoLocationKey, setDemoLocationKey] = useState('adyar_kotturpuram');
  const [demoSpeed, setDemoSpeed] = useState(1);
  const [demoTeamId, setDemoTeamId] = useState('');
  const [demoState, setDemoState] = useState(liveSimState);
  const [demoBusy, setDemoBusy] = useState(false);

  const locationPresets = demoState?.location_presets?.length
    ? demoState.location_presets
    : FALLBACK_LOCATION_PRESETS;

  const demoAvailableTeams = useMemo(
    () => teams.filter((t) => t.status === 'AVAILABLE' || t.status === 'ASSIGNED' || t.status === 'EN_ROUTE'),
    [teams]
  );

  useEffect(() => {
    if (!demoTeamId && demoAvailableTeams.length > 0) {
      setDemoTeamId(String(demoAvailableTeams[0].id));
    }
  }, [demoAvailableTeams, demoTeamId]);

  useEffect(() => {
    if (liveSimState) {
      setDemoState(liveSimState);
      if (liveSimState.simulation_id) setShowDemoPanel(true);
    }
  }, [liveSimState]);

  const refreshDemoState = useCallback(async () => {
    try {
      const s = await api.getSimulationLabState();
      setDemoState(s);
    } catch {
      // ignore background poll error
    }
  }, []);

  const linkedSimResolved = useMemo(() => {
    if (!demoState?.created_incident_id) return false;
    const found = incidents.find((i) => i.id === demoState.created_incident_id);
    return found?.status === 'RESOLVED';
  }, [incidents, demoState?.created_incident_id]);

  const demoIsResolved = demoState?.status === 'RESOLVED' || Boolean(demoState?.resolved) || linkedSimResolved;

  const demoVehicleMoving = Boolean(
    !demoIsResolved &&
      demoState?.simulated_vehicle &&
      demoState?.simulated_vehicle?.tracking_status !== 'ARRIVED' &&
      demoState?.simulated_vehicle?.tracking_status !== 'RESOLVED'
  );

  useEffect(() => {
    if (!showDemoPanel || demoIsResolved) return undefined;
    refreshDemoState();
    const timer =
      demoState?.status === 'RUNNING' || demoVehicleMoving
        ? setInterval(refreshDemoState, 1800)
        : null;
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [showDemoPanel, demoIsResolved, demoState?.status, demoVehicleMoving, refreshDemoState]);

  const runDemoAction = async (fn) => {
    setDemoBusy(true);
    try {
      const updated = await fn();
      setDemoState(updated);
      await onSyncCoreData?.();
    } finally {
      setDemoBusy(false);
    }
  };

  const [imageryDate, setImageryDate] = useState('');
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const reqSeqRef = useRef(0);
  const abortRef = useRef(null);
  const cacheRef = useRef(new Map());

  const activeRef = activeComplaint?.complaint_ref || null;
  const activeTarget = useMemo(() => {
    if (focusedSatAlert) {
      return {
        kind: 'satellite_alert',
        key: `sat:${focusedSatAlert.alert_ref}`,
        lat: focusedSatAlert.latitude,
        lng: focusedSatAlert.longitude,
        category: focusedSatAlert.disaster_type,
        severity: focusedSatAlert.confidence,
        label: focusedSatAlert.title,
      };
    }
    if (activeComplaint) {
      return {
        kind: 'complaint',
        key: `cmp:${activeComplaint.complaint_ref}`,
        lat: activeComplaint.latitude,
        lng: activeComplaint.longitude,
        category: activeComplaint.disaster_category,
        severity: activeComplaint.urgency,
        label: activeComplaint.place_name || activeComplaint.location_label,
      };
    }
    return null;
  }, [focusedSatAlert, activeComplaint]);

  const mapTargetComplaint = useMemo(() => {
    if (focusedSatAlert) {
      return {
        complaint_ref: focusedSatAlert.alert_ref,
        latitude: focusedSatAlert.latitude,
        longitude: focusedSatAlert.longitude,
        place_name: focusedSatAlert.locality,
        formatted_address: focusedSatAlert.title,
        disaster_category: focusedSatAlert.disaster_type,
        status: focusedSatAlert.verification_status,
        location_source: focusedSatAlert.satellite_source,
      };
    }
    return activeComplaint;
  }, [focusedSatAlert, activeComplaint]);

  const fetchIntel = useCallback(async (target, dateStr, { force = false } = {}) => {
    if (!target) {
      setPayload(null);
      return;
    }

    const cacheKey = `${target.key}|${dateStr || 'latest'}`;
    if (!force) {
      const hit = cacheRef.current.get(cacheKey);
      if (hit && Date.now() - hit.storedAt < CLIENT_INTEL_TTL_MS) {
        setPayload(hit.data);
        setError('');
        return;
      }
    }

    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++reqSeqRef.current;

    setLoading(true);
    setError('');
    try {
      let data;
      if (target.kind === 'complaint') {
        data = await api.getComplaintSatelliteIntelligence(activeRef, dateStr || null, {
          signal: controller.signal,
        });
      } else {
        const satIntel = await api.getSatelliteOverview(target.lat, target.lng, {
          imageryDate: dateStr || null,
          disasterCategory: target.category,
          severityReported: target.severity,
        });
        data = {
          coordinates_available: Number.isFinite(Number(target.lat)) && Number.isFinite(Number(target.lng)),
          satellite_intelligence: satIntel,
          operational_timeline: [],
        };
      }
      if (reqSeqRef.current === seq) {
        cacheRef.current.set(cacheKey, { data, storedAt: Date.now() });
        setPayload(data);
      }
    } catch (err) {
      if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') {
        return;
      }
      if (reqSeqRef.current === seq) {
        setError(err?.message || 'Satellite intelligence service temporarily unavailable.');
      }
    } finally {
      if (reqSeqRef.current === seq) {
        setLoading(false);
      }
    }
  }, [activeRef]);

  useEffect(() => {
    fetchIntel(activeTarget, imageryDate);
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [activeTarget, imageryDate, fetchIntel]);

  const intel = payload?.satellite_intelligence || null;
  const coordsAvailable = payload
    ? Boolean(payload.coordinates_available)
    : Boolean(
        activeComplaint &&
          activeComplaint.latitude !== null &&
          activeComplaint.longitude !== null &&
          Number.isFinite(Number(activeComplaint.latitude)) &&
          Number.isFinite(Number(activeComplaint.longitude))
      );

  const track = payload?.complaint?.response_track || activeComplaint?.response_track || null;
  const timeline = payload?.operational_timeline || [];

  const floodDet = intel?.flood_detection || null;
  const fireDet = intel?.fire_detection || intel?.thermal_hotspots || null;
  const cycloneRain = intel?.cyclone_and_rainfall || null;
  const rainAcc = cycloneRain?.rainfall_accumulation || null;
  const gdacs = cycloneRain?.gdacs_cyclones || null;
  const radar = intel?.weather_radar || null;
  const eonet = intel?.natural_hazard_events || null;
  const copernicus = intel?.copernicus_ems || null;
  const infra = intel?.infrastructure_exposure || null;
  const advisory = intel?.model_assessment || null;
  const evidence = intel?.evidence_panel || null;

  const sarFreshness = classifyFeedFreshness({
    isLive: false,
    freshnessTier: floodDet?.sar_layer?.freshness_tier || 'UNAVAILABLE',
    status: floodDet?.sar_layer?.status || 'UNAVAILABLE',
  });

  const isFieldLive = Boolean(
    track &&
      track.gps_available &&
      !track.is_simulated &&
      track.response_status !== 'RESOLVED' &&
      track.response_status !== 'CANCELLED'
  );

  return (
    <div className="space-y-5">
      <Panel
        title="SATELLITE & DISASTER INTELLIGENCE"
        subtitle="Natural-colour Sentinel-2 / Maxar basemap, Sentinel-1 SAR flood extent, FIRMS fire anomalies, GDACS cyclone cones & Open-Meteo rainfall accumulation"
        icon={Satellite}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <ActionButton
              variant={showDemoPanel ? 'warning' : 'primary'}
              size="xs"
              onClick={() => setShowDemoPanel((v) => !v)}
            >
              <FlaskConical className="w-3.5 h-3.5" />
              <span>Simulate a Demo</span>
            </ActionButton>
            {orderedComplaints.length > 0 && !focusedSatAlert && (
              <select
                aria-label="Select emergency report for satellite intelligence"
                value={activeComplaint?.complaint_ref || ''}
                onChange={(e) => setSelectedRef(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] text-xs font-medium text-[#1E293B]"
              >
                {orderedComplaints.map((c) => (
                  <option key={c.complaint_ref} value={c.complaint_ref}>
                    {c.complaint_ref} — {c.disaster_category} ({c.place_name || c.location_label})
                  </option>
                ))}
              </select>
            )}
            <ActionButton
              variant="secondary"
              size="xs"
              disabled={loading || !activeTarget}
              onClick={() => fetchIntel(activeTarget, imageryDate, { force: true })}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh Intel</span>
            </ActionButton>
          </div>
        }
      >
        {/* Embedded Live Interactive "Simulate a Demo" HUD */}
        {showDemoPanel && (
          <div className="mb-4 p-4 rounded-xl bg-[#FAF5FF] border-2 border-[#A855F7] space-y-3 text-xs shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold text-[#5B21B6]">
                <FlaskConical className="w-4 h-4 shrink-0" />
                <span>SIMULATION MODE — SIMULATED DATA (NOT A REAL EMERGENCY)</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {demoState?.simulation_id && (
                  <span className="px-2 py-0.5 rounded-full bg-[#EDE9FE] border border-[#C4B5FD] text-[#5B21B6] text-[10px] font-bold tabular-nums">
                    Elapsed: {demoState.elapsed_minutes ?? demoState.step_index ?? 0}m • Step {demoState.step_index ?? 0}/{demoState.max_steps ?? 7}
                  </span>
                )}
                <span className="px-2.5 py-0.5 rounded-full bg-[#7C3AED] text-white text-[10px] font-bold">
                  {demoState?.status || 'IDLE'} {demoState?.current_sim_hhmm ? `• ${demoState.current_sim_hhmm} UTC` : ''}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center">
              <div className="md:col-span-4">
                <label className="block text-[10px] font-bold uppercase text-[#6D28D9] mb-0.5">
                  Disaster Scenario
                </label>
                <select
                  aria-label="Select demo disaster scenario"
                  value={demoScenario}
                  disabled={demoBusy || demoState?.status === 'RUNNING'}
                  onChange={(e) => {
                    const nextKey = e.target.value;
                    setDemoScenario(nextKey);
                    const scObj = DEMO_QUICK_SCENARIOS.find((s) => s.key === nextKey);
                    if (scObj?.defaultLocationKey) setDemoLocationKey(scObj.defaultLocationKey);
                  }}
                  className="w-full px-3 py-1.5 rounded-lg border border-[#D8B4FE] bg-white text-[#1E293B] font-medium"
                >
                  {DEMO_QUICK_SCENARIOS.map((sc) => (
                    <option key={sc.key} value={sc.key}>
                      {sc.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-4">
                <label className="block text-[10px] font-bold uppercase text-[#6D28D9] mb-0.5">
                  Chennai Location
                </label>
                <select
                  aria-label="Select Chennai simulation location"
                  value={demoLocationKey}
                  disabled={demoBusy || demoState?.status === 'RUNNING'}
                  onChange={(e) => setDemoLocationKey(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-[#D8B4FE] bg-white text-[#1E293B] font-medium"
                >
                  {locationPresets.map((loc) => (
                    <option key={loc.key} value={loc.key}>
                      {loc.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-4">
                <label className="block text-[10px] font-bold uppercase text-[#6D28D9] mb-0.5">
                  Playback Speed
                </label>
                <div className="flex items-center gap-1">
                  {[1, 2, 4].map((spd) => (
                    <button
                      key={spd}
                      type="button"
                      disabled={demoBusy}
                      onClick={() => {
                        setDemoSpeed(spd);
                        if (demoState?.simulation_id) {
                          runDemoAction(() => api.setSimulationLabSpeed(spd));
                        }
                      }}
                      className={`flex-1 py-1.5 rounded-lg border font-bold text-[11px] cursor-pointer ${
                        demoSpeed === spd
                          ? 'bg-[#7C3AED] text-white border-[#7C3AED]'
                          : 'bg-white text-[#5B21B6] border-[#D8B4FE]'
                      }`}
                    >
                      {spd}x
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {demoState?.status === 'PAUSED' ? (
                <ActionButton
                  variant="primary"
                  size="xs"
                  disabled={demoBusy}
                  onClick={() => runDemoAction(() => api.resumeSimulationLab(demoSpeed))}
                >
                  <FastForward className="w-3.5 h-3.5" />
                  <span>Resume</span>
                </ActionButton>
              ) : (
                <ActionButton
                  variant="primary"
                  size="xs"
                  disabled={demoBusy || demoState?.status === 'RUNNING'}
                  onClick={() =>
                    runDemoAction(() =>
                      api.startSimulationLab({
                        scenario_key: demoScenario,
                        location_key: demoLocationKey,
                        speed: demoSpeed,
                        radius_m: 2000,
                      })
                    )
                  }
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>Start Demo</span>
                </ActionButton>
              )}

              <ActionButton
                variant="warning"
                size="xs"
                disabled={demoBusy || demoState?.status !== 'RUNNING'}
                onClick={() => runDemoAction(() => api.pauseSimulationLab())}
              >
                <Pause className="w-3.5 h-3.5" />
                <span>Pause</span>
              </ActionButton>

              {demoState?.simulation_id && (
                <ActionButton
                  variant="secondary"
                  size="xs"
                  disabled={demoBusy}
                  onClick={() => runDemoAction(() => api.replaySimulationLab(demoSpeed))}
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Replay</span>
                </ActionButton>
              )}

              {demoState?.simulation_id && !demoIsResolved && demoState?.status !== 'COMPLETED' && demoState?.status !== 'STOPPED' && (
                <ActionButton
                  variant="secondary"
                  size="xs"
                  disabled={demoBusy}
                  onClick={() => runDemoAction(() => api.stepSimulationLab())}
                >
                  <StepForward className="w-3.5 h-3.5" />
                  <span>Step +1m</span>
                </ActionButton>
              )}

              <ActionButton
                variant="secondary"
                size="xs"
                disabled={demoBusy || demoIsResolved || !demoState?.simulation_id || demoState?.status === 'IDLE' || demoState?.status === 'STOPPED'}
                onClick={() => runDemoAction(() => api.stopSimulationLab())}
              >
                <Square className="w-3.5 h-3.5" />
                <span>Stop</span>
              </ActionButton>

              <ActionButton
                variant="danger"
                size="xs"
                disabled={demoBusy}
                onClick={() => runDemoAction(() => api.resetSimulationLab())}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset</span>
              </ActionButton>
            </div>

            {demoState?.simulation_id && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 pt-1">
                {/* Live Telemetry & Hazard Summary */}
                <div className="lg:col-span-4 p-3 rounded-lg bg-white border border-[#E9D5FF] space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase text-[#6D28D9]">
                      Live Simulation Telemetry
                    </span>
                    <StatusBadge
                      tone={
                        demoState.detection?.severity === 'CRITICAL' || demoState.detection?.severity === 'HIGH'
                          ? 'danger'
                          : 'warning'
                      }
                    >
                      {demoState.detection?.severity || 'MONITORING'} •{' '}
                      {Math.round((demoState.detection?.confidence_score || 0) * 100)}%
                    </StatusBadge>
                  </div>
                  <div className="text-[11px] font-semibold text-[#0F172A]">
                    {demoState.scenario?.disaster_type} @ {demoState.scenario?.location}
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 text-[11px] text-[#334155] tabular-nums">
                    <div>Rain: <strong>{demoState.telemetry?.rainfall_mm_hr ?? 0} mm/h</strong></div>
                    <div>Water: <strong>{demoState.telemetry?.water_level_m ?? 0} m</strong></div>
                    <div>Wind: <strong>{demoState.telemetry?.wind_speed_kmh ?? 0} km/h</strong></div>
                    <div>
                      Area: <strong>{demoState.telemetry?.affected_area_km2 ?? demoState.telemetry?.inundation_area_km2 ?? 0} km²</strong>
                    </div>
                  </div>
                  {demoState.telemetry?.thermal_hotspots_count > 0 && (
                    <div className="text-[11px] font-semibold text-[#C2410C]">
                      Thermal Clusters: {demoState.telemetry.thermal_hotspots_count} • Max {demoState.telemetry.max_brightness_k} K ({demoState.telemetry.max_frp_mw} MW)
                    </div>
                  )}
                  <div className="text-[11px] text-[#475569] pt-0.5 border-t border-[#F1F5F9]">
                    Exposed GIS: Schools &amp; Colleges <strong>{demoState.impact?.counts?.schools ?? 0}</strong> ({demoState.impact?.intersecting_counts?.schools ?? 0} inside) • Hospitals{' '}
                    <strong>{demoState.impact?.counts?.hospitals ?? 0}</strong> • Venues <strong>{demoState.impact?.counts?.public_gathering_venues ?? 0}</strong> • Transport{' '}
                    <strong>{demoState.impact?.counts?.transport_hubs ?? 0}</strong> • Govt <strong>{demoState.impact?.counts?.government_buildings ?? 0}</strong>
                  </div>
                </div>

                {/* Officer Response & Live Simulated Truck Control */}
                <div className="lg:col-span-4 p-3 rounded-lg bg-white border border-[#E9D5FF] space-y-2">
                  <div className="text-[10px] font-bold uppercase text-[#6D28D9]">
                    Officer Alert & 3D Truck Dispatch (DEMO)
                  </div>
                  {demoState.created_incident_id ? (
                    <div className="space-y-2">
                      <div className="flex flex-wrap gap-1">
                        <ActionButton
                          variant="safe"
                          size="xs"
                          disabled={demoBusy}
                          onClick={() =>
                            runDemoAction(() => api.acknowledgeSimulatedIncident(demoState.created_incident_id))
                          }
                        >
                          <CheckCircle2 className="w-3 h-3" />
                          <span>Acknowledge #{demoState.created_incident_id}</span>
                        </ActionButton>
                        <ActionButton
                          variant="warning"
                          size="xs"
                          disabled={demoBusy}
                          onClick={() =>
                            runDemoAction(() => api.verifySimulatedIncident(demoState.created_incident_id))
                          }
                        >
                          <span>Verify</span>
                        </ActionButton>
                        {onSelectIncidentAndOpenMap && (
                          <ActionButton
                            variant="secondary"
                            size="xs"
                            onClick={() =>
                              onSelectIncidentAndOpenMap({
                                id: demoState.created_incident_id,
                                latitude: demoState.scenario?.latitude,
                                longitude: demoState.scenario?.longitude,
                              })
                            }
                          >
                            <MapPin className="w-3 h-3 text-[#0F766E]" />
                            <span>Live Map</span>
                          </ActionButton>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        <select
                          aria-label="Select demo rescue team"
                          value={demoTeamId}
                          onChange={(e) => setDemoTeamId(e.target.value)}
                          className="flex-1 min-w-[130px] px-2 py-1 rounded border border-[#CBD5E1] bg-white text-[11px]"
                        >
                          {demoAvailableTeams.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.name} ({t.status})
                            </option>
                          ))}
                        </select>
                        <ActionButton
                          variant="secondary"
                          size="xs"
                          disabled={demoBusy}
                          onClick={() =>
                            runDemoAction(() =>
                              api.assignSimulatedIncident(
                                demoState.created_incident_id,
                                demoTeamId ? Number(demoTeamId) : null
                              )
                            )
                          }
                        >
                          <span>Assign</span>
                        </ActionButton>
                        <ActionButton
                          variant="primary"
                          size="xs"
                          disabled={demoBusy}
                          onClick={() =>
                            runDemoAction(() =>
                              api.dispatchSimulatedIncident(
                                demoState.created_incident_id,
                                demoTeamId ? Number(demoTeamId) : null
                              )
                            )
                          }
                        >
                          <Truck className="w-3 h-3" />
                          <span>Dispatch</span>
                        </ActionButton>
                      </div>

                      {demoState.simulated_vehicle && (
                        <div className="p-2 rounded bg-[#FFFBEB] border border-[#FDE68A] text-[11px] space-y-1">
                          <div className="flex items-center justify-between font-bold text-[#92400E]">
                            <span>SIMULATED VEHICLE: {demoState.simulated_vehicle.tracking_status}</span>
                            <span>{Math.round((demoState.simulated_vehicle.progress || 0) * 100)}%</span>
                          </div>
                          <div className="tabular-nums text-[#78350F]">
                            {Number(demoState.simulated_vehicle.current_latitude).toFixed(5)},{' '}
                            {Number(demoState.simulated_vehicle.current_longitude).toFixed(5)} • Heading{' '}
                            {demoState.simulated_vehicle.heading_deg}° • ETA{' '}
                            <strong>{demoState.simulated_vehicle.eta_minutes} min</strong> ({demoState.simulated_vehicle.remaining_distance_km} km)
                          </div>
                          <div className="flex flex-wrap gap-1 pt-0.5">
                            {demoState.simulated_vehicle.tracking_status !== 'ARRIVED' &&
                              demoState.simulated_vehicle.tracking_status !== 'RESOLVED' && (
                                <ActionButton
                                  variant="secondary"
                                  size="xs"
                                  disabled={demoBusy}
                                  onClick={() => runDemoAction(() => api.stepSimulatedVehicle())}
                                >
                                  <StepForward className="w-3 h-3" />
                                  <span>Step Truck</span>
                                </ActionButton>
                              )}
                            {demoState.simulated_vehicle.tracking_status !== 'RESOLVED' && (
                              <>
                                <ActionButton
                                  variant="warning"
                                  size="xs"
                                  disabled={demoBusy}
                                  onClick={() =>
                                    runDemoAction(() =>
                                      api.updateSimulatedIncidentStatus(demoState.created_incident_id, 'ARRIVED')
                                    )
                                  }
                                >
                                  <span>Arrived</span>
                                </ActionButton>
                                <ActionButton
                                  variant="safe"
                                  size="xs"
                                  disabled={demoBusy}
                                  onClick={() =>
                                    runDemoAction(() =>
                                      api.updateSimulatedIncidentStatus(demoState.created_incident_id, 'RESOLVED')
                                    )
                                  }
                                >
                                  <span>Resolve</span>
                                </ActionButton>
                              </>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-[11px] text-[#64748B] flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-[#7C3AED] animate-pulse shrink-0" />
                      <span>Advancing simulated observations on map until detection criteria are crossed...</span>
                    </div>
                  )}
                </div>

                {/* Clock-Derived Live Simulation Event Timeline */}
                <div className="lg:col-span-4 p-3 rounded-lg bg-white border border-[#E9D5FF] space-y-1.5">
                  <div className="flex items-center justify-between text-[10px] font-bold uppercase text-[#6D28D9]">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3 h-3" /> Simulation Clock Timeline
                    </span>
                    <span>{demoState.timeline?.length || 0} events</span>
                  </div>
                  <div className="max-h-32 overflow-y-auto space-y-1.5 pr-1">
                    {(demoState.timeline || []).slice(-6).reverse().map((ev) => (
                      <div key={ev.id} className="flex items-start gap-1.5 text-[11px]">
                        <span className="px-1.5 py-0.5 rounded bg-[#F1F5F9] font-mono text-[10px] font-bold text-[#0F172A] shrink-0">
                          {ev.sim_time_hhmm}
                        </span>
                        <div className="min-w-0">
                          <div className="font-semibold text-[#1E293B] truncate">{ev.label}</div>
                          <div className="text-[10px] text-[#64748B] truncate">{ev.detail}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
        {/* 3-Tier Freshness & Date Selector Strip */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[11px] mb-4">
          <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-[#1E293B]">1. LIVE FIELD RESPONSE</span>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  isFieldLive
                    ? 'bg-[#15803D]/15 text-[#15803D] border-[#15803D]/30'
                    : track?.is_simulated
                      ? 'bg-[#D97706]/15 text-[#B45309] border-[#D97706]/30'
                      : 'bg-[#64748B]/10 text-[#475569] border-[#CBD5E1]'
                }`}
              >
                {isFieldLive ? 'LIVE GPS' : track?.is_simulated ? 'SIMULATED DEMO' : 'NO LIVE GPS'}
              </span>
            </div>
            <p className="text-[#64748B]">
              Officer device GPS & dispatch updates only. Satellite layers are never labelled LIVE video.
            </p>
          </div>

          <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-[#1E293B]">2. NEAR-REAL-TIME DETECTION</span>
              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${sarFreshness.badgeClass}`}>
                {sarFreshness.key === 'HISTORICAL_SATELLITE' ? 'HISTORICAL PASS' : 'SATELLITE / SAR'}
              </span>
            </div>
            <p className="text-[#64748B]">
              Sentinel-1 SAR: <strong>{floodDet?.sar_layer?.selected_observation_date || 'N/A'}</strong> • Radar:{' '}
              <strong>{radar?.observation_time ? formatUtcTimestamp(radar.observation_time) : 'Unavailable'}</strong>
            </p>
          </div>

          <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-[#1E293B]">3. HISTORICAL COMPARISON DATE</span>
              <div className="flex items-center gap-1">
                <Calendar className="w-3 h-3 text-[#6D28D9]" />
                <input
                  type="date"
                  aria-label="Satellite imagery comparison date"
                  value={imageryDate}
                  max={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => setImageryDate(e.target.value)}
                  className="px-1.5 py-0.5 rounded border border-[#CBD5E1] bg-white text-[10px] text-[#1E293B]"
                />
                {imageryDate && (
                  <button
                    type="button"
                    onClick={() => setImageryDate('')}
                    className="text-[10px] text-[#0284C7] font-semibold cursor-pointer"
                  >
                    Latest
                  </button>
                )}
              </div>
            </div>
            <p className="text-[#64748B]">
              {imageryDate
                ? `Historical NASA GIBS pass date ${imageryDate} active — older imagery is explicitly marked Historical.`
                : 'Use date selector or the map Before/After Swipe bar for multi-date comparison.'}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error} — Emergency operations and live dispatch remain unaffected.</span>
          </div>
        )}

        {!activeTarget && !(showDemoPanel && demoState?.simulation_id && !demoIsResolved) ? (
          <div className="p-8 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-xl border border-[#E2E8F0]">
            No active citizen emergency reports or satellite alerts selected. Click "Simulate a Demo" above or submit a report in the Citizen Portal.
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            {/* Main Left Column: Incident/Alert Header, Redesigned Map & Structured Evidence Panel */}
            <div className="xl:col-span-8 space-y-4">
              {focusedSatAlert ? (
                <div className="p-3.5 rounded-xl bg-[#F0F9FF] border border-[#BAE6FD] space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${EPISTEMIC_LABELS.SATELLITE_OBSERVATION.badgeClass}`}>
                        AUTOMATIC SATELLITE ALERT ({focusedSatAlert.source_type})
                      </span>
                      <span className="font-bold text-[#0F172A]">{focusedSatAlert.alert_ref}</span>
                      <StatusBadge tone={focusedSatAlert.verification_status === 'VERIFIED' ? 'safe' : 'warning'}>
                        {focusedSatAlert.verification_status}
                      </StatusBadge>
                    </div>
                    <span className="text-[11px] text-[#475569]">
                      Observed: {formatUtcTimestamp(focusedSatAlert.observation_timestamp)}
                    </span>
                  </div>
                  <div className="font-bold text-sm text-[#0F172A]">{focusedSatAlert.title}</div>
                  <div className="text-[11px] text-[#334155]">
                    <strong>Location:</strong> {focusedSatAlert.locality || 'Chennai'} ({focusedSatAlert.zone || 'GCC'}) •{' '}
                    <strong>Coords:</strong> {Number(focusedSatAlert.latitude).toFixed(6)}, {Number(focusedSatAlert.longitude).toFixed(6)} •{' '}
                    <strong>Source:</strong> {focusedSatAlert.satellite_source}
                  </div>
                  {onVerifySatelliteAlert && focusedSatAlert.verification_status !== 'VERIFIED' && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <ActionButton
                        variant="safe"
                        size="xs"
                        onClick={() => onVerifySatelliteAlert(focusedSatAlert.alert_ref, { action: 'VERIFY', escalate_to_incident: true })}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Verify & Escalate Incident</span>
                      </ActionButton>
                      <ActionButton
                        variant="secondary"
                        size="xs"
                        onClick={() => onVerifySatelliteAlert(focusedSatAlert.alert_ref, { action: 'ACKNOWLEDGE', escalate_to_incident: false })}
                      >
                        <span>Acknowledge</span>
                      </ActionButton>
                      <ActionButton
                        variant="danger"
                        size="xs"
                        onClick={() => onVerifySatelliteAlert(focusedSatAlert.alert_ref, { action: 'DISMISS', escalate_to_incident: false })}
                      >
                        <span>Dismiss</span>
                      </ActionButton>
                    </div>
                  )}
                </div>
              ) : (
                /* Actual Citizen Report Coordinates Bar */
                <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${EPISTEMIC_LABELS.CITIZEN_REPORT.badgeClass}`}>
                        {EPISTEMIC_LABELS.CITIZEN_REPORT.label}
                      </span>
                      <span className="font-bold text-[#1E293B]">{activeComplaint.complaint_ref}</span>
                      <StatusBadge tone={activeComplaint.status === 'RESOLVED' ? 'safe' : 'warning'}>
                        {activeComplaint.status}
                      </StatusBadge>
                    </div>
                    <span className="text-[11px] text-[#64748B]">
                      Submitted: {formatUtcTimestamp(activeComplaint.submitted_at)}
                    </span>
                  </div>

                  <div className="flex items-start gap-2">
                    <MapPin className="w-4 h-4 text-[#DC2626] shrink-0 mt-0.5" />
                    <div className="space-y-0.5">
                      <div className="font-bold text-sm text-[#0F172A]">
                        {activeComplaint.place_name || activeComplaint.formatted_address || activeComplaint.location_label}
                      </div>
                      {activeComplaint.formatted_address && (
                        <div className="text-[#475569]">{activeComplaint.formatted_address}</div>
                      )}
                      <div className="text-[11px] text-[#475569] tabular-nums flex flex-wrap gap-x-3 gap-y-0.5">
                        <span>
                          Coordinates:{' '}
                          <strong>
                            {coordsAvailable
                              ? `${Number(activeComplaint.latitude).toFixed(6)}, ${Number(activeComplaint.longitude).toFixed(6)}`
                              : 'Unavailable'}
                          </strong>
                        </span>
                        <span>Source: <strong>{activeComplaint.location_source || 'UNSPECIFIED'}</strong></span>
                        {activeComplaint.location_accuracy_m ? (
                          <span>GPS Accuracy: <strong>±{Math.round(Number(activeComplaint.location_accuracy_m))} m</strong></span>
                        ) : null}
                        {infra?.administrative_context?.nearest_zone && (
                          <span>
                            GCC Admin: <strong>{infra.administrative_context.nearest_zone}</strong>
                            {infra.administrative_context.nearest_ward ? ` / ${infra.administrative_context.nearest_ward}` : ''}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {!coordsAvailable && !(showDemoPanel && demoState?.simulation_id && !demoIsResolved) ? (
                <div className="p-6 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Emergency coordinates unavailable; disaster detection cannot fabricate coordinates.</span>
                </div>
              ) : (
                <SatelliteIntelMap
                  complaint={mapTargetComplaint}
                  allComplaints={complaints}
                  intelligence={intel}
                  responseTrack={track}
                  imageryDate={imageryDate}
                  loading={loading}
                  simulationState={demoState}
                  showSimulationOverlay={Boolean(demoState?.simulation_id && !demoIsResolved && (showDemoPanel || demoState?.status === 'RUNNING'))}
                  simTeams={teams}
                />
              )}

              {/* Structured Disaster Detection Evidence Panel */}
              {evidence && (
                <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E2E8F0]">
                    <div className="font-bold text-[#0F172A] flex items-center gap-1.5">
                      <Compass className="w-4 h-4 text-[#0F766E]" />
                      <span>Disaster Detection & Evidence Panel</span>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${EPISTEMIC_LABELS.MODEL_ASSESSMENT.badgeClass}`}>
                      {EPISTEMIC_LABELS.MODEL_ASSESSMENT.label}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
                      <div className="text-[10px] font-bold uppercase text-[#64748B]">Incident & Satellite Observation</div>
                      <div>
                        Emergency: <strong>{evidence.reported_emergency_type}</strong> ({evidence.reported_severity})
                      </div>
                      <div className="tabular-nums text-[#475569]">
                        Coords: {evidence.actual_coordinates?.latitude}, {evidence.actual_coordinates?.longitude}
                      </div>
                      <div className="text-[#475569]">
                        Latest Sat Obs: <strong>{evidence.latest_satellite_observation}</strong>
                      </div>
                    </div>

                    <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
                      <div className="text-[10px] font-bold uppercase text-[#64748B]">Evacuation, Access & Confidence</div>
                      <div>
                        Shelters (≤2 km): <strong>{evidence.evacuation_and_access_summary?.shelters_within_2km ?? 0}</strong> • Assembly Zones: <strong>{evidence.evacuation_and_access_summary?.assembly_points_nearby ?? 0}</strong>
                      </div>
                      <div>
                        Localities (≤2 km): <strong>{evidence.evacuation_and_access_summary?.localities_within_2km ?? 0}</strong> • Road segments: <strong>{evidence.evacuation_and_access_summary?.roads_indexed_within_2km ?? 0}</strong>
                      </div>
                      <div>
                        Schools/Colleges (≤2 km): <strong>{evidence.exposed_infrastructure_within_2km?.schools ?? 0}</strong> • Public Venues:{' '}
                        <strong>{evidence.exposed_infrastructure_within_2km?.public_gathering_venues ?? 0}</strong> • Transport:{' '}
                        <strong>{evidence.exposed_infrastructure_within_2km?.transport_hubs ?? 0}</strong> • Industrial/Util:{' '}
                        <strong>{evidence.exposed_infrastructure_within_2km?.industrial_utilities ?? 0}</strong>
                      </div>
                      <div>
                        Flood Evidence Confidence: <strong>{evidence.data_confidence_and_freshness?.flood_confidence}</strong>
                      </div>
                    </div>
                  </div>

                  {advisory && (
                    <div className="p-3 rounded-lg bg-[#FFFBEB] border border-[#FDE68A] space-y-1.5">
                      <div className="flex items-center gap-1.5 font-bold text-[#92400E]">
                        <ShieldAlert className="w-4 h-4 shrink-0" />
                        <span>{advisory.epistemic_label}</span>
                      </div>
                      <p className="text-[#78350F]">{advisory.disclaimer}</p>
                      <div className="font-semibold text-[#92400E]">
                        Operational Focus: {advisory.advisory_focus}
                      </div>
                      {advisory.corroborating_signals?.length > 0 && (
                        <ul className="list-disc pl-4 space-y-0.5 text-[#78350F]">
                          {advisory.corroborating_signals.map((sig, i) => (
                            <li key={i}>{sig}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  <div className="text-[11px] text-[#64748B]">
                    <strong>Attributions:</strong> {(evidence.source_attributions || []).join(' • ')}
                  </div>
                </div>
              )}
            </div>

            {/* Right Sidebar: Specialized Detection Engines + Live Truck + 8-Stage Timeline */}
            <div className="xl:col-span-4 space-y-4">
              {/* Live Response Vehicle Card */}
              <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-bold text-[#1E293B]">
                    <Truck className="w-4 h-4 text-[#EA580C]" />
                    <span>Live Field Response Vehicle</span>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                      isFieldLive
                        ? 'bg-[#15803D]/15 text-[#15803D] border-[#15803D]/30'
                        : track?.is_simulated
                          ? 'bg-[#D97706]/15 text-[#B45309] border-[#D97706]/30'
                          : 'bg-[#64748B]/10 text-[#475569] border-[#CBD5E1]'
                    }`}
                  >
                    {isFieldLive ? 'LIVE FIELD RESPONSE' : track?.is_simulated ? 'SIMULATED DEMO' : 'STANDBY / NO GPS'}
                  </span>
                </div>

                {!track ? (
                  <p className="text-[#64748B]">No response unit dispatched yet. Emergency pin remains separate from responder GPS.</p>
                ) : (
                  <div className="space-y-1.5">
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Unit / Officer</span>
                      <span className="font-semibold text-[#1E293B]">
                        {track.assigned_officer_name || 'Officer'} • {track.assigned_unit_label}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Dispatch Status</span>
                      <span className="font-semibold text-[#0F766E]">{track.response_status}</span>
                    </div>
                    <div className="flex justify-between tabular-nums">
                      <span className="text-[#64748B]">Officer GPS</span>
                      <span className="font-medium text-[#1E293B]">
                        {track.gps_available && Number.isFinite(Number(track.current_latitude))
                          ? `${Number(track.current_latitude).toFixed(5)}, ${Number(track.current_longitude).toFixed(5)}`
                          : 'Awaiting device GPS'}
                      </span>
                    </div>
                    <div className="flex justify-between tabular-nums">
                      <span className="text-[#64748B]">Road Distance / ETA</span>
                      <span className="font-semibold text-[#1E293B]">
                        {track.road_travel_distance_km !== null && track.road_travel_distance_km !== undefined
                          ? `${track.road_travel_distance_km} km • ${Math.round(track.road_eta_minutes ?? track.eta_minutes ?? 0)} min`
                          : 'Unavailable'}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Last GPS Update</span>
                      <span className="text-[#475569]">
                        {formatUtcTimestamp(track.last_location_update || track.last_gps_at)}
                      </span>
                    </div>
                  </div>
                )}

                {onJumpToTracking && (
                  <div className="pt-1">
                    <ActionButton
                      variant="secondary"
                      size="xs"
                      onClick={() => onJumpToTracking(activeComplaint.complaint_ref)}
                    >
                      <Navigation className="w-3.5 h-3.5 text-[#0F766E]" />
                      <span>Manage Dispatch & GPS</span>
                    </ActionButton>
                  </div>
                )}
              </div>

              {/* A. Flood Detection Card */}
              {floodDet && (
                <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-bold text-[#0F172A]">
                      <Droplets className="w-4 h-4 text-[#0891B2]" />
                      <span>Flood Detection (SAR + Hydro)</span>
                    </div>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#0891B2]/10 text-[#0E7490] border border-[#0891B2]/25">
                      {floodDet.confidence}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#475569] space-y-1">
                    <div>Sentinel-1 SAR Obs: <strong>{floodDet.sar_layer?.selected_observation_date || 'N/A'}</strong></div>
                    <div>MODIS 3-Day Flood: <strong>{floodDet.optical_flood_layer?.selected_observation_date || 'N/A'}</strong></div>
                    <div>
                      Elevation (DEM): <strong>{floodDet.dem_elevation_m ?? '—'} m</strong> • GloFAS Discharge: <strong>{floodDet.glofas_discharge_m3s ?? 'Unavailable'} m³/s</strong>
                    </div>
                    <div>
                      Permanent Waterbodies: <strong>{floodDet.permanent_waterbodies_within_2km}</strong> • Drains: <strong>{floodDet.storm_drains_within_2km}</strong> • OSM Flood Tags: <strong>{floodDet.osm_community_flood_spots_within_2km}</strong>
                    </div>
                  </div>
                  <p className="text-[10px] text-[#64748B] pt-1 border-t border-[#F1F5F9]">
                    {floodDet.scientific_limitation}
                  </p>
                </div>
              )}

              {/* C. Rainfall Accumulation & Cyclone Monitoring Card */}
              {cycloneRain && (
                <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-bold text-[#0F172A]">
                      <CloudRain className="w-4 h-4 text-[#2563EB]" />
                      <span>Rainfall & Cyclone Monitoring</span>
                    </div>
                    {rainAcc?.intensity_band && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#2563EB]/10 text-[#1D4ED8] border border-[#2563EB]/25">
                        {rainAcc.intensity_band}
                      </span>
                    )}
                  </div>
                  {rainAcc?.status === 'AVAILABLE' && (
                    <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                      <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="text-[#64748B]">Past 24h Rain</div>
                        <div className="font-bold text-[#0F172A]">{rainAcc.past_24h_precip_mm} mm</div>
                      </div>
                      <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="text-[#64748B]">Next 24h Forecast</div>
                        <div className="font-bold text-[#0F172A]">{rainAcc.next_24h_precip_mm} mm</div>
                      </div>
                      <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="text-[#64748B]">Peak Rate</div>
                        <div className="font-bold text-[#0F172A]">{rainAcc.peak_hourly_rain_mm} mm/h</div>
                      </div>
                      <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="text-[#64748B]">Max Gusts</div>
                        <div className="font-bold text-[#0F172A]">{rainAcc.max_wind_gust_kmh} km/h</div>
                      </div>
                    </div>
                  )}
                  {radar?.observation_time && (
                    <div className="text-[11px] text-[#475569]">
                      Radar Mosaic: {formatUtcTimestamp(radar.observation_time)}
                    </div>
                  )}
                  {gdacs?.cyclones?.length > 0 ? (
                    <div className="p-2 rounded bg-[#FAF5FF] border border-[#E9D5FF] text-[11px]">
                      <div className="font-bold text-[#7E22CE]">
                        GDACS/JTWC Cyclone: {gdacs.cyclones[0].name} ({gdacs.cyclones[0].alert_level})
                      </div>
                      <div className="text-[#6B21A8]">
                        {gdacs.cyclones[0].severity_text || `${gdacs.cyclones[0].distance_km} km`} •{' '}
                        {gdacs.cyclones[0].is_current ? 'ACTIVE CYCLONE' : 'RECENT ARCHIVE'}
                      </div>
                    </div>
                  ) : (
                    <div className="text-[11px] text-[#64748B]">
                      No active JTWC/GDACS cyclone track intersecting Chennai Bay of Bengal sector.
                    </div>
                  )}
                </div>
              )}

              {/* B. Fire & Thermal Anomalies Card */}
              <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 font-bold text-[#1E293B]">
                    <Flame className="w-4 h-4 text-[#EA580C]" />
                    <span>Fire & Thermal Anomalies</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${EPISTEMIC_LABELS.SATELLITE_OBSERVATION.badgeClass}`}>
                    SATELLITE ONLY
                  </span>
                </div>
                {fireDet && (
                  <div className="p-2 rounded bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] space-y-0.5">
                    <div className="font-semibold text-[#1E293B]">
                      {fireDet.provider} — {fireDet.status}
                    </div>
                    <div className="text-[#64748B]">{fireDet.message}</div>
                  </div>
                )}
                {eonet && eonet.regional_count > 0 && (
                  <div className="text-[11px] text-[#475569] space-y-1">
                    <div>EONET India/Regional Open Events: <strong>{eonet.regional_count}</strong></div>
                    {(eonet.events || []).slice(0, 2).map((ev) => (
                      <div key={ev.id} className="p-1.5 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="font-semibold text-[#1E293B] truncate">{ev.title}</div>
                        <div className="text-[#64748B]">Observed: {formatUtcTimestamp(ev.observation_time)}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Nearby GIS Exposure Card */}
              {infra && (
                <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                  <div className="font-bold text-[#1E293B]">Exposed Infrastructure (≤ 2 km)</div>
                  <div className="grid grid-cols-4 gap-1.5 text-center">
                    {[
                      { label: 'Schools', val: infra.counts?.schools ?? 0 },
                      { label: 'Hospitals', val: infra.counts?.hospitals ?? 0 },
                      { label: 'Fire Stns', val: infra.counts?.fire_stations ?? 0 },
                      { label: 'Police', val: infra.counts?.police_stations ?? 0 },
                      { label: 'Shelters', val: infra.counts?.shelters ?? 0 },
                      { label: 'Assembly', val: infra.counts?.assembly_points ?? 0 },
                      { label: 'Localities', val: infra.counts?.localities ?? 0 },
                      { label: 'Roads', val: infra.counts?.roads ?? 0 },
                    ].map((tile) => (
                      <div key={tile.label} className="p-1.5 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                        <div className="text-xs font-bold text-[#0F172A] tabular-nums">{tile.val}</div>
                        <div className="text-[9px] text-[#64748B] truncate">{tile.label}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Copernicus EMS */}
              <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 font-bold text-[#1E293B]">
                    <Globe className="w-4 h-4 text-[#15803D]" />
                    <span>Copernicus EMS Rapid Mapping</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${EPISTEMIC_LABELS.OFFICIAL_CONFIRMATION.badgeClass}`}>
                    OFFICIAL EMS
                  </span>
                </div>
                {!copernicus || copernicus.status !== 'AVAILABLE' ? (
                  <div className="text-[11px] text-[#64748B]">
                    {copernicus?.error || 'Copernicus EMS metadata temporarily unavailable.'}
                  </div>
                ) : (
                  <div className="space-y-1 text-[11px]">
                    <div className="text-[#475569]">
                      Local Activation: <strong>{copernicus.has_active_chennai_activation ? 'YES' : 'None within 150 km'}</strong>
                    </div>
                    {(copernicus.regional_india_activations?.length > 0
                      ? copernicus.regional_india_activations
                      : copernicus.latest_global_activations || []
                    )
                      .slice(0, 2)
                      .map((act) => (
                        <div key={act.code} className="p-1.5 rounded bg-[#F8FAFC] border border-[#E2E8F0]">
                          <div className="font-semibold text-[#1E293B]">
                            {act.code}: {act.name}
                          </div>
                          <div className="text-[#64748B]">
                            {act.category} • Updated: {formatUtcTimestamp(act.last_update)}
                          </div>
                        </div>
                      ))}
                  </div>
                )}
              </div>

              {/* 8-Stage Operational Timeline */}
              <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] space-y-2 text-xs">
                <div className="flex items-center gap-1.5 font-bold text-[#1E293B]">
                  <Clock className="w-4 h-4 text-[#0F766E]" />
                  <span>Incident & Response Timeline</span>
                </div>
                <div className="space-y-1.5">
                  {timeline.map((step) => (
                    <div key={step.key} className="flex items-start gap-2">
                      <div className="mt-0.5 shrink-0">
                        {step.completed ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#15803D]" />
                        ) : (
                          <Radio className="w-3.5 h-3.5 text-[#CBD5E1]" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className={`font-semibold ${step.completed ? 'text-[#1E293B]' : 'text-[#64748B]'}`}>
                          {step.label}
                        </div>
                        <div className="text-[10px] text-[#64748B]">{step.detail}</div>
                        {step.timestamp && (
                          <div className="text-[10px] text-[#0F766E] tabular-nums">
                            {formatUtcTimestamp(step.timestamp)}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
