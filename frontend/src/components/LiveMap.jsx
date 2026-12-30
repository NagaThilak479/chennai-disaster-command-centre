import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  MapContainer,
  Marker,
  Popup,
  Polyline,
  Polygon,
  Circle,
  CircleMarker,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import {
  Navigation,
  AlertTriangle,
  ShieldAlert,
  Truck,
  Crosshair,
  Layers,
  Route as RouteIcon,
  Search,
  MapPin,
  Loader2,
} from 'lucide-react';
import { ActionButton, DataSourceTag } from './ui/CommandPrimitives';
import TileLayerWithFallback from './map/TileLayerWithFallback';
import ChennaiGisOverlay from './map/ChennaiGisOverlay';
import ChennaiSchoolPreparednessCard from './map/ChennaiSchoolPreparednessCard';
import { MapResizeObserver } from './map/MapViewportUtils';
import EmergencyTruckMarker from './map/EmergencyTruckMarker';
import { api } from '../services/api';
import { fetchChennaiLayerCached, fetchCmaBoundaryCached } from '../services/gisCache';

const DEFAULT_CENTER = [13.06, 80.10];

const CMA_REGION_PRESETS = [
  { key: 'full_cma', label: 'Jump: Full CMA Region', lat: 13.06, lng: 80.10, zoom: 10 },
  { key: 'gummidipoondi', label: 'North: Gummidipoondi / Kavaraipettai (RMK)', lat: 13.360, lng: 80.143, zoom: 14 },
  { key: 'ponneri_minjur', label: 'North: Ponneri / Minjur / RMKCET', lat: 13.320, lng: 80.190, zoom: 13 },
  { key: 'red_hills', label: 'North: Red Hills / Puzhal', lat: 13.192, lng: 80.185, zoom: 14 },
  { key: 'tiruvallur', label: 'West: Tiruvallur', lat: 13.143, lng: 79.909, zoom: 13 },
  { key: 'avadi', label: 'West: Avadi / Pattabiram', lat: 13.114, lng: 80.097, zoom: 14 },
  { key: 'poonamallee', label: 'West: Poonamallee / Thiruverkadu', lat: 13.055, lng: 80.112, zoom: 14 },
  { key: 'sriperumbudur', label: 'West: Sriperumbudur / Oragadam', lat: 12.967, lng: 79.942, zoom: 13 },
  { key: 'central_chennai', label: 'Central Chennai', lat: 13.082, lng: 80.262, zoom: 13 },
  { key: 'tambaram', label: 'South: Tambaram / Pallavaram', lat: 12.925, lng: 80.125, zoom: 13 },
  { key: 'maraimalai', label: 'South: Maraimalai Nagar / Guduvanchery', lat: 12.796, lng: 80.025, zoom: 14 },
  { key: 'chengalpattu', label: 'South: Chengalpattu / Thiruporur', lat: 12.692, lng: 79.976, zoom: 13 },
];

function isInChennaiBounds(lat, lng) {
  const fLat = Number(lat);
  const fLng = Number(lng);
  return Number.isFinite(fLat) && Number.isFinite(fLng) && fLat >= 12.56 && fLat <= 13.56 && fLng >= 79.72 && fLng <= 80.38;
}

