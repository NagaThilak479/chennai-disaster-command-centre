import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  MapPin,
  Radar,
  RefreshCw,
  Route,
  ShieldAlert,
  Timer,
  Users,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';
import AgentRouteMap, { CATEGORY_COLORS } from '../components/agents/AgentRouteMap';

const AGENT_ICONS = [Radar, ShieldAlert, Users, Route, Clock, Timer];
const STATUS_TONE = { OK: 'safe', DEGRADED: 'warning', FAILED: 'danger' };
const SEV_TONE = { CRITICAL: 'danger', HIGH: 'warning', MEDIUM: 'info', LOW: 'safe' };

const fmtMin = (m) => {
  if (m === null || m === undefined) return '—';
  const v = Math.round(Number(m));
  return v >= 60 ? `${Math.floor(v / 60)} h ${v % 60} min` : `${v} min`;
};

const prettyFactor = (f) => f.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

function AgentCard({ result }) {
  const Icon = AGENT_ICONS[result.step - 1] || Cpu;
  const StatusIcon = result.status === 'OK' ? CheckCircle2 : result.status === 'FAILED' ? XCircle : AlertTriangle;
  return (
    <div className="p-3 rounded-lg border border-[#E2E8F0] bg-white flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1E293B] min-w-0">
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#F1F5F9] text-[#0F766E] tabular-nums">0{result.step}</span>
          <Icon className="w-3.5 h-3.5 text-[#0F766E] shrink-0" />
          <span className="truncate">{result.agent}</span>
        </div>
        <StatusBadge tone={STATUS_TONE[result.status] || 'neutral'}>
          <StatusIcon className="w-3 h-3" />
          {result.status}
        </StatusBadge>
      </div>
      <p className="text-[11px] text-[#334155] leading-snug">{result.summary}</p>
      <div className="text-[10px] text-[#94A3B8] tabular-nums">{result.elapsed_ms} ms</div>
    </div>
  );
}

function RiskBreakdown({ risk }) {
  if (!risk) return null;
  return (
    <Panel
      title="Risk Scoring Agent — why this score"
      subtitle={risk.model}
      icon={ShieldAlert}
      actions={<StatusBadge tone={SEV_TONE[risk.severity] || 'neutral'}>{risk.severity} · {risk.risk_score}/100</StatusBadge>}
      bodyClassName="p-4 space-y-2.5"
    >
      {(risk.factors || []).map((f) => (
        <div key={f.factor} className="space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-semibold text-[#1E293B]">{prettyFactor(f.factor)}</span>
            <span className="tabular-nums text-[#475569]">
              +{f.points} / {f.max}
            </span>
          </div>
          <div className="h-1.5 rounded bg-[#F1F5F9] overflow-hidden">
            <div className="h-full bg-[#0F766E]" style={{ width: `${Math.min(100, (f.points / f.max) * 100)}%` }} />
          </div>
          <div className="text-[10.5px] text-[#64748B] leading-snug">{f.reason}</div>
        </div>
      ))}
      {risk.recommendation && (
        <div className="mt-2 p-2.5 rounded-lg bg-[#F0FDFA] border border-[#99F6E4] text-[11px] text-[#115E59]">
          {risk.recommendation}
        </div>
      )}
    </Panel>
  );
}

function IntelPanel({ intel }) {
  if (!intel) return null;
  const loc = intel.location || {};
  const rows = [
    ['Hazard', intel.hazard_label],
    ['Zone / ward', [loc.zone, loc.ward].filter(Boolean).join(' · ') || 'Outside GCC wards'],
    ['At institution', intel.at_institution ? `${intel.at_institution.name} (${intel.at_institution.category})` : '—'],
    ['Schools / colleges ≤1 km', `${intel.institutions_count_1km ?? 0} (${intel.colleges_count_1km ?? 0} colleges)`],
    [
      'Flood-prone locality',
      intel.flood_prone_nearby?.[0]
        ? `${intel.flood_prone_nearby[0].name} · ${intel.flood_prone_nearby[0].distance_km} km · flooded ${(intel.flood_prone_nearby[0].flood_event_years || []).join(', ')}`
        : 'None within 2 km',
    ],
    ['Rainfall', intel.weather ? `${intel.weather.rain_mm_hr} mm/h (${intel.weather.source})` : '—'],
    ['Nearest hospital', intel.nearest_hospitals?.[0] ? `${intel.nearest_hospitals[0].name} · ${intel.nearest_hospitals[0].distance_km} km` : '—'],
    [
      'Time context',
      intel.time
        ? `${String(intel.time.hour_ist).padStart(2, '0')}:00 IST · ${intel.time.school_hours ? 'school hours' : 'outside school hours'} · ${(intel.time.monsoon_phase || '').replace(/_/g, ' ').toLowerCase()}`
        : '—',
    ],
    ['Other reports nearby (24 h)', String(intel.nearby_reports?.count ?? 0)],
  ];
  return (
    <Panel title="Disaster Intel Agent — what is happening nearby" icon={Radar} bodyClassName="p-4 space-y-2">
      <dl className="grid grid-cols-1 gap-1.5 text-[11px]">
        {rows.map(([k, v]) => (
          <div key={k} className="flex gap-2">
            <dt className="w-40 shrink-0 text-[#64748B]">{k}</dt>
            <dd className="text-[#1E293B] font-medium">{v}</dd>
          </div>
        ))}
      </dl>
      {intel.escalation_cues?.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {intel.escalation_cues.map((c) => (
            <StatusBadge key={c} tone="danger">{c}</StatusBadge>
          ))}
        </div>
      )}
      {intel.degraded_signals?.length > 0 && (
        <p className="text-[10.5px] text-[#B45309]">Degraded: {intel.degraded_signals.join('; ')}</p>
      )}
    </Panel>
  );
}

