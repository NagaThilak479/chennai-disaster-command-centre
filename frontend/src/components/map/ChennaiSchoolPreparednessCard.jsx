import React from 'react';
import {
  AlertTriangle,
  Building2,
  Droplets,
  Flame,
  Hospital,
  MapPin,
  Route as RouteIcon,
  ShieldAlert,
  Waves,
  X,
} from 'lucide-react';
import { DataSourceTag, StatusBadge } from '../ui/CommandPrimitives';

function formatStraightDistance(item) {
  const m = item?.straight_line_distance_m ?? item?.distance_m;
  if (m === null || m === undefined) return 'n/a';
  return `${Math.round(Number(m))}m straight-line`;
}

export default function ChennaiSchoolPreparednessCard({ preparedness, onClose }) {
  if (!preparedness || !preparedness.school) return null;
  const s = preparedness.school;
  const floodInfo = preparedness.available_historical_flood_info || {};

  return (
    <div className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl p-4 space-y-3 text-xs">
      <div className="flex items-start justify-between gap-3 pb-3 border-b border-[#E2E8F0]">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <Building2 className="w-4 h-4 text-[#0F766E]" />
            <h4 className="font-bold text-sm text-[#1E293B]">{s.name}</h4>
            <StatusBadge tone="info">{s.boundary_scope}</StatusBadge>
            <DataSourceTag source="COMMUNITY_MAPPED" />
          </div>
          <p className="text-[11px] text-[#64748B] mt-0.5">
            {s.zone || 'GCC Zone Unresolved'}
            {s.ward ? ` • ${s.ward}` : ''} • {Number(s.latitude).toFixed(5)}, {Number(s.longitude).toFixed(5)}
            {' • '}Student Population: {s.student_count ?? 'Unverified (UDISE+ required)'}
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-[#64748B] hover:text-[#1E293B] hover:bg-[#F8FAFC] cursor-pointer"
            aria-label="Close school preparedness panel"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <div className="p-2.5 rounded-lg bg-[#D97706]/10 border border-[#D97706]/25 text-[#92400E] text-[11px] flex items-start gap-2">
        <ShieldAlert className="w-4 h-4 text-[#D97706] shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div>{preparedness.provenance_notice}</div>
          <div className="text-[10px] text-[#B45309]">
            Distance basis: Haversine straight-line (`straight_line_distance_m`) vs OSRM road travel (`road_travel_distance_km`) shown separately.
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-3">
        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
          <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
            <RouteIcon className="w-3.5 h-3.5 text-[#0F766E]" />
            <span>Nearby Roads ({preparedness.nearby_roads?.length || 0})</span>
          </div>
          <ul className="space-y-1 text-[11px] text-[#64748B]">
            {(preparedness.nearby_roads || []).slice(0, 4).map((r) => (
              <li key={r.geo_id} className="truncate" title={r.name}>
                • {r.name} ({formatStraightDistance(r)})
              </li>
            ))}
            {(preparedness.nearby_roads || []).length === 0 && <li>No arterial roads within search radius.</li>}
          </ul>
        </div>

        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
          <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
            <Droplets className="w-3.5 h-3.5 text-[#0284C7]" />
            <span>Water & Drainage ({(preparedness.nearby_waterbodies?.length || 0) + (preparedness.nearby_drainage?.length || 0)})</span>
          </div>
          <ul className="space-y-1 text-[11px] text-[#64748B]">
            {(preparedness.nearby_waterbodies || []).slice(0, 2).map((w) => (
              <li key={w.geo_id} className="truncate" title={w.name}>
                • Waterbody: {w.name} ({formatStraightDistance(w)})
              </li>
            ))}
            {(preparedness.nearby_drainage || []).slice(0, 2).map((d) => (
              <li key={d.geo_id} className="truncate" title={d.name}>
                • Drain: {d.name} ({formatStraightDistance(d)})
              </li>
            ))}
            {(preparedness.nearby_waterbodies || []).length === 0 &&
              (preparedness.nearby_drainage || []).length === 0 && <li>None mapped within radius.</li>}
          </ul>
        </div>

        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
          <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
            <Hospital className="w-3.5 h-3.5 text-[#DC2626]" />
            <span>Hospitals & Fire ({(preparedness.nearby_hospitals?.length || 0) + (preparedness.nearby_fire_stations?.length || 0)})</span>
          </div>
          <ul className="space-y-1 text-[11px] text-[#64748B]">
            {(preparedness.nearby_hospitals || []).slice(0, 2).map((h) => (
              <li key={h.geo_id} className="space-y-0.5">
                <div className="truncate" title={h.name}>
                  • Hospital: {h.name} ({formatStraightDistance(h)})
                </div>
                {h.road_travel_distance_km !== undefined && (
                  <div className="text-[10px] text-[#0F766E] pl-2">
                    {h.road_travel_distance_km !== null
                      ? `Road (OSRM): ${h.road_travel_distance_km} km (~${h.road_eta_minutes} min)`
                      : 'Road travel (OSRM): unavailable offline'}
                  </div>
                )}
              </li>
            ))}
            {(preparedness.nearby_fire_stations || []).slice(0, 2).map((f) => (
              <li key={f.geo_id} className="space-y-0.5 font-medium text-[#C2410C]">
                <div className="truncate" title={f.name}>
                  <Flame className="w-3 h-3 inline mr-1" />
                  {f.name} ({formatStraightDistance(f)})
                </div>
                {f.road_travel_distance_km !== undefined && (
                  <div className="text-[10px] text-[#0F766E] font-normal pl-2">
                    {f.road_travel_distance_km !== null
                      ? `Road (OSRM): ${f.road_travel_distance_km} km (~${f.road_eta_minutes} min)`
                      : 'Road travel (OSRM): unavailable offline'}
                  </div>
                )}
              </li>
            ))}
            {(preparedness.nearby_police_stations || []).slice(0, 1).map((p) => (
              <li key={p.geo_id} className="truncate text-[#1D4ED8]" title={p.name}>
                • Police: {p.name} ({formatStraightDistance(p)})
              </li>
            ))}
          </ul>
        </div>

        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
          <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
            <MapPin className="w-3.5 h-3.5 text-[#D97706]" />
            <span>Candidate Assembly Sites</span>
          </div>
          <ul className="space-y-1 text-[11px] text-[#64748B]">
            {(preparedness.candidate_assembly_locations || []).slice(0, 3).map((c) => (
              <li key={c.geo_id} className="truncate" title={c.safety_caveat}>
                • {c.name} ({formatStraightDistance(c)})
              </li>
            ))}
            {(preparedness.candidate_assembly_locations || []).length === 0 && (
              <li>No candidate parks/shelters within radius.</li>
            )}
          </ul>
          <div className="text-[10px] font-semibold text-[#B45309] flex items-start gap-1 pt-0.5">
            <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
            <span>CANDIDATE — REQUIRES SAFETY VERIFICATION (flood, drainage, capacity & access)</span>
          </div>
        </div>

        <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
          <div className="font-semibold text-[#1E293B] flex items-center gap-1.5">
            <Waves className="w-3.5 h-3.5 text-[#D97706]" />
            <span>Historical Flood Context</span>
          </div>
          <div className="text-[11px] text-[#64748B] space-y-1">
            <div>
              Official dataset:{' '}
              <strong className="text-[#1E293B]">
                {floodInfo.official_flood_dataset_status === 'AVAILABLE' ? 'AVAILABLE' : 'NOT PRESENT (0 official rows)'}
              </strong>
            </div>
            {(floodInfo.unverified_osm_flood_tags_nearby || []).length > 0 ? (
              <ul className="space-y-0.5">
                {floodInfo.unverified_osm_flood_tags_nearby.slice(0, 2).map((t) => (
                  <li key={t.geo_id} className="truncate text-[10px] text-[#B45309]">
                    • OSM tag: {t.name} ({t.straight_line_distance_m}m)
                  </li>
                ))}
              </ul>
            ) : (
              <div className="text-[10px]">No community OSM flood tags in search radius.</div>
            )}
            <div className="text-[10px] text-[#64748B] leading-snug">{floodInfo.notice}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