function makeBadgeIcon(bgHex, borderHex, labelHtml, pulse = false) {
  return L.divIcon({
    className: 'custom-div-icon',
    html: `<div style="position:relative;display:flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:9999px;background:${bgHex};border:2px solid ${borderHex};color:#fff;font-weight:700;font-size:10px;font-family:Inter,sans-serif;box-shadow:0 2px 8px ${bgHex}66;">${pulse
      ? `<span style="position:absolute;inset:-4px;border-radius:9999px;border:2px solid ${bgHex};opacity:0.45;"></span>`
      : ''
      }${labelHtml}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -13],
  });
}

const selectedIncidentIcon = makeBadgeIcon('#ef4444', '#fecaca', '!', true);
const secondaryIncidentIcon = makeBadgeIcon('#f59e0b', '#fde68a', 'H', false);
const teamIcon = makeBadgeIcon('#0F766E', '#CCFBF1', 'R', false);
const blockageIcon = makeBadgeIcon('#ea580c', '#fed7aa', 'X', true);
const assemblyReadyIcon = makeBadgeIcon('#10b981', '#a7f3d0', 'AP', false);
const assemblyCautionIcon = makeBadgeIcon('#f59e0b', '#fde68a', 'AP', false);
const assemblyBlockedIcon = makeBadgeIcon('#ef4444', '#fecaca', 'AP', false);
const corsStationIcon = makeBadgeIcon('#3b82f6', '#93c5fd', 'CR', false);
const positionFixIcon = makeBadgeIcon('#0ea5e9', '#e0f2fe', '+', true);

function parseCoordsArray(rawJson) {
  if (!rawJson) return [];
  try {
    const parsed = typeof rawJson === 'string' ? JSON.parse(rawJson) : rawJson;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (pt) =>
          Array.isArray(pt) &&
          pt.length >= 2 &&
          Number.isFinite(Number(pt[0])) &&
          Number.isFinite(Number(pt[1]))
      )
      .map((pt) => [Number(pt[0]), Number(pt[1])]);
  } catch {
    return [];
  }
}

function parseRouteCoordinates(route, fallbackStart, fallbackEnd) {
  const parsed = parseCoordsArray(route?.geometry_json);
  if (parsed.length >= 2) return parsed;
  if (fallbackStart && fallbackEnd) return [fallbackStart, fallbackEnd];
  return [];
}

function AutoFitBounds({ bounds, fitKey, recenterSeq }) {
  const map = useMap();
  const lastKeyRef = useRef(null);
  const lastRecenterRef = useRef(recenterSeq);

  useEffect(() => {
    if (!bounds || bounds.length === 0) return;
    const manualRecenter = lastRecenterRef.current !== recenterSeq;
    if (!manualRecenter && lastKeyRef.current === fitKey) return;
    lastKeyRef.current = fitKey;
    lastRecenterRef.current = recenterSeq;

    if (bounds.length === 1) {
      const isChennaiOverview = bounds[0][0] === DEFAULT_CENTER[0] && bounds[0][1] === DEFAULT_CENTER[1];
      map.setView(bounds[0], isChennaiOverview ? 10 : 16, { animate: false });
    } else {
      map.fitBounds(bounds, { padding: [42, 42], maxZoom: 18, animate: false });
    }
  }, [bounds, fitKey, recenterSeq, map]);

  useEffect(() => {
    return () => {
      try {
        map?.stop?.();
      } catch {
        // Ignore cleanup errors if map already disposed
      }
    };
  }, [map]);

  return null;
}

function FlyToTarget({ target }) {
  const map = useMap();
  useEffect(() => {
    if (!target || !Number.isFinite(target.lat) || !Number.isFinite(target.lng)) return;
    map.setView([target.lat, target.lng], target.zoom || 15, { animate: false });
  }, [target, map]);
  return null;
}

function LiveMap({
  incident,
  focusedComplaint = null,
  incidents = [],
  complaints = [],
  teams = [],
  sensors = [],
  school = null,
  positioningStatus = null,
  isBlocked = false,
  onSimulateBlockage,
  onPlanEvacuation,
  onCaptureBrowserGps,
  onSimulateCors,
  heightClass = 'h-[520px]',
}) {
  const [baseLayer, setBaseLayer] = useState('street');
  const [tileStatus, setTileStatus] = useState('ok');
  const [layers, setLayers] = useState({
    campus: true,
    evacuation: true,
    hazards: true,
    rescue: true,
    sensors: true,
    positioning: true,
  });

  // Chennai Master GIS overlay state (Full CMA 5,904 sq km active by default + clustered)
  const [chennaiLayers, setChennaiLayers] = useState({
    zones: true,
    wards: false,
    cma: true,
    schools: true,
    roads: false,
    hospitals: true,
    fire_stations: true,
    police_stations: true,
    government_buildings: true,
    public_gathering_venues: true,
    transport_hubs: true,
    industrial_utilities: true,
    waterbodies: false,
    drainage: false,
    flood_zones: false,
    osm_flood_tags: false,
    shelters: true,
    parks: false,
    localities: false,
  });
  const [boundaryScope, setBoundaryScope] = useState('CMA');
  const [selectedZone, setSelectedZone] = useState('');
  const [selectedDistrict, setSelectedDistrict] = useState('');
  const [educationCategory, setEducationCategory] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchMode, setSearchMode] = useState('schools');
  const [viewportFilter, setViewportFilter] = useState({ bbox: null, zoom: 12 });
  const [gisData, setGisData] = useState({
    zones: [],
    wards: [],
    localities: [],
    schools: [],
    roads: [],
    hospitals: [],
    fire_stations: [],
    police_stations: [],
    government_buildings: [],
    public_gathering_venues: [],
    transport_hubs: [],
    industrial_utilities: [],
    waterbodies: [],
    drainage: [],
    flood_zones: [],
    osm_flood_tags: [],
    shelters: [],
    parks: [],
  });
  const [cmaBoundary, setCmaBoundary] = useState(null);
  const cmaLoadedRef = useRef(false);
  const [gisLoading, setGisLoading] = useState(false);
  const [gisError, setGisError] = useState('');
  const [floodNotice, setFloodNotice] = useState('');
  const [flyTarget, setFlyTarget] = useState(null);
  const [preparedness, setPreparedness] = useState(null);
  const [focusOperationalCampus, setFocusOperationalCampus] = useState(false);
  const [recenterSeq, setRecenterSeq] = useState(0);
  const loadedFilterMetaRef = useRef(new Map());
  const layerReqSeqRef = useRef(0);

  const toggleLayer = useCallback(
    (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] })),
    []
  );
  const toggleChennaiLayer = useCallback(
    (key) => setChennaiLayers((prev) => ({ ...prev, [key]: !prev[key] })),
    []
  );

  const incidentList = useMemo(() => {
    if (Array.isArray(incidents) && incidents.length > 0) return incidents;
    return incident ? [incident] : [];
  }, [incidents, incident]);

  const activeIncident = incident || incidentList[0] || null;
  const buildings = useMemo(() => school?.buildings || [], [school]);
  const assemblyPoints = useMemo(() => school?.assembly_points || [], [school]);
  const evacuationRoutes = useMemo(() => school?.evacuation_routes || [], [school]);
  const corsStations = useMemo(
    () => positioningStatus?.cors_stations || school?.cors_stations || [],
    [positioningStatus, school]
  );
  const latestPosition = positioningStatus?.latest_reading || null;

  const complaintCoords = useMemo(() => {
    if (
      focusedComplaint &&
      focusedComplaint.latitude !== null &&
      focusedComplaint.latitude !== undefined &&
      focusedComplaint.longitude !== null &&
      focusedComplaint.longitude !== undefined &&
      Number.isFinite(Number(focusedComplaint.latitude)) &&
      Number.isFinite(Number(focusedComplaint.longitude))
    ) {
      return [Number(focusedComplaint.latitude), Number(focusedComplaint.longitude)];
    }
    return null;
  }, [focusedComplaint]);

  const incidentCoords = useMemo(() => {
    if (complaintCoords) {
      return complaintCoords;
    }
    if (
      activeIncident &&
      Number.isFinite(Number(activeIncident.latitude)) &&
      Number.isFinite(Number(activeIncident.longitude))
    ) {
      return [Number(activeIncident.latitude), Number(activeIncident.longitude)];
    }
    if (school && Number.isFinite(Number(school.latitude)) && Number.isFinite(Number(school.longitude))) {
      return [Number(school.latitude), Number(school.longitude)];
    }
    return DEFAULT_CENTER;
  }, [complaintCoords, activeIncident, school]);

  const routes = useMemo(() => activeIncident?.routes || [], [activeIncident]);
  const primaryRoute = useMemo(() => {
    if (routes.length === 0) return null;
    return [...routes].sort((a, b) => (b.id || 0) - (a.id || 0))[0];
  }, [routes]);

  const assignedTeams = useMemo(() => {
    const assignments = activeIncident?.team_assignments || [];
    if (assignments.length > 0) {
      return assignments.map((a) => a.team).filter(Boolean);
    }
    return [];
  }, [activeIncident]);

  const originTeam = assignedTeams[0] || teams[0] || null;
  const originCoords = useMemo(() => {
    if (originTeam && Number.isFinite(Number(originTeam.latitude)) && Number.isFinite(Number(originTeam.longitude))) {
      return [Number(originTeam.latitude), Number(originTeam.longitude)];
    }
    return [incidentCoords[0] - 0.004, incidentCoords[1] - 0.004];
  }, [originTeam, incidentCoords]);

  const routePath = useMemo(() => {
    if (!activeIncident || activeIncident.status === 'RESOLVED') return [];
    return parseRouteCoordinates(primaryRoute, originCoords, incidentCoords);
  }, [activeIncident, primaryRoute, originCoords, incidentCoords]);

  const effectiveBlocked = Boolean(isBlocked || primaryRoute?.is_blocked);
  const blockagePoint = useMemo(() => {
    if (!effectiveBlocked || routePath.length < 2) return null;
    return routePath[Math.floor(routePath.length / 2)];
  }, [effectiveBlocked, routePath]);

  const activeIncidentInChennai = activeIncident && isInChennaiBounds(activeIncident.latitude, activeIncident.longitude);
  const schoolInChennai = school && isInChennaiBounds(school.latitude, school.longitude);
  const showOutsideChennaiHint = Boolean((activeIncident && !activeIncidentInChennai) || (school && !schoolInChennai));

  const fitBoundsList = useMemo(() => {
    const pts = [];
    if (complaintCoords) {
      pts.push(complaintCoords);
      const track = focusedComplaint?.response_track;
      if (
        track?.gps_available &&
        Number.isFinite(Number(track.current_latitude)) &&
        Number.isFinite(Number(track.current_longitude))
      ) {
        pts.push([Number(track.current_latitude), Number(track.current_longitude)]);
      }
      return pts;
    }
    if (focusOperationalCampus) {
      if (school) {
        buildings.forEach((b) => {
          if (Number.isFinite(Number(b.latitude)) && Number.isFinite(Number(b.longitude))) {
            pts.push([Number(b.latitude), Number(b.longitude)]);
          }
        });
        assemblyPoints.forEach((ap) => {
          if (Number.isFinite(Number(ap.latitude)) && Number.isFinite(Number(ap.longitude))) {
            pts.push([Number(ap.latitude), Number(ap.longitude)]);
          }
        });
      }
      if (pts.length === 0) {
        if (activeIncident) pts.push(incidentCoords);
        if (originCoords) pts.push(originCoords);
        routePath.forEach((p) => pts.push(p));
      }
    }
    return pts.length > 0 ? pts : [DEFAULT_CENTER];
  }, [complaintCoords, focusedComplaint, focusOperationalCampus, school, buildings, assemblyPoints, activeIncident, incidentCoords, originCoords, routePath]);

  const fitKey = `${focusOperationalCampus ? 'campus' : 'chennai'}-${focusedComplaint?.complaint_ref || 'nocmp'}-${school?.id || 'nosch'}-${activeIncident?.id || 'none'}-${evacuationRoutes.length}-${effectiveBlocked ? 'blk' : 'clr'}`;

  // Fetch only newly enabled or filter-changed Chennai GIS layers (cached & deduplicated)
  useEffect(() => {
    let active = true;
    const reqSeq = ++layerReqSeqRef.current;

    const useViewportBbox = viewportFilter.zoom >= 13 && viewportFilter.bbox;
    const layerConfig = [
      { key: 'zones', slug: 'zones', limit: 30, includeGeometry: true, zoneFilterable: false },
      { key: 'wards', slug: 'wards', limit: 220, includeGeometry: true, zoneFilterable: true },
      { key: 'localities', slug: 'localities', limit: 800, includeGeometry: false, zoneFilterable: true },
      { key: 'schools', slug: 'schools', limit: boundaryScope === 'CMA' ? 7500 : 3000, includeGeometry: false, zoneFilterable: true, viewportAware: true },
      { key: 'roads', slug: 'roads', limit: selectedZone ? 1400 : 450, includeGeometry: true, zoneFilterable: true },
      { key: 'hospitals', slug: 'hospitals', limit: boundaryScope === 'CMA' ? 3500 : 1500, includeGeometry: false, zoneFilterable: true, viewportAware: true },
      { key: 'fire_stations', slug: 'fire-stations', limit: 150, includeGeometry: false, zoneFilterable: true },
      { key: 'police_stations', slug: 'police-stations', limit: 400, includeGeometry: false, zoneFilterable: true },
      { key: 'government_buildings', slug: 'government-buildings', limit: boundaryScope === 'CMA' ? 2500 : 1000, includeGeometry: false, zoneFilterable: true, viewportAware: true },
      { key: 'public_gathering_venues', slug: 'public-gathering-venues', limit: boundaryScope === 'CMA' ? 6000 : 2500, includeGeometry: false, zoneFilterable: true, viewportAware: true },
      { key: 'transport_hubs', slug: 'transport-hubs', limit: 1500, includeGeometry: false, zoneFilterable: true },
      { key: 'industrial_utilities', slug: 'industrial-utilities', limit: 3500, includeGeometry: false, zoneFilterable: true, viewportAware: true },
      { key: 'waterbodies', slug: 'waterbodies', limit: 800, includeGeometry: false, zoneFilterable: true },
      { key: 'drainage', slug: 'drainage', limit: 400, includeGeometry: false, zoneFilterable: true },
      { key: 'shelters', slug: 'shelters', limit: 250, includeGeometry: false, zoneFilterable: true },
      { key: 'parks', slug: 'parks', limit: 600, includeGeometry: false, zoneFilterable: true },
    ];

    async function loadChennaiLayers() {
      const toFetch = layerConfig.filter((cfg) => {
        if (!chennaiLayers[cfg.key]) return false;
        const catMatchesTarget =
          (cfg.key === 'schools' && searchMode === 'schools') ||
          (cfg.key === 'hospitals' && searchMode === 'hospitals') ||
          (cfg.key === 'public_gathering_venues' && searchMode === 'public-gathering-venues') ||
          (cfg.key === 'transport_hubs' && searchMode === 'transport-hubs') ||
          (cfg.key === 'industrial_utilities' && searchMode === 'industrial-utilities');
        const catSig = catMatchesTarget ? educationCategory : '';
        const distSig = cfg.zoneFilterable ? selectedDistrict : '';
        const bboxSig = cfg.viewportAware && useViewportBbox ? viewportFilter.bbox : '';
        const filterSig = `${boundaryScope}|${cfg.zoneFilterable ? selectedZone : ''}|${distSig}|${catSig}|${bboxSig}`;
        return loadedFilterMetaRef.current.get(cfg.key) !== filterSig;
      });

      const needFlood = chennaiLayers.flood_zones || chennaiLayers.osm_flood_tags;
      const floodSig = `${boundaryScope}|${selectedZone}|${chennaiLayers.osm_flood_tags ? '1' : '0'}`;
      const shouldFetchFlood = needFlood && loadedFilterMetaRef.current.get('flood_zones') !== floodSig;
      const shouldFetchCma = chennaiLayers.cma && !cmaLoadedRef.current;

      if (toFetch.length === 0 && !shouldFetchFlood && !shouldFetchCma) return;

      setGisLoading(true);
      setGisError('');
      try {
        const updates = {};
        const nextMeta = [];

        await Promise.all(
          toFetch.map(async (cfg) => {
            const catMatchesTarget =
              (cfg.key === 'schools' && searchMode === 'schools') ||
              (cfg.key === 'hospitals' && searchMode === 'hospitals') ||
              (cfg.key === 'public_gathering_venues' && searchMode === 'public-gathering-venues') ||
              (cfg.key === 'transport_hubs' && searchMode === 'transport-hubs') ||
              (cfg.key === 'industrial_utilities' && searchMode === 'industrial-utilities');
            const catSig = catMatchesTarget ? educationCategory : '';
            const distSig = cfg.zoneFilterable ? selectedDistrict : '';
            const bboxSig = cfg.viewportAware && useViewportBbox ? viewportFilter.bbox : '';
            const data = await fetchChennaiLayerCached(cfg.slug, {
              scope: boundaryScope,
              zone: cfg.zoneFilterable ? selectedZone || undefined : undefined,
              district: distSig || undefined,
              category: catSig || undefined,
              bbox: bboxSig || undefined,
              limit: cfg.limit,
              include_geometry: cfg.includeGeometry,
            });
            updates[cfg.key] = data.items || [];
            nextMeta.push([cfg.key, `${boundaryScope}|${cfg.zoneFilterable ? selectedZone : ''}|${distSig}|${catSig}|${bboxSig}`]);
          })
        );

        if (shouldFetchFlood) {
          const floodRes = await fetchChennaiLayerCached('flood-zones', {
            scope: boundaryScope,
            zone: selectedZone || undefined,
            include_unverified_osm_tags: chennaiLayers.osm_flood_tags,
            limit: 100,
          });
          updates.flood_zones = floodRes.items || [];
          updates.osm_flood_tags = floodRes.unverified_osm_flood_tags?.features || [];
          nextMeta.push(['flood_zones', floodSig]);
          if (active && reqSeq === layerReqSeqRef.current) {
            setFloodNotice(floodRes.official_data_notice || '');
          }
        }

        if (shouldFetchCma) {
          const cmaRes = await fetchCmaBoundaryCached();
          if (active && reqSeq === layerReqSeqRef.current) {
            cmaLoadedRef.current = true;
            setCmaBoundary(cmaRes);
          }
        }

        if (active && reqSeq === layerReqSeqRef.current) {
          nextMeta.forEach(([k, v]) => loadedFilterMetaRef.current.set(k, v));
          if (Object.keys(updates).length > 0) {
            setGisData((prev) => ({ ...prev, ...updates }));
          }
        }
      } catch (err) {
        if (active && reqSeq === layerReqSeqRef.current) {
          setGisError(err.message || 'Failed to load Chennai GIS layer data.');
        }
      } finally {
        if (active && reqSeq === layerReqSeqRef.current) {
          setGisLoading(false);
        }
      }
    }

    loadChennaiLayers();
    return () => {
      active = false;
    };
  }, [chennaiLayers, boundaryScope, selectedZone, selectedDistrict, educationCategory, searchMode, viewportFilter]);

  const handleInspectSchool = useCallback(async (schoolId) => {
    setGisLoading(true);
    setGisError('');
    try {
      const res = await api.getChennaiSchoolPreparedness(schoolId, { radius_m: 2000 });
      setPreparedness(res);
      if (res?.school?.latitude && res?.school?.longitude) {
        setFlyTarget({ lat: Number(res.school.latitude), lng: Number(res.school.longitude), zoom: 15, ts: Date.now() });
      }
    } catch (err) {
      setGisError(err.message || 'Failed to load school disaster preparedness context.');
    } finally {
      setGisLoading(false);
    }
  }, []);

  const handleChennaiSearch = async (e) => {
    e?.preventDefault?.();
    const q = searchQuery.trim();
    if (!q && !selectedZone && !selectedDistrict) return;
    setGisLoading(true);
    setGisError('');
    try {
      const searchParams = {
        q: q || undefined,
        zone: selectedZone || undefined,
        district: selectedDistrict || undefined,
        category: educationCategory || undefined,
        scope: boundaryScope,
        limit: 10,
        include_geometry: false,
      };
      let res = await api.getGeographyLayer(searchMode, searchParams);
      let first = (res.items || [])[0];
      if (!first && boundaryScope === 'GCC' && !selectedZone) {
        // Automatically widen search to expanded CMA so Tiruvallur / Chengalpattu / Kancheepuram facilities resolve
        res = await api.getGeographyLayer(searchMode, { ...searchParams, scope: 'CMA' });
        first = (res.items || [])[0];
        if (first) setBoundaryScope('CMA');
      }
      if (!first) {
        setGisError(`No matching Chennai ${searchMode} record found for "${q || selectedDistrict || selectedZone}".`);
        return;
      }
      setFlyTarget({ lat: Number(first.latitude), lng: Number(first.longitude), zoom: searchMode === 'wards' ? 14 : 15, ts: Date.now() });
      const layerStateKey = searchMode.replace(/-/g, '_');
      setChennaiLayers((prev) => ({ ...prev, [layerStateKey]: true }));
      if (searchMode === 'schools') {
        await handleInspectSchool(first.id);
      }
    } catch (err) {
      setGisError(err.message || 'Chennai geospatial search failed.');
    } finally {
      setGisLoading(false);
    }
  };

  const getSensorColor = (alertLevel) => {
    const lvl = (alertLevel || 'NORMAL').toUpperCase();
    if (lvl === 'CRITICAL') return '#ef4444';
    if (lvl === 'WARNING') return '#f59e0b';
    return '#10b981';
  };

  const getBuildingColor = (status) => {
    const s = (status || '').toUpperCase();
    if (s === 'HAZARD_AFFECTED') return '#ef4444';
    if (s === 'EVACUATING') return '#f59e0b';
    if (s === 'CLEARED') return '#10b981';
    return '#3b82f6';
  };

  const getAssemblyIcon = (status) => {
    const s = (status || '').toUpperCase();
    if (s === 'COMPROMISED') return assemblyBlockedIcon;
    if (s === 'CAUTION') return assemblyCautionIcon;
    return assemblyReadyIcon;
  };

  const activeOfficerTracks = useMemo(
    () =>
      (complaints || [])
        .map((c) => ({ complaint: c, track: c.response_track }))
        .filter(
          ({ track }) =>
            track &&
            track.response_status !== 'RESOLVED' &&
            track.response_status !== 'CANCELLED' &&
            track.gps_available &&
            Number.isFinite(Number(track.current_latitude)) &&
            Number.isFinite(Number(track.current_longitude))
        ),
    [complaints]
  );

  const parsedBuildings = useMemo(
    () =>
      buildings.map((bld) => ({
        ...bld,
        _footprint: parseCoordsArray(bld.footprint_json),
      })),
    [buildings]
  );

  const parsedEvacRoutes = useMemo(
    () =>
      evacuationRoutes
        .map((er) => ({
          ...er,
          _pts: parseCoordsArray(er.geometry_json),
        }))
        .filter((er) => er._pts.length >= 2),
    [evacuationRoutes]
  );

  const safeEvacCount = evacuationRoutes.filter((r) => r.status === 'SAFE' || r.status === 'CAUTION').length;
  const blockedEvacCount = evacuationRoutes.filter((r) => r.status === 'BLOCKED').length;

  return (
    <div className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl overflow-hidden flex flex-col shadow-2xs">
      {/* Compact Geospatial Toolbar */}
      <div className="px-4 py-3 bg-[#F8FAFC] border-b border-[#E2E8F0] flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="p-1.5 rounded-lg bg-[#0F766E]/10 border border-[#0F766E]/20 text-[#0F766E]">
            <Navigation className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1E293B]">
                {school ? 'School Campus Geospatial Command Map' : 'Chennai Disaster Command Live Map'}
              </h3>
              {latestPosition && <DataSourceTag source={latestPosition.source} />}
              {latestPosition?.accuracy_m !== null && latestPosition?.accuracy_m !== undefined && (
                <span className="text-[11px] text-[#64748B] font-medium tabular-nums">
                  Accuracy ±{latestPosition.accuracy_m}m ({latestPosition.fix_quality})
                </span>
              )}
            </div>
            <p className="text-[11px] text-[#64748B] truncate">
              {school
                ? `${school.name} • ${buildings.length} buildings • ${assemblyPoints.length} assembly zones`
                : focusedComplaint
                  ? `${focusedComplaint.complaint_ref} • ${focusedComplaint.place_name || focusedComplaint.formatted_address || focusedComplaint.location_label || 'Submitted Emergency'}`
                  : 'Chennai GCC Operations • Citizen Emergency Reports & Live Unit Tracking'}
              {evacuationRoutes.length > 0 && ` • ${safeEvacCount} safe / ${blockedEvacCount} blocked egress paths`}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {onPlanEvacuation && (
            <ActionButton variant="safe" size="xs" onClick={onPlanEvacuation}>
              <RouteIcon className="w-3.5 h-3.5" />
              <span>Recompute Safe Routes</span>
            </ActionButton>
          )}
          {onCaptureBrowserGps && (
            <ActionButton variant="secondary" size="xs" onClick={onCaptureBrowserGps}>
              <Crosshair className="w-3.5 h-3.5 text-[#0F766E]" />
              <span>Browser GPS</span>
            </ActionButton>
          )}
          {onSimulateCors && (
            <ActionButton variant="warning" size="xs" onClick={onSimulateCors}>
              <span>Sim CORS</span>
            </ActionButton>
          )}
          {onSimulateBlockage && (
            <ActionButton
              variant={effectiveBlocked ? 'safe' : 'warning'}
              size="xs"
              onClick={() => onSimulateBlockage(!effectiveBlocked)}
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>{effectiveBlocked ? 'Clear Blockage' : 'Sim Blockage'}</span>
            </ActionButton>
          )}
          <button
            type="button"
            onClick={() => setBaseLayer((p) => (p === 'street' ? 'satellite' : 'street'))}
            className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-[#FFFFFF] hover:bg-[#F8FAFC] border border-[#E2E8F0] text-[#1E293B] cursor-pointer"
          >
            {baseLayer === 'street' ? 'Street Map' : 'Satellite'}
          </button>
        </div>
      </div>

        {/* Layer Toggles Bar & Chennai Master GIS Controls */}
      <div className="px-4 py-2 bg-[#FFFFFF] border-b border-[#E2E8F0] space-y-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 text-[#64748B] font-semibold mr-1">
            <Layers className="w-3.5 h-3.5" /> Campus & Ops:
          </span>
          {[
            { key: 'campus', label: 'Assembly & Buildings' },
            { key: 'evacuation', label: 'Evacuation Paths' },
            { key: 'hazards', label: 'Hazard Zones' },
            { key: 'positioning', label: 'CORS / GNSS' },
            { key: 'rescue', label: 'Rescue Units' },
            { key: 'sensors', label: 'Sensors (Sim)' },
          ].map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => toggleLayer(item.key)}
              className={`px-2.5 py-0.5 rounded-md border text-[11px] font-semibold cursor-pointer transition-colors ${layers[item.key]
                ? 'bg-[#0F766E]/10 border-[#0F766E]/30 text-[#0F766E]'
                : 'bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B]'
                }`}
            >
              {item.label}
            </button>
          ))}
          {(activeIncidentInChennai || schoolInChennai || showOutsideChennaiHint) && (
            <button
              type="button"
              onClick={() => setFocusOperationalCampus((p) => !p)}
              className="ml-auto px-2.5 py-0.5 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] font-semibold cursor-pointer"
            >
              {focusOperationalCampus ? 'Show Full CMA Map' : 'Focus Active Incident'}
            </button>
          )}
          {tileStatus === 'fallback_esri' && (
            <span className="text-[11px] text-[#D97706] font-medium">Tile Fallback: Esri Street</span>
          )}
          {tileStatus === 'offline' && (
            <span className="text-[11px] text-[#DC2626] font-medium">
              Map Tiles Unavailable Offline — Vector Layers Active
            </span>
          )}
        </div>

        {/* Chennai Search, Boundary Scope, Zone Filter & 12+ GIS Layer Toggles */}
        <form onSubmit={handleChennaiSearch} className="flex flex-wrap items-center gap-2 pt-1.5 border-t border-[#E2E8F0]">
          <span className="font-semibold text-[#0F766E] flex items-center gap-1">
            <MapPin className="w-3.5 h-3.5" /> Chennai GIS:
          </span>
          <select
            aria-label="Search target type"
            value={searchMode}
            onChange={(e) => {
              setSearchMode(e.target.value);
              setEducationCategory('');
            }}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px]"
          >
            <option value="schools">Schools &amp; Colleges</option>
            <option value="hospitals">Hospitals &amp; Healthcare</option>
            <option value="public-gathering-venues">Public Gathering Venues</option>
            <option value="transport-hubs">Transport Hubs</option>
            <option value="industrial-utilities">Industrial &amp; Utilities</option>
            <option value="government-buildings">Govt Buildings</option>
            <option value="police-stations">Police Stations</option>
            <option value="fire-stations">Fire Stations</option>
            <option value="shelters">Shelters</option>
            <option value="localities">Locality</option>
            <option value="wards">Ward</option>
          </select>
          <div className="relative flex items-center">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={`Search CMA ${searchMode.replace(/-/g, ' ')}...`}
              className="w-44 px-2.5 py-1 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] text-[#1E293B] text-[11px]"
            />
          </div>
          <select
            aria-label="Filter by CMA District"
            value={selectedDistrict}
            onChange={(e) => {
              const d = e.target.value;
              setSelectedDistrict(d);
              if (d && d !== 'Chennai' && boundaryScope === 'GCC') setBoundaryScope('CMA');
            }}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px]"
          >
            <option value="">All CMA Districts</option>
            <option value="Chennai">Chennai District</option>
            <option value="Tiruvallur">Tiruvallur District</option>
            <option value="Chengalpattu">Chengalpattu District</option>
            <option value="Kancheepuram">Kancheepuram District</option>
          </select>
          <select
            aria-label="Filter Institution Category"
            value={educationCategory}
            onChange={(e) => setEducationCategory(e.target.value)}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px] max-w-[170px]"
          >
            <option value="">All Sub-Categories</option>
            {searchMode === 'schools' && (
              <>
                <option value="school">Schools Only</option>
                <option value="engineering_college">Engineering Colleges</option>
                <option value="college">Arts &amp; Sci Colleges</option>
                <option value="university">Universities</option>
                <option value="medical_college">Medical Colleges</option>
                <option value="polytechnic">Polytechnics</option>
                <option value="vocational">ITI / Vocational</option>
              </>
            )}
            {searchMode === 'hospitals' && (
              <>
                <option value="hospital">Hospitals</option>
                <option value="government_hospital">Government Hospitals</option>
                <option value="medical_college_hospital">Medical College Hospitals</option>
                <option value="phc">PHC / UPHC</option>
                <option value="chc">CHC</option>
                <option value="maternity_centre">Maternity Centres</option>
                <option value="diagnostic_centre">Diagnostic / Labs</option>
                <option value="clinic">Clinics</option>
                <option value="ambulance_station">Ambulance Bases</option>
              </>
            )}
            {searchMode === 'public-gathering-venues' && (
              <>
                <option value="stadium">Stadiums &amp; Sports</option>
                <option value="mall">Shopping Malls</option>
                <option value="cinema_theatre">Cinemas &amp; Theatres</option>
                <option value="convention_auditorium">Convention &amp; Auditoriums</option>
                <option value="wedding_hall">Wedding / Event Halls</option>
                <option value="park_beach_zoo">Beaches, Parks &amp; Zoos</option>
                <option value="tourist_attraction">Tourist Attractions</option>
                <option value="market">Markets</option>
                <option value="place_of_worship">Places of Worship</option>
              </>
            )}
            {searchMode === 'transport-hubs' && (
              <>
                <option value="railway_station">Railway Stations</option>
                <option value="metro_station">CMRL Metro Stations</option>
                <option value="bus_terminal">Bus Terminals &amp; Stands</option>
                <option value="transport_interchange">Major Interchanges</option>
                <option value="airport">Airports</option>
                <option value="port_ferry">Ports &amp; Ferry Terminals</option>
              </>
            )}
            {searchMode === 'industrial-utilities' && (
              <>
                <option value="industrial_estate">SIPCOT / Industrial Estates</option>
                <option value="factory">Factories &amp; Plants</option>
                <option value="warehouse">Warehouses</option>
                <option value="power_substation">Power &amp; Substations</option>
                <option value="water_treatment">Water Treatment Plants</option>
                <option value="reservoir_pumping">Reservoirs &amp; Pumping</option>
              </>
            )}
          </select>
          <select
            aria-label="Filter by GCC Zone"
            value={selectedZone}
            onChange={(e) => setSelectedZone(e.target.value)}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px] max-w-[170px]"
          >
            <option value="">All GCC Zones (15)</option>
            {(gisData.zones || [])
              .filter((z) => z.boundary_scope === 'GCC')
              .map((z) => (
                <option key={z.geo_id} value={z.name}>
                  {z.name}
                </option>
              ))}
          </select>
          <select
            aria-label="Boundary Scope"
            value={boundaryScope}
            onChange={(e) => setBoundaryScope(e.target.value)}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px]"
          >
            <option value="CMA">Scope: Full CMA (5,904 sq km)</option>
            <option value="GCC">Scope: GCC Only</option>
          </select>
          <select
            aria-label="Jump to CMA Region"
            defaultValue="full_cma"
            onChange={(e) => {
              const p = CMA_REGION_PRESETS.find((r) => r.key === e.target.value);
              if (p) {
                setFlyTarget({ lat: p.lat, lng: p.lng, zoom: p.zoom, ts: Date.now() });
              }
            }}
            className="px-2 py-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] text-[#1E293B] text-[11px] max-w-[190px]"
          >
            {CMA_REGION_PRESETS.map((r) => (
              <option key={r.key} value={r.key}>
                {r.label}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={gisLoading}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#0F766E] text-white font-semibold cursor-pointer"
          >
            {gisLoading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Search className="w-3 h-3" />}
            <span>Locate</span>
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { key: 'schools', label: 'Schools & Colleges' },
            { key: 'hospitals', label: 'Hospitals' },
            { key: 'public_gathering_venues', label: 'Public Venues' },
            { key: 'transport_hubs', label: 'Transport Hubs' },
            { key: 'government_buildings', label: 'Govt Buildings' },
            { key: 'industrial_utilities', label: 'Industrial & Utilities' },
            { key: 'fire_stations', label: 'Fire Stations' },
            { key: 'police_stations', label: 'Police Stations' },
            { key: 'shelters', label: 'Relief Centres' },
            { key: 'roads', label: 'Roads' },
            { key: 'waterbodies', label: 'Water Bodies' },
            { key: 'drainage', label: 'Drainage' },
            { key: 'osm_flood_tags', label: 'Historical / OSM Flood Tags' },
            { key: 'flood_zones', label: 'Official Flood Areas' },
            { key: 'parks', label: 'Parks' },
            { key: 'localities', label: 'Localities' },
            { key: 'zones', label: 'GCC Zones' },
            { key: 'wards', label: 'GCC Wards' },
            { key: 'cma', label: 'CMA Boundary' },
          ].map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => toggleChennaiLayer(item.key)}
              className={`px-2 py-0.5 rounded border text-[10px] font-semibold cursor-pointer transition-colors ${chennaiLayers[item.key]
                ? 'bg-[#0F766E] border-[#0F766E] text-white'
                : 'bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B] hover:text-[#1E293B]'
                }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {(gisError || (chennaiLayers.flood_zones && (gisData.flood_zones || []).length === 0 && floodNotice)) && (
          <div className="space-y-1">
            {gisError && (
              <div className="px-2.5 py-1 rounded bg-[#DC2626]/10 border border-[#DC2626]/25 text-[#DC2626] text-[11px]">
                {gisError}
              </div>
            )}
            {chennaiLayers.flood_zones && (gisData.flood_zones || []).length === 0 && floodNotice && (
              <div className="px-2.5 py-1 rounded bg-[#D97706]/10 border border-[#D97706]/25 text-[#92400E] text-[11px]">
                Official Flood Areas Empty: {floodNotice}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Map Canvas */}
      <div className={`relative ${heightClass} w-full bg-[#E2E8F0]`}>
        <MapContainer
          center={DEFAULT_CENTER}
          zoom={10}
          preferCanvas={true}
          zoomAnimation={false}
          fadeAnimation={false}
          className="h-full w-full z-0"
          scrollWheelZoom={true}
        >
          <MapResizeObserver />
          <TileLayerWithFallback mode={baseLayer} onTileStatusChange={setTileStatus} />

          <AutoFitBounds bounds={fitBoundsList} fitKey={fitKey} recenterSeq={recenterSeq} />
          <FlyToTarget target={flyTarget} />

          <ChennaiGisOverlay
            gisData={gisData}
            cmaBoundary={cmaBoundary}
            enabledLayers={chennaiLayers}
            onInspectSchool={handleInspectSchool}
            onViewportChange={(nextVp) => {
              setViewportFilter((prev) => {
                if (prev.zoom < 13 && nextVp.zoom < 13) return prev;
                if (prev.bbox === nextVp.bbox && prev.zoom === nextVp.zoom) return prev;
                return nextVp;
              });
            }}
          />

          {/* 1. School Buildings & Assembly Points */}
          {layers.campus &&
            parsedBuildings.map((bld) => {
              const poly = bld._footprint;
              const color = getBuildingColor(bld.status);
              return (
                <React.Fragment key={`bld-${bld.id}`}>
                  {poly.length >= 3 && (
                    <Polygon
                      positions={poly}
                      pathOptions={{ color, fillColor: color, fillOpacity: 0.22, weight: 2 }}
                    >
                      <Popup>
                        <div className="text-xs space-y-1 min-w-[180px] text-[#1E293B]">
                          <div className="font-bold">
                            {bld.block_code} • {bld.name}
                          </div>
                          <div className="text-[#64748B]">
                            Status: <span className="font-semibold text-[#1E293B]">{bld.status}</span>
                          </div>
                          <div className="text-[#64748B]">
                            Floors: {bld.floors} • Occupancy: {bld.occupancy}
                          </div>
                        </div>
                      </Popup>
                    </Polygon>
                  )}
                  <CircleMarker
                    center={[Number(bld.latitude), Number(bld.longitude)]}
                    radius={5}
                    pathOptions={{ color, fillColor: color, fillOpacity: 0.85, weight: 1.5 }}
                  >
                    <Popup>
                      <div className="text-xs space-y-1 text-[#1E293B]">
                        <div className="font-bold">{bld.name}</div>
                        <div className="text-[#64748B]">Occupancy: {bld.occupancy} • {bld.status}</div>
                      </div>
                    </Popup>
                  </CircleMarker>
                </React.Fragment>
              );
            })}

          {layers.campus &&
            assemblyPoints.map((ap) => (
              <React.Fragment key={`ap-${ap.id}`}>
                <Circle
                  center={[Number(ap.latitude), Number(ap.longitude)]}
                  radius={26}
                  pathOptions={{
                    color: ap.readiness_status === 'COMPROMISED' ? '#ef4444' : '#10b981',
                    fillColor: ap.readiness_status === 'COMPROMISED' ? '#ef4444' : '#10b981',
                    fillOpacity: 0.14,
                    weight: 1.5,
                  }}
                />
                <Marker
                  position={[Number(ap.latitude), Number(ap.longitude)]}
                  icon={getAssemblyIcon(ap.readiness_status)}
                >
                  <Popup>
                    <div className="text-xs space-y-1 min-w-[190px] text-[#1E293B]">
                      <div className="font-bold text-[#15803D]">
                        {ap.zone_code} • {ap.name}
                      </div>
                      <div>Readiness: <strong>{ap.readiness_status}</strong></div>
                      <div>Capacity: {ap.capacity} • Elevation: {ap.elevation_m ?? '—'} m</div>
                      {ap.notes && <div className="text-[#64748B] text-[11px]">{ap.notes}</div>}
                    </div>
                  </Popup>
                </Marker>
              </React.Fragment>
            ))}

          {/* 2. Safe & Blocked Evacuation Corridors */}
          {layers.evacuation &&
            parsedEvacRoutes.map((er) => {
              const pts = er._pts;
              const isBlk = er.status === 'BLOCKED';
              const isCaution = er.status === 'CAUTION';
              const color = isBlk ? '#ef4444' : isCaution ? '#f59e0b' : '#10b981';
              return (
                <Polyline
                  key={`evac-${er.id}`}
                  positions={pts}
                  pathOptions={{
                    color,
                    weight: isBlk ? 3 : 4,
                    dashArray: isBlk ? '6 6' : undefined,
                    opacity: isBlk ? 0.85 : 0.95,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1 min-w-[190px] text-[#1E293B]">
                      <div className="font-bold" style={{ color }}>
                        {er.route_name}
                      </div>
                      <div>Status: <strong>{er.status}</strong></div>
                      <div className="tabular-nums">
                        Distance: {er.distance_m} m • Walk Time: ~{er.estimated_walk_sec}s
                      </div>
                      {er.avoided_hazard && <div className="text-[#D97706] font-medium">{er.avoided_hazard}</div>}
                    </div>
                  </Popup>
                </Polyline>
              );
            })}

          {/* 3. Active Hazard Zones & Incidents */}
          {layers.hazards &&
            incidentList.map((inc) => {
              const lat = Number(inc.latitude);
              const lng = Number(inc.longitude);
              if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
              if (inc.status === 'RESOLVED') return null;
              const isSelected = activeIncident && inc.id === activeIncident.id;
              let polyLatLng = [];
              let footprintLatLng = [];
              let hazardColor = '#DC2626';
              if (inc.affected_polygon_json) {
                try {
                  const polyObj = JSON.parse(inc.affected_polygon_json);
                  hazardColor = polyObj.hazard_color || hazardColor;
                  const ring = polyObj.coordinates?.[0] || [];
                  polyLatLng = ring.map((pt) => [Number(pt[1]), Number(pt[0])]).filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
                } catch {
                  polyLatLng = [];
                }
              }
              if (inc.detection_evidence_json) {
                try {
                  const evObj = JSON.parse(inc.detection_evidence_json);
                  const fp = evObj?.satellite_observation?.footprint_polygon || [];
                  footprintLatLng = fp.map((pt) => [Number(pt[1]), Number(pt[0])]).filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
                } catch {
                  footprintLatLng = [];
                }
              }
              return (
                <React.Fragment key={`inc-${inc.id}`}>
                  {footprintLatLng.length >= 4 && (
                    <Polygon
                      positions={footprintLatLng}
                      pathOptions={{
                        color: '#7C3AED',
                        fillOpacity: 0.03,
                        weight: 1.5,
                        dashArray: '5 5',
                      }}
                    >
                      <Popup>
                        <div className="text-xs text-[#1E293B]">
                          <div className="font-bold text-[#6D28D9]">SIMULATED SATELLITE FOOTPRINT</div>
                          <div>Synthetic observation boundary for #{inc.id}</div>
                        </div>
                      </Popup>
                    </Polygon>
                  )}
                  {polyLatLng.length >= 4 && (
                    <Polygon
                      positions={polyLatLng}
                      pathOptions={{
                        color: hazardColor,
                        fillColor: hazardColor,
                        fillOpacity: 0.2,
                        weight: 2,
                      }}
                    >
                      <Popup>
                        <div className="text-xs text-[#1E293B]">
                          <div className="font-bold" style={{ color: hazardColor }}>
                            {inc.is_simulated ? 'SIMULATED ' : ''}AFFECTED AREA ({inc.severity})
                          </div>
                          <div>{inc.location}</div>
                        </div>
                      </Popup>
                    </Polygon>
                  )}
                  {polyLatLng.length === 0 && (
                    <Circle
                      center={[lat, lng]}
                      radius={65}
                      pathOptions={{
                        color: '#ef4444',
                        fillColor: '#ef4444',
                        fillOpacity: 0.16,
                        weight: 1.5,
                        dashArray: '4 4',
                      }}
                    />
                  )}
                  <Marker
                    position={[lat, lng]}
                    icon={isSelected ? selectedIncidentIcon : secondaryIncidentIcon}
                  >
                    <Popup>
                      <div className="text-xs space-y-1 min-w-[200px] text-[#1E293B]">
                        <div className="font-bold text-[#DC2626]">
                          {inc.is_simulated ? '[SIMULATED] ' : ''}#{inc.id} • {inc.disaster_type} ({inc.severity})
                        </div>
                        <div className="font-semibold">{inc.location}</div>
                        <div className="text-[#64748B]">Risk Score: {inc.risk_score ?? 0}/100</div>
                        <div className="text-[#64748B]">
                          Affected: {inc.people_affected ?? 0} • {inc.status}
                        </div>
                        {inc.is_simulated && (
                          <div className="text-[10px] font-bold text-[#7C3AED]">
                            SYNTHETIC SIMULATION ({inc.simulation_id})
                          </div>
                        )}
                      </div>
                    </Popup>
                  </Marker>
                </React.Fragment>
              );
            })}

          {/* 3b. Citizen Submitted Emergency Locations (Separate from Officer Vehicle GPS) */}
          {layers.hazards &&
            (complaints || []).map((cmp) => {
              const lat = Number(cmp.latitude);
              const lng = Number(cmp.longitude);
              if (
                cmp.latitude === null ||
                cmp.latitude === undefined ||
                cmp.longitude === null ||
                cmp.longitude === undefined ||
                !Number.isFinite(lat) ||
                !Number.isFinite(lng)
              ) {
                return null;
              }
              if (cmp.status === 'RESOLVED' || cmp.status === 'REJECTED') {
                return null;
              }
              const isFocused = focusedComplaint && cmp.complaint_ref === focusedComplaint.complaint_ref;
              return (
                <React.Fragment key={`cmp-${cmp.complaint_ref}`}>
                  {isFocused && (
                    <Circle
                      center={[lat, lng]}
                      radius={120}
                      pathOptions={{
                        color: '#DC2626',
                        fillColor: '#DC2626',
                        fillOpacity: 0.14,
                        weight: 2,
                      }}
                    />
                  )}
                  <Marker
                    position={[lat, lng]}
                    icon={isFocused ? selectedIncidentIcon : secondaryIncidentIcon}
                  >
                    <Popup>
                      <div className="text-xs space-y-1 min-w-[210px] text-[#1E293B]">
                        <div className="font-bold text-[#DC2626]">
                          {cmp.complaint_ref} • {cmp.disaster_category} ({cmp.urgency || cmp.ai_severity || 'REPORTED'})
                        </div>
                        {cmp.place_name && <div className="font-semibold">{cmp.place_name}</div>}
                        <div className="text-[#475569]">
                          {cmp.formatted_address || cmp.location_label}
                        </div>
                        <div className="text-[11px] text-[#64748B] tabular-nums">
                          {lat.toFixed(6)}, {lng.toFixed(6)} • {cmp.location_source || 'REPORTED'}
                          {cmp.location_accuracy_m ? ` (±${cmp.location_accuracy_m}m)` : ''}
                        </div>
                        {cmp.submitted_at && (
                          <div className="text-[11px] text-[#64748B]">
                            Reported: {new Date(cmp.submitted_at).toLocaleString()}
                          </div>
                        )}
                      </div>
                    </Popup>
                  </Marker>
                </React.Fragment>
              );
            })}

          {/* 4. Positioning Accuracy & CORS Stations */}
          {layers.positioning &&
            corsStations.map((st) => (
              <Marker
                key={`cors-${st.id}`}
                position={[Number(st.latitude), Number(st.longitude)]}
                icon={corsStationIcon}
              >
                <Popup>
                  <div className="text-xs space-y-1 min-w-[190px] text-[#1E293B]">
                    <div className="font-bold text-[#0F766E]">
                      {st.station_code} • {st.connection_status}
                    </div>
                    <div>{st.name}</div>
                    <div className="text-[#D97706] font-medium">
                      {st.is_simulated ? 'SIMULATED / UNCONNECTED' : 'CONNECTED NTRIP'}
                    </div>
                  </div>
                </Popup>
              </Marker>
            ))}

          {layers.positioning &&
            latestPosition &&
            Number.isFinite(Number(latestPosition.latitude)) &&
            Number.isFinite(Number(latestPosition.longitude)) && (
              <React.Fragment>
                {Number(latestPosition.accuracy_m) > 0 && (
                  <Circle
                    center={[Number(latestPosition.latitude), Number(latestPosition.longitude)]}
                    radius={Math.min(150, Math.max(2, Number(latestPosition.accuracy_m)))}
                    pathOptions={{
                      color: latestPosition.is_validated ? '#15803D' : '#0F766E',
                      fillColor: latestPosition.is_validated ? '#15803D' : '#0F766E',
                      fillOpacity: 0.14,
                      weight: 1.5,
                    }}
                  />
                )}
                <Marker
                  position={[Number(latestPosition.latitude), Number(latestPosition.longitude)]}
                  icon={positionFixIcon}
                >
                  <Popup>
                    <div className="text-xs space-y-1 min-w-[200px] text-[#1E293B]">
                      <div className="font-bold text-[#0F766E]">
                        Positioning Source: {latestPosition.source}
                      </div>
                      <div>Fix Quality: {latestPosition.fix_quality}</div>
                      <div>
                        Horizontal Accuracy:{' '}
                        {latestPosition.accuracy_m !== null && latestPosition.accuracy_m !== undefined
                          ? `±${latestPosition.accuracy_m} m`
                          : 'Unknown'}
                      </div>
                      <div className="text-[#64748B] text-[11px]">{latestPosition.notes}</div>
                    </div>
                  </Popup>
                </Marker>
              </React.Fragment>
            )}

          {/* 5. Rescue Teams & Dispatch Corridor */}
          {layers.rescue &&
            teams.map((team) => {
              const lat = Number(team.latitude);
              const lng = Number(team.longitude);
              if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
              return (
                <Marker key={`team-${team.id}`} position={[lat, lng]} icon={teamIcon}>
                  <Popup>
                    <div className="text-xs space-y-1 min-w-[170px] text-[#1E293B]">
                      <div className="font-bold text-[#0F766E]">{team.name}</div>
                      <div>Type: {team.team_type}</div>
                      <div>Status: {team.status}</div>
                      <div className="text-[#64748B]">{team.location_name}</div>
                    </div>
                  </Popup>
                </Marker>
              );
            })}

          {layers.rescue && routePath.length >= 2 && (
            <Polyline
              positions={routePath}
              pathOptions={{
                color: effectiveBlocked ? '#D97706' : '#0F766E',
                weight: 3,
                dashArray: effectiveBlocked ? '7 7' : undefined,
                opacity: 0.85,
              }}
            />
          )}

          {layers.rescue && blockagePoint && (
            <Marker position={blockagePoint} icon={blockageIcon}>
              <Popup>
                <div className="text-xs space-y-1 text-[#1E293B]">
                  <div className="font-bold text-[#D97706]">Simulated Corridor Obstruction</div>
                  <div>Detour recomputed by Navigation Agent.</div>
                </div>
              </Popup>
            </Marker>
          )}

          {/* 5b. Active Officer GPS Locations & Dispatch Routes */}
          {layers.rescue &&
            activeOfficerTracks.map(({ complaint, track }) => {
              const lat = Number(track.current_latitude);
              const lng = Number(track.current_longitude);
              const routePts = Array.isArray(track.route_coordinates) ? track.route_coordinates : [];
              const destPos =
                Number.isFinite(Number(track.destination_latitude)) &&
                Number.isFinite(Number(track.destination_longitude))
                  ? [Number(track.destination_latitude), Number(track.destination_longitude)]
                  : null;
              return (
                <React.Fragment key={`resp-${complaint.complaint_ref}`}>
                  {routePts.length >= 2 && (
                    <Polyline
                      positions={routePts}
                      pathOptions={{
                        color: track.is_simulated ? '#D97706' : '#0F766E',
                        weight: 3.5,
                        dashArray: track.is_simulated ? '6 6' : undefined,
                        opacity: 0.9,
                      }}
                    />
                  )}
                  <EmergencyTruckMarker
                    key={`officer-truck-${complaint.complaint_ref}`}
                    position={[lat, lng]}
                    routeCoordinates={routePts}
                    destinationPos={destPos}
                    isSimulated={Boolean(track.is_simulated)}
                    isStale={false}
                    lastTimestamp={track.last_location_update || track.last_gps_at}
                    popupContent={
                      <div className="text-xs space-y-1 min-w-[180px] text-[#1E293B]">
                        <div className="font-bold text-[#EA580C]">
                          {track.assigned_officer_name || 'Duty Officer'} ({complaint.complaint_ref})
                        </div>
                        <div>Unit: {track.assigned_unit_label}</div>
                        <div>Status: {track.response_status}</div>
                        {track.eta_minutes !== null && (
                          <div className="font-semibold">
                            ETA {track.eta_minutes} min • {track.distance_remaining_km} km
                          </div>
                        )}
                        <div className="text-[11px] text-[#64748B]">
                          GPS: {track.gps_source} {track.accuracy_m ? `(±${track.accuracy_m}m)` : ''}
                        </div>
                      </div>
                    }
                  />
                </React.Fragment>
              );
            })}

          {/* 6. Simulated Sensor Nodes */}
          {layers.sensors &&
            sensors.map((s) => {
              const lat = Number(s.latitude);
              const lng = Number(s.longitude);
              if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
              const color = getSensorColor(s.alert_level);
              return (
                <CircleMarker
                  key={`sensor-${s.sensor_id}`}
                  center={[lat, lng]}
                  radius={6}
                  pathOptions={{ color, fillColor: color, fillOpacity: 0.55, weight: 2 }}
                >
                  <Popup>
                    <div className="text-xs space-y-1 min-w-[180px] text-[#1E293B]">
                      <div className="font-bold">
                        {s.location_name} ({s.alert_level})
                      </div>
                      <div className="text-[#D97706] text-[11px] font-semibold">
                        {s.data_source || 'SIMULATED'} TELEMETRY
                      </div>
                      <div>Rain: {s.rainfall_mm_hr} mm/h • Water: {s.water_level_m} m</div>
                      <div>Temp: {s.temperature_c}°C • Soil: {s.soil_moisture_pct}%</div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
        </MapContainer>

        <button
          type="button"
          onClick={() => setRecenterSeq((n) => n + 1)}
          className="absolute top-3 right-3 z-[400] bg-white/95 hover:bg-white border border-[#E2E8F0] rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1E293B] shadow-xs cursor-pointer"
        >
          Re-center
        </button>

        {/* Bottom Operational HUD & Legend */}
        <div className="absolute bottom-3 left-3 right-3 z-[400] pointer-events-none flex flex-wrap items-end justify-between gap-2">
          <div className="pointer-events-auto bg-[#FFFFFF]/95 border border-[#E2E8F0] rounded-xl px-3.5 py-2 text-[11px] space-y-0.5 max-w-md shadow-xs">
            <div className="flex items-center gap-2 text-[#0F766E] font-bold">
              <Truck className="w-3.5 h-3.5" />
              <span>{primaryRoute ? primaryRoute.route_name : 'Rescue Corridor Standby'}</span>
            </div>
            {primaryRoute ? (
              <div className="text-[#1E293B] flex flex-wrap items-center gap-2.5 tabular-nums">
                <span className="truncate max-w-[200px] text-[#64748B]">{primaryRoute.road_name}</span>
                <span className="font-semibold">{primaryRoute.distance_km} km</span>
                <span className="font-semibold">ETA {primaryRoute.eta_minutes}m</span>
                {effectiveBlocked && (
                  <span className="text-[#D97706] font-semibold inline-flex items-center gap-1">
                    <ShieldAlert className="w-3 h-3" /> Detour
                  </span>
                )}
              </div>
            ) : (
              <div className="text-[#64748B]">Run the six-agent pipeline to compute unit routes.</div>
            )}
          </div>

          <div className="pointer-events-auto bg-[#FFFFFF]/95 border border-[#E2E8F0] rounded-xl px-3 py-1.5 text-[11px] text-[#1E293B] flex flex-wrap items-center gap-3 font-medium shadow-xs">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-[#15803D] inline-block" /> Safe Egress
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-[#DC2626] inline-block" /> Blocked Route
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#15803D] inline-block" /> Assembly
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#DC2626] inline-block" /> Hazard
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#0F766E] inline-block" /> Pos Fix
            </span>
          </div>
        </div>
      </div>

      {preparedness && (
        <div className="p-3 bg-[#F8FAFC] border-t border-[#E2E8F0]">
          <ChennaiSchoolPreparednessCard preparedness={preparedness} onClose={() => setPreparedness(null)} />
        </div>
      )}

      <div className="px-4 py-1.5 bg-[#FFFFFF] border-t border-[#E2E8F0] text-[10px] text-[#64748B] flex flex-wrap items-center justify-between gap-2">
        <span>
          Geospatial Attribution: © OpenStreetMap contributors (ODbL 1.0, community-mapped) • GCC & CMA Civic Boundaries via DataMeet Chennai
        </span>
        <span>Operational Boundary: {boundaryScope === 'GCC' ? 'Greater Chennai Corporation (GCC)' : 'Chennai Metropolitan Area (CMA)'}</span>
      </div>
    </div>
  );
}

export default memo(LiveMap);
