import axios from 'axios';

// Use Vite /api proxy by default (rewrites /api/* -> http://127.0.0.1:8000/*),
// or override via VITE_API_BASE_URL (e.g. http://localhost:8000).
export const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';
const API_KEY = import.meta.env.VITE_API_KEY || '';

const client = axios.create({
  baseURL: API_BASE,
  timeout: 15000,
  headers: API_KEY ? { 'X-API-Key': API_KEY } : {},
});

let officerBearerToken = '';
try {
  officerBearerToken = sessionStorage.getItem('schoolsafe_officer_token') || '';
} catch {
  officerBearerToken = '';
}

export function setOfficerToken(token) {
  officerBearerToken = token || '';
  try {
    if (token) {
      sessionStorage.setItem('schoolsafe_officer_token', token);
    } else {
      sessionStorage.removeItem('schoolsafe_officer_token');
    }
  } catch {
    // Ignore storage unavailability
  }
}

export function getOfficerToken() {
  return officerBearerToken;
}

// Attach the officer token to every request (officer endpoints require it; public ones ignore it).
client.interceptors.request.use((config) => {
  if (officerBearerToken && !config.headers?.Authorization) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${officerBearerToken}`;
  }
  return config;
});

// An expired / invalid officer session should send the officer back to the login gate.
client.interceptors.response.use(
  (res) => res,
  (err) => {
    const url = err?.config?.url || '';
    if (err?.response?.status === 401 && officerBearerToken && !url.includes('/auth/login')) {
      setOfficerToken('');
      try {
        window.dispatchEvent(new CustomEvent('officer-session-expired'));
      } catch {
        // non-browser environment
      }
    }
    return Promise.reject(err);
  }
);

function officerHeaders() {
  return officerBearerToken ? { Authorization: `Bearer ${officerBearerToken}` } : {};
}

function extractError(err, fallbackMsg) {
  if (err?.response?.data?.detail) {
    const detail = err.response.data.detail;
    return new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  if (err?.code === 'ECONNABORTED') {
    return new Error('Backend request timed out.');
  }
  if (err?.message) {
    return new Error(`${fallbackMsg}: ${err.message}`);
  }
  return new Error(fallbackMsg);
}

export const api = {
  // Health & System Status
  getSystemStatus: async () => {
    try {
      const res = await client.get('/');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to reach backend status');
    }
  },

  getHealth: async () => {
    try {
      const res = await client.get('/health');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Backend health check failed');
    }
  },

  // Incidents & six-agent pipeline
  getIncidents: async () => {
    try {
      const res = await client.get('/incidents');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch incidents');
    }
  },

  getIncident: async (id) => {
    try {
      const res = await client.get(`/incidents/${id}`);
      return res.data;
    } catch (e) {
      throw extractError(e, `Failed to fetch incident #${id}`);
    }
  },

  createIncident: async (data) => {
    try {
      const res = await client.post('/incidents', data, { timeout: 60000 });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to create incident');
    }
  },

  coordinateIncident: async (id, options = {}) => {
    try {
      const res = await client.post(
        `/incidents/${id}/coordinate`,
        {
          is_blocked: Boolean(options.is_blocked),
          blocked_roads: Array.isArray(options.blocked_roads) ? options.blocked_roads : [],
          reassign: Boolean(options.reassign),
          auto_deploy: Boolean(options.auto_deploy),
        },
        { timeout: 60000 }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Six-agent pipeline failed');
    }
  },

  getAgentReport: async (id) => {
    try {
      const res = await client.get(`/incidents/${id}/agent-report`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load agent report');
    }
  },

  assignTeam: async (incidentId, teamId, role = 'SUPPORT') => {
    try {
      const res = await client.post(`/incidents/${incidentId}/assign-team`, { team_id: teamId, role }, { timeout: 60000 });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Unit assignment failed');
    }
  },

  releaseTeam: async (incidentId, teamId, reason = '') => {
    try {
      const res = await client.post(`/incidents/${incidentId}/release-team`, { team_id: teamId, reason: reason || null });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Unit release failed');
    }
  },

  analyzeIncident: async (id) => {
    try {
      const res = await client.post(`/incidents/${id}/analyze`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Incident analysis failed');
    }
  },

  allocateResources: async (id) => {
    try {
      const res = await client.post(`/incidents/${id}/allocate`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Resource allocation failed');
    }
  },

  calculateRoute: async (id, isBlocked = false, blockedRoads = []) => {
    try {
      const res = await client.post(`/incidents/${id}/route`, { is_blocked: Boolean(isBlocked), blocked_roads: blockedRoads });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Route calculation failed');
    }
  },

  deployTeams: async (id) => {
    try {
      const res = await client.post(`/incidents/${id}/deploy`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Team deployment failed');
    }
  },

  runSimulation: async (id, condition) => {
    try {
      const res = await client.post(`/incidents/${id}/simulate`, { condition });
      return res.data;
    } catch (e) {
      throw extractError(e, `Simulation '${condition}' failed`);
    }
  },

  markArrived: async (id) => {
    try {
      const res = await client.post(`/incidents/${id}/arrive`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to mark teams arrived');
    }
  },

  markResolved: async (id) => {
    try {
      const res = await client.post(`/incidents/${id}/resolve`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to resolve incident');
    }
  },

  getRiskHistory: async (id) => {
    try {
      const res = await client.get(`/incidents/${id}/risk-history`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch risk history');
    }
  },

  // Teams, Resources & Operators
  getTeams: async () => {
    try {
      const res = await client.get('/teams');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch rescue teams');
    }
  },

  updateTeam: async (teamId, payload) => {
    try {
      const res = await client.patch(`/teams/${teamId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update rescue team');
    }
  },

  getResources: async () => {
    try {
      const res = await client.get('/resources');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch equipment resources');
    }
  },

  updateResource: async (resourceId, payload) => {
    try {
      const res = await client.patch(`/resources/${resourceId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update equipment resource');
    }
  },

  getOperators: async () => {
    try {
      const res = await client.get('/operators');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch operators');
    }
  },

  // Demo Scenario
  getDemoScenarios: async () => {
    try {
      const res = await client.get('/demo/scenarios');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load demo scenarios');
    }
  },

  runDemoScenario: async (scenario = 'saidapet_school_flood', resetPrevious = true) => {
    try {
      const res = await client.post('/demo/run', null, {
        params: { scenario, reset_previous: resetPrevious },
        timeout: 60000,
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Demo scenario failed');
    }
  },

  getTeamsOverview: async () => {
    try {
      const res = await client.get('/teams/overview');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load unit overview');
    }
  },

  // Schools & colleges (Chennai OSM institutions layer)
  getInstitutions: async (params = {}) => {
    try {
      const res = await client.get('/api/v1/institutions', { params });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load schools & colleges');
    }
  },

  previewInstitution: async (payload) => {
    try {
      const res = await client.post('/api/v1/institutions/preview', payload, { timeout: 60000 });
      return res.data;
    } catch (e) {
      throw extractError(e, 'What-if preview failed');
    }
  },

  // System diagnostics (officer debug console)
  getDiagnostics: async () => {
    try {
      const res = await client.get('/api/v1/diagnostics', { timeout: 60000 });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Diagnostics failed');
    }
  },

  repairDiagnostics: async () => {
    try {
      const res = await client.post('/api/v1/diagnostics/repair');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Repair failed');
    }
  },

  clearDiagnosticLogs: async () => {
    try {
      const res = await client.post('/api/v1/diagnostics/clear-logs');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to clear logs');
    }
  },

  getRealtimeStatus: async () => {
    try {
      const res = await client.get('/api/v1/realtime/status');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch real-time status');
    }
  },

  getLatestSensors: async () => {
    try {
      const res = await client.get('/api/v1/sensors/latest');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch latest sensor readings');
    }
  },

  getSensorHistory: async (limit = 30) => {
    try {
      const res = await client.get(`/api/v1/sensors/history?limit=${limit}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch sensor history');
    }
  },

  setSensorScenario: async (scenario, sensorId = null) => {
    try {
      const res = await client.post('/api/v1/sensors/scenario', {
        scenario,
        sensor_id: sensorId,
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update sensor scenario');
    }
  },

  triggerSensorTick: async () => {
    try {
      const res = await client.post('/api/v1/sensors/tick');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to trigger sensor tick');
    }
  },

  ingestSensorReading: async (payload) => {
    try {
      const res = await client.post('/api/v1/sensors/ingest', payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to ingest sensor reading');
    }
  },

  // Part 3 & Part 8: External Real-World Public Data & Early Warnings
  getExternalContext: async (lat = 13.0827, lng = 80.2707) => {
    try {
      const res = await client.get(`/api/v1/external/context?lat=${lat}&lng=${lng}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch external environmental context');
    }
  },

  getActiveEarlyWarning: async (incidentId = null, lat = null, lng = null) => {
    try {
      const params = new URLSearchParams();
      if (incidentId !== null && incidentId !== undefined) params.set('incident_id', String(incidentId));
      if (lat !== null && lat !== undefined) params.set('lat', String(lat));
      if (lng !== null && lng !== undefined) params.set('lng', String(lng));
      const qs = params.toString() ? `?${params.toString()}` : '';
      const res = await client.get(`/api/v1/warnings/active${qs}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to evaluate early warning alerts');
    }
  },

  // School Preparedness & CORS Positioning Additive Endpoints
  getSchools: async () => {
    try {
      const res = await client.get('/api/v1/schools');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load school profiles');
    }
  },

  createSchool: async (payload) => {
    try {
      const res = await client.post('/api/v1/schools', payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to create school profile');
    }
  },

  updateSchool: async (schoolId, payload) => {
    try {
      const res = await client.patch(`/api/v1/schools/${schoolId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update school profile');
    }
  },

  createBuilding: async (schoolId, payload) => {
    try {
      const res = await client.post(`/api/v1/schools/${schoolId}/buildings`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to add school building');
    }
  },

  updateBuilding: async (schoolId, buildingId, payload) => {
    try {
      const res = await client.patch(`/api/v1/schools/${schoolId}/buildings/${buildingId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update school building');
    }
  },

  createAssemblyPoint: async (schoolId, payload) => {
    try {
      const res = await client.post(`/api/v1/schools/${schoolId}/assembly-points`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to add assembly point');
    }
  },

  updateAssemblyPoint: async (schoolId, apId, payload) => {
    try {
      const res = await client.patch(`/api/v1/schools/${schoolId}/assembly-points/${apId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update assembly point');
    }
  },

  createClassroom: async (schoolId, payload) => {
    try {
      const res = await client.post(`/api/v1/schools/${schoolId}/classrooms`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to add classroom roster');
    }
  },

  updateClassroom: async (schoolId, roomId, payload) => {
    try {
      const res = await client.patch(`/api/v1/schools/${schoolId}/classrooms/${roomId}`, payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update student accountability');
    }
  },

  resetClassrooms: async (schoolId) => {
    try {
      const res = await client.post(`/api/v1/schools/${schoolId}/classrooms/reset`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to reset classroom roll call');
    }
  },

  planEvacuationRoutes: async (schoolId, options = {}) => {
    try {
      const res = await client.post(`/api/v1/schools/${schoolId}/evacuation-routes/plan`, {
        incident_id: options.incident_id ?? null,
        hazard_buffer_m: options.hazard_buffer_m ?? 65.0,
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to plan campus evacuation routes');
    }
  },

  getPositioningStatus: async (schoolId = null) => {
    try {
      const qs = schoolId ? `?school_id=${schoolId}` : '';
      const res = await client.get(`/api/v1/positioning/status${qs}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch positioning status');
    }
  },

  ingestPositioning: async (payload) => {
    try {
      const res = await client.post('/api/v1/positioning/ingest', payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to ingest positioning reading');
    }
  },

  simulateCorsReading: async (schoolId = null) => {
    try {
      const qs = schoolId ? `?school_id=${schoolId}` : '';
      const res = await client.post(`/api/v1/positioning/simulate-cors${qs}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to trigger simulated CORS reading');
    }
  },

  // Public Citizen Portal & Emergency Info
  getPublicEmergencyInfo: async () => {
    try {
      const res = await client.get('/api/v1/public/emergency-info');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load public emergency contacts');
    }
  },

  searchLocations: async (query, signal) => {
    try {
      const res = await client.get('/api/v1/public/locations/search', {
        params: { q: query, limit: 8 },
        signal,
      });
      return res.data;
    } catch (e) {
      if (axios.isCancel?.(e) || e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') {
        throw e;
      }
      throw extractError(e, 'Location search failed');
    }
  },

  reverseGeocodeLocation: async (lat, lng, signal) => {
    try {
      const res = await client.get('/api/v1/public/locations/reverse', {
        params: { lat, lng },
        signal,
      });
      return res.data;
    } catch (e) {
      if (axios.isCancel?.(e) || e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') {
        throw e;
      }
      throw extractError(e, 'Reverse geocoding failed');
    }
  },

  submitComplaint: async (payload) => {
    try {
      const res = await client.post('/api/v1/complaints', payload);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to submit emergency report');
    }
  },

  trackComplaint: async (complaintRef, trackingCode = '') => {
    try {
      const qs = trackingCode ? `?code=${encodeURIComponent(trackingCode.trim())}` : '';
      const res = await client.get(`/api/v1/complaints/${encodeURIComponent(complaintRef.trim())}${qs}`);
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to locate complaint reference');
    }
  },

  // Officer Authentication & Complaint Operations (RBAC Protected)
  officerLogin: async (badgeNumber, pin) => {
    try {
      const res = await client.post('/api/v1/auth/login', {
        badge_number: badgeNumber,
        pin,
      });
      if (res.data?.access_token) {
        setOfficerToken(res.data.access_token);
      }
      return res.data;
    } catch (e) {
      throw extractError(e, 'Officer sign-in failed');
    }
  },

  getCurrentOfficer: async () => {
    try {
      const res = await client.get('/api/v1/auth/me', { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Officer session verification failed');
    }
  },

  getComplaintsOfficer: async (status = null) => {
    try {
      const qs = status ? `?status=${encodeURIComponent(status)}` : '';
      const res = await client.get(`/api/v1/complaints${qs}`, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load incoming complaints');
    }
  },

  updateComplaintStatus: async (complaintRef, payload) => {
    try {
      const res = await client.patch(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/status`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update complaint status');
    }
  },

  verifyComplaint: async (complaintRef, payload) => {
    try {
      const res = await client.post(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/verify`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to verify complaint');
    }
  },

  // Live Responder Tracking & Dynamic ETA
  getComplaintTracking: async (complaintRef, trackingCode = '') => {
    try {
      const qs = trackingCode ? `?code=${encodeURIComponent(trackingCode.trim())}` : '';
      const res = await client.get(
        `/api/v1/complaints/${encodeURIComponent(complaintRef.trim())}/tracking${qs}`
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch live response tracking');
    }
  },

  dispatchComplaintResponse: async (complaintRef, payload = {}) => {
    try {
      const res = await client.post(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/dispatch`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to dispatch responder');
    }
  },

  pushResponderLocation: async (complaintRef, payload) => {
    try {
      const res = await client.post(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/location`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update responder GPS location');
    }
  },

  updateResponseLifecycleStatus: async (complaintRef, payload) => {
    try {
      const res = await client.post(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/response-status`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update response status');
    }
  },

  // --- Satellite & Disaster Intelligence (Officer-only) ---
  getComplaintSatelliteIntelligence: async (complaintRef, imageryDate = null, options = {}) => {
    try {
      const params = imageryDate ? { imagery_date: imageryDate } : undefined;
      const res = await client.get(
        `/api/v1/complaints/${encodeURIComponent(complaintRef)}/satellite-intelligence`,
        { params, headers: officerHeaders(), signal: options.signal }
      );
      return res.data;
    } catch (e) {
      if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') {
        throw e;
      }
      throw extractError(e, 'Failed to load satellite disaster intelligence for report');
    }
  },

  getSatelliteOverview: async (lat, lng, options = {}) => {
    try {
      const params = {
        lat,
        lng,
        ...(options.imageryDate ? { imagery_date: options.imageryDate } : {}),
        ...(options.disasterCategory ? { disaster_category: options.disasterCategory } : {}),
        ...(options.severityReported ? { severity_reported: options.severityReported } : {}),
      };
      const res = await client.get('/api/v1/satellite/overview', {
        params,
        headers: officerHeaders(),
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load satellite overview');
    }
  },

  getSatelliteAlerts: async (status = null) => {
    try {
      const params = status && status !== 'ALL' ? { status } : undefined;
      const res = await client.get('/api/v1/satellite/alerts', {
        params,
        headers: officerHeaders(),
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load satellite alerts');
    }
  },

  scanSatelliteAlerts: async () => {
    try {
      const res = await client.post('/api/v1/satellite/alerts/scan', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to scan satellite sources for hazards');
    }
  },

  verifySatelliteAlert: async (alertRef, payload) => {
    try {
      const res = await client.post(
        `/api/v1/satellite/alerts/${encodeURIComponent(alertRef)}/verify`,
        payload,
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to verify satellite alert');
    }
  },

  // --- Interactive Disaster Simulation Lab (Officer-only sandbox) ---
  getSimulationLabState: async () => {
    try {
      const res = await client.get('/api/v1/simulation/state', { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to fetch Disaster Simulation Lab state');
    }
  },

  startSimulationLab: async ({ scenario_key = 'urban_flood', speed = 1.0, radius_m = 2000.0 } = {}) => {
    try {
      const res = await client.post(
        '/api/v1/simulation/start',
        { scenario_key, speed, radius_m },
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to start disaster simulation');
    }
  },

  pauseSimulationLab: async () => {
    try {
      const res = await client.post('/api/v1/simulation/pause', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to pause disaster simulation');
    }
  },

  stopSimulationLab: async () => {
    try {
      const res = await client.post('/api/v1/simulation/stop', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to stop disaster simulation');
    }
  },

  resumeSimulationLab: async (speed = null) => {
    try {
      const params = speed ? { speed } : undefined;
      const res = await client.post('/api/v1/simulation/resume', {}, { params, headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to resume disaster simulation');
    }
  },

  setSimulationLabSpeed: async (speed) => {
    try {
      const res = await client.post('/api/v1/simulation/speed', {}, { params: { speed }, headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to change simulation speed');
    }
  },

  stepSimulationLab: async () => {
    try {
      const res = await client.post('/api/v1/simulation/step', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to advance simulation step');
    }
  },

  stepSimulatedVehicle: async () => {
    try {
      const res = await client.post('/api/v1/simulation/vehicle/step', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to advance simulated vehicle');
    }
  },

  resetSimulationLab: async () => {
    try {
      const res = await client.post('/api/v1/simulation/reset', {}, { headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to reset simulation lab');
    }
  },

  replaySimulationLab: async (speed = null) => {
    try {
      const params = speed ? { speed } : undefined;
      const res = await client.post('/api/v1/simulation/replay', {}, { params, headers: officerHeaders() });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to replay disaster simulation');
    }
  },

  acknowledgeSimulatedIncident: async (incidentId) => {
    try {
      const res = await client.post(
        `/api/v1/simulation/incidents/${incidentId}/acknowledge`,
        {},
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to acknowledge simulated alert');
    }
  },

  verifySimulatedIncident: async (incidentId) => {
    try {
      const res = await client.post(
        `/api/v1/simulation/incidents/${incidentId}/verify`,
        {},
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to verify simulated incident');
    }
  },

  assignSimulatedIncident: async (incidentId, teamId = null) => {
    try {
      const res = await client.post(
        `/api/v1/simulation/incidents/${incidentId}/assign`,
        teamId ? { team_id: teamId } : {},
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to assign team to simulated incident');
    }
  },

  getPublicDemoTrackPreview: async () => {
    try {
      const res = await client.get('/api/v1/simulation/public-track');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load public demo tracking preview');
    }
  },

  dispatchSimulatedIncident: async (incidentId, teamId = null) => {
    try {
      const res = await client.post(
        `/api/v1/simulation/incidents/${incidentId}/dispatch`,
        teamId ? { team_id: teamId } : {},
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to dispatch team to simulated incident');
    }
  },

  updateSimulatedIncidentStatus: async (incidentId, status) => {
    try {
      const res = await client.post(
        `/api/v1/simulation/incidents/${incidentId}/status`,
        { status },
        { headers: officerHeaders() }
      );
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to update simulated incident status');
    }
  },

  // --- Chennai Master Geospatial APIs (Phase 5 & 6) ---
  getGeographyLayer: async (layerSlug, params = {}) => {
    try {
      const res = await client.get(`/api/v1/geography/${layerSlug}`, { params });
      return res.data;
    } catch (e) {
      throw extractError(e, `Failed to load Chennai ${layerSlug} layer`);
    }
  },

  getChennaiCmaBoundary: async () => {
    try {
      const res = await client.get('/api/v1/geography/cma-boundary');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load Chennai CMA boundary');
    }
  },

  getChennaiSchoolPreparedness: async (schoolId, params = {}) => {
    try {
      const res = await client.get(`/api/v1/geography/schools/${schoolId}/preparedness`, {
        params,
      });
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load Chennai school preparedness');
    }
  },

  getGeographyProvenance: async () => {
    try {
      const res = await client.get('/api/v1/geography/provenance');
      return res.data;
    } catch (e) {
      throw extractError(e, 'Failed to load Chennai dataset provenance');
    }
  },
};
