import test from 'node:test';
import assert from 'node:assert/strict';

import {
  EPISTEMIC_LABELS,
  FEED_CLASSIFICATIONS,
  buildSatelliteMapLegend,
  classifyFeedFreshness,
  formatUtcTimestamp,
  isLayerDataAvailable,
} from '../src/utils/satelliteIntelHelpers.js';

test('classifyFeedFreshness never marks satellite or unavailable feeds as LIVE', () => {
  const nrtSat = classifyFeedFreshness({
    isLive: false,
    freshnessTier: 'NEAR_REAL_TIME_SATELLITE',
    status: 'AVAILABLE',
  });
  assert.equal(nrtSat.key, FEED_CLASSIFICATIONS.NEAR_REAL_TIME_SATELLITE.key);
  assert.notEqual(nrtSat.key, 'LIVE_FIELD_RESPONSE');

  const histSat = classifyFeedFreshness({
    isLive: false,
    freshnessTier: 'HISTORICAL_SATELLITE',
    status: 'AVAILABLE',
  });
  assert.equal(histSat.key, FEED_CLASSIFICATIONS.HISTORICAL_SATELLITE.key);

  const keyRequired = classifyFeedFreshness({
    isLive: true,
    freshnessTier: 'NEAR_REAL_TIME_SATELLITE',
    status: 'KEY_REQUIRED',
  });
  assert.equal(keyRequired.key, FEED_CLASSIFICATIONS.UNAVAILABLE.key);

  const liveField = classifyFeedFreshness({
    isLive: true,
    freshnessTier: 'LIVE',
    status: 'AVAILABLE',
  });
  assert.equal(liveField.key, FEED_CLASSIFICATIONS.LIVE_FIELD_RESPONSE.key);
});

test('epistemic labels clearly separate citizen reports, satellite signals, official EMS, and advisory model estimates', () => {
  assert.match(EPISTEMIC_LABELS.MODEL_ASSESSMENT.label, /Not Official Confirmation/i);
  assert.match(EPISTEMIC_LABELS.SATELLITE_OBSERVATION.label, /Unverified/i);
  assert.match(EPISTEMIC_LABELS.CITIZEN_REPORT.label, /Citizen/i);
  assert.match(EPISTEMIC_LABELS.OFFICIAL_CONFIRMATION.label, /Official/i);
});

test('buildSatelliteMapLegend & isLayerDataAvailable enforce honest layer states', () => {
  const legend = buildSatelliteMapLegend({ responseVehicle: true, floodExtent: false });
  const vehicleItem = legend.find((item) => item.key === 'responseVehicle');
  const floodItem = legend.find((item) => item.key === 'floodExtent');
  assert.equal(vehicleItem.active, true);
  assert.equal(floodItem.active, false);
  assert.equal(formatUtcTimestamp(null), 'Unavailable');

  assert.equal(isLayerDataAvailable('fireHotspots', { fire_detection: { status: 'KEY_REQUIRED' } }, null), false);
  assert.equal(
    isLayerDataAvailable('floodExtent', { flood_detection: { sar_layer: { tile_url_template: 'https://example.com/{z}.png' } } }, null),
    true
  );
  assert.equal(isLayerDataAvailable('cycloneMonitoring', { cyclone_and_rainfall: { gdacs_cyclones: { cyclones: [] } } }, null), false);
});
