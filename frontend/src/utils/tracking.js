export const DEFAULT_POLL_INTERVAL_MS = 2500;
export const DEFAULT_STALE_GPS_SECONDS = 45;

export function getTrackingPollIntervalMs(env = {}) {
  const raw = Number(env?.VITE_TRACKING_POLL_INTERVAL_MS);
  if (Number.isFinite(raw) && raw >= 1000) {
    return raw;
  }
  return DEFAULT_POLL_INTERVAL_MS;
}

export function resolveWsBaseUrl(env = {}, locationObj = typeof window !== 'undefined' ? window.location : null) {
  if (env?.VITE_WS_URL) {
    return String(env.VITE_WS_URL).replace(/\/+$/, '');
  }
  const apiBase = env?.VITE_API_BASE_URL;
  if (apiBase && /^https?:\/\//i.test(apiBase)) {
    const u = new URL(apiBase);
    const proto = u.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${u.host}`;
  }
  if (locationObj) {
    const proto = locationObj.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${locationObj.host}`;
  }
  return 'ws://127.0.0.1:8000';
}

export function resolveTrackingWebSocketUrl(
  complaintRef,
  trackingCode = '',
  env = {},
  locationObj = typeof window !== 'undefined' ? window.location : null
) {
  const cleanedRef = String(complaintRef || '').trim().toUpperCase();
  if (!cleanedRef) return null;
  const base = resolveWsBaseUrl(env, locationObj);
  const cleanedCode = String(trackingCode || '').trim().toUpperCase();
  const qs = cleanedCode ? `?code=${encodeURIComponent(cleanedCode)}` : '';
  return `${base}/ws/complaints/${encodeURIComponent(cleanedRef)}/tracking${qs}`;
}

export function isTerminalTrackingState(trackedData) {
  if (!trackedData) return false;
  const status = String(trackedData.status || '').toUpperCase();
  const respStatus = String(trackedData.response?.response_status || '').toUpperCase();
  return (
    status === 'RESOLVED' ||
    status === 'REJECTED' ||
    respStatus === 'RESOLVED' ||
    respStatus === 'CANCELLED'
  );
}

export function parseTrackingPayload(data) {
  if (!data || typeof data !== 'object') return null;
  const resp = data.response && typeof data.response === 'object' ? data.response : null;
  return {
    ...data,
    destination_latitude: Number.isFinite(Number(data.destination_latitude))
      ? Number(data.destination_latitude)
      : null,
    destination_longitude: Number.isFinite(Number(data.destination_longitude))
      ? Number(data.destination_longitude)
      : null,
    response: resp
      ? {
          ...resp,
          current_latitude:
            resp.current_latitude !== null &&
            resp.current_latitude !== undefined &&
            Number.isFinite(Number(resp.current_latitude))
              ? Number(resp.current_latitude)
              : null,
          current_longitude:
            resp.current_longitude !== null &&
            resp.current_longitude !== undefined &&
            Number.isFinite(Number(resp.current_longitude))
              ? Number(resp.current_longitude)
              : null,
          eta_minutes:
            resp.eta_minutes !== null && resp.eta_minutes !== undefined && Number.isFinite(Number(resp.eta_minutes))
              ? Number(resp.eta_minutes)
              : null,
          road_eta_minutes:
            resp.road_eta_minutes !== null &&
            resp.road_eta_minutes !== undefined &&
            Number.isFinite(Number(resp.road_eta_minutes))
              ? Number(resp.road_eta_minutes)
              : null,
          distance_remaining_km:
            resp.distance_remaining_km !== null &&
            resp.distance_remaining_km !== undefined &&
            Number.isFinite(Number(resp.distance_remaining_km))
              ? Number(resp.distance_remaining_km)
              : null,
          road_travel_distance_km:
            resp.road_travel_distance_km !== null &&
            resp.road_travel_distance_km !== undefined &&
            Number.isFinite(Number(resp.road_travel_distance_km))
              ? Number(resp.road_travel_distance_km)
              : null,
          route_coordinates: Array.isArray(resp.route_coordinates) ? resp.route_coordinates : [],
        }
      : null,
  };
}

