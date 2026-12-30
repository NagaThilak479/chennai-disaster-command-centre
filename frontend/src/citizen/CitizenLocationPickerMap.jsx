import React, { memo, useCallback, useEffect, useMemo, useRef } from 'react';
import { MapContainer, Marker, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import TileLayerWithFallback from '../components/map/TileLayerWithFallback';
import { MapResizeObserver } from '../components/map/MapViewportUtils';

const CHENNAI_DEFAULT_CENTER = [13.04, 80.24];

const pinIcon = L.divIcon({
  className: 'citizen-pin-icon',
  html: `<div style="width:28px;height:28px;border-radius:9999px;background:#dc2626;border:3px solid #ffffff;box-shadow:0 3px 10px rgba(0,0,0,0.35);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:13px;">!</div>`,
  iconSize: [28, 28],
  iconAnchor: [14, 14],
});

function RecenterOnCommand({ position, recenterSeq }) {
  const map = useMap();
  const lastSeqRef = useRef(0);

  useEffect(() => {
    if (!recenterSeq || recenterSeq === lastSeqRef.current) return;
    if (!position || !Number.isFinite(position[0]) || !Number.isFinite(position[1])) return;
    lastSeqRef.current = recenterSeq;
    map.setView(position, Math.max(map.getZoom(), 16), { animate: false });
  }, [position, recenterSeq, map]);

  return null;
}

function ClickHandler({ onPick }) {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    },
  });
  return null;
}

function CitizenLocationPickerMap({ latitude, longitude, recenterSeq = 0, onSelectLocation }) {
  const hasSelection =
    latitude !== null &&
    latitude !== undefined &&
    longitude !== null &&
    longitude !== undefined &&
    Number.isFinite(Number(latitude)) &&
    Number.isFinite(Number(longitude));

  const pos = useMemo(
    () => (hasSelection ? [Number(latitude), Number(longitude)] : null),
    [hasSelection, latitude, longitude]
  );

  const handleUserPick = useCallback(
    (lat, lng) => {
      onSelectLocation?.(lat, lng);
    },
    [onSelectLocation]
  );

  const dragHandlers = useMemo(
    () => ({
      dragend(e) {
        const ll = e.target.getLatLng();
        handleUserPick(Number(ll.lat.toFixed(6)), Number(ll.lng.toFixed(6)));
      },
    }),
    [handleUserPick]
  );

  return (
    <div className="citizen-map-container h-64 sm:h-72 w-full rounded-xl overflow-hidden border border-slate-300 relative">
      <MapContainer
        center={CHENNAI_DEFAULT_CENTER}
        zoom={12}
        zoomAnimation={false}
        fadeAnimation={false}
        className="h-full w-full z-0"
      >
        <MapResizeObserver />
        <TileLayerWithFallback mode="street" />
        <RecenterOnCommand position={pos} recenterSeq={recenterSeq} />
        <ClickHandler onPick={handleUserPick} />
        {pos && (
          <Marker
            position={pos}
            icon={pinIcon}
            draggable={true}
            eventHandlers={dragHandlers}
          />
        )}
      </MapContainer>
      <div className="absolute bottom-2 left-2 z-[400] bg-white/95 border border-slate-200 rounded-lg px-2.5 py-1 text-[11px] font-medium text-slate-700 shadow-sm pointer-events-none">
        {pos
          ? 'Tap anywhere on map or drag pin to refine exact spot'
          : 'Tap anywhere on the map to place the emergency marker'}
      </div>
    </div>
  );
}

export default memo(CitizenLocationPickerMap);
