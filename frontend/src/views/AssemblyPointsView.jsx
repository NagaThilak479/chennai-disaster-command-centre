import React, { useState } from 'react';
import { Flag, Plus, ShieldCheck, AlertTriangle } from 'lucide-react';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const READINESS_OPTIONS = ['READY', 'CAUTION', 'OCCUPIED', 'COMPROMISED'];

export default function AssemblyPointsView({
  school = null,
  onUpdateAssemblyPoint,
  onCreateAssemblyPoint,
}) {
  const [showAdd, setShowAdd] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [form, setForm] = useState({
    name: '',
    zone_code: '',
    latitude: school?.latitude ?? 13.0228,
    longitude: school?.longitude ?? 80.2245,
    capacity: 200,
    elevation_m: 923,
    is_covered: false,
    notes: '',
  });

  const assemblyPoints = school?.assembly_points || [];

  const getTone = (status) => {
    if (status === 'READY') return 'safe';
    if (status === 'COMPROMISED') return 'danger';
    return 'warning';
  };

  const handleStatusChange = async (apId, readiness_status) => {
    if (!onUpdateAssemblyPoint || !school) return;
    setBusyId(apId);
    try {
      await onUpdateAssemblyPoint(school.id, apId, { readiness_status });
    } finally {
      setBusyId(null);
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!onCreateAssemblyPoint || !school) return;
    await onCreateAssemblyPoint(school.id, {
      ...form,
      latitude: Number(form.latitude),
      longitude: Number(form.longitude),
      capacity: Number(form.capacity),
      elevation_m: form.elevation_m !== '' ? Number(form.elevation_m) : null,
    });
    setShowAdd(false);
    setForm({
      name: '',
      zone_code: '',
      latitude: school.latitude,
      longitude: school.longitude,
      capacity: 200,
      elevation_m: 923,
      is_covered: false,
      notes: '',
    });
  };

  return (
    <div className="space-y-5">
      <Panel
        title="Designated Assembly Points"
        subtitle="Muster zones, structural shelter coverage, occupant capacity, and hazard readiness"
        icon={Flag}
        actions={
          school && (
            <ActionButton variant="primary" size="sm" onClick={() => setShowAdd((p) => !p)}>
              <Plus className="w-3.5 h-3.5" />
              <span>Add Assembly Point</span>
            </ActionButton>
          )
        }
        bodyClassName="p-4 space-y-4"
      >
        {showAdd && (
          <form
            onSubmit={handleCreate}
            className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs"
          >
            <input
              required
              placeholder="Zone Name (e.g. South Lawn)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
            />
            <input
              required
              placeholder="Code (e.g. AP-SOUTH)"
              value={form.zone_code}
              onChange={(e) => setForm({ ...form, zone_code: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
            />
            <input
              type="number"
              required
              min={1}
              placeholder="Capacity"
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
            />
            <input
              type="number"
              step="any"
              required
              placeholder="Latitude"
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
            />
            <input
              type="number"
              step="any"
              required
              placeholder="Longitude"
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B]"
            />
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-[#1E293B]">
                <input
                  type="checkbox"
                  checked={form.is_covered}
                  onChange={(e) => setForm({ ...form, is_covered: e.target.checked })}
                />
                Covered Shelter
              </label>
              <ActionButton type="submit" variant="safe" size="sm">
                Save Zone
              </ActionButton>
            </div>
          </form>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {assemblyPoints.map((ap) => (
            <div
              key={ap.id}
              className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-3 text-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11px] font-bold text-[#0F766E] uppercase">{ap.zone_code}</div>
                  <div className="text-sm font-bold text-[#1E293B] truncate">{ap.name}</div>
                </div>
                <StatusBadge tone={getTone(ap.readiness_status)}>{ap.readiness_status}</StatusBadge>
              </div>

              <div className="grid grid-cols-2 gap-2 text-[11px] tabular-nums">
                <div className="p-2.5 rounded-lg bg-[#FFFFFF] border border-[#E2E8F0]">
                  <div className="text-[#64748B]">Capacity</div>
                  <div className="font-bold text-[#1E293B]">{ap.capacity} persons</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[#FFFFFF] border border-[#E2E8F0]">
                  <div className="text-[#64748B]">Elevation</div>
                  <div className="font-bold text-[#1E293B]">
                    {ap.elevation_m !== null && ap.elevation_m !== undefined ? `${ap.elevation_m} m` : '—'}
                  </div>
                </div>
              </div>

              <div className="text-[11px] text-[#64748B] space-y-1">
                <div className="flex items-center gap-1.5">
                  {ap.readiness_status === 'COMPROMISED' ? (
                    <AlertTriangle className="w-3.5 h-3.5 text-[#DC2626] shrink-0" />
                  ) : (
                    <ShieldCheck className="w-3.5 h-3.5 text-[#15803D] shrink-0" />
                  )}
                  <span className="text-[#1E293B] font-medium">
                    {ap.is_covered ? 'Covered weather shelter' : 'Open high-ground muster'}
                  </span>
                </div>
                <div className="tabular-nums">
                  Coords: {Number(ap.latitude).toFixed(5)}, {Number(ap.longitude).toFixed(5)}
                </div>
                {ap.notes && <p className="leading-snug">{ap.notes}</p>}
              </div>

              <div className="pt-2.5 border-t border-[#E2E8F0] flex items-center justify-between gap-2">
                <span className="text-[11px] text-[#64748B] font-medium">Status Control:</span>
                <select
                  disabled={busyId === ap.id}
                  value={ap.readiness_status}
                  onChange={(e) => handleStatusChange(ap.id, e.target.value)}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B] cursor-pointer"
                >
                  {READINESS_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
