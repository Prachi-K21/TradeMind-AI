import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchBackendHealth } from '../services/api';

const POLL_INTERVAL_MS = 30000;

/**
 * React hook that monitors the FastAPI backend health endpoint with
 * proper loading, online, and error states plus manual refresh support.
 */
export function useBackendHealth() {
  const [status, setStatus] = useState('loading'); // 'loading' | 'online' | 'offline'
  const [data, setData] = useState(null);
  const [latencyMs, setLatencyMs] = useState(null);
  const [error, setError] = useState(null);
  const [lastCheckedAt, setLastCheckedAt] = useState(null);
  const abortRef = useRef(null);

  const checkHealth = useCallback(async ({ silent = false } = {}) => {
    if (abortRef.current) {
      abortRef.current.abort();
    }

    const controller = new AbortController();
    abortRef.current = controller;

    if (!silent) {
      setStatus('loading');
    }

    try {
      const { payload, latencyMs: measuredLatency } = await fetchBackendHealth({
        signal: controller.signal,
      });

      setData(payload);
      setLatencyMs(measuredLatency);
      setError(null);
      setStatus('online');
      setLastCheckedAt(new Date());
    } catch (err) {
      if (err?.name === 'AbortError') {
        return;
      }

      setData(null);
      setLatencyMs(null);
      setError(err instanceof Error ? err.message : 'Unable to reach FastAPI backend.');
      setStatus('offline');
      setLastCheckedAt(new Date());
    }
  }, []);

  useEffect(() => {
    checkHealth();
    const timer = window.setInterval(() => {
      checkHealth({ silent: true });
    }, POLL_INTERVAL_MS);

    return () => {
      window.clearInterval(timer);
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, [checkHealth]);

  return {
    status,
    data,
    latencyMs,
    error,
    lastCheckedAt,
    refresh: () => checkHealth({ silent: false }),
  };
}
