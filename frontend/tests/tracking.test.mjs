import test from 'node:test';
import assert from 'node:assert/strict';

import {
  createTrackingSyncController,
  deriveTrackingDisplay,
  getTrackingPollIntervalMs,
  isTerminalTrackingState,
  mergeFreshTrackingData,
  mergeTrackingWsMessage,
  parseTrackingPayload,
  resolveTrackingWebSocketUrl,
  shouldRefitTrackingBounds,
} from '../src/utils/tracking.js';

test('Tracking API response parsing normalizes coordinates, ETA, and missing response', () => {
  const raw = {
    complaint_ref: 'CMP-2026-ABC123',
    status: 'RESPONSE_DISPATCHED',
    destination_latitude: '13.0228',
    destination_longitude: '80.2245',
    response: {
      response_status: 'EN_ROUTE',
      assigned_unit_label: 'Unit Alpha',
      current_latitude: '13.0330',
      current_longitude: '80.2330',
      gps_available: true,
      gps_source: 'REAL_BROWSER_GPS',
      is_simulated: false,
      eta_minutes: '6',
      road_eta_minutes: '5.5',
      distance_remaining_km: '2.4',
      road_travel_distance_km: '2.4',
      travel_distance_method: 'OSRM_ROAD_NETWORK',
      estimated_arrival_at: '2026-12-11T13:35:00Z',
      last_location_update: '2026-12-11T13:29:30Z',
      route_coordinates: [
        [13.033, 80.233],
        [13.0228, 80.2245],
      ],
    },
  };

  const parsed = parseTrackingPayload(raw);
  assert.equal(parsed.destination_latitude, 13.0228);
  assert.equal(parsed.destination_longitude, 80.2245);
  assert.equal(parsed.response.current_latitude, 13.033);
  assert.equal(parsed.response.current_longitude, 80.233);
  assert.equal(parsed.response.road_eta_minutes, 5.5);
  assert.equal(parsed.response.road_travel_distance_km, 2.4);
  assert.equal(parsed.response.route_coordinates.length, 2);

  const noResp = parseTrackingPayload({
    complaint_ref: 'CMP-2026-XYZ999',
    status: 'SUBMITTED',
    destination_latitude: 13.02,
    destination_longitude: 80.22,
    response: null,
  });
  assert.equal(noResp.response, null);
});

test('Officer marker movement and ETA updates when backend values change', () => {
  const initial = parseTrackingPayload({
    complaint_ref: 'CMP-2026-MOVE01',
    status: 'RESPONSE_DISPATCHED',
    destination_latitude: 13.0228,
    destination_longitude: 80.2245,
    response: {
      response_status: 'EN_ROUTE',
      current_latitude: 13.033,
      current_longitude: 80.233,
      gps_available: true,
      gps_source: 'REAL_BROWSER_GPS',
      is_simulated: false,
      eta_minutes: 8,
      road_eta_minutes: 7.5,
      road_travel_distance_km: 3.1,
      travel_distance_method: 'OSRM_ROAD_NETWORK',
      last_location_update: '2026-12-11T13:29:00Z',
      route_coordinates: [
        [13.033, 80.233],
        [13.028, 80.228],
        [13.0228, 80.2245],
      ],
    },
  });

  // Ignore message for a different complaint
  const ignored = mergeTrackingWsMessage(initial, {
    type: 'response_location_update',
    data: {
      complaint_ref: 'CMP-2026-OTHER',
      response: { current_latitude: 12.9, current_longitude: 80.1, gps_available: true },
    },
  });
  assert.equal(ignored.response.current_latitude, 13.033);

  // Reject stale polling / WS response with older timestamp
  const stalePoll = mergeFreshTrackingData(initial, {
    complaint_ref: 'CMP-2026-MOVE01',
    status: 'RESPONSE_DISPATCHED',
    destination_latitude: 13.0228,
    destination_longitude: 80.2245,
    response: {
      response_status: 'EN_ROUTE',
      current_latitude: 13.04,
      current_longitude: 80.24,
      gps_available: true,
      last_location_update: '2026-12-11T13:28:00Z',
    },
  });
  assert.equal(stalePoll.response.current_latitude, 13.033);

  // Move officer to new location on same complaint
  const moved = mergeTrackingWsMessage(initial, {
    type: 'response_location_update',
    data: {
      complaint_ref: 'CMP-2026-MOVE01',
      complaint_status: 'RESPONSE_DISPATCHED',
      response: {
        response_status: 'EN_ROUTE',
        current_latitude: 13.026,
        current_longitude: 80.227,
        gps_available: true,
        gps_source: 'REAL_BROWSER_GPS',
        is_simulated: false,
        eta_minutes: 3,
        road_eta_minutes: 2.5,
        road_travel_distance_km: 1.1,
        travel_distance_method: 'OSRM_ROAD_NETWORK',
        last_location_update: '2026-12-11T13:30:00Z',
        route_coordinates: [
          [13.026, 80.227],
          [13.0228, 80.2245],
        ],
      },
    },
  });

  assert.equal(moved.response.current_latitude, 13.026);
  assert.equal(moved.response.current_longitude, 80.227);
  const nowMs = new Date('2026-12-11T13:30:10Z').getTime();
  const display = deriveTrackingDisplay(moved.response, nowMs);
  assert.equal(display.etaMinutes, 2.5);
  assert.equal(display.distanceKm, 1.1);
  assert.equal(display.isOsrmRoute, true);
  assert.equal(display.hasValidRoadRoute, true);
  assert.equal(display.gpsBadgeLabel, 'LIVE GPS');
  assert.equal(display.etaSubtitle, 'Road routing (OSRM)');
});

