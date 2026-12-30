import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MapContainer, Marker, Polyline, Popup, useMap } from 'react-leaflet';
import L from 'leaflet';
import TileLayerWithFallback from '../components/map/TileLayerWithFallback';
import { MapResizeObserver } from '../components/map/MapViewportUtils';
import EmergencyTruckMarker from '../components/map/EmergencyTruckMarker';
import { deriveTrackingDisplay, shouldRefitTrackingBounds } from '../utils/tracking';

const emergencyIcon = L.divIcon({
  className: 'citizen-dest-pin',
  html: `<div style="width:28px;height:28px;border-radius:9999px;background:#DC2626;border:3px solid #FFFFFF;box-shadow:0 2px 8px rgba(220,38,38,0.4);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:12px;">!</div>`,
  iconSize: [28, 28],
  iconAnchor: [14, 14],
});

function FitTrackingBounds({ dest, respPos, boundsPoints, recenterSeq }) {
  const map = useMap();
  const lastDestKeyRef = useRef(null);
  const hadResponderRef = useRef(false);
  const lastRecenterSeqRef = useRef(recenterSeq);

  useEffect(() => {
    if (!boundsPoints || boundsPoints.length === 0 || !dest) return;

    const destKey = `${dest[0]},${dest[1]}`;
    const isInitialOrDestChanged = lastDestKeyRef.current !== destKey;
    const hasResp = Boolean(respPos);
    const responderJustAppeared = !hadResponderRef.current && hasResp;
    const manualRecenter = lastRecenterSeqRef.current !== recenterSeq;

    let containsResponder = true;
    if (hasResp && !isInitialOrDestChanged && !responderJustAppeared) {
      try {
        const currentBounds = map.getBounds();
        containsResponder = currentBounds.pad(-0.08).contains(respPos);
      } catch {
        containsResponder = true;
      }
    }

    const shouldFit =
      manualRecenter ||
      shouldRefitTrackingBounds({
        isInitialOrDestChanged,
        responderJustAppeared,
        containsResponder,
      });

    if (shouldFit) {
      if (boundsPoints.length === 1) {
        map.setView(boundsPoints[0], 16, { animate: false });
      } else {
        map.fitBounds(boundsPoints, { padding: [44, 44], maxZoom: 17, animate: false });
      }
    }

    lastDestKeyRef.current = destKey;
    hadResponderRef.current = hasResp;
    lastRecenterSeqRef.current = recenterSeq;
  }, [dest, respPos, boundsPoints, recenterSeq, map]);

  return null;
}

