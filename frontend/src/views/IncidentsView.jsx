import React, { useMemo, useState } from 'react';
import { AlertTriangle, Plus, Cpu, CheckCircle2, MapPin, Users } from 'lucide-react';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';
import ConfirmDialog from '../components/ui/ConfirmDialog';

export default function IncidentsView({
  incidents = [],
  selectedIncident = null,
  onSelectIncident,
  onOpenModal,
  onRunCoordination,
  onMarkArrived,
  onMarkResolved,
}) {
  const [confirmResolveInc, setConfirmResolveInc] = useState(null);
  const activeIncidents = useMemo(
    () => incidents.filter((inc) => inc.status !== 'RESOLVED'),
    [incidents]
  );
  const resolvedIncidents = useMemo(
    () =>
      incidents
        .filter((inc) => inc.status === 'RESOLVED')
        .sort(
          (a, b) =>
            new Date(b.resolved_at || b.updated_at || b.created_at || 0) -
            new Date(a.resolved_at || a.updated_at || a.created_at || 0)
        ),
    [incidents]
  );
  const getSeverityTone = (sev) => {
    switch ((sev || '').toUpperCase()) {
      case 'CRITICAL':
        return 'danger';
      case 'HIGH':
      case 'MEDIUM':
      case 'MODERATE':
        return 'warning';
      case 'LOW':
        return 'safe';
      default:
        return 'neutral';
    }
  };

  return (
    <div className="space-y-5">
    <Panel
      title={`Active Disaster Incidents (${activeIncidents.length})`}
      subtitle="Active SQLite hazard reports — resolving immediately stops animations & archives to Resolved History"
      icon={AlertTriangle}
      actions={
        onOpenModal && (
          <ActionButton variant="danger" size="sm" onClick={onOpenModal}>
            <Plus className="w-3.5 h-3.5" />
            <span>Log Incident</span>
          </ActionButton>
        )
      }
      bodyClassName="p-0"
    >
      {activeIncidents.length === 0 ? (
        <div className="p-8 text-center text-xs text-[#64748B]">
          No active incidents right now. Resolved events are preserved below in History.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2.5 px-4">ID & Hazard</th>
                <th className="py-2.5 px-4">Location</th>
                <th className="py-2.5 px-4">Severity & Risk</th>
                <th className="py-2.5 px-4">Affected</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {activeIncidents.map((inc) => {
                const isSel = selectedIncident?.id === inc.id;
                return (
                  <tr
                    key={inc.id}
                    onClick={() => onSelectIncident && onSelectIncident(inc)}
                    className={`cursor-pointer transition-colors ${
                      isSel ? 'bg-[#0F766E]/5' : 'hover:bg-[#F8FAFC]'
                    }`}
                  >
                    <td className="py-3 px-4">
                      <div className="font-bold text-[#1E293B] flex items-center gap-1.5 flex-wrap">
                        <span>#{inc.id} • {inc.disaster_type}</span>
                        {inc.is_simulated && (
                          <span className="px-1.5 py-0.5 rounded bg-[#7C3AED]/15 text-[#6D28D9] text-[10px] font-bold">
                            SIMULATED
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-[#64748B] truncate max-w-xs mt-0.5">
                        {inc.description || inc.title}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-[#1E293B]">
                      <span className="inline-flex items-center gap-1.5">
                        <MapPin className="w-3.5 h-3.5 text-[#0F766E] shrink-0" />
                        {inc.location}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <StatusBadge tone={getSeverityTone(inc.severity)}>
                          {inc.severity || 'PENDING'}
                        </StatusBadge>
                        <span className="text-[#1E293B] font-bold tabular-nums">
                          {inc.risk_score ?? 0}/100
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-[#1E293B] tabular-nums">
                      <span className="inline-flex items-center gap-1.5">
                        <Users className="w-3.5 h-3.5 text-[#D97706]" />
                        {inc.people_affected ?? 0}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge tone={inc.status === 'RESOLVED' ? 'safe' : 'info'}>
                        {inc.status}
                      </StatusBadge>
                    </td>
                    <td className="py-3 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1.5">
                        {onRunCoordination && (
                          <ActionButton
                            variant="primary"
                            size="xs"
                            onClick={() => onRunCoordination(inc.id)}
                          >
                            <Cpu className="w-3 h-3" />
                            <span>Coordinate</span>
                          </ActionButton>
                        )}
                        {inc.status !== 'ON_SITE' && inc.status !== 'RESOLVED' && onMarkArrived && (
                          <ActionButton
                            variant="safe"
                            size="xs"
                            onClick={() => onMarkArrived(inc.id)}
                          >
                            <CheckCircle2 className="w-3 h-3" />
                            <span>Arrived</span>
                          </ActionButton>
                        )}
                        {inc.status !== 'RESOLVED' && onMarkResolved && (
                          <ActionButton
                            variant="secondary"
                            size="xs"
                            onClick={() => setConfirmResolveInc(inc)}
                          >
                            <span>Resolve</span>
                          </ActionButton>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <ConfirmDialog
        isOpen={Boolean(confirmResolveInc)}
        title={confirmResolveInc ? `Resolve Incident #${confirmResolveInc.id}?` : 'Resolve Incident?'}
        message={
          confirmResolveInc
            ? `This marks "${confirmResolveInc.disaster_type} at ${confirmResolveInc.location}" RESOLVED, releases assigned rescue teams & resources, and updates linked citizen complaints.`
            : ''
        }
        confirmLabel="Confirm Resolve"
        variant="safe"
        onConfirm={async () => {
          if (confirmResolveInc && onMarkResolved) {
            await onMarkResolved(confirmResolveInc.id);
          }
          setConfirmResolveInc(null);
        }}
        onCancel={() => setConfirmResolveInc(null)}
      />
    </Panel>

    <Panel
      title={`Resolved / Incident History (${resolvedIncidents.length})`}
      subtitle="Resolved incidents archived with event timelines preserved and map animations stopped"
      icon={CheckCircle2}
      bodyClassName="p-0"
    >
      {resolvedIncidents.length === 0 ? (
        <div className="p-6 text-center text-xs text-[#64748B]">
          No resolved incidents recorded yet.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2.5 px-4">ID & Hazard</th>
                <th className="py-2.5 px-4">Location</th>
                <th className="py-2.5 px-4">Origin</th>
                <th className="py-2.5 px-4">Resolved At</th>
                <th className="py-2.5 px-4">Events</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {resolvedIncidents.map((inc) => (
                <tr
                  key={`res-${inc.id}`}
                  onClick={() => onSelectIncident && onSelectIncident(inc)}
                  className="cursor-pointer hover:bg-[#F8FAFC]"
                >
                  <td className="py-2.5 px-4 font-bold text-[#1E293B]">
                    #{inc.id} • {inc.disaster_type} ({inc.severity})
                  </td>
                  <td className="py-2.5 px-4 text-[#475569]">{inc.location}</td>
                  <td className="py-2.5 px-4">
                    <StatusBadge tone={inc.is_simulated ? 'warning' : 'safe'}>
                      {inc.is_simulated ? 'SIMULATED' : 'OPERATIONAL'}
                    </StatusBadge>
                  </td>
                  <td className="py-2.5 px-4 text-[#64748B] tabular-nums">
                    {inc.resolved_at ? new Date(inc.resolved_at).toLocaleString() : 'Resolved'}
                  </td>
                  <td className="py-2.5 px-4 text-[#64748B] tabular-nums">
                    {(inc.events || []).length} events preserved
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
    </div>
  );
}
