const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';
const DEFAULT_TIMEOUT_MS = 5000;

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, '');

export const BASIC_HEALTH_ENDPOINT = `${API_BASE_URL}/api/health`;
export const HEALTH_ENDPOINT = `${API_BASE_URL}/api/v1/health`;

/**
 * Reusable GET helper with timeout, external AbortSignal support,
 * latency measurement, and graceful network error messages.
 */
export async function apiGet(path, { signal, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const url = path.startsWith('http') ? path : `${API_BASE_URL}${path}`;
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  const timeoutId = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const startedAt = performance.now();

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
      signal: controller.signal,
    });

    const latencyMs = Math.max(1, Math.round(performance.now() - startedAt));

    if (!response.ok) {
      throw new Error(`Backend responded with HTTP ${response.status}`);
    }

    const payload = await response.json();
    return { payload, latencyMs };
  } catch (err) {
    if (timedOut) {
      throw new Error(`Request timed out after ${timeoutMs}ms (${API_BASE_URL}).`);
    }
    if (err?.name === 'AbortError') {
      throw err;
    }
    if (err instanceof TypeError) {
      throw new Error(`Unable to connect to FastAPI backend at ${API_BASE_URL}.`);
    }
    throw err;
  } finally {
    window.clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

/**
 * Fetch detailed health telemetry from FastAPI (/api/v1/health).
 */
export async function fetchBackendHealth({ signal } = {}) {
  const { payload, latencyMs } = await apiGet('/api/v1/health', { signal });

  if (!payload || (payload.status !== 'ok' && payload.status !== 'healthy')) {
    throw new Error('Unexpected health payload received from backend API.');
  }

  return { payload, latencyMs };
}

/**
 * Fetch basic health status from FastAPI (/api/health).
 */
export async function fetchBasicHealth({ signal } = {}) {
  return apiGet('/api/health', { signal });
}
