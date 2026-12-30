import React, { useState } from 'react';
import {
  Activity,
  RotateCcw,
  ShieldAlert,
  Flame,
  Users,
  AlertTriangle,
  Radio,
  Zap,
  MapPin,
  Wrench,
} from 'lucide-react';
import SensorTelemetryPanel from '../components/SensorTelemetryPanel';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

export default function SimulationView({
  selectedIncident = null,
  sensors = [],
  sensorDisclaimer,
  wsStatus = 'disconnected',
  isBlocked = false,
  isSimulating = false,
  isDemoRunning = false,
  demoScenarios = [],
  onStartDemo,
  onRunSimulation,
  onSetSensorScenario,
  onTriggerSensorTick,
  onNavigate,
}) {
  const [scenario, setScenario] = useState('saidapet_school_flood');
  const triggerIncidentSim = (condition) => {
    if (!selectedIncident || !onRunSimulation) return;
    onRunSimulation(selectedIncident.id, condition);
  };

  return (
    <div className="space-y-5">
      {isBlocked && (
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2.5 text-[#1E293B]">
            <AlertTriangle className="w-4 h-4 text-[#D97706] shrink-0" />
            <div>
              <div className="font-semibold">Simulated Corridor Blockage Adaptation Active</div>
              <div className="text-[11px] text-[#64748B]">
                Detour corridor computed for Incident #{selectedIncident?.id}. Inspect path changes on Live CORS Map.
              </div>
            </div>
          </div>
          {selectedIncident && onRunSimulation && (
            <ActionButton
              variant="safe"
              size="xs"
              disabled={isSimulating}
              onClick={() => triggerIncidentSim('clear_blockage')}
            >
              Clear Blockage
            </ActionButton>
          )}
        </div>
      )}

      <Panel
        title="Disaster & Egress Scenario Simulation"
        subtitle={
          selectedIncident
            ? `Stress-testing route & hazard escalation on #${selectedIncident.id} ${selectedIncident.disaster_type}`
            : 'Select an incident or launch the backend demo scenario to test route detours and hazard escalation'
        }
        icon={Activity}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone="warning">Simulation Sandbox</StatusBadge>
            {onNavigate && (
              <ActionButton variant="secondary" size="xs" onClick={() => onNavigate('map')}>
                <MapPin className="w-3.5 h-3.5 text-[#0F766E]" />
                <span>Open Live Map</span>
              </ActionButton>
            )}
            {onStartDemo && demoScenarios.length > 0 && (
              <select
                aria-label="Demo scenario"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
                className="bg-white border border-[#E2E8F0] rounded-lg px-2 py-1 text-xs"
              >
                {demoScenarios.map((d) => (
                  <option key={d.key} value={d.key}>
                    {d.title}
                  </option>
                ))}
              </select>
            )}
            {onStartDemo && (
              <ActionButton
                variant="primary"
                size="xs"
                disabled={isDemoRunning}
                onClick={() => onStartDemo(scenario)}
              >
                <Zap className={`w-3.5 h-3.5 ${isDemoRunning ? 'animate-spin' : ''}`} />
                <span>{isDemoRunning ? 'Running six agents…' : 'Run Chennai demo'}</span>
              </ActionButton>
            )}
            {selectedIncident && (
              <ActionButton
                variant="secondary"
                size="xs"
                disabled={isSimulating}
                onClick={() => triggerIncidentSim('clear_blockage')}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset Blockage</span>
              </ActionButton>
            )}
          </div>
        }
        bodyClassName="p-4 space-y-3"
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <button
            type="button"
            disabled={!selectedIncident || isSimulating}
            onClick={() => triggerIncidentSim(isBlocked ? 'clear_blockage' : 'road_blockage')}
            className="p-3.5 rounded-lg bg-[#F8FAFC] hover:bg-amber-50 border border-[#E2E8F0] hover:border-amber-300 text-left space-y-1 cursor-pointer disabled:opacity-40 transition-colors"
          >
            <div className="font-semibold text-[#D97706] flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4" />
              {isBlocked ? 'Clear Road Blockage' : 'Simulate Road Blockage'}
            </div>
            <div className="text-[11px] text-[#64748B]">
              Blocks the main road of the primary route; Pathway agent re-routes every unit
            </div>
          </button>

          <button
            type="button"
            disabled={!selectedIncident || isSimulating}
            onClick={() => triggerIncidentSim('fire_spread')}
            className="p-3.5 rounded-lg bg-[#F8FAFC] hover:bg-red-50 border border-[#E2E8F0] hover:border-red-300 text-left space-y-1 cursor-pointer disabled:opacity-40 transition-colors"
          >
            <div className="font-semibold text-[#DC2626] flex items-center gap-1.5">
              <Flame className="w-4 h-4" />
              Escalate Hazard Spread
            </div>
            <div className="text-[11px] text-[#64748B]">
              +50% people affected; risk is re-scored and more units are planned
            </div>
          </button>

          <button
            type="button"
            disabled={!selectedIncident || isSimulating}
            onClick={() => triggerIncidentSim('trapped_people')}
            className="p-3.5 rounded-lg bg-[#F8FAFC] hover:bg-amber-50 border border-[#E2E8F0] hover:border-amber-300 text-left space-y-1 cursor-pointer disabled:opacity-40 transition-colors"
          >
            <div className="font-semibold text-[#D97706] flex items-center gap-1.5">
              <Users className="w-4 h-4" />
              Report People Trapped
            </div>
            <div className="text-[11px] text-[#64748B]">
              Escalation cue raises risk; rescue teams (SDRF/NDRF/TNFRS) added
            </div>
          </button>

          <button
            type="button"
            disabled={!selectedIncident || isSimulating}
            onClick={() => triggerIncidentSim('resource_outage')}
            className="p-3.5 rounded-lg bg-[#F8FAFC] hover:bg-slate-100 border border-[#E2E8F0] hover:border-slate-300 text-left space-y-1 cursor-pointer disabled:opacity-40 transition-colors"
          >
            <div className="font-semibold text-[#334155] flex items-center gap-1.5">
              <Wrench className="w-4 h-4" />
              Primary Unit Breaks Down
            </div>
            <div className="text-[11px] text-[#64748B]">
              Primary unit goes OFF_DUTY; Planning agent finds the next-nearest replacement
            </div>
          </button>

          <button
            type="button"
            disabled={isSimulating}
            onClick={() => onSetSensorScenario && onSetSensorScenario('critical')}
            className="p-3.5 rounded-lg bg-[#F8FAFC] hover:bg-teal-50 border border-[#E2E8F0] hover:border-teal-300 text-left space-y-1 cursor-pointer disabled:opacity-40 transition-colors"
          >
            <div className="font-semibold text-[#0F766E] flex items-center gap-1.5">
              <Radio className="w-4 h-4" />
              Heavy Rain on Chennai Gauges
            </div>
            <div className="text-[11px] text-[#64748B]">
              Adyar, Cooum, Velachery & Pallikaranai gauges go CRITICAL; agents re-plan nearby incidents
            </div>
          </button>
        </div>

        {!selectedIncident && (
          <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] text-[#64748B] flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#D97706]" />
            Select or report an incident (or run a Chennai demo) to test escalation scenarios.
          </div>
        )}
      </Panel>

      <SensorTelemetryPanel
        sensors={sensors}
        disclaimer={sensorDisclaimer}
        wsStatus={wsStatus}
        onSetScenario={onSetSensorScenario}
        onTriggerTick={onTriggerSensorTick}
        isUpdating={isSimulating}
        defaultExpanded={true}
      />
    </div>
  );
}
