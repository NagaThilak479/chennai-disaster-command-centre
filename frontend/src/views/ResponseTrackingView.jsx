import React, { useEffect, useMemo, useState } from 'react';
import { Navigation, MapPin, Clock, CheckCircle2, Satellite, AlertTriangle } from 'lucide-react';
import ResponseManagementPanel from '../components/ResponseManagementPanel';
import CitizenLiveTrackingMap from '../citizen/CitizenLiveTrackingMap';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

export default function ResponseTrackingView({
  complaints = [],
  operators = [],
  initialSelectedRef = null,
  onDispatchComplaint,
  onPushResponderLocation,
  onUpdateResponseStatus,
  onInspectSatellite,
}) {
  const trackableComplaints = useMemo(
    () =>
      [...complaints]
        .filter((c) => c.status !== 'REJECTED')
        .sort((a, b) => {
          const aHas = a.response_track ? 1 : 0;
          const bHas = b.response_track ? 1 : 0;
          if (aHas !== bHas) return bHas - aHas;
          return new Date(b.submitted_at || 0) - new Date(a.submitted_at || 0);
        }),
    [complaints]
  );

  const [selectedRef, setSelectedRef] = useState(initialSelectedRef);

  useEffect(() => {
    if (initialSelectedRef) setSelectedRef(initialSelectedRef);
  }, [initialSelectedRef]);

  const active = useMemo(() => {
    if (trackableComplaints.length === 0) return null;
    return trackableComplaints.find((c) => c.complaint_ref === selectedRef) || trackableComplaints[0];
  }, [trackableComplaints, selectedRef]);

  const track = active?.response_track || null;

  return (
    <div className="space-y-5">
      <Panel
        title="Officer Live Tracking & Field Dispatch"
        subtitle="Select a complaint, assign or dispatch an officer, stream real browser GPS (or Demo simulation), and monitor live ETA"
        icon={Navigation}
        actions={
          trackableComplaints.length > 0 && (
            <select
              aria-label="Select complaint response to track"
              value={active?.complaint_ref || ''}
              onChange={(e) => setSelectedRef(e.target.value)}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-xs text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
            >
              {trackableComplaints.map((c) => (
                <option key={c.complaint_ref} value={c.complaint_ref}>
                  {c.complaint_ref} — {c.disaster_category} ({c.response_track?.response_status || c.status})
                </option>
              ))}
            </select>
          )
        }
        bodyClassName="p-4 space-y-4"
      >
        {!active ? (
          <div className="p-6 text-center text-xs text-[#64748B]">
            No active or pending complaints available for responder dispatch.
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            <div className="xl:col-span-5 space-y-3">
              <div className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-[#1E293B]">{active.complaint_ref}</span>
                  <StatusBadge tone={active.status === 'RESOLVED' ? 'safe' : 'info'}>
                    {active.status}
                  </StatusBadge>
                </div>
                <div className="font-medium text-[#1E293B]">{active.disaster_category}</div>
                <div className="text-[#1E293B] flex items-start gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-[#DC2626] shrink-0 mt-0.5" />
                  <div className="space-y-0.5 min-w-0">
                    {active.place_name && (
                      <div className="font-semibold text-[#0F172A]">{active.place_name}</div>
                    )}
                    <div className="text-[#475569]">
                      {active.formatted_address || active.location_label || 'Address unavailable'}
                    </div>
                    {active.location_label && (
                      <div className="text-[11px] text-[#64748B]">
                        Details: {active.location_label}
                      </div>
                    )}
                    <div className="text-[11px] text-[#64748B] tabular-nums">
                      {Number.isFinite(Number(active.latitude)) && Number.isFinite(Number(active.longitude))
                        ? `${Number(active.latitude).toFixed(6)}, ${Number(active.longitude).toFixed(6)}`
                        : 'Emergency coordinates unavailable'}{' '}
                      • Source: {active.location_source || 'UNSPECIFIED'}
                      {active.location_accuracy_m ? ` (±${Math.round(Number(active.location_accuracy_m))}m)` : ''}
                    </div>
                  </div>
                </div>
                <p className="text-[#64748B] leading-relaxed">{active.description}</p>
                <div className="pt-2 border-t border-[#E2E8F0] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    Submitted {active.submitted_at ? new Date(active.submitted_at).toLocaleString() : '—'}
                  </span>
                  {track?.routing_source && (
                    <span className="inline-flex items-center gap-1 text-[#0F766E] font-medium">
                      <CheckCircle2 className="w-3 h-3" />
                      {track.routing_source}
                    </span>
                  )}
                </div>
                {onInspectSatellite && (
                  <div className="pt-1">
                    <ActionButton
                      variant="secondary"
                      size="xs"
                      onClick={() => onInspectSatellite(active.complaint_ref)}
                    >
                      <Satellite className="w-3.5 h-3.5 text-[#0284C7]" />
                      <span>Open Satellite & Disaster Intelligence</span>
                    </ActionButton>
                  </div>
                )}
              </div>

              <div className="border border-[#E2E8F0] rounded-xl overflow-hidden max-h-60 overflow-y-auto divide-y divide-[#E2E8F0]">
                {trackableComplaints.map((c) => {
                  const isSel = active.complaint_ref === c.complaint_ref;
                  return (
                    <button
                      key={c.complaint_ref}
                      type="button"
                      onClick={() => setSelectedRef(c.complaint_ref)}
                      className={`w-full text-left px-3.5 py-2.5 text-xs flex items-center justify-between gap-2 cursor-pointer transition-colors ${
                        isSel ? 'bg-[#0F766E]/10' : 'bg-[#FFFFFF] hover:bg-[#F8FAFC]'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-semibold text-[#1E293B] truncate">
                          {c.complaint_ref} • {c.location_label}
                        </div>
                        <div className="text-[11px] text-[#64748B]">
                          {c.response_track?.assigned_unit_label || 'Not dispatched'}
                        </div>
                      </div>
                      <StatusBadge tone={c.response_track ? 'info' : 'warning'}>
                        {c.response_track?.response_status || 'PENDING'}
                      </StatusBadge>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="xl:col-span-7 space-y-3">
              {(Number.isFinite(Number(track?.destination_latitude ?? active.latitude)) &&
                Number.isFinite(Number(track?.destination_longitude ?? active.longitude))) ? (
                <CitizenLiveTrackingMap
                  destinationLat={Number(track?.destination_latitude ?? active.latitude)}
                  destinationLng={Number(track?.destination_longitude ?? active.longitude)}
                  locationLabel={active.place_name || active.formatted_address || active.location_label}
                  response={track}
                />
              ) : (
                <div className="p-6 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Emergency coordinates unavailable for this complaint. Officer GPS cannot be routed to an unpinned emergency.</span>
                </div>
              )}
            </div>
          </div>
        )}
      </Panel>

      {active && (
        <ResponseManagementPanel
          complaint={active}
          operators={operators}
          onDispatch={onDispatchComplaint}
          onPushLocation={onPushResponderLocation}
          onUpdateResponseStatus={onUpdateResponseStatus}
        />
      )}
    </div>
  );
}
