import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildInterpolationPath,
  computeBearingDeg,
  interpolateAngleDeg,
  resolveVehicleHeading,
  sampleAlongPath,
} from '../src/utils/vehicleTracking.js';

test('computeBearingDeg computes true cardinal headings', () => {
  const north = computeBearingDeg(13.0, 80.2, 13.01, 80.2);
  assert.ok(Math.abs(north - 0) < 0.5 || Math.abs(north - 360) < 0.5);

  const east = computeBearingDeg(13.0, 80.2, 13.0, 80.21);
  assert.ok(Math.abs(east - 90) < 0.5);

  const south = computeBearingDeg(13.01, 80.2, 13.0, 80.2);
  assert.ok(Math.abs(south - 180) < 0.5);

  const west = computeBearingDeg(13.0, 80.21, 13.0, 80.2);
  assert.ok(Math.abs(west - 270) < 0.5);
});

test('interpolateAngleDeg takes shortest angular path across 360/0 wrap', () => {
  const midCw = interpolateAngleDeg(350, 10, 0.5);
  assert.ok(Math.abs(midCw - 0) < 0.01 || Math.abs(midCw - 360) < 0.01);

  const midCcw = interpolateAngleDeg(10, 350, 0.5);
  assert.ok(Math.abs(midCcw - 0) < 0.01 || Math.abs(midCcw - 360) < 0.01);
});

test('resolveVehicleHeading ignores GPS noise below threshold and aligns initial fix with route', () => {
  // Stationary GPS jitter (~1.1 m) must NOT spin the truck
  const jitterHeading = resolveVehicleHeading({
    prevPos: [13.03000, 80.23000],
    nextPos: [13.03001, 80.23000],
    prevHeading: 135,
  });
  assert.equal(jitterHeading, 135);

  // Genuine move East (~110 m) updates heading to ~90°
  const movedHeading = resolveVehicleHeading({
    prevPos: [13.0300, 80.2300],
    nextPos: [13.0300, 80.2310],
    prevHeading: 135,
  });
  assert.ok(Math.abs(movedHeading - 90) < 1);

  // First GPS fix with OSRM road route points south along route
  const initialHeading = resolveVehicleHeading({
    prevPos: null,
    nextPos: [13.0300, 80.2300],
    routeCoordinates: [
      [13.0300, 80.2300],
      [13.0285, 80.2300],
      [13.0270, 80.2300],
    ],
  });
  assert.ok(Math.abs(initialHeading - 180) < 1);
});

test('buildInterpolationPath follows OSRM road bends and falls back cleanly on deviation', () => {
  const route = [
    [13.0300, 80.2300],
    [13.0300, 80.2315], // East bend
    [13.0285, 80.2315], // South turn
    [13.0270, 80.2315],
  ];

  // Moving from vertex 0 to vertex 2 includes the intermediate corner vertex 1
  const onRoutePath = buildInterpolationPath([13.0300, 80.2300], [13.0285, 80.2315], route);
  assert.equal(onRoutePath.length, 3);
  assert.deepEqual(onRoutePath[1], [13.0300, 80.2315]);

  // Midpoint along curved path sits near the corner and turns East->South
  const early = sampleAlongPath(onRoutePath, 0.25, 0);
  assert.ok(Math.abs(early.heading - 90) < 1);
  const late = sampleAlongPath(onRoutePath, 0.75, 0);
  assert.ok(Math.abs(late.heading - 180) < 1);
  const end = sampleAlongPath(onRoutePath, 1.0, 0);
  assert.deepEqual(end.position, [13.0285, 80.2315]);

  // Off-route deviation (>65m away from route) interpolates directly without inventing fake route points
  const offRoutePath = buildInterpolationPath([13.0300, 80.2300], [13.0350, 80.2400], route);
  assert.equal(offRoutePath.length, 2);
});
