import { api } from './api';

const DEFAULT_TTL_MS = 60_000;
const MAX_CACHE_ENTRIES = 64;

const responseCache = new Map();
const inFlightRequests = new Map();

function buildLayerCacheKey(slug, params = {}) {
  const entries = Object.entries(params || {})
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .sort(([a], [b]) => a.localeCompare(b));
  return `layer:${slug}:${JSON.stringify(entries)}`;
}

export function clearGisCache() {
  responseCache.clear();
  inFlightRequests.clear();
}

export async function fetchChennaiLayerCached(slug, params = {}, ttlMs = DEFAULT_TTL_MS) {
  const key = buildLayerCacheKey(slug, params);
  const now = Date.now();
  const cached = responseCache.get(key);
  if (cached && now - cached.ts <= ttlMs) {
    return cached.data;
  }

  if (inFlightRequests.has(key)) {
    return inFlightRequests.get(key);
  }

  const reqPromise = api
    .getGeographyLayer(slug, params)
    .then((data) => {
      if (responseCache.size >= MAX_CACHE_ENTRIES) {
        const oldestKey = responseCache.keys().next().value;
        if (oldestKey !== undefined) responseCache.delete(oldestKey);
      }
      responseCache.set(key, { ts: Date.now(), data });
      return data;
    })
    .finally(() => {
      inFlightRequests.delete(key);
    });

  inFlightRequests.set(key, reqPromise);
  return reqPromise;
}

export async function fetchCmaBoundaryCached(ttlMs = 300_000) {
  const key = 'cma-boundary';
  const now = Date.now();
  const cached = responseCache.get(key);
  if (cached && now - cached.ts <= ttlMs) {
    return cached.data;
  }

  if (inFlightRequests.has(key)) {
    return inFlightRequests.get(key);
  }

  const reqPromise = api
    .getChennaiCmaBoundary()
    .then((data) => {
      responseCache.set(key, { ts: Date.now(), data });
      return data;
    })
    .finally(() => {
      inFlightRequests.delete(key);
    });

  inFlightRequests.set(key, reqPromise);
  return reqPromise;
}
