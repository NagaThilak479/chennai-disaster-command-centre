import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CircleMarker, Polygon, Polyline, Popup, useMapEvents } from 'react-leaflet';

const CMA_STYLE = { color: '#64748B', weight: 2, dashArray: '8 6', fillOpacity: 0.03 };
const ZONE_STYLE = { color: '#0F766E', weight: 1.5, fillColor: '#0F766E', fillOpacity: 0.04 };
const WARD_STYLE = { color: '#0284C7', weight: 1, fillOpacity: 0.03 };
const ROAD_STYLE = { color: '#475569', weight: 2, opacity: 0.7 };
const WATERBODY_STYLE = { color: '#0284C7', fillColor: '#38BDF8', fillOpacity: 0.65, weight: 1.5 };
const DRAINAGE_STYLE = { color: '#0369A1', fillColor: '#0EA5E9', fillOpacity: 0.55, weight: 1.5 };
const FLOOD_STYLE = { color: '#DC2626', fillColor: '#EF4444', fillOpacity: 0.55, weight: 2 };
const OSM_FLOOD_STYLE = { color: '#D97706', fillColor: '#F59E0B', fillOpacity: 0.65, weight: 2, dashArray: '3 3' };
const SHELTER_STYLE = { color: '#15803D', fillColor: '#22C55E', fillOpacity: 0.7, weight: 1.5 };
const PARK_STYLE = { color: '#16A34A', fillColor: '#86EFAC', fillOpacity: 0.65, weight: 1.5 };
const LOCALITY_STYLE = { color: '#64748B', fillColor: '#CBD5E1', fillOpacity: 0.8, weight: 1.5 };
const HOSPITAL_STYLE = { color: '#B91C1C', fillColor: '#FFFFFF', fillOpacity: 0.95, weight: 2 };
const FIRE_STYLE = { color: '#C2410C', fillColor: '#F97316', fillOpacity: 0.9, weight: 2 };
const POLICE_STYLE = { color: '#1D4ED8', fillColor: '#3B82F6', fillOpacity: 0.85, weight: 2 };
const SCHOOL_STYLE = { color: '#0F766E', fillColor: '#14B8A6', fillOpacity: 0.85, weight: 2 };

