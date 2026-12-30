import React, { memo, useEffect, useMemo, useRef, useState } from 'react';
import { Marker, Popup } from 'react-leaflet';
import L from 'leaflet';
import {
  buildInterpolationPath,
  haversineMeters,
  interpolateAngleDeg,
  resolveVehicleHeading,
  sampleAlongPath,
} from '../../utils/vehicleTracking';

/**
 * Generates a compact pseudo-3D top-angled orange-and-white Disaster Management Command Truck
 * oriented North (0 deg) so rotating the inner `.cdcc-truck-rotator` node smoothly turns the
 * vehicle along its true travel heading without recreating Leaflet markers.
 */
function buildTruckIconHtml({ isSimulated, isStale }) {
  const accent = isStale ? '#64748B' : '#EA580C';
  const accentDark = isStale ? '#475569' : '#C2410C';
  const accentLight = isStale ? '#94A3B8' : '#FB923C';
  const badgeText = isSimulated ? 'SIM' : isStale ? 'OFF' : '';

  return `
    <div class="cdcc-truck-shell" style="position:relative;width:54px;height:54px;display:flex;align-items:center;justify-content:center;pointer-events:auto;">
      <div class="cdcc-truck-rotator" style="width:46px;height:46px;transform:rotate(0deg);transform-origin:50% 50%;will-change:transform;filter:drop-shadow(0 5px 5px rgba(15,23,42,0.42));">
        <svg viewBox="0 0 64 64" width="46" height="46" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <defs>
            <linearGradient id="truckBodyWhite" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="#E2E8F0"/>
              <stop offset="25%" stop-color="#FFFFFF"/>
              <stop offset="75%" stop-color="#F8FAFC"/>
              <stop offset="100%" stop-color="#CBD5E1"/>
            </linearGradient>
            <linearGradient id="truckCabOrange" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="${accentLight}"/>
              <stop offset="55%" stop-color="${accent}"/>
              <stop offset="100%" stop-color="${accentDark}"/>
            </linearGradient>
            <linearGradient id="windshieldGlass" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#334155"/>
              <stop offset="50%" stop-color="#0F172A"/>
              <stop offset="100%" stop-color="#1E293B"/>
            </linearGradient>
          </defs>

          <!-- Forward LED Headlight Cone (subtle, only visible when active) -->
          ${!isStale ? '<polygon points="22,6 42,6 47,0 17,0" fill="#FEF08A" opacity="0.35"/>' : ''}

          <!-- 3D Wheels protruding slightly on chassis flanks -->
          <rect x="13" y="13" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>
          <rect x="46.5" y="13" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>
          <rect x="13" y="34" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>
          <rect x="46.5" y="34" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>
          <rect x="13" y="46" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>
          <rect x="46.5" y="46" width="4.5" height="9.5" rx="1.6" fill="#0F172A" stroke="#334155" stroke-width="0.7"/>

          <!-- Side Mirrors -->
          <rect x="12.5" y="10" width="4" height="2.4" rx="0.8" fill="#1E293B"/>
          <rect x="47.5" y="10" width="4" height="2.4" rx="0.8" fill="#1E293B"/>

          <!-- Front Bumper & Grille -->
          <path d="M19 6.5 Q32 4.5 45 6.5 L45 10 L19 10 Z" fill="#1E293B"/>
          <rect x="20" y="6.8" width="4.5" height="2" rx="0.8" fill="#FEF08A"/>
          <rect x="39.5" y="6.8" width="4.5" height="2" rx="0.8" fill="#FEF08A"/>

          <!-- Truck Cab (Orange with beveled depth) -->
          <path d="M18 9 C18 7.5 20 6.5 32 6.5 C44 6.5 46 7.5 46 9 L46 23 L18 23 Z" fill="url(#truckCabOrange)" stroke="#9A3412" stroke-width="0.8"/>

          <!-- Sloped Windshield with specular highlight -->
          <path d="M20.5 11.5 Q32 9.5 43.5 11.5 L42.2 16.2 Q32 15 21.8 16.2 Z" fill="url(#windshieldGlass)" stroke="#475569" stroke-width="0.6"/>
          <path d="M22.5 12.2 L28.5 11.6 L26 15.1 L22.2 15.2 Z" fill="#94A3B8" opacity="0.32"/>

          <!-- Cab Roof + Emergency Lightbar -->
          <rect x="20.5" y="17" width="23" height="5.2" rx="1.5" fill="#FFFFFF" opacity="0.92"/>
          <rect x="21.5" y="18.2" width="8.5" height="2.6" rx="1" fill="${isStale ? '#94A3B8' : '#DC2626'}" class="${!isStale ? 'cdcc-beacon-left' : ''}"/>
          <rect x="30" y="18.2" width="4" height="2.6" rx="0.5" fill="#E2E8F0"/>
          <rect x="34" y="18.2" width="8.5" height="2.6" rx="1" fill="${isStale ? '#94A3B8' : '#2563EB'}" class="${!isStale ? 'cdcc-beacon-right' : ''}"/>

          <!-- Rear Command Cargo Body (White + Orange Emergency Side & Chevrons) -->
          <rect x="16.5" y="23.5" width="31" height="34.5" rx="2.4" fill="url(#truckBodyWhite)" stroke="#94A3B8" stroke-width="0.9"/>
          <!-- Beveled Orange Side Flanks -->
          <rect x="16.8" y="24" width="3.8" height="33.5" rx="1" fill="${accent}"/>
          <rect x="43.4" y="24" width="3.8" height="33.5" rx="1" fill="${accent}"/>

          <!-- Roof Equipment / HVAC Unit & Solar / Comms Hatch -->
          <rect x="24" y="26.5" width="16" height="6.5" rx="1.2" fill="#E2E8F0" stroke="#94A3B8" stroke-width="0.7"/>
          <line x1="26" y1="28.5" x2="38" y2="28.5" stroke="#64748B" stroke-width="0.7"/>
          <line x1="26" y1="30.8" x2="38" y2="30.8" stroke="#64748B" stroke-width="0.7"/>

          <!-- High-Visibility Orange Rescue Stripe & Emergency Cross on Cargo Roof -->
          <rect x="22" y="36" width="20" height="14" rx="1.6" fill="#FFF7ED" stroke="${accent}" stroke-width="0.9"/>
          <rect x="30.3" y="38.2" width="3.4" height="9.6" rx="0.6" fill="${accent}"/>
          <rect x="27.2" y="41.3" width="9.6" height="3.4" rx="0.6" fill="${accent}"/>

          <!-- Rear Tailgate Frame & Brake Lights -->
          <rect x="18" y="54.2" width="28" height="3.2" rx="1" fill="${accentDark}"/>
          <rect x="19" y="56.2" width="5" height="1.8" rx="0.6" fill="#EF4444"/>
          <rect x="40" y="56.2" width="5" height="1.8" rx="0.6" fill="#EF4444"/>
        </svg>
      </div>
      ${
        badgeText
          ? `<span style="position:absolute;bottom:-4px;right:-4px;padding:1px 4px;border-radius:4px;font-size:9px;font-weight:800;letter-spacing:0.03em;color:#fff;background:${
              isSimulated ? '#D97706' : '#475569'
            };border:1.5px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.3);pointer-events:none;">${badgeText}</span>`
          : ''
      }
    </div>
  `;
}

const ANIMATION_DURATION_MS = 950;

function EmergencyTruckMarker({
  position,
  routeCoordinates = [],
  destinationPos = null,
  isSimulated = false,
  isStale = false,
  lastTimestamp = null,
  popupContent = null,
}) {
  const [mountPos] = useState(position);
  const markerRef = useRef(null);
  const currentPosRef = useRef(null);
  const currentHeadingRef = useRef(0);
  const lastAcceptedTsRef = useRef(0);
  const animRafRef = useRef(null);

  const icon = useMemo(
    () =>
      L.divIcon({
        className: 'cdcc-emergency-truck-icon',
        html: buildTruckIconHtml({ isSimulated, isStale }),
        iconSize: [54, 54],
        iconAnchor: [27, 27],
        popupAnchor: [0, -24],
      }),
    [isSimulated, isStale]
  );

  // Apply rotation directly on the existing DOM element without forcing React re-renders
  const applyVisualHeading = (deg) => {
    const marker = markerRef.current;
    if (!marker) return;
    const el = marker.getElement?.();
    const rotator = el?.querySelector?.('.cdcc-truck-rotator');
    if (rotator) {
      rotator.style.transform = `rotate(${deg.toFixed(1)}deg)`;
    }
  };

  // Re-apply stored heading when icon DOM element mounts or mode changes
  useEffect(() => {
    applyVisualHeading(currentHeadingRef.current);
  }, [icon]);

  useEffect(() => {
    if (!position || !Number.isFinite(position[0]) || !Number.isFinite(position[1])) {
      return undefined;
    }

    // Reject stale / out-of-order GPS timestamps
    if (lastTimestamp) {
      const tsMs = Date.parse(lastTimestamp);
      if (Number.isFinite(tsMs)) {
        if (lastAcceptedTsRef.current && tsMs < lastAcceptedTsRef.current) {
          return undefined;
        }
        lastAcceptedTsRef.current = tsMs;
      }
    }

    const targetPos = [Number(position[0]), Number(position[1])];
    const prevPos = currentPosRef.current;

    // First valid GPS coordinate: place immediately without animating from anywhere fake
    if (!prevPos) {
      const initialHeading = resolveVehicleHeading({
        prevPos: null,
        nextPos: targetPos,
        prevHeading: 0,
        routeCoordinates,
        destinationPos,
      });
      currentPosRef.current = targetPos;
      currentHeadingRef.current = initialHeading;
      if (markerRef.current) {
        markerRef.current.setLatLng(targetPos);
        applyVisualHeading(initialHeading);
      }
      return undefined;
    }

    const movedMeters = haversineMeters(prevPos[0], prevPos[1], targetPos[0], targetPos[1]);
    if (movedMeters < 0.5) {
      return undefined;
    }

    const targetHeading = resolveVehicleHeading({
      prevPos,
      nextPos: targetPos,
      prevHeading: currentHeadingRef.current,
      routeCoordinates,
      destinationPos,
    });
    const startHeading = currentHeadingRef.current;
    const path = buildInterpolationPath(prevPos, targetPos, routeCoordinates);

    if (animRafRef.current) {
      cancelAnimationFrame(animRafRef.current);
      animRafRef.current = null;
    }

    // If jump is huge (> 3 km, e.g. initial teleport or demo reset), snap directly rather than gliding across city
    if (movedMeters > 3000) {
      currentPosRef.current = targetPos;
      currentHeadingRef.current = targetHeading;
      if (markerRef.current) {
        markerRef.current.setLatLng(targetPos);
        applyVisualHeading(targetHeading);
      }
      return undefined;
    }

    const startTime = performance.now();
    const tick = (now) => {
      const elapsed = now - startTime;
      const rawT = Math.min(1, elapsed / ANIMATION_DURATION_MS);
      // Smooth ease-out curve
      const easedT = 1 - Math.pow(1 - rawT, 2);

      const sampled = sampleAlongPath(path, easedT, targetHeading);
      const nextLatLng = sampled.position || targetPos;
      const nextHeading =
        path.length > 2
          ? interpolateAngleDeg(startHeading, sampled.heading, Math.min(1, rawT * 1.4))
          : interpolateAngleDeg(startHeading, targetHeading, Math.min(1, rawT * 1.6));

      currentPosRef.current = nextLatLng;
      currentHeadingRef.current = nextHeading;

      if (markerRef.current) {
        markerRef.current.setLatLng(nextLatLng);
        applyVisualHeading(nextHeading);
      }

      if (rawT < 1) {
        animRafRef.current = requestAnimationFrame(tick);
      } else {
        currentPosRef.current = targetPos;
        currentHeadingRef.current = targetHeading;
        if (markerRef.current) {
          markerRef.current.setLatLng(targetPos);
          applyVisualHeading(targetHeading);
        }
        animRafRef.current = null;
      }
    };

    animRafRef.current = requestAnimationFrame(tick);

    return () => {
      if (animRafRef.current) {
        cancelAnimationFrame(animRafRef.current);
        animRafRef.current = null;
      }
    };
  }, [position, routeCoordinates, destinationPos, lastTimestamp]);

  if (!mountPos) return null;

  return (
    <Marker ref={markerRef} position={mountPos} icon={icon} zIndexOffset={600}>
      {popupContent && <Popup>{popupContent}</Popup>}
    </Marker>
  );
}

export default memo(EmergencyTruckMarker);
