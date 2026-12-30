import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { RefreshCw, Users } from 'lucide-react';
import { api } from '../services/api';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';
import { CATEGORY_COLORS } from '../components/agents/AgentRouteMap';

const STATUS_TONE = { AVAILABLE: 'safe', ASSIGNED: 'info', EN_ROUTE: 'warning', ON_SCENE: 'danger', OFF_DUTY: 'neutral' };
const ROLES = ['PRIMARY', 'SUPPORT', 'RESCUE', 'MEDICAL', 'TRAFFIC'];

const haversineKm = (a, b, c, d) => {
  const R = 6371;
  const toRad = (x) => (x * Math.PI) / 180;
  const dLat = toRad(c - a);
  const dLng = toRad(d - b);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a)) * Math.cos(toRad(c)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
};

/** Officer view of every Chennai response unit: who is free, who is where, assign / release / duty status. */
export default function TroopsView({ incidents = [], selectedIncident, onSelectIncident, onDataChanged, showToast }) {
  const [overview, setOverview] = useState(null);
  const [agency, setAgency] = useState('ALL');
  const [status, setStatus] = useState('ALL');
  const [query, setQuery] = useState('');
  const [role, setRole] = useState('SUPPORT');
  const [busyId, setBusyId] = useState(null);

  const openIncidents = useMemo(() => incidents.filter((i) => i.status !== 'RESOLVED'), [incidents]);
  const target = selectedIncident && selectedIncident.status !== 'RESOLVED' ? selectedIncident : openIncidents[0] || null;

  const load = useCallback(async () => {
    try {
      setOverview(await api.getTeamsOverview());
    } catch (e) {
      showToast?.(e.message, 'error');
    }
  }, [showToast]);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const units = useMemo(() => {
    const list = overview?.units || [];
    return list
      .filter((u) => agency === 'ALL' || u.unit_category === agency)
      .filter((u) => status === 'ALL' || u.status === status)
      .filter((u) => !query || `${u.name} ${u.location_name} ${u.zone}`.toLowerCase().includes(query.toLowerCase()))
      .map((u) => ({
        ...u,
        km_to_target: target ? haversineKm(u.latitude, u.longitude, target.latitude, target.longitude) : null,
      }))
      .sort((a, b) => (a.km_to_target ?? 0) - (b.km_to_target ?? 0));
  }, [overview, agency, status, query, target]);

  const act = async (unit, fn, okMsg) => {
    setBusyId(unit.id);
    try {
      await fn();
      await Promise.all([load(), onDataChanged?.()]);
      showToast?.(okMsg, 'success');
    } catch (e) {
      showToast?.(e.message, 'error');
    } finally {
      setBusyId(null);
    }
  };

  const agencies = overview?.agencies || {};

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2.5">
        {Object.entries(agencies).map(([key, a]) => (
          <button
            type="button"
            key={key}
            onClick={() => setAgency(agency === key ? 'ALL' : key)}
            className={`text-left p-3 rounded-xl border bg-white cursor-pointer ${agency === key ? 'border-[#0F766E] ring-1 ring-[#0F766E]' : 'border-[#E2E8F0]'}`}
          >
            <div className="flex items-center gap-1.5 text-[10.5px] font-semibold text-[#475569]">
              <span className="w-2 h-2 rounded-full" style={{ background: CATEGORY_COLORS[key] || '#0F766E' }} />
              <span className="truncate">{a.agency}</span>
            </div>
            <div className="mt-1 text-lg font-bold tabular-nums text-[#1E293B]">
              {a.available}
              <span className="text-xs font-medium text-[#94A3B8]"> / {a.units} free</span>
            </div>
            <div className="text-[10px] text-[#64748B] tabular-nums">
              {a.deployed} deployed · {a.off_duty} off duty · {a.personnel_available}/{a.personnel_total} crew
            </div>
          </button>
        ))}
      </div>

      <Panel
        title="Troops & Response Units — Chennai"
        subtitle="Sorted by distance to the target incident. Assigning re-runs the Pathway, ETA and Clearance agents."
        icon={Users}
        actions={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-[#64748B]">Target:</span>
            <select
              aria-label="Target incident"
              value={target?.id ?? ''}
              onChange={(e) => {
                const found = incidents.find((i) => i.id === Number(e.target.value));
                if (found) onSelectIncident?.(found);
              }}
              className="bg-white border border-[#E2E8F0] rounded-lg px-2 py-1"
            >
              {openIncidents.length === 0 && <option value="">No open incidents</option>}
              {openIncidents.map((i) => (
                <option key={i.id} value={i.id}>
                  #{i.id} {i.title}
                </option>
              ))}
            </select>
            <select aria-label="Role" value={role} onChange={(e) => setRole(e.target.value)} className="bg-white border border-[#E2E8F0] rounded-lg px-2 py-1">
              {ROLES.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
            <ActionButton size="xs" onClick={load}>
              <RefreshCw className="w-3.5 h-3.5" />
            </ActionButton>
          </div>
        }
        bodyClassName="p-0"
      >
        <div className="p-3 flex flex-wrap gap-2 border-b border-[#E2E8F0] text-xs">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search unit, base, zone…"
            className="border border-[#E2E8F0] rounded-lg px-2.5 py-1 w-56"
          />
          <select aria-label="Status filter" value={status} onChange={(e) => setStatus(e.target.value)} className="border border-[#E2E8F0] rounded-lg px-2 py-1">
            {['ALL', 'AVAILABLE', 'ASSIGNED', 'EN_ROUTE', 'ON_SCENE', 'OFF_DUTY'].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <span className="text-[#64748B] self-center">{units.length} units</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead className="bg-[#F8FAFC] text-[#64748B] text-left">
              <tr>
                <th className="px-3 py-2">Unit</th>
                <th className="px-3 py-2">Base / zone</th>
                <th className="px-3 py-2 text-right">Crew</th>
                <th className="px-3 py-2 text-right">Mobilise</th>
                <th className="px-3 py-2 text-right">To target</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Current task</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {units.map((u) => {
                const busy = busyId === u.id;
                const onTarget = u.assignment && target && u.assignment.incident_id === target.id;
                return (
                  <tr key={u.id} className="border-t border-[#F1F5F9] align-top">
                    <td className="px-3 py-2">
                      <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full shrink-0" style={{ background: CATEGORY_COLORS[u.unit_category] || '#0F766E' }} />
                        {u.name}
                      </div>
                      <div className="text-[10px] text-[#94A3B8]">
                        {u.team_type} · ☎ {u.contact}
                      </div>
                    </td>
                    <td className="px-3 py-2">
                      {u.location_name}
                      <div className="text-[10px] text-[#94A3B8]">
                        {u.zone} · coords {u.coordinate_source}
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{u.personnel}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{u.mobilisation_minutes} min</td>
                    <td className="px-3 py-2 text-right tabular-nums">{u.km_to_target != null ? `${u.km_to_target.toFixed(1)} km` : '—'}</td>
                    <td className="px-3 py-2">
                      <StatusBadge tone={STATUS_TONE[u.status] || 'neutral'}>{u.status}</StatusBadge>
                    </td>
                    <td className="px-3 py-2">
                      {u.assignment ? (
                        <div>
                          <div className="font-medium">
                            #{u.assignment.incident_id} {u.assignment.incident_title}
                          </div>
                          <div className="text-[10px] text-[#64748B]">
                            {u.assignment.role} · ETA {u.assignment.eta_minutes ?? '—'} min · by {u.assignment.assigned_by}
                          </div>
                        </div>
                      ) : (
                        <span className="text-[#94A3B8]">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        {u.status === 'AVAILABLE' && target && (
                          <ActionButton
                            size="xs"
                            variant="primary"
                            disabled={busy}
                            onClick={() => act(u, () => api.assignTeam(target.id, u.id, role), `${u.name} assigned to #${target.id} as ${role}.`)}
                          >
                            Assign
                          </ActionButton>
                        )}
                        {u.assignment && (
                          <ActionButton
                            size="xs"
                            disabled={busy}
                            onClick={() =>
                              act(u, () => api.releaseTeam(u.assignment.incident_id, u.id, 'Released from troops view'), `${u.name} released.`)
                            }
                          >
                            Release{onTarget ? '' : ` (#${u.assignment.incident_id})`}
                          </ActionButton>
                        )}
                        {u.status === 'AVAILABLE' && (
                          <ActionButton
                            size="xs"
                            disabled={busy}
                            onClick={() => act(u, () => api.updateTeam(u.id, { status: 'OFF_DUTY' }), `${u.name} marked off duty.`)}
                          >
                            Off duty
                          </ActionButton>
                        )}
                        {u.status === 'OFF_DUTY' && (
                          <ActionButton
                            size="xs"
                            variant="safe"
                            disabled={busy}
                            onClick={() => act(u, () => api.updateTeam(u.id, { status: 'AVAILABLE' }), `${u.name} back on duty.`)}
                          >
                            On duty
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
        <p className="p-3 text-[10px] text-[#94A3B8] border-t border-[#E2E8F0]">
          Sample roster: agency names and base locations follow public Chennai sources (TNFRS, 108 EMRI, Greater Chennai Police, GCC, TANGEDCO,
          SDRF/NDRF); unit counts and crew sizes are illustrative, not an official deployment list.
        </p>
      </Panel>
    </div>
  );
}
