import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { api } from '../services/api';
import { useCommandWebSocket } from '../hooks/useCommandWebSocket';
import Header from '../components/Header';
import Navigation from '../components/Navigation';
import IncidentReportModal from '../components/IncidentReportModal';
import SixAgentView from '../views/SixAgentView';
import TroopsView from '../views/TroopsView';
import InstitutionsView from '../views/InstitutionsView';
import DiagnosticsView from '../views/DiagnosticsView';
import DashboardView from '../views/DashboardView';
import ComplaintsView from '../views/ComplaintsView';
import IncidentsView from '../views/IncidentsView';
import ResourcesView from '../views/ResourcesView';
import ResponseTrackingView from '../views/ResponseTrackingView';
import MapView from '../views/MapView';
import SatelliteIntelligenceView from '../views/SatelliteIntelligenceView';
import DisasterSimulationLabView from '../views/DisasterSimulationLabView';
import SimulationView from '../views/SimulationView';
import EvacuationPlannerView from '../views/EvacuationPlannerView';
import AssemblyPointsView from '../views/AssemblyPointsView';
import StudentAccountabilityView from '../views/StudentAccountabilityView';
import SchoolConfigView from '../views/SchoolConfigView';
import AIRiskView from '../views/AIRiskView';
import AIAgentActivityView from '../views/AIAgentActivityView';
import { AlertTriangle, X, CheckCircle2, Info } from 'lucide-react';