function CitizenLiveTrackingMap({
  destinationLat,
  destinationLng,
  locationLabel,
  response,
  isGpsStale: isGpsStaleProp,
}) {
  const [recenterSeq, setRecenterSeq] = useState(0);

  const hasDest =
    destinationLat !== null &&
    destinationLat !== undefined &&
    destinationLng !== null &&
    destinationLng !== undefined &&
    Number.isFinite(Number(destinationLat)) &&
    Number.isFinite(Number(destinationLng));

  const dest = useMemo(
    () => (hasDest ? [Number(destinationLat), Number(destinationLng)] : null),
    [hasDest, destinationLat, destinationLng]
  );

  const displayInfo = useMemo(() => deriveTrackingDisplay(response), [response]);
  const isStale = isGpsStaleProp !== undefined ? isGpsStaleProp : displayInfo.isStale;

  const hasResponder = displayInfo.gpsAvailable;

  const respPos = useMemo(
    () =>
      hasResponder
        ? [Number(response.current_latitude), Number(response.current_longitude)]
        : null,
    [hasResponder, response]
  );

  const routePts = useMemo(() => {
    if (displayInfo.hasValidRoadRoute && Array.isArray(response?.route_coordinates)) {
      return response.route_coordinates;
    }
    return [];
  }, [displayInfo.hasValidRoadRoute, response]);

  const boundsPoints = useMemo(() => {
    const pts = [];
    if (dest) pts.push(dest);
    if (respPos) pts.push(respPos);
    routePts.forEach((p) => pts.push(p));
    return pts;
  }, [dest, respPos, routePts]);

  const handleRecenter = useCallback(() => {
    setRecenterSeq((n) => n + 1);
  }, []);

  if (!dest) {
    return (
      <div className="h-72 sm:h-80 w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] flex items-center justify-center p-6 text-center text-sm text-[#64748B]">
        Emergency location coordinates are unavailable for this complaint.
      </div>
    );
  }

  const lastUpdateStr = displayInfo.lastLocationUpdate
    ? new Date(displayInfo.lastLocationUpdate).toLocaleTimeString()
    : 'No timestamp';

  const truckPopup = respPos ? (
    <div className="text-xs space-y-1 text-[#1E293B]">
      <div className="font-bold text-[#EA580C]">
        {response.assigned_unit_label || 'Disaster Response Truck'}
      </div>
      <div>Status: {response.response_status}</div>
      <div>
        Source:{' '}
        {response.is_simulated
          ? 'DEMO / SIMULATED'
          : isStale
            ? 'Last Known GPS (Stale)'
            : 'Live Device GPS'}
      </div>
      <div>Last update: {lastUpdateStr}</div>
    </div>
  ) : null;

  return (
    <div className="h-72 sm:h-80 w-full rounded-xl overflow-hidden border border-[#E2E8F0] relative">
      <MapContainer
        center={dest}
        zoom={15}
        preferCanvas={true}
        zoomAnimation={false}
        fadeAnimation={false}
        className="h-full w-full z-0"
      >
        <MapResizeObserver />
        <TileLayerWithFallback mode="street" />
        <FitTrackingBounds
          dest={dest}
          respPos={respPos}
          boundsPoints={boundsPoints}
          recenterSeq={recenterSeq}
        />

        <Marker position={dest} icon={emergencyIcon}>
          <Popup>
            <div className="text-xs space-y-1 text-[#1E293B]">
              <div className="font-bold text-[#DC2626]">Emergency Location</div>
              <div>{locationLabel}</div>
            </div>
          </Popup>
        </Marker>

        {respPos && (
          <EmergencyTruckMarker
            key={`truck-${dest[0]}-${dest[1]}`}
            position={respPos}
            routeCoordinates={routePts}
            destinationPos={dest}
            isSimulated={Boolean(response?.is_simulated)}
            isStale={isStale}
            lastTimestamp={displayInfo.lastLocationUpdate}
            popupContent={truckPopup}
          />
        )}

        {routePts.length >= 2 && (
          <Polyline
            positions={routePts}
            pathOptions={{
              color: response?.is_simulated ? '#D97706' : '#0F766E',
              weight: 4,
              dashArray: response?.is_simulated ? '8 6' : undefined,
              opacity: 0.9,
            }}
          />
        )}
      </MapContainer>

      <button
        type="button"
        onClick={handleRecenter}
        className="absolute top-2.5 right-2.5 z-[400] bg-white/95 hover:bg-white border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1E293B] shadow-sm cursor-pointer"
      >
        Re-center
      </button>

      <div className="absolute bottom-2.5 left-2.5 z-[400] bg-white/95 border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-[11px] font-medium text-[#1E293B] flex flex-wrap items-center gap-3 pointer-events-none">
        <span className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-[#DC2626] inline-block" /> Emergency Site
        </span>
        {respPos && (
          <span className="flex items-center gap-1.5">
            <span
              className={`w-2.5 h-2.5 rounded-sm inline-block ${
                response?.is_simulated
                  ? 'bg-[#D97706]'
                  : isStale
                    ? 'bg-[#64748B]'
                    : 'bg-[#EA580C]'
              }`}
            />
            {response?.is_simulated
              ? 'Response Truck (DEMO)'
              : isStale
                ? 'Response Truck (Stale GPS)'
                : 'Response Truck (Live GPS)'}
          </span>
        )}
        {routePts.length >= 2 && (
          <span className="flex items-center gap-1.5">
            <span
              className={`w-3 h-0.5 inline-block ${
                response?.is_simulated ? 'bg-[#D97706]' : 'bg-[#0F766E]'
              }`}
            />
            {displayInfo.isOsrmRoute ? 'Road Route (OSRM)' : 'Road Route'}
          </span>
        )}
      </div>
    </div>
  );
}

export default memo(CitizenLiveTrackingMap);
