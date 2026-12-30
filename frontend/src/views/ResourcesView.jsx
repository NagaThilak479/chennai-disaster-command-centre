import React, { useState } from 'react';
import {
  Truck,
  UserCheck,
  Plus,
  Minus,
  ClipboardList,
  ShieldCheck,
} from 'lucide-react';
import { Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const TEAM_STATUS_OPTIONS = ['AVAILABLE', 'ASSIGNED', 'DISPATCHED', 'EN_ROUTE', 'ON_SITE', 'ON_SCENE', 'BUSY'];
const RESOURCE_STATUS_OPTIONS = ['READY', 'AVAILABLE', 'DEPLOYED', 'LOW', 'DEPLETED'];

export default function ResourcesView({
  teams = [],
  resources = [],
  operators = [],
  selectedIncident = null,
  onUpdateTeam,
  onUpdateResource,
}) {
  const [busyId, setBusyId] = useState(null);

  const handleTeamStatusChange = async (teamId, status) => {
    if (!onUpdateTeam) return;
    setBusyId(`team-${teamId}`);
    try {
      await onUpdateTeam(teamId, { status });
    } finally {
      setBusyId(null);
    }
  };

  const handleResourcePatch = async (res, patch) => {
    if (!onUpdateResource) return;
    setBusyId(`res-${res.id}`);
    try {
      await onUpdateResource(res.id, patch);
    } finally {
      setBusyId(null);
    }
  };

  const teamAssignments = selectedIncident?.team_assignments || [];
  const resourceAllocations = selectedIncident?.resource_allocations || [];

  return (
    <div className="space-y-5">
      {selectedIncident && (
        <Panel
          title={`Active Allocations — Incident #${selectedIncident.id} (${selectedIncident.disaster_type})`}
          icon={ClipboardList}
          actions={
            <span className="text-[11px] text-[#64748B]">
              {teamAssignments.length} team(s) • {resourceAllocations.length} allocation(s)
            </span>
          }
          bodyClassName="p-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
              <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
                Assigned Rescue Teams
              </div>
              {teamAssignments.length === 0 ? (
                <div className="text-[#64748B]">No units assigned yet. Run the six-agent pipeline.</div>
              ) : (
                teamAssignments.map((a) => (
                  <div key={a.id} className="flex items-center justify-between text-[#1E293B]">
                    <span className="font-medium">
                      [{a.role}] {a.team?.name || `Team #${a.team_id}`}
                    </span>
                    <StatusBadge tone={a.status === 'RELEASED' ? 'neutral' : 'safe'}>
                      {a.status}
                    </StatusBadge>
                  </div>
                ))
              )}
            </div>

            <div className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
              <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
                Allocated Equipment & Kits
              </div>
              {resourceAllocations.length === 0 ? (
                <div className="text-[#64748B]">No inventory allocated yet.</div>
              ) : (
                resourceAllocations.map((alloc) => (
                  <div key={alloc.id} className="flex items-center justify-between text-[#1E293B]">
                    <span className="font-medium">{alloc.resource?.name || `Resource #${alloc.resource_id}`}</span>
                    <span className="text-[#0F766E] font-bold tabular-nums">
                      {alloc.quantity_allocated} {alloc.resource?.unit || 'units'} ({alloc.status})
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </Panel>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel title={`Rescue Teams (${teams.length})`} icon={Truck} bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2.5 px-4">Unit Name</th>
                  <th className="py-2.5 px-4">Specialty</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {teams.map((team) => (
                  <tr key={team.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4">
                      <div className="font-bold text-[#1E293B]">{team.name}</div>
                      <div className="text-[11px] text-[#64748B]">
                        {team.location_name} ({team.distance_km} km)
                      </div>
                    </td>
                    <td className="py-3 px-4 text-[#1E293B]">{team.team_type}</td>
                    <td className="py-3 px-4">
                      <select
                        disabled={busyId === `team-${team.id}` || !onUpdateTeam}
                        value={team.status}
                        onChange={(e) => handleTeamStatusChange(team.id, e.target.value)}
                        className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B] focus:outline-none focus:border-[#0F766E] disabled:opacity-50"
                      >
                        {TEAM_STATUS_OPTIONS.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel title={`Emergency Stockpile (${resources.length})`} icon={ShieldCheck} bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2.5 px-4">Resource</th>
                  <th className="py-2.5 px-4">Qty</th>
                  <th className="py-2.5 px-4">Status</th>
                  <th className="py-2.5 px-4 text-right">Adjust</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {resources.map((res) => (
                  <tr key={res.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4">
                      <div className="font-bold text-[#1E293B]">{res.name}</div>
                      <div className="text-[11px] text-[#64748B]">{res.category}</div>
                    </td>
                    <td className="py-3 px-4 text-[#0F766E] font-bold tabular-nums">
                      {res.quantity} {res.unit}
                    </td>
                    <td className="py-3 px-4">
                      <select
                        disabled={busyId === `res-${res.id}` || !onUpdateResource}
                        value={res.status}
                        onChange={(e) => handleResourcePatch(res, { status: e.target.value })}
                        className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B] focus:outline-none focus:border-[#0F766E] disabled:opacity-50"
                      >
                        {RESOURCE_STATUS_OPTIONS.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          disabled={busyId === `res-${res.id}` || res.quantity <= 0 || !onUpdateResource}
                          onClick={() =>
                            handleResourcePatch(res, { quantity: Math.max(0, (res.quantity || 0) - 1) })
                          }
                          className="p-1.5 rounded-lg bg-[#F8FAFC] hover:bg-[#E2E8F0] border border-[#E2E8F0] text-[#1E293B] cursor-pointer disabled:opacity-40"
                          title="Decrease stock by 1"
                        >
                          <Minus className="w-3 h-3" />
                        </button>
                        <button
                          type="button"
                          disabled={busyId === `res-${res.id}` || !onUpdateResource}
                          onClick={() =>
                            handleResourcePatch(res, { quantity: (res.quantity || 0) + 1 })
                          }
                          className="p-1.5 rounded-lg bg-[#15803D]/10 hover:bg-[#15803D]/20 border border-[#15803D]/30 text-[#15803D] cursor-pointer disabled:opacity-40"
                          title="Increase stock by 1"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>

      <Panel title={`Command Duty Roster (${operators.length})`} icon={UserCheck} bodyClassName="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {operators.length === 0 ? (
            <div className="text-[#64748B]">No operators recorded.</div>
          ) : (
            operators.map((op) => (
              <div
                key={op.id}
                className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex items-center justify-between"
              >
                <div>
                  <div className="font-bold text-[#1E293B]">{op.name}</div>
                  <div className="text-[11px] text-[#64748B] mt-0.5">
                    {op.role} • Badge {op.badge_number}
                  </div>
                </div>
                <StatusBadge tone="safe">{op.status}</StatusBadge>
              </div>
            ))
          )}
        </div>
      </Panel>
    </div>
  );
}
