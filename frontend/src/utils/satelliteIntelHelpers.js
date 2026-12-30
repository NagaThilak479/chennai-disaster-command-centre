/**
 * Pure formatting, layer symbology, and freshness classification helpers for
 * Satellite & Disaster Intelligence.
 */

export const FEED_CLASSIFICATIONS = {
  LIVE_FIELD_RESPONSE: {
    key: 'LIVE_FIELD_RESPONSE',
    label: 'LIVE FIELD RESPONSE',
    tone: 'live',
    badgeClass: 'bg-[#15803D]/15 text-[#15803D] border-[#15803D]/30',
    description: 'Genuine officer device GPS & dispatch telemetry (real-time updates only).',
  },
  NEAR_REAL_TIME_SATELLITE: {
    key: 'NEAR_REAL_TIME_SATELLITE',
    label: 'NEAR-REAL-TIME SATELLITE INTELLIGENCE',
    tone: 'nrt',
    badgeClass: 'bg-[#0284C7]/15 text-[#0369A1] border-[#0284C7]/30',
    description: 'Latest Earth-observation overpass, SAR water product, or radar mosaic (subject to orbital revisit latency).',
  },
  HISTORICAL_SATELLITE: {
    key: 'HISTORICAL_SATELLITE',
    label: 'HISTORICAL SATELLITE IMAGERY',
    tone: 'historical',
    badgeClass: 'bg-[#7C3AED]/15 text-[#6D28D9] border-[#7C3AED]/30',
    description: 'Archived imagery or annual cloudless composite for pre/post reference.',
  },
  UNAVAILABLE: {
    key: 'UNAVAILABLE',
    label: 'FEED UNAVAILABLE',
    tone: 'muted',
    badgeClass: 'bg-[#64748B]/15 text-[#475569] border-[#64748B]/30',
    description: 'Provider unavailable or requires backend configuration.',
  },
};

export function classifyFeedFreshness({ isLive = false, freshnessTier = 'UNAVAILABLE', status = 'AVAILABLE' } = {}) {
  if (status === 'UNAVAILABLE' || status === 'DISABLED' || status === 'KEY_REQUIRED') {
    return FEED_CLASSIFICATIONS.UNAVAILABLE;
  }
  if (isLive === true) {
    return FEED_CLASSIFICATIONS.LIVE_FIELD_RESPONSE;
  }
  if (freshnessTier === 'HISTORICAL_SATELLITE') {
    return FEED_CLASSIFICATIONS.HISTORICAL_SATELLITE;
  }
  if (freshnessTier === 'NEAR_REAL_TIME_SATELLITE') {
    return FEED_CLASSIFICATIONS.NEAR_REAL_TIME_SATELLITE;
  }
  return FEED_CLASSIFICATIONS.UNAVAILABLE;
}

export const EPISTEMIC_LABELS = {
  CITIZEN_REPORT: {
    label: 'Citizen-Reported Incident',
    badgeClass: 'bg-[#DC2626]/10 text-[#B91C1C] border-[#DC2626]/25',
  },
  SATELLITE_OBSERVATION: {
    label: 'Satellite Observation (Unverified Signal)',
    badgeClass: 'bg-[#0284C7]/10 text-[#0369A1] border-[#0284C7]/25',
  },
  WEATHER_OBSERVATION_AND_FORECAST: {
    label: 'Weather / Hydro Observation & Forecast',
    badgeClass: 'bg-[#0F766E]/10 text-[#0F766E] border-[#0F766E]/25',
  },
  OFFICIAL_CONFIRMATION: {
    label: 'Official EMS / GDACS Product',
    badgeClass: 'bg-[#15803D]/10 text-[#15803D] border-[#15803D]/25',
  },
  MODEL_ASSESSMENT: {
    label: 'Advisory Model Estimate (Not Official Confirmation)',
    badgeClass: 'bg-[#D97706]/10 text-[#B45309] border-[#D97706]/25',
  },
};

