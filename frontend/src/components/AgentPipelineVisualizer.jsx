import React, { useState } from 'react';
import {
  Cpu,
  Radar,
  Users,
  Timer,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  ShieldCheck,
  MapPin,
  Activity,
  CheckCircle2,
  Clock,
} from 'lucide-react';
import { ActionButton, Panel, StatusBadge } from './ui/CommandPrimitives';

export default function AgentPipelineVisualizer({
  events = [],
  status = 'REPORTED',
  isRunning = false,
  defaultShowLogs = false,
}) {
  const [showLogs, setShowLogs] = useState(defaultShowLogs);

  const agents = [
    { num: 1, name: 'Disaster Intel', match: 'Disaster Intel Agent', icon: Radar,
      desc: 'Hazard, zone/ward, nearby schools, flood-prone areas, rain gauges.' },
    { num: 2, name: 'Risk Scoring', match: 'Risk Scoring Agent', icon: ShieldCheck,
      desc: 'Transparent 0–100 score from 8 Chennai factors.' },
    { num: 3, name: 'Planning & Troops', match: 'Planning & Troop Assignment Agent', icon: Users,
      desc: 'Picks nearest TNFRS / 108 / GCP / GCC / SDRF units and kit.' },
    { num: 4, name: 'Pathway', match: 'Pathway Agent', icon: MapPin,
      desc: 'A* on the Chennai OSM road graph, avoiding blocked roads.' },
    { num: 5, name: 'ETA', match: 'ETA Agent', icon: Clock,
      desc: 'Road-class speeds × Chennai traffic hour × rain.' },
    { num: 6, name: 'Clearance Time', match: 'Clearance Time Agent', icon: Timer,
      desc: 'Workload ÷ deployed capacity → time to clear site.' },
  ];

  const getLatestAgentEvent = (match) => {
    const matching = events.filter((ev) => (ev.agent_name || '').includes(match));
    return matching.length > 0 ? matching[matching.length - 1] : null;
  };

  return (
    <Panel
      title="Six-Agent Chennai Response Pipeline"
      subtitle={`Lifecycle State: ${status}`}
      icon={Cpu}
      actions={
        <div className="flex items-center gap-2">
          <StatusBadge tone={isRunning ? 'warning' : 'info'}>
            {isRunning ? 'EXECUTING' : '6 AGENTS'}
          </StatusBadge>
          {events.length > 0 && (
            <ActionButton
              variant="secondary"
              size="xs"
              onClick={() => setShowLogs((prev) => !prev)}
            >
              <span>Log ({events.length})</span>
              {showLogs ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </ActionButton>
          )}
        </div>
      }
      bodyClassName="p-4 space-y-3"
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        {agents.map((ag, i) => {
          const Icon = ag.icon;
          const latestEvent = getLatestAgentEvent(ag.match);
          const executed = Boolean(latestEvent);

          return (
            <div
              key={ag.num}
              className={`p-3 rounded-lg border flex flex-col justify-between gap-2.5 ${
                executed
                  ? 'bg-teal-50 border-teal-200'
                  : 'bg-[#F8FAFC] border-[#E2E8F0]'
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-white text-[#0F766E] border border-[#E2E8F0] tabular-nums">
                    0{ag.num}
                  </span>
                  {executed ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#15803D]" />
                  ) : (
                    <Clock className="w-3.5 h-3.5 text-[#64748B]" />
                  )}
                </div>

                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1E293B]">
                  <Icon className="w-3.5 h-3.5 text-[#0F766E] shrink-0" />
                  <span className="truncate">{ag.name}</span>
                </div>

                <p className="text-[11px] text-[#64748B] leading-snug line-clamp-2">
                  {latestEvent ? latestEvent.message : ag.desc}
                </p>
              </div>

              <div className="pt-2 border-t border-[#E2E8F0] flex items-center justify-between text-[10px]">
                <span className={executed ? 'text-[#15803D] font-medium truncate' : 'text-[#64748B]'}>
                  {executed ? latestEvent.title : 'Standby'}
                </span>
                {i < agents.length - 1 && (
                  <ChevronRight className="hidden lg:block w-3 h-3 text-[#64748B] shrink-0" />
                )}
              </div>
            </div>
          );
        })}
      </div>

      {showLogs && events.length > 0 && (
        <div className="pt-3 border-t border-[#E2E8F0] space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-[#0F766E]" />
            Persisted Agent Execution Timeline
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
            {[...events].reverse().map((ev, i) => (
              <div
                key={ev.id || i}
                className="p-2 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex items-start gap-2 text-xs"
              >
                <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-teal-50 text-[#0F766E] border border-teal-200 shrink-0">
                  {ev.agent_name}
                </span>
                <span className="text-[#1E293B] flex-1 leading-relaxed">{ev.message}</span>
                <span className="text-[10px] text-[#64748B] tabular-nums shrink-0">
                  {ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : ''}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
}
