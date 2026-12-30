import { useEffect } from 'react';
import { useMap } from 'react-leaflet';

/**
 * Watches the Leaflet container with ResizeObserver (e.g. when sidebars collapse/expand)
 * and calls map.invalidateSize({ pan: false }) on the next animation frame.
 */
export function MapResizeObserver() {
  const map = useMap();

  useEffect(() => {
    const container = map?.getContainer?.();
    if (!container || typeof ResizeObserver === 'undefined') return undefined;

    let rafId = null;
    const observer = new ResizeObserver(() => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        rafId = null;
        try {
          map.invalidateSize({ pan: false });
        } catch {
          // Map may already be disposed during unmount
        }
      });
    });

    observer.observe(container);
    return () => {
      observer.disconnect();
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, [map]);

  return null;
}
