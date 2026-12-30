import React, { useEffect, useRef, useState } from 'react';
import {
  Navigation,
  Crosshair,
  Play,
  Square,
  CheckCircle2,
  XCircle,
  Radio,
  MapPin,
} from 'lucide-react';
import { ActionButton, DataSourceTag, Panel, StatusBadge } from './ui/CommandPrimitives';
import ConfirmDialog from './ui/ConfirmDialog';

function haversineMeters(lat1, lng1, lat2, lng2) {
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export default function ResponseManagementPanel({
  complaint,
  operators = [],
  onDispatch,
  onPushLocation,
  onUpdateResponseStatus,
}) {
  const [unitLabel, setUnitLabel] = useState('Campus Emergency Response Unit');
  const [gpsSharing, setGpsSharing] = useState(false);
  const [simRunning, setSimRunning] = useState(false);
  const [gpsStatusMsg, setGpsStatusMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmState, setConfirmState] = useState(null);

  const watchIdRef = useRef(null);
  const simTimerRef = useRef(null);
  const lastSentRef = useRef({ lat: null, lng: null, ts: 0 });

  const track = complaint?.response_track || null;

  const stopRealGps = () => {
    if (watchIdRef.current !== null && navigator?.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    setGpsSharing(false);
  };

  const stopSimulatedDemo = () => {
    if (simTimerRef.current) {
      clearInterval(simTimerRef.current);
      simTimerRef.current = null;
    }
    setSimRunning(false);
  };

  useEffect(() => {
    return () => {
      stopRealGps();
      stopSimulatedDemo();
    };
  }, [complaint?.complaint_ref]);

  useEffect(() => {
    if (
      track?.response_status === 'RESOLVED' ||
      track?.response_status === 'CANCELLED' ||
      track?.response_status === 'ARRIVED'
    ) {
      stopRealGps();
      stopSimulatedDemo();
    }
  }, [track?.response_status]);

  if (!complaint) return null;

  const executeDispatch = async () => {
    if (!onDispatch) return;
    setBusy(true);
    try {
      await onDispatch(complaint.complaint_ref, {
        assigned_unit_label: unitLabel.trim() || 'Campus Emergency Response Unit',
      });
      setGpsStatusMsg('Dispatch accepted. Enable Real GPS Sharing or Demo Mode to stream live ETA.');
      setConfirmState(null);
    } finally {
      setBusy(false);
    }
  };

  const handleStartRealGps = () => {
    if (!navigator?.geolocation) {
      setGpsStatusMsg('Browser Geolocation is not supported on this device.');
      return;
    }
    stopSimulatedDemo();
    setGpsStatusMsg('Requesting officer device GPS permission...');
    setGpsSharing(true);

    watchIdRef.current = navigator.geolocation.watchPosition(
      async (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lng = Number(pos.coords.longitude.toFixed(6));
        const acc = pos.coords.accuracy ? Math.round(pos.coords.accuracy * 10) / 10 : null;
        const now = Date.now();
        const prev = lastSentRef.current;
        const movedM =
          prev.lat !== null && prev.lng !== null
            ? haversineMeters(prev.lat, prev.lng, lat, lng)
            : 9999;

        if (prev.ts !== 0 && (now - prev.ts < 4000 || movedM < 10)) {
          return;
        }
        lastSentRef.current = { lat, lng, ts: now };
        const recordedAt = new Date(pos.timestamp || now).toISOString();
        try {
          await onPushLocation(complaint.complaint_ref, {
            latitude: lat,
            longitude: lng,
            accuracy_m: acc,
            is_simulated: false,
            mode: 'REAL_GPS',
            use_osrm: true,
            recorded_at: recordedAt,
          });
          setGpsStatusMsg(`Live device GPS active (±${acc ?? '?'}m) • last fix ${new Date().toLocaleTimeString()}`);
        } catch (err) {
          setGpsStatusMsg(err?.message || 'Failed to push GPS update.');
        }
      },
      (err) => {
        setGpsStatusMsg(`GPS permission denied or unavailable: ${err.message}`);
        stopRealGps();
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
    );
  };

  const handleStartSimulatedDemo = () => {
    stopRealGps();
    stopSimulatedDemo();
    const destLat = Number(track?.destination_latitude ?? complaint.latitude);
    const destLng = Number(track?.destination_longitude ?? complaint.longitude);
    const startLat = destLat - 0.011;
    const startLng = destLng - 0.009;
    const totalSteps = 6;
    let step = 0;

    setSimRunning(true);
    setGpsStatusMsg('DEMO / SIMULATED tracking started — clearly tagged as simulated.');

    const sendStep = async () => {
      const ratio = step / totalSteps;
      const lat = Number((startLat + (destLat - startLat) * ratio).toFixed(6));
      const lng = Number((startLng + (destLng - startLng) * ratio).toFixed(6));
      try {
        await onPushLocation(complaint.complaint_ref, {
          latitude: lat,
          longitude: lng,
          accuracy_m: 8.0,
          is_simulated: true,
          mode: 'SIMULATED_DEMO',
          use_osrm: true,
          recorded_at: new Date().toISOString(),
        });
      } catch {
        stopSimulatedDemo();
      }
      step += 1;
      if (step > totalSteps) {
        stopSimulatedDemo();
        setGpsStatusMsg('DEMO / SIMULATED route completed (Arrived).');
      }
    };

    sendStep();
    simTimerRef.current = setInterval(sendStep, 2500);
  };

  const executeLifecycle = async (response_status) => {
    if (!onUpdateResponseStatus) return;
    if (response_status === 'ARRIVED' || response_status === 'RESOLVED' || response_status === 'CANCELLED') {
      stopRealGps();
      stopSimulatedDemo();
    }
    setBusy(true);
    try {
      await onUpdateResponseStatus(complaint.complaint_ref, { response_status });
      setConfirmState(null);
    } finally {
      setBusy(false);
    }
  };

  const statusTone =
    track?.response_status === 'ARRIVED' || track?.response_status === 'RESOLVED'
      ? 'safe'
      : track?.response_status === 'CANCELLED'
        ? 'danger'
        : track
          ? 'info'
          : 'neutral';

  return (
    <>
      <Panel
        title={`Response Management — ${complaint.complaint_ref}`}
        subtitle="Dispatch assignment, live browser GPS sharing, and dynamic ETA updates"
        icon={Navigation}
        actions={
          <div className="flex items-center gap-2">
            {track && <DataSourceTag source={track.gps_source} />}
            <StatusBadge tone={statusTone}>{track ? track.response_status : 'NOT DISPATCHED'}</StatusBadge>
          </div>
        }
        bodyClassName="p-4 space-y-3.5 text-xs"
      >
        {!track ? (
          <div className="flex flex-wrap items-end gap-3 p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
            <div className="flex-1 min-w-[220px]">
              <label className="block text-[10px] font-semibold uppercase text-[#64748B] mb-1">
                Assign Officer / Response Unit (Shown to Citizen)
              </label>
              <input
                list="officer-unit-presets"
                value={unitLabel}
                onChange={(e) => setUnitLabel(e.target.value)}
                placeholder="e.g. Campus Safety Unit — GCC-EOC-101"
                className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-xs text-[#1E293B]"
              />
              {operators.length > 0 && (
                <datalist id="officer-unit-presets">
                  <option value="Campus Emergency Response Unit" />
                  {operators.map((op) => (
                    <option key={op.id} value={`${op.name} (${op.badge_number}) — ${op.role}`} />
                  ))}
                </datalist>
              )}
            </div>
            <ActionButton
              variant="primary"
              size="sm"
              disabled={busy || complaint.status === 'REJECTED'}
              onClick={() =>
                setConfirmState({
                  title: `Dispatch Officer to ${complaint.complaint_ref}?`,
                  message: `This assigns unit "${unitLabel.trim() || 'Campus Emergency Response Unit'}" and enables live tracking & ETA notifications on the Citizen Portal.`,
                  confirmLabel: 'Confirm Dispatch',
                  variant: 'primary',
                  onConfirm: executeDispatch,
                })
              }
            >
              <Navigation className="w-3.5 h-3.5" />
              <span>Assign & Dispatch</span>
            </ActionButton>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[10px] font-semibold uppercase text-[#64748B]">Assigned Officer</div>
                <div className="font-semibold text-[#1E293B] mt-0.5">
                  {track.assigned_officer_name || 'Officer'} ({track.assigned_officer_badge})
                </div>
                <div className="text-[11px] text-[#64748B]">{track.assigned_unit_label}</div>
              </div>

              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[10px] font-semibold uppercase text-[#64748B]">Current Responder GPS</div>
                <div className="font-semibold text-[#1E293B] mt-0.5 tabular-nums">
                  {track.gps_available && track.current_latitude !== null
                    ? `${Number(track.current_latitude).toFixed(5)}, ${Number(track.current_longitude).toFixed(5)}`
                    : 'GPS Unavailable / Awaiting Fix'}
                </div>
                <div className="text-[11px] text-[#64748B] tabular-nums">
                  {track.last_gps_at ? `Updated ${new Date(track.last_gps_at).toLocaleTimeString()}` : 'No fix yet'}
                  {track.accuracy_m ? ` (±${track.accuracy_m}m)` : ''}
                </div>
              </div>

              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[10px] font-semibold uppercase text-[#64748B]">Destination & Dynamic ETA</div>
                <div className="font-semibold text-[#0F766E] mt-0.5 tabular-nums">
                  {track.gps_available && track.eta_minutes !== null
                    ? `ETA ${track.eta_minutes} min • ${track.distance_remaining_km} km`
                    : 'ETA unavailable'}
                </div>
                <div className="text-[11px] text-[#64748B] truncate flex items-center gap-1">
                  <MapPin className="w-3 h-3 text-[#DC2626] shrink-0" />
                  <span className="truncate">{complaint.location_label}</span>
                </div>
              </div>
            </div>

            {gpsStatusMsg && (
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] text-[#1E293B] flex items-center gap-2">
                <Radio className="w-3.5 h-3.5 text-[#0F766E] shrink-0" />
                <span>{gpsStatusMsg}</span>
              </div>
            )}

            {track.response_status !== 'RESOLVED' && track.response_status !== 'CANCELLED' && (
              <div className="flex flex-wrap items-center gap-2 pt-1">
                {!gpsSharing ? (
                  <ActionButton variant="primary" size="xs" onClick={handleStartRealGps}>
                    <Crosshair className="w-3.5 h-3.5" />
                    <span>Share Live Device GPS</span>
                  </ActionButton>
                ) : (
                  <ActionButton variant="danger" size="xs" onClick={stopRealGps}>
                    <Square className="w-3.5 h-3.5" />
                    <span>Stop Live GPS</span>
                  </ActionButton>
                )}

                {!simRunning ? (
                  <ActionButton variant="warning" size="xs" onClick={handleStartSimulatedDemo}>
                    <Play className="w-3.5 h-3.5" />
                    <span>Demo Simulated Tracking</span>
                  </ActionButton>
                ) : (
                  <ActionButton variant="warning" size="xs" onClick={stopSimulatedDemo}>
                    <Square className="w-3.5 h-3.5" />
                    <span>Stop Demo Simulation</span>
                  </ActionButton>
                )}

                <ActionButton
                  variant="safe"
                  size="xs"
                  disabled={busy}
                  onClick={() => executeLifecycle('ARRIVED')}
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>Mark Arrived</span>
                </ActionButton>

                <ActionButton
                  variant="safe"
                  size="xs"
                  disabled={busy}
                  onClick={() =>
                    setConfirmState({
                      title: `Mark Response ${complaint.complaint_ref} Resolved?`,
                      message:
                        'Resolving stops live GPS sharing, marks the complaint RESOLVED on the Citizen Portal, and closes active tracking.',
                      confirmLabel: 'Confirm Resolve',
                      variant: 'safe',
                      onConfirm: () => executeLifecycle('RESOLVED'),
                    })
                  }
                >
                  <span>Resolve Response</span>
                </ActionButton>

                <ActionButton
                  variant="danger"
                  size="xs"
                  disabled={busy}
                  onClick={() =>
                    setConfirmState({
                      title: `Cancel Dispatch for ${complaint.complaint_ref}?`,
                      message:
                        'Cancelling terminates active location sharing and updates the citizen tracking screen to CANCELLED.',
                      confirmLabel: 'Confirm Cancel',
                      variant: 'danger',
                      onConfirm: () => executeLifecycle('CANCELLED'),
                    })
                  }
                >
                  <XCircle className="w-3.5 h-3.5" />
                  <span>Cancel Dispatch</span>
                </ActionButton>
              </div>
            )}
          </>
        )}
      </Panel>

      <ConfirmDialog
        isOpen={Boolean(confirmState)}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmLabel={confirmState?.confirmLabel}
        variant={confirmState?.variant || 'primary'}
        busy={busy}
        onConfirm={confirmState?.onConfirm}
        onCancel={() => !busy && setConfirmState(null)}
      />
    </>
  );
}