test('Missing ETA state, OSRM timeout, stale GPS, and simulated demo handling', () => {
  const nowMs = new Date('2026-12-11T13:32:00Z').getTime();

  // OSRM unavailable while GPS is valid
  const osrmDown = deriveTrackingDisplay(
    {
      response_status: 'EN_ROUTE',
      current_latitude: 13.03,
      current_longitude: 80.23,
      gps_available: true,
      gps_source: 'REAL_BROWSER_GPS',
      is_simulated: false,
      eta_minutes: null,
      road_eta_minutes: null,
      road_travel_distance_km: null,
      travel_distance_method: 'OSRM_UNAVAILABLE',
      last_location_update: '2026-12-11T13:31:50Z',
      route_coordinates: [],
    },
    nowMs
  );
  assert.equal(osrmDown.gpsAvailable, true);
  assert.equal(osrmDown.isOsrmUnavailable, true);
  assert.equal(osrmDown.etaMinutes, null);
  assert.equal(osrmDown.distanceKm, null);
  assert.equal(osrmDown.hasValidRoadRoute, false);
  assert.equal(osrmDown.etaSubtitle, 'Live ETA temporarily unavailable.');

  // Stale GPS (>45s)
  const stale = deriveTrackingDisplay(
    {
      response_status: 'EN_ROUTE',
      current_latitude: 13.03,
      current_longitude: 80.23,
      gps_available: true,
      gps_source: 'REAL_BROWSER_GPS',
      is_simulated: false,
      road_eta_minutes: 4.0,
      road_travel_distance_km: 1.5,
      travel_distance_method: 'OSRM_ROAD_NETWORK',
      last_location_update: '2026-12-11T13:30:00Z',
      route_coordinates: [
        [13.03, 80.23],
        [13.0228, 80.2245],
      ],
    },
    nowMs
  );
  assert.equal(stale.isStale, true);
  assert.equal(stale.gpsBadgeLabel, 'GPS STALE');

  // Simulated demo clearly tagged
  const sim = deriveTrackingDisplay(
    {
      response_status: 'EN_ROUTE',
      current_latitude: 13.03,
      current_longitude: 80.23,
      gps_available: true,
      gps_source: 'SIMULATED_DEMO',
      is_simulated: true,
      road_eta_minutes: 4.0,
      road_travel_distance_km: 1.5,
      travel_distance_method: 'OSRM_ROAD_NETWORK',
      last_location_update: '2026-12-11T13:31:55Z',
      route_coordinates: [
        [13.03, 80.23],
        [13.0228, 80.2245],
      ],
    },
    nowMs
  );
  assert.equal(sim.isSimulated, true);
  assert.equal(sim.gpsBadgeLabel, 'DEMO / SIMULATED');
  assert.equal(sim.gpsSourceLabel, 'Simulated Demo');
});

