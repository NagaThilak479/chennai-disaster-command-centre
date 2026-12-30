import test from 'node:test';
import assert from 'node:assert/strict';

import {
  getHazardRiskStyle,
  interpolateDemoVehiclePosition,
  isStaleResolvedSimEvent,
  partitionIncidentsByResolution,
  ringLngLatToLatLng,
  shouldRenderSimulationOverlay,
} from '../src/utils/simulationLabHelpers.js';

test('getHazardRiskStyle maps severities to required Yellow/Orange/Red/Dark Red colours', () => {
  assert.equal(getHazardRiskStyle('LOW').fillColor, '#EAB308');
  assert.equal(getHazardRiskStyle('MODERATE').fillColor, '#EA580C');
  assert.equal(getHazardRiskStyle('HIGH').fillColor, '#DC2626');
  assert.equal(getHazardRiskStyle('CRITICAL').fillColor, '#991B1B');
});

test('ringLngLatToLatLng flips GeoJSON [lng, lat] pairs to Leaflet [lat, lng]', () => {
  const converted = ringLngLatToLatLng([
    [80.24, 13.01],
    [80.25, 13.02],
  ]);
  assert.deepEqual(converted, [
    [13.01, 80.24],
    [13.02, 80.25],
  ]);
});

test('interpolateDemoVehiclePosition moves vehicle along route by dispatch lifecycle status', () => {
  const path = [
    [13.0, 80.2],
    [13.01, 80.21],
    [13.02, 80.22],
  ];
  assert.deepEqual(interpolateDemoVehiclePosition(path, 'ASSIGNED'), [13.0, 80.2]);
  assert.deepEqual(interpolateDemoVehiclePosition(path, 'EN_ROUTE'), [13.01, 80.21]);
  assert.deepEqual(interpolateDemoVehiclePosition(path, 'ARRIVED'), [13.02, 80.22]);
});

test('resolution cleanup helpers hide overlays, partition active vs history, and block stale WS ticks', () => {
  assert.equal(shouldRenderSimulationOverlay(null), false);
  assert.equal(
    shouldRenderSimulationOverlay({ simulation_id: 'SIM-1', status: 'RUNNING', resolved: false }),
    true
  );
  assert.equal(
    shouldRenderSimulationOverlay({ simulation_id: 'SIM-1', status: 'RESOLVED', resolved: true }),
    false
  );
  assert.equal(
    shouldRenderSimulationOverlay(
      { simulation_id: 'SIM-1', status: 'RUNNING' },
      { id: 7, status: 'RESOLVED' }
    ),
    false
  );

  const { active, resolved } = partitionIncidentsByResolution([
    { id: 1, status: 'RESOLVED', is_simulated: true },
    { id: 2, status: 'EN_ROUTE', is_simulated: false },
  ]);
  assert.equal(active.length, 1);
  assert.equal(active[0].id, 2);
  assert.equal(resolved.length, 1);
  assert.equal(resolved[0].id, 1);

  const resInc = new Set([101]);
  const resSim = new Set(['SIM-2026-XYZ']);
  assert.equal(
    isStaleResolvedSimEvent({ simulation_id: 'SIM-2026-XYZ', status: 'RUNNING' }, resInc, resSim),
    true
  );
  assert.equal(
    isStaleResolvedSimEvent({ incident_id: 101, tracking_status: 'EN_ROUTE' }, resInc, resSim),
    true
  );
  assert.equal(
    isStaleResolvedSimEvent({ simulation_id: 'SIM-2026-XYZ', status: 'RESOLVED' }, resInc, resSim),
    false
  );
  assert.equal(
    isStaleResolvedSimEvent({ simulation_id: 'SIM-OTHER-ACTIVE', status: 'RUNNING' }, resInc, resSim),
    false
  );
});
