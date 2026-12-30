import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Circle,
  CircleMarker,
  GeoJSON,
  MapContainer,
  Marker,
  Pane,
  Polygon,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import EmergencyTruckMarker from './EmergencyTruckMarker';
import ChennaiGisOverlay from './ChennaiGisOverlay';
import { MapResizeObserver } from './MapViewportUtils';
import SimulationOverlayLayer from './SimulationOverlayLayer';
import { api } from '../../services/api';
import { fetchChennaiLayerCached, fetchCmaBoundaryCached } from '../../services/gisCache';
import {
  buildSatelliteMapLegend,
  formatUtcTimestamp,
  isLayerDataAvailable,
} from '../../utils/satelliteIntelHelpers';

const SAT_REGION_PRESETS = [
  { key: 'full_cma', label: 'View: Full CMA Region', lat: 13.06, lng: 80.10, zoom: 10 },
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

function SatFlyController({ target }) {
  const map = useMap();
  const lastTsRef = useRef(0);
  useEffect(() => {
    if (!target || !target.ts || target.ts === lastTsRef.current) return;
    if (!Number.isFinite(target.lat) || !Number.isFinite(target.lng)) return;
    lastTsRef.current = target.ts;
    map.setView([target.lat, target.lng], target.zoom || 14, { animate: false });
  }, [target, map]);
  return null;
}

const DEFAULT_BASEMAPS = [
  {
    id: 'natural_sentinel2',
    label: 'Natural Colour Satellite',
    product: 'Sentinel-2 Cloudless 2024 (EOX / ESA Copernicus)',
    provider: 'EOX / Copernicus Sentinel-2',
    url: 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg',
    attribution: 'Sentinel-2 cloudless 2024 by EOX (Contains modified Copernicus Sentinel data)',
    spatial_resolution: '10 m',
    acquisition_period: '2024 Annual Cloudless Composite',
    max_native_zoom: 15,
    max_zoom: 19,
  },
  {
    id: 'highres_esri',
    label: 'High Resolution Satellite',
    product: 'Esri World Imagery (Maxar / Earthstar)',
    provider: 'Esri / Maxar',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics',
    spatial_resolution: '0.3 - 1.0 m',
    acquisition_period: 'Multi-date high-res mosaic',
    max_native_zoom: 18,
    max_zoom: 19,
  },
  {
    id: 'street_osm',
    label: 'Standard Street Map',
    product: 'OpenStreetMap Standard',
    provider: 'OpenStreetMap Contributors',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    spatial_resolution: 'Street vector tiles',
    acquisition_period: 'Continuous updates',
    max_native_zoom: 19,
    max_zoom: 19,
  },
];

const REFERENCE_PLACES_URL =
  'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';

// Pre-allocated pathOptions constants prevent unnecessary Leaflet Canvas redraws on parent updates
const IMPACT_2KM_STYLE = { color: '#D97706', fillColor: '#FEF3C7', fillOpacity: 0.08, weight: 1.5, dashArray: '6 6' };
const IMPACT_1KM_STYLE = { color: '#EA580C', fillColor: '#FFEDD5', fillOpacity: 0.1, weight: 1.5, dashArray: '4 4' };
const ROAD_STYLE = { color: '#F59E0B', weight: 2.5, opacity: 0.7 };
const LOCALITY_STYLE = { color: '#B45309', fillColor: '#FBBF24', fillOpacity: 0.85, weight: 1.5 };
const WATERBODY_STYLE = { color: '#0891B2', fillColor: '#22D3EE', fillOpacity: 0.75, weight: 1.5 };
const OSM_FLOOD_STYLE = { color: '#0284C7', fillColor: '#38BDF8', fillOpacity: 0.8, weight: 2 };
const CYCLONE_CONE_STYLE = { color: '#9333EA', fillColor: '#A855F7', fillOpacity: 0.16, weight: 2, dashArray: '5 5' };
const CYCLONE_LINE_STYLE = { color: '#7E22CE', weight: 3, opacity: 0.9 };
const HOTSPOT_STYLE = { color: '#EA580C', fillColor: '#F97316', fillOpacity: 0.9, weight: 2 };
const HOSPITAL_STYLE = { color: '#E11D48', fillColor: '#FB7185', fillOpacity: 0.9, weight: 1.5 };
const SCHOOL_STYLE = { color: '#0F766E', fillColor: '#14B8A6', fillOpacity: 0.85, weight: 1.5 };
const FIRE_STYLE = { color: '#7C3AED', fillColor: '#A78BFA', fillOpacity: 0.9, weight: 1.5 };
const POLICE_STYLE = { color: '#4338CA', fillColor: '#818CF8', fillOpacity: 0.85, weight: 1.5 };
const GOVT_STYLE = { color: '#3730A3', fillColor: '#6366F1', fillOpacity: 0.85, weight: 1.5 };
const VENUE_STYLE = { color: '#BE185D', fillColor: '#F472B6', fillOpacity: 0.85, weight: 1.5 };
const TRANS_STYLE = { color: '#0369A1', fillColor: '#38BDF8', fillOpacity: 0.9, weight: 1.5 };
const IND_STYLE = { color: '#B45309', fillColor: '#F59E0B', fillOpacity: 0.85, weight: 1.5 };
const SHELTER_STYLE = { color: '#15803D', fillColor: '#22C55E', fillOpacity: 0.9, weight: 1.5 };
const AP_READY_STYLE = { color: '#059669', fillColor: '#34D399', fillOpacity: 0.85, weight: 1.5 };
const AP_BLOCKED_STYLE = { color: '#DC2626', fillColor: '#34D399', fillOpacity: 0.85, weight: 1.5 };
const ACCURACY_RING_STYLE = { color: '#DC2626', fillColor: '#DC2626', fillOpacity: 0.14, weight: 1.5 };
const REAL_ROUTE_STYLE = { color: '#0F766E', weight: 4, opacity: 0.92 };
const SIM_ROUTE_STYLE = { color: '#D97706', weight: 4, dashArray: '7 6', opacity: 0.92 };

function makePinIcon(bg, border, label) {
  return L.divIcon({
    className: 'cdcc-sat-pin',
    html: `<div style="display:flex;align-items:center;justify-content:center;min-width:28px;height:26px;padding:0 6px;border-radius:999px;background:${bg};border:2px solid ${border};color:#ffffff;font-weight:800;font-size:10px;box-shadow:0 2px 6px rgba(15,23,42,0.35);white-space:nowrap;">${label}</div>`,
    iconSize: [32, 26],
    iconAnchor: [16, 13],
    popupAnchor: [0, -13],
  });
}

const incidentPinIcon = makePinIcon('#DC2626', '#FFFFFF', 'SOS');
const otherIncidentIcon = makePinIcon('#991B1B', '#FEE2E2', 'RPT');
const officerGpsIcon = makePinIcon('#0284C7', '#E0F2FE', 'GPS');
const eonetIcon = makePinIcon('#D97706', '#FEF3C7', 'EO');
const tcIcon = makePinIcon('#9333EA', '#F3E8FF', 'TC');

const RecenterController = memo(function RecenterController({
  centerLat,
  centerLng,
  triggerKey,
  recenterSeq,
  smoothFly = false,
}) {
  const map = useMap();
  const lastKeyRef = useRef(null);
  const lastSeqRef = useRef(recenterSeq);

  useEffect(() => {
    if (!Number.isFinite(centerLat) || !Number.isFinite(centerLng)) return;
    const manual = lastSeqRef.current !== recenterSeq;
    if (!manual && lastKeyRef.current === triggerKey) return;
    lastKeyRef.current = triggerKey;
    lastSeqRef.current = recenterSeq;
    if (smoothFly) {
      map.flyTo([centerLat, centerLng], 15, { duration: 1.0, easeLinearity: 0.25 });
    } else {
      map.setView([centerLat, centerLng], Math.max(map.getZoom() || 14, 14), { animate: false });
    }
  }, [centerLat, centerLng, triggerKey, recenterSeq, smoothFly, map]);

  return null;
});

/**
 * Only updates React state when zoom crosses the z13 threshold.
 * Panning and intra-band zooming cause zero React re-renders.
 */
const ZoomBandTracker = memo(function ZoomBandTracker({ onDetailChange }) {
  const map = useMap();
  const lastDetailRef = useRef(null);

  useEffect(() => {
    const syncBand = () => {
      const isDetail = (map.getZoom() || 14) >= 13;
      if (lastDetailRef.current !== isDetail) {
        lastDetailRef.current = isDetail;
        onDetailChange(isDetail);
      }
    };
    syncBand();
    map.on('zoomend', syncBand);
    return () => {
      map.off('zoomend', syncBand);
    };
  }, [map, onDetailChange]);

  return null;
});

const TemporalCompareLayer = memo(function TemporalCompareLayer({
  splitPct,
  tileUrl,
  maxNativeZoom,
}) {
  const map = useMap();
  const rafRef = useRef(null);

  useEffect(() => {
    const pane = map.getPane('temporalComparePane');
    if (!pane) return undefined;

    const applyClip = () => {
      rafRef.current = null;
      const size = map.getSize();
      const topLeft = map.containerPointToLayerPoint([0, 0]);
      const cut = map.containerPointToLayerPoint([Math.round((size.x * splitPct) / 100), size.y]);
      pane.style.display = 'block';
      pane.style.clip = `rect(${topLeft.y}px, ${cut.x}px, ${cut.y}px, ${topLeft.x}px)`;
    };

    const scheduleClip = () => {
      if (rafRef.current !== null) return;
      rafRef.current = requestAnimationFrame(applyClip);
    };

    applyClip();
    map.on('move', scheduleClip);
    map.on('zoom', scheduleClip);
    map.on('resize', scheduleClip);
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      map.off('move', scheduleClip);
      map.off('zoom', scheduleClip);
      map.off('resize', scheduleClip);
    };
  }, [map, splitPct]);

  return (
    <TileLayer
      key={`cmp-tile-${tileUrl}`}
      url={tileUrl}
      attribution="Historical Reference Imagery"
      maxNativeZoom={maxNativeZoom}
      maxZoom={19}
      keepBuffer={4}
      updateWhenZooming={false}
      updateWhenIdle={true}
      pane="temporalComparePane"
    />
  );
});

