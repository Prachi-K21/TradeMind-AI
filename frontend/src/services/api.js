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
      let detailMsg = `Backend responded with HTTP ${response.status}`;
      try {
        const errBody = await response.json();
        if (typeof errBody?.detail === 'string' && errBody.detail.trim()) {
          detailMsg = errBody.detail;
        } else if (Array.isArray(errBody?.detail) && errBody.detail[0]?.msg) {
          detailMsg = errBody.detail[0].msg;
        }
      } catch {
        // Keep generic HTTP status error if body is non-JSON
      }
      const err = new Error(detailMsg);
      err.status = response.status;
      const retryAfterRaw = response.headers.get('Retry-After');
      if (retryAfterRaw !== null) {
        const parsedSeconds = Number.parseInt(retryAfterRaw.trim(), 10);
        if (Number.isFinite(parsedSeconds) && parsedSeconds > 0) {
          err.retryAfterSeconds = parsedSeconds;
        }
      }
      throw err;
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

/**
 * Lookup an exact historical SmartTrend signal by UTC ISO 8601 timestamp
 * (GET /api/signals/historical). Never returns nearest signal.
 */
export async function fetchHistoricalSignal({
  symbol = 'COINBASE:BTCUSD',
  timeframe = '15m',
  timestamp,
  signal,
} = {}) {
  const params = new URLSearchParams({
    symbol,
    timeframe,
    timestamp,
  });
  return apiGet(`/api/signals/historical?${params.toString()}`, {
    signal,
    timeoutMs: 15000,
  });
}

/**
 * Fetch dataset coverage bounds and the 20 stratified unverified parity sample timestamps.
 */
export async function fetchParitySamples({ signal } = {}) {
  return apiGet('/api/signals/parity-samples', {
    signal,
    timeoutMs: 15000,
  });
}

/**
 * Fetch all 6 Module B7 Strategy Robustness & Diagnostics Lab endpoints in parallel.
 */
export async function fetchAllStrategyDiagnostics({
  exitProfile = 'scaled_33_33_34',
  signal,
} = {}) {
  const qs = `?exit_profile=${encodeURIComponent(exitProfile)}`;
  const opts = { signal, timeoutMs: 30000 };
  const [
    overviewRes,
    monthlyRes,
    costRes,
    regimesRes,
    concentrationRes,
    stabilityRes,
  ] = await Promise.all([
    apiGet(`/api/diagnostics/overview${qs}`, opts),
    apiGet(`/api/diagnostics/monthly${qs}`, opts),
    apiGet(`/api/diagnostics/cost-sensitivity${qs}`, opts),
    apiGet(`/api/diagnostics/market-regimes${qs}`, opts),
    apiGet(`/api/diagnostics/trade-concentration${qs}`, opts),
    apiGet(`/api/diagnostics/stability${qs}`, opts),
  ]);

  return {
    overview: overviewRes.payload,
    monthly: monthlyRes.payload,
    costSensitivity: costRes.payload,
    marketRegimes: regimesRes.payload,
    tradeConcentration: concentrationRes.payload,
    stability: stabilityRes.payload,
  };
}

/**
 * Fetch all 5 read-only Module B8 ML Market Regime endpoints in parallel
 * (never triggers model training on GET).
 */
export async function fetchAllMarketRegimes({
  exitProfile = 'scaled_33_33_34',
  split = 'all',
  maxPoints = 500,
  signal,
} = {}) {
  const opts = { signal, timeoutMs: 30000 };
  const [overviewRes, historyRes, clusterRes, perfRes, metricsRes] = await Promise.all([
    apiGet('/api/regimes/overview', opts),
    apiGet(`/api/regimes/history?max_points=${maxPoints}&split=${encodeURIComponent(split)}`, opts),
    apiGet('/api/regimes/cluster-analysis', opts),
    apiGet(`/api/regimes/strategy-performance?exit_profile=${encodeURIComponent(exitProfile)}`, opts),
    apiGet('/api/regimes/model-metrics', opts),
  ]);

  return {
    overview: overviewRes.payload,
    history: historyRes.payload,
    clusterAnalysis: clusterRes.payload,
    strategyPerformance: perfRes.payload,
    modelMetrics: metricsRes.payload,
  };
}

