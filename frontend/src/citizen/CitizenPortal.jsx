import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  ShieldCheck,
  AlertTriangle,
  Search,
  Phone,
  MapPin,
  Crosshair,
  Camera,
  CheckCircle2,
  Clock,
  ArrowLeft,
  Send,
  Copy,
  Trash2,
  Loader2,
  Shield,
  XCircle,
  Navigation,
  Radio,
} from 'lucide-react';
import { api, API_BASE } from '../services/api';
import { useComplaintTrackingWebSocket } from '../hooks/useCommandWebSocket';
import {
  deriveTrackingDisplay,
  isTerminalTrackingState,
  mergeFreshTrackingData,
  mergeTrackingWsMessage,
  parseTrackingPayload,
} from '../utils/tracking';
import CitizenLocationPickerMap from './CitizenLocationPickerMap';
import CitizenLiveTrackingMap from './CitizenLiveTrackingMap';
import CitizenResponseSummary from './CitizenResponseSummary';

const CATEGORIES = [
  { id: 'Fire', label: 'Fire / Smoke', desc: 'Flames, smoke, or electrical spark' },
  { id: 'Flood', label: 'Flooding / Water', desc: 'Rising water or blocked drains' },
  { id: 'Chemical / Gas Leak', label: 'Chemical / Gas Leak', desc: 'Lab spill, fumes, or gas odor' },
  { id: 'Building Damage', label: 'Building Damage', desc: 'Wall crack, ceiling fall, or debris' },
  { id: 'Medical Emergency', label: 'Medical Emergency', desc: 'Injury, fainting, or urgent aid' },
  { id: 'Storm / Other', label: 'Storm / Other Hazard', desc: 'Downed tree, power line, or other' },
];

const URGENCY_LEVELS = [
  { id: 'LOW', label: 'Low', style: 'border-[#15803D]/40 bg-[#15803D]/10 text-[#15803D]' },
  { id: 'MODERATE', label: 'Moderate', style: 'border-[#D97706]/40 bg-[#D97706]/10 text-[#B45309]' },
  { id: 'HIGH', label: 'High', style: 'border-[#D97706] bg-[#D97706]/15 text-[#B45309]' },
  { id: 'CRITICAL', label: 'Critical', style: 'border-[#DC2626] bg-[#DC2626]/10 text-[#DC2626]' },
];

const STATUS_STEPS = [
  { id: 'SUBMITTED', label: 'Submitted' },
  { id: 'UNDER_REVIEW', label: 'Under Review' },
  { id: 'VERIFIED', label: 'Verified' },
  { id: 'RESPONSE_DISPATCHED', label: 'Help Dispatched' },
  { id: 'RESOLVED', label: 'Resolved' },
];

function fileToBase64Item(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () =>
      resolve({
        filename: file.name,
        content_type: file.type || 'image/jpeg',
        data_base64: String(reader.result || ''),
      });
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function initialCitizenPage() {
  const path = window.location.pathname.toLowerCase();
  if (path.startsWith('/report')) return 'report';
  if (path.startsWith('/track')) return 'track';
  return 'landing';
}

function readInitialRef() {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get('ref');
    if (fromUrl) return fromUrl.trim().toUpperCase();
    return sessionStorage.getItem('schoolsafe_tracked_ref') || '';
  } catch {
    return '';
  }
}