function isValidLatLng(lat, lng) {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

function toLatLngRing(ring) {
  if (!Array.isArray(ring)) return [];
  const out = [];
  for (let i = 0; i < ring.length; i += 1) {
    const pt = ring[i];
    if (!Array.isArray(pt) || pt.length < 2) continue;
    const lng = Number(pt[0]);
    const lat = Number(pt[1]);
    if (isValidLatLng(lat, lng)) {
      out.push([lat, lng]);
    }
  }
  return out;
}

function toLatLngPolygons(geom) {
  if (!geom) return [];
  if (geom.type === 'GeometryCollection' && Array.isArray(geom.geometries)) {
    return geom.geometries.flatMap((g) => toLatLngPolygons(g));
  }
  if (!geom.coordinates) return [];
  if (geom.type === 'Polygon') {
    const outer = toLatLngRing(geom.coordinates[0]);
    return outer.length >= 3 ? [outer] : [];
  }
  if (geom.type === 'MultiPolygon') {
    return geom.coordinates
      .map((poly) => toLatLngRing(poly?.[0]))
      .filter((ring) => ring.length >= 3);
  }
  return [];
}

function toLatLngLines(geom) {
  if (!geom) return [];
  if (geom.type === 'GeometryCollection' && Array.isArray(geom.geometries)) {
    return geom.geometries.flatMap((g) => toLatLngLines(g));
  }
  if (!geom.coordinates) return [];
  if (geom.type === 'LineString') {
    const line = toLatLngRing(geom.coordinates);
    return line.length >= 2 ? [line] : [];
  }
  if (geom.type === 'MultiLineString') {
    return geom.coordinates
      .map((seg) => toLatLngRing(seg))
      .filter((line) => line.length >= 2);
  }
  return [];
}

/**
 * Decimate dense vertex arrays at low overview zoom levels while preserving start/end points,
 * returning full vertex detail once zoomed in (zoom >= 13).
 */
function decimateForZoom(coords, zoom, minPoints = 12) {
  if (!Array.isArray(coords) || coords.length <= minPoints || zoom >= 13) {
    return coords;
  }
  const stride = zoom <= 10 ? 4 : zoom <= 11 ? 3 : 2;
  const out = [coords[0]];
  for (let i = stride; i < coords.length - 1; i += stride) {
    out.push(coords[i]);
  }
  out.push(coords[coords.length - 1]);
  return out;
}

/**
 * Lightweight deterministic spatial grid clustering to avoid rendering hundreds of overlapping
 * point markers individually at low zoom levels, expanding naturally as the user zooms in.
 */
function clusterPointItems(items, zoom) {
  if (!Array.isArray(items) || items.length === 0) return [];
  if (zoom >= 14 || items.length <= 75) {
    return items.map((item) => ({ type: 'point', item }));
  }
  const cellDeg = zoom <= 10 ? 0.045 : zoom === 11 ? 0.03 : zoom === 12 ? 0.018 : 0.008;
  const buckets = new Map();
  items.forEach((item) => {
    const lat = Number(item?.latitude);
    const lng = Number(item?.longitude);
    if (!isValidLatLng(lat, lng)) return;
    const gx = Math.floor(lat / cellDeg);
    const gy = Math.floor(lng / cellDeg);
    const key = `${gx}:${gy}`;
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(item);
  });
  const out = [];
  buckets.forEach((group, key) => {
    if (group.length === 1) {
      out.push({ type: 'point', item: group[0] });
    } else {
      const avgLat = group.reduce((sum, x) => sum + Number(x.latitude), 0) / group.length;
      const avgLng = group.reduce((sum, x) => sum + Number(x.longitude), 0) / group.length;
      out.push({ type: 'cluster', key, lat: avgLat, lng: avgLng, items: group });
    }
  });
  return out;
}

function FeatureMeta({ item }) {
  if (!item) return null;
  return (
    <div className="text-xs space-y-1 min-w-[200px] text-[#1E293B]">
      <div className="font-bold">{item.name || item.geo_id || 'Chennai GIS Feature'}</div>
      {item.category && <div className="text-[#64748B]">Category: {item.category}</div>}
      {item.zone && (
        <div className="text-[#64748B]">
          {item.zone}
          {item.ward ? ` • ${item.ward}` : ''}
        </div>
      )}
      {item.address && <div className="text-[#64748B]">{item.address}</div>}
      <div className="pt-1 border-t border-[#E2E8F0] text-[10px] text-[#64748B] space-y-0.5">
        <div>
          Boundary: <strong>{item.boundary_scope || 'GCC'}</strong>
        </div>
        <div>
          Status: <strong>{item.verification_status || 'COMMUNITY_MAPPED_UNVERIFIED'}</strong>
        </div>
        <div>
          Source: {item.source || 'OpenStreetMap'} ({item.license || 'ODbL 1.0'})
        </div>
      </div>
    </div>
  );
}

const ClusteredPointLayer = memo(function ClusteredPointLayer({
  layerKey,
  items,
  zoom,
  radius = 5,
  pathOptions,
  clusterLabel,
  extraAction,
}) {
  const clustered = useMemo(() => clusterPointItems(items, zoom), [items, zoom]);
  return clustered.map((entry) => {
    if (entry.type === 'cluster') {
      return (
        <CircleMarker
          key={`cl-${layerKey}-${entry.key}`}
          center={[entry.lat, entry.lng]}
          radius={Math.min(14, 7 + Math.floor(Math.log2(entry.items.length) * 2))}
          pathOptions={{
            ...pathOptions,
            fillOpacity: 0.75,
            weight: 2,
          }}
        >
          <Popup>
            <div className="text-xs space-y-1 min-w-[185px] text-[#1E293B]">
              <div className="font-bold">
                {entry.items.length} {clusterLabel} nearby
              </div>
              <ul className="text-[11px] text-[#64748B] space-y-0.5">
                {entry.items.slice(0, 5).map((it) => (
                  <li key={it.geo_id} className="truncate">
                    • {it.name}
                  </li>
                ))}
                {entry.items.length > 5 && <li>...and {entry.items.length - 5} more (zoom in to inspect)</li>}
              </ul>
            </div>
          </Popup>
        </CircleMarker>
      );
    }
    const item = entry.item;
    return (
      <CircleMarker
        key={`${layerKey}-${item.geo_id}`}
        center={[item.latitude, item.longitude]}
        radius={radius}
        pathOptions={pathOptions}
      >
        <Popup>
          <div className="space-y-2">
            <FeatureMeta item={item} />
            {(item.subcategory || item.district || item.taluk || item.alt_names || item.source_record_id || item.last_verified_date || item.venue_type || item.transit_mode || item.hazard_classification || item.operator_name) && (
              <div className="text-[11px] text-[#475569] space-y-0.5 pt-1 border-t border-[#E2E8F0]">
                {item.subcategory && (
                  <div>
                    Type: <span className="font-medium text-[#1E293B]">{item.subcategory}</span>
                  </div>
                )}
                {item.venue_type && (
                  <div>
                    Venue: <span className="font-medium text-[#1E293B]">{item.venue_type}</span>
                    {item.operating_status ? ` (${item.operating_status})` : ''}
                  </div>
                )}
                {item.capacity !== null && item.capacity !== undefined && (
                  <div>
                    Listed Capacity: <span className="font-medium text-[#1E293B]">{item.capacity}</span>{' '}
                    <span className="text-[10px] text-[#64748B]">(static design cap — NOT live occupancy)</span>
                  </div>
                )}
                {item.transit_mode && (
                  <div>
                    Mode: <span className="font-medium text-[#1E293B]">{item.transit_mode}</span>
                    {item.operator_name ? ` • ${item.operator_name}` : ''}
                  </div>
                )}
                {item.operator_name && !item.transit_mode && (
                  <div>Operator: <span className="font-medium text-[#1E293B]">{item.operator_name}</span></div>
                )}
                {item.hazard_classification && (
                  <div>Classification: <span className="font-semibold text-[#B45309]">{item.hazard_classification}</span></div>
                )}
                {item.voltage_or_capacity_info && (
                  <div>Spec: {item.voltage_or_capacity_info}</div>
                )}
                {item.access_info && (
                  <div className="truncate max-w-[230px]" title={item.access_info}>
                    Access: {item.access_info}
                  </div>
                )}
                {(item.district || item.taluk || item.locality) && (
                  <div>
                    Region: {[item.locality, item.taluk ? `${item.taluk} Taluk` : null, item.district].filter(Boolean).join(', ')}
                  </div>
                )}
                {item.admin_boundary_id && (
                  <div>Admin ID: {item.admin_boundary_id}</div>
                )}
                {item.alt_names && (
                  <div className="truncate max-w-[230px]" title={String(item.alt_names)}>
                    Also known as: {(() => {
                      try {
                        const parsed = typeof item.alt_names === 'string' && item.alt_names.startsWith('[') ? JSON.parse(item.alt_names) : [item.alt_names];
                        return Array.isArray(parsed) ? parsed.join(', ') : String(item.alt_names);
                      } catch {
                        return String(item.alt_names);
                      }
                    })()}
                  </div>
                )}
                {(item.source_record_id || item.last_verified_date) && (
                  <div className="text-[10px] text-[#64748B]">
                    {item.source_record_id ? `ID: ${item.source_record_id}` : ''}
                    {item.source_record_id && item.last_verified_date ? ' • ' : ''}
                    {item.last_verified_date ? `Verified: ${item.last_verified_date}` : ''}
                  </div>
                )}
              </div>
            )}
            {extraAction ? extraAction(item) : null}
          </div>
        </Popup>
      </CircleMarker>
    );
  });
});

function ChennaiGisOverlay({
  gisData = {},
  cmaBoundary = null,
  enabledLayers = {},
  onInspectSchool,
  onViewportChange,
}) {
  const [zoom, setZoom] = useState(12);
  const zoomTimerRef = useRef(null);
  const moveTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (zoomTimerRef.current) clearTimeout(zoomTimerRef.current);
      if (moveTimerRef.current) clearTimeout(moveTimerRef.current);
    };
  }, []);

  const emitViewport = useCallback(
    (mapObj) => {
      if (!onViewportChange || !mapObj) return;
      try {
        const b = mapObj.getBounds();
        const z = mapObj.getZoom();
        const bboxStr = `${b.getSouth().toFixed(4)},${b.getWest().toFixed(4)},${b.getNorth().toFixed(4)},${b.getEast().toFixed(4)}`;
        onViewportChange({ bbox: bboxStr, zoom: z });
      } catch {
        // Ignore transient map bounds state errors
      }
    },
    [onViewportChange]
  );

  useMapEvents({
    zoomend: (e) => {
      try {
        const nextZoom = e.target.getZoom();
        if (zoomTimerRef.current) clearTimeout(zoomTimerRef.current);
        zoomTimerRef.current = setTimeout(() => {
          setZoom(nextZoom);
          emitViewport(e.target);
        }, 120);
      } catch {
        // Ignore transient map zoom state errors
      }
    },
    moveend: (e) => {
      if (!onViewportChange) return;
      if (moveTimerRef.current) clearTimeout(moveTimerRef.current);
      moveTimerRef.current = setTimeout(() => {
        emitViewport(e.target);
      }, 260);
    },
  });

  const detailTier = zoom >= 13 ? 'full' : zoom >= 12 ? 'med' : 'low';

  const cmaPolys = useMemo(() => {
    if (!enabledLayers.cma || !cmaBoundary?.features) return [];
    return cmaBoundary.features.flatMap((f) =>
      toLatLngPolygons(f.geometry).map((ring) => decimateForZoom(ring, zoom, 20))
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabledLayers.cma, cmaBoundary, detailTier]);

  const zonePolys = useMemo(() => {
    if (!enabledLayers.zones) return [];
    const list = [];
    (gisData.zones || []).forEach((z) => {
      toLatLngPolygons(z.geometry).forEach((ring, idx) => {
        list.push({
          key: `czone-${z.geo_id}-${idx}`,
          positions: decimateForZoom(ring, zoom, 16),
          item: z,
        });
      });
    });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabledLayers.zones, gisData.zones, detailTier]);

  const wardPolys = useMemo(() => {
    if (!enabledLayers.wards) return [];
    const list = [];
    (gisData.wards || []).forEach((w) => {
      toLatLngPolygons(w.geometry).forEach((ring, idx) => {
        list.push({
          key: `cward-${w.geo_id}-${idx}`,
          positions: decimateForZoom(ring, zoom, 14),
          item: w,
        });
      });
    });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabledLayers.wards, gisData.wards, detailTier]);

  const roadLines = useMemo(() => {
    if (!enabledLayers.roads) return [];
    const list = [];
    (gisData.roads || []).forEach((r) => {
      toLatLngLines(r.geometry).forEach((line, idx) => {
        list.push({
          key: `croad-${r.geo_id}-${idx}`,
          positions: decimateForZoom(line, zoom, 10),
          item: r,
        });
      });
    });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabledLayers.roads, gisData.roads, detailTier]);

  return (
    <>
      {/* Separate Chennai Metropolitan Area (CMA) Outer Reference Boundary */}
      {enabledLayers.cma &&
        cmaPolys.map((ring, idx) => (
          <Polygon
            key={`cma-ring-${idx}`}
            positions={ring}
            pathOptions={CMA_STYLE}
          >
            <Popup>
              <div className="text-xs text-[#1E293B] space-y-1">
                <div className="font-bold">Chennai Metropolitan Area (CMA)</div>
                <div className="text-[#64748B]">
                  Extended metropolitan boundary kept separate from GCC school operational zone (DataMeet Municipal Spatial Data).
                </div>
              </div>
            </Popup>
          </Polygon>
        ))}

      {/* GCC Zones */}
      {zonePolys.map((entry) => (
        <Polygon key={entry.key} positions={entry.positions} pathOptions={ZONE_STYLE}>
          <Popup>
            <FeatureMeta item={entry.item} />
          </Popup>
        </Polygon>
      ))}

      {/* GCC Wards */}
      {wardPolys.map((entry) => (
        <Polygon key={entry.key} positions={entry.positions} pathOptions={WARD_STYLE}>
          <Popup>
            <FeatureMeta item={entry.item} />
          </Popup>
        </Polygon>
      ))}

      {/* Chennai Arterial/Collector Roads */}
      {roadLines.map((entry) => (
        <Polyline key={entry.key} positions={entry.positions} pathOptions={ROAD_STYLE}>
          <Popup>
            <FeatureMeta item={entry.item} />
          </Popup>
        </Polyline>
      ))}

      {/* Waterbodies */}
      {enabledLayers.waterbodies && (
        <ClusteredPointLayer
          layerKey="cwb"
          items={gisData.waterbodies || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Water Bodies"
          pathOptions={WATERBODY_STYLE}
        />
      )}

      {/* Drainage */}
      {enabledLayers.drainage && (
        <ClusteredPointLayer
          layerKey="cdr"
          items={gisData.drainage || []}
          zoom={zoom}
          radius={4}
          clusterLabel="Drainage Channels"
          pathOptions={DRAINAGE_STYLE}
        />
      )}

      {/* Government & Public Infrastructure Buildings */}
      {enabledLayers.government_buildings && (
        <ClusteredPointLayer
          layerKey="cgov"
          items={gisData.government_buildings || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Government Buildings"
          pathOptions={{ color: '#4338CA', fillColor: '#6366F1', fillOpacity: 0.85, weight: 1.5 }}
        />
      )}

      {/* Crowded & Public Gathering Venues */}
      {enabledLayers.public_gathering_venues && (
        <ClusteredPointLayer
          layerKey="cvenue"
          items={gisData.public_gathering_venues || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Public Gathering Venues"
          pathOptions={{ color: '#BE185D', fillColor: '#F472B6', fillOpacity: 0.85, weight: 1.5 }}
        />
      )}

      {/* Transport Hubs & Interchanges */}
      {enabledLayers.transport_hubs && (
        <ClusteredPointLayer
          layerKey="ctrans"
          items={gisData.transport_hubs || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Transport Hubs"
          pathOptions={{ color: '#0369A1', fillColor: '#38BDF8', fillOpacity: 0.88, weight: 1.5 }}
        />
      )}

      {/* Industrial Estates & Utility Infrastructure */}
      {enabledLayers.industrial_utilities && (
        <ClusteredPointLayer
          layerKey="cind"
          items={gisData.industrial_utilities || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Industrial & Utility Sites"
          pathOptions={{ color: '#B45309', fillColor: '#F59E0B', fillOpacity: 0.85, weight: 1.5 }}
        />
      )}

      {/* Official Flood Zones (only if genuinely imported) */}
      {enabledLayers.flood_zones &&
        (gisData.flood_zones || []).map((fz) => {
          const lat = Number(fz?.latitude);
          const lng = Number(fz?.longitude);
          if (!isValidLatLng(lat, lng)) return null;
          return (
            <CircleMarker
              key={`cfz-${fz.geo_id}`}
              center={[lat, lng]}
              radius={7}
              pathOptions={FLOOD_STYLE}
            >
              <Popup>
                <FeatureMeta item={fz} />
              </Popup>
            </CircleMarker>
          );
        })}

      {/* Historical / Community OSM Flood Tags (strictly separate from official flood zones) */}
      {enabledLayers.osm_flood_tags &&
        (gisData.osm_flood_tags || []).map((ft, idx) => {
          const p = ft?.properties || {};
          const lat = Number(p.latitude);
          const lng = Number(p.longitude);
          if (!isValidLatLng(lat, lng)) return null;
          return (
            <CircleMarker
              key={`coft-${p.geo_id || idx}`}
              center={[lat, lng]}
              radius={6}
              pathOptions={OSM_FLOOD_STYLE}
            >
              <Popup>
                <FeatureMeta
                  item={{
                    ...p,
                    verification_status: p.verification_status || 'COMMUNITY_OSM_FLOOD_TAG_UNVERIFIED',
                  }}
                />
              </Popup>
            </CircleMarker>
          );
        })}

      {/* Relief Centres / Shelters */}
      {enabledLayers.shelters && (
        <ClusteredPointLayer
          layerKey="csh"
          items={gisData.shelters || []}
          zoom={zoom}
          radius={5.5}
          clusterLabel="Candidate Relief Centres"
          pathOptions={SHELTER_STYLE}
          extraAction={() => (
            <div className="text-[10px] font-semibold text-[#B45309]">
              CANDIDATE — REQUIRES SAFETY VERIFICATION
            </div>
          )}
        />
      )}

      {/* Parks / Open Grounds */}
      {enabledLayers.parks && (
        <ClusteredPointLayer
          layerKey="cpk"
          items={gisData.parks || []}
          zoom={zoom}
          radius={4.5}
          clusterLabel="Candidate Parks / Open Grounds"
          pathOptions={PARK_STYLE}
          extraAction={() => (
            <div className="text-[10px] font-semibold text-[#B45309]">
              CANDIDATE — REQUIRES SAFETY VERIFICATION
            </div>
          )}
        />
      )}

      {/* Localities */}
      {enabledLayers.localities && (
        <ClusteredPointLayer
          layerKey="cloc"
          items={gisData.localities || []}
          zoom={zoom}
          radius={4}
          clusterLabel="Localities"
          pathOptions={LOCALITY_STYLE}
        />
      )}

      {/* Hospitals */}
      {enabledLayers.hospitals && (
        <ClusteredPointLayer
          layerKey="chp"
          items={gisData.hospitals || []}
          zoom={zoom}
          radius={5}
          clusterLabel="Hospitals & Clinics"
          pathOptions={HOSPITAL_STYLE}
        />
      )}

      {/* Fire Stations */}
      {enabledLayers.fire_stations && (
        <ClusteredPointLayer
          layerKey="cfs"
          items={gisData.fire_stations || []}
          zoom={zoom}
          radius={6}
          clusterLabel="Fire Stations"
          pathOptions={FIRE_STYLE}
        />
      )}

      {/* Police Stations */}
      {enabledLayers.police_stations && (
        <ClusteredPointLayer
          layerKey="cps"
          items={gisData.police_stations || []}
          zoom={zoom}
          radius={5.5}
          clusterLabel="Police Stations"
          pathOptions={POLICE_STYLE}
        />
      )}

      {/* Chennai Schools (Community-Mapped OSM) */}
      {enabledLayers.schools && (
        <ClusteredPointLayer
          layerKey="csc"
          items={gisData.schools || []}
          zoom={zoom}
          radius={6}
          clusterLabel="Schools"
          pathOptions={SCHOOL_STYLE}
          extraAction={(sc) =>
            onInspectSchool ? (
              <button
                type="button"
                onClick={() => onInspectSchool(sc.id)}
                className="w-full py-1 px-2 rounded bg-[#0F766E] text-white text-[11px] font-semibold cursor-pointer"
              >
                Inspect School Preparedness
              </button>
            ) : null
          }
        />
      )}
    </>
  );
}

export default memo(ChennaiGisOverlay);