/**
 * Explicitly train and persist the Module B8 ML Market Regime model (POST /api/regimes/train).
 */
export async function trainMarketRegimeModel({
  nClusters = null,
  compareK = [3, 4, 5],
  trainRatio = 0.7,
  randomState = 42,
} = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/regimes/train`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        n_clusters: nClusters,
        compare_k: compareK,
        train_ratio: trainRatio,
        random_state: randomState,
      }),
    });
  } catch (err) {
    if (err instanceof TypeError) {
      const offlineErr = new Error(`Unable to connect to FastAPI backend at ${API_BASE_URL}.`);
      offlineErr.code = 'OFFLINE';
      throw offlineErr;
    }
    throw err;
  }

  if (!response.ok) {
    let detailMsg = `Training failed with HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === 'string' && body.detail.trim()) {
        detailMsg = body.detail;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        detailMsg = body.detail[0].msg;
      }
    } catch {
      // Keep default status error
    }
    const err = new Error(detailMsg);
    err.status = response.status;
    throw err;
  }
  return response.json();
}

/**
 * Reusable JSON mutation helper (POST/PUT/DELETE) for Module B9.1 & B9.2 APIs.
 * Supports timeouts, external AbortSignal, and structured offline/timeout errors.
 */
async function apiMutate(path, { method = 'POST', body, signal, timeoutMs = 15000 } = {}) {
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

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (!response.ok) {
      let detailMsg = `Request failed with HTTP ${response.status}`;
      try {
        const errBody = await response.json();
        if (typeof errBody?.detail === 'string' && errBody.detail.trim()) {
          detailMsg = errBody.detail;
        } else if (Array.isArray(errBody?.detail) && errBody.detail[0]?.msg) {
          detailMsg = errBody.detail[0].msg;
        }
      } catch {
        // Keep generic error
      }
      const err = new Error(detailMsg);
      err.status = response.status;
      const retryAfterRaw = response.headers.get('Retry-After');
      if (retryAfterRaw !== null) {
        const parsedSeconds = Number.parseInt(retryAfterRaw.trim(), 10);
        if (Number.isFinite(parsedSeconds) && parsedSeconds > 0) {
          err.retryAfterSeconds = parsedSeconds;
        }
      }
      throw err;
    }
    return response.json();
  } catch (err) {
    if (timedOut) {
      const timeoutErr = new Error(
        `Request timed out after ${Math.round(timeoutMs / 1000)}s (${API_BASE_URL}).`,
      );
      timeoutErr.code = 'TIMEOUT';
      throw timeoutErr;
    }
    if (err?.name === 'AbortError') {
      throw err;
    }
    if (err instanceof TypeError) {
      const offlineErr = new Error(`Unable to connect to FastAPI backend at ${API_BASE_URL}.`);
      offlineErr.code = 'OFFLINE';
      throw offlineErr;
    }
    throw err;
  } finally {
    window.clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export async function fetchResearchOverview({ signal } = {}) {
  const { payload } = await apiGet('/api/research/overview', { signal, timeoutMs: 30000 });
  return payload;
}

export async function fetchResearchSignals({
  symbol = 'COINBASE:BTCUSD',
  timeframe = '15m',
  direction = '',
  search = '',
  order = 'desc',
  limit = 15,
  offset = 0,
  signal,
} = {}) {
  const params = new URLSearchParams({
    symbol,
    timeframe,
    order,
    limit: String(limit),
    offset: String(offset),
  });
  if (direction) params.set('direction', direction);
  if (search) params.set('search', search);
  const { payload } = await apiGet(`/api/research/signals?${params.toString()}`, {
    signal,
    timeoutMs: 25000,
  });
  return payload;
}

export async function fetchResearchPerformance({
  exitProfile = 'scaled_33_33_34',
  includeDiagnostics = false,
  includeRegimeAttribution = true,
  signal,
} = {}) {
  const params = new URLSearchParams({
    exit_profile: exitProfile,
    include_diagnostics: String(includeDiagnostics),
    include_regime_attribution: String(includeRegimeAttribution),
  });
  const { payload } = await apiGet(`/api/research/performance?${params.toString()}`, {
    signal,
    timeoutMs: 30000,
  });
  return payload;
}

export async function fetchResearchCurrentRegime({
  symbol = 'COINBASE:BTCUSD',
  timeframe = '15m',
  signal,
} = {}) {
  const params = new URLSearchParams({ symbol, timeframe });
  const { payload } = await apiGet(`/api/research/regimes/current?${params.toString()}`, {
    signal,
    timeoutMs: 25000,
  });
  return payload;
}

export async function fetchResearchSignalContext({
  signalId,
  symbol = 'COINBASE:BTCUSD',
  timeframe = '15m',
  exitProfile = 'scaled_33_33_34',
  signal,
} = {}) {
  const params = new URLSearchParams({
    symbol,
    timeframe,
    exit_profile: exitProfile,
  });
  const { payload } = await apiGet(
    `/api/research/context/${encodeURIComponent(signalId)}?${params.toString()}`,
    { signal, timeoutMs: 25000 },
  );
  return payload;
}

export async function fetchResearchJournal({
  search = '',
  direction = '',
  signalId = '',
  limit = 20,
  offset = 0,
  signal,
} = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (search) params.set('search', search);
  if (direction) params.set('direction', direction);
  if (signalId) params.set('signal_id', signalId);
  const { payload } = await apiGet(`/api/research/journal?${params.toString()}`, {
    signal,
    timeoutMs: 15000,
  });
  return payload;
}

export async function createResearchJournalEntry(entry) {
  return apiMutate('/api/research/journal', { method: 'POST', body: entry });
}

export async function updateResearchJournalEntry(entryId, updates) {
  return apiMutate(`/api/research/journal/${entryId}`, { method: 'PUT', body: updates });
}

export async function deleteResearchJournalEntry(entryId) {
  return apiMutate(`/api/research/journal/${entryId}`, { method: 'DELETE' });
}

export async function fetchResearchConversations({ limit = 20, offset = 0, signal } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  const { payload } = await apiGet(`/api/research/conversations?${params.toString()}`, {
    signal,
    timeoutMs: 15000,
  });
  return payload;
}

export async function fetchResearchConversationDetail(conversationId, { signal } = {}) {
  const { payload } = await apiGet(`/api/research/conversations/${conversationId}`, {
    signal,
    timeoutMs: 15000,
  });
  return payload;
}

export async function createResearchConversation(payload) {
  return apiMutate('/api/research/conversations', { method: 'POST', body: payload });
}

/**
 * Fetch Module B9.2 Gemini Research Assistant readiness status (GET /api/assistant/health).
 */
export async function fetchAssistantHealth({ signal } = {}) {
  const { payload } = await apiGet('/api/assistant/health', {
    signal,
    timeoutMs: 10000,
  });
  return payload;
}

/**
 * Send a grounded research question through FastAPI to Gemini (POST /api/assistant/chat).
 * Uses a 45s client timeout so the backend's 30s Gemini timeout can return a clean 504 response.
 */
export async function sendAssistantChat({
  conversationId,
  message,
  signalId = null,
  exitProfile = 'scaled_33_33_34',
  signal,
} = {}) {
  const body = {
    conversation_id: conversationId,
    message,
    exit_profile: exitProfile,
  };
  if (signalId) {
    body.signal_id = signalId;
  }
  return apiMutate('/api/assistant/chat', {
    method: 'POST',
    body,
    signal,
    timeoutMs: 45000,
  });
}

export async function fetchMarketPriceHistory({
  split = 'oos_test',
  maxPoints = 220,
  signal,
} = {}) {
  const params = new URLSearchParams({
    split,
    max_points: String(maxPoints),
  });
  const { payload } = await apiGet(`/api/regimes/history?${params.toString()}`, {
    signal,
    timeoutMs: 25000,
  });
  return payload;
}
