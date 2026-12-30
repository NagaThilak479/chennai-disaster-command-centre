/**
 * Pure colour-coding, polygon parsing, and formatting utilities for the Disaster Simulation Lab.
 */

export function getHazardRiskStyle(severity = 'LOW') {
  const s = String(severity || '').toUpperCase();
  if (s === 'CRITICAL') {
    return {
      color: '#991B1B',
      fillColor: '#991B1B',
      badgeClass: 'bg-[#991B1B]/15 text-[#991B1B] border-[#991B1B]/35',
      label: 'CRITICAL (Dark Red)',
    };
  }
  if (s === 'HIGH') {
    return {
      color: '#DC2626',
      fillColor: '#DC2626',
      badgeClass: 'bg-[#DC2626]/15 text-[#DC2626] border-[#DC2626]/35',
      label: 'HIGH (Red)',
    };
  }
  if (s === 'MODERATE' || s === 'MEDIUM') {
    return {
      color: '#EA580C',
      fillColor: '#EA580C',
      badgeClass: 'bg-[#EA580C]/15 text-[#EA580C] border-[#EA580C]/35',
      label: 'MODERATE (Orange)',
    };
  }
  return {
    color: '#CA8A04',
    fillColor: '#EAB308',
    badgeClass: 'bg-[#EAB308]/15 text-[#A16207] border-[#EAB308]/40',
    label: 'LOW (Yellow)',
  };
}

export function ringLngLatToLatLng(ring = []) {
  if (!Array.isArray(ring)) return [];
  return ring
    .filter((pt) => Array.isArray(pt) && pt.length >= 2 && Number.isFinite(Number(pt[0])) && Number.isFinite(Number(pt[1])))
    .map((pt) => [Number(pt[1]), Number(pt[0])]);
}

export function interpolateDemoVehiclePosition(routeCoords = [], status = 'ASSIGNED') {
  if (!Array.isArray(routeCoords) || routeCoords.length === 0) return null;
  const s = String(status || '').toUpperCase();
  if (s === 'ARRIVED' || s === 'RESOLVED') {
    return routeCoords[routeCoords.length - 1];
  }
  if (s === 'EN_ROUTE' && routeCoords.length >= 2) {
    return routeCoords[Math.floor(routeCoords.length / 2)];
  }
  return routeCoords[0];
}

export function shouldRenderSimulationOverlay(simState, linkedIncident = null) {
  if (!simState || !simState.simulation_id) return false;
  if (simState.status === 'IDLE' || simState.status === 'RESOLVED' || simState.resolved === true) {
    return false;
  }
  if (linkedIncident && String(linkedIncident.status || '').toUpperCase() === 'RESOLVED') {
    return false;
  }
  return true;
}

export function partitionIncidentsByResolution(incidents = []) {
  const active = [];
  const resolved = [];
  for (const inc of incidents || []) {
    if (!inc) continue;
    if (String(inc.status || '').toUpperCase() === 'RESOLVED') {
      resolved.push(inc);
    } else {
      active.push(inc);
    }
  }
  return { active, resolved };
}

export function isStaleResolvedSimEvent(msgData, resolvedIncIds, resolvedSimIds) {
  if (!msgData || typeof msgData !== 'object') return false;
  const status = String(msgData.status || msgData.vehicle?.tracking_status || '').toUpperCase();
  if (status === 'RESOLVED' || msgData.resolved === true) return false;
  const simId = msgData.simulation_id || msgData.vehicle?.simulation_id;
  const incId = msgData.created_incident_id || msgData.incident_id || msgData.vehicle?.incident_id;
  if (simId && resolvedSimIds?.has?.(simId)) return true;
  if (incId !== undefined && incId !== null && resolvedIncIds?.has?.(Number(incId))) return true;
  return false;
}
