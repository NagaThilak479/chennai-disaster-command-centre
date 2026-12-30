import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Clock,
  Eye,
  Inbox,
  MapPin,
  Navigation,
  RefreshCw,
  Satellite,
  ShieldCheck,
  Siren,
  FlaskConical,
  RotateCcw,
} from 'lucide-react';
import {
  ActionButton,
  DataSourceTag,
  MetricTile,
  Panel,
  StatusBadge,
} from '../components/ui/CommandPrimitives';

const ONGOING_TRACK_STATES = new Set(['DISPATCHED', 'EN_ROUTE', 'APPROACHING', 'ARRIVED']);

export default function DashboardView({
  viewMode = 'overview', // 'overview' | 'emergencies' | 'activity'
  officer = null,
  backendOnline = false,
  wsStatus = 'disconnected',
  incidents = [],
  complaints = [],
  satelliteAlerts = [],
  satelliteAlertCounts = {},
  sensors = [],
  positioningStatus = null,
  earlyWarning = null,
  onViewComplaint,
  onTrackComplaint,
  onNavigate,
  onRunCoordination,
  onMarkResolved,
  onScanSatelliteAlerts,
  onVerifySatelliteAlert,
  onInspectSatelliteAlert,
  onInspectDemoIncident,
  onAcknowledgeDemoIncident,
  onResetDemo,
}) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const realIncidents = useMemo(
    () => incidents.filter((inc) => !inc.is_simulated && inc.record_origin !== 'simulated_detection'),
    [incidents]
  );

  const demoAlerts = useMemo(
    () =>
      incidents.filter(
        (inc) =>
          Boolean(inc.is_simulated || inc.record_origin === 'simulated_detection') &&
          inc.status !== 'RESOLVED'
      ),
    [incidents]
  );

  const activeIncidents = useMemo(
    () => realIncidents.filter((inc) => inc.status !== 'RESOLVED'),
    [realIncidents]
  );

  const resolvedIncidents = useMemo(
    () =>
      incidents
        .filter((inc) => inc.status === 'RESOLVED')
        .sort(
          (a, b) =>
            new Date(b.resolved_at || b.updated_at || b.created_at || 0) -
            new Date(a.resolved_at || a.updated_at || a.created_at || 0)
        ),
    [incidents]
  );

  const pendingComplaints = useMemo(
    () => complaints.filter((c) => c.status === 'SUBMITTED' || c.status === 'UNDER_REVIEW'),
    [complaints]
  );

  const verifiedCount = useMemo(
    () =>
      complaints.filter(
        (c) =>
          c.status === 'VERIFIED' ||
          c.status === 'RESPONSE_DISPATCHED' ||
          Boolean(c.linked_incident_id)
      ).length,
    [complaints]
  );

  const ongoingResponses = useMemo(
    () =>
      complaints.filter(
        (c) => c.response_track && ONGOING_TRACK_STATES.has(c.response_track.response_status)
      ),
    [complaints]
  );

  const recentComplaints = useMemo(
    () =>
      [...complaints]
        .sort((a, b) => new Date(b.submitted_at || 0) - new Date(a.submitted_at || 0))
        .slice(0, 6),
    [complaints]
  );

  const criticalAlerts = useMemo(() => {
    const list = [];
    activeIncidents
      .filter((i) => i.severity === 'CRITICAL' || i.severity === 'HIGH')
      .forEach((i) => {
        list.push({
          id: `inc-${i.id}`,
          title: `#${i.id} ${i.disaster_type} — ${i.severity}`,
          detail: `${i.location} • ${i.people_affected || 0} people affected`,
          tone: i.severity === 'CRITICAL' ? 'danger' : 'warning',
          actionLabel: 'Manage Incident',
          onAction: () => onNavigate?.('incidents'),
        });
      });

    if (earlyWarning && (earlyWarning.warning_level === 'CRITICAL' || earlyWarning.warning_level === 'WARNING')) {
      list.push({
        id: 'ew-active',
        title: `Early Warning: ${earlyWarning.warning_level}`,
        detail: earlyWarning.recommended_action || earlyWarning.reason || 'Elevated campus hazard warning.',
        tone: earlyWarning.warning_level === 'CRITICAL' ? 'danger' : 'warning',
        actionLabel: 'View Risk Analysis',
        onAction: () => onNavigate?.('risk'),
      });
    }

    sensors
      .filter((s) => s.alert_level === 'CRITICAL' || s.alert_level === 'WARNING')
      .slice(0, 2)
      .forEach((s) => {
        list.push({
          id: `sen-${s.sensor_id}`,
          title: `${s.location_name}: ${s.alert_level} (SIMULATED)`,
          detail: `Rain ${s.rainfall_mm_hr} mm/h • Water ${s.water_level_m} m`,
          tone: s.alert_level === 'CRITICAL' ? 'danger' : 'warning',
          actionLabel: 'Simulation Panel',
          onAction: () => onNavigate?.('simulation'),
        });
      });

    return list;
  }, [activeIncidents, earlyWarning, sensors, onNavigate]);

  const activityFeed = useMemo(() => {
    const items = [];
    complaints.slice(0, 8).forEach((c) => {
      const latestHistory =
        Array.isArray(c.status_history) && c.status_history.length > 0
          ? c.status_history[c.status_history.length - 1]
          : null;
      items.push({
        id: `cmp-${c.complaint_ref}`,
        time: latestHistory?.created_at || c.updated_at || c.submitted_at,
        badge: c.status,
        tone:
          c.status === 'RESOLVED'
            ? 'safe'
            : c.status === 'REJECTED'
              ? 'danger'
              : c.status === 'SUBMITTED'
                ? 'warning'
                : 'info',
        title: `${c.complaint_ref} • ${c.disaster_category}`,
        detail: latestHistory?.note || c.location_label,
      });
    });
    incidents.slice(0, 8).forEach((inc) => {
      (inc.events || []).slice(-3).forEach((ev) => {
        items.push({
          id: `ev-${inc.id}-${ev.id}`,
          time: ev.timestamp,
          badge: ev.agent_name || 'SYSTEM',
          tone: ev.severity === 'CRITICAL' ? 'danger' : ev.severity === 'WARNING' ? 'warning' : 'info',
          title: `Incident #${inc.id}: ${ev.title}`,
          detail: ev.message,
        });
      });
    });
    return items.sort((a, b) => new Date(b.time || 0) - new Date(a.time || 0)).slice(0, 20);
  }, [complaints, incidents]);

  const getStatusTone = (status) => {
    if (status === 'RESOLVED' || status === 'VERIFIED' || status === 'ARRIVED') return 'safe';
    if (status === 'REJECTED' || status === 'CANCELLED' || status === 'CRITICAL') return 'danger';
    if (status === 'SUBMITTED' || status === 'UNDER_REVIEW' || status === 'APPROACHING') return 'warning';
    return 'info';
  };

  const getUrgencyTone = (urgency) => {
    if (urgency === 'CRITICAL') return 'danger';
    if (urgency === 'HIGH' || urgency === 'MODERATE') return 'warning';
    return 'safe';
  };

  const dateStr = now.toLocaleDateString(undefined, {
    weekday: 'short',
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
  const timeStr = now.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  if (viewMode === 'emergencies') {
    return (
      <div className="space-y-5">
        <Panel
          title={`Active Emergencies (${activeIncidents.length})`}
          subtitle="Verified and active emergency incidents requiring ongoing coordination or field response"
          icon={Siren}
          actions={
            <ActionButton variant="secondary" size="xs" onClick={() => onNavigate?.('map')}>
              <MapPin className="w-3.5 h-3.5 text-[#0F766E]" />
              <span>Open Live CORS Map</span>
            </ActionButton>
          }
          bodyClassName="p-0"
        >
          {activeIncidents.length === 0 ? (
            <div className="p-8 text-center text-xs text-[#64748B]">
              No active emergencies at this time. All logged incidents have been resolved.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                  <tr>
                    <th className="py-2.5 px-4">Incident</th>
                    <th className="py-2.5 px-4">Location</th>
                    <th className="py-2.5 px-4">Severity</th>
                    <th className="py-2.5 px-4">Status</th>
                    <th className="py-2.5 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {activeIncidents.map((inc) => (
                    <tr key={inc.id} className="hover:bg-[#F8FAFC]">
                      <td className="py-3 px-4">
                        <div className="font-semibold text-[#1E293B]">
                          #{inc.id} • {inc.disaster_type}
                        </div>
                        <div className="text-[11px] text-[#64748B] truncate max-w-sm">
                          {inc.recommendations || inc.description}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-[#1E293B]">{inc.location}</td>
                      <td className="py-3 px-4">
                        <StatusBadge tone={getUrgencyTone(inc.severity)}>
                          {inc.severity || 'PENDING'} ({inc.risk_score ?? 0}/100)
                        </StatusBadge>
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge tone="info">{inc.status}</StatusBadge>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {onRunCoordination && (
                            <ActionButton variant="primary" size="xs" onClick={() => onRunCoordination(inc.id)}>
                              Update AI Plan
                            </ActionButton>
                          )}
                          {onMarkResolved && (
                            <ActionButton variant="safe" size="xs" onClick={() => onMarkResolved(inc.id)}>
                              Resolve
                            </ActionButton>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        {/* Resolved / Incident History Section */}
        {resolvedIncidents.length > 0 && (
          <Panel
            title={`Resolved Incident History (${resolvedIncidents.length})`}
            subtitle="Completed incidents preserved with resolved timestamps & timelines (animations and alerts cleared)"
            icon={CheckCircle2}
            bodyClassName="p-0"
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                  <tr>
                    <th className="py-2.5 px-4">Incident</th>
                    <th className="py-2.5 px-4">Location</th>
                    <th className="py-2.5 px-4">Origin</th>
                    <th className="py-2.5 px-4">Resolved At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {resolvedIncidents.map((inc) => (
                    <tr key={`res-em-${inc.id}`} className="bg-[#F8FAFC]/50">
                      <td className="py-2.5 px-4 font-semibold text-[#1E293B]">
                        #{inc.id} • {inc.disaster_type} ({inc.severity})
                      </td>
                      <td className="py-2.5 px-4 text-[#475569]">{inc.location}</td>
                      <td className="py-2.5 px-4">
                        <StatusBadge tone={inc.is_simulated ? 'warning' : 'safe'}>
                          {inc.is_simulated ? 'SIMULATED' : 'OPERATIONAL'}
                        </StatusBadge>
                      </td>
                      <td className="py-2.5 px-4 text-[#64748B] tabular-nums">
                        {inc.resolved_at ? new Date(inc.resolved_at).toLocaleString() : 'Resolved'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>
    );
  }

  if (viewMode === 'activity') {
    return (
      <div className="space-y-5">
        <Panel
          title="Recent Operational Activity"
          subtitle="Chronological complaint updates, officer dispatch milestones, and AI coordination log"
          icon={Clock}
          bodyClassName="p-4 space-y-2.5"
        >
          {activityFeed.length === 0 ? (
            <div className="p-6 text-center text-xs text-[#64748B]">
              No operational events recorded yet.
            </div>
          ) : (
            activityFeed.map((item) => (
              <div
                key={item.id}
                className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex flex-wrap items-start justify-between gap-2 text-xs"
              >
                <div className="space-y-0.5 min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatusBadge tone={item.tone}>{item.badge}</StatusBadge>
                    <span className="font-semibold text-[#1E293B]">{item.title}</span>
                  </div>
                  <p className="text-[11px] text-[#64748B]">{item.detail}</p>
                </div>
                <span className="text-[11px] text-[#64748B] tabular-nums shrink-0">
                  {item.time ? new Date(item.time).toLocaleString() : '—'}
                </span>
              </div>
            ))
          )}
        </Panel>

        {/* Resolved / Incident History Section */}
        {resolvedIncidents.length > 0 && (
          <Panel
            title={`Resolved Incident History (${resolvedIncidents.length})`}
            subtitle="Completed incidents preserved with resolved timestamps & timelines (animations and alerts cleared)"
            icon={CheckCircle2}
            bodyClassName="p-0"
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                  <tr>
                    <th className="py-2.5 px-4">Incident</th>
                    <th className="py-2.5 px-4">Location</th>
                    <th className="py-2.5 px-4">Origin</th>
                    <th className="py-2.5 px-4">Resolved At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {resolvedIncidents.map((inc) => (
                    <tr key={`res-em-${inc.id}`} className="bg-[#F8FAFC]/50">
                      <td className="py-2.5 px-4 font-semibold text-[#1E293B]">
                        #{inc.id} • {inc.disaster_type} ({inc.severity})
                      </td>
                      <td className="py-2.5 px-4 text-[#475569]">{inc.location}</td>
                      <td className="py-2.5 px-4">
                        <StatusBadge tone={inc.is_simulated ? 'warning' : 'safe'}>
                          {inc.is_simulated ? 'SIMULATED' : 'OPERATIONAL'}
                        </StatusBadge>
                      </td>
                      <td className="py-2.5 px-4 text-[#64748B] tabular-nums">
                        {inc.resolved_at ? new Date(inc.resolved_at).toLocaleString() : 'Resolved'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Top Welcome Bar */}
      <div className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-5 py-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base sm:text-lg font-bold text-[#1E293B]">
            Welcome{officer?.name ? `, ${officer.name}` : ''} — Officer Dashboard
          </h2>
          <p className="text-xs text-[#64748B] mt-0.5">
            Chennai Greater Corporation Operations • Monitor citizen emergency reports, verify locations, and coordinate live response.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="px-3 py-1.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[#1E293B] tabular-nums">
            <span className="font-semibold">{dateStr}</span>
            <span className="text-[#CBD5E1] mx-1.5">|</span>
            <span className="font-medium text-[#0F766E]">{timeStr}</span>
          </div>

          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
            <ShieldCheck className={`w-4 h-4 ${backendOnline ? 'text-[#15803D]' : 'text-[#DC2626]'}`} />
            <span className="font-semibold text-[#1E293B]">
              {backendOnline ? 'System Operational' : 'Backend Offline'}
            </span>
            <StatusBadge tone={wsStatus === 'connected' ? 'safe' : 'warning'}>
              {wsStatus === 'connected' ? 'LIVE WS' : 'POLLING'}
            </StatusBadge>
            {positioningStatus?.latest_reading?.source && (
              <DataSourceTag source={positioningStatus.latest_reading.source} />
            )}
          </div>
        </div>
      </div>

      {/* Four Summary Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <MetricTile
          label="Active Emergencies"
          value={activeIncidents.length}
          subtext={`${incidents.length} total recorded incidents`}
          tone={activeIncidents.length > 0 ? 'danger' : 'safe'}
          icon={Siren}
        />
        <MetricTile
          label="Pending Complaints"
          value={pendingComplaints.length}
          subtext="Awaiting officer verification"
          tone={pendingComplaints.length > 0 ? 'warning' : 'safe'}
          icon={Inbox}
        />
        <MetricTile
          label="Verified Incidents"
          value={verifiedCount}
          subtext="Confirmed & actioned reports"
          tone="info"
          icon={CheckCircle2}
        />
        <MetricTile
          label="Ongoing Responses"
          value={ongoingResponses.length}
          subtext="Units currently dispatched or en route"
          tone={ongoingResponses.length > 0 ? 'info' : 'neutral'}
          icon={Navigation}
        />
      </div>

      {/* Three Separated Alert Sources — Summary Counters */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-[#F0F9FF] border border-[#BAE6FD] flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#0369A1]">Satellite Alerts</div>
            <div className="text-2xl font-extrabold text-[#0F172A] tabular-nums">
              {satelliteAlertCounts.total ?? satelliteAlerts.length}
            </div>
            <div className="text-[11px] text-[#0369A1]">
              {satelliteAlertCounts.unverified ?? satelliteAlerts.filter((a) => a.verification_status === 'UNVERIFIED').length} unverified • Real EO feeds
            </div>
          </div>
          <Satellite className="w-6 h-6 text-[#0284C7] shrink-0" />
        </div>

        <div className="p-4 rounded-xl bg-[#FFFFFF] border border-[#E2E8F0] flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#0F766E]">Citizen Reports</div>
            <div className="text-2xl font-extrabold text-[#0F172A] tabular-nums">{complaints.length}</div>
            <div className="text-[11px] text-[#475569]">
              {pendingComplaints.length} pending verification • Real submissions
            </div>
          </div>
          <Inbox className="w-6 h-6 text-[#0F766E] shrink-0" />
        </div>

        <div className="p-4 rounded-xl bg-[#FAF5FF] border border-[#DDD6FE] flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#6D28D9]">Demo Alerts (Simulated)</div>
            <div className="text-2xl font-extrabold text-[#0F172A] tabular-nums">{demoAlerts.length}</div>
            <div className="text-[11px] text-[#6D28D9]">
              SIMULATED — NOT A REAL EMERGENCY
            </div>
          </div>
          <FlaskConical className="w-6 h-6 text-[#7C3AED] shrink-0" />
        </div>
      </div>

      {/* Section 1: Satellite Alerts | Section 3: Demo Alerts (strictly separated) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-6">
          <Panel
            title="Satellite Alerts (Automatic Detection)"
            subtitle="NASA FIRMS thermal hotspots, Copernicus Sentinel-1 SAR & EMS flood alerts — requires officer verification"
            icon={Satellite}
            actions={
              <div className="flex items-center gap-1.5">
                {onScanSatelliteAlerts && (
                  <ActionButton variant="secondary" size="xs" onClick={onScanSatelliteAlerts}>
                    <RefreshCw className="w-3.5 h-3.5 text-[#0284C7]" />
                    <span>Scan Satellite Feeds</span>
                  </ActionButton>
                )}
              </div>
            }
            bodyClassName="p-4 space-y-2.5"
          >
            {satelliteAlerts.length === 0 ? (
              <div className="p-5 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                No unverified or verified real satellite anomaly alerts detected inside Chennai monitoring bounds right now.
              </div>
            ) : (
              satelliteAlerts.slice(0, 6).map((alert) => {
                const counts = alert.nearby_infrastructure?.counts || {};
                return (
                  <div
                    key={alert.alert_ref}
                    className="p-3 rounded-lg bg-[#F0F9FF]/60 border border-[#BAE6FD] text-xs space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-bold text-[#0F172A]">
                        {alert.alert_ref} • {alert.disaster_type}
                      </div>
                      <StatusBadge
                        tone={
                          alert.verification_status === 'VERIFIED'
                            ? 'safe'
                            : alert.verification_status === 'DISMISSED'
                              ? 'neutral'
                              : 'warning'
                        }
                      >
                        {alert.verification_status}
                      </StatusBadge>
                    </div>
                    <div className="text-[11px] text-[#334155]">
                      <strong>Location:</strong> {alert.locality || 'Chennai'} ({Number(alert.latitude).toFixed(4)}, {Number(alert.longitude).toFixed(4)}) •{' '}
                      <strong>Source:</strong> {alert.satellite_source}
                    </div>
                    <div className="text-[11px] text-[#475569]">
                      <strong>Observed:</strong> {alert.observation_timestamp ? new Date(alert.observation_timestamp).toLocaleString() : '—'} •{' '}
                      <strong>Confidence:</strong> {alert.confidence || '—'} • Schools: {counts.schools ?? 0} • Hospitals: {counts.hospitals ?? 0} • Shelters: {counts.shelters ?? 0}
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {onInspectSatelliteAlert && (
                        <ActionButton variant="secondary" size="xs" onClick={() => onInspectSatelliteAlert(alert)}>
                          <MapPin className="w-3 h-3 text-[#0284C7]" />
                          <span>Open on Satellite Map</span>
                        </ActionButton>
                      )}
                      {onVerifySatelliteAlert && alert.verification_status !== 'VERIFIED' && (
                        <>
                          <ActionButton
                            variant="safe"
                            size="xs"
                            onClick={() => onVerifySatelliteAlert(alert.alert_ref, { action: 'VERIFY', escalate_to_incident: true })}
                          >
                            <span>Verify & Escalate</span>
                          </ActionButton>
                          <ActionButton
                            variant="secondary"
                            size="xs"
                            onClick={() => onVerifySatelliteAlert(alert.alert_ref, { action: 'ACKNOWLEDGE', escalate_to_incident: false })}
                          >
                            <span>Acknowledge</span>
                          </ActionButton>
                          <ActionButton
                            variant="danger"
                            size="xs"
                            onClick={() => onVerifySatelliteAlert(alert.alert_ref, { action: 'DISMISS', escalate_to_incident: false })}
                          >
                            <span>Dismiss</span>
                          </ActionButton>
                        </>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </Panel>
        </div>

        <div className="xl:col-span-6">
          <Panel
            title="Demo Alerts (SIMULATED — NOT A REAL EMERGENCY)"
            subtitle="Synthetic demo scenarios triggered from Satellite Intelligence / Simulation Lab — reset clears ONLY demo records"
            icon={FlaskConical}
            actions={
              <div className="flex items-center gap-1.5">
                <ActionButton variant="primary" size="xs" onClick={() => onNavigate?.('satellite')}>
                  <FlaskConical className="w-3.5 h-3.5" />
                  <span>Simulate a Demo</span>
                </ActionButton>
                {onResetDemo && demoAlerts.length > 0 && (
                  <ActionButton variant="danger" size="xs" onClick={onResetDemo}>
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Reset Demo</span>
                  </ActionButton>
                )}
              </div>
            }
            bodyClassName="p-4 space-y-2.5"
          >
            {demoAlerts.length === 0 ? (
              <div className="p-5 text-center text-xs text-[#64748B] bg-[#FAF5FF] rounded-lg border border-[#DDD6FE]">
                No simulated demo alerts active. Open Satellite & Disaster Intelligence and click <strong>Simulate a Demo</strong> to run a test scenario.
              </div>
            ) : (
              demoAlerts.map((inc) => (
                <div
                  key={`demo-${inc.id}`}
                  className="p-3 rounded-lg bg-[#FAF5FF] border border-[#D8B4FE] text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-bold text-[#5B21B6]">
                      [SIMULATED] #{inc.id} • {inc.disaster_type} ({inc.severity})
                    </div>
                    <StatusBadge tone="warning">SIMULATED — NOT REAL</StatusBadge>
                  </div>
                  <div className="text-[11px] text-[#334155]">
                    {inc.location} ({Number(inc.latitude).toFixed(4)}, {Number(inc.longitude).toFixed(4)}) • Status: <strong>{inc.status}</strong>
                  </div>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {onInspectDemoIncident && (
                      <ActionButton variant="secondary" size="xs" onClick={() => onInspectDemoIncident(inc)}>
                        <MapPin className="w-3 h-3 text-[#7C3AED]" />
                        <span>Open Incident on Map</span>
                      </ActionButton>
                    )}
                    {onAcknowledgeDemoIncident && !inc.acknowledged_at && (
                      <ActionButton variant="safe" size="xs" onClick={() => onAcknowledgeDemoIncident(inc.id)}>
                        <span>Acknowledge Demo Alert</span>
                      </ActionButton>
                    )}
                  </div>
                </div>
              ))
            )}
          </Panel>
        </div>
      </div>

      {/* Section 2: Citizen Reports + Operational Critical Advisories */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-8">
          <Panel
            title="Citizen Reports"
            subtitle="Genuine emergencies submitted by citizens (strictly separate from satellite detections and demo alerts)"
            icon={Inbox}
            actions={
              <ActionButton variant="secondary" size="xs" onClick={() => onNavigate?.('complaints')}>
                View All ({complaints.length})
              </ActionButton>
            }
            bodyClassName="p-0"
          >
            {recentComplaints.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#64748B]">
                No complaints submitted yet.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                    <tr>
                      <th className="py-2.5 px-4">Complaint ID</th>
                      <th className="py-2.5 px-4">Location</th>
                      <th className="py-2.5 px-4">Urgency</th>
                      <th className="py-2.5 px-4">Status</th>
                      <th className="py-2.5 px-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {recentComplaints.map((c) => (
                      <tr key={c.complaint_ref} className="hover:bg-[#F8FAFC]">
                        <td className="py-3 px-4">
                          <div className="font-bold text-[#1E293B] tabular-nums">{c.complaint_ref}</div>
                          <div className="text-[11px] text-[#64748B]">{c.disaster_category}</div>
                        </td>
                        <td className="py-3 px-4 text-[#1E293B] max-w-[190px] truncate">
                          {c.location_label}
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge tone={getUrgencyTone(c.urgency)}>{c.urgency}</StatusBadge>
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge tone={getStatusTone(c.status)}>{c.status}</StatusBadge>
                        </td>
                        <td className="py-3 px-4 text-right">
                          <ActionButton
                            variant="secondary"
                            size="xs"
                            onClick={() => onViewComplaint?.(c.complaint_ref)}
                          >
                            <Eye className="w-3.5 h-3.5 text-[#0F766E]" />
                            <span>View Details</span>
                          </ActionButton>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>

        <div className="xl:col-span-4">
          <Panel
            title="Critical Alerts"
            subtitle="Active high-severity incidents & advisories"
            icon={BellRing}
            bodyClassName="p-4 space-y-2.5"
          >
            {criticalAlerts.length === 0 ? (
              <div className="p-4 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-xs text-[#64748B] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0" />
                <span>No critical alerts right now. Campus hazard status is normal.</span>
              </div>
            ) : (
              criticalAlerts.map((alert) => (
                <div
                  key={alert.id}
                  className={`p-3 rounded-lg border text-xs space-y-1.5 ${
                    alert.tone === 'danger'
                      ? 'bg-[#DC2626]/5 border-[#DC2626]/25'
                      : 'bg-[#D97706]/5 border-[#D97706]/25'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#1E293B] flex items-center gap-1.5">
                      <AlertTriangle
                        className={`w-3.5 h-3.5 shrink-0 ${
                          alert.tone === 'danger' ? 'text-[#DC2626]' : 'text-[#D97706]'
                        }`}
                      />
                      <span>{alert.title}</span>
                    </span>
                  </div>
                  <p className="text-[11px] text-[#64748B]">{alert.detail}</p>
                  <button
                    type="button"
                    onClick={alert.onAction}
                    className="text-[11px] font-semibold text-[#0F766E] hover:underline cursor-pointer"
                  >
                    {alert.actionLabel} →
                  </button>
                </div>
              ))
            )}
          </Panel>
        </div>
      </div>

      {/* Active Responses Table */}
      <Panel
        title="Active Responses"
        subtitle="Live responder assignments, ETAs, and field status"
        icon={Navigation}
        actions={
          <ActionButton variant="secondary" size="xs" onClick={() => onNavigate?.('tracking')}>
            Open Response Tracking
          </ActionButton>
        }
        bodyClassName="p-0"
      >
        {ongoingResponses.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#64748B]">
            No active responder dispatches. Dispatch an officer from Incoming Complaints or Officer Live Tracking.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2.5 px-4">Complaint ID</th>
                  <th className="py-2.5 px-4">Emergency Location</th>
                  <th className="py-2.5 px-4">Assigned Officer</th>
                  <th className="py-2.5 px-4">ETA</th>
                  <th className="py-2.5 px-4">Response Status</th>
                  <th className="py-2.5 px-4 text-right">Manage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {ongoingResponses.map((c) => {
                  const t = c.response_track;
                  return (
                    <tr key={c.complaint_ref} className="hover:bg-[#F8FAFC]">
                      <td className="py-3 px-4 font-bold text-[#1E293B] tabular-nums">
                        {c.complaint_ref}
                      </td>
                      <td className="py-3 px-4 text-[#1E293B] max-w-[200px] truncate">
                        {c.location_label}
                      </td>
                      <td className="py-3 px-4 text-[#1E293B]">
                        <div className="font-medium">
                          {t.assigned_officer_name || 'Duty Officer'} ({t.assigned_officer_badge})
                        </div>
                        <div className="text-[11px] text-[#64748B]">{t.assigned_unit_label}</div>
                      </td>
                      <td className="py-3 px-4 tabular-nums">
                        {t.gps_available && t.eta_minutes !== null ? (
                          <div>
                            <span className="font-semibold text-[#0F766E]">{t.eta_minutes} min</span>
                            <span className="text-[#64748B] ml-1.5">({t.distance_remaining_km} km)</span>
                          </div>
                        ) : (
                          <span className="text-[#64748B]">Awaiting GPS</span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <StatusBadge tone={getStatusTone(t.response_status)}>
                            {t.response_status}
                          </StatusBadge>
                          <DataSourceTag source={t.gps_source} />
                        </div>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <ActionButton
                          variant="primary"
                          size="xs"
                          onClick={() => onTrackComplaint?.(c.complaint_ref)}
                        >
                          Live Track
                        </ActionButton>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Resolved Incident History (preserves historical timeline & logs with active animations cleared) */}
      <Panel
        title={`Resolved / Incident History (${resolvedIncidents.length})`}
        subtitle="Preserved historical records for real operations and past demo runs"
        icon={CheckCircle2}
        bodyClassName="p-0"
      >
        {resolvedIncidents.length === 0 ? (
          <div className="p-6 text-center text-xs text-[#64748B]">
            No resolved incidents yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2.5 px-4">Incident</th>
                  <th className="py-2.5 px-4">Location</th>
                  <th className="py-2.5 px-4">Origin</th>
                  <th className="py-2.5 px-4">Status</th>
                  <th className="py-2.5 px-4">Resolved At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {resolvedIncidents.slice(0, 12).map((inc) => (
                  <tr key={`res-ov-${inc.id}`} className="hover:bg-[#F8FAFC]">
                    <td className="py-2.5 px-4 font-semibold text-[#1E293B]">
                      #{inc.id} • {inc.disaster_type}
                    </td>
                    <td className="py-2.5 px-4 text-[#475569]">{inc.location}</td>
                    <td className="py-2.5 px-4">
                      <StatusBadge tone={inc.is_simulated ? 'warning' : 'safe'}>
                        {inc.is_simulated ? 'SIMULATED' : 'OPERATIONAL'}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-4">
                      <StatusBadge tone="safe">RESOLVED</StatusBadge>
                    </td>
                    <td className="py-2.5 px-4 text-[#64748B] tabular-nums">
                      {inc.resolved_at ? new Date(inc.resolved_at).toLocaleString() : 'Resolved'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