export default function CitizenPortal({ onSwitchToOfficer }) {
  const [page, setPageState] = useState(initialCitizenPage);
  const [emergencyContact, setEmergencyContact] = useState('+91 80 2299 0112');
  const [confirmation, setConfirmation] = useState(null);

  // Report Form State (no preselected demo location)
  const [category, setCategory] = useState('Fire');
  const [urgency, setUrgency] = useState('HIGH');
  const [locationLabel, setLocationLabel] = useState('');
  const [placeName, setPlaceName] = useState('');
  const [formattedAddress, setFormattedAddress] = useState('');
  const [latitude, setLatitude] = useState(null);
  const [longitude, setLongitude] = useState(null);
  const [locationSource, setLocationSource] = useState(null); // SEARCH | GPS | MAP_PIN
  const [locationAccuracy, setLocationAccuracy] = useState(null);
  const [recenterSeq, setRecenterSeq] = useState(0);
  const [locatingGps, setLocatingGps] = useState(false);
  const [gpsError, setGpsError] = useState('');
  const [gpsNotice, setGpsNotice] = useState('');
  const [resolvingAddress, setResolvingAddress] = useState(false);

  // Location Search Autocomplete State
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);

  const [description, setDescription] = useState('');
  const [reporterName, setReporterName] = useState('');
  const [reporterContact, setReporterContact] = useState('');
  const [photos, setPhotos] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);

  const reverseSeqRef = useRef(0);
  const searchBoxRef = useRef(null);

  // Tracking State (persisted in URL & sessionStorage so page refresh preserves state)
  const [trackRefInput, setTrackRefInput] = useState(readInitialRef);
  const [trackCodeInput, setTrackCodeInput] = useState('');
  const [trackedData, setTrackedData] = useState(null);
  const [trackLoading, setTrackLoading] = useState(false);
  const [trackError, setTrackError] = useState(null);
  const [connectionNotice, setConnectionNotice] = useState(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [copied, setCopied] = useState(false);
  const [demoTrackMode, setDemoTrackMode] = useState(() => {
    try {
      return new URLSearchParams(window.location.search).get('demo_track') === '1';
    } catch {
      return false;
    }
  });
  const pollInFlightRef = useRef(false);

  const setPage = useCallback((nextPage, refOverride = null) => {
    setPageState(nextPage);
    const pathMap = {
      landing: '/',
      report: '/report',
      track: '/track',
      confirm: '/report',
    };
    let nextUrl = pathMap[nextPage] || '/';
    if (nextPage === 'track' && refOverride) {
      nextUrl = `/track?ref=${encodeURIComponent(refOverride)}`;
    }
    if (window.location.pathname + window.location.search !== nextUrl) {
      window.history.pushState({}, '', nextUrl);
    }
  }, []);

  useEffect(() => {
    api
      .getPublicEmergencyInfo()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0 && list[0]?.emergency_contact) {
          setEmergencyContact(list[0].emergency_contact);
        }
      })
      .catch(() => {});
  }, []);

  // Debounced real location search (Nominatim + Chennai OSM DB)
  useEffect(() => {
    const cleaned = searchQuery.trim();
    if (cleaned.length < 2) {
      setSearchResults([]);
      setSearchLoading(false);
      setSearchError('');
      return undefined;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setSearchLoading(true);
      setSearchError('');
      try {
        const res = await api.searchLocations(cleaned, controller.signal);
        setSearchResults(Array.isArray(res?.results) ? res.results : []);
        setSearchOpen(true);
      } catch (err) {
        if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') return;
        setSearchResults([]);
        setSearchError(err?.message || 'Unable to search locations right now.');
      } finally {
        setSearchLoading(false);
      }
    }, 350);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [searchQuery]);

  // Close autocomplete dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const refreshTracked = useCallback(async (refVal, codeVal = '', { silent = false } = {}) => {
    const cleaned = (refVal || '').trim().toUpperCase();
    if (!cleaned) return;
    if (silent && pollInFlightRef.current) return;
    if (silent) {
      pollInFlightRef.current = true;
    } else {
      setTrackLoading(true);
      setTrackError(null);
    }
    try {
      const trackingRes = await api.getComplaintTracking(cleaned, codeVal);
      setTrackedData((prev) =>
        silent ? mergeFreshTrackingData(prev, trackingRes) : parseTrackingPayload(trackingRes)
      );
      setTrackError(null);
      setConnectionNotice(null);
      try {
        sessionStorage.setItem('schoolsafe_tracked_ref', cleaned);
      } catch {
        // Ignore storage error
      }
      const targetUrl = `/track?ref=${encodeURIComponent(cleaned)}`;
      if (window.location.pathname === '/track' && window.location.search !== `?ref=${encodeURIComponent(cleaned)}`) {
        window.history.replaceState({}, '', targetUrl);
      }
    } catch (err) {
      if (silent) {
        setConnectionNotice('Connection temporarily interrupted — retrying live updates...');
      } else {
        setTrackedData(null);
        setTrackError(err?.message || 'Unable to locate that complaint reference.');
      }
    } finally {
      if (silent) {
        pollInFlightRef.current = false;
      } else {
        setTrackLoading(false);
      }
    }
  }, []);

  const refreshDemoPreview = useCallback(async ({ silent = false } = {}) => {
    if (!silent) {
      setTrackLoading(true);
      setTrackError(null);
    }
    try {
      const demoPayload = await api.getPublicDemoTrackPreview();
      if (!demoPayload?.active) {
        setDemoTrackMode(false);
        setTrackedData(null);
        setTrackError('No active demo simulation vehicle is dispatched right now.');
        return;
      }
      setDemoTrackMode(true);
      setTrackedData(parseTrackingPayload(demoPayload));
      setTrackError(null);
      setConnectionNotice(null);
    } catch (err) {
      if (!silent) {
        setTrackError(err?.message || 'Unable to load demo tracking preview.');
      }
    } finally {
      if (!silent) setTrackLoading(false);
    }
  }, []);

  // Auto-load persisted complaint on /track refresh
  useEffect(() => {
    if (page === 'track' && demoTrackMode) {
      refreshDemoPreview();
    } else if (page === 'track' && trackRefInput) {
      refreshTracked(trackRefInput, trackCodeInput);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  // Isolated polling loop while Citizen Demo Tracking Preview is open
  useEffect(() => {
    if (page !== 'track' || !demoTrackMode) return undefined;
    const status = trackedData?.response?.response_status;
    if (status === 'ARRIVED' || status === 'RESOLVED' || status === 'CANCELLED') return undefined;
    const t = setInterval(() => refreshDemoPreview({ silent: true }), 2500);
    return () => clearInterval(t);
  }, [page, demoTrackMode, trackedData?.response?.response_status, refreshDemoPreview]);

  const terminalTracking = isTerminalTrackingState(trackedData);
  const activeTrackedRef = demoTrackMode ? '' : (trackedData?.complaint_ref || '');
  const wsTrackingEnabled = Boolean(page === 'track' && !demoTrackMode && activeTrackedRef && !terminalTracking);

  // WebSocket scoped strictly to tracked complaint
  const handleWsMessage = useCallback(
    (msg) => {
      if (!activeTrackedRef || !msg?.type) return;
      setConnectionNotice(null);
      setTrackedData((prev) => mergeTrackingWsMessage(prev, msg));

      if (msg.type === 'complaint_updated') {
        refreshTracked(activeTrackedRef, trackCodeInput, { silent: true });
      } else if (
        msg.type === 'response_location_update' &&
        msg.data?.complaint_ref === activeTrackedRef &&
        ['APPROACHING', 'ARRIVED', 'RESOLVED', 'CANCELLED'].includes(
          msg.data?.response?.response_status
        )
      ) {
        refreshTracked(activeTrackedRef, trackCodeInput, { silent: true });
      }
    },
    [activeTrackedRef, trackCodeInput, refreshTracked]
  );

  const handlePollTracking = useCallback(
    (refVal, codeVal) => api.getComplaintTracking(refVal, codeVal),
    []
  );

  const handlePollData = useCallback((freshData) => {
    setTrackedData((prev) => mergeFreshTrackingData(prev, freshData));
    setTrackError(null);
    setConnectionNotice(null);
  }, []);

  const handlePollError = useCallback(() => {
    setConnectionNotice('Connection temporarily interrupted — retrying live updates...');
  }, []);

  const { wsStatus } = useComplaintTrackingWebSocket({
    complaintRef: activeTrackedRef,
    trackingCode: trackCodeInput,
    enabled: wsTrackingEnabled,
    onMessage: handleWsMessage,
    fetchTracking: handlePollTracking,
    onPollData: handlePollData,
    onPollError: handlePollError,
  });

  // Periodic tick to detect stale GPS timestamps while tracking is active
  useEffect(() => {
    if (!wsTrackingEnabled) return undefined;
    const timer = setInterval(() => {
      setNowMs(Date.now());
    }, 10000);
    return () => clearInterval(timer);
  }, [wsTrackingEnabled]);

  const resolveAddressForCoords = useCallback(async (lat, lng) => {
    const seq = ++reverseSeqRef.current;
    setResolvingAddress(true);
    try {
      const res = await api.reverseGeocodeLocation(lat, lng);
      if (seq !== reverseSeqRef.current) return;
      if (res?.formatted_address || res?.place_name) {
        setPlaceName(res.place_name || '');
        setFormattedAddress(res.formatted_address || res.place_name || '');
      } else {
        setPlaceName('');
        setFormattedAddress('');
      }
    } catch {
      if (seq !== reverseSeqRef.current) return;
      setPlaceName('');
      setFormattedAddress('');
    } finally {
      if (seq === reverseSeqRef.current) {
        setResolvingAddress(false);
      }
    }
  }, []);

  const handleSelectSearchResult = (item) => {
    const lat = Number(item.latitude);
    const lng = Number(item.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

    reverseSeqRef.current += 1; // Cancel pending reverse geocode
    setResolvingAddress(false);
    setLatitude(Number(lat.toFixed(6)));
    setLongitude(Number(lng.toFixed(6)));
    setPlaceName(item.place_name || '');
    setFormattedAddress(item.formatted_address || item.place_name || '');
    setLocationSource('SEARCH');
    setLocationAccuracy(null);
    setRecenterSeq((n) => n + 1);
    setSearchQuery(item.place_name || item.formatted_address || '');
    setSearchOpen(false);
    setGpsError('');
    setGpsNotice('');
    setFormError(null);
  };

  const handleMapPinSelect = useCallback(
    (lat, lng) => {
      setLatitude(lat);
      setLongitude(lng);
      setLocationSource('MAP_PIN');
      setLocationAccuracy(null);
      setGpsError('');
      setGpsNotice('');
      setFormError(null);
      resolveAddressForCoords(lat, lng);
    },
    [resolveAddressForCoords]
  );

  const handleUseCurrentLocation = () => {
    setGpsError('');
    setGpsNotice('');
    setFormError(null);

    const host = window.location.hostname;
    const isLocal = host === 'localhost' || host === '127.0.0.1' || host === '[::1]';
    if (!window.isSecureContext && !isLocal) {
      setGpsError('Current GPS location requires HTTPS or localhost. Please search or tap the map instead.');
      return;
    }

    if (!navigator?.geolocation) {
      setGpsError('Browser geolocation is not supported on this device. Please search or tap the map.');
      return;
    }

    setLocatingGps(true);
    setGpsNotice('Requesting device GPS permission and acquiring high-accuracy fix...');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lng = Number(pos.coords.longitude.toFixed(6));
        const acc = Number.isFinite(pos.coords.accuracy) ? Math.round(pos.coords.accuracy) : null;

        setLocatingGps(false);
        setLatitude(lat);
        setLongitude(lng);
        setLocationSource('GPS');
        setLocationAccuracy(acc);
        setRecenterSeq((n) => n + 1);
        setGpsError('');
        setGpsNotice(
          acc !== null
            ? `GPS location acquired (±${acc} m accuracy). Drag the pin to refine if needed.`
            : 'GPS location acquired. Drag the pin to refine if needed.'
        );
        resolveAddressForCoords(lat, lng);
      },
      (err) => {
        setLocatingGps(false);
        setGpsNotice('');
        if (err?.code === 1) {
          setGpsError(
            'Location permission was denied. Please allow location access in your browser, or search / tap the map.'
          );
        } else if (err?.code === 2) {
          setGpsError(
            'GPS position is currently unavailable on this device. Please search for your location or tap the map.'
          );
        } else if (err?.code === 3) {
          setGpsError(
            'GPS request timed out before a fix was acquired. Try again or select your location on the map.'
          );
        } else {
          setGpsError(
            `Unable to retrieve current GPS location (${err?.message || 'unknown error'}). Please search or tap the map.`
          );
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handlePhotoSelect = async (e) => {
    const files = Array.from(e.target.files || []).slice(0, Math.max(0, 4 - photos.length));
    if (files.length === 0) return;
    try {
      const converted = await Promise.all(files.map(fileToBase64Item));
      setPhotos((prev) => [...prev, ...converted].slice(0, 4));
    } catch (err) {
      setFormError(err.message);
    }
    e.target.value = '';
  };

  const handleSubmitReport = async (e) => {
    e.preventDefault();
    setFormError(null);

    if (
      latitude === null ||
      longitude === null ||
      !Number.isFinite(Number(latitude)) ||
      !Number.isFinite(Number(longitude))
    ) {
      setFormError('Please select the emergency location by searching, using My Current Location, or tapping the map.');
      return;
    }

    const effectiveLabel =
      locationLabel.trim() || placeName.trim() || formattedAddress.trim();
    if (!effectiveLabel) {
      setFormError('Please provide building/landmark details or select an address for the emergency.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.submitComplaint({
        disaster_category: category,
        description: description.trim(),
        urgency,
        location_label: effectiveLabel,
        formatted_address: formattedAddress.trim() || null,
        place_name: placeName.trim() || null,
        latitude: Number(latitude),
        longitude: Number(longitude),
        location_source: locationSource || 'MAP_PIN',
        location_accuracy_m: locationAccuracy,
        reporter_name: reporterName.trim() || null,
        reporter_contact: reporterContact.trim() || null,
        reporter_role: 'CITIZEN',
        photos,
      });
      setConfirmation(res);
      setTrackRefInput(res.complaint_ref);
      setTrackCodeInput(res.tracking_code || '');
      setPage('confirm');
      setDescription('');
      setLocationLabel('');
      setPlaceName('');
      setFormattedAddress('');
      setSearchQuery('');
      setSearchResults([]);
      setLatitude(null);
      setLongitude(null);
      setLocationSource(null);
      setLocationAccuracy(null);
      setGpsError('');
      setGpsNotice('');
      setPhotos([]);
    } catch (err) {
      setFormError(err?.message || 'Could not submit report. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleTrackSearch = async (e) => {
    e.preventDefault();
    setDemoTrackMode(false);
    await refreshTracked(trackRefInput, trackCodeInput);
  };

  const activeStepIndex = trackedData
    ? STATUS_STEPS.findIndex((s) => s.id === trackedData.status)
    : -1;
  const resp = trackedData?.response || null;
  const trackingDisplay = deriveTrackingDisplay(resp, nowMs);
  const photoUrls = trackedData?.photo_urls || [];

  const formatLocationSource = (src) => {
    const map = {
      SEARCH: 'Search',
      GPS: 'GPS',
      MAP_PIN: 'Map Pin',
      BROWSER_GPS: 'GPS',
      MANUAL_MAP_PIN: 'Map Pin',
    };
    return map[src] || src || '—';
  };

  const formatResponseStatus = (st) => {
    const map = {
      ASSIGNED: 'OFFICER ASSIGNED',
      DISPATCHED: 'OFFICER DISPATCHED',
      EN_ROUTE: 'OFFICER EN ROUTE',
      APPROACHING: 'OFFICER APPROACHING',
      ARRIVED: 'OFFICER ARRIVED',
      RESOLVED: 'INCIDENT RESOLVED',
      CANCELLED: 'DISPATCH CANCELLED',
    };
    return map[st] || st || 'PENDING';
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#1E293B] flex flex-col">
      {/* Clean Unified Light Header */}
      <header className="bg-[#FFFFFF] border-b border-[#E2E8F0] sticky top-0 z-30">
        <div className="max-w-3xl mx-auto px-4 py-3.5 flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setPage('landing')}
            className="flex items-center gap-2.5 text-left cursor-pointer"
          >
            <div className="p-2 rounded-xl bg-[#0F766E] text-white">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="text-base font-bold text-[#1E293B] leading-tight">Chennai Disaster Command Centre</div>
              <div className="text-xs text-[#64748B]">Campus Safety Reporting & Live Response</div>
            </div>
          </button>

          <button
            type="button"
            onClick={onSwitchToOfficer}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#F8FAFC] hover:bg-[#E2E8F0]/50 border border-[#E2E8F0] text-xs font-semibold text-[#1E293B] cursor-pointer"
          >
            <Shield className="w-3.5 h-3.5 text-[#0F766E]" />
            <span>Officer Portal</span>
          </button>
        </div>
      </header>

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-6">
        {/* PAGE 1: LANDING */}
        {page === 'landing' && (
          <div className="space-y-6">
            <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 sm:p-8 space-y-5">
              <div className="space-y-2">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#0F766E]/10 text-[#0F766E] text-xs font-semibold border border-[#0F766E]/20">
                  Student, Teacher & Staff Safety Portal
                </span>
                <h1 className="text-2xl sm:text-3xl font-bold text-[#1E293B] tracking-tight">
                  Report a campus emergency or track help in real time.
                </h1>
                <p className="text-sm sm:text-base text-[#64748B] leading-relaxed">
                  Send an immediate alert to the school safety team and follow live responder arrival updates.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <button
                  type="button"
                  onClick={() => setPage('report')}
                  className="flex items-center justify-center gap-3 px-6 py-5 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white font-bold text-lg cursor-pointer transition-colors"
                >
                  <AlertTriangle className="w-6 h-6 shrink-0" />
                  <span>Report an Emergency</span>
                </button>

                <button
                  type="button"
                  onClick={() => setPage('track')}
                  className="flex items-center justify-center gap-3 px-6 py-5 rounded-xl bg-[#FFFFFF] hover:bg-[#F8FAFC] text-[#1E293B] border-2 border-[#E2E8F0] font-bold text-lg cursor-pointer transition-colors"
                >
                  <Search className="w-6 h-6 text-[#0F766E] shrink-0" />
                  <span>Track Existing Complaint</span>
                </button>
              </div>
            </div>

            <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 space-y-4">
              <h2 className="text-base font-bold text-[#1E293B] flex items-center gap-2">
                <Phone className="w-5 h-5 text-[#0F766E]" />
                Emergency Contact Information
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
                <div className="p-4 rounded-xl bg-[#DC2626]/5 border border-[#DC2626]/20">
                  <div className="text-xs font-semibold text-[#DC2626] uppercase">National Emergency</div>
                  <div className="text-2xl font-bold text-[#1E293B] mt-1">112</div>
                  <div className="text-xs text-[#64748B] mt-0.5">Police • Fire • Medical</div>
                </div>
                <div className="p-4 rounded-xl bg-[#D97706]/5 border border-[#D97706]/25">
                  <div className="text-xs font-semibold text-[#D97706] uppercase">Fire & Ambulance</div>
                  <div className="text-2xl font-bold text-[#1E293B] mt-1">101 / 108</div>
                  <div className="text-xs text-[#64748B] mt-0.5">24x7 Dispatch Helplines</div>
                </div>
                <div className="p-4 rounded-xl bg-[#0F766E]/5 border border-[#0F766E]/20">
                  <div className="text-xs font-semibold text-[#0F766E] uppercase">Command Emergency Desk</div>
                  <div className="text-base font-bold text-[#1E293B] mt-1 break-all">
                    {emergencyContact}
                  </div>
                  <div className="text-xs text-[#64748B] mt-0.5 truncate">
                    Chennai Emergency Desk
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* PAGE 2: EMERGENCY REPORTING */}
        {page === 'report' && (
          <div className="space-y-5">
            <button
              type="button"
              onClick={() => setPage('landing')}
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#64748B] hover:text-[#1E293B] cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              Back to Home
            </button>

            <form
              onSubmit={handleSubmitReport}
              className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-5 sm:p-7 space-y-6"
            >
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-[#1E293B]">Report a Campus Emergency</h1>
                <p className="text-sm text-[#64748B] mt-1">
                  Tell us what is happening and mark where help is needed.
                </p>
              </div>

              {formError && (
                <div className="p-4 rounded-xl bg-[#DC2626]/10 border border-[#DC2626]/30 text-[#DC2626] text-sm font-medium">
                  {formError}
                </div>
              )}

              <div className="space-y-2.5">
                <label className="block text-sm font-bold text-[#1E293B]">
                  1. What type of emergency is it? *
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {CATEGORIES.map((cat) => {
                    const active = category === cat.id;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setCategory(cat.id)}
                        className={`p-3.5 rounded-xl border-2 text-left transition-colors cursor-pointer ${
                          active
                            ? 'border-[#0F766E] bg-[#0F766E]/5'
                            : 'border-[#E2E8F0] bg-[#FFFFFF] hover:border-[#CBD5E1]'
                        }`}
                      >
                        <div className="font-bold text-sm text-[#1E293B]">{cat.label}</div>
                        <div className="text-xs text-[#64748B] mt-0.5">{cat.desc}</div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2.5">
                <label className="block text-sm font-bold text-[#1E293B]">
                  2. How urgent is the situation? *
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  {URGENCY_LEVELS.map((u) => (
                    <button
                      key={u.id}
                      type="button"
                      onClick={() => setUrgency(u.id)}
                      className={`py-3 px-3 rounded-xl border-2 text-xs sm:text-sm font-bold cursor-pointer ${
                        urgency === u.id
                          ? `${u.style} ring-2 ring-[#0F766E] ring-offset-1`
                          : 'border-[#E2E8F0] bg-[#FFFFFF] text-[#1E293B]'
                      }`}
                    >
                      {u.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-sm font-bold text-[#1E293B]">
                    3. Where is the emergency? *
                  </label>
                  <button
                    type="button"
                    onClick={handleUseCurrentLocation}
                    disabled={locatingGps}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#0F766E] hover:bg-[#0D655E] disabled:opacity-60 text-white text-xs sm:text-sm font-semibold cursor-pointer"
                  >
                    {locatingGps ? <Loader2 className="w-4 h-4 animate-spin" /> : <Crosshair className="w-4 h-4" />}
                    <span>{locatingGps ? 'Locating GPS...' : 'Use My Current Location'}</span>
                  </button>
                </div>

                {/* Real-World Location Search Autocomplete */}
                <div ref={searchBoxRef} className="relative">
                  <div className="relative flex items-center">
                    <Search className="w-4 h-4 text-[#64748B] absolute left-3.5 pointer-events-none" />
                    <input
                      type="text"
                      aria-label="Search emergency location"
                      placeholder="Search school, college, building, street, landmark or locality..."
                      value={searchQuery}
                      onChange={(e) => {
                        setSearchQuery(e.target.value);
                        if (e.target.value.trim().length >= 2) {
                          setSearchOpen(true);
                        }
                      }}
                      onFocus={() => {
                        if (searchQuery.trim().length >= 2) setSearchOpen(true);
                      }}
                      className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl pl-10 pr-10 py-3 text-sm text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                    />
                    {searchLoading && (
                      <Loader2 className="w-4 h-4 text-[#0F766E] animate-spin absolute right-3.5" />
                    )}
                  </div>

                  {searchOpen && searchQuery.trim().length >= 2 && (
                    <div className="absolute left-0 right-0 mt-1.5 z-[500] bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl shadow-lg max-h-64 overflow-y-auto divide-y divide-[#F1F5F9]">
                      {searchLoading && searchResults.length === 0 ? (
                        <div className="px-4 py-3 text-xs text-[#64748B] flex items-center gap-2">
                          <Loader2 className="w-3.5 h-3.5 animate-spin text-[#0F766E]" />
                          <span>Searching Chennai locations...</span>
                        </div>
                      ) : searchError ? (
                        <div className="px-4 py-3 text-xs text-[#DC2626]">{searchError}</div>
                      ) : searchResults.length === 0 ? (
                        <div className="px-4 py-3 text-xs text-[#64748B]">
                          No matching locations found in Chennai. Try a nearby street or tap the map below.
                        </div>
                      ) : (
                        searchResults.map((item) => (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => handleSelectSearchResult(item)}
                            className="w-full text-left px-4 py-2.5 hover:bg-[#F8FAFC] cursor-pointer transition-colors"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-sm font-semibold text-[#1E293B] truncate">
                                {item.place_name}
                              </span>
                              <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded bg-[#0F766E]/10 text-[#0F766E] shrink-0">
                                {item.category || 'Location'}
                              </span>
                            </div>
                            <div className="text-xs text-[#64748B] mt-0.5 line-clamp-2">
                              {item.formatted_address}
                            </div>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>

                {gpsError && (
                  <div className="p-3 rounded-xl bg-[#DC2626]/10 border border-[#DC2626]/30 text-xs text-[#DC2626] font-medium">
                    {gpsError}
                  </div>
                )}

                {gpsNotice && !gpsError && (
                  <div className="p-3 rounded-xl bg-[#0F766E]/10 border border-[#0F766E]/25 text-xs text-[#0F766E] font-medium">
                    {gpsNotice}
                  </div>
                )}

                <CitizenLocationPickerMap
                  latitude={latitude}
                  longitude={longitude}
                  recenterSeq={recenterSeq}
                  onSelectLocation={handleMapPinSelect}
                />

                {/* Selected Location Summary Card */}
                <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5 text-xs">
                  {latitude !== null && longitude !== null ? (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 font-bold text-[#0F766E]">
                          <MapPin className="w-3.5 h-3.5 text-[#DC2626]" />
                          Selected Location
                        </span>
                        <span className="px-2 py-0.5 rounded-md bg-[#FFFFFF] border border-[#E2E8F0] text-[11px] font-semibold text-[#1E293B]">
                          Location Source: {formatLocationSource(locationSource)}
                          {locationSource === 'GPS' && locationAccuracy !== null ? ` (±${locationAccuracy} m)` : ''}
                        </span>
                      </div>
                      <div className="text-sm font-semibold text-[#1E293B]">
                        {resolvingAddress
                          ? 'Resolving address...'
                          : formattedAddress || placeName || 'Pinned coordinates (address unavailable)'}
                      </div>
                      <div className="text-[#64748B] tabular-nums">
                        Coordinates: {Number(latitude).toFixed(6)}, {Number(longitude).toFixed(6)}
                      </div>
                    </>
                  ) : (
                    <div className="text-[#64748B] flex items-center gap-2">
                      <MapPin className="w-3.5 h-3.5 text-[#94A3B8] shrink-0" />
                      <span>
                        No location selected yet. Search above, click <strong>Use My Current Location</strong>, or tap the map.
                      </span>
                    </div>
                  )}
                </div>

                <div>
                  <label className="block text-xs font-semibold text-[#64748B] mb-1">
                    Building, floor, block or landmark details {formattedAddress || placeName ? '(Optional)' : '*'}
                  </label>
                  <input
                    type="text"
                    required={!(formattedAddress || placeName)}
                    placeholder="Building, floor, block or landmark details (e.g. Science Block 2nd Floor)"
                    value={locationLabel}
                    onChange={(e) => setLocationLabel(e.target.value)}
                    className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-4 py-3 text-sm text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                  />
                </div>
              </div>

              <div className="space-y-2">
                <label className="block text-sm font-bold text-[#1E293B]">
                  4. Describe what happened *
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="Are people trapped, is a stairway blocked, or is anyone injured?"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-4 py-3 text-sm text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                />
              </div>

              <div className="space-y-2">
                <label className="block text-sm font-bold text-[#1E293B]">
                  5. Add photos (Optional, up to 4 images)
                </label>
                <label className="flex items-center justify-center gap-2 px-4 py-4 rounded-xl border-2 border-dashed border-[#CBD5E1] hover:border-[#0F766E] bg-[#F8FAFC] cursor-pointer text-sm font-semibold text-[#1E293B]">
                  <Camera className="w-5 h-5 text-[#0F766E]" />
                  <span>Tap to Upload Photos (JPG, PNG, WEBP)</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    multiple
                    onChange={handlePhotoSelect}
                    className="hidden"
                  />
                </label>

                {photos.length > 0 && (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2">
                    {photos.map((p, idx) => (
                      <div key={idx} className="relative rounded-xl overflow-hidden border border-[#E2E8F0]">
                        <img src={p.data_base64} alt={p.filename} className="w-full h-24 object-cover" />
                        <button
                          type="button"
                          onClick={() => setPhotos((prev) => prev.filter((_, i) => i !== idx))}
                          className="absolute top-1 right-1 p-1 rounded-full bg-black/70 text-white cursor-pointer"
                          aria-label="Remove photo"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2 p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-sm font-bold text-[#1E293B]">6. Your Contact Info (Optional)</div>
                <p className="text-xs text-[#64748B]">
                  Kept private for emergency responders only. Never shown on public tracking.
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <input
                    type="text"
                    placeholder="Your Name"
                    value={reporterName}
                    onChange={(e) => setReporterName(e.target.value)}
                    className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-3.5 py-2.5 text-sm text-[#1E293B]"
                  />
                  <input
                    type="text"
                    placeholder="Phone Number"
                    value={reporterContact}
                    onChange={(e) => setReporterContact(e.target.value)}
                    className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-3.5 py-2.5 text-sm text-[#1E293B]"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-4 px-6 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] disabled:opacity-60 text-white font-bold text-base sm:text-lg flex items-center justify-center gap-2.5 cursor-pointer"
              >
                {submitting ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
                <span>{submitting ? 'Sending Report...' : 'Submit Emergency Report'}</span>
              </button>
            </form>
          </div>
        )}

        {/* PAGE 3: SUBMISSION CONFIRMATION */}
        {page === 'confirm' && confirmation && (
          <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 sm:p-8 space-y-6">
            <div className="flex items-center gap-4">
              <div className="p-3 rounded-2xl bg-[#15803D]/10 text-[#15803D] shrink-0">
                <CheckCircle2 className="w-8 h-8" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-[#1E293B]">Report Received Safely</h1>
                <p className="text-sm text-[#64748B]">
                  Save your Reference ID below to track live responder arrival anytime.
                </p>
              </div>
            </div>

            <div className="p-5 rounded-xl bg-[#0F766E]/5 border border-[#0F766E]/25 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold text-[#0F766E] uppercase">Complaint Reference ID</div>
                  <div className="text-2xl font-extrabold text-[#1E293B] tracking-wide tabular-nums">
                    {confirmation.complaint_ref}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(confirmation.complaint_ref);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 2000);
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#FFFFFF] border border-[#E2E8F0] text-[#0F766E] text-xs font-bold cursor-pointer"
                >
                  <Copy className="w-4 h-4" />
                  {copied ? 'Copied!' : 'Copy ID'}
                </button>
              </div>
              {confirmation.tracking_code && (
                <div className="text-xs text-[#64748B]">
                  Verification PIN: <strong className="font-mono text-[#1E293B]">{confirmation.tracking_code}</strong>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
              <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-xs text-[#64748B] font-semibold uppercase">Submitted Time</div>
                <div className="font-bold text-[#1E293B] mt-1">
                  {new Date(confirmation.submitted_at).toLocaleString()}
                </div>
              </div>
              <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-xs text-[#64748B] font-semibold uppercase">Reported Location</div>
                <div className="font-bold text-[#1E293B] mt-1">{confirmation.location_label}</div>
                {confirmation.formatted_address && confirmation.formatted_address !== confirmation.location_label && (
                  <div className="text-xs text-[#64748B] mt-0.5">{confirmation.formatted_address}</div>
                )}
                <div className="text-[11px] text-[#64748B] mt-1 tabular-nums">
                  {Number(confirmation.latitude).toFixed(6)}, {Number(confirmation.longitude).toFixed(6)} • {formatLocationSource(confirmation.location_source)}
                </div>
              </div>
              <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-xs text-[#64748B] font-semibold uppercase">Current Status</div>
                <div className="font-bold text-[#0F766E] mt-1">{confirmation.status}</div>
              </div>
            </div>

            {confirmation.ai_severity && (
              <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-sm">
                <div className="text-xs text-[#64748B] font-semibold uppercase">Instant AI triage</div>
                <div className="mt-1 text-[#1E293B]">
                  Our risk agent rated this report <strong>{confirmation.ai_severity}</strong> priority
                  {confirmation.zone ? (
                    <>
                      {' '}
                      in <strong>{confirmation.zone}</strong>
                    </>
                  ) : null}
                  . An officer will verify it and the response units will be dispatched; you can follow them live.
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              <button
                type="button"
                onClick={() => {
                  setPage('track', confirmation.complaint_ref);
                  refreshTracked(confirmation.complaint_ref, confirmation.tracking_code || '');
                }}
                className="py-4 px-5 rounded-xl bg-[#0F766E] hover:bg-[#0D655E] text-white font-bold text-base cursor-pointer"
              >
                Track Live Response
              </button>
              <button
                type="button"
                onClick={() => setPage('landing')}
                className="py-4 px-5 rounded-xl bg-[#F8FAFC] hover:bg-[#E2E8F0]/60 border border-[#E2E8F0] text-[#1E293B] font-bold text-base cursor-pointer"
              >
                Return Home
              </button>
            </div>
          </div>
        )}

        {/* PAGE 4: SWIGGY/RAPIDO-STYLE LIVE RESPONSE & COMPLAINT TRACKING */}
        {page === 'track' && (
          <div className="space-y-5">
            <button
              type="button"
              onClick={() => setPage('landing')}
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#64748B] hover:text-[#1E293B] cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              Back to Home
            </button>

            <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 space-y-4">
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-[#1E293B]">Live Emergency Tracking</h1>
                <p className="text-sm text-[#64748B] mt-1">
                  Enter your Complaint Reference ID to follow response progress and responder arrival.
                </p>
              </div>

              <form onSubmit={handleTrackSearch} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <input
                  required
                  placeholder="Complaint ID (e.g. CMP-2026-...)"
                  value={trackRefInput}
                  onChange={(e) => setTrackRefInput(e.target.value)}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-4 py-3 text-sm text-[#1E293B] uppercase focus:outline-none focus:border-[#0F766E]"
                />
                <input
                  placeholder="Verification PIN (Optional)"
                  value={trackCodeInput}
                  onChange={(e) => setTrackCodeInput(e.target.value)}
                  className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl px-4 py-3 text-sm text-[#1E293B] uppercase focus:outline-none focus:border-[#0F766E]"
                />
                <button
                  type="submit"
                  disabled={trackLoading}
                  className="py-3 px-5 rounded-xl bg-[#0F766E] hover:bg-[#0D655E] text-white font-bold text-sm flex items-center justify-center gap-2 cursor-pointer"
                >
                  {trackLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
                  <span>Track Response</span>
                </button>
              </form>

              {trackError && (
                <div className="p-3.5 rounded-xl bg-[#DC2626]/10 border border-[#DC2626]/30 text-[#DC2626] text-sm">
                  {trackError}
                </div>
              )}

              <div className="pt-2 border-t border-[#E2E8F0] flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-[#64748B]">
                  Testing Officer Simulation Lab dispatch? View isolated simulated vehicle movement:
                </span>
                <button
                  type="button"
                  onClick={() => refreshDemoPreview()}
                  className="px-3 py-1.5 rounded-lg bg-[#FAF5FF] border border-[#D8B4FE] text-[#6D28D9] font-semibold cursor-pointer hover:bg-[#F3E8FF]"
                >
                  Preview Active Demo Tracking (SIMULATED)
                </button>
              </div>
            </div>

            {demoTrackMode && trackedData && (
              <div className="p-3.5 rounded-xl bg-[#FAF5FF] border-2 border-[#C084FC] text-xs font-bold text-[#5B21B6]">
                SIMULATED DEMO TRACKING — Synthetic Officer Vehicle Feed (NOT a genuine emergency dispatch)
              </div>
            )}

            {trackedData && (
              <>
                {/* DEDICATED SWIGGY/RAPIDO-STYLE LIVE RESPONSE CARD */}
                <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-4">
                    <div>
                      <div className="text-xs font-bold uppercase tracking-wider text-[#0F766E]">
                        EMERGENCY RESPONSE
                      </div>
                      <h2 className="text-lg sm:text-xl font-bold text-[#1E293B] mt-0.5">
                        {resp
                          ? resp.response_status === 'ARRIVED'
                            ? 'Responder has arrived on site.'
                            : resp.response_status === 'RESOLVED'
                              ? 'Emergency resolved.'
                              : 'Officer dispatched to your location.'
                          : trackedData.status === 'VERIFIED'
                            ? 'Verified — awaiting officer dispatch.'
                            : 'Report received — officer reviewing.'}
                      </h2>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {resp && (
                        <span
                          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${
                            !trackingDisplay.gpsAvailable
                              ? 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0]'
                              : trackingDisplay.isStale
                                ? 'bg-[#D97706]/10 text-[#B45309] border-[#D97706]/30'
                                : trackingDisplay.isSimulated
                                  ? 'bg-[#D97706]/10 text-[#B45309] border-[#D97706]/30'
                                  : 'bg-[#15803D]/10 text-[#15803D] border-[#15803D]/30'
                          }`}
                        >
                          <Radio className="w-3.5 h-3.5" />
                          {trackingDisplay.gpsBadgeLabel}
                        </span>
                      )}
                      <span className="px-3 py-1 rounded-full text-xs font-bold bg-[#0F766E]/10 text-[#0F766E] border border-[#0F766E]/25">
                        {resp ? formatResponseStatus(resp.response_status) : trackedData.status}
                      </span>
                    </div>
                  </div>

                  {/* Key Swiggy/Rapido ETA & Distance Strip */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                      <div className="text-xs font-semibold text-[#64748B] uppercase">Estimated Arrival</div>
                      <div className="text-2xl font-extrabold text-[#0F766E] mt-1 tabular-nums">
                        {resp?.response_status === 'ARRIVED'
                          ? 'Arrived'
                          : trackingDisplay.etaMinutes !== null
                            ? `${trackingDisplay.etaMinutes} min`
                            : 'Unavailable'}
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5">
                        {trackingDisplay.etaSubtitle}
                        {trackingDisplay.estimatedArrivalAt &&
                        trackingDisplay.etaMinutes !== null &&
                        resp?.response_status !== 'ARRIVED'
                          ? ` • ~${new Date(trackingDisplay.estimatedArrivalAt).toLocaleTimeString([], {
                              hour: '2-digit',
                              minute: '2-digit',
                            })}`
                          : ''}
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                      <div className="text-xs font-semibold text-[#64748B] uppercase">Distance Remaining</div>
                      <div className="text-2xl font-extrabold text-[#1E293B] mt-1 tabular-nums">
                        {trackingDisplay.distanceKm !== null
                          ? `${trackingDisplay.distanceKm} km`
                          : '—'}
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5 truncate">
                        {trackingDisplay.isOsrmUnavailable
                          ? 'Road route temporarily unavailable'
                          : resp?.route_road_name || trackedData.location_label}
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                      <div className="text-xs font-semibold text-[#64748B] uppercase">Last GPS Update</div>
                      <div className="text-base font-bold text-[#1E293B] mt-1.5 tabular-nums">
                        {trackingDisplay.lastLocationUpdate
                          ? new Date(trackingDisplay.lastLocationUpdate).toLocaleTimeString()
                          : 'Not yet received'}
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5 flex items-center gap-1">
                        <Navigation className="w-3 h-3 text-[#0F766E]" />
                        <span>
                          {resp?.assigned_unit_label || 'Campus Safety Team'} • {trackingDisplay.gpsSourceLabel}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
                    <span>
                      Live feed:{' '}
                      {terminalTracking
                        ? 'Completed (updates stopped)'
                        : wsStatus === 'connected'
                          ? 'Real-time WebSocket connected'
                          : 'Auto-polling active'}
                    </span>
                    {resp?.gps_source && (
                      <span>Source: {trackingDisplay.isSimulated ? 'SIMULATED_DEMO' : resp.gps_source}</span>
                    )}
                  </div>

                  {connectionNotice && (
                    <div className="p-3 rounded-xl bg-[#D97706]/10 border border-[#D97706]/25 text-xs text-[#B45309] font-medium">
                      {connectionNotice}
                    </div>
                  )}

                  {resp && !trackingDisplay.gpsAvailable && !terminalTracking && (
                    <div className="p-3.5 rounded-xl bg-[#D97706]/10 border border-[#D97706]/25 text-xs text-[#B45309] font-medium">
                      Live GPS location or road ETA is temporarily unavailable until the responding unit enables location sharing.
                    </div>
                  )}

                  {resp && trackingDisplay.gpsAvailable && trackingDisplay.isOsrmUnavailable && !terminalTracking && (
                    <div className="p-3.5 rounded-xl bg-[#D97706]/10 border border-[#D97706]/25 text-xs text-[#B45309] font-medium">
                      Live ETA temporarily unavailable. Responder GPS location is active on the map while road routing reconnects.
                    </div>
                  )}

                  {trackingDisplay.isStale && !terminalTracking && (
                    <div className="p-3.5 rounded-xl bg-[#D97706]/10 border border-[#D97706]/25 text-xs text-[#B45309] font-medium">
                      Responder GPS signal has not updated in over 45 seconds. Showing last known location.
                    </div>
                  )}

                  {/* Interactive Map showing Emergency + Moving Officer + Route */}
                  <CitizenLiveTrackingMap
                    destinationLat={trackedData.destination_latitude}
                    destinationLng={trackedData.destination_longitude}
                    locationLabel={trackedData.location_label}
                    response={resp}
                    isGpsStale={trackingDisplay.isStale}
                  />
                </div>

                {/* Complaint Progress & Timeline Card */}
                <div className="bg-[#FFFFFF] rounded-2xl border border-[#E2E8F0] p-6 space-y-6">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-4">
                    <div>
                      <div className="text-xs font-semibold text-[#64748B] uppercase">
                        {trackedData.disaster_category} • {trackedData.location_label}
                      </div>
                      <h3 className="text-lg font-bold text-[#1E293B] mt-0.5 tabular-nums">
                        {trackedData.complaint_ref}
                      </h3>
                      {(trackedData.formatted_address || trackedData.destination_latitude !== null) && (
                        <div className="text-xs text-[#64748B] mt-1 tabular-nums">
                          {trackedData.formatted_address ? `${trackedData.formatted_address} • ` : ''}
                          {Number(trackedData.destination_latitude).toFixed(6)}, {Number(trackedData.destination_longitude).toFixed(6)}
                          {trackedData.location_source ? ` (${formatLocationSource(trackedData.location_source)})` : ''}
                        </div>
                      )}
                    </div>
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-[#F8FAFC] text-[#1E293B] border border-[#E2E8F0]">
                      {trackedData.status.replace('_', ' ')}
                    </span>
                  </div>

                  {trackedData.status === 'REJECTED' ? (
                    <div className="p-4 rounded-xl bg-[#DC2626]/10 border border-[#DC2626]/30 flex items-start gap-3 text-sm text-[#DC2626]">
                      <XCircle className="w-5 h-5 shrink-0 mt-0.5" />
                      <div>
                        <div className="font-bold">Report Closed</div>
                        <div className="mt-0.5">{trackedData.public_note}</div>
                      </div>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
                      {STATUS_STEPS.map((st, idx) => {
                        const completed = activeStepIndex >= idx;
                        return (
                          <div
                            key={st.id}
                            className={`p-3 rounded-xl border text-xs font-semibold ${
                              completed
                                ? 'bg-[#15803D]/10 border-[#15803D]/30 text-[#15803D]'
                                : 'bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B]'
                            }`}
                          >
                            <div className="flex items-center gap-1.5">
                              <CheckCircle2
                                className={`w-4 h-4 shrink-0 ${
                                  completed ? 'text-[#15803D]' : 'text-[#CBD5E1]'
                                }`}
                              />
                              <span>{st.label}</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {trackedData.public_note && (
                    <div className="p-4 rounded-xl bg-[#0F766E]/5 border border-[#0F766E]/20 text-sm text-[#1E293B]">
                      <div className="text-xs font-bold text-[#0F766E] uppercase mb-1">Latest Update</div>
                      <p>{trackedData.public_note}</p>
                    </div>
                  )}

                  <CitizenResponseSummary summary={trackedData.response_summary} />

                  {photoUrls.length > 0 && (
                    <div className="space-y-2">
                      <div className="text-xs font-bold text-[#64748B] uppercase">Submitted Photos</div>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                        {photoUrls.map((url, idx) => (
                          <a
                            key={idx}
                            href={`${API_BASE}${url}`}
                            target="_blank"
                            rel="noreferrer"
                            className="block rounded-xl overflow-hidden border border-[#E2E8F0]"
                          >
                            <img
                              src={`${API_BASE}${url}`}
                              alt={`Submitted evidence ${idx + 1}`}
                              className="w-full h-24 object-cover"
                            />
                          </a>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="space-y-2.5">
                    <div className="text-xs font-bold text-[#64748B] uppercase flex items-center gap-1.5">
                      <Clock className="w-4 h-4 text-[#0F766E]" />
                      Status Timeline (Persisted & Auto-Updating)
                    </div>
                    <div className="space-y-2">
                      {[...(trackedData.status_history || [])].reverse().map((item, idx) => (
                        <div
                          key={idx}
                          className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] flex flex-wrap items-start justify-between gap-2 text-xs sm:text-sm"
                        >
                          <div>
                            <span className="font-bold text-[#1E293B] mr-2">{item.status}</span>
                            <span className="text-[#64748B]">{item.public_message}</span>
                          </div>
                          <span className="text-xs text-[#64748B] tabular-nums">
                            {new Date(item.changed_at).toLocaleString()}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
