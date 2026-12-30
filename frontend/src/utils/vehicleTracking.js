const EARTH_RADIUS_M = 6371000;
const MIN_HEADING_MOVE_METERS = 4;

export function haversineMeters(lat1, lng1, lat2, lng2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
}

/**
 * Forward geographic azimuth in degrees [0, 360), where 0 = North, 90 = East.
 */
export function computeBearingDeg(lat1, lng1, lat2, lng2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const toDeg = (rad) => (rad * 180) / Math.PI;
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const dLambda = toRad(lng2 - lng1);

  const y = Math.sin(dLambda) * Math.cos(phi2);
  const x =
    Math.cos(phi1) * Math.sin(phi2) -
    Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLambda);
  const theta = Math.atan2(y, x);
  return (toDeg(theta) + 360) % 360;
}

/**
 * Shortest-path angular interpolation (handles 355° -> 5° cleanly without spinning backwards).
 */
export function interpolateAngleDeg(fromDeg, toDeg, t) {
  const clamped = Math.max(0, Math.min(1, t));
  const a = ((fromDeg % 360) + 360) % 360;
  const b = ((toDeg % 360) + 360) % 360;
  let delta = b - a;
  if (delta > 180) delta -= 360;
  if (delta < -180) delta += 360;
  return (a + delta * clamped + 360) % 360;
}

/**
 * Compute updated heading only when movement exceeds GPS jitter threshold.
 */
export function resolveVehicleHeading({
  prevPos,
  nextPos,
  prevHeading = 0,
  routeCoordinates = [],
  destinationPos = null,
  minMoveMeters = MIN_HEADING_MOVE_METERS,
}) {
  if (!nextPos) return prevHeading;

  if (prevPos) {
    const movedM = haversineMeters(prevPos[0], prevPos[1], nextPos[0], nextPos[1]);
    if (movedM >= minMoveMeters) {
      return computeBearingDeg(prevPos[0], prevPos[1], nextPos[0], nextPos[1]);
    }
    return prevHeading;
  }

  // Initial fix: orient along the first meaningful vertex of the road route (or toward destination)
  if (Array.isArray(routeCoordinates) && routeCoordinates.length >= 2) {
    for (let i = 0; i < routeCoordinates.length; i += 1) {
      const pt = routeCoordinates[i];
      if (!Array.isArray(pt) || pt.length < 2) continue;
      const lat = Number(pt[0]);
      const lng = Number(pt[1]);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
      if (haversineMeters(nextPos[0], nextPos[1], lat, lng) >= minMoveMeters) {
        return computeBearingDeg(nextPos[0], nextPos[1], lat, lng);
      }
    }
  }

  if (destinationPos && haversineMeters(nextPos[0], nextPos[1], destinationPos[0], destinationPos[1]) >= minMoveMeters) {
    return computeBearingDeg(nextPos[0], nextPos[1], destinationPos[0], destinationPos[1]);
  }

  return prevHeading;
}

function nearestRouteIndex(point, routeCoords, maxSnapMeters = 60) {
  if (!Array.isArray(routeCoords) || routeCoords.length < 2) return -1;
  let bestIdx = -1;
  let bestDist = Infinity;
  for (let i = 0; i < routeCoords.length; i += 1) {
    const pt = routeCoords[i];
    if (!Array.isArray(pt) || pt.length < 2) continue;
    const d = haversineMeters(point[0], point[1], Number(pt[0]), Number(pt[1]));
    if (d < bestDist) {
      bestDist = d;
      bestIdx = i;
    }
  }
  return bestDist <= maxSnapMeters ? bestIdx : -1;
}

/**
 * Build a smooth geographic path from `fromPos` to `toPos`.
 * When both points lie near the active OSRM road route in forward order, follow the road
 * vertices between them so the vehicle hugs bends; otherwise interpolate directly between
 * the genuine GPS coordinates.
 */
export function buildInterpolationPath(fromPos, toPos, routeCoordinates = []) {
  if (!fromPos) return [toPos];
  const dist = haversineMeters(fromPos[0], fromPos[1], toPos[0], toPos[1]);
  if (dist < 1) return [toPos];

  if (Array.isArray(routeCoordinates) && routeCoordinates.length >= 2) {
    const startIdx = nearestRouteIndex(fromPos, routeCoordinates, 65);
    const endIdx = nearestRouteIndex(toPos, routeCoordinates, 65);
    if (startIdx !== -1 && endIdx !== -1 && endIdx > startIdx && endIdx - startIdx <= 40) {
      const path = [fromPos];
      for (let i = startIdx + 1; i < endIdx; i += 1) {
        const pt = routeCoordinates[i];
        path.push([Number(pt[0]), Number(pt[1])]);
      }
      path.push(toPos);
      return path;
    }
  }

  return [fromPos, toPos];
}

/**
 * Sample a point and local heading along a polyline path at normalized progress t in [0, 1].
 */
export function sampleAlongPath(path, t, fallbackHeading = 0) {
  if (!Array.isArray(path) || path.length === 0) {
    return { position: null, heading: fallbackHeading };
  }
  if (path.length === 1) {
    return { position: path[0], heading: fallbackHeading };
  }

  const clamped = Math.max(0, Math.min(1, t));
  const segLengths = [];
  let totalLen = 0;
  for (let i = 0; i < path.length - 1; i += 1) {
    const len = haversineMeters(path[i][0], path[i][1], path[i + 1][0], path[i + 1][1]);
    segLengths.push(len);
    totalLen += len;
  }

  if (totalLen < 0.5) {
    return { position: path[path.length - 1], heading: fallbackHeading };
  }

  const targetDist = totalLen * clamped;
  let acc = 0;
  for (let i = 0; i < segLengths.length; i += 1) {
    const segLen = segLengths[i];
    if (acc + segLen >= targetDist || i === segLengths.length - 1) {
      const localT = segLen > 0 ? (targetDist - acc) / segLen : 1;
      const a = path[i];
      const b = path[i + 1];
      const lat = a[0] + (b[0] - a[0]) * localT;
      const lng = a[1] + (b[1] - a[1]) * localT;
      const heading =
        segLen >= MIN_HEADING_MOVE_METERS
          ? computeBearingDeg(a[0], a[1], b[0], b[1])
          : fallbackHeading;
      return { position: [lat, lng], heading };
    }
    acc += segLen;
  }

  return { position: path[path.length - 1], heading: fallbackHeading };
}