export function formatUtcTimestamp(ts) {
  if (!ts) return 'Unavailable';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return String(ts);
  return d.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function isLayerDataAvailable(key, intelligence, complaint) {
  if (!intelligence && key !== 'citizenReports' && key !== 'officerGps' && key !== 'responseVehicle') {
    return false;
  }
  switch (key) {
    case 'floodExtent':
      return Boolean(
        intelligence?.flood_detection?.sar_layer?.tile_url_template ||
          intelligence?.flood_detection?.optical_flood_layer?.tile_url_template ||
          (intelligence?.infrastructure_exposure?.nearby?.waterbodies || []).length > 0
      );
    case 'fireHotspots': {
      const st = intelligence?.fire_detection?.status;
      return st === 'AVAILABLE' || (intelligence?.natural_hazard_events?.events || []).length > 0;
    }
    case 'rainfallWeather':
      return Boolean(
        intelligence?.weather_radar?.status === 'AVAILABLE' ||
          intelligence?.cyclone_and_rainfall?.imerg_satellite_precip?.tile_url_template
      );
    case 'cycloneMonitoring':
      return Boolean(
        intelligence?.cyclone_and_rainfall?.gdacs_cyclones?.active_cyclone_geometry ||
          (intelligence?.cyclone_and_rainfall?.gdacs_cyclones?.cyclones || []).length > 0
      );
    case 'impactZones':
      return Boolean(intelligence?.target || complaint?.latitude);
    case 'citizenReports':
      return true;
    case 'officerGps':
    case 'responseVehicle': {
      const tr = complaint?.response_track;
      return Boolean(tr && tr.gps_available && Number.isFinite(Number(tr.current_latitude)));
    }
    case 'emergencyFacilities': {
      const c = intelligence?.infrastructure_exposure?.counts || {};
      return (c.hospitals || 0) + (c.fire_stations || 0) + (c.police_stations || 0) + (c.schools || 0) > 0;
    }
    case 'sheltersAssembly': {
      const c = intelligence?.infrastructure_exposure?.counts || {};
      return (c.shelters || 0) + (c.assembly_points || 0) > 0;
    }
    default:
      return false;
  }
}

export function buildSatelliteMapLegend(layerFlags = {}) {
  return [
    { key: 'citizenReports', label: 'Citizen Emergency Pin & Accuracy Ring', color: '#DC2626', active: Boolean(layerFlags.citizenReports) },
    { key: 'officerGps', label: 'Officer GPS Telemetry Point (Live / Demo)', color: '#0284C7', active: Boolean(layerFlags.officerGps) },
    { key: 'responseVehicle', label: '3D Emergency Truck & OSRM Road Route', color: '#EA580C', active: Boolean(layerFlags.responseVehicle) },
    { key: 'floodExtent', label: 'Sentinel-1 SAR / MODIS Flood & Waterbodies', color: '#0891B2', active: Boolean(layerFlags.floodExtent) },
    { key: 'fireHotspots', label: 'NASA FIRMS Thermal Hotspots / EONET Events', color: '#F97316', active: Boolean(layerFlags.fireHotspots) },
    { key: 'rainfallWeather', label: 'RainViewer Radar / GPM IMERG Rainfall', color: '#2563EB', active: Boolean(layerFlags.rainfallWeather) },
    { key: 'cycloneMonitoring', label: 'JTWC / GDACS Cyclone Track & Forecast Cone', color: '#9333EA', active: Boolean(layerFlags.cycloneMonitoring) },
    { key: 'impactZones', label: '1 km / 2 km Impact Zones, Localities & Roads', color: '#B45309', active: Boolean(layerFlags.impactZones) },
    { key: 'emergencyFacilities', label: 'Schools, Hospitals, Fire & Police Stations', color: '#E11D48', active: Boolean(layerFlags.emergencyFacilities) },
    { key: 'sheltersAssembly', label: 'Disaster Shelters & Safe Assembly Points', color: '#15803D', active: Boolean(layerFlags.sheltersAssembly) },
  ];
}
