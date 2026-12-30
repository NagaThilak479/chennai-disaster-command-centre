import React from 'react';
import { Clock, ShieldCheck, Timer, Truck } from 'lucide-react';

const SEV_STYLE = {
  CRITICAL: 'bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/30',
  HIGH: 'bg-[#D97706]/10 text-[#B45309] border-[#D97706]/30',
  MEDIUM: 'bg-[#0F766E]/10 text-[#0F766E] border-[#0F766E]/30',
  LOW: 'bg-[#15803D]/10 text-[#15803D] border-[#15803D]/30',
};

const fmtMin = (m) => {
  if (m === null || m === undefined) return '—';
  const v = Math.round(Number(m));
  return v >= 60 ? `${Math.floor(v / 60)} h ${v % 60} min` : `${v} min`;
};

const fmtTime = (iso) => {
  if (!iso) return null;
  try {
    return new Date(iso).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', day: 'numeric', month: 'short' });
  } catch {
    return null;
  }
};

/** Citizen-safe view of what the six agents planned: which agencies are coming, when, and when the site should be clear. */
export default function CitizenResponseSummary({ summary }) {
  if (!summary) return null;
  const resolved = summary.incident_status === 'RESOLVED';
  return (
    <div className="p-4 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] space-y-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-bold text-[#0F766E] uppercase flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4" /> Chennai response plan
        </div>
        {summary.severity && (
          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${SEV_STYLE[summary.severity] || ''}`}>
            {summary.severity} priority
          </span>
        )}
      </div>

      {!resolved && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div className="p-3 rounded-lg bg-white border border-[#E2E8F0]">
            <div className="text-[11px] text-[#64748B] flex items-center gap-1">
              <Clock className="w-3.5 h-3.5" /> First help arrives in
            </div>
            <div className="text-lg font-bold text-[#1E293B] tabular-nums">{fmtMin(summary.eta_minutes)}</div>
            {fmtTime(summary.estimated_arrival_at) && <div className="text-[11px] text-[#64748B]">around {fmtTime(summary.estimated_arrival_at)}</div>}
          </div>
          <div className="p-3 rounded-lg bg-white border border-[#E2E8F0]">
            <div className="text-[11px] text-[#64748B] flex items-center gap-1">
              <Timer className="w-3.5 h-3.5" /> Expected to be cleared in
            </div>
            <div className="text-lg font-bold text-[#1E293B] tabular-nums">{fmtMin(summary.clearance_minutes)}</div>
            {fmtTime(summary.estimated_clear_at) && <div className="text-[11px] text-[#64748B]">by {fmtTime(summary.estimated_clear_at)}</div>}
          </div>
          <div className="p-3 rounded-lg bg-white border border-[#E2E8F0]">
            <div className="text-[11px] text-[#64748B] flex items-center gap-1">
              <Truck className="w-3.5 h-3.5" /> Responders
            </div>
            <div className="text-lg font-bold text-[#1E293B] tabular-nums">
              {summary.units?.length || 0} units
              <span className="text-xs font-medium text-[#64748B]"> · {summary.total_personnel || 0} people</span>
            </div>
          </div>
        </div>
      )}

      {summary.units?.length > 0 && !resolved && (
        <ul className="divide-y divide-[#E2E8F0] rounded-lg border border-[#E2E8F0] bg-white text-xs">
          {summary.units.map((u, i) => (
            <li key={i} className="px-3 py-2 flex items-center justify-between gap-2">
              <span>
                <span className="font-semibold text-[#1E293B]">{u.agency}</span>
                <span className="text-[#64748B]"> · {u.status.replace('_', ' ').toLowerCase()}</span>
              </span>
              <span className="tabular-nums text-[#475569]">{u.eta_minutes != null ? `~${u.eta_minutes} min` : ''}</span>
            </li>
          ))}
        </ul>
      )}

      {summary.advice && (
        <div className="p-3 rounded-lg bg-[#FFFBEB] border border-[#FDE68A] text-[13px] text-[#78350F]">
          <span className="font-bold">What you should do now: </span>
          {summary.advice}
        </div>
      )}
      <p className="text-[10.5px] text-[#94A3B8]">
        Times are planning estimates from Chennai traffic and rain conditions and may change. In immediate danger call 112 (fire 101,
        ambulance 108, police 100, GCC 1913).
      </p>
    </div>
  );
}
