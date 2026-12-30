import React, { useCallback, useEffect, useState } from 'react';
import { GraduationCap, Play, School } from 'lucide-react';
import { api } from '../services/api';
import { ActionButton, Panel, StatusBadge } from '../components/ui/CommandPrimitives';

const LEVEL_TONE = { HIGH: 'danger', MODERATE: 'warning', LOW: 'safe' };
const HAZARDS = ['FLOOD', 'WATERLOGGING', 'CYCLONE', 'TREE_FALL', 'FIRE', 'BUILDING_COLLAPSE', 'CHEMICAL', 'ELECTRICAL', 'STAMPEDE', 'MEDICAL'];

/** Chennai schools & colleges ranked by vulnerability, with a no-dispatch what-if through all six agents. */
export default function InstitutionsView({ showToast }) {
  const [data, setData] = useState(null);
  const [category, setCategory] = useState('');
  const [district, setDistrict] = useState('');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(null);
  const [hazard, setHazard] = useState('FLOOD');
  const [people, setPeople] = useState(200);
  const [preview, setPreview] = useState(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    try {
      const params = { limit: 150 };
      if (category) params.category = category;
      if (district) params.district = district;
      if (query) params.q = query;
      setData(await api.getInstitutions(params));
    } catch (e) {
      showToast?.(e.message, 'error');
    }
  }, [category, district, query, showToast]);

  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  const runPreview = async () => {
    if (!selected) return;
    setRunning(true);
    setPreview(null);
    try {
      setPreview(await api.previewInstitution({ geo_id: selected.geo_id, hazard, people_affected: Number(people) || 0 }));
    } catch (e) {
      showToast?.(e.message, 'error');
    } finally {
      setRunning(false);
    }
  };

  const items = data?.items || [];

  return (
    <div className="grid grid-cols-1 xl:grid-cols-5 gap-5">
      <Panel
        className="xl:col-span-3"
        title="Schools & Colleges — Chennai vulnerability"
        subtitle={`${data?.count ?? '…'} institutions from the OSM Chennai layer, ranked by flood exposure, water bodies and distance to fire cover`}
        icon={GraduationCap}
        bodyClassName="p-0"
      >
        <div className="p-3 flex flex-wrap gap-2 border-b border-[#E2E8F0] text-xs">
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search RMK, Gummidipoondi, name…" className="border border-[#E2E8F0] rounded-lg px-2.5 py-1 w-60" />
          <select aria-label="District" value={district} onChange={(e) => setDistrict(e.target.value)} className="border border-[#E2E8F0] rounded-lg px-2 py-1">
            <option value="">All CMA Districts</option>
            <option value="Chennai">Chennai</option>
            <option value="Tiruvallur">Tiruvallur</option>
            <option value="Chengalpattu">Chengalpattu</option>
            <option value="Kancheepuram">Kancheepuram</option>
          </select>
          <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} className="border border-[#E2E8F0] rounded-lg px-2 py-1">
            <option value="">Schools &amp; Colleges</option>
            <option value="school">Schools</option>
            <option value="college">All Colleges &amp; Universities</option>
            <option value="engineering_college">Engineering Colleges</option>
            <option value="university">Universities</option>
            <option value="medical_college">Medical Colleges</option>
            <option value="polytechnic">Polytechnics</option>
            <option value="vocational">ITI / Vocational</option>
          </select>
        </div>
        <div className="max-h-[640px] overflow-y-auto divide-y divide-[#F1F5F9]">
          {items.map((it) => (
            <button
              type="button"
              key={it.geo_id}
              onClick={() => {
                setSelected(it);
                setPreview(null);
              }}
              className={`w-full text-left px-4 py-2.5 hover:bg-[#F8FAFC] cursor-pointer ${selected?.geo_id === it.geo_id ? 'bg-[#F0FDFA]' : ''}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1E293B] min-w-0">
                  {it.category === 'college' ? <GraduationCap className="w-3.5 h-3.5 shrink-0" /> : <School className="w-3.5 h-3.5 shrink-0" />}
                  <span className="truncate">{it.name}</span>
                </div>
                <StatusBadge tone={LEVEL_TONE[it.vulnerability_level] || 'neutral'}>
                  {it.vulnerability_level} · {it.vulnerability_score}
                </StatusBadge>
              </div>
              <div className="text-[10.5px] text-[#64748B] mt-0.5">
                {it.district || it.zone || 'CMA'} {it.taluk ? `• ${it.taluk}` : ''} {it.ward ? `· ${it.ward}` : ''} · {(it.reasons || []).slice(0, 2).join(' · ')}
              </div>
              {it.active_incidents_nearby?.length > 0 && (
                <div className="text-[10.5px] text-[#DC2626] mt-0.5">{it.active_incidents_nearby.length} active incident(s) nearby</div>
              )}
            </button>
          ))}
          {items.length === 0 && <p className="p-4 text-xs text-[#64748B]">No institutions match.</p>}
        </div>
      </Panel>

      <div className="xl:col-span-2 space-y-5">
        <Panel title="What-if drill (no units dispatched)" icon={Play} bodyClassName="p-4 space-y-3 text-xs">
          {!selected ? (
            <p className="text-[#64748B]">Pick a school or college to see how the six agents would respond.</p>
          ) : (
            <>
              <div>
                <div className="font-semibold text-[#1E293B]">{selected.name}</div>
                <div className="text-[#64748B]">
                  {selected.category} · {selected.zone} · {selected.ward}
                </div>
                <ul className="mt-1.5 list-disc pl-4 text-[#475569] space-y-0.5">
                  {(selected.reasons || []).map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select aria-label="Hazard" value={hazard} onChange={(e) => setHazard(e.target.value)} className="border border-[#E2E8F0] rounded-lg px-2 py-1">
                  {HAZARDS.map((h) => (
                    <option key={h} value={h}>
                      {h.replace('_', ' ')}
                    </option>
                  ))}
                </select>
                <label className="flex items-center gap-1">
                  People
                  <input type="number" min={0} value={people} onChange={(e) => setPeople(e.target.value)} className="border border-[#E2E8F0] rounded-lg px-2 py-1 w-20" />
                </label>
                <ActionButton size="xs" variant="primary" disabled={running} onClick={runPreview}>
                  {running ? 'Running…' : 'Run six agents'}
                </ActionButton>
              </div>
            </>
          )}
        </Panel>
        {preview && (
          <Panel title="Projected response" icon={Play} bodyClassName="p-4 space-y-2">
            {preview.agents.map((a) => (
              <div key={a.step} className="p-2.5 rounded-lg border border-[#E2E8F0]">
                <div className="flex items-center justify-between text-[11px] font-semibold text-[#1E293B]">
                  <span>
                    0{a.step} · {a.agent}
                  </span>
                  <StatusBadge tone={a.status === 'OK' ? 'safe' : a.status === 'FAILED' ? 'danger' : 'warning'}>{a.status}</StatusBadge>
                </div>
                <p className="text-[11px] text-[#475569] mt-1 leading-snug">{a.summary}</p>
              </div>
            ))}
          </Panel>
        )}
      </div>
    </div>
  );
}
