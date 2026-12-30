import React, { memo, useEffect, useMemo, useRef } from 'react';
import { CircleMarker, MapContainer, Polyline, Tooltip, useMap } from 'react-leaflet';
import TileLayerWithFallback from '../map/TileLayerWithFallback';
import { MapResizeObserver } from '../map/MapViewportUtils';

export const CATEGORY_COLORS = {
  TNFRS: '#DC2626',
  EMRI_108: '#2563EB',
  GCP: '#1E293B',
  GCC_SWD: '#0891B2',
  GCC_TREE: '#15803D',
  TANGEDCO: '#CA8A04',
  SDRF: '#7C3AED',
  NDRF: '#C026D3',
};

function FitBounds({ points, fitKey }) {
  const map = useMap();
  const lastKeyRef = useRef(null);

  useEffect(() => {
    if (!points || points.length <= 1 || lastKeyRef.current === fitKey) return;
    lastKeyRef.current = fitKey;
    map.fitBounds(points, { padding: [24, 24], maxZoom: 15, animate: false });
  }, [map, points, fitKey]);

  return null;
}

/** Incident pin + every unit's road route (Pathway agent) + support routes (hospital / shelter). */
function AgentRouteMap({ incident, unitRoutes = [], supportRoutes = [], height = 360 }) {
  const center = useMemo(
    () => [
      Number.isFinite(Number(incident?.latitude)) ? Number(incident.latitude) : 13.0827,
      Number.isFinite(Number(incident?.longitude)) ? Number(incident.longitude) : 80.2707,
    ],
    [incident?.latitude, incident?.longitude]
  );

  const allPoints = useMemo(() => {
    const pts = [center];
    unitRoutes.forEach((r) => (r.coordinates || []).forEach((c) => pts.push(c)));
    return pts;
  }, [center, unitRoutes]);

  const fitKey = useMemo(
    () =>
      `${incident?.id || 'none'}-${center[0]}-${center[1]}-${unitRoutes
        .map((r) => `${r.team_id}:${(r.coordinates || []).length}`)
        .join(',')}`,
    [incident?.id, center, unitRoutes]
  );

  return (
    <div className="rounded-lg overflow-hidden border border-[#E2E8F0]" style={{ height }}>
      <MapContainer
        center={center}
        zoom={14}
        style={{ height: '100%', width: '100%' }}
        preferCanvas={true}
        zoomAnimation={false}
        fadeAnimation={false}
      >
        <MapResizeObserver />
        <TileLayerWithFallback />
        <FitBounds points={allPoints} fitKey={fitKey} />
        {supportRoutes.map((r, i) => (
          <Polyline
            key={`s-${r.purpose || i}-${r.to || i}`}
            positions={r.coordinates || []}
            pathOptions={{ color: '#64748B', weight: 3, dashArray: '6 6', opacity: 0.8 }}
          >
            <Tooltip sticky>{`${r.purpose}: ${r.to} · ${r.distance_km} km`}</Tooltip>
          </Polyline>
        ))}
        {unitRoutes.map((r) => {
          const color = CATEGORY_COLORS[r.unit_category] || '#0F766E';
          const coords = r.coordinates || [];
          return (
            <React.Fragment key={`u-${r.team_id}`}>
              <Polyline positions={coords} pathOptions={{ color, weight: 4, opacity: 0.85 }}>
                <Tooltip sticky>{`${r.unit} · ${r.distance_km} km${r.road_names?.length ? ` via ${r.road_names.slice(0, 2).join(', ')}` : ''}`}</Tooltip>
              </Polyline>
              {coords.length > 0 && (
                <CircleMarker center={coords[0]} radius={6} pathOptions={{ color: '#fff', weight: 2, fillColor: color, fillOpacity: 1 }}>
                  <Tooltip>{r.unit}</Tooltip>
                </CircleMarker>
              )}
            </React.Fragment>
          );
        })}
        <CircleMarker center={center} radius={10} pathOptions={{ color: '#DC2626', weight: 3, fillColor: '#FEE2E2', fillOpacity: 0.9 }}>
          <Tooltip permanent direction="top">Incident</Tooltip>
        </CircleMarker>
      </MapContainer>
    </div>
  );
}

export default memo(AgentRouteMap);
