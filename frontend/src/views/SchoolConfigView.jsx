import React, { useEffect, useState } from 'react';
import { Building2, Crosshair, Radio, ShieldAlert, Plus } from 'lucide-react';
import SustainabilityView from './SustainabilityView';
import { ActionButton, DataSourceTag, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const BUILDING_STATUSES = ['OPERATIONAL', 'EVACUATING', 'HAZARD_AFFECTED', 'CLEARED'];

export default function SchoolConfigView({
  school = null,
  positioningStatus = null,
  incidents = [],
  teams = [],
  resources = [],
  onUpdateSchool,
  onUpdateBuilding,
  onCreateBuilding,
  onCaptureBrowserGps,
  onSimulateCors,
}) {
  const [schoolName, setSchoolName] = useState(school?.name || '');
  const [emergencyContact, setEmergencyContact] = useState(school?.emergency_contact || '');

  useEffect(() => {
    setSchoolName(school?.name || '');
    setEmergencyContact(school?.emergency_contact || '');
  }, [school?.id, school?.name, school?.emergency_contact]);

  const [savingSchool, setSavingSchool] = useState(false);
  const [showAddBld, setShowAddBld] = useState(false);
  const [newBld, setNewBld] = useState({
    name: '',
    block_code: '',
    floors: 2,
    occupancy: 80,
    latitude: school?.latitude ?? 13.0827,
    longitude: school?.longitude ?? 80.2707,
  });

  const buildings = school?.buildings || [];
  const latestPos = positioningStatus?.latest_reading || null;
  const stations = positioningStatus?.cors_stations || [];

  const handleSaveSchool = async (e) => {
    e.preventDefault();
    if (!school || !onUpdateSchool) return;
    setSavingSchool(true);
    try {
      await onUpdateSchool(school.id, {
        name: schoolName || school.name,
        emergency_contact: emergencyContact,
      });
    } finally {
      setSavingSchool(false);
    }
  };

  const handleAddBuilding = async (e) => {
    e.preventDefault();
    if (!school || !onCreateBuilding) return;
    await onCreateBuilding(school.id, {
      ...newBld,
      floors: Number(newBld.floors) || 1,
      occupancy: Number(newBld.occupancy) || 0,
      latitude: Number(newBld.latitude),
      longitude: Number(newBld.longitude),
    });
    setShowAddBld(false);
    setNewBld({
      name: '',
      block_code: '',
      floors: 2,
      occupancy: 80,
      latitude: school.latitude,
      longitude: school.longitude,
    });
  };

  return (
    <div className="space-y-5">
      <Panel
        title="CORS / GNSS Positioning Diagnostics"
        subtitle="Strict provenance separation between actual NTRIP/RTCM streams, Browser GPS fallback, static survey, and simulated test data"
        icon={Crosshair}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge tone={positioningStatus?.actual_cors_connected ? 'safe' : 'warning'}>
              {positioningStatus?.actual_cors_connected ? 'RTK STREAM VERIFIED' : 'NO LIVE RTK HARDWARE'}
            </StatusBadge>
            {onCaptureBrowserGps && (
              <ActionButton variant="primary" size="xs" onClick={onCaptureBrowserGps}>
                Capture Browser GPS
              </ActionButton>
            )}
            {onSimulateCors && (
              <ActionButton variant="warning" size="xs" onClick={onSimulateCors}>
                Emit Simulated CORS
              </ActionButton>
            )}
          </div>
        }
        bodyClassName="p-4 space-y-3 text-xs"
      >
        <div className="p-3 rounded-lg bg-[#D97706]/10 border border-[#D97706]/25 text-[#B45309] flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{positioningStatus?.transparency_notice}</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              Latest Recorded Position Fix
            </div>
            {latestPos ? (
              <div className="space-y-1 tabular-nums">
                <div className="flex items-center gap-2">
                  <DataSourceTag source={latestPos.source} />
                  <span className="font-bold text-[#1E293B]">Fix: {latestPos.fix_quality}</span>
                  {latestPos.accuracy_m !== null && (
                    <span className="text-[#0F766E] font-semibold">±{latestPos.accuracy_m} m</span>
                  )}
                </div>
                <div className="text-[#1E293B]">
                  Lat/Lng: {Number(latestPos.latitude).toFixed(6)}, {Number(latestPos.longitude).toFixed(6)}
                </div>
                <div className="text-[11px] text-[#64748B]">{latestPos.notes}</div>
              </div>
            ) : (
              <div className="text-[#64748B]">No positioning reading recorded yet.</div>
            )}
          </div>

          <div className="p-3.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              Registered CORS Reference Stations ({stations.length})
            </div>
            {stations.map((st) => (
              <div key={st.id} className="flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <div className="font-bold text-[#1E293B] truncate">
                    {st.station_code} — {st.name}
                  </div>
                  <div className="text-[11px] text-[#64748B]">
                    Mountpoint: {st.mountpoint || 'NONE'} • {st.network_name}
                  </div>
                </div>
                <StatusBadge tone={st.is_simulated ? 'warning' : 'safe'}>
                  <Radio className="w-3 h-3" />
                  {st.connection_status}
                </StatusBadge>
              </div>
            ))}
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-4">
          <Panel title="School Profile" icon={Building2} bodyClassName="p-4">
            {school ? (
              <form onSubmit={handleSaveSchool} className="space-y-3 text-xs">
                <div>
                  <label className="block text-[11px] text-[#64748B] font-semibold mb-1">School Name</label>
                  <input
                    value={schoolName}
                    onChange={(e) => setSchoolName(e.target.value)}
                    className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-[#64748B] font-semibold mb-1">Emergency Dispatch Phone</label>
                  <input
                    value={emergencyContact}
                    onChange={(e) => setEmergencyContact(e.target.value)}
                    className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px] tabular-nums text-[#64748B]">
                  <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                    Code: <strong className="text-[#1E293B]">{school.code}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                    Students: <strong className="text-[#1E293B]">{school.total_students}</strong>
                  </div>
                </div>
                <ActionButton type="submit" variant="primary" size="sm" disabled={savingSchool}>
                  {savingSchool ? 'Saving...' : 'Update School Profile'}
                </ActionButton>
              </form>
            ) : (
              <div className="text-xs text-[#64748B]">Loading school configuration...</div>
            )}
          </Panel>
        </div>

        <div className="xl:col-span-8">
          <Panel
            title={`Campus Buildings (${buildings.length})`}
            icon={Building2}
            actions={
              school && (
                <ActionButton variant="secondary" size="xs" onClick={() => setShowAddBld((p) => !p)}>
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add Building</span>
                </ActionButton>
              )
            }
            bodyClassName="p-0"
          >
            {showAddBld && (
              <form
                onSubmit={handleAddBuilding}
                className="p-3.5 bg-[#F8FAFC] border-b border-[#E2E8F0] grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs"
              >
                <input
                  required
                  placeholder="Block Name"
                  value={newBld.name}
                  onChange={(e) => setNewBld({ ...newBld, name: e.target.value })}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-[#1E293B] col-span-2"
                />
                <input
                  required
                  placeholder="Code"
                  value={newBld.block_code}
                  onChange={(e) => setNewBld({ ...newBld, block_code: e.target.value })}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-[#1E293B]"
                />
                <input
                  type="number"
                  step="any"
                  required
                  value={newBld.latitude}
                  onChange={(e) => setNewBld({ ...newBld, latitude: e.target.value })}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-[#1E293B]"
                />
                <input
                  type="number"
                  step="any"
                  required
                  value={newBld.longitude}
                  onChange={(e) => setNewBld({ ...newBld, longitude: e.target.value })}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1.5 text-[#1E293B]"
                />
                <ActionButton type="submit" variant="safe" size="xs">
                  Add
                </ActionButton>
              </form>
            )}

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
                  <tr>
                    <th className="py-2.5 px-4">Code & Name</th>
                    <th className="py-2.5 px-4">Floors / Occupancy</th>
                    <th className="py-2.5 px-4">Coordinates</th>
                    <th className="py-2.5 px-4">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {buildings.map((bld) => (
                    <tr key={bld.id} className="hover:bg-[#F8FAFC]">
                      <td className="py-3 px-4">
                        <span className="font-bold text-[#0F766E] mr-1.5">{bld.block_code}</span>
                        <span className="font-semibold text-[#1E293B]">{bld.name}</span>
                      </td>
                      <td className="py-3 px-4 text-[#1E293B] tabular-nums">
                        {bld.floors}F • {bld.occupancy} occ.
                      </td>
                      <td className="py-3 px-4 text-[#64748B] tabular-nums">
                        {Number(bld.latitude).toFixed(5)}, {Number(bld.longitude).toFixed(5)}
                      </td>
                      <td className="py-3 px-4">
                        <select
                          value={bld.status}
                          onChange={(e) =>
                            onUpdateBuilding && onUpdateBuilding(school.id, bld.id, { status: e.target.value })
                          }
                          className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B]"
                        >
                          {BUILDING_STATUSES.map((st) => (
                            <option key={st} value={st}>
                              {st}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>
      </div>

      <SustainabilityView incidents={incidents} teams={teams} resources={resources} />
    </div>
  );
}