function SatelliteIntelMap({
  complaint,
  allComplaints = [],
  intelligence = null,
  responseTrack = null,
  imageryDate = '',
  loading = false,
  simulationState = null,
  showSimulationOverlay = false,
  simTeams = [],
}) {
  const simActive = Boolean(
    showSimulationOverlay &&
      simulationState?.simulation_id &&
      simulationState?.scenario &&
      simulationState?.status !== 'RESOLVED' &&
      !simulationState?.resolved
  );
  const simScenario = simActive ? simulationState.scenario : null;

  const hasReportCoords = Boolean(
    complaint &&
      complaint.latitude !== null &&
      complaint.latitude !== undefined &&
      complaint.longitude !== null &&
      complaint.longitude !== undefined &&
      Number.isFinite(Number(complaint.latitude)) &&
      Number.isFinite(Number(complaint.longitude))
  );

  const centerLat = simActive && Number.isFinite(Number(simScenario?.latitude))
    ? Number(simScenario.latitude)
    : hasReportCoords
      ? Number(complaint.latitude)
      : 13.0827;
  const centerLng = simActive && Number.isFinite(Number(simScenario?.longitude))
    ? Number(simScenario.longitude)
    : hasReportCoords
      ? Number(complaint.longitude)
      : 80.2707;
  const center = useMemo(() => [centerLat, centerLng], [centerLat, centerLng]);
  const centerTriggerKey = simActive
    ? `sim:${simulationState.simulation_id}`
    : complaint?.complaint_ref || 'default';

  const basemapList = useMemo(
    () => (intelligence?.basemaps?.length ? intelligence.basemaps : DEFAULT_BASEMAPS),
    [intelligence]
  );

  const [baseId, setBaseId] = useState('natural_sentinel2');
  const [showLabels, setShowLabels] = useState(false);
  const [recenterSeq, setRecenterSeq] = useState(0);
  const [detailZoom, setDetailZoom] = useState(true);

  // Full CMA Viewport Infrastructure Overlay (North/West/Central/South CMA)
  const [satCmaLayers, setSatCmaLayers] = useState({
    cma: true,
    schools: true,
    hospitals: true,
    public_gathering_venues: true,
    transport_hubs: true,
    government_buildings: false,
    fire_stations: true,
    police_stations: true,
    shelters: true,
    industrial_utilities: false,
  });
  const [satDistrict, setSatDistrict] = useState('');
  const [satSearchMode, setSatSearchMode] = useState('schools');
  const [satSearchQuery, setSatSearchQuery] = useState('');
  const [satSearchStatus, setSatSearchStatus] = useState('');
  const [satFlyTarget, setSatFlyTarget] = useState(null);
  const [satViewport, setSatViewport] = useState({
    bbox: null,
    zoom: hasReportCoords ? 14 : 12,
  });
  const [satGisData, setSatGisData] = useState({
    schools: [],
    hospitals: [],
    public_gathering_venues: [],
    transport_hubs: [],
    government_buildings: [],
    fire_stations: [],
    police_stations: [],
    shelters: [],
    industrial_utilities: [],
  });
  const [satCmaBoundary, setSatCmaBoundary] = useState(null);
  const satCmaLoadedRef = useRef(false);
  const satLoadedSigRef = useRef(new Map());

  const toggleSatCmaLayer = useCallback(
    (key) => setSatCmaLayers((prev) => ({ ...prev, [key]: !prev[key] })),
    []
  );

  useEffect(() => {
    let active = true;
    const useViewportBbox = satViewport.zoom >= 13 && satViewport.bbox;
    const specs = [
      { key: 'schools', slug: 'schools', limit: 7500, vpAware: true },
      { key: 'hospitals', slug: 'hospitals', limit: 3500, vpAware: true },
      { key: 'public_gathering_venues', slug: 'public-gathering-venues', limit: 6000, vpAware: true },
      { key: 'transport_hubs', slug: 'transport-hubs', limit: 1500, vpAware: false },
      { key: 'government_buildings', slug: 'government-buildings', limit: 2500, vpAware: true },
      { key: 'fire_stations', slug: 'fire-stations', limit: 150, vpAware: false },
      { key: 'police_stations', slug: 'police-stations', limit: 400, vpAware: false },
      { key: 'shelters', slug: 'shelters', limit: 250, vpAware: false },
      { key: 'industrial_utilities', slug: 'industrial-utilities', limit: 3500, vpAware: true },
    ];

    const toFetch = specs.filter((cfg) => {
      if (!satCmaLayers[cfg.key]) return false;
      const bboxPart = cfg.vpAware && useViewportBbox ? satViewport.bbox : '';
      const sig = `CMA|${satDistrict}|${bboxPart}`;
      return satLoadedSigRef.current.get(cfg.key) !== sig;
    });
    const needCma = satCmaLayers.cma && !satCmaLoadedRef.current;

    if (toFetch.length === 0 && !needCma) return undefined;

    (async () => {
      try {
        const updates = {};
        const nextMeta = [];
        await Promise.all(
          toFetch.map(async (cfg) => {
            const bboxPart = cfg.vpAware && useViewportBbox ? satViewport.bbox : undefined;
            const res = await fetchChennaiLayerCached(cfg.slug, {
              scope: 'CMA',
              district: satDistrict || undefined,
              bbox: bboxPart,
              limit: cfg.limit,
              include_geometry: false,
            });
            updates[cfg.key] = res.items || [];
            nextMeta.push([cfg.key, `CMA|${satDistrict}|${bboxPart || ''}`]);
          })
        );
        if (needCma) {
          const cmaRes = await fetchCmaBoundaryCached();
          if (active) {
            satCmaLoadedRef.current = true;
            setSatCmaBoundary(cmaRes);
          }
        }
        if (active && Object.keys(updates).length > 0) {
          nextMeta.forEach(([k, v]) => satLoadedSigRef.current.set(k, v));
          setSatGisData((prev) => ({ ...prev, ...updates }));
        }
      } catch {
        // Keep existing map state resilient on transient GIS network errors
      }
    })();
    return () => {
      active = false;
    };
  }, [satCmaLayers, satDistrict, satViewport]);

  const handleSatCmaSearch = async (e) => {
    e?.preventDefault?.();
    const q = satSearchQuery.trim();
    if (!q && !satDistrict) return;
    setSatSearchStatus('Searching CMA...');
    try {
      const res = await api.getGeographyLayer(satSearchMode, {
        q: q || undefined,
        district: satDistrict || undefined,
        scope: 'CMA',
        limit: 8,
        include_geometry: false,
      });
      const hit = (res.items || [])[0];
      if (!hit) {
        setSatSearchStatus(`No CMA match for "${q || satDistrict}"`);
        return;
      }
      const lyrKey = satSearchMode.replace(/-/g, '_');
      setSatCmaLayers((prev) => ({ ...prev, [lyrKey]: true }));
      setSatFlyTarget({ lat: Number(hit.latitude), lng: Number(hit.longitude), zoom: 15, ts: Date.now() });
      setSatSearchStatus(`${hit.name} (${hit.district || 'CMA'})`);
    } catch (err) {
      setSatSearchStatus(err?.message || 'Search failed');
    }
  };

  // Temporal Comparison state
  const [compareEnabled, setCompareEnabled] = useState(false);
  const [compareSplitPct, setCompareSplitPct] = useState(50);
  const [compareMode, setCompareMode] = useState('sentinel2_2021');

  // Heavy raster overlays opt-in or lazy-loaded safely without multi-pyramid zoom thrash
  const [layers, setLayers] = useState({
    floodExtent: true,
    sarRaster: false,
    fireHotspots: true,
    rainfallWeather: false,
    cycloneMonitoring: true,
    impactZones: true,
    citizenReports: true,
    officerGps: true,
    responseVehicle: true,
    emergencyFacilities: true,
    sheltersAssembly: true,
  });

  const [floodMode, setFloodMode] = useState('sar');
  const toggle = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  const activeBasemap = useMemo(
    () => basemapList.find((b) => b.id === baseId) || basemapList[0],
    [basemapList, baseId]
  );

  const gibsLayers = useMemo(
    () => intelligence?.satellite_imagery?.layers || [],
    [intelligence]
  );
  const sarFloodLayer = intelligence?.flood_detection?.sar_layer || null;
  const modisFloodLayer = intelligence?.flood_detection?.optical_flood_layer || null;
  const activeFloodTileLayer = floodMode === 'sar' ? sarFloodLayer || modisFloodLayer : modisFloodLayer || sarFloodLayer;

  const radar = intelligence?.weather_radar || null;
  const imergLayer = intelligence?.cyclone_and_rainfall?.imerg_satellite_precip || null;
  const cycloneGeom = intelligence?.cyclone_and_rainfall?.gdacs_cyclones?.active_cyclone_geometry || null;

  const hotspots = useMemo(() => intelligence?.fire_detection?.hotspots || [], [intelligence]);
  const eonetEvents = useMemo(() => intelligence?.natural_hazard_events?.events || [], [intelligence]);
  const infra = useMemo(() => intelligence?.infrastructure_exposure?.nearby || {}, [intelligence]);
  const osmFloodTags = useMemo(
    () => intelligence?.infrastructure_exposure?.flood_hazard_context?.osm_community_flood_tags || [],
    [intelligence]
  );

  const track = responseTrack || complaint?.response_track || null;
  const hasVehicle = Boolean(
    track &&
      track.gps_available &&
      track.response_status !== 'RESOLVED' &&
      track.response_status !== 'CANCELLED' &&
      Number.isFinite(Number(track.current_latitude)) &&
      Number.isFinite(Number(track.current_longitude))
  );
  const routeCoords = useMemo(
    () => (Array.isArray(track?.route_coordinates) ? track.route_coordinates : []),
    [track]
  );

  const availability = useMemo(
    () => ({
      floodExtent: isLayerDataAvailable('floodExtent', intelligence, complaint),
      fireHotspots: isLayerDataAvailable('fireHotspots', intelligence, complaint),
      rainfallWeather: isLayerDataAvailable('rainfallWeather', intelligence, complaint),
      cycloneMonitoring: isLayerDataAvailable('cycloneMonitoring', intelligence, complaint),
      impactZones: isLayerDataAvailable('impactZones', intelligence, complaint),
      citizenReports: isLayerDataAvailable('citizenReports', intelligence, complaint),
      officerGps: isLayerDataAvailable('officerGps', intelligence, complaint),
      responseVehicle: isLayerDataAvailable('responseVehicle', intelligence, complaint),
      emergencyFacilities: isLayerDataAvailable('emergencyFacilities', intelligence, complaint),
      sheltersAssembly: isLayerDataAvailable('sheltersAssembly', intelligence, complaint),
    }),
    [intelligence, complaint]
  );

  const effectiveActiveFlags = useMemo(
    () =>
      Object.fromEntries(
        Object.keys(layers).map((k) => [k, Boolean(layers[k] && (k === 'sarRaster' ? availability.floodExtent : availability[k]))])
      ),
    [layers, availability]
  );

  const legendItems = useMemo(() => buildSatelliteMapLegend(effectiveActiveFlags), [effectiveActiveFlags]);

  const temporalBaseline = intelligence?.temporal_baseline || {
    label: 'Sentinel-2 Cloudless 2021 Baseline',
    url: 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2021_3857/default/g/{z}/{y}/{x}.jpg',
    max_native_zoom: 15,
  };
  const gibsHistoricalLayer = useMemo(
    () => gibsLayers.find((l) => l.id === 'VIIRS_NOAA20_CorrectedReflectance_TrueColor') || null,
    [gibsLayers]
  );
  const compareTileUrl =
    compareMode === 'gibs_historical' && gibsHistoricalLayer?.tile_url_template
      ? gibsHistoricalLayer.tile_url_template
      : temporalBaseline.url;
  const compareMaxNativeZoom =
    compareMode === 'gibs_historical' ? gibsHistoricalLayer?.max_zoom || 9 : temporalBaseline.max_native_zoom || 15;

  const roadsGeoJson = useMemo(() => {
    const roadItems = (infra.roads || []).filter((r) => r.geometry);
    if (!detailZoom || roadItems.length === 0) return null;
    return {
      type: 'FeatureCollection',
      features: roadItems.slice(0, 15).map((r) => ({
        type: 'Feature',
        properties: { name: r.name || 'Arterial Road', oneway: r.oneway },
        geometry: r.geometry,
      })),
    };
  }, [infra.roads, detailZoom]);

  const otherComplaints = useMemo(
    () =>
      (allComplaints || []).filter(
        (c) =>
          c.complaint_ref !== complaint?.complaint_ref &&
          c.status !== 'REJECTED' &&
          c.status !== 'RESOLVED' &&
          c.latitude !== null &&
          c.longitude !== null &&
          Number.isFinite(Number(c.latitude)) &&
          Number.isFinite(Number(c.longitude))
      ),
    [allComplaints, complaint?.complaint_ref]
  );

  return (
    <div className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl overflow-hidden shadow-2xs">
      {/* Structured 3-Group EOC Layer Control Panel */}
      <div className="p-3.5 bg-[#F8FAFC] border-b border-[#E2E8F0] space-y-3 text-xs">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          {/* BASE MAP Group */}
          <div className="lg:col-span-5 p-2.5 rounded-lg bg-white border border-[#E2E8F0] space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#475569]">BASE MAP</span>
              <span className="text-[10px] text-[#0F766E] font-medium">{activeBasemap.spatial_resolution}</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {basemapList.map((bm) => (
                <button
                  key={bm.id}
                  type="button"
                  onClick={() => setBaseId(bm.id)}
                  className={`px-2 py-1 rounded-md text-[11px] font-semibold border cursor-pointer transition-colors ${
                    baseId === bm.id
                      ? 'bg-[#0F766E] text-white border-[#0F766E]'
                      : 'bg-[#F8FAFC] text-[#334155] border-[#CBD5E1] hover:bg-[#F1F5F9]'
                  }`}
                >
                  {bm.label}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[10px] text-[#64748B]">
              <span className="truncate">
                {activeBasemap.product} • {activeBasemap.acquisition_period}
              </span>
              {baseId !== 'street_osm' && (
                <label className="inline-flex items-center gap-1 cursor-pointer text-[#334155] font-medium shrink-0">
                  <input
                    type="checkbox"
                    checked={showLabels}
                    onChange={(e) => setShowLabels(e.target.checked)}
                    className="accent-[#0F766E]"
                  />
                  <span>Place Labels Overlay</span>
                </label>
              )}
            </div>
          </div>

          {/* DISASTER ANALYSIS Group */}
          <div className="lg:col-span-4 p-2.5 rounded-lg bg-white border border-[#E2E8F0] space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#475569]">DISASTER ANALYSIS</span>
              {loading && <span className="text-[10px] text-[#0284C7] font-semibold">Updating...</span>}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[
                { key: 'floodExtent', label: 'Flood Extent', sub: sarFloodLayer?.selected_observation_date || 'SAR' },
                {
                  key: 'fireHotspots',
                  label: 'Fire Hotspots',
                  sub: intelligence?.fire_detection?.status === 'KEY_REQUIRED' ? 'Key Req' : `${hotspots.length}`,
                },
                {
                  key: 'rainfallWeather',
                  label: 'Rainfall Radar',
                  sub: radar?.observation_time ? 'Radar OK' : 'N/A',
                },
                {
                  key: 'cycloneMonitoring',
                  label: 'Cyclone Monitoring',
                  sub: cycloneGeom ? cycloneGeom.event_name : 'None active',
                },
                { key: 'impactZones', label: 'Impact Zones', sub: '1–2 km' },
              ].map((item) => {
                const avail = availability[item.key];
                const isOn = layers[item.key] && avail;
                return (
                  <button
                    key={item.key}
                    type="button"
                    disabled={!avail}
                    onClick={() => toggle(item.key)}
                    title={avail ? `Toggle ${item.label}` : `${item.label} unavailable (${item.sub})`}
                    className={`px-2 py-1 rounded-md text-[11px] font-medium border transition-colors ${
                      !avail
                        ? 'bg-[#F1F5F9] text-[#94A3B8] border-[#E2E8F0] cursor-not-allowed'
                        : isOn
                          ? 'bg-[#0284C7]/12 text-[#0369A1] border-[#0284C7]/40 cursor-pointer font-semibold'
                          : 'bg-white text-[#475569] border-[#CBD5E1] cursor-pointer'
                    }`}
                  >
                    {isOn ? '✓ ' : ''}
                    {item.label}{' '}
                    <span className="opacity-75 text-[10px]">({avail ? item.sub : item.sub || 'Unavailable'})</span>
                  </button>
                );
              })}
            </div>
            {effectiveActiveFlags.floodExtent && (sarFloodLayer || modisFloodLayer) && (
              <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[10px] text-[#475569]">
                <label className="inline-flex items-center gap-1 cursor-pointer font-medium text-[#0E7490]">
                  <input
                    type="checkbox"
                    checked={layers.sarRaster}
                    onChange={(e) => setLayers((prev) => ({ ...prev, sarRaster: e.target.checked }))}
                    className="accent-[#0891B2]"
                  />
                  <span>SAR Raster Tiles</span>
                </label>
                {layers.sarRaster && (
                  <>
                    <button
                      type="button"
                      onClick={() => setFloodMode('sar')}
                      className={`px-1.5 py-0.5 rounded border cursor-pointer ${
                        floodMode === 'sar'
                          ? 'bg-[#0891B2] text-white border-[#0891B2]'
                          : 'bg-white text-[#475569] border-[#CBD5E1]'
                      }`}
                    >
                      Sentinel-1 SAR ({sarFloodLayer?.selected_observation_date || 'N/A'})
                    </button>
                    <button
                      type="button"
                      onClick={() => setFloodMode('optical_modis')}
                      className={`px-1.5 py-0.5 rounded border cursor-pointer ${
                        floodMode === 'optical_modis'
                          ? 'bg-[#0891B2] text-white border-[#0891B2]'
                          : 'bg-white text-[#475569] border-[#CBD5E1]'
                      }`}
                    >
                      MODIS 3-Day ({modisFloodLayer?.selected_observation_date || 'N/A'})
                    </button>
                  </>
                )}
              </div>
            )}
          </div>

          {/* FIELD RESPONSE Group */}
          <div className="lg:col-span-3 p-2.5 rounded-lg bg-white border border-[#E2E8F0] space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#475569]">FIELD RESPONSE</span>
              <button
                type="button"
                onClick={() => setRecenterSeq((n) => n + 1)}
                className="text-[10px] text-[#0F766E] font-semibold hover:underline cursor-pointer"
              >
                Center Pin
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[
                { key: 'citizenReports', label: 'Citizen Reports' },
                { key: 'officerGps', label: 'Officer GPS' },
                { key: 'responseVehicle', label: 'Response Vehicle' },
                { key: 'emergencyFacilities', label: 'Facilities & Schools' },
                { key: 'sheltersAssembly', label: 'Shelters & Assembly' },
              ].map((item) => {
                const avail = availability[item.key];
                const isOn = layers[item.key] && avail;
                return (
                  <button
                    key={item.key}
                    type="button"
                    disabled={!avail}
                    onClick={() => toggle(item.key)}
                    className={`px-2 py-1 rounded-md text-[11px] font-medium border transition-colors ${
                      !avail
                        ? 'bg-[#F1F5F9] text-[#94A3B8] border-[#E2E8F0] cursor-not-allowed'
                        : isOn
                          ? 'bg-[#15803D]/12 text-[#15803D] border-[#15803D]/35 cursor-pointer font-semibold'
                          : 'bg-white text-[#475569] border-[#CBD5E1] cursor-pointer'
                    }`}
                  >
                    {isOn ? '✓ ' : ''}
                    {item.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Temporal Before/After Swipe Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#E2E8F0]">
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 font-semibold text-[#1E293B] cursor-pointer">
              <input
                type="checkbox"
                checked={compareEnabled}
                onChange={(e) => setCompareEnabled(e.target.checked)}
                className="accent-[#6D28D9]"
              />
              <span>Before / After Temporal Swipe Comparison</span>
            </label>
            {compareEnabled && (
              <>
                <select
                  aria-label="Comparison baseline layer"
                  value={compareMode}
                  onChange={(e) => setCompareMode(e.target.value)}
                  className="px-2 py-0.5 rounded border border-[#CBD5E1] bg-white text-[11px] text-[#1E293B]"
                >
                  <option value="sentinel2_2021">Sentinel-2 2021 Cloudless vs {activeBasemap.label}</option>
                  {gibsHistoricalLayer?.tile_url_template && (
                    <option value="gibs_historical">
                      NASA VIIRS ({imageryDate || gibsHistoricalLayer.selected_observation_date}) vs {activeBasemap.label}
                    </option>
                  )}
                </select>
                <span className="text-[11px] text-[#6D28D9] font-semibold">
                  Left: {compareMode === 'gibs_historical' ? `VIIRS ${imageryDate || gibsHistoricalLayer?.selected_observation_date}` : '2021 Baseline'} | Right: {activeBasemap.label}
                </span>
              </>
            )}
          </div>
          {compareEnabled && (
            <div className="flex items-center gap-2 text-[11px]">
              <span className="text-[#475569] font-medium">Swipe Divider ({compareSplitPct}%):</span>
              <input
                type="range"
                aria-label="Before and after swipe position"
                min={5}
                max={95}
                value={compareSplitPct}
                onChange={(e) => setCompareSplitPct(Number(e.target.value))}
                className="w-32 accent-[#6D28D9] cursor-pointer"
              />
            </div>
          )}
        </div>

        {/* Expanded CMA Infrastructure & Places Bar (Region-wide clustering + z13+ bbox loading) */}
        <div className="pt-2 border-t border-[#E2E8F0] space-y-2">
          <form onSubmit={handleSatCmaSearch} className="flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-[#0F766E]">
              CMA PLACES &amp; INFRASTRUCTURE:
            </span>
            <select
              aria-label="Satellite Search Category"
              value={satSearchMode}
              onChange={(e) => setSatSearchMode(e.target.value)}
              className="px-2 py-1 rounded border border-[#CBD5E1] bg-white text-[11px] text-[#1E293B]"
            >
              <option value="schools">Schools &amp; Colleges</option>
              <option value="hospitals">Hospitals &amp; Clinics</option>
              <option value="public-gathering-venues">Public Venues</option>
              <option value="transport-hubs">Transport Hubs</option>
              <option value="government-buildings">Govt Buildings</option>
              <option value="industrial-utilities">Industrial &amp; Utilities</option>
              <option value="police-stations">Police Stations</option>
              <option value="fire-stations">Fire Stations</option>
              <option value="shelters">Shelters</option>
            </select>
            <input
              type="text"
              value={satSearchQuery}
              onChange={(e) => setSatSearchQuery(e.target.value)}
              placeholder="Search RMK, Gummidipoondi, Chengalpattu..."
              className="w-48 px-2 py-1 rounded border border-[#CBD5E1] bg-white text-[11px] text-[#1E293B]"
            />
            <button
              type="submit"
              className="px-2.5 py-1 rounded bg-[#0F766E] text-white text-[11px] font-semibold cursor-pointer"
            >
              Locate
            </button>
            <select
              aria-label="Filter Satellite CMA District"
              value={satDistrict}
              onChange={(e) => setSatDistrict(e.target.value)}
              className="px-2 py-1 rounded border border-[#CBD5E1] bg-white text-[11px] text-[#1E293B]"
            >
              <option value="">All CMA Districts</option>
              <option value="Chennai">Chennai</option>
              <option value="Tiruvallur">Tiruvallur</option>
              <option value="Chengalpattu">Chengalpattu</option>
              <option value="Kancheepuram">Kancheepuram</option>
            </select>
            <select
              aria-label="Satellite Jump Region"
              defaultValue=""
              onChange={(e) => {
                const p = SAT_REGION_PRESETS.find((r) => r.key === e.target.value);
                if (p) setSatFlyTarget({ lat: p.lat, lng: p.lng, zoom: p.zoom, ts: Date.now() });
              }}
              className="px-2 py-1 rounded border border-[#CBD5E1] bg-white text-[11px] text-[#1E293B] max-w-[205px]"
            >
              <option value="">Jump to CMA Region...</option>
              {SAT_REGION_PRESETS.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.label}
                </option>
              ))}
            </select>
            {satSearchStatus && (
              <span className="text-[10px] font-medium text-[#0F766E]">{satSearchStatus}</span>
            )}
          </form>
          <div className="flex flex-wrap items-center gap-1">
            {[
              { key: 'schools', label: 'Schools & Colleges' },
              { key: 'hospitals', label: 'Hospitals' },
              { key: 'public_gathering_venues', label: 'Malls & Venues' },
              { key: 'transport_hubs', label: 'Transport Hubs' },
              { key: 'government_buildings', label: 'Govt Buildings' },
              { key: 'industrial_utilities', label: 'Industrial & Utilities' },
              { key: 'fire_stations', label: 'Fire' },
              { key: 'police_stations', label: 'Police' },
              { key: 'shelters', label: 'Shelters' },
              { key: 'cma', label: 'CMA Boundary' },
            ].map((it) => (
              <button
                key={it.key}
                type="button"
                onClick={() => toggleSatCmaLayer(it.key)}
                className={`px-2 py-0.5 rounded border text-[10px] font-semibold cursor-pointer transition-colors ${
                  satCmaLayers[it.key]
                    ? 'bg-[#0F766E] text-white border-[#0F766E]'
                    : 'bg-white text-[#64748B] border-[#CBD5E1]'
                }`}
              >
                {it.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Main Map Container */}
      <div className="relative h-[510px] w-full bg-[#E2E8F0]">
        <MapContainer
          center={center}
          zoom={hasReportCoords ? 14 : 12}
          preferCanvas={true}
          zoomAnimation={true}
          fadeAnimation={false}
          markerZoomAnimation={true}
          className="h-full w-full z-0"
          scrollWheelZoom={true}
        >
          <MapResizeObserver />
          <ZoomBandTracker onDetailChange={setDetailZoom} />
          <RecenterController
            centerLat={centerLat}
            centerLng={centerLng}
            triggerKey={centerTriggerKey}
            recenterSeq={recenterSeq}
            smoothFly={simActive}
          />
          <SatFlyController target={satFlyTarget} />

          {/* Region-Wide Clustered CMA GIS Layer (with viewport bbox loading at z13+) */}
          <ChennaiGisOverlay
            gisData={satGisData}
            cmaBoundary={satCmaBoundary}
            enabledLayers={satCmaLayers}
            onViewportChange={(nextVp) => {
              setSatViewport((prev) => {
                if (prev.zoom < 13 && nextVp.zoom < 13) return prev;
                if (prev.bbox === nextVp.bbox && prev.zoom === nextVp.zoom) return prev;
                return nextVp;
              });
            }}
          />

          {/* Stable Primary Basemap */}
          <TileLayer
            key={`bm-${activeBasemap.id}`}
            url={activeBasemap.url}
            attribution={activeBasemap.attribution}
            maxNativeZoom={activeBasemap.max_native_zoom || 15}
            maxZoom={activeBasemap.max_zoom || 19}
            keepBuffer={6}
            updateWhenZooming={false}
            updateWhenIdle={true}
          />

          {/* Temporal Swipe Pane — mounted ONLY when comparison enabled */}
          <Pane name="temporalComparePane" style={{ zIndex: 250, display: compareEnabled ? 'block' : 'none' }}>
            {compareEnabled && compareTileUrl && (
              <TemporalCompareLayer
                splitPct={compareSplitPct}
                tileUrl={compareTileUrl}
                maxNativeZoom={compareMaxNativeZoom}
              />
            )}
          </Pane>

          {/* Optional Place Labels Overlay */}
          {showLabels && baseId !== 'street_osm' && (
            <TileLayer
              url={REFERENCE_PLACES_URL}
              maxNativeZoom={18}
              maxZoom={19}
              opacity={0.9}
              keepBuffer={4}
              updateWhenZooming={false}
              updateWhenIdle={true}
              zIndex={310}
            />
          )}

          {/* Optional Flood Raster Overlay (SAR / MODIS) */}
          {effectiveActiveFlags.floodExtent && layers.sarRaster && activeFloodTileLayer?.tile_url_template && (
            <TileLayer
              key={`flood-${activeFloodTileLayer.id}-${activeFloodTileLayer.selected_observation_date}`}
              url={activeFloodTileLayer.tile_url_template}
              attribution={activeFloodTileLayer.attribution}
              maxNativeZoom={activeFloodTileLayer.max_zoom || 12}
              maxZoom={19}
              opacity={0.65}
              keepBuffer={4}
              updateWhenZooming={false}
              updateWhenIdle={true}
              zIndex={350}
            />
          )}

          {/* Optional RainViewer Radar / GPM IMERG Overlay */}
          {effectiveActiveFlags.rainfallWeather && radar?.status === 'AVAILABLE' && radar.tile_url_template && (
            <TileLayer
              key={`rv-${radar.observation_time}`}
              url={radar.tile_url_template}
              attribution={radar.attribution}
              maxNativeZoom={7}
              maxZoom={19}
              opacity={0.6}
              keepBuffer={4}
              updateWhenZooming={false}
              updateWhenIdle={true}
              zIndex={360}
            />
          )}

          {effectiveActiveFlags.rainfallWeather && !radar?.tile_url_template && imergLayer?.tile_url_template && (
            <TileLayer
              key={`imerg-${imergLayer.selected_observation_date}`}
              url={imergLayer.tile_url_template}
              attribution={imergLayer.attribution}
              maxNativeZoom={imergLayer.max_zoom || 6}
              maxZoom={19}
              opacity={0.55}
              keepBuffer={4}
              updateWhenZooming={false}
              updateWhenIdle={true}
              zIndex={360}
            />
          )}

          {/* Disaster Impact Assessment Rings (1 km & 2 km) & Localities + Roads */}
          {effectiveActiveFlags.impactZones && hasReportCoords && (
            <>
              <Circle center={center} radius={2000} pathOptions={IMPACT_2KM_STYLE} />
              <Circle center={center} radius={1000} pathOptions={IMPACT_1KM_STYLE} />
              {roadsGeoJson && (
                <GeoJSON
                  key={`roads-${complaint?.complaint_ref || 'default'}-${roadsGeoJson.features.length}`}
                  data={roadsGeoJson}
                  style={ROAD_STYLE}
                />
              )}
              {(infra.localities || []).slice(0, detailZoom ? 15 : 6).map((loc, i) => (
                <CircleMarker
                  key={`loc-${loc.geo_id || i}`}
                  center={[loc.latitude, loc.longitude]}
                  radius={4}
                  pathOptions={LOCALITY_STYLE}
                >
                  <Popup>
                    <div className="text-xs text-[#1E293B]">
                      <div className="font-bold text-[#B45309]">Locality: {loc.name}</div>
                      <div>{loc.distance_m} m from reported pin</div>
                    </div>
                  </Popup>
                </CircleMarker>
              ))}
            </>
          )}

          {/* Permanent Waterbodies & OSM Flood Context */}
          {effectiveActiveFlags.floodExtent &&
            (infra.waterbodies || []).map((wb, i) => (
              <CircleMarker
                key={`wb-${wb.geo_id || i}`}
                center={[wb.latitude, wb.longitude]}
                radius={5}
                pathOptions={WATERBODY_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#0891B2]">Permanent Waterbody: {wb.name || 'Unnamed'}</div>
                    <div>{wb.distance_m} m (straight-line)</div>
                    <div className="text-[11px] text-[#64748B]">{wb.source}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.floodExtent &&
            osmFloodTags.map((ft, i) => (
              <CircleMarker
                key={`osm-ft-${i}`}
                center={[ft.latitude, ft.longitude]}
                radius={6}
                pathOptions={OSM_FLOOD_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#0284C7]">{ft.name}</div>
                    <div>{ft.distance_m} m away</div>
                    <div className="text-[11px] text-[#64748B]">{ft.source}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {/* Authoritative JTWC / GDACS Cyclone Tracks & Forecast Uncertainty Cone */}
          {effectiveActiveFlags.cycloneMonitoring && cycloneGeom && (
            <>
              {(cycloneGeom.forecast_cones || []).map((ring, idx) => (
                <Polygon key={`tc-cone-${idx}`} positions={ring} pathOptions={CYCLONE_CONE_STYLE}>
                  <Popup>
                    <div className="text-xs text-[#1E293B]">
                      <div className="font-bold text-[#9333EA]">
                        {cycloneGeom.event_name} Forecast Cone ({cycloneGeom.source})
                      </div>
                      <div>Alert Level: {cycloneGeom.alert_level}</div>
                      <div>Updated: {formatUtcTimestamp(cycloneGeom.modified_at)}</div>
                    </div>
                  </Popup>
                </Polygon>
              ))}
              {(cycloneGeom.track_lines || []).map((line, idx) => (
                <Polyline key={`tc-line-${idx}`} positions={line} pathOptions={CYCLONE_LINE_STYLE} />
              ))}
              {(cycloneGeom.storm_points || []).map((pt, idx) => (
                <Marker key={`tc-pt-${idx}`} position={[pt.latitude, pt.longitude]} icon={tcIcon}>
                  <Popup>
                    <div className="text-xs text-[#1E293B]">
                      <div className="font-bold text-[#7E22CE]">
                        {cycloneGeom.event_name} • {pt.label}
                      </div>
                      <div>Source: {cycloneGeom.source}</div>
                    </div>
                  </Popup>
                </Marker>
              ))}
            </>
          )}

          {/* Fire Hotspots (NASA FIRMS) & EONET Natural Hazard Events */}
          {effectiveActiveFlags.fireHotspots &&
            hotspots.map((hs, idx) => (
              <CircleMarker
                key={`firms-${idx}`}
                center={[hs.latitude, hs.longitude]}
                radius={7}
                pathOptions={HOTSPOT_STYLE}
              >
                <Popup>
                  <div className="text-xs space-y-1 min-w-[200px] text-[#1E293B]">
                    <div className="font-bold text-[#EA580C]">
                      Satellite Thermal Anomaly (Unverified Fire Signal)
                    </div>
                    <div>Satellite: {hs.satellite} • Confidence: {hs.confidence}</div>
                    <div>FRP: {hs.frp_mw ?? '—'} MW • Temp: {hs.brightness_k ?? '—'} K</div>
                    <div>Observed: {hs.observation_time || 'Unknown'}</div>
                    {hs.nearest_school && <div>Nearest School: {hs.nearest_school}</div>}
                    {hs.nearest_hospital && <div>Nearest Hospital: {hs.nearest_hospital}</div>}
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.fireHotspots &&
            eonetEvents
              .filter((ev) => Number.isFinite(Number(ev.latitude)) && Number.isFinite(Number(ev.longitude)))
              .map((ev) => (
                <Marker key={`eonet-${ev.id}`} position={[Number(ev.latitude), Number(ev.longitude)]} icon={eonetIcon}>
                  <Popup>
                    <div className="text-xs space-y-1 text-[#1E293B]">
                      <div className="font-bold text-[#D97706]">NASA EONET: {ev.title}</div>
                      <div>Categories: {(ev.categories || []).join(', ')}</div>
                      <div>Observed: {ev.observation_time || '—'}</div>
                    </div>
                  </Popup>
                </Marker>
              ))}

          {/* Emergency Facilities & Schools */}
          {effectiveActiveFlags.emergencyFacilities &&
            (infra.hospitals || []).slice(0, detailZoom ? 20 : 8).map((hp, i) => (
              <CircleMarker
                key={`hp-${hp.geo_id || i}`}
                center={[hp.latitude, hp.longitude]}
                radius={6}
                pathOptions={HOSPITAL_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#E11D48]">Hospital: {hp.name}</div>
                    <div>{hp.distance_m} m away • {hp.address || hp.zone || 'Chennai'}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.schools || []).slice(0, detailZoom ? 25 : 8).map((sc, i) => (
              <CircleMarker
                key={`sc-${sc.geo_id || i}`}
                center={[sc.latitude, sc.longitude]}
                radius={5}
                pathOptions={SCHOOL_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#0F766E]">School / College: {sc.name}</div>
                    <div>{sc.distance_m} m away • {sc.zone || 'Chennai'}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.fire_stations || []).map((fs, i) => (
              <CircleMarker
                key={`fs-${fs.geo_id || i}`}
                center={[fs.latitude, fs.longitude]}
                radius={6}
                pathOptions={FIRE_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#7C3AED]">Fire Station: {fs.name}</div>
                    <div>{fs.distance_m} m away</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.police_stations || []).map((ps, i) => (
              <CircleMarker
                key={`ps-${ps.geo_id || i}`}
                center={[ps.latitude, ps.longitude]}
                radius={5}
                pathOptions={POLICE_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#4338CA]">Police Station: {ps.name}</div>
                    <div>{ps.distance_m} m away</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.government_buildings || []).slice(0, detailZoom ? 20 : 8).map((gb, i) => (
              <CircleMarker
                key={`gb-${gb.geo_id || i}`}
                center={[gb.latitude, gb.longitude]}
                radius={5}
                pathOptions={GOVT_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#3730A3]">Govt Facility: {gb.name}</div>
                    <div>{gb.distance_m} m away • {gb.district || gb.zone || 'Chennai CMA'}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.public_gathering_venues || []).slice(0, detailZoom ? 20 : 8).map((pv, i) => (
              <CircleMarker
                key={`pv-${pv.geo_id || i}`}
                center={[pv.latitude, pv.longitude]}
                radius={5}
                pathOptions={VENUE_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#BE185D]">{pv.venue_type || 'Public Venue'}: {pv.name}</div>
                    <div>{pv.distance_m} m away • {pv.district || pv.zone || 'Chennai CMA'}</div>
                    {pv.capacity != null && (
                      <div className="text-[10px] text-[#64748B]">Listed cap: {pv.capacity} (not live occupancy)</div>
                    )}
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.transport_hubs || []).slice(0, detailZoom ? 15 : 6).map((th, i) => (
              <CircleMarker
                key={`th-${th.geo_id || i}`}
                center={[th.latitude, th.longitude]}
                radius={5}
                pathOptions={TRANS_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#0369A1]">{th.transit_mode || 'Transit'}: {th.name}</div>
                    <div>{th.distance_m} m away • {th.operator_name || th.district || 'CMA'}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.emergencyFacilities &&
            (infra.industrial_utilities || []).slice(0, detailZoom ? 15 : 6).map((iu, i) => (
              <CircleMarker
                key={`iu-${iu.geo_id || i}`}
                center={[iu.latitude, iu.longitude]}
                radius={5}
                pathOptions={IND_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#B45309]">Industrial/Utility: {iu.name}</div>
                    <div>{iu.distance_m} m away • {iu.subcategory || iu.category}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {/* Shelters and Assembly Points */}
          {effectiveActiveFlags.sheltersAssembly &&
            (infra.shelters || []).map((sh, i) => (
              <CircleMarker
                key={`sh-${sh.geo_id || i}`}
                center={[sh.latitude, sh.longitude]}
                radius={6}
                pathOptions={SHELTER_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#15803D]">Disaster Shelter: {sh.name}</div>
                    <div>{sh.distance_m} m away</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {effectiveActiveFlags.sheltersAssembly &&
            (infra.assembly_points || []).map((ap) => (
              <CircleMarker
                key={`ap-sat-${ap.id}`}
                center={[ap.latitude, ap.longitude]}
                radius={5}
                pathOptions={ap.readiness_status === 'COMPROMISED' ? AP_BLOCKED_STYLE : AP_READY_STYLE}
              >
                <Popup>
                  <div className="text-xs text-[#1E293B]">
                    <div className="font-bold text-[#059669]">Assembly Point: {ap.name}</div>
                    <div>Status: {ap.readiness_status} • Capacity: {ap.capacity}</div>
                    <div>{ap.distance_m} m away</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {/* Citizen Emergency Incident Pin + Other Citizen Reports */}
          {effectiveActiveFlags.citizenReports && hasReportCoords && complaint?.status !== 'RESOLVED' && (
            <>
              {complaint.location_accuracy_m && Number(complaint.location_accuracy_m) > 0 && (
                <Circle
                  center={center}
                  radius={Math.min(400, Number(complaint.location_accuracy_m))}
                  pathOptions={ACCURACY_RING_STYLE}
                />
              )}
              <Marker position={center} icon={incidentPinIcon} zIndexOffset={900}>
                <Popup>
                  <div className="text-xs space-y-1 min-w-[210px] text-[#1E293B]">
                    <div className="font-bold text-[#DC2626]">
                      REPORT: {complaint.complaint_ref}
                    </div>
                    <div className="font-semibold">
                      {complaint.place_name || complaint.formatted_address || complaint.location_label}
                    </div>
                    <div className="text-[11px] text-[#64748B] tabular-nums">
                      {centerLat.toFixed(6)}, {centerLng.toFixed(6)} • {complaint.location_source || 'REPORTED'}
                    </div>
                    <div className="text-[11px] text-[#64748B]">
                      {complaint.disaster_category} • {complaint.status}
                    </div>
                  </div>
                </Popup>
              </Marker>
            </>
          )}

          {effectiveActiveFlags.citizenReports &&
            otherComplaints.map((c) => (
              <Marker
                key={`other-cmp-${c.complaint_ref}`}
                position={[Number(c.latitude), Number(c.longitude)]}
                icon={otherIncidentIcon}
              >
                <Popup>
                  <div className="text-xs space-y-0.5 text-[#1E293B]">
                    <div className="font-bold text-[#991B1B]">
                      {c.complaint_ref} • {c.disaster_category}
                    </div>
                    <div>{c.place_name || c.formatted_address || c.location_label}</div>
                    <div className="text-[11px] text-[#64748B]">Status: {c.status}</div>
                  </div>
                </Popup>
              </Marker>
            ))}

          {/* Officer GPS Point & 3D Response Vehicle */}
          {effectiveActiveFlags.officerGps && hasVehicle && !effectiveActiveFlags.responseVehicle && (
            <Marker
              position={[Number(track.current_latitude), Number(track.current_longitude)]}
              icon={officerGpsIcon}
            >
              <Popup>
                <div className="text-xs text-[#1E293B]">
                  <div className="font-bold text-[#0284C7]">Officer GPS Fix</div>
                  <div>Source: {track.is_simulated ? 'SIMULATED DEMO' : track.gps_source}</div>
                  <div>Updated: {formatUtcTimestamp(track.last_location_update || track.last_gps_at)}</div>
                </div>
              </Popup>
            </Marker>
          )}

          {effectiveActiveFlags.responseVehicle &&
            hasVehicle &&
            track?.response_status !== 'RESOLVED' &&
            track?.response_status !== 'CANCELLED' && (
            <>
              {routeCoords.length >= 2 && (
                <Polyline
                  positions={routeCoords}
                  pathOptions={track.is_simulated ? SIM_ROUTE_STYLE : REAL_ROUTE_STYLE}
                />
              )}
              <EmergencyTruckMarker
                position={[Number(track.current_latitude), Number(track.current_longitude)]}
                routeCoordinates={routeCoords}
                destinationPos={hasReportCoords ? center : null}
                isSimulated={Boolean(track.is_simulated)}
                isStale={false}
                lastTimestamp={track.last_location_update || track.last_gps_at}
                popupContent={
                  <div className="text-xs space-y-1 min-w-[190px] text-[#1E293B]">
                    <div className="font-bold text-[#EA580C]">
                      {track.assigned_officer_name || 'Assigned Officer'} • {track.assigned_unit_label}
                    </div>
                    <div>Status: {track.response_status}</div>
                    {track.road_eta_minutes !== null && track.road_eta_minutes !== undefined && (
                      <div className="font-semibold">
                        ETA {Math.round(track.road_eta_minutes)} min • {track.road_travel_distance_km ?? track.distance_remaining_km} km
                      </div>
                    )}
                    <div className="text-[11px] text-[#64748B]">
                      Source: {track.is_simulated ? 'SIMULATED DEMO' : track.gps_source}
                    </div>
                  </div>
                }
              />
            </>
          )}

          {/* Animated Disaster Simulation Overlay (strictly isolated & labelled SIMULATED) */}
          {simActive && (
            <SimulationOverlayLayer simulationState={simulationState} teams={simTeams} />
          )}
        </MapContainer>

        {simActive && (
          <div className="pointer-events-none absolute top-3 left-14 right-3 z-[460] flex flex-wrap items-center justify-between gap-2">
            <div className="px-3 py-1.5 rounded-lg bg-[#5B21B6]/92 border border-[#DDD6FE] text-white text-[11px] font-bold shadow-md flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-[#FBBF24] animate-ping" />
              <span>SIMULATION MODE — {simScenario?.disaster_type?.toUpperCase()} ({simulationState?.status})</span>
              {simulationState?.current_sim_hhmm && (
                <span className="px-1.5 py-0.5 rounded bg-white/15 font-mono">
                  {simulationState.current_sim_hhmm} UTC
                </span>
              )}
            </div>
            {simulationState?.telemetry && (
              <div className="px-2.5 py-1 rounded-lg bg-white/95 border border-[#C084FC] text-[#1E293B] text-[11px] font-semibold shadow-md tabular-nums">
                {simulationState.scenario_key === 'fire_emergency'
                  ? `Hotspots: ${simulationState.telemetry.thermal_hotspots_count} • Max ${simulationState.telemetry.max_brightness_k} K (${simulationState.telemetry.max_frp_mw} MW)`
                  : simulationState.scenario_key === 'cyclone_impact'
                    ? `Wind: ${simulationState.telemetry.wind_speed_kmh} km/h • Rain: ${simulationState.telemetry.rainfall_mm_hr} mm/h • Radius ${simulationState.telemetry.affected_radius_m} m`
                    : `Rain: ${simulationState.telemetry.rainfall_mm_hr} mm/h • Water: ${simulationState.telemetry.water_level_m} m • Area ${simulationState.telemetry.affected_area_km2 ?? simulationState.telemetry.inundation_area_km2} km²`}
              </div>
            )}
          </div>
        )}

        {compareEnabled && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-0 bottom-0 z-[450] w-0.5 bg-[#FFFFFF] shadow-[0_0_8px_rgba(15,23,42,0.6)]"
            style={{ left: `${compareSplitPct}%` }}
          >
            <div className="absolute top-3 -translate-x-1/2 px-2 py-0.5 rounded bg-[#0F172A]/90 text-white text-[10px] font-bold whitespace-nowrap">
              Before | After
            </div>
          </div>
        )}
      </div>

      {/* Symbology Legend */}
      <div className="p-3 bg-[#F8FAFC] border-t border-[#E2E8F0]">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
          <span className="text-[10px] font-bold uppercase tracking-wider text-[#475569]">
            Map Symbology & Active Layer Legend
          </span>
          <span className="text-[10px] text-[#64748B]">
            Canvas-accelerated • Tile-buffered • {detailZoom ? 'Street detail (z13+)' : 'Regional overview'}
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-1.5 text-[11px]">
          {legendItems.map((item) => (
            <div
              key={item.key}
              className={`flex items-center gap-2 ${item.active ? 'text-[#1E293B] font-medium' : 'text-[#94A3B8]'}`}
            >
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: item.active ? item.color : '#CBD5E1' }}
              />
              <span className="truncate">{item.label}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default memo(SatelliteIntelMap);