export default function OfficerCommandCenter({ officer, onSignOut, onSwitchToCitizen }) {
  const [activeTab, setActiveTab] = useState('overview');
  const [focusedComplaintRef, setFocusedComplaintRef] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [complaints, setComplaints] = useState([]);
  const [satelliteAlerts, setSatelliteAlerts] = useState([]);
  const [satelliteAlertCounts, setSatelliteAlertCounts] = useState({});
  const [focusedSatAlertRef, setFocusedSatAlertRef] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [selectedIncidentId, setSelectedIncidentId] = useState(null);
  const [teams, setTeams] = useState([]);
  const [resources, setResources] = useState([]);
  const [operators, setOperators] = useState([]);
  const [sensors, setSensors] = useState([]);
  const [sensorDisclaimer, setSensorDisclaimer] = useState(
    'SIMULATED SENSOR DATA — Software telemetry generator; not connected to physical IoT hardware.'
  );
  const [demoScenarios, setDemoScenarios] = useState([]);
  const [earlyWarning, setEarlyWarning] = useState(null);
  const [externalContext, setExternalContext] = useState(null);

  const [schools, setSchools] = useState([]);
  const [selectedSchoolId, setSelectedSchoolId] = useState(null);
  const [positioningStatus, setPositioningStatus] = useState(null);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);

  const [backendOnline, setBackendOnline] = useState(false);
  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [isDemoRunning, setIsDemoRunning] = useState(false);
  const [isSimulating, setIsSimulating] = useState(false);
  const [toast, setToast] = useState(null);
  const [apiError, setApiError] = useState(null);
  const [liveSimState, setLiveSimState] = useState(null);
  const [activeSimAlert, setActiveSimAlert] = useState(null);

  const toastTimerRef = useRef(null);
  const seenSimAlertIdsRef = useRef(new Set());
  const resolvedIncidentIdsRef = useRef(new Set());
  const resolvedSimIdsRef = useRef(new Set());
  const resolvingIdsRef = useRef(new Set());

  const applyIncidentResolutionCleanup = useCallback((incidentId, simId = null) => {
    if (incidentId) resolvedIncidentIdsRef.current.add(Number(incidentId));
    if (simId) resolvedSimIdsRef.current.add(simId);

    setActiveSimAlert((prev) => {
      if (!prev) return null;
      if (
        (incidentId && Number(prev.incident_id) === Number(incidentId)) ||
        (simId && prev.simulation_id === simId)
      ) {
        return null;
      }
      return prev;
    });

    setLiveSimState((prev) => {
      if (!prev) return prev;
      const matches =
        (incidentId && Number(prev.created_incident_id) === Number(incidentId)) ||
        (simId && prev.simulation_id === simId);
      if (!matches) return prev;
      return {
        ...prev,
        status: 'RESOLVED',
        resolved: true,
        affected_polygon: null,
        satellite_observation: null,
        simulated_vehicle: prev.simulated_vehicle
          ? {
              ...prev.simulated_vehicle,
              tracking_status: 'RESOLVED',
              speed_kmh: 0,
              eta_minutes: 0,
              remaining_distance_km: 0,
            }
          : null,
      };
    });
  }, []);

  const showToast = useCallback((text, type = 'info') => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast({ text, type });
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
    }, 5500);
  }, []);

  const selectedIncident = useMemo(() => {
    if (incidents.length === 0) return null;
    return incidents.find((i) => i.id === selectedIncidentId) || incidents[0];
  }, [incidents, selectedIncidentId]);

  const selectedSchool = useMemo(() => {
    if (schools.length === 0) return null;
    return schools.find((s) => s.id === selectedSchoolId) || schools[0];
  }, [schools, selectedSchoolId]);

  const focusedComplaint = useMemo(() => {
    if (complaints.length === 0) return null;
    if (focusedComplaintRef) {
      const explicit = complaints.find((c) => c.complaint_ref === focusedComplaintRef);
      if (explicit) return explicit;
    }
    return complaints.find((c) => c.status !== 'REJECTED') || complaints[0];
  }, [complaints, focusedComplaintRef]);

  const focusedLocationLabel = useMemo(() => {
    if (focusedComplaint) {
      const label =
        focusedComplaint.place_name ||
        focusedComplaint.formatted_address ||
        focusedComplaint.location_label ||
        'Submitted Location';
      return `${focusedComplaint.complaint_ref} • ${label}`;
    }
    if (selectedIncident) {
      return `${selectedIncident.location || 'Active Incident'} (${selectedIncident.disaster_type || 'ALERT'})`;
    }
    return 'Chennai Command (GCC)';
  }, [focusedComplaint, selectedIncident]);

  const activeHazardCount = useMemo(
    () => incidents.filter((i) => i.status !== 'RESOLVED').length,
    [incidents]
  );

  const pendingComplaintCount = useMemo(
    () => complaints.filter((c) => c.status === 'SUBMITTED' || c.status === 'UNDER_REVIEW').length,
    [complaints]
  );

  const ongoingResponseCount = useMemo(
    () =>
      complaints.filter(
        (c) =>
          c.response_track &&
          ['DISPATCHED', 'EN_ROUTE', 'APPROACHING', 'ARRIVED'].includes(
            c.response_track.response_status
          )
      ).length,
    [complaints]
  );

  const isBlocked = useMemo(() => {
    const routes = selectedIncident?.routes || [];
    if (routes.length === 0) return false;
    const latest = [...routes].sort((a, b) => (b.id || 0) - (a.id || 0))[0];
    return Boolean(latest?.is_blocked);
  }, [selectedIncident]);

  const loadCoreData = useCallback(async () => {
    const [healthRes, incRes, teamRes, resRes, opRes, sensorRes, schoolRes, posRes, cmpRes, satAlertRes] =
      await Promise.allSettled([
        api.getHealth(),
        api.getIncidents(),
        api.getTeams(),
        api.getResources(),
        api.getOperators(),
        api.getLatestSensors(),
        api.getSchools(),
        api.getPositioningStatus(),
        api.getComplaintsOfficer(),
        api.getSatelliteAlerts(),
      ]);

    if (healthRes.status === 'fulfilled') {
      setBackendOnline(true);
      setLastSyncedAt(new Date().toISOString());
    } else {
      setBackendOnline(false);
    }

    const errors = [];
    if (incRes.status === 'fulfilled') {
      const list = Array.isArray(incRes.value) ? incRes.value : [];
      list.forEach((item) => {
        if (item.status === 'RESOLVED') {
          resolvedIncidentIdsRef.current.add(Number(item.id));
          if (item.simulation_id) resolvedSimIdsRef.current.add(item.simulation_id);
        }
      });
      setIncidents(list);
      setSelectedIncidentId((prev) => {
        if (prev && list.some((i) => i.id === prev && i.status !== 'RESOLVED')) return prev;
        return (list.find((i) => i.status !== 'RESOLVED') || list[0])?.id ?? null;
      });
    } else {
      errors.push(incRes.reason?.message || 'Failed to load incidents');
    }

    if (teamRes.status === 'fulfilled') setTeams(Array.isArray(teamRes.value) ? teamRes.value : []);
    if (resRes.status === 'fulfilled') setResources(Array.isArray(resRes.value) ? resRes.value : []);
    if (opRes.status === 'fulfilled') setOperators(Array.isArray(opRes.value) ? opRes.value : []);

    if (sensorRes.status === 'fulfilled' && sensorRes.value) {
      if (Array.isArray(sensorRes.value.nodes)) setSensors(sensorRes.value.nodes);
      if (sensorRes.value.disclaimer) setSensorDisclaimer(sensorRes.value.disclaimer);
    }

    if (schoolRes.status === 'fulfilled') {
      const sList = Array.isArray(schoolRes.value) ? schoolRes.value : [];
      setSchools(sList);
      setSelectedSchoolId((prev) => {
        if (prev && sList.some((s) => s.id === prev)) return prev;
        return sList[0]?.id ?? null;
      });
    }

    if (posRes.status === 'fulfilled' && posRes.value) {
      setPositioningStatus(posRes.value);
    }

    if (cmpRes.status === 'fulfilled') {
      setComplaints(Array.isArray(cmpRes.value) ? cmpRes.value : []);
    }

    if (satAlertRes.status === 'fulfilled' && satAlertRes.value) {
      setSatelliteAlerts(Array.isArray(satAlertRes.value.alerts) ? satAlertRes.value.alerts : []);
      setSatelliteAlertCounts(satAlertRes.value.counts || {});
    }

    setApiError(errors.length > 0 ? errors[0] : null);
  }, []);

  useEffect(() => {
    const onExpired = () => onSignOut?.();
    window.addEventListener('officer-session-expired', onExpired);
    return () => window.removeEventListener('officer-session-expired', onExpired);
  }, [onSignOut]);

  useEffect(() => {
    loadCoreData();
    api.getDemoScenarios().then((list) => Array.isArray(list) && setDemoScenarios(list)).catch(() => {});
    const timer = setInterval(loadCoreData, 15000);
    return () => {
      clearInterval(timer);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, [loadCoreData]);

  useEffect(() => {
    const lat = focusedComplaint?.latitude ?? selectedIncident?.latitude;
    const lon = focusedComplaint?.longitude ?? selectedIncident?.longitude;
    const incId = focusedComplaint?.linked_incident_id ?? selectedIncident?.id;

    let active = true;
    api.getActiveEarlyWarning(incId, lat, lon).then((ew) => active && setEarlyWarning(ew)).catch(() => {});
    if (Number.isFinite(Number(lat)) && Number.isFinite(Number(lon))) {
      api.getExternalContext(lat, lon).then((ctx) => active && setExternalContext(ctx)).catch(() => {});
    }

    return () => {
      active = false;
    };
  }, [focusedComplaint, selectedIncident]);

  const handleWsMessage = useCallback(
    (msg) => {
      if (!msg || !msg.type) return;
      const { type, data } = msg;
      setLastSyncedAt(new Date().toISOString());

      if (type === 'telemetry_snapshot' && data) {
        if (Array.isArray(data.nodes)) setSensors(data.nodes);
        if (data.disclaimer) setSensorDisclaimer(data.disclaimer);
      } else if (type === 'sensor_update' && data?.sensor_id) {
        setSensors((prev) => {
          const exists = prev.some((s) => s.sensor_id === data.sensor_id);
          if (!exists) return [...prev, data];
          return prev.map((s) => (s.sensor_id === data.sensor_id ? { ...s, ...data } : s));
        });
      } else if (type === 'incident_update' && data?.id) {
        if (data.status === 'RESOLVED') {
          applyIncidentResolutionCleanup(data.id, data.simulation_id || null);
        }
        setIncidents((prev) => {
          const exists = prev.some((inc) => inc.id === data.id);
          const nextList = exists ? prev.map((inc) => (inc.id === data.id ? data : inc)) : [data, ...prev];
          if (data.status === 'RESOLVED') {
            setSelectedIncidentId((curr) => {
              if (curr !== data.id) return curr ?? nextList.find((x) => x.status !== 'RESOLVED')?.id ?? null;
              return nextList.find((x) => x.id !== data.id && x.status !== 'RESOLVED')?.id ?? null;
            });
          } else {
            setSelectedIncidentId((curr) => curr ?? data.id);
          }
          return nextList;
        });
      } else if (type === 'simulation_resolved' && data) {
        applyIncidentResolutionCleanup(data.incident_id, data.simulation_id || null);
        api.getIncidents().then((list) => Array.isArray(list) && setIncidents(list)).catch(() => {});
      } else if (type === 'risk_update' && data?.incident_id) {
        setIncidents((prev) =>
          prev.map((inc) =>
            inc.id === data.incident_id
              ? { ...inc, risk_score: data.risk_score, severity: data.severity }
              : inc
          )
        );
        api.getActiveEarlyWarning(data.incident_id).then((ew) => setEarlyWarning(ew)).catch(() => {});
      } else if (type === 'resource_update' && data) {
        if (data.entity === 'team' && data.team?.id) {
          setTeams((prev) => prev.map((t) => (t.id === data.team.id ? data.team : t)));
        } else if (data.entity === 'resource' && data.resource?.id) {
          setResources((prev) => prev.map((r) => (r.id === data.resource.id ? data.resource : r)));
        }
      } else if (type === 'agent_event' && data?.incident_id) {
        api
          .getIncident(data.incident_id)
          .then((fresh) => setIncidents((prev) => prev.map((inc) => (inc.id === fresh.id ? fresh : inc))))
          .catch(() => {});
      } else if (type === 'school_update' || type === 'school_accountability_update') {
        api.getSchools().then((sList) => Array.isArray(sList) && setSchools(sList)).catch(() => {});
      } else if (type === 'positioning_update') {
        api.getPositioningStatus(selectedSchoolId).then((pos) => setPositioningStatus(pos)).catch(() => {});
      } else if (type === 'new_satellite_alert' && data?.alert_ref) {
        api.getSatelliteAlerts().then((res) => {
          if (res) {
            setSatelliteAlerts(Array.isArray(res.alerts) ? res.alerts : []);
            setSatelliteAlertCounts(res.counts || {});
          }
        }).catch(() => {});
        showToast(
          `[SATELLITE ALERT] ${data.disaster_type} at ${data.locality || 'Chennai'} (${data.satellite_source})`,
          'warning'
        );
      } else if (type === 'satellite_alert_updated') {
        api.getSatelliteAlerts().then((res) => {
          if (res) {
            setSatelliteAlerts(Array.isArray(res.alerts) ? res.alerts : []);
            setSatelliteAlertCounts(res.counts || {});
          }
        }).catch(() => {});
      } else if (type === 'new_complaint' && data?.complaint_ref) {
        api.getComplaintsOfficer().then((list) => Array.isArray(list) && setComplaints(list)).catch(() => {});
        showToast(
          `New Citizen Report ${data.complaint_ref}: ${data.disaster_category} at ${data.location_label} (${data.urgency})`,
          'warning'
        );
      } else if (type === 'complaint_updated') {
        api.getComplaintsOfficer().then((list) => Array.isArray(list) && setComplaints(list)).catch(() => {});
      } else if (type === 'simulation_tick' && data) {
        const isStaleResolved =
          (data.simulation_id && resolvedSimIdsRef.current.has(data.simulation_id) && data.status !== 'RESOLVED') ||
          (data.created_incident_id && resolvedIncidentIdsRef.current.has(Number(data.created_incident_id)) && data.status !== 'RESOLVED');
        if (!isStaleResolved) {
          if (data.status === 'RESOLVED' || data.resolved) {
            applyIncidentResolutionCleanup(data.created_incident_id, data.simulation_id || null);
          }
          setLiveSimState(data);
        }
      } else if (type === 'simulation_vehicle_update' && data) {
        const veh = data.vehicle || data;
        const incId = data.incident_id || veh?.incident_id;
        const simId = data.simulation_id || veh?.simulation_id;
        const staleVeh =
          (simId && resolvedSimIdsRef.current.has(simId) && veh?.tracking_status !== 'RESOLVED') ||
          (incId && resolvedIncidentIdsRef.current.has(Number(incId)) && veh?.tracking_status !== 'RESOLVED');
        if (!staleVeh) {
          setLiveSimState((prev) => ({
            ...(prev || {}),
            simulated_vehicle: veh,
            current_sim_clock: data.current_sim_clock || prev?.current_sim_clock,
          }));
          if (veh?.tracking_status === 'ARRIVED' || veh?.tracking_status === 'RESOLVED') {
            api.getIncidents().then((list) => Array.isArray(list) && setIncidents(list)).catch(() => {});
          }
        }
      } else if (type === 'simulation_alert' && data?.incident_id) {
        if (!resolvedIncidentIdsRef.current.has(Number(data.incident_id))) {
          seenSimAlertIdsRef.current.add(data.incident_id);
          setActiveSimAlert(data);
          api.getIncidents().then((list) => Array.isArray(list) && setIncidents(list)).catch(() => {});
          showToast(
            `[SIMULATED ALERT] ${data.disaster_type} (${data.severity}) detected at ${data.location} — Conf ${Math.round((data.confidence_score || 0) * 100)}%`,
            'warning'
          );
        }
      } else if (type === 'simulation_reset') {
        setLiveSimState(null);
        setActiveSimAlert(null);
        seenSimAlertIdsRef.current.clear();
        resolvedIncidentIdsRef.current.clear();
        resolvedSimIdsRef.current.clear();
        loadCoreData();
      } else if (type === 'response_location_update' && data?.complaint_ref && data?.response) {
        setComplaints((prev) =>
          prev.map((c) => {
            if (c.complaint_ref !== data.complaint_ref) return c;
            const prevTs = Date.parse(c.response_track?.last_gps_at || '') || 0;
            const nextTs = Date.parse(data.response.last_gps_at || '') || 0;
            if (prevTs && nextTs && nextTs < prevTs) return c;
            return {
              ...c,
              status: data.complaint_status || c.status,
              public_note: data.public_note ?? c.public_note,
              response_track: c.response_track
                ? { ...c.response_track, ...data.response }
                : data.response,
            };
          })
        );
      }
    },
    [selectedSchoolId, showToast, loadCoreData, applyIncidentResolutionCleanup]
  );

  const { wsStatus } = useCommandWebSocket(handleWsMessage);

  // Safe polling fallback: surface newly detected unacknowledged simulated incidents even if WS drops
  useEffect(() => {
    const newestSim = incidents.find(
      (inc) => inc.is_simulated && !inc.acknowledged_at && inc.status !== 'RESOLVED' && !seenSimAlertIdsRef.current.has(inc.id)
    );
    if (newestSim) {
      seenSimAlertIdsRef.current.add(newestSim.id);
      let evObj = {};
      try {
        evObj = newestSim.detection_evidence_json ? JSON.parse(newestSim.detection_evidence_json) : {};
      } catch {
        evObj = {};
      }
      setActiveSimAlert({
        incident_id: newestSim.id,
        simulation_id: newestSim.simulation_id,
        is_simulated: true,
        disaster_type: newestSim.disaster_type,
        severity: newestSim.severity,
        confidence_score: newestSim.detection_confidence || evObj?.detection?.confidence_score || 0.85,
        latitude: newestSim.latitude,
        longitude: newestSim.longitude,
        location: newestSim.location,
        detection_timestamp: newestSim.simulated_timestamp,
        evidence: evObj?.detection?.evidence || [newestSim.description],
        impact_counts: evObj?.impact_counts || {},
        nearby_highlights: evObj?.nearby_highlights || {},
      });
    }
  }, [incidents]);

  const handleSelectIncident = useCallback((inc) => {
    if (inc?.id) setSelectedIncidentId(inc.id);
  }, []);

  const handleReportSubmit = useCallback(
    async (formData) => {
      setApiError(null);
      const created = await api.createIncident(formData);
      await loadCoreData();
      setSelectedIncidentId(created.id);
      showToast(`Incident #${created.id} created — six agents ran: ${created.severity || ''} risk, ${created.total_personnel || 0} personnel planned.`, 'success');
      return created;
    },
    [loadCoreData, showToast]
  );

  const handleRunCoordination = useCallback(
    async (incidentId) => {
      setIsDemoRunning(true);
      try {
        await api.coordinateIncident(incidentId, {});
        await loadCoreData();
        setSelectedIncidentId(incidentId);
        showToast(`Six-agent pipeline re-ran for Incident #${incidentId}.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Coordination failed.', 'error');
      } finally {
        setIsDemoRunning(false);
      }
    },
    [loadCoreData, showToast]
  );

  const handleStartDemo = useCallback(async (scenario = 'saidapet_school_flood') => {
    setIsDemoRunning(true);
    try {
      const res = await api.runDemoScenario(scenario);
      await loadCoreData();
      const incId = res?.incident?.id || res?.id;
      if (incId) setSelectedIncidentId(incId);
      setActiveTab('pipeline');
      showToast(`Demo "${res?.title || scenario}" ran through all six agents.`, 'success');
    } catch (err) {
      showToast(err?.message || 'Failed to launch demo.', 'error');
    } finally {
      setIsDemoRunning(false);
    }
  }, [loadCoreData, showToast]);

  const handleRunSimulation = useCallback(
    async (incidentId, condition) => {
      setIsSimulating(true);
      try {
        await api.runSimulation(incidentId, condition);
        await loadCoreData();
        setSelectedIncidentId(incidentId);
        showToast(`Simulation '${condition}' executed on Incident #${incidentId}.`, 'info');
      } catch (err) {
        showToast(err?.message || 'Simulation failed.', 'error');
      } finally {
        setIsSimulating(false);
      }
    },
    [loadCoreData, showToast]
  );

  const handleSimulateBlockage = useCallback(
    async (incidentId, blocked) => {
      await handleRunSimulation(incidentId, blocked ? 'road_blockage' : 'clear_blockage');
    },
    [handleRunSimulation]
  );

  const handleMarkArrived = useCallback(
    async (incidentId) => {
      try {
        await api.markArrived(incidentId);
        await loadCoreData();
        showToast(`Rescue units marked ON_SITE for Incident #${incidentId}.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Failed to mark arrived.', 'error');
      }
    },
    [loadCoreData, showToast]
  );

  const handleMarkResolved = useCallback(
    async (incidentId) => {
      if (resolvingIdsRef.current.has(incidentId)) return;
      resolvingIdsRef.current.add(incidentId);
      try {
        const resolvedInc = await api.markResolved(incidentId);
        applyIncidentResolutionCleanup(incidentId, resolvedInc?.simulation_id || null);
        await loadCoreData();
        showToast(`Incident #${incidentId} resolved, animations stopped & history archived.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Failed to resolve incident.', 'error');
      } finally {
        resolvingIdsRef.current.delete(incidentId);
      }
    },
    [applyIncidentResolutionCleanup, loadCoreData, showToast]
  );

  const handleUpdateTeam = useCallback(
    async (teamId, payload) => {
      try {
        const updated = await api.updateTeam(teamId, payload);
        setTeams((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
        showToast(`Updated ${updated.name} status to ${updated.status}.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Failed to update team.', 'error');
      }
    },
    [showToast]
  );

  const handleUpdateResource = useCallback(
    async (resourceId, payload) => {
      try {
        const updated = await api.updateResource(resourceId, payload);
        setResources((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
        showToast(`Updated ${updated.name}.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Failed to update resource.', 'error');
      }
    },
    [showToast]
  );

  const handleSetSensorScenario = useCallback(
    async (scenario) => {
      setIsSimulating(true);
      try {
        await api.setSensorScenario(scenario);
        const snap = await api.getLatestSensors();
        if (Array.isArray(snap?.nodes)) setSensors(snap.nodes);
        showToast(`Simulated sensors shifted to '${scenario.toUpperCase()}'.`, 'info');
      } catch (err) {
        showToast(err?.message || 'Failed to update sensor scenario.', 'error');
      } finally {
        setIsSimulating(false);
      }
    },
    [showToast]
  );

  const handleTriggerSensorTick = useCallback(async () => {
    setIsSimulating(true);
    try {
      await api.triggerSensorTick();
      const [snap, ew] = await Promise.all([
        api.getLatestSensors(),
        api.getActiveEarlyWarning(selectedIncidentId),
      ]);
      if (Array.isArray(snap?.nodes)) setSensors(snap.nodes);
      if (ew) setEarlyWarning(ew);
    } catch (err) {
      showToast(err?.message || 'Failed to trigger telemetry tick.', 'error');
    } finally {
      setIsSimulating(false);
    }
  }, [selectedIncidentId, showToast]);

  const handlePlanEvacuation = useCallback(
    async (options = {}) => {
      if (!selectedSchool) return;
      try {
        const routes = await api.planEvacuationRoutes(selectedSchool.id, {
          incident_id: options.incident_id ?? selectedIncident?.id ?? null,
          hazard_buffer_m: options.hazard_buffer_m ?? 65.0,
        });
        await loadCoreData();
        const blocked = routes.filter((r) => r.status === 'BLOCKED').length;
        showToast(`Planned ${routes.length} egress route(s) (${blocked} blocked detour).`, 'success');
      } catch (err) {
        showToast(err?.message || 'Failed to plan evacuation routes.', 'error');
      }
    },
    [selectedSchool, selectedIncident, loadCoreData, showToast]
  );

  const handleCaptureBrowserGps = useCallback(() => {
    if (!navigator?.geolocation) {
      showToast('Browser Geolocation unavailable.', 'warning');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          await api.ingestPositioning({
            school_id: selectedSchool?.id ?? null,
            station_id: 'BROWSER-GPS',
            source: 'BROWSER_GPS_FALLBACK',
            fix_quality: 'AUTONOMOUS_GPS',
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy_m: Math.round((pos.coords.accuracy || 15) * 10) / 10,
            is_simulated: false,
            notes: 'Device Browser Geolocation fallback (standard GNSS, non-RTK).',
          });
          await loadCoreData();
          showToast('Browser GPS fallback captured.', 'info');
        } catch (err) {
          showToast(err?.message || 'Failed to ingest GPS reading.', 'error');
        }
      },
      (geoErr) => showToast(`GPS Fallback unavailable: ${geoErr.message}`, 'warning'),
      { enableHighAccuracy: true, timeout: 6000 }
    );
  }, [selectedSchool, loadCoreData, showToast]);

  const handleSimulateCors = useCallback(async () => {
    try {
      await api.simulateCorsReading(selectedSchool?.id ?? null);
      await loadCoreData();
      showToast('Simulated CORS reading recorded (tagged SIMULATED_CORS).', 'warning');
    } catch (err) {
      showToast(err?.message || 'Failed to emit simulated CORS reading.', 'error');
    }
  }, [selectedSchool, loadCoreData, showToast]);

  const handleVerifyComplaint = useCallback(
    async (complaintRef, payload) => {
      try {
        const res = await api.verifyComplaint(complaintRef, payload);
        await loadCoreData();
        if (res.linked_incident_id) {
          setSelectedIncidentId(res.linked_incident_id);
        }
        showToast(
          `Complaint ${complaintRef} verified${res.linked_incident_id ? ` & converted to Incident #${res.linked_incident_id}` : ''}.`,
          'success'
        );
      } catch (err) {
        showToast(err?.message || 'Verification failed.', 'error');
      }
    },
    [loadCoreData, showToast]
  );

  const handleUpdateComplaintStatus = useCallback(
    async (complaintRef, payload) => {
      try {
        await api.updateComplaintStatus(complaintRef, payload);
        await loadCoreData();
        showToast(`Complaint ${complaintRef} updated to ${payload.status}.`, 'info');
      } catch (err) {
        showToast(err?.message || 'Status update failed.', 'error');
      }
    },
    [loadCoreData, showToast]
  );

  const handleDispatchComplaint = useCallback(
    async (complaintRef, payload) => {
      try {
        await api.dispatchComplaintResponse(complaintRef, payload);
        await loadCoreData();
        showToast(`Response dispatched for ${complaintRef}.`, 'success');
      } catch (err) {
        showToast(err?.message || 'Dispatch failed.', 'error');
      }
    },
    [loadCoreData, showToast]
  );

  const handlePushResponderLocation = useCallback(
    async (complaintRef, payload) => {
      const updatedTrack = await api.pushResponderLocation(complaintRef, payload);
      setComplaints((prev) =>
        prev.map((c) => {
          if (c.complaint_ref !== complaintRef) return c;
          const prevTs = Date.parse(c.response_track?.last_gps_at || '') || 0;
          const nextTs = Date.parse(updatedTrack?.last_gps_at || '') || 0;
          if (prevTs && nextTs && nextTs < prevTs) return c;
          return { ...c, response_track: updatedTrack };
        })
      );
      return updatedTrack;
    },
    []
  );

  const handleUpdateResponseStatus = useCallback(
    async (complaintRef, payload) => {
      try {
        await api.updateResponseLifecycleStatus(complaintRef, payload);
        await loadCoreData();
        showToast(`Response ${complaintRef} marked ${payload.response_status}.`, 'info');
      } catch (err) {
        showToast(err?.message || 'Response status update failed.', 'error');
      }
    },
    [loadCoreData, showToast]
  );

  const toastStyles = {
    success: 'bg-[#15803D]/10 border-[#15803D]/30 text-[#15803D]',
    warning: 'bg-[#D97706]/10 border-[#D97706]/30 text-[#B45309]',
    error: 'bg-[#DC2626]/10 border-[#DC2626]/30 text-[#DC2626]',
    info: 'bg-[#0F766E]/10 border-[#0F766E]/30 text-[#0F766E]',
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#1E293B] flex">
      <Navigation
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((p) => !p)}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        activeHazardCount={activeHazardCount}
        pendingComplaintCount={pendingComplaintCount}
        ongoingResponseCount={ongoingResponseCount}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <Header
          onReportClick={() => setIsReportModalOpen(true)}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onSwitchToCitizen={onSwitchToCitizen}
          onSignOut={onSignOut}
          officer={officer}
          backendOnline={backendOnline}
          wsStatus={wsStatus}
          focusedLocationLabel={focusedLocationLabel}
          lastSyncedAt={lastSyncedAt}
        />

        <main className="flex-1 px-4 sm:px-6 py-5 space-y-5 max-w-[1600px] w-full mx-auto">
          {apiError && (
            <div className="p-3.5 rounded-xl bg-[#DC2626]/10 border border-[#DC2626]/30 text-[#DC2626] text-xs flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 font-medium">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>Backend Connectivity / API Error: {apiError}</span>
              </div>
              <button
                type="button"
                onClick={loadCoreData}
                className="px-3 py-1 rounded-lg bg-[#DC2626] hover:bg-[#B91C1C] text-white font-semibold cursor-pointer shrink-0"
              >
                Retry
              </button>
            </div>
          )}

          {activeSimAlert && (
            <div className="cdcc-sim-alert-banner p-4 rounded-xl bg-[#FEF2F2] border-2 border-[#DC2626] text-xs space-y-2 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-bold text-[#991B1B]">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>
                    SIMULATED DISASTER ALERT • #{activeSimAlert.incident_id} {activeSimAlert.disaster_type} ({activeSimAlert.severity})
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-[#7C3AED] text-white text-[10px]">
                    SIMULATED ({Math.round((activeSimAlert.confidence_score || 0) * 100)}% CONF)
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveSimAlert(null)}
                  className="p-1 text-[#991B1B] hover:text-[#7F1D1D] cursor-pointer"
                  aria-label="Dismiss simulated alert banner"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="text-[#1E293B]">
                <strong>Location:</strong> {activeSimAlert.location} ({Number(activeSimAlert.latitude).toFixed(5)}, {Number(activeSimAlert.longitude).toFixed(5)}) •{' '}
                <strong>Schools:</strong> {activeSimAlert.impact_counts?.schools ?? 0} • <strong>Hospitals:</strong> {activeSimAlert.impact_counts?.hospitals ?? 0} •{' '}
                <strong>Shelters:</strong> {activeSimAlert.impact_counts?.shelters ?? 0} • <strong>Fire Stns:</strong> {activeSimAlert.impact_counts?.fire_stations ?? 0}
              </div>
              {activeSimAlert.evidence?.[0] && (
                <div className="text-[11px] text-[#7F1D1D]">{activeSimAlert.evidence[0]}</div>
              )}
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedIncidentId(activeSimAlert.incident_id);
                    setActiveTab('map');
                  }}
                  className="px-2.5 py-1 rounded-md bg-[#DC2626] text-white font-semibold cursor-pointer"
                >
                  Open Incident on Map
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    await api.acknowledgeSimulatedIncident(activeSimAlert.incident_id);
                    setActiveSimAlert(null);
                    await loadCoreData();
                    showToast(`Acknowledged simulated alert #${activeSimAlert.incident_id}`, 'success');
                  }}
                  className="px-2.5 py-1 rounded-md bg-[#0F766E] text-white font-semibold cursor-pointer"
                >
                  Acknowledge Alert
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('simlab')}
                  className="px-2.5 py-1 rounded-md bg-white border border-[#FCA5A5] text-[#991B1B] font-semibold cursor-pointer"
                >
                  Open Simulation Lab
                </button>
              </div>
            </div>
          )}

          {toast && (
            <div
              className={`p-3.5 ${toastStyles[toast.type] || toastStyles.info} border rounded-xl flex items-center justify-between text-xs`}
            >
              <div className="flex items-center gap-2 font-semibold">
                {toast.type === 'success' ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                ) : toast.type === 'error' || toast.type === 'warning' ? (
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                ) : (
                  <Info className="w-4 h-4 shrink-0" />
                )}
                <span>{toast.text}</span>
              </div>
              <button type="button" onClick={() => setToast(null)} className="p-1 text-[#64748B] hover:text-[#1E293B] cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {(activeTab === 'overview' || activeTab === 'emergencies' || activeTab === 'activity') && (
            <DashboardView
              viewMode={activeTab}
              officer={officer}
              backendOnline={backendOnline}
              wsStatus={wsStatus}
              incidents={incidents}
              complaints={complaints}
              satelliteAlerts={satelliteAlerts}
              satelliteAlertCounts={satelliteAlertCounts}
              sensors={sensors}
              positioningStatus={positioningStatus}
              earlyWarning={earlyWarning}
              onViewComplaint={(ref) => {
                setFocusedSatAlertRef(null);
                setFocusedComplaintRef(ref);
                setActiveTab('complaints');
              }}
              onTrackComplaint={(ref) => {
                setFocusedComplaintRef(ref);
                setActiveTab('tracking');
              }}
              onNavigate={(tab) => setActiveTab(tab)}
              onRunCoordination={handleRunCoordination}
              onMarkResolved={handleMarkResolved}
              onScanSatelliteAlerts={async () => {
                const scanRes = await api.scanSatelliteAlerts();
                await loadCoreData();
                showToast(
                  scanRes.new_alerts_created > 0
                    ? `Detected ${scanRes.new_alerts_created} new satellite alert(s).`
                    : 'Satellite scan complete — no new Chennai anomaly alerts.',
                  scanRes.new_alerts_created > 0 ? 'warning' : 'info'
                );
              }}
              onVerifySatelliteAlert={async (alertRef, payload) => {
                await api.verifySatelliteAlert(alertRef, payload);
                await loadCoreData();
                showToast(`Satellite alert ${alertRef} -> ${payload.action}`, 'success');
              }}
              onInspectSatelliteAlert={(alert) => {
                setFocusedSatAlertRef(alert.alert_ref);
                setActiveTab('satellite');
              }}
              onInspectDemoIncident={(inc) => {
                handleSelectIncident(inc);
                setActiveTab('map');
              }}
              onAcknowledgeDemoIncident={async (incId) => {
                await api.acknowledgeSimulatedIncident(incId);
                await loadCoreData();
                showToast(`Demo alert #${incId} acknowledged.`, 'success');
              }}
              onResetDemo={async () => {
                await api.resetSimulationLab();
                await loadCoreData();
                showToast('Simulated demo alerts cleared. Real records preserved.', 'info');
              }}
            />
          )}

          {(activeTab === 'complaints' || activeTab === 'verification') && (
            <ComplaintsView
              complaints={complaints}
              operators={operators}
              initialFilter={activeTab === 'verification' ? 'SUBMITTED' : 'ALL'}
              initialSelectedRef={focusedComplaintRef}
              verificationMode={activeTab === 'verification'}
              onVerifyComplaint={handleVerifyComplaint}
              onUpdateComplaintStatus={handleUpdateComplaintStatus}
              onDispatchComplaint={handleDispatchComplaint}
              onPushResponderLocation={handlePushResponderLocation}
              onUpdateResponseStatus={handleUpdateResponseStatus}
              onJumpToIncident={(incId) => {
                setSelectedIncidentId(incId);
                setActiveTab('incidents');
              }}
              onJumpToTracking={(ref) => {
                setFocusedComplaintRef(ref);
                setActiveTab('tracking');
              }}
              onInspectSatellite={(ref) => {
                setFocusedSatAlertRef(null);
                setFocusedComplaintRef(ref);
                setActiveTab('satellite');
              }}
            />
          )}

          {activeTab === 'incidents' && (
            <IncidentsView
              incidents={incidents}
              selectedIncident={selectedIncident}
              onSelectIncident={(inc) => {
                handleSelectIncident(inc);
                setActiveTab('risk');
              }}
              onOpenModal={() => setIsReportModalOpen(true)}
              onRunCoordination={handleRunCoordination}
              onMarkArrived={handleMarkArrived}
              onMarkResolved={handleMarkResolved}
            />
          )}

          {activeTab === 'map' && (
            <MapView
              selectedIncident={selectedIncident}
              focusedComplaint={focusedComplaint}
              incidents={incidents}
              complaints={complaints}
              teams={teams}
              sensors={sensors}
              school={null}
              positioningStatus={positioningStatus}
              isBlocked={isBlocked}
              onPlanEvacuation={handlePlanEvacuation}
              onCaptureBrowserGps={handleCaptureBrowserGps}
              onSimulateCors={handleSimulateCors}
              onSimulateBlockage={handleSimulateBlockage}
            />
          )}

          {activeTab === 'satellite' && (
            <SatelliteIntelligenceView
              incidents={incidents}
              complaints={complaints}
              satelliteAlerts={satelliteAlerts}
              teams={teams}
              focusedSatAlertRef={focusedSatAlertRef}
              initialSelectedRef={focusedComplaintRef}
              liveSimState={liveSimState}
              onSyncCoreData={loadCoreData}
              onVerifySatelliteAlert={async (alertRef, payload) => {
                await api.verifySatelliteAlert(alertRef, payload);
                await loadCoreData();
                showToast(`Satellite alert ${alertRef} updated (${payload.action})`, 'success');
              }}
              onSelectIncidentAndOpenMap={(inc) => {
                handleSelectIncident(inc);
                setActiveTab('map');
              }}
              onJumpToTracking={(ref) => {
                setFocusedComplaintRef(ref);
                setActiveTab('tracking');
              }}
            />
          )}

          {activeTab === 'planner' && (
            <EvacuationPlannerView
              school={selectedSchool}
              incidents={incidents}
              selectedIncident={selectedIncident}
              teams={teams}
              sensors={sensors}
              positioningStatus={positioningStatus}
              isBlocked={isBlocked}
              onPlanEvacuation={handlePlanEvacuation}
              onSimulateBlockage={handleSimulateBlockage}
              onCaptureBrowserGps={handleCaptureBrowserGps}
              onSimulateCors={handleSimulateCors}
            />
          )}

          {activeTab === 'assembly' && (
            <AssemblyPointsView
              school={selectedSchool}
              onUpdateAssemblyPoint={async (schoolId, apId, payload) => {
                await api.updateAssemblyPoint(schoolId, apId, payload);
                await loadCoreData();
                showToast('Assembly point readiness updated.', 'success');
              }}
              onCreateAssemblyPoint={async (schoolId, payload) => {
                await api.createAssemblyPoint(schoolId, payload);
                await loadCoreData();
                showToast('Assembly point added.', 'success');
              }}
            />
          )}

          {activeTab === 'accountability' && (
            <StudentAccountabilityView
              school={selectedSchool}
              selectedIncident={selectedIncident}
              onUpdateClassroom={async (schoolId, roomId, payload) => {
                await api.updateClassroom(schoolId, roomId, payload);
                await loadCoreData();
                showToast('Classroom roll-call updated.', 'success');
              }}
              onResetClassrooms={async (schoolId) => {
                await api.resetClassrooms(schoolId);
                await loadCoreData();
                showToast('All classrooms reset to UNVERIFIED.', 'info');
              }}
              onCreateClassroom={async (schoolId, payload) => {
                await api.createClassroom(schoolId, payload);
                await loadCoreData();
                showToast('Classroom roster added.', 'success');
              }}
            />
          )}

          {activeTab === 'risk' && (
            <AIRiskView
              incidents={incidents}
              selectedIncident={selectedIncident}
              onSelectIncident={handleSelectIncident}
              externalContext={externalContext}
            />
          )}

          {activeTab === 'resources' && (
            <ResourcesView
              teams={teams}
              resources={resources}
              operators={operators}
              selectedIncident={selectedIncident}
              onUpdateTeam={handleUpdateTeam}
              onUpdateResource={handleUpdateResource}
            />
          )}

          {activeTab === 'tracking' && (
            <ResponseTrackingView
              complaints={complaints}
              operators={operators}
              initialSelectedRef={focusedComplaintRef}
              onDispatchComplaint={handleDispatchComplaint}
              onPushResponderLocation={handlePushResponderLocation}
              onUpdateResponseStatus={handleUpdateResponseStatus}
              onInspectSatellite={(ref) => {
                setFocusedSatAlertRef(null);
                setFocusedComplaintRef(ref);
                setActiveTab('satellite');
              }}
            />
          )}

          {activeTab === 'agents' && (
            <AIAgentActivityView
              incidents={incidents}
              selectedIncident={selectedIncident}
              onSelectIncident={handleSelectIncident}
              onRunCoordination={handleRunCoordination}
              isRunning={isDemoRunning}
            />
          )}

          {activeTab === 'simlab' && (
            <DisasterSimulationLabView
              incidents={incidents}
              teams={teams}
              wsStatus={wsStatus}
              liveSimState={liveSimState}
              onSyncCoreData={loadCoreData}
              onSelectIncidentAndOpenMap={(inc) => {
                handleSelectIncident(inc);
                setActiveTab('map');
              }}
            />
          )}

          {activeTab === 'simulation' && (
            <SimulationView
              selectedIncident={selectedIncident}
              sensors={sensors}
              sensorDisclaimer={sensorDisclaimer}
              wsStatus={wsStatus}
              isBlocked={isBlocked}
              isSimulating={isSimulating}
              isDemoRunning={isDemoRunning}
              demoScenarios={demoScenarios}
              onStartDemo={handleStartDemo}
              onRunSimulation={handleRunSimulation}
              onSetSensorScenario={handleSetSensorScenario}
              onTriggerSensorTick={handleTriggerSensorTick}
              onNavigate={(tab) => setActiveTab(tab)}
            />
          )}

          {activeTab === 'pipeline' && (
            <SixAgentView
              incidents={incidents}
              selectedIncident={selectedIncident}
              onSelectIncident={handleSelectIncident}
              onDataChanged={loadCoreData}
              showToast={showToast}
            />
          )}

          {activeTab === 'troops' && (
            <TroopsView
              incidents={incidents}
              selectedIncident={selectedIncident}
              onSelectIncident={handleSelectIncident}
              onDataChanged={loadCoreData}
              showToast={showToast}
            />
          )}

          {activeTab === 'institutions' && <InstitutionsView showToast={showToast} />}

          {activeTab === 'diagnostics' && <DiagnosticsView onDataChanged={loadCoreData} showToast={showToast} />}

          {activeTab === 'config' && (
            <SchoolConfigView
              school={selectedSchool}
              positioningStatus={positioningStatus}
              incidents={incidents}
              teams={teams}
              resources={resources}
              onUpdateSchool={async (schoolId, payload) => {
                await api.updateSchool(schoolId, payload);
                await loadCoreData();
                showToast('School profile updated.', 'success');
              }}
              onUpdateBuilding={async (schoolId, bldId, payload) => {
                await api.updateBuilding(schoolId, bldId, payload);
                await loadCoreData();
                showToast('Building status updated.', 'success');
              }}
              onCreateBuilding={async (schoolId, payload) => {
                await api.createBuilding(schoolId, payload);
                await loadCoreData();
                showToast('Building added.', 'success');
              }}
              onCaptureBrowserGps={handleCaptureBrowserGps}
              onSimulateCors={handleSimulateCors}
            />
          )}
        </main>
      </div>

      <IncidentReportModal
        isOpen={isReportModalOpen}
        onClose={() => setIsReportModalOpen(false)}
        onSubmit={handleReportSubmit}
      />
    </div>
  );
}
