import React, { useState, useMemo } from 'react';
import {
  Radio,
  Droplets,
  Thermometer,
  CloudRain,
  Activity,
  RefreshCw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { ActionButton, DataSourceTag, Panel, StatusBadge } from './ui/CommandPrimitives';

export default function SensorTelemetryPanel({
  sensors = [],
  disclaimer = 'SIMULATED SENSOR DATA — Software telemetry generator; not connected to physical IoT hardware.',
  wsStatus = 'disconnected',
  onSetScenario,
  onTriggerTick,
  isUpdating = false,
  defaultExpanded = false,
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  const getAlertTone = (level) => {
    switch ((level || 'NORMAL').toUpperCase()) {
      case 'CRITICAL':
        return 'danger';
      case 'WARNING':
        return 'warning';
      default:
        return 'safe';
    }
  };

  const overallAlert = useMemo(() => {
    const levels = sensors.map((s) => (s.alert_level || 'NORMAL').toUpperCase());
    if (levels.includes('CRITICAL')) return 'CRITICAL';
    if (levels.includes('WARNING')) return 'WARNING';
    return 'NORMAL';
  }, [sensors]);

  const staleCount = useMemo(
    () => sensors.filter((s) => s.connection_status === 'STALE' || s.is_stale).length,
    [sensors]
  );

  return (
    <Panel
      title="Environmental Sensor Telemetry"
      subtitle={disclaimer}
      icon={Radio}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <DataSourceTag source="SIMULATED" />
          <StatusBadge tone={getAlertTone(overallAlert)}>
            {sensors.length} Nodes • {overallAlert}
          </StatusBadge>
          {staleCount > 0 && <StatusBadge tone="warning">{staleCount} STALE</StatusBadge>}
          <span className="hidden sm:inline text-[11px] text-[#64748B]">WS:{wsStatus}</span>

          {onSetScenario && (
            <div className="flex items-center gap-0.5 bg-[#F8FAFC] p-0.5 rounded border border-[#E2E8F0]">
              {['normal', 'warning', 'critical'].map((sc) => (
                <button
                  key={sc}
                  type="button"
                  disabled={isUpdating}
                  onClick={() => onSetScenario(sc)}
                  className="px-2 py-0.5 rounded hover:bg-white text-[#1E293B] text-[11px] font-medium capitalize cursor-pointer disabled:opacity-45"
                >
                  {sc}
                </button>
              ))}
            </div>
          )}

          {onTriggerTick && (
            <ActionButton
              variant="secondary"
              size="xs"
              disabled={isUpdating}
              onClick={onTriggerTick}
              title="Trigger immediate simulated reading"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isUpdating ? 'animate-spin' : ''}`} />
            </ActionButton>
          )}

          <ActionButton variant="secondary" size="xs" onClick={() => setExpanded((p) => !p)}>
            <span>{expanded ? 'Collapse' : 'Inspect'}</span>
            {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </ActionButton>
        </div>
      }
      bodyClassName={expanded ? 'p-4' : 'p-0'}
    >
      {expanded && (
        <div>
          {sensors.length === 0 ? (
            <div className="p-4 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-xs text-[#64748B] text-center">
              Waiting for initial telemetry snapshot from WebSocket stream...
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {sensors.map((s) => (
                <div
                  key={s.sensor_id}
                  className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-2.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-[#1E293B] truncate">{s.location_name}</div>
                      <div className="text-[11px] text-[#64748B] truncate">
                        {s.sensor_id} • {s.data_source || 'SIMULATED'} • {s.connection_status || 'ONLINE'}
                      </div>
                    </div>
                    <StatusBadge tone={getAlertTone(s.alert_level)}>{s.alert_level}</StatusBadge>
                  </div>

                  {s.rate_of_change_alert && (
                    <div className="px-2 py-1 rounded bg-amber-50 border border-amber-200 text-[11px] text-[#92400E]">
                      Rapid spike: {s.rate_of_change_detail}
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2 tabular-nums text-[11px]">
                    <div className="p-2 rounded bg-white border border-[#E2E8F0] flex items-center justify-between">
                      <span className="text-[#64748B] flex items-center gap-1">
                        <CloudRain className="w-3 h-3 text-[#0F766E]" /> Rain
                      </span>
                      <strong className="text-[#1E293B]">{s.rainfall_mm_hr} mm/h</strong>
                    </div>
                    <div className="p-2 rounded bg-white border border-[#E2E8F0] flex items-center justify-between">
                      <span className="text-[#64748B] flex items-center gap-1">
                        <Droplets className="w-3 h-3 text-[#0F766E]" /> Water
                      </span>
                      <strong className="text-[#1E293B]">{s.water_level_m} m</strong>
                    </div>
                    <div className="p-2 rounded bg-white border border-[#E2E8F0] flex items-center justify-between">
                      <span className="text-[#64748B] flex items-center gap-1">
                        <Thermometer className="w-3 h-3 text-[#D97706]" /> Temp
                      </span>
                      <strong className="text-[#1E293B]">{s.temperature_c}°C</strong>
                    </div>
                    <div className="p-2 rounded bg-white border border-[#E2E8F0] flex items-center justify-between">
                      <span className="text-[#64748B] flex items-center gap-1">
                        <Activity className="w-3 h-3 text-[#15803D]" /> Soil
                      </span>
                      <strong className="text-[#1E293B]">{s.soil_moisture_pct}%</strong>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-[#64748B] pt-1.5 border-t border-[#E2E8F0] tabular-nums">
                    <span>
                      Activity: <strong className="text-[#1E293B]">{Math.round((s.incident_activity || 0) * 100)}%</strong>
                    </span>
                    <span>{s.recorded_at ? new Date(s.recorded_at).toLocaleTimeString() : '—'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}
