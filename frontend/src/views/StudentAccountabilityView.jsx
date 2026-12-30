import React, { useMemo, useState } from 'react';
import { ClipboardCheck, RotateCcw, CheckCircle2, AlertTriangle, Plus } from 'lucide-react';
import { ActionButton, MetricTile, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

export default function StudentAccountabilityView({
  school = null,
  selectedIncident = null,
  onUpdateClassroom,
  onResetClassrooms,
  onCreateClassroom,
}) {
  const [busyId, setBusyId] = useState(null);
  const [showAdd, setShowAdd] = useState(false);
  const [newRoom, setNewRoom] = useState({
    room_name: '',
    grade_or_dept: '',
    teacher_name: '',
    expected_students: 30,
  });

  const classrooms = useMemo(() => school?.classrooms || [], [school]);
  const assemblyPoints = useMemo(() => school?.assembly_points || [], [school]);

  const totals = useMemo(() => {
    const expected = classrooms.reduce((s, r) => s + (Number(r.expected_students) || 0), 0);
    const accounted = classrooms.reduce((s, r) => s + (Number(r.accounted_students) || 0), 0);
    const missing = classrooms.reduce((s, r) => s + (Number(r.missing_students) || 0), 0);
    const unverified = classrooms.filter((r) => r.status === 'UNVERIFIED').length;
    return { expected, accounted, missing, unverified };
  }, [classrooms]);

  const handlePatch = async (roomId, patch) => {
    if (!onUpdateClassroom || !school) return;
    setBusyId(roomId);
    try {
      await onUpdateClassroom(school.id, roomId, {
        ...patch,
        incident_id: selectedIncident?.id ?? null,
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!onCreateClassroom || !school) return;
    await onCreateClassroom(school.id, {
      ...newRoom,
      expected_students: Number(newRoom.expected_students) || 0,
    });
    setShowAdd(false);
    setNewRoom({ room_name: '', grade_or_dept: '', teacher_name: '', expected_students: 30 });
  };

  const getStatusTone = (status) => {
    if (status === 'SAFE_AT_ASSEMBLY') return 'safe';
    if (status === 'MISSING_REPORTED') return 'danger';
    if (status === 'EVACUATING') return 'warning';
    return 'neutral';
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <MetricTile
          label="Expected Roster"
          value={totals.expected}
          unit="students"
          subtext={`${classrooms.length} registered classrooms`}
          tone="info"
          icon={ClipboardCheck}
        />
        <MetricTile
          label="Accounted at Assembly"
          value={totals.accounted}
          unit={`/ ${totals.expected}`}
          subtext="Updated only via explicit staff roll-call"
          tone={totals.accounted === totals.expected && totals.expected > 0 ? 'safe' : 'info'}
          icon={CheckCircle2}
        />
        <MetricTile
          label="Missing / Unaccounted"
          value={totals.missing}
          subtext={totals.missing > 0 ? 'Immediate sweep required' : 'No missing students reported'}
          tone={totals.missing > 0 ? 'danger' : 'safe'}
          icon={AlertTriangle}
        />
        <MetricTile
          label="Unverified Rooms"
          value={totals.unverified}
          unit={`/ ${classrooms.length}`}
          subtext="Awaiting teacher check-in"
          tone={totals.unverified > 0 ? 'warning' : 'safe'}
          icon={ClipboardCheck}
        />
      </div>

      <Panel
        title="Classroom Evacuation Roll-Call"
        subtitle="SQLite-persisted headcount verification (never auto-completed or fabricated)"
        icon={ClipboardCheck}
        actions={
          school && (
            <div className="flex items-center gap-2">
              <ActionButton variant="secondary" size="xs" onClick={() => setShowAdd((p) => !p)}>
                <Plus className="w-3.5 h-3.5" />
                <span>Add Room</span>
              </ActionButton>
              <ActionButton
                variant="warning"
                size="xs"
                onClick={() => onResetClassrooms && onResetClassrooms(school.id)}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset Drill Roll-Call</span>
              </ActionButton>
            </div>
          )
        }
        bodyClassName="p-0"
      >
        {showAdd && (
          <form
            onSubmit={handleCreate}
            className="p-4 bg-[#F8FAFC] border-b border-[#E2E8F0] grid grid-cols-1 sm:grid-cols-5 gap-2.5 text-xs"
          >
            <input
              required
              placeholder="Room (e.g. Lab C-102)"
              value={newRoom.room_name}
              onChange={(e) => setNewRoom({ ...newRoom, room_name: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-[#1E293B]"
            />
            <input
              required
              placeholder="Grade / Dept"
              value={newRoom.grade_or_dept}
              onChange={(e) => setNewRoom({ ...newRoom, grade_or_dept: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-[#1E293B]"
            />
            <input
              placeholder="Teacher Lead"
              value={newRoom.teacher_name}
              onChange={(e) => setNewRoom({ ...newRoom, teacher_name: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-[#1E293B]"
            />
            <input
              type="number"
              min={0}
              required
              value={newRoom.expected_students}
              onChange={(e) => setNewRoom({ ...newRoom, expected_students: e.target.value })}
              className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3 py-1.5 text-[#1E293B]"
            />
            <ActionButton type="submit" variant="safe" size="sm">
              Save Classroom
            </ActionButton>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] uppercase text-[10px] tracking-wider border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2.5 px-4">Room & Grade</th>
                <th className="py-2.5 px-4">Teacher Lead</th>
                <th className="py-2.5 px-4">Assembly Zone</th>
                <th className="py-2.5 px-4">Accounted / Expected</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4 text-right">Roll-Call Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {classrooms.map((room) => (
                <tr key={room.id} className="hover:bg-[#F8FAFC]">
                  <td className="py-3 px-4">
                    <div className="font-bold text-[#1E293B]">{room.room_name}</div>
                    <div className="text-[11px] text-[#64748B]">{room.grade_or_dept}</div>
                  </td>
                  <td className="py-3 px-4 text-[#1E293B]">{room.teacher_name || '—'}</td>
                  <td className="py-3 px-4">
                    <select
                      disabled={busyId === room.id}
                      value={room.assembly_point_id ?? ''}
                      onChange={(e) =>
                        handlePatch(room.id, {
                          assembly_point_id: e.target.value ? Number(e.target.value) : null,
                        })
                      }
                      className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-xs text-[#1E293B]"
                    >
                      <option value="">Unassigned</option>
                      {assemblyPoints.map((ap) => (
                        <option key={ap.id} value={ap.id}>
                          {ap.zone_code}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="py-3 px-4 tabular-nums">
                    <div className="flex items-center gap-1.5">
                      <input
                        type="number"
                        min={0}
                        max={room.expected_students}
                        disabled={busyId === room.id}
                        value={room.accounted_students}
                        onChange={(e) => {
                          const val = Math.max(0, Math.min(room.expected_students, Number(e.target.value) || 0));
                          handlePatch(room.id, {
                            accounted_students: val,
                            missing_students: Math.max(0, room.expected_students - val),
                            status: val === room.expected_students ? 'SAFE_AT_ASSEMBLY' : 'EVACUATING',
                          });
                        }}
                        className="w-16 bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-2 py-1 text-xs text-[#1E293B]"
                      />
                      <span className="text-[#64748B]">/ {room.expected_students}</span>
                      {room.missing_students > 0 && (
                        <span className="text-[#DC2626] font-semibold">({room.missing_students} missing)</span>
                      )}
                    </div>
                  </td>
                  <td className="py-3 px-4">
                    <StatusBadge tone={getStatusTone(room.status)}>{room.status}</StatusBadge>
                  </td>
                  <td className="py-3 px-4 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <ActionButton
                        variant="safe"
                        size="xs"
                        disabled={busyId === room.id}
                        onClick={() =>
                          handlePatch(room.id, {
                            accounted_students: room.expected_students,
                            missing_students: 0,
                            status: 'SAFE_AT_ASSEMBLY',
                            verified_by: room.teacher_name || 'Campus Warden',
                          })
                        }
                      >
                        Mark Safe
                      </ActionButton>
                      <ActionButton
                        variant="danger"
                        size="xs"
                        disabled={busyId === room.id}
                        onClick={() =>
                          handlePatch(room.id, {
                            missing_students: Math.max(1, room.expected_students - room.accounted_students),
                            status: 'MISSING_REPORTED',
                          })
                        }
                      >
                        Flag Missing
                      </ActionButton>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