function isNewerOrEqualTrack(prevResp, nextResp) {
  if (!prevResp || !nextResp) return true;
  const nextStatus = String(nextResp.response_status || '').toUpperCase();
  if (nextStatus === 'RESOLVED' || nextStatus === 'CANCELLED' || nextStatus === 'ARRIVED') {
    return true;
  }
  const prevIso = prevResp.last_location_update || prevResp.last_gps_at;
  const nextIso = nextResp.last_location_update || nextResp.last_gps_at;
  if (!prevIso || !nextIso) return true;
  const prevMs = Date.parse(prevIso);
  const nextMs = Date.parse(nextIso);
  if (!Number.isFinite(prevMs) || !Number.isFinite(nextMs)) return true;
  return nextMs >= prevMs;
}

export function mergeFreshTrackingData(prev, nextRaw) {
  const next = parseTrackingPayload(nextRaw);
  if (!next) return prev;
  if (!prev || prev.complaint_ref !== next.complaint_ref) return next;

  if (!isNewerOrEqualTrack(prev.response, next.response)) {
    return {
      ...next,
      response: prev.response,
    };
  }
  return next;
}

export function mergeTrackingWsMessage(prev, msg) {
  if (!msg || typeof msg !== 'object' || !msg.type) return prev;
  const data = msg.data;
  if (!data || typeof data !== 'object') return prev;

  const activeRef = String(prev?.complaint_ref || '').trim().toUpperCase();
  const msgRef = String(data.complaint_ref || '').trim().toUpperCase();
  if (activeRef && msgRef && msgRef !== activeRef) {
    return prev;
  }

  if (msg.type === 'tracking_snapshot') {
    return mergeFreshTrackingData(prev, data);
  }

  if (msg.type === 'response_location_update') {
    if (!prev) return prev;
    const candidateResp = data.response ? parseTrackingPayload({ response: data.response })?.response : prev.response;
    const nextResp = isNewerOrEqualTrack(prev.response, candidateResp) ? candidateResp : prev.response;
    return {
      ...prev,
      status: data.complaint_status || prev.status,
      public_note: data.public_note ?? prev.public_note,
      response: nextResp,
    };
  }

  if (msg.type === 'complaint_updated') {
    if (!prev) return prev;
    return {
      ...prev,
      status: data.status || prev.status,
      public_note: data.public_note ?? prev.public_note,
      updated_at: data.updated_at ?? prev.updated_at,
    };
  }

  return prev;
}

