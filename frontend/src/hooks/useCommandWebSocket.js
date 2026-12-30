import { useEffect, useRef, useState, useCallback } from 'react';
import { createTrackingSyncController } from '../utils/tracking';

function resolveWebSocketUrl() {
  if (import.meta.env.VITE_WS_URL) {
    return import.meta.env.VITE_WS_URL;
  }
  const apiBase = import.meta.env.VITE_API_BASE_URL;
  if (apiBase && /^https?:\/\//i.test(apiBase)) {
    const u = new URL(apiBase);
    const proto = u.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${u.host}/ws/command`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws/command`;
}

export function useCommandWebSocket(onMessage) {
  const [wsStatus, setWsStatus] = useState('connecting');
  const [lastMessageAt, setLastMessageAt] = useState(null);
  const wsRef = useRef(null);
  const onMessageRef = useRef(onMessage);
  const reconnectTimerRef = useRef(null);
  const attemptRef = useRef(0);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      if (wsRef.current && wsRef.current.readyState <= 1) {
        return;
      }

      setWsStatus('connecting');
      const wsUrl = resolveWebSocketUrl();
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        attemptRef.current = 0;
        setWsStatus('connected');
      };

      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const parsed = JSON.parse(event.data);
          setLastMessageAt(new Date().toISOString());
          if (onMessageRef.current) {
            onMessageRef.current(parsed);
          }
        } catch (err) {
          console.warn('Ignored malformed WebSocket frame:', err);
        }
      };

      ws.onerror = () => {
        if (!cancelled) {
          setWsStatus('error');
        }
      };

      ws.onclose = () => {
        if (wsRef.current === ws) {
          wsRef.current = null;
        }
        if (cancelled) return;
        setWsStatus('disconnected');
        const delayMs = Math.min(15000, 1000 * Math.pow(2, attemptRef.current));
        attemptRef.current += 1;
        reconnectTimerRef.current = setTimeout(connect, delayMs);
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, []);

  const sendCommand = useCallback((action, payload = {}) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action, ...payload }));
      return true;
    }
    return false;
  }, []);

  return { wsStatus, lastMessageAt, sendCommand };
}

export function useComplaintTrackingWebSocket({
  complaintRef,
  trackingCode = '',
  enabled = true,
  onMessage,
  fetchTracking,
  onPollData,
  onPollError,
}) {
  const [wsStatus, setWsStatus] = useState('idle');
  const [lastMessageAt, setLastMessageAt] = useState(null);
  const onMessageRef = useRef(onMessage);
  const fetchTrackingRef = useRef(fetchTracking);
  const onPollDataRef = useRef(onPollData);
  const onPollErrorRef = useRef(onPollError);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    fetchTrackingRef.current = fetchTracking;
  }, [fetchTracking]);

  useEffect(() => {
    onPollDataRef.current = onPollData;
  }, [onPollData]);

  useEffect(() => {
    onPollErrorRef.current = onPollError;
  }, [onPollError]);

  useEffect(() => {
    if (!enabled || !complaintRef) {
      setWsStatus('idle');
      return undefined;
    }

    const controller = createTrackingSyncController({
      complaintRef,
      trackingCode,
      env: import.meta.env,
      locationObj: window.location,
      fetchTracking: (...args) =>
        fetchTrackingRef.current ? fetchTrackingRef.current(...args) : Promise.resolve(null),
      onWsMessage: (parsed) => {
        setLastMessageAt(new Date().toISOString());
        if (onMessageRef.current) onMessageRef.current(parsed);
      },
      onPollData: (data) => {
        if (data && onPollDataRef.current) onPollDataRef.current(data);
      },
      onPollError: (err) => {
        if (onPollErrorRef.current) onPollErrorRef.current(err);
      },
      onStatusChange: (status) => setWsStatus(status),
    });

    controller.start();
    return () => {
      controller.stop();
    };
  }, [complaintRef, trackingCode, enabled]);

  return { wsStatus, lastMessageAt };
}
