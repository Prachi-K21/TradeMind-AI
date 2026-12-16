import { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Database,
  Download,
  Loader2,
  MinusCircle,
  Search,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { fetchHistoricalSignal, fetchParitySamples } from '../services/api';
import { fmtNum as formatNumber } from '../utils/formatters';

const DEFAULT_SYMBOL = 'COINBASE:BTCUSD';
const DEFAULT_TIMEFRAME = '15m';
const STORAGE_KEY = 'trademind_b6_tv_verification_records';

const LEVEL_FIELDS = [
  { key: 'entry', label: 'Entry (Ref Close)' },
  { key: 'stop_loss', label: 'Stop Loss (SL)' },
  { key: 't1', label: 'Target 1 (1R)' },
  { key: 't2', label: 'Target 2 (2R)' },
  { key: 't3', label: 'Target 3 (3R)' },
];

function formatPrice(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '—';
  }
  return Number(value).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function parseOptionalNumber(raw) {
  if (raw === null || raw === undefined) return null;
  const trimmed = String(raw).trim().replace(/,/g, '');
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

function computeDiff(tvRaw, pyVal) {
  const tvNum = parseOptionalNumber(tvRaw);
  if (tvNum === null || pyVal === null || pyVal === undefined) {
    return { abs: null, pct: null };
  }
  const abs = tvNum - Number(pyVal);
  const pct = Number(pyVal) !== 0 ? (abs / Number(pyVal)) * 100 : null;
  return { abs, pct };
}

function trendBadgeClasses(trend) {
  if (trend === 'Bullish') {
    return 'border-signal-positive/30 bg-signal-positive/10 text-signal-positive';
  }
  if (trend === 'Bearish') {
    return 'border-signal-negative/30 bg-signal-negative/10 text-signal-negative';
  }
  return 'border-border-subtle bg-obsidian-900 text-slate-400';
}

function verificationBadgeClasses(status) {
  if (status === 'MATCH') {
    return 'border-signal-positive/40 bg-signal-positive/15 text-signal-positive';
  }
  if (status === 'MISMATCH') {
    return 'border-signal-negative/40 bg-signal-negative/15 text-signal-negative';
  }
  return 'border-signal-warning/40 bg-signal-warning/15 text-signal-warning';
}

function loadSavedRecords() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function emptyTvDraft() {
  return {
    tv_direction: '',
    entry: '',
    stop_loss: '',
    t1: '',
    t2: '',
    t3: '',
    status: 'UNVERIFIED',
    notes: '',
  };
}

export default function HistoricalSignalInspectorPage() {
  const [dateInput, setDateInput] = useState('2025-01-18');
  const [timeInput, setTimeInput] = useState('11:45');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [result, setResult] = useState(null);
  const [latencyMs, setLatencyMs] = useState(null);

  const [samples, setSamples] = useState([]);
  const [datasetMeta, setDatasetMeta] = useState(null);
  const [samplesError, setSamplesError] = useState(null);

  // Manual TradingView Verification Mode state (never auto-marks verified)
  const [verificationOpen, setVerificationOpen] = useState(true);
  const [tvDraft, setTvDraft] = useState(emptyTvDraft);
  const [records, setRecords] = useState(loadSavedRecords);

  useEffect(() => {
    const controller = new AbortController();
    fetchParitySamples({ signal: controller.signal })
      .then(({ payload }) => {
        setSamples(payload.samples || []);
        setDatasetMeta(payload.source_dataset || null);
        setSamplesError(null);
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setSamplesError(err?.message || 'Could not load parity sample metadata.');
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(records));
    } catch {
      // Ignore storage quota issues in restricted browsers
    }
  }, [records]);

  const constructedIsoTimestamp = useMemo(() => {
    if (!dateInput || !timeInput) return '';
    const normalizedTime = timeInput.length === 5 ? `${timeInput}:00` : timeInput;
    return `${dateInput}T${normalizedTime}Z`;
  }, [dateInput, timeInput]);

  async function executeLookup(isoTimestamp) {
    if (!isoTimestamp) {
      setErrorMsg('Please select both a UTC date and time before searching.');
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const { payload, latencyMs: ms } = await fetchHistoricalSignal({
        symbol: DEFAULT_SYMBOL,
        timeframe: DEFAULT_TIMEFRAME,
        timestamp: isoTimestamp,
      });
      setResult(payload);
      setLatencyMs(ms);
      // Reset manual TV inputs to UNVERIFIED whenever a new timestamp is inspected
      setTvDraft(emptyTvDraft());
    } catch (err) {
      setResult(null);
      setLatencyMs(null);
      setErrorMsg(err?.message || 'Failed to inspect historical signal.');
    } finally {
      setLoading(false);
    }
  }

  function handleFormSubmit(event) {
    event.preventDefault();
    executeLookup(constructedIsoTimestamp);
  }

  function handleSelectSample(isoTime) {
    if (!isoTime || isoTime.length < 16) return;
    const d = isoTime.slice(0, 10);
    const t = isoTime.slice(11, 16);
    setDateInput(d);
    setTimeInput(t);
    executeLookup(isoTime);
  }

  function handleSaveVerificationRecord() {
    if (!result) return;
    const diffs = {};
    for (const field of LEVEL_FIELDS) {
      const pyVal = result[field.key];
      const { abs, pct } = computeDiff(tvDraft[field.key], pyVal);
      diffs[field.key] = {
        python: pyVal ?? null,
        tradingview: parseOptionalNumber(tvDraft[field.key]),
        diff: abs !== null ? Number(abs.toFixed(4)) : null,
        diff_pct: pct !== null ? Number(pct.toFixed(4)) : null,
      };
    }

    const newRecord = {
      id: `${result.requested_timestamp_utc}-${Date.now()}`,
      recorded_at_utc: new Date().toISOString(),
      symbol: result.symbol,
      timeframe: result.timeframe,
      requested_timestamp_utc: result.requested_timestamp_utc,
      python_status: result.status,
      python_direction: result.direction || 'NO_SIGNAL',
      tv_direction: tvDraft.tv_direction || 'UNENTERED',
      verification_status: tvDraft.status, // Always explicit user selection (default UNVERIFIED)
      levels: diffs,
      notes: tvDraft.notes.trim(),
    };

    setRecords((prev) => [newRecord, ...prev]);
  }

  function handleDeleteRecord(id) {
    setRecords((prev) => prev.filter((item) => item.id !== id));
  }

  function handleExportCsv() {
    if (records.length === 0) return;
    const headers = [
      'recorded_at_utc',
      'symbol',
      'timeframe',
      'timestamp_utc',
      'python_direction',
      'tv_direction',
      'verification_status',
      'py_entry',
      'tv_entry',
      'diff_entry',
      'py_sl',
      'tv_sl',
      'diff_sl',
      'py_t1',
      'tv_t1',
      'diff_t1',
      'py_t2',
      'tv_t2',
      'diff_t2',
      'py_t3',
      'tv_t3',
      'diff_t3',
      'notes',
    ];
    const escapeCsv = (v) => {
      if (v === null || v === undefined) return '';
      const s = String(v);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const rows = records.map((r) =>
      [
        r.recorded_at_utc,
        r.symbol,
        r.timeframe,
        r.requested_timestamp_utc,
        r.python_direction,
        r.tv_direction,
        r.verification_status,
        r.levels.entry?.python,
        r.levels.entry?.tradingview,
        r.levels.entry?.diff,
        r.levels.stop_loss?.python,
        r.levels.stop_loss?.tradingview,
        r.levels.stop_loss?.diff,
        r.levels.t1?.python,
        r.levels.t1?.tradingview,
        r.levels.t1?.diff,
        r.levels.t2?.python,
        r.levels.t2?.tradingview,
        r.levels.t2?.diff,
        r.levels.t3?.python,
        r.levels.t3?.tradingview,
        r.levels.t3?.diff,
        r.notes,
      ]
        .map(escapeCsv)
        .join(',')
    );
    const csvContent = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'smarttrend_manual_verification_log.csv';
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accent-purple">
              Module B6
            </span>
            <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-signal-warning">
              Historical Replay · Not Live
            </span>
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
            Historical Signal Inspector
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">
            Look up exact UTC-timestamp Python-generated TradeMind SmartTrend v1.2 signals on
            Coinbase 15-minute spot BTC-USD history and compare them manually against TradingView
            chart values without relying on TradingView&apos;s live dashboard cursor behavior.
          </p>
        </div>

        <div className="quant-panel flex items-center gap-3 px-3.5 py-2.5 text-xs">
          <Database className="h-4 w-4 shrink-0 text-accent-cyan-bright" />
          <div>
            <div className="font-semibold text-slate-200">
              {DEFAULT_SYMBOL} · {DEFAULT_TIMEFRAME}
            </div>
            <div className="quant-mono text-[11px] text-slate-400">
              {datasetMeta
                ? `${datasetMeta.first_bar_utc?.slice(0, 10)} → ${datasetMeta.last_bar_utc?.slice(0, 10)} (${datasetMeta.total_bars.toLocaleString()} bars)`
                : 'Coinbase Spot 15m Dataset'}
            </div>
          </div>
        </div>
      </div>

      {/* Lookup Form */}
      <section className="quant-panel p-5">
        <form onSubmit={handleFormSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
            {/* Symbol Display (Read-only provenance) */}
            <div className="md:col-span-3">
              <label className="quant-label mb-1.5 block">Market Feed &amp; TF</label>
              <div className="quant-mono flex h-10 items-center justify-between rounded-md border border-border-subtle bg-obsidian-900 px-3 text-sm text-slate-200">
                <span>{DEFAULT_SYMBOL}</span>
                <span className="rounded bg-obsidian-800 px-1.5 py-0.5 text-[11px] text-accent-cyan-bright">
                  {DEFAULT_TIMEFRAME}
                </span>
              </div>
            </div>

            {/* UTC Date Picker */}
            <div className="md:col-span-3">
              <label htmlFor="hist-date-utc" className="quant-label mb-1.5 flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5 text-slate-400" />
                Date (UTC)
              </label>
              <input
                id="hist-date-utc"
                type="date"
                value={dateInput}
                onChange={(e) => setDateInput(e.target.value)}
                required
                className="quant-mono h-10 w-full rounded-md border border-border-subtle bg-obsidian-950 px-3 text-sm text-slate-100 focus:border-accent-purple focus:outline-none"
              />
            </div>

            {/* UTC Time Input */}
            <div className="md:col-span-3">
              <label htmlFor="hist-time-utc" className="quant-label mb-1.5 flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-slate-400" />
                Candle Open Time (UTC)
              </label>
              <input
                id="hist-time-utc"
                type="time"
                step="60"
                value={timeInput}
                onChange={(e) => setTimeInput(e.target.value)}
                required
                className="quant-mono h-10 w-full rounded-md border border-border-subtle bg-obsidian-950 px-3 text-sm text-slate-100 focus:border-accent-purple focus:outline-none"
              />
            </div>

            {/* Search Button */}
            <div className="flex items-end md:col-span-3">
              <button
                type="submit"
                disabled={loading}
                className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-accent-purple px-4 text-sm font-medium text-white transition-colors hover:bg-accent-purple-hover disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Searching…
                  </>
                ) : (
                  <>
                    <Search className="h-4 w-4" />
                    Search Historical Bar
                  </>
                )}
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle/70 pt-3 text-xs text-slate-400">
            <div>
              Exact query:{' '}
              <span className="quant-mono text-slate-200">
                {constructedIsoTimestamp || '—'}
              </span>{' '}
              (15m candles open on <span className="quant-mono">:00, :15, :30, :45</span> UTC; nearest
              candle is never substituted)
            </div>
            {latencyMs !== null && (
              <span className="quant-mono text-[11px] text-slate-500">
                API latency: {latencyMs}ms
              </span>
            )}
          </div>
        </form>

        {/* Quick-load Parity Sample Timestamps */}
        {samples.length > 0 && (
          <div className="mt-4 border-t border-border-subtle/70 pt-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="quant-label">
                Quick-Load Stratified Sample Timestamps (20 Signals · All UNVERIFIED)
              </span>
              <span className="text-[11px] text-slate-500">
                Click any timestamp to inspect
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {samples.map((s) => (
                <button
                  key={s.setup_id}
                  type="button"
                  onClick={() => handleSelectSample(s.signal_time_utc)}
                  className={[
                    'quant-mono inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] transition-colors',
                    s.direction === 'BUY'
                      ? 'border-signal-positive/30 bg-signal-positive/10 text-signal-positive hover:bg-signal-positive/20'
                      : 'border-signal-negative/30 bg-signal-negative/10 text-signal-negative hover:bg-signal-negative/20',
                  ].join(' ')}
                  title={`Setup #${s.setup_id} (${s.direction}) · Entry ${s.entry_ref_close}${s.in_tv_free_52d_window ? ' · Within TV Free ~52d window' : ''}`}
                >
                  <span className="font-semibold">{s.direction}</span>
                  <span>{s.signal_time_utc.replace('T', ' ').replace(':00Z', 'Z')}</span>
                  {s.in_tv_free_52d_window && (
                    <span className="rounded bg-obsidian-950/70 px-1 text-[10px] text-accent-cyan-bright">
                      TV52d
                    </span>
                  )}
                </button>
              ))}
            </div>
          </div>
        )}

        {samplesError && (
          <p className="mt-3 text-xs text-slate-500">
            Sample list unavailable ({samplesError}) — manual UTC date/time search still works when
            the backend is online.
          </p>
        )}
      </section>

      {/* Error State */}
      {errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-sm text-red-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
          <div>
            <div className="font-semibold text-red-100">Historical Lookup Error</div>
            <p className="mt-0.5 text-xs text-red-200/90">{errorMsg}</p>
          </div>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading && (
        <div className="quant-panel flex items-center justify-center gap-3 py-12 text-sm text-slate-300">
          <Loader2 className="h-5 w-5 animate-spin text-accent-purple" />
          Querying Python SmartTrend historical index…
        </div>
      )}

      {/* Empty Initial Prompt */}
      {!loading && !errorMsg && !result && (
        <div className="quant-panel p-8 text-center">
          <Search className="mx-auto h-7 w-7 text-slate-500" />
          <h2 className="mt-3 text-sm font-semibold text-slate-200">
            Select a UTC Date &amp; Time to Inspect
          </h2>
          <p className="mx-auto mt-1 max-w-lg text-xs text-slate-400">
            Enter any exact 15-minute UTC candle timestamp (e.g.,{' '}
            <span className="quant-mono text-slate-300">2025-01-18 11:45 UTC</span>) or select one
            of the stratified sample timestamps above to inspect Python-generated signal geometry,
            multi-timeframe trends, RSI, and MACD.
          </p>
        </div>
      )}

      {/* Historical Inspection Result */}
      {!loading && result && (
        <div className="space-y-6">
          {/* Result Banner */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div className="flex items-start gap-3">
                {result.status === 'SIGNAL_FOUND' && result.direction === 'BUY' ? (
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-signal-positive/40 bg-signal-positive/15">
                    <ArrowUpRight className="h-6 w-6 text-signal-positive" />
                  </div>
                ) : result.status === 'SIGNAL_FOUND' && result.direction === 'SELL' ? (
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-signal-negative/40 bg-signal-negative/15">
                    <ArrowDownRight className="h-6 w-6 text-signal-negative" />
                  </div>
                ) : (
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-signal-warning/40 bg-signal-warning/15">
                    <MinusCircle className="h-6 w-6 text-signal-warning" />
                  </div>
                )}

                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={[
                        'rounded px-2.5 py-0.5 text-xs font-bold uppercase tracking-wider',
                        result.status === 'SIGNAL_FOUND' && result.direction === 'BUY'
                          ? 'bg-signal-positive/20 text-signal-positive'
                          : result.status === 'SIGNAL_FOUND' && result.direction === 'SELL'
                            ? 'bg-signal-negative/20 text-signal-negative'
                            : 'bg-signal-warning/20 text-signal-warning',
                      ].join(' ')}
                    >
                      {result.status === 'SIGNAL_FOUND' ? `${result.direction} SIGNAL` : 'NO SIGNAL'}
                    </span>

                    <span className="quant-mono text-xs text-slate-300">
                      {result.requested_timestamp_utc}
                    </span>

                    {result.setup_id !== null && result.setup_id !== undefined && (
                      <span className="quant-mono rounded border border-border-subtle bg-obsidian-900 px-2 py-0.5 text-[11px] text-slate-400">
                        Setup #{result.setup_id} · Bar #{result.bar_index}
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs text-slate-300">{result.reason}</p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-signal-warning">
                  TV Parity: {result.verification_status}
                </span>
                <button
                  type="button"
                  onClick={() => setVerificationOpen((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-accent-purple/50 hover:text-white"
                >
                  <ClipboardCheck className="h-3.5 w-3.5 text-accent-cyan-bright" />
                  {verificationOpen ? 'Hide Verification Mode' : 'Open Verification Mode'}
                </button>
              </div>
            </div>

            {/* Trade Price Levels Grid */}
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[
                { label: 'Entry (Ref Close)', val: result.entry, accent: 'text-accent-purple' },
                { label: 'Stop Loss (SL)', val: result.stop_loss, accent: 'text-signal-negative' },
                { label: 'T1 (1R)', val: result.t1, accent: 'text-accent-cyan-bright' },
                { label: 'T2 (2R)', val: result.t2, accent: 'text-signal-positive' },
                { label: 'T3 (3R)', val: result.t3, accent: 'text-emerald-300' },
              ].map((card) => (
                <div
                  key={card.label}
                  className="rounded-md border border-border-subtle bg-obsidian-900/90 p-3"
                >
                  <div className="quant-label">{card.label}</div>
                  <div className={`quant-mono mt-1.5 text-lg font-semibold ${card.accent}`}>
                    {formatPrice(card.val)}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Trends & Indicators Grid */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Multi-Timeframe Trends */}
            <section className="quant-panel p-5">
              <h2 className="text-sm font-semibold text-slate-100">
                Multi-Timeframe Trends at Selected Candle
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                1H and 4H trends use strictly closed [1] candles with zero future-data leakage.
              </p>

              <div className="mt-4 space-y-2.5">
                {[
                  { tf: '15M (Entry)', filter: 'EMA 9 / 21', trend: result.trends?.trend_15m },
                  { tf: '1H (Intermediate)', filter: 'Closed 1H EMA 21 / 50', trend: result.trends?.trend_1h },
                  { tf: '4H (Higher TF)', filter: 'Closed 4H EMA 50 / 200', trend: result.trends?.trend_4h },
                ].map((row) => (
                  <div
                    key={row.tf}
                    className="flex items-center justify-between rounded-md border border-border-subtle bg-obsidian-900/70 px-3.5 py-2.5"
                  >
                    <div>
                      <div className="text-xs font-semibold text-slate-200">{row.tf}</div>
                      <div className="text-[11px] text-slate-400">{row.filter}</div>
                    </div>
                    <span
                      className={`rounded border px-2.5 py-0.5 text-xs font-semibold ${trendBadgeClasses(
                        row.trend
                      )}`}
                    >
                      {row.trend || '—'}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            {/* Indicator Values */}
            <section className="quant-panel p-5">
              <h2 className="text-sm font-semibold text-slate-100">
                Momentum &amp; Volatility Indicators
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Exact Python-computed values at candle close ({result.candle_close_utc || 'N/A'}).
              </p>

              <div className="mt-4 grid grid-cols-2 gap-3">
                <div className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3">
                  <div className="quant-label">RSI (14)</div>
                  <div className="quant-mono mt-1 text-base font-semibold text-slate-100">
                    {formatNumber(result.indicators?.rsi_14, 2)}
                  </div>
                </div>
                <div className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3">
                  <div className="quant-label">ATR (14)</div>
                  <div className="quant-mono mt-1 text-base font-semibold text-slate-100">
                    {formatPrice(result.indicators?.atr_14)}
                  </div>
                </div>
                <div className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3">
                  <div className="quant-label">MACD Line / Signal</div>
                  <div className="quant-mono mt-1 text-sm font-semibold text-slate-100">
                    {formatNumber(result.indicators?.macd_line, 2)} /{' '}
                    {formatNumber(result.indicators?.macd_signal, 2)}
                  </div>
                </div>
                <div className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3">
                  <div className="quant-label">MACD Status</div>
                  <div className="mt-1 text-xs font-semibold text-slate-200">
                    {result.indicators?.macd_status || '—'}
                  </div>
                </div>
              </div>
            </section>
          </div>

          {/* Manual TradingView Verification Mode */}
          {verificationOpen && (
            <section className="quant-panel border-accent-cyan/30 p-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <ClipboardCheck className="h-4 w-4 text-accent-cyan-bright" />
                    <h2 className="text-sm font-semibold text-slate-100">
                      Manual TradingView Parity Verification Mode
                    </h2>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Manually enter the values observed on TradingView{' '}
                    <span className="quant-mono text-slate-300">COINBASE:BTCUSD (15m)</span> at{' '}
                    <span className="quant-mono text-slate-300">
                      {result.requested_timestamp_utc}
                    </span>
                    . Signals are <strong>never</strong> automatically marked verified.
                  </p>
                </div>
                <span
                  className={`self-start rounded border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider ${verificationBadgeClasses(
                    tvDraft.status
                  )}`}
                >
                  Selected Status: {tvDraft.status}
                </span>
              </div>

              {/* Direction Comparison */}
              <div className="mt-4 grid grid-cols-1 gap-4 rounded-md border border-border-subtle bg-obsidian-900/60 p-3.5 md:grid-cols-3">
                <div>
                  <div className="quant-label">Python Signal Direction</div>
                  <div className="quant-mono mt-1.5 text-sm font-semibold text-slate-100">
                    {result.direction || 'NO_SIGNAL'}
                  </div>
                </div>
                <div>
                  <label htmlFor="tv-direction-select" className="quant-label block">
                    TradingView Observed Direction (Manual)
                  </label>
                  <select
                    id="tv-direction-select"
                    value={tvDraft.tv_direction}
                    onChange={(e) =>
                      setTvDraft((prev) => ({ ...prev, tv_direction: e.target.value }))
                    }
                    className="mt-1 h-9 w-full rounded border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-100 focus:border-accent-purple focus:outline-none"
                  >
                    <option value="">-- Not Entered --</option>
                    <option value="BUY">BUY</option>
                    <option value="SELL">SELL</option>
                    <option value="NO_SIGNAL">NO SIGNAL</option>
                  </select>
                </div>
                <div>
                  <div className="quant-label">Direction Check</div>
                  <div className="mt-1.5 text-xs text-slate-300">
                    {!tvDraft.tv_direction ? (
                      <span className="text-slate-500">Awaiting manual entry</span>
                    ) : tvDraft.tv_direction === (result.direction || 'NO_SIGNAL') ? (
                      <span className="text-signal-positive">Directions agree (confirm manually below)</span>
                    ) : (
                      <span className="text-signal-negative">Direction differs from Python</span>
                    )}
                  </div>
                </div>
              </div>

              {/* Side-by-side Price Level Table */}
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-slate-400">
                      <th className="py-2 pr-3">Price Level</th>
                      <th className="px-3 py-2 text-right">Python Value</th>
                      <th className="px-3 py-2">TradingView Manual Value</th>
                      <th className="px-3 py-2 text-right">Diff (TV − Py)</th>
                      <th className="py-2 pl-3 text-right">Diff (%)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/60">
                    {LEVEL_FIELDS.map((field) => {
                      const pyVal = result[field.key];
                      const { abs, pct } = computeDiff(tvDraft[field.key], pyVal);
                      return (
                        <tr key={field.key}>
                          <td className="py-2.5 pr-3 font-medium text-slate-200">{field.label}</td>
                          <td className="quant-mono px-3 py-2.5 text-right text-slate-100">
                            {formatPrice(pyVal)}
                          </td>
                          <td className="px-3 py-2.5">
                            <input
                              type="text"
                              inputMode="decimal"
                              placeholder="Enter TV price…"
                              value={tvDraft[field.key]}
                              onChange={(e) =>
                                setTvDraft((prev) => ({
                                  ...prev,
                                  [field.key]: e.target.value,
                                }))
                              }
                              className="quant-mono h-8 w-full max-w-[180px] rounded border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-100 placeholder:text-slate-600 focus:border-accent-cyan focus:outline-none"
                            />
                          </td>
                          <td
                            className={[
                              'quant-mono px-3 py-2.5 text-right',
                              abs === null
                                ? 'text-slate-500'
                                : Math.abs(abs) < 0.01
                                  ? 'text-signal-positive'
                                  : 'text-signal-warning',
                            ].join(' ')}
                          >
                            {abs === null ? '—' : `${abs >= 0 ? '+' : ''}${abs.toFixed(2)}`}
                          </td>
                          <td className="quant-mono py-2.5 pl-3 text-right text-slate-400">
                            {pct === null ? '—' : `${pct >= 0 ? '+' : ''}${pct.toFixed(4)}%`}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Manual Verification Status & Save Controls */}
              <div className="mt-4 grid grid-cols-1 gap-4 border-t border-border-subtle/70 pt-4 md:grid-cols-12">
                <div className="md:col-span-5">
                  <div className="quant-label mb-1.5">
                    Manual Verification Verdict (Human Selection Required)
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {['UNVERIFIED', 'MATCH', 'MISMATCH'].map((st) => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => setTvDraft((prev) => ({ ...prev, status: st }))}
                        className={[
                          'rounded border px-3 py-1.5 text-xs font-semibold transition-colors',
                          tvDraft.status === st
                            ? verificationBadgeClasses(st)
                            : 'border-border-subtle bg-obsidian-900 text-slate-400 hover:text-slate-200',
                        ].join(' ')}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="md:col-span-4">
                  <label htmlFor="tv-notes-input" className="quant-label mb-1.5 block">
                    Verification Notes
                  </label>
                  <input
                    id="tv-notes-input"
                    type="text"
                    placeholder="Optional chart / wick / tick notes…"
                    value={tvDraft.notes}
                    onChange={(e) =>
                      setTvDraft((prev) => ({ ...prev, notes: e.target.value }))
                    }
                    className="h-9 w-full rounded border border-border-subtle bg-obsidian-950 px-3 text-xs text-slate-100 placeholder:text-slate-600 focus:border-accent-purple focus:outline-none"
                  />
                </div>

                <div className="flex items-end md:col-span-3">
                  <button
                    type="button"
                    onClick={handleSaveVerificationRecord}
                    className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-md border border-accent-cyan/40 bg-accent-cyan/15 px-3 text-xs font-semibold text-accent-cyan-bright transition-colors hover:bg-accent-cyan/25"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Record Verification Entry
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* Source Dataset & Limitations */}
          <section className="quant-panel p-5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-signal-warning" />
              <h2 className="text-sm font-semibold text-slate-100">
                Source Dataset &amp; Data Limitations
              </h2>
            </div>

            <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Source Feed</div>
                <div className="quant-mono mt-1 text-slate-200">
                  {result.source_dataset?.source_label} ({result.source_dataset?.dataset_file})
                </div>
              </div>
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Coverage &amp; Warm-Up</div>
                <div className="quant-mono mt-1 text-slate-200">
                  {result.source_dataset?.first_bar_utc?.slice(0, 10)} →{' '}
                  {result.source_dataset?.last_bar_utc?.slice(0, 10)} (ready{' '}
                  {result.source_dataset?.first_ready_utc?.slice(0, 10)})
                </div>
              </div>
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Known Dataset Gaps</div>
                <div className="quant-mono mt-1 text-slate-200">
                  {result.source_dataset?.gap_events_in_dataset} gaps (
                  {result.source_dataset?.missing_candles_in_dataset} missing 15m bars)
                </div>
              </div>
            </div>

            <ul className="mt-3 space-y-1.5 text-xs text-slate-400">
              {(result.data_limitations || []).map((lim) => (
                <li key={lim} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-warning" />
                  <span>{lim}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {/* Recorded Manual Verification Log */}
      <section className="quant-panel p-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Recorded Verification Log ({records.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Stored locally in your browser for manual Python vs. TradingView audit tracking.
            </p>
          </div>
          {records.length > 0 && (
            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 self-start rounded-md border border-border-subtle bg-obsidian-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-accent-cyan/40 hover:text-white"
            >
              <Download className="h-3.5 w-3.5 text-accent-cyan-bright" />
              Export Verification CSV
            </button>
          )}
        </div>

        {records.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">
            No manual verification entries recorded yet. Search a historical timestamp above and
            record your TradingView comparison to log it here.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">Timestamp (UTC)</th>
                  <th className="px-2 py-2">Py / TV Dir</th>
                  <th className="px-2 py-2 text-right">Δ Entry</th>
                  <th className="px-2 py-2 text-right">Δ SL</th>
                  <th className="px-2 py-2 text-right">Δ T1</th>
                  <th className="px-2 py-2 text-right">Δ T2</th>
                  <th className="px-2 py-2 text-right">Δ T3</th>
                  <th className="px-2 py-2">Status</th>
                  <th className="px-2 py-2">Notes</th>
                  <th className="py-2 pl-2 text-right">Remove</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60">
                {records.map((rec) => (
                  <tr key={rec.id}>
                    <td className="quant-mono py-2.5 pr-3 text-slate-200">
                      {rec.requested_timestamp_utc}
                    </td>
                    <td className="quant-mono px-2 py-2.5 text-slate-300">
                      {rec.python_direction} / {rec.tv_direction}
                    </td>
                    {LEVEL_FIELDS.map((f) => {
                      const d = rec.levels?.[f.key]?.diff;
                      return (
                        <td key={f.key} className="quant-mono px-2 py-2.5 text-right text-slate-300">
                          {d === null || d === undefined
                            ? '—'
                            : `${d >= 0 ? '+' : ''}${Number(d).toFixed(2)}`}
                        </td>
                      );
                    })}
                    <td className="px-2 py-2.5">
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${verificationBadgeClasses(
                          rec.verification_status
                        )}`}
                      >
                        {rec.verification_status}
                      </span>
                    </td>
                    <td className="max-w-[180px] truncate px-2 py-2.5 text-slate-400" title={rec.notes}>
                      {rec.notes || '—'}
                    </td>
                    <td className="py-2.5 pl-2 text-right">
                      <button
                        type="button"
                        onClick={() => handleDeleteRecord(rec.id)}
                        className="rounded p-1 text-slate-500 hover:bg-obsidian-900 hover:text-signal-negative"
                        aria-label={`Remove record ${rec.requested_timestamp_utc}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