export function deriveTrackingDisplay(response, nowMs = Date.now(), staleThresholdSec = DEFAULT_STALE_GPS_SECONDS) {
  if (!response) {
    return {
      gpsAvailable: false,
      isSimulated: false,
      isStale: false,
      gpsBadgeLabel: 'PENDING',
      gpsSourceLabel: 'Not dispatched',
      lastLocationUpdate: null,
      gpsAgeSeconds: null,
      etaMinutes: null,
      distanceKm: null,
      estimatedArrivalAt: null,
      travelMethod: null,
      isOsrmRoute: false,
      isOsrmUnavailable: false,
      hasValidRoadRoute: false,
      etaSubtitle: 'Waiting for officer dispatch',
    };
  }

  const respStatus = String(response.response_status || '').toUpperCase();
  const gpsAvailable = Boolean(
    response.gps_available &&
      Number.isFinite(Number(response.current_latitude)) &&
      Number.isFinite(Number(response.current_longitude))
  );
  const isSimulated = Boolean(response.is_simulated || response.gps_source === 'SIMULATED_DEMO');
  const lastLocationUpdate = response.last_location_update || response.last_gps_at || null;

  let gpsAgeSeconds = null;
  if (lastLocationUpdate) {
    const parsedMs = new Date(lastLocationUpdate).getTime();
    if (Number.isFinite(parsedMs)) {
      gpsAgeSeconds = Math.max(0, Math.round((nowMs - parsedMs) / 1000));
    }
  }

  const isTerminalOrArrived =
    respStatus === 'ARRIVED' || respStatus === 'RESOLVED' || respStatus === 'CANCELLED';
  const isStale = Boolean(
    gpsAvailable &&
      gpsAgeSeconds !== null &&
      gpsAgeSeconds > staleThresholdSec &&
      !isTerminalOrArrived
  );

  const travelMethod = response.travel_distance_method || response.routing_source || null;
  const isOsrmRoute =
    travelMethod === 'OSRM_ROAD_NETWORK' ||
    travelMethod === 'OSRM_PUBLIC' ||
    travelMethod === 'osrm_live';
  const isRoadGraph = travelMethod === 'CHENNAI_OSM_ROAD_GRAPH_ASTAR';
  const isStraightLine = travelMethod === 'STRAIGHT_LINE_ESTIMATE';
  const isOnSite = travelMethod === 'ON_SITE' || respStatus === 'ARRIVED';
  const isOsrmUnavailable = travelMethod === 'OSRM_UNAVAILABLE';

  let etaMinutes = null;
  if (isOnSite) {
    etaMinutes = 0;
  } else if (gpsAvailable && !isOsrmUnavailable && !isStraightLine) {
    const rawEta = response.road_eta_minutes ?? response.eta_minutes;
    if (rawEta !== null && rawEta !== undefined && Number.isFinite(Number(rawEta))) {
      etaMinutes = Number(rawEta);
    }
  } else if (gpsAvailable && isStraightLine) {
    const rawEta = response.eta_minutes;
    if (rawEta !== null && rawEta !== undefined && Number.isFinite(Number(rawEta))) {
      etaMinutes = Number(rawEta);
    }
  }

  let distanceKm = null;
  if (isOnSite) {
    distanceKm = 0;
  } else if (gpsAvailable && !isOsrmUnavailable && !isStraightLine) {
    const rawDist = response.road_travel_distance_km ?? response.distance_remaining_km;
    if (rawDist !== null && rawDist !== undefined && Number.isFinite(Number(rawDist))) {
      distanceKm = Number(rawDist);
    }
  }

  const hasValidRoadRoute = Boolean(
    gpsAvailable &&
      Array.isArray(response.route_coordinates) &&
      response.route_coordinates.length >= 2 &&
      !isOsrmUnavailable &&
      !isStraightLine
  );

  let etaSubtitle = 'Waiting for responder GPS';
  if (respStatus === 'ARRIVED') {
    etaSubtitle = 'Responder arrived on site';
  } else if (respStatus === 'RESOLVED') {
    etaSubtitle = 'Response completed';
  } else if (respStatus === 'CANCELLED') {
    etaSubtitle = 'Dispatch cancelled';
  } else if (!gpsAvailable) {
    etaSubtitle = 'Waiting for responder GPS';
  } else if (isOsrmUnavailable || etaMinutes === null) {
    etaSubtitle = 'Live ETA temporarily unavailable.';
  } else if (isOsrmRoute) {
    etaSubtitle = 'Road routing (OSRM)';
  } else if (isRoadGraph) {
    etaSubtitle = 'Road routing (Chennai OSM)';
  } else if (isStraightLine) {
    etaSubtitle = 'Approximate estimate (road routing unavailable)';
  } else if (isOnSite) {
    etaSubtitle = 'Responder on site';
  }

  let gpsBadgeLabel = 'LIVE GPS';
  if (respStatus === 'CANCELLED') {
    gpsBadgeLabel = 'CANCELLED';
  } else if (!gpsAvailable) {
    gpsBadgeLabel = 'GPS UNAVAILABLE';
  } else if (isStale) {
    gpsBadgeLabel = 'GPS STALE';
  } else if (isSimulated) {
    gpsBadgeLabel = 'DEMO / SIMULATED';
  }

  let gpsSourceLabel = 'Unavailable';
  if (gpsAvailable) {
    gpsSourceLabel = isSimulated ? 'Simulated Demo' : 'Live Device GPS';
  }

  return {
    gpsAvailable,
    isSimulated,
    isStale,
    gpsBadgeLabel,
    gpsSourceLabel,
    lastLocationUpdate,
    gpsAgeSeconds,
    etaMinutes,
    distanceKm,
    estimatedArrivalAt: response.estimated_arrival_at || null,
    travelMethod,
    isOsrmRoute,
    isOsrmUnavailable,
    isStraightLine,
    hasValidRoadRoute,
    etaSubtitle,
  };
}

