import React from 'react';
import { Navigation, Shield, Siren, AlertCircle, Truck } from 'lucide-react';
import { Panel, StatusBadge } from './ui/CommandPrimitives';

export default function ActionPanel({ incident }) {
  const assignments = incident?.team_assignments || [];
  const primary = assignments.find((a) => a.role === 'PRIMARY' && a.status !== 'RELEASED') || assignments[0];
  const supports = assignments.filter((a) => a.role !== 'PRIMARY' && a.status !== 'RELEASED');
  const routes = incident?.routes || [];
  const activeRoute = routes.length > 0 ? [...routes].sort((a, b) => (b.id || 0) - (a.id || 0))[0] : null;
  const allocations = (incident?.resource_allocations || []).filter((a) => a.status !== 'RELEASED');
  const severity = incident?.severity || 'PENDING';

  const tone =
    severity === 'CRITICAL'
      ? 'danger'
      : severity === 'HIGH' || severity === 'MEDIUM'
        ? 'warning'
        : severity === 'LOW'
          ? 'safe'
          : 'neutral';

  return (
    <Panel
      title="Rescue Dispatch Plan"
      icon={Truck}
      actions={<StatusBadge tone={tone}>{severity}</StatusBadge>}
      bodyClassName="p-4 space-y-2.5 text-xs"
    >
      <div className="flex items-start gap-2.5 p-2.5 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg">
        <Siren className="w-4 h-4 text-[#DC2626] shrink-0 mt-0.5" />
        <div className="min-w-0">
          <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
            Primary Response Unit
          </div>
          <div className="font-medium text-[#1E293B] truncate mt-0.5">
            {primary?.team?.name || 'Pending Resource Agent allocation'}
          </div>
        </div>
      </div>

      <div className="flex items-start gap-2.5 p-2.5 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg">
        <Navigation className="w-4 h-4 text-[#0F766E] shrink-0 mt-0.5" />
        <div className="min-w-0">
          <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
            Approach Corridor
          </div>
          <div className="font-medium text-[#1E293B] truncate mt-0.5">
            {activeRoute
              ? `${activeRoute.road_name} • ${activeRoute.distance_km} km (${activeRoute.eta_minutes}m)`
              : 'Pending Navigation Agent route'}
          </div>
        </div>
      </div>

      <div className="flex items-start gap-2.5 p-2.5 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg">
        <Shield className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
        <div className="min-w-0">
          <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
            Support & Equipment
          </div>
          <div className="font-medium text-[#1E293B] truncate mt-0.5">
            {supports.length > 0
              ? supports.map((s) => s.team?.name).filter(Boolean).join(', ')
              : allocations.length > 0
                ? `${allocations.length} equipment batch(es) allocated`
                : 'None assigned yet'}
          </div>
        </div>
      </div>

      <div className="flex items-start gap-2.5 p-2.5 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg">
        <AlertCircle className="w-4 h-4 text-[#D97706] shrink-0 mt-0.5" />
        <div className="min-w-0">
          <div className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
            Coordination Directive
          </div>
          <div className="text-[#1E293B] leading-snug line-clamp-2 mt-0.5" title={incident?.recommendations || ''}>
            {incident?.recommendations || 'Run the six-agent pipeline for unified orders.'}
          </div>
        </div>
      </div>
    </Panel>
  );
}
