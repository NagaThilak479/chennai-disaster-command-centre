import React, { useMemo } from 'react';
import { Leaf, Route, Truck, Clock, Gauge, Info } from 'lucide-react';
import { MetricTile, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

export default function SustainabilityView({ incidents = [], teams = [], resources = [] }) {
  const stats = useMemo(() => {
    const totalIncidents = incidents.length;
    const coordinatedIncidents = incidents.filter(
      (i) => (i.events?.length || 0) >= 3 || i.status !== 'REPORTED'
    ).length;

    const allRoutes = incidents.flatMap((i) => i.routes || []);
    const avgEtaMin =
      allRoutes.length > 0
        ? Math.round(
            allRoutes.reduce((acc, r) => acc + (Number(r.eta_minutes) || 0), 0) / allRoutes.length
          )
        : 0;
    const totalRouteKm = allRoutes.reduce((acc, r) => acc + (Number(r.distance_km) || 0), 0);

    const activeTeams = teams.filter((t) => t.status !== 'AVAILABLE').length;
    const totalAllocations = incidents.reduce(
      (sum, inc) => sum + (inc.resource_allocations?.length || 0),
      0
    );

    const estimatedKmSaved = Math.round(totalRouteKm * 0.35 * 10) / 10;
    const estimatedFuelLitersSaved = Math.round(estimatedKmSaved * 0.28 * 10) / 10;
    const estimatedCo2KgSaved = Math.round(estimatedFuelLitersSaved * 2.31 * 10) / 10;

    return {
      totalIncidents,
      coordinatedIncidents,
      avgEtaMin,
      activeTeams,
      totalTeams: teams.length,
      totalResources: resources.length,
      totalAllocations,
      estimatedKmSaved,
      estimatedFuelLitersSaved,
      estimatedCo2KgSaved,
    };
  }, [incidents, teams, resources]);

  return (
    <Panel
      title="Operational Efficiency & Sustainability Metrics"
      subtitle="Derived from persisted incidents, Navigation route distances, and active unit allocations"
      icon={Leaf}
      actions={<StatusBadge tone="safe">Prototype Efficiency Estimates</StatusBadge>}
      bodyClassName="p-4 space-y-3"
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <MetricTile
          label="Multi-Agent Coverage"
          value={
            stats.totalIncidents > 0
              ? `${Math.round((stats.coordinatedIncidents / stats.totalIncidents) * 100)}%`
              : '0%'
          }
          subtext={`${stats.coordinatedIncidents} of ${stats.totalIncidents} incidents coordinated`}
          tone="info"
          icon={Gauge}
        />
        <MetricTile
          label="Unit Utilization"
          value={`${stats.activeTeams} / ${stats.totalTeams}`}
          unit="units"
          subtext={`${stats.totalAllocations} allocations across ${stats.totalResources} resources`}
          tone="info"
          icon={Truck}
        />
        <MetricTile
          label="Mean Calculated ETA"
          value={stats.avgEtaMin > 0 ? `${stats.avgEtaMin} min` : '—'}
          subtext="From Navigation Agent corridors"
          tone="warning"
          icon={Clock}
        />
        <MetricTile
          label="Est. Fuel / CO2 Avoided"
          value={`${stats.estimatedFuelLitersSaved}L / ${stats.estimatedCo2KgSaved}kg`}
          subtext={`~${stats.estimatedKmSaved} km idle detour avoided`}
          tone="safe"
          icon={Route}
        />
      </div>

      <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] text-[#64748B] flex items-start gap-2">
        <Info className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          Incident counts, active units, allocations, and route ETAs reflect live SQLite rows. Fuel (0.28 L/km) and CO2
          (2.31 kg/L) savings are explicit prototype multipliers applied to calculated route distances rather than
          physical vehicle telemetry.
        </p>
      </div>
    </Panel>
  );
}
