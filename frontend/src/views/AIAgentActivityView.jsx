import React, { useState } from 'react';
import { Cpu, CheckCircle2, Clock, Play, ChevronDown, ChevronUp } from 'lucide-react';
import ActionPanel from '../components/ActionPanel';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const AGENT_TASKS = [
  { key: 'Incident Understanding', label: 'Incident Validation & Context' },
  { key: 'Risk Assessment', label: 'AI Risk & Hazard Scoring' },
  { key: 'Resource Allocation', label: 'Team & Equipment Assignment' },
  { key: 'Navigation Agent', label: 'Approach & Safe Route Check' },
  { key: 'Response Coordination', label: 'Unified Officer Directive' },
];

export default function AIAgentActivityView({
  incidents = [],
  selectedIncident = null,
  onSelectIncident,
  onRunCoordination,
  isRunning = false,
}) {
  const [showLogs, setShowLogs] = useState(false);
  const events = selectedIncident?.events || [];

  const getLatestEvent = (match) => {
    const matched = events.filter((ev) => (ev.agent_name || '').includes(match));
    return matched.length > 0 ? matched[matched.length - 1] : null;
  };

  return (
    <div className="space-y-5">
      <Panel
        title="AI Agent Activity & Coordination Summary"
        subtitle={
          selectedIncident
            ? `Incident #${selectedIncident.id} (${selectedIncident.disaster_type}) • Status: ${selectedIncident.status}`
            : 'Select an incident to inspect AI assessment and response orders'
        }
        icon={Cpu}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {incidents.length > 0 && onSelectIncident && (
              <select
                aria-label="Select incident for AI activity"
                value={selectedIncident?.id ?? ''}
                onChange={(e) => {
                  const found = incidents.find((i) => i.id === Number(e.target.value));
                  if (found) onSelectIncident(found);
                }}
                className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B]"
              >
                {incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    #{inc.id} {inc.disaster_type}
                  </option>
                ))}
              </select>
            )}
            {selectedIncident && onRunCoordination && (
              <ActionButton
                variant="primary"
                size="xs"
                disabled={isRunning}
                onClick={() => onRunCoordination(selectedIncident.id)}
              >
                <Play className="w-3.5 h-3.5" />
                <span>{isRunning ? 'Running...' : 'Run AI Coordination'}</span>
              </ActionButton>
            )}
          </div>
        }
        bodyClassName="p-0"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2.5 px-4">Automated Check</th>
                <th className="py-2.5 px-4">Execution Status</th>
                <th className="py-2.5 px-4">Latest Summary</th>
                <th className="py-2.5 px-4">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {AGENT_TASKS.map((task) => {
                const latest = getLatestEvent(task.key);
                return (
                  <tr key={task.key} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4 font-semibold text-[#1E293B]">{task.label}</td>
                    <td className="py-3 px-4">
                      {latest ? (
                        <StatusBadge tone="safe">
                          <CheckCircle2 className="w-3 h-3 mr-1 inline" />
                          Completed
                        </StatusBadge>
                      ) : (
                        <StatusBadge tone="neutral">
                          <Clock className="w-3 h-3 mr-1 inline" />
                          Standby
                        </StatusBadge>
                      )}
                    </td>
                    <td className="py-3 px-4 text-[#64748B]">
                      {latest ? latest.message : 'Waiting for coordination run.'}
                    </td>
                    <td className="py-3 px-4 text-[11px] text-[#64748B] tabular-nums">
                      {latest?.timestamp ? new Date(latest.timestamp).toLocaleTimeString() : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {events.length > 0 && (
          <div className="px-4 py-3 border-t border-[#E2E8F0] bg-[#F8FAFC] space-y-2">
            <button
              type="button"
              onClick={() => setShowLogs((p) => !p)}
              className="text-xs font-semibold text-[#0F766E] inline-flex items-center gap-1 cursor-pointer"
            >
              <span>{showLogs ? 'Hide Detailed Execution Log' : `Show Detailed Execution Log (${events.length})`}</span>
              {showLogs ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>

            {showLogs && (
              <div className="space-y-1.5 max-h-56 overflow-y-auto pt-1">
                {[...events].reverse().map((ev, i) => (
                  <div
                    key={ev.id || i}
                    className="p-2.5 rounded-lg bg-[#FFFFFF] border border-[#E2E8F0] flex items-start justify-between gap-2 text-xs"
                  >
                    <div className="space-y-0.5">
                      <span className="font-semibold text-[#1E293B]">{ev.agent_name}</span>
                      <p className="text-[#64748B]">{ev.message}</p>
                    </div>
                    <span className="text-[10px] text-[#64748B] tabular-nums shrink-0">
                      {ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : ''}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Panel>

      <ActionPanel incident={selectedIncident} />
    </div>
  );
}
