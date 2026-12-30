import React, { useEffect, useMemo, useState } from 'react';
import {
  Inbox,
  CheckCircle2,
  XCircle,
  MapPin,
  Cpu,
  Clock,
  Phone,
  Image as ImageIcon,
  Search,
  Navigation,
  ShieldCheck,
  Satellite,
} from 'lucide-react';
import { API_BASE } from '../services/api';
import ResponseManagementPanel from '../components/ResponseManagementPanel';
import ConfirmDialog from '../components/ui/ConfirmDialog';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const STATUS_FILTERS = ['ALL', 'SUBMITTED', 'UNDER_REVIEW', 'VERIFIED', 'RESPONSE_DISPATCHED', 'RESOLVED', 'REJECTED'];

export default function ComplaintsView({
  complaints = [],
  operators = [],
  initialFilter = 'ALL',
  initialSelectedRef = null,
  verificationMode = false,
  onVerifyComplaint,
  onUpdateComplaintStatus,
  onDispatchComplaint,
  onPushResponderLocation,
  onUpdateResponseStatus,
  onJumpToIncident,
  onJumpToTracking,
  onInspectSatellite,
}) {
  const [filter, setFilter] = useState(initialFilter);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedRef, setSelectedRef] = useState(initialSelectedRef);
  const [peopleAffected, setPeopleAffected] = useState(15);
  const [publicNote, setPublicNote] = useState('');
  const [internalNote, setInternalNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmState, setConfirmState] = useState(null);

  useEffect(() => {
    setFilter(initialFilter);
  }, [initialFilter]);

  useEffect(() => {
    if (initialSelectedRef) {
      setSelectedRef(initialSelectedRef);
    }
  }, [initialSelectedRef]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return complaints.filter((c) => {
      if (filter !== 'ALL' && c.status !== filter) return false;
      if (!q) return true;
      return (
        c.complaint_ref?.toLowerCase().includes(q) ||
        c.disaster_category?.toLowerCase().includes(q) ||
        c.location_label?.toLowerCase().includes(q)
      );
    });
  }, [complaints, filter, searchQuery]);

  const active = useMemo(() => {
    if (filtered.length === 0) return null;
    return filtered.find((c) => c.complaint_ref === selectedRef) || filtered[0];
  }, [filtered, selectedRef]);

  const getUrgencyTone = (u) => {
    if (u === 'CRITICAL') return 'danger';
    if (u === 'HIGH' || u === 'MODERATE') return 'warning';
    return 'safe';
  };

  const getStatusTone = (s) => {
    if (s === 'RESOLVED' || s === 'VERIFIED' || s === 'RESPONSE_DISPATCHED') return 'safe';
    if (s === 'REJECTED') return 'danger';
    if (s === 'UNDER_REVIEW') return 'warning';
    return 'info';
  };

  const executeVerify = async (createIncident) => {
    if (!active || !onVerifyComplaint) return;
    setBusy(true);
    try {
      await onVerifyComplaint(active.complaint_ref, {
        create_incident: createIncident,
        run_ai_coordination: createIncident,
        people_affected: Math.max(0, Number(peopleAffected) || 0),
        public_note:
          publicNote.trim() ||
          (createIncident
            ? 'Verified by command officer. Emergency response & evacuation protocol initiated.'
            : 'Verified by command officer and logged for monitoring.'),
        internal_note: internalNote.trim() || null,
      });
      setPublicNote('');
      setInternalNote('');
      setConfirmState(null);
    } finally {
      setBusy(false);
    }
  };

  const executeStatusUpdate = async (status) => {
    if (!active || !onUpdateComplaintStatus) return;
    setBusy(true);
    try {
      await onUpdateComplaintStatus(active.complaint_ref, {
        status,
        public_note: publicNote.trim() || undefined,
        internal_note: internalNote.trim() || undefined,
      });
      setPublicNote('');
      setInternalNote('');
      setConfirmState(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <Panel
        title={verificationMode ? 'Complaint Verification Queue' : 'Incoming Citizen & Staff Complaints'}
        subtitle={
          verificationMode
            ? 'Review pending complaints, confirm emergency validity, and escalate verified hazards'
            : 'Filter reports, open full complaint details, verify or reject reports, and dispatch field response'
        }
        icon={verificationMode ? ShieldCheck : Inbox}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search ID, location..."
                className="pl-8 pr-3 py-1 rounded-lg bg-[#FFFFFF] border border-[#E2E8F0] text-xs text-[#1E293B] w-44 focus:outline-none focus:border-[#0F766E]"
              />
            </div>
            <div className="flex flex-wrap items-center gap-1">
              {STATUS_FILTERS.map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setFilter(st)}
                  className={`px-2.5 py-1 rounded-md text-[10px] font-semibold border cursor-pointer ${
                    filter === st
                      ? 'bg-[#0F766E]/10 border-[#0F766E]/30 text-[#0F766E]'
                      : 'bg-[#FFFFFF] border-[#E2E8F0] text-[#64748B] hover:text-[#1E293B]'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>
        }
        bodyClassName="p-0"
      >
        {filtered.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#64748B]">
            No complaints match the current filter criteria.
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-12">
            {/* Complaint Queue Table */}
            <div className="xl:col-span-7 border-b xl:border-b-0 xl:border-r border-[#E2E8F0] overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                  <tr>
                    <th className="py-2.5 px-3.5">Ref & Category</th>
                    <th className="py-2.5 px-3.5">Location</th>
                    <th className="py-2.5 px-3.5">Urgency</th>
                    <th className="py-2.5 px-3.5">Status</th>
                    <th className="py-2.5 px-3.5">Submitted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {filtered.map((c) => {
                    const isSel = active?.complaint_ref === c.complaint_ref;
                    return (
                      <tr
                        key={c.complaint_ref}
                        onClick={() => setSelectedRef(c.complaint_ref)}
                        className={`cursor-pointer transition-colors ${
                          isSel ? 'bg-[#0F766E]/5' : 'hover:bg-[#F8FAFC]'
                        }`}
                      >
                        <td className="py-3 px-3.5">
                          <div className="font-bold text-[#1E293B] tabular-nums">{c.complaint_ref}</div>
                          <div className="text-[11px] text-[#64748B]">{c.disaster_category}</div>
                        </td>
                        <td className="py-3 px-3.5 text-[#1E293B] max-w-[160px] truncate">
                          {c.location_label}
                        </td>
                        <td className="py-3 px-3.5">
                          <StatusBadge tone={getUrgencyTone(c.urgency)}>{c.urgency}</StatusBadge>
                        </td>
                        <td className="py-3 px-3.5">
                          <StatusBadge tone={getStatusTone(c.status)}>{c.status}</StatusBadge>
                        </td>
                        <td className="py-3 px-3.5 text-[11px] text-[#64748B] tabular-nums">
                          {new Date(c.submitted_at).toLocaleTimeString()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Dedicated Complaint Details Side Panel */}
            <div className="xl:col-span-5 p-4 space-y-3.5 text-xs">
              {active && (
                <>
                  <div className="flex items-start justify-between gap-2 pb-3 border-b border-[#E2E8F0]">
                    <div className="space-y-1">
                      <div className="text-sm font-bold text-[#1E293B] tabular-nums">
                        {active.complaint_ref} — {active.disaster_category}
                      </div>
                      <div className="text-xs font-semibold text-[#0F172A]">
                        {active.place_name || active.formatted_address || active.location_label || 'Reported Emergency Location'}
                      </div>
                      {active.formatted_address && active.formatted_address !== active.place_name && (
                        <div className="text-[11px] text-[#475569]">{active.formatted_address}</div>
                      )}
                      {active.location_label && (
                        <div className="text-[11px] text-[#64748B]">
                          Building / Landmark Details: <span className="font-medium text-[#334155]">{active.location_label}</span>
                        </div>
                      )}
                      <div className="text-[11px] text-[#64748B] flex flex-wrap items-center gap-x-2 gap-y-0.5 mt-0.5">
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="w-3.5 h-3.5 text-[#DC2626]" />
                          {Number.isFinite(Number(active.latitude)) && Number.isFinite(Number(active.longitude))
                            ? `${Number(active.latitude).toFixed(6)}, ${Number(active.longitude).toFixed(6)}`
                            : 'Emergency coordinates unavailable'}
                        </span>
                        <span>• Source: {active.location_source || 'UNSPECIFIED'}</span>
                        {active.location_accuracy_m ? <span>• ±{Math.round(Number(active.location_accuracy_m))}m</span> : null}
                        {active.submitted_at && (
                          <span>• Reported: {new Date(active.submitted_at).toLocaleString()}</span>
                        )}
                      </div>
                    </div>
                    <StatusBadge tone={getStatusTone(active.status)}>{active.status}</StatusBadge>
                  </div>

                  <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase text-[#64748B]">Incident Description</div>
                    <p className="text-[#1E293B] leading-relaxed">{active.description}</p>
                    {(active.reporter_name || active.reporter_contact) && (
                      <div className="pt-1.5 border-t border-[#E2E8F0] text-[11px] text-[#64748B] flex items-center gap-2">
                        <Phone className="w-3.5 h-3.5 text-[#0F766E]" />
                        <span>
                          Reporter (Officer-only): {active.reporter_name || 'Anonymous'} •{' '}
                          {active.reporter_contact || 'No contact'}
                        </span>
                      </div>
                    )}
                  </div>

                  {active.photo_urls?.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[10px] font-semibold uppercase text-[#64748B] flex items-center gap-1">
                        <ImageIcon className="w-3.5 h-3.5 text-[#0F766E]" />
                        Uploaded Evidence ({active.photo_urls.length})
                      </div>
                      <div className="grid grid-cols-4 gap-2">
                        {active.photo_urls.map((url, idx) => (
                          <a
                            key={idx}
                            href={`${API_BASE}${url}`}
                            target="_blank"
                            rel="noreferrer"
                            className="block rounded-lg overflow-hidden border border-[#E2E8F0]"
                          >
                            <img
                              src={`${API_BASE}${url}`}
                              alt={`Evidence ${idx + 1}`}
                              className="w-full h-16 object-cover"
                            />
                          </a>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-2">
                    {active.linked_incident_id && (
                      <div className="flex-1 p-2.5 rounded-lg bg-[#15803D]/10 border border-[#15803D]/25 flex items-center justify-between gap-2">
                        <span className="text-[#15803D] font-semibold">
                          Incident #{active.linked_incident_id}
                        </span>
                        {onJumpToIncident && (
                          <ActionButton
                            variant="safe"
                            size="xs"
                            onClick={() => onJumpToIncident(active.linked_incident_id)}
                          >
                            Open Incident
                          </ActionButton>
                        )}
                      </div>
                    )}
                    {onJumpToTracking && (
                      <ActionButton
                        variant="secondary"
                        size="xs"
                        onClick={() => onJumpToTracking(active.complaint_ref)}
                      >
                        <Navigation className="w-3.5 h-3.5 text-[#0F766E]" />
                        <span>Full Response Tracking</span>
                      </ActionButton>
                    )}
                    {onInspectSatellite && (
                      <ActionButton
                        variant="secondary"
                        size="xs"
                        onClick={() => onInspectSatellite(active.complaint_ref)}
                      >
                        <Satellite className="w-3.5 h-3.5 text-[#0284C7]" />
                        <span>Satellite Intelligence</span>
                      </ActionButton>
                    )}
                  </div>

                  <div className="space-y-2.5 pt-2 border-t border-[#E2E8F0]">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[10px] font-semibold uppercase text-[#64748B] mb-1">
                          Est. People Affected
                        </label>
                        <input
                          type="number"
                          min={0}
                          value={peopleAffected}
                          onChange={(e) => setPeopleAffected(e.target.value)}
                          className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-xs text-[#1E293B]"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] font-semibold uppercase text-[#64748B] mb-1">
                          Public Update (Visible to Citizen)
                        </label>
                        <input
                          placeholder="e.g. Safety team en route to Block B"
                          value={publicNote}
                          onChange={(e) => setPublicNote(e.target.value)}
                          className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-xs text-[#1E293B]"
                        />
                      </div>
                    </div>

                    <input
                      placeholder="Internal Officer Note (hidden from public)"
                      value={internalNote}
                      onChange={(e) => setInternalNote(e.target.value)}
                      className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-xs text-[#1E293B]"
                    />

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {!active.linked_incident_id && active.status !== 'REJECTED' && (
                        <>
                          <ActionButton
                            variant="primary"
                            size="xs"
                            disabled={busy}
                            onClick={() =>
                              setConfirmState({
                                title: `Verify & Escalate ${active.complaint_ref}?`,
                                message: `Confirm this complaint is genuine. This creates a tracked Incident, runs risk & routing assessment, and updates citizen status to RESPONSE_DISPATCHED.`,
                                confirmLabel: 'Verify & Create Incident',
                                variant: 'primary',
                                onConfirm: () => executeVerify(true),
                              })
                            }
                          >
                            <Cpu className="w-3.5 h-3.5" />
                            <span>Verify & Escalate</span>
                          </ActionButton>

                          <ActionButton
                            variant="safe"
                            size="xs"
                            disabled={busy}
                            onClick={() =>
                              setConfirmState({
                                title: `Verify ${active.complaint_ref} Only?`,
                                message: 'Mark this complaint VERIFIED for monitoring without creating a major incident.',
                                confirmLabel: 'Confirm Verify',
                                variant: 'safe',
                                onConfirm: () => executeVerify(false),
                              })
                            }
                          >
                            <ShieldCheck className="w-3.5 h-3.5" />
                            <span>Verify Only</span>
                          </ActionButton>
                        </>
                      )}

                      {active.status === 'SUBMITTED' && (
                        <ActionButton
                          variant="warning"
                          size="xs"
                          disabled={busy}
                          onClick={() => executeStatusUpdate('UNDER_REVIEW')}
                        >
                          <Clock className="w-3.5 h-3.5" />
                          <span>Mark Under Review</span>
                        </ActionButton>
                      )}

                      {active.status !== 'RESOLVED' && active.status !== 'REJECTED' && (
                        <ActionButton
                          variant="safe"
                          size="xs"
                          disabled={busy}
                          onClick={() =>
                            setConfirmState({
                              title: `Resolve Complaint ${active.complaint_ref}?`,
                              message: 'This marks the complaint RESOLVED on the public tracking page.',
                              confirmLabel: 'Confirm Resolve',
                              variant: 'safe',
                              onConfirm: () => executeStatusUpdate('RESOLVED'),
                            })
                          }
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Mark Resolved</span>
                        </ActionButton>
                      )}

                      {active.status !== 'REJECTED' && active.status !== 'RESOLVED' && (
                        <ActionButton
                          variant="danger"
                          size="xs"
                          disabled={busy}
                          onClick={() =>
                            setConfirmState({
                              title: `Reject Complaint ${active.complaint_ref}?`,
                              message: 'Rejecting marks this complaint REJECTED. Only reject duplicate, invalid, or false reports.',
                              confirmLabel: 'Confirm Reject',
                              variant: 'danger',
                              onConfirm: () => executeStatusUpdate('REJECTED'),
                            })
                          }
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Reject</span>
                        </ActionButton>
                      )}
                    </div>
                  </div>
                </>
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
    </div>
  );
}
