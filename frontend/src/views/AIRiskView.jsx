import React, { useEffect, useState } from 'react';
import { CloudRain, History, ShieldAlert } from 'lucide-react';
import { api } from '../services/api';
import { DataSourceTag, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const SEV_TONE = { CRITICAL: 'danger', HIGH: 'warning', MEDIUM: 'info', LOW: 'safe' };
const MONTHS = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Risk Scoring Agent output for one incident + Chennai disaster history + live environmental feeds. */
export default function AIRiskView({ incidents = [], selectedIncident = null, onSelectIncident, externalContext = null }) {
  const weather = externalContext?.weather;
  const flood = externalContext?.flood;
  const elevation = externalContext?.elevation;
  const seismic = externalContext?.seismic;
  const [report, setReport] = useState(null);
  const incidentId = selectedIncident?.id;
  const runs = selectedIncident?.pipeline_runs;

  useEffect(() => {
    let live = true;
    if (!incidentId) {
      setReport(null);
      return undefined;
    }
    api
      .getAgentReport(incidentId)
      .then((r) => live && setReport(r))
      .catch(() => live && setReport(null));
    return () => {
      live = false;
    };
  }, [incidentId, runs]);

  const intel = report?.agents?.find((a) => a.step === 1)?.data;
  const risk = report?.agents?.find((a) => a.step === 2)?.data;
  const history = intel?.history;

  return (
    <div className="space-y-5">
      <Panel
        title="Disaster Risk Analysis"
        subtitle="Transparent Chennai risk model: every point is explained, no black-box score"
        icon={ShieldAlert}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {incidents.length > 0 && onSelectIncident && (
              <select
                aria-label="Select incident for risk analysis"
                value={incidentId ?? ''}
                onChange={(e) => {
                  const found = incidents.find((i) => i.id === Number(e.target.value));
                  if (found) onSelectIncident(found);
                }}
                className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B]"
              >
                {incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    #{inc.id} {inc.title} ({inc.severity || 'PENDING'})
                  </option>
                ))}
              </select>
            )}
            {risk && (
              <StatusBadge tone={SEV_TONE[risk.severity] || 'neutral'}>
                {risk.severity} · {risk.risk_score}/100
              </StatusBadge>
            )}
          </div>
        }
        bodyClassName="p-4 space-y-3 text-xs"
      >
        {!risk && <p className="text-[#64748B]">Select an incident that has been through the six-agent pipeline.</p>}
        {risk && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2.5">
              {risk.factors.map((f) => (
                <div key={f.factor}>
                  <div className="flex justify-between text-[11px]">
                    <span className="font-semibold text-[#1E293B]">{f.factor.replace(/_/g, ' ')}</span>
                    <span className="tabular-nums text-[#475569]">
                      +{f.points} / {f.max}
                    </span>
                  </div>
                  <div className="h-1.5 rounded bg-[#F1F5F9] overflow-hidden my-0.5">
                    <div className="h-full bg-[#0F766E]" style={{ width: `${Math.min(100, (f.points / f.max) * 100)}%` }} />
                  </div>
                  <div className="text-[10.5px] text-[#64748B]">{f.reason}</div>
                </div>
              ))}
            </div>
            <div className="p-2.5 rounded-lg bg-[#F0FDFA] border border-[#99F6E4] text-[#115E59]">
              <span className="font-semibold">Recommended:</span> {risk.recommendation}
            </div>
            <p className="text-[10px] text-[#94A3B8]">
              Severity bands: ≥80 CRITICAL · ≥60 HIGH · ≥35 MEDIUM · otherwise LOW. Model: {risk.model}.
            </p>
          </>
        )}
      </Panel>

      {history && (
        <Panel
          title="Chennai disaster history for this hazard"
          subtitle="EM-DAT India records mentioning Chennai / metro districts + curated recent events (Vardah 2016, Michaung 2023, Fengal 2024 …)"
          icon={History}
          bodyClassName="p-4 space-y-2 text-xs"
        >
          <div className="flex flex-wrap gap-4 tabular-nums">
            <span>
              <strong>{history.matching_events}</strong> similar events
            </span>
            <span>
              <strong>{history.direct_chennai_events}</strong> directly in Chennai
            </span>
            <span>
              <strong>{history.events_in_same_month}</strong> in this month
            </span>
            {history.peak_months?.length > 0 && <span>Peak months: {history.peak_months.map((m) => MONTHS[m]).join(', ')}</span>}
          </div>
          <ul className="space-y-0.5 text-[#475569]">
            {(history.notable_events || []).map((e, i) => (
              <li key={i}>
                <span className="font-semibold text-[#1E293B]">
                  {MONTHS[Number(e.month)] || ''} {e.year}
                </span>{' '}
                — {e.name}
                {e.deaths ? ` · ${Number(e.deaths).toLocaleString()} deaths` : ''}
                {e.affected ? ` · ${Number(e.affected).toLocaleString()} affected` : ''}
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Panel
        title="Environmental & Geophysical Baseline"
        subtitle="Open-Meteo weather/flood/elevation and USGS seismic feeds"
        icon={CloudRain}
        bodyClassName="p-4 grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs tabular-nums"
      >
        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
          <div className="flex items-center justify-between text-[#64748B]">
            <span>Weather</span>
            <DataSourceTag source={weather?.data_status || 'UNAVAILABLE'} />
          </div>
          <div className="font-semibold text-[#1E293B]">
            {weather?.temperature_c !== undefined && weather?.temperature_c !== null
              ? `${weather.temperature_c}°C • ${weather.rain_mm ?? 0} mm`
              : 'Unavailable'}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
          <div className="flex items-center justify-between text-[#64748B]">
            <span>River Discharge</span>
            <DataSourceTag source={flood?.data_status || 'UNAVAILABLE'} />
          </div>
          <div className="font-semibold text-[#1E293B]">
            {flood?.forecast_3d_max_discharge_m3s !== undefined && flood?.forecast_3d_max_discharge_m3s !== null
              ? `${flood.forecast_3d_max_discharge_m3s} m³/s`
              : 'Unavailable'}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
          <div className="flex items-center justify-between text-[#64748B]">
            <span>Elevation</span>
            <DataSourceTag source={elevation?.data_status || 'UNAVAILABLE'} />
          </div>
          <div className="font-semibold text-[#1E293B]">
            {elevation?.elevation_m !== undefined && elevation?.elevation_m !== null
              ? `${elevation.elevation_m} m`
              : 'Unavailable'}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
          <div className="flex items-center justify-between text-[#64748B]">
            <span>USGS M4+ (500km)</span>
            <DataSourceTag source={seismic?.data_status || 'UNAVAILABLE'} />
          </div>
          <div className="font-semibold text-[#1E293B]">
            {seismic?.recent_m4_count !== undefined ? `${seismic.recent_m4_count} events` : 'Unavailable'}
          </div>
        </div>
      </Panel>
    </div>
  );
}