test('Map bounds refit only on initial/appear/out-of-bounds, not routine inside-viewport moves', () => {
  assert.equal(
    shouldRefitTrackingBounds({
      isInitialOrDestChanged: true,
      responderJustAppeared: false,
      containsResponder: true,
    }),
    true
  );
  assert.equal(
    shouldRefitTrackingBounds({
      isInitialOrDestChanged: false,
      responderJustAppeared: true,
      containsResponder: true,
    }),
    true
  );
  assert.equal(
    shouldRefitTrackingBounds({
      isInitialOrDestChanged: false,
      responderJustAppeared: false,
      containsResponder: true,
    }),
    false
  );
  assert.equal(
    shouldRefitTrackingBounds({
      isInitialOrDestChanged: false,
      responderJustAppeared: false,
      containsResponder: false,
    }),
    true
  );
});

test('WebSocket disconnection activates polling fallback, cleans up timers, and stops on completion', async () => {
  assert.equal(
    resolveTrackingWebSocketUrl('cmp-2026-aa11', 'ab12', { VITE_API_BASE_URL: 'http://localhost:8000' }),
    'ws://localhost:8000/ws/complaints/CMP-2026-AA11/tracking?code=AB12'
  );
  assert.equal(getTrackingPollIntervalMs({ VITE_TRACKING_POLL_INTERVAL_MS: '2000' }), 2000);
  assert.equal(getTrackingPollIntervalMs({}), 2500);

  let fakeWs = null;
  const intervals = new Map();
  const timeouts = new Map();
  let nextId = 1;
  let pollCount = 0;
  const statuses = [];
  const wsEvents = [];

  const controller = createTrackingSyncController({
    complaintRef: 'CMP-2026-AA11',
    locationObj: { protocol: 'http:', host: 'localhost:5173' },
    pollIntervalMs: 2500,
    createWebSocket: (url) => {
      fakeWs = {
        url,
        readyState: 0,
        closed: false,
        close() {
          this.closed = true;
          this.readyState = 3;
        },
      };
      return fakeWs;
    },
    fetchTracking: async () => {
      pollCount += 1;
      return { complaint_ref: 'CMP-2026-AA11', status: 'RESPONSE_DISPATCHED' };
    },
    onWsMessage: (msg) => wsEvents.push(msg),
    onStatusChange: (st) => statuses.push(st),
    setTimerFn: (fn, ms) => {
      const id = nextId++;
      timeouts.set(id, { fn, ms });
      return id;
    },
    clearTimerFn: (id) => timeouts.delete(id),
    setIntervalFn: (fn, ms) => {
      const id = nextId++;
      intervals.set(id, { fn, ms });
      return id;
    },
    clearIntervalFn: (id) => intervals.delete(id),
  });

  controller.start();
  assert.equal(fakeWs.url, 'ws://localhost:5173/ws/complaints/CMP-2026-AA11/tracking');
  // Before WS opens, polling fallback is active at 2500ms
  assert.equal(controller.isPollingActive(), true);

  // WS connects -> stops fallback polling
  fakeWs.readyState = 1;
  fakeWs.onopen();
  assert.equal(controller.getStatus(), 'connected');
  assert.equal(controller.isPollingActive(), false);

  // WS delivers update
  fakeWs.onmessage({ data: JSON.stringify({ type: 'response_location_update', data: { complaint_ref: 'CMP-2026-AA11' } }) });
  assert.equal(wsEvents.length, 1);

  // WS disconnects -> polling fallback resumes & reconnect timer scheduled
  fakeWs.readyState = 3;
  fakeWs.onclose();
  assert.equal(controller.getStatus(), 'disconnected');
  assert.equal(controller.isPollingActive(), true);
  assert.equal(timeouts.size, 1);

  // Execute one polling tick
  const [{ fn: pollFn }] = Array.from(intervals.values());
  await pollFn();
  assert.equal(pollCount, 1);

  // Component cleanup / unmount -> clears all timers and closes WS
  controller.stop();
  assert.equal(controller.getStatus(), 'idle');
  assert.equal(controller.isPollingActive(), false);
  assert.equal(intervals.size, 0);
  assert.equal(timeouts.size, 0);

  // Terminal states stop updates
  assert.equal(isTerminalTrackingState({ status: 'RESOLVED' }), true);
  assert.equal(isTerminalTrackingState({ status: 'RESPONSE_DISPATCHED', response: { response_status: 'CANCELLED' } }), true);
  assert.equal(isTerminalTrackingState({ status: 'RESPONSE_DISPATCHED', response: { response_status: 'EN_ROUTE' } }), false);
});