function UnitsPanel({ plan, eta, onRelease, busy }) {
  if (!plan) return null;
  const etaById = Object.fromEntries((eta?.per_unit || []).map((e) => [e.team_id, e]));
  return (
    <Panel
      title="Planning & Troop Assignment + ETA"
      subtitle={`${plan.assigned_units?.length || 0} units · ${plan.total_personnel || 0} personnel`}
      icon={Users}
      actions={plan.mutual_aid_required ? <StatusBadge tone="danger">Mutual aid needed</StatusBadge> : null}
      bodyClassName="p-0"
    >
      <div className="overflow-x-auto">
        <table className="w-full text-[11px]">
          <thead className="bg-[#F8FAFC] text-[#64748B] text-left">
            <tr>
              <th className="px-3 py-2">Role</th>
              <th className="px-3 py-2">Unit</th>
              <th className="px-3 py-2 text-right">Crew</th>
              <th className="px-3 py-2 text-right">Road km</th>
              <th className="px-3 py-2 text-right">ETA</th>
              <th className="px-3 py-2">Arrives</th>
              <th className="px-3 py-2">By</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {(plan.assigned_units || []).map((u) => {
              const e = etaById[u.team_id] || {};
              return (
                <tr key={u.team_id} className="border-t border-[#F1F5F9]">
                  <td className="px-3 py-2 font-semibold">{u.role}</td>
                  <td className="px-3 py-2">
                    <span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{ background: CATEGORY_COLORS[u.unit_category] || '#0F766E' }} />
                    {u.name}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{u.personnel}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{e.distance_km ?? u.straight_km}</td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold">
                    {e.eta_minutes ?? '—'} min
                    {e.eta_range_minutes && (
                      <span className="block text-[10px] font-normal text-[#94A3B8]">
                        {e.eta_range_minutes[0]}–{e.eta_range_minutes[1]}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 tabular-nums">{e.arrival_ist || '—'}</td>
                  <td className="px-3 py-2">
                    <StatusBadge tone={u.assigned_by === 'AGENT' ? 'info' : 'neutral'}>{u.assigned_by || 'AGENT'}</StatusBadge>
                  </td>
                  <td className="px-3 py-2">
                    {onRelease && (
                      <ActionButton size="xs" variant="secondary" disabled={busy} onClick={() => onRelease(u)}>
                        Release
                      </ActionButton>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px] border-t border-[#E2E8F0]">
        <div>
          <div className="font-semibold text-[#1E293B] mb-1">Equipment drawn from stock</div>
          <ul className="space-y-0.5 text-[#475569]">
            {(plan.equipment || []).map((q) => (
              <li key={q.key}>
                {q.quantity} {q.unit} · {q.name}
              </li>
            ))}
            {(!plan.equipment || plan.equipment.length === 0) && <li>None needed</li>}
          </ul>
        </div>
        <div>
          <div className="font-semibold text-[#1E293B] mb-1">Action plan</div>
          <ol className="space-y-0.5 text-[#475569] list-decimal pl-4">
            {(plan.action_plan || []).map((a, i) => (
              <li key={i}>
                <span className="font-medium text-[#1E293B]">{a.phase}:</span> {a.action}
              </li>
            ))}
          </ol>
        </div>
        {plan.shortfalls?.length > 0 && (
          <div className="md:col-span-2 p-2.5 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B]">
            <div className="font-semibold mb-0.5">Shortfalls</div>
            {plan.shortfalls.map((s, i) => (
              <div key={i}>
                {typeof s === 'string'
                  ? s
                  : `${s.unit_category.replace('EQUIPMENT:', '')}: short by ${s.missing}${s.escalation ? ` — ${s.escalation}` : ''}`}
              </div>
            ))}
          </div>
        )}
        {eta?.conditions && (
          <div className="md:col-span-2 text-[10.5px] text-[#64748B]">
            ETA conditions: Chennai traffic ×{eta.conditions.traffic_factor} at {eta.conditions.hour_ist}:00 IST, rain{' '}
            {eta.conditions.rain_mm_hr} mm/h (speed ÷{eta.conditions.rain_factor}), emergency priority ×1.2. Full team on scene in ~
            {fmtMin(eta.full_team_on_scene_minutes)}.
          </div>
        )}
        {plan.roster_note && <div className="md:col-span-2 text-[10px] text-[#94A3B8]">{plan.roster_note}</div>}
      </div>
    </Panel>
  );
}

function ClearancePanel({ clr }) {
  if (!clr) return null;
  const maxPhase = Math.max(1, ...(clr.phases || []).map((p) => p.minutes || 0));
  return (
    <Panel
      title="Clearance Time Agent — when will the site be clear?"
      icon={Timer}
      actions={<StatusBadge tone="info">Confidence {clr.confidence}</StatusBadge>}
      bodyClassName="p-4 space-y-3 text-[11px]"
    >
      <div className="flex flex-wrap items-end gap-x-6 gap-y-1">
        <div>
          <div className="text-[#64748B]">Total (arrival + operations)</div>
          <div className="text-2xl font-bold text-[#0F766E] tabular-nums">{clr.human_readable}</div>
        </div>
        <div>
          <div className="text-[#64748B]">Clear by</div>
          <div className="text-sm font-semibold tabular-nums">{clr.estimated_clear_ist} IST</div>
        </div>
        <div>
          <div className="text-[#64748B]">Range</div>
          <div className="text-sm font-semibold tabular-nums">
            {fmtMin(clr.range_minutes?.[0])} – {fmtMin(clr.range_minutes?.[1])}
          </div>
        </div>
      </div>
      <div className="space-y-1.5">
        {(clr.phases || []).map((p, i) => (
          <div key={i}>
            <div className="flex justify-between">
              <span className="text-[#1E293B]">{p.phase}</span>
              <span className="tabular-nums text-[#475569]">{fmtMin(p.minutes)}</span>
            </div>
            <div className="h-1.5 rounded bg-[#F1F5F9] overflow-hidden">
              <div className="h-full bg-[#0891B2]" style={{ width: `${((p.minutes || 0) / maxPhase) * 100}%` }} />
            </div>
          </div>
        ))}
      </div>
      <div className="grid sm:grid-cols-2 gap-2">
        <div className="p-2 rounded bg-[#FFFBEB] border border-[#FDE68A]">
          <span className="font-semibold">Bottleneck:</span> {clr.bottleneck}
        </div>
        <div className="p-2 rounded bg-[#F0FDFA] border border-[#99F6E4]">
          <span className="font-semibold">What-if:</span> {clr.what_if}
        </div>
      </div>
      {clr.caveat && <p className="text-[#B45309]">{clr.caveat}</p>}
      <p className="text-[10px] text-[#94A3B8]">{clr.disclaimer}</p>
    </Panel>
  );
}

export default function SixAgentView({ incidents = [], selectedIncident, onSelectIncident, onDataChanged, showToast }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [blockedRoad, setBlockedRoad] = useState('');
  const [error, setError] = useState(null);

  const incidentId = selectedIncident?.id;
  const runs = selectedIncident?.pipeline_runs;

  const loadReport = useCallback(async () => {
    if (!incidentId) {
      setReport(null);
      return;
    }
    setLoading(true);
    try {
      setReport(await api.getAgentReport(incidentId));
      setError(null);
    } catch (e) {
      setReport(null);
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    loadReport();
  }, [loadReport, runs]);

  const run = async (options, label) => {
    if (!incidentId) return;
    setBusy(true);
    try {
      await api.coordinateIncident(incidentId, options);
      await onDataChanged?.();
      await loadReport();
      showToast?.(label, 'success');
    } catch (e) {
      showToast?.(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const release = async (unit) => {
    setBusy(true);
    try {
      await api.releaseTeam(incidentId, unit.team_id, 'Released by officer from pipeline view');
      await api.coordinateIncident(incidentId, {});
      await onDataChanged?.();
      await loadReport();
      showToast?.(`${unit.name} released; agents re-planned.`, 'success');
    } catch (e) {
      showToast?.(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const byStep = Object.fromEntries((report?.agents || []).map((a) => [a.step, a]));
  const resolved = selectedIncident?.status === 'RESOLVED';

  return (
    <div className="space-y-5">
      <Panel
        title="Six-Agent Pipeline"
        subtitle="Intel → Risk → Planning & troops → Pathway → ETA → Clearance, run by the Command Orchestrator"
        icon={Cpu}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {incidents.length > 0 && (
              <select
                aria-label="Select incident"
                value={incidentId ?? ''}
                onChange={(e) => {
                  const found = incidents.find((i) => i.id === Number(e.target.value));
                  if (found) onSelectIncident?.(found);
                }}
                className="bg-white border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs"
              >
                {incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    #{inc.id} {inc.title} ({inc.severity || 'PENDING'} · {inc.status})
                  </option>
                ))}
              </select>
            )}
            <ActionButton size="xs" variant="primary" disabled={!incidentId || busy || resolved} onClick={() => run({}, 'Six agents re-ran.')}>
              <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
              Run pipeline
            </ActionButton>
            <ActionButton
              size="xs"
              variant="secondary"
              disabled={!incidentId || busy || resolved}
              onClick={() => run({ reassign: true }, 'Agent picks dropped and units re-planned from scratch.')}
            >
              Re-plan units
            </ActionButton>
          </div>
        }
        bodyClassName="p-4 space-y-3"
      >
        {!incidentId && <p className="text-xs text-[#64748B]">No incidents yet. Run a demo scenario or verify a citizen complaint.</p>}
        {error && <p className="text-xs text-[#DC2626]">{error}</p>}
        {report && (
          <>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <StatusBadge tone={STATUS_TONE[report.overall_status] || 'neutral'}>{report.overall_status}</StatusBadge>
              <span className="font-semibold text-[#1E293B]">{report.headline}</span>
              <span className="text-[#94A3B8]">
                · trigger {report.trigger} · {report.elapsed_ms} ms · run #{selectedIncident?.pipeline_runs ?? '?'}
              </span>
              {loading && <span className="text-[#94A3B8]">refreshing…</span>}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {report.agents.map((a) => (
                <AgentCard key={a.step} result={a} />
              ))}
            </div>
            {!resolved && (
              <form
                className="flex flex-wrap items-center gap-2 pt-1"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (blockedRoad.trim()) run({ blocked_roads: [blockedRoad.trim()] }, `Re-routed around ${blockedRoad.trim()}.`);
                }}
              >
                <MapPin className="w-3.5 h-3.5 text-[#64748B]" />
                <input
                  value={blockedRoad}
                  onChange={(e) => setBlockedRoad(e.target.value)}
                  placeholder="Road reported blocked, e.g. Anna Salai"
                  className="border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs w-64"
                />
                <ActionButton size="xs" variant="warning" type="submit" disabled={busy || !blockedRoad.trim()}>
                  Re-route around it
                </ActionButton>
                {byStep[4]?.data?.blocked_roads_still_used?.length > 0 && (
                  <span className="text-[11px] text-[#B45309]">
                    No alternative for some units — still uses {byStep[4].data.blocked_roads_still_used.join(', ')}
                  </span>
                )}
              </form>
            )}
          </>
        )}
      </Panel>

      {report && (
        <>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            <IntelPanel intel={byStep[1]?.data} />
            <RiskBreakdown risk={byStep[2]?.data} />
          </div>
          <UnitsPanel plan={byStep[3]?.data} eta={byStep[5]?.data} onRelease={resolved ? null : release} busy={busy} />
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            <Panel
              title="Pathway Agent — routes on Chennai roads"
              subtitle={byStep[4]?.summary}
              icon={Route}
              bodyClassName="p-3 space-y-2"
            >
              <AgentRouteMap
                incident={selectedIncident}
                unitRoutes={byStep[4]?.data?.unit_routes || []}
                supportRoutes={byStep[4]?.data?.support_routes || []}
              />
              <ul className="text-[10.5px] text-[#64748B] space-y-0.5">
                {(byStep[4]?.data?.unit_routes || []).map((r) => (
                  <li key={r.team_id}>
                    <span className="font-medium text-[#1E293B]">{r.unit}</span>: {r.distance_km} km
                    {r.road_names?.length ? ` via ${r.road_names.slice(0, 3).join(' → ')}` : ''} ({r.method})
                  </li>
                ))}
                {(byStep[4]?.data?.support_routes || []).map((r, i) => (
                  <li key={`s${i}`}>
                    <span className="font-medium text-[#1E293B]">{r.purpose}</span> → {r.to}: {r.distance_km} km
                  </li>
                ))}
              </ul>
            </Panel>
            <ClearancePanel clr={byStep[6]?.data} />
          </div>
        </>
      )}
    </div>
  );
}