export function shouldRefitTrackingBounds({
  isInitialOrDestChanged,
  responderJustAppeared,
  containsResponder,
}) {
  if (isInitialOrDestChanged) return true;
  if (responderJustAppeared) return true;
  if (containsResponder === false) return true;
  return false;
}

export function createTrackingSyncController({
  complaintRef,
  trackingCode = '',
  env = {},
  locationObj = typeof window !== 'undefined' ? window.location : null,
  pollIntervalMs = getTrackingPollIntervalMs(env),
  createWebSocket = (url) => new WebSocket(url),
  fetchTracking,
  onWsMessage,
  onPollData,
  onPollError,
  onStatusChange,
  setTimerFn = setTimeout,
  clearTimerFn = clearTimeout,
  setIntervalFn = setInterval,
  clearIntervalFn = clearInterval,
}) {
  let stopped = false;
  let ws = null;
  let reconnectTimer = null;
  let pollTimer = null;
  let pollInFlight = false;
  let attempt = 0;
  let currentStatus = 'idle';

  const setStatus = (next) => {
    if (currentStatus === next) return;
    currentStatus = next;
    if (onStatusChange) onStatusChange(next);
  };

  const stopPolling = () => {
    if (pollTimer !== null) {
      clearIntervalFn(pollTimer);
      pollTimer = null;
    }
  };

  const runPoll = async () => {
    if (stopped || !fetchTracking || pollInFlight) return;
    pollInFlight = true;
    try {
      const data = await fetchTracking(complaintRef, trackingCode);
      if (!stopped && onPollData) {
        onPollData(data);
      }
    } catch (err) {
      if (!stopped && onPollError) {
        onPollError(err);
      }
    } finally {
      pollInFlight = false;
    }
  };

  const startPolling = () => {
    if (stopped || pollTimer !== null || !fetchTracking) return;
    pollTimer = setIntervalFn(runPoll, pollIntervalMs);
  };

  const connect = () => {
    if (stopped) return;
    if (ws && ws.readyState <= 1) return;

    const wsUrl = resolveTrackingWebSocketUrl(complaintRef, trackingCode, env, locationObj);
    if (!wsUrl) return;

    setStatus('connecting');
    try {
      ws = createWebSocket(wsUrl);
    } catch {
      setStatus('disconnected');
      startPolling();
      return;
    }

    ws.onopen = () => {
      if (stopped) {
        ws.close();
        return;
      }
      attempt = 0;
      setStatus('connected');
      stopPolling();
    };

    ws.onmessage = (event) => {
      if (stopped) return;
      try {
        const parsed = JSON.parse(event.data);
        if (onWsMessage) {
          onWsMessage(parsed);
        }
      } catch {
        // Ignore malformed frames
      }
    };

    ws.onerror = () => {
      if (!stopped) {
        setStatus('error');
        startPolling();
      }
    };

    ws.onclose = () => {
      ws = null;
      if (stopped) return;
      setStatus('disconnected');
      startPolling();
      const delayMs = Math.min(10000, 1000 * Math.pow(2, attempt));
      attempt += 1;
      reconnectTimer = setTimerFn(connect, delayMs);
    };
  };

  const start = () => {
    stopped = false;
    startPolling();
    connect();
  };

  const stop = () => {
    stopped = true;
    if (reconnectTimer !== null) {
      clearTimerFn(reconnectTimer);
      reconnectTimer = null;
    }
    stopPolling();
    if (ws) {
      try {
        ws.close();
      } catch {
        // Ignore close error
      }
      ws = null;
    }
    setStatus('idle');
  };

  return {
    start,
    stop,
    runPoll,
    getStatus: () => currentStatus,
    isPollingActive: () => pollTimer !== null,
  };
}
