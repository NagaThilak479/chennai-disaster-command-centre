import React, { memo, useEffect, useMemo, useRef, useState } from 'react';
import { TileLayer } from 'react-leaflet';

const PROVIDERS = {
  osm: {
    id: 'osm',
    label: 'OpenStreetMap',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    supportsDarkFilter: true,
    maxZoom: 19,
  },
  esri: {
    id: 'esri',
    label: 'Esri World Street',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, TomTom, Garmin, OSM',
    supportsDarkFilter: true,
    maxZoom: 19,
  },
  satellite: {
    id: 'satellite',
    label: 'Esri Imagery',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics',
    supportsDarkFilter: false,
    maxZoom: 19,
  },
};

function TileLayerWithFallback({
  mode = 'dark',
  onTileStatusChange,
}) {
  const [providerKey, setProviderKey] = useState(
    mode === 'satellite' ? 'satellite' : 'osm'
  );
  const errCountRef = useRef(0);
  const onStatusRef = useRef(onTileStatusChange);

  useEffect(() => {
    onStatusRef.current = onTileStatusChange;
  }, [onTileStatusChange]);

  const activeKey = mode === 'satellite' ? 'satellite' : providerKey;
  const cfg = PROVIDERS[activeKey] || PROVIDERS.osm;

  const eventHandlers = useMemo(
    () => ({
      tileerror: () => {
        errCountRef.current += 1;
        if (errCountRef.current >= 3) {
          if (activeKey === 'osm') {
            errCountRef.current = 0;
            setProviderKey('esri');
            onStatusRef.current?.('fallback_esri');
          } else {
            onStatusRef.current?.('offline');
          }
        }
      },
      tileload: () => {
        errCountRef.current = 0;
        onStatusRef.current?.(activeKey === 'esri' ? 'fallback_esri' : 'ok');
      },
    }),
    [activeKey]
  );

  return (
    <TileLayer
      key={cfg.id}
      url={cfg.url}
      attribution={cfg.attribution}
      maxZoom={cfg.maxZoom}
      keepBuffer={6}
      updateWhenZooming={false}
      updateWhenIdle={true}
      eventHandlers={eventHandlers}
    />
  );
}

export default memo(TileLayerWithFallback);
