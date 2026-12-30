import React, { useCallback, useEffect, useState } from 'react';
import { Bug, CheckCircle2, RefreshCw, Stethoscope, Wrench, XCircle, AlertTriangle } from 'lucide-react';
import { api } from '../services/api';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const TONE = { PASS: 'safe', WARNING: 'warning', FAIL: 'danger', ERROR: 'danger', HEALTHY: 'safe' };
const ICON = { PASS: CheckCircle2, WARNING: AlertTriangle, FAIL: XCircle, ERROR: XCircle };

/** Officer debug console: system checks, agent self-test, data-integrity issues with one-click repair, error log. */
export default function DiagnosticsView({ onDataChanged, showToast }) {
  const [diag, setDiag] = useState(null);
  const [loading, setLoading] = useState(false);
  const [openTrace, setOpenTrace] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setDiag(await api.getDiagnostics());
    } catch (e) {
      showToast?.(e.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const repair = async () => {
    try {
      const res = await api.repairDiagnostics();
      showToast?.(res.count ? `Repaired ${res.count} issue(s).` : 'Nothing to repair.', res.count ? 'success' : 'info');
      await Promise.all([load(), onDataChanged?.()]);
    } catch (e) {
      showToast?.(e.message, 'error');
    }
  };

  const clearLogs = async () => {
    try {
      await api.clearDiagnosticLogs();
      await load();
    } catch (e) {
      showToast?.(e.message, 'error');
    }
  };

  const issues = diag?.integrity_issues || [];
  const fixable = issues.filter((i) => i.fixable).length;

  return (
    <div className="space-y-5">
      <Panel
        title="System Diagnostics"
        subtitle={diag ? `Generated ${new Date(diag.generated_at).toLocaleTimeString()}` : 'Checking backend, datasets and all six agents…'}
        icon={Stethoscope}
        actions={
          <div className="flex items-center gap-2">
            {diag && <StatusBadge tone={TONE[diag.overall] || 'neutral'}>{diag.overall}</StatusBadge>}
            <ActionButton size="xs" onClick={load} disabled={loading}>
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Re-run checks
            </ActionButton>
          </div>
        }
        bodyClassName="p-0"
      >
        <table className="w-full text-[11px]">
          <tbody>
            {(diag?.checks || []).map((c) => {
              const Icon = ICON[c.status] || AlertTriangle;
              return (
                <tr key={c.check} className="border-t border-[#F1F5F9] first:border-t-0">
                  <td className="px-4 py-2 w-8">
                    <Icon className={`w-4 h-4 ${c.status === 'PASS' ? 'text-[#15803D]' : c.status === 'FAIL' || c.status === 'ERROR' ? 'text-[#DC2626]' : 'text-[#D97706]'}`} />
                  </td>
                  <td className="px-2 py-2 font-semibold text-[#1E293B] w-64">{c.check}</td>
                  <td className="px-2 py-2 text-[#475569]">{c.detail}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Panel>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel
          title="Data integrity"
          subtitle="Stuck units, double bookings, negative stock, unstaffed incidents"
          icon={Wrench}
          actions={
            <ActionButton size="xs" variant="primary" disabled={fixable === 0} onClick={repair}>
              Repair {fixable > 0 ? `(${fixable})` : ''}
            </ActionButton>
          }
          bodyClassName="p-4 space-y-2 text-[11px]"
        >
          {issues.length === 0 && <p className="text-[#15803D] font-medium">No integrity issues found.</p>}
          {issues.map((i, idx) => (
            <div key={idx} className="flex items-start gap-2">
              <StatusBadge tone={TONE[i.severity] || 'warning'}>{i.code}</StatusBadge>
              <span className="text-[#334155]">
                {i.message}
                {!i.fixable && <em className="text-[#94A3B8]"> (needs officer action)</em>}
              </span>
            </div>
          ))}
        </Panel>

        <Panel title="Runtime" icon={Bug} bodyClassName="p-4 text-[11px]">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
            {Object.entries({ ...(diag?.runtime || {}), ...(diag?.counts || {}) }).map(([k, v]) => (
              <React.Fragment key={k}>
                <dt className="text-[#64748B]">{k.replace(/_/g, ' ')}</dt>
                <dd className="font-medium text-[#1E293B] truncate">{String(v)}</dd>
              </React.Fragment>
            ))}
          </dl>
        </Panel>
      </div>

      <Panel
        title="Recent agent failures & backend errors"
        subtitle="Each agent failure is isolated — the pipeline continues and marks that step FAILED"
        icon={Bug}
        actions={
          <ActionButton size="xs" onClick={clearLogs}>
            Clear
          </ActionButton>
        }
        bodyClassName="p-4 space-y-2 text-[11px]"
      >
        {(diag?.recent_agent_failures || []).length === 0 && (diag?.recent_log_errors || []).length === 0 && (
          <p className="text-[#15803D] font-medium">No failures or warnings recorded since start-up.</p>
        )}
        {(diag?.recent_agent_failures || []).map((f, i) => (
          <div key={`f${i}`} className="p-2.5 rounded-lg bg-[#FEF2F2] border border-[#FECACA]">
            <div className="flex justify-between gap-2">
              <span className="font-semibold text-[#991B1B]">
                {f.agent}: {f.error}
              </span>
              <button type="button" className="text-[#991B1B] underline cursor-pointer" onClick={() => setOpenTrace(openTrace === i ? null : i)}>
                {openTrace === i ? 'hide' : 'traceback'}
              </button>
            </div>
            <div className="text-[10px] text-[#B91C1C]">{new Date(f.at).toLocaleString()}</div>
            {openTrace === i && <pre className="mt-2 text-[10px] whitespace-pre-wrap text-[#7F1D1D]">{f.traceback}</pre>}
          </div>
        ))}
        {(diag?.recent_log_errors || []).map((l, i) => (
          <div key={`l${i}`} className="flex gap-2">
            <StatusBadge tone={l.level === 'ERROR' || l.level === 'CRITICAL' ? 'danger' : 'warning'}>{l.level}</StatusBadge>
            <span className="text-[#94A3B8] tabular-nums shrink-0">{new Date(l.at).toLocaleTimeString()}</span>
            <span className="text-[#334155] break-all">
              [{l.logger}] {l.message}
            </span>
          </div>
        ))}
      </Panel>
    </div>
  );
}
