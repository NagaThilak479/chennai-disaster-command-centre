import React, { useState } from 'react';
import { Route as RouteIcon, AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react';
import LiveMap from '../components/LiveMap';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

export default function EvacuationPlannerView({
  school = null,
  incidents = [],
  selectedIncident = null,
  teams = [],
  sensors = [],
  positioningStatus = null,
  isBlocked = false,
  onPlanEvacuation,
  onSimulateBlockage,
  onCaptureBrowserGps,
  onSimulateCors,
}) {
  const [bufferMeters, setBufferMeters] = useState(65);
  const [planning, setPlanning] = useState(false);

  const routes = school?.evacuation_routes || [];
  const buildings = school?.buildings || [];
  const assemblyPoints = school?.assembly_points || [];

  const handlePlan = async () => {
    if (!onPlanEvacuation) return;
    setPlanning(true);
    try {
      await onPlanEvacuation({
        incident_id: selectedIncident?.id ?? null,
        hazard_buffer_m: Number(bufferMeters) || 65,
      });
    } finally {
      setPlanning(false);
    }
  };

  const getRouteTone = (status) => {
    const s = (status || '').toUpperCase();
    if (s === 'SAFE') return 'safe';
    if (s === 'BLOCKED') return 'danger';
    return 'warning';
  };

  const buildingNameById = (id) => buildings.find((b) => b.id === id)?.name || `Block #${id}`;
  const assemblyNameById = (id) => assemblyPoints.find((a) => a.id === id)?.name || `Zone #${id}`;

  return (
    <div className="space-y-5">
      <Panel
        title="Campus Evacuation Route Planner"
        subtitle="Computes safe pedestrian egress paths from buildings to assembly points while avoiding active hazard zones"
        icon={RouteIcon}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="text-[11px] text-[#64748B] flex items-center gap-1.5 font-medium">
              <span>Hazard Buffer (m):</span>
              <input
                type="number"
                min={10}
                max={1000}
                value={bufferMeters}
                onChange={(e) => setBufferMeters(e.target.value)}
                className="w-16 bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2 py-1 text-xs text-[#1E293B] tabular-nums"
              />
            </label>
            <ActionButton
              variant="safe"
              size="sm"
              disabled={!school || planning}
              onClick={handlePlan}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${planning ? 'animate-spin' : ''}`} />
              <span>{planning ? 'Computing...' : 'Plan Safe Evacuation Routes'}</span>
            </ActionButton>
          </div>
        }
        bodyClassName="p-0"
      >
        {routes.length === 0 ? (
          <div className="p-6 text-center text-xs text-[#64748B]">
            No campus evacuation paths computed yet. Click{' '}
            <strong className="text-[#15803D]">Plan Safe Evacuation Routes</strong> to compute building-to-assembly corridors.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2.5 px-4">Corridor</th>
                  <th className="py-2.5 px-4">Origin Building</th>
                  <th className="py-2.5 px-4">Target Assembly Point</th>
                  <th className="py-2.5 px-4">Distance & Walk Time</th>
                  <th className="py-2.5 px-4">Hazard Avoidance</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {routes.map((r) => (
                  <tr key={r.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4 font-bold text-[#1E293B]">{r.route_name}</td>
                    <td className="py-3 px-4 text-[#1E293B]">{buildingNameById(r.building_id)}</td>
                    <td className="py-3 px-4 text-[#1E293B]">{assemblyNameById(r.assembly_point_id)}</td>
                    <td className="py-3 px-4 text-[#1E293B] tabular-nums">
                      {r.distance_m} m • ~{r.estimated_walk_sec}s
                    </td>
                    <td className="py-3 px-4 text-[#64748B]">
                      {r.avoided_hazard ? (
                        <span className="inline-flex items-center gap-1 text-[#D97706] font-medium">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                          {r.avoided_hazard}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[#15803D] font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                          Clear corridor
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge tone={getRouteTone(r.status)}>{r.status}</StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <LiveMap
        incident={selectedIncident}
        incidents={incidents}
        teams={teams}
        sensors={sensors}
        school={school}
        positioningStatus={positioningStatus}
        isBlocked={isBlocked}
        heightClass="h-[460px]"
        onPlanEvacuation={handlePlan}
        onCaptureBrowserGps={onCaptureBrowserGps}
        onSimulateCors={onSimulateCors}
        onSimulateBlockage={
          selectedIncident && onSimulateBlockage
            ? (blocked) => onSimulateBlockage(selectedIncident.id, blocked)
            : undefined
        }
      />
    </div>
  );
}
