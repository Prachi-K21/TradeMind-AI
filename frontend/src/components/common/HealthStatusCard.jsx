import { Activity, AlertTriangle, CheckCircle2, RefreshCw, Server } from 'lucide-react';
import { HEALTH_ENDPOINT } from '../../services/api';

const MODULE_LABELS = {
  market_data: 'Market Data (Historical)',
  backtesting_engine: 'Backtesting & Diagnostics',
  ml_regime_analyzer: 'ML Regime Analyzer (B8.1)',
  ai_research_assistant: 'AI Research Assistant',
  database: 'Research Database (SQLite)',
};

const MODULE_STATE_STYLE = {
  ready: 'border-signal-positive/30 bg-signal-positive/10 text-emerald-300',
  historical_only: 'border-accent-cyan/35 bg-accent-cyan/10 text-accent-cyan-bright',
  degraded: 'border-signal-warning/35 bg-signal-warning/10 text-amber-300',
  not_configured: 'border-signal-warning/30 bg-signal-warning/10 text-amber-300',
  unavailable: 'border-signal-negative/35 bg-signal-negative/10 text-red-300',
  planned: 'border-slate-700 bg-obsidian-800 text-slate-400',
};

const MODULE_STATE_TEXT = {
  ready: 'Ready',
  historical_only: 'Historical Only',
  degraded: 'Degraded',
  not_configured: 'Not Configured',
  unavailable: 'Unavailable',
  planned: 'Planned',
};

function formatStateLabel(state) {
  return MODULE_STATE_TEXT[state] || String(state || 'unknown').replace(/_/g, ' ');
}

export default function HealthStatusCard({ health }) {
  const { status, data, latencyMs, error, lastCheckedAt, refresh } = health;

  const subsystemEntries = (() => {
    if (data?.subsystems && Object.keys(data.subsystems).length > 0) {
      return Object.entries(data.subsystems).map(([key, info]) => ({
        key,
        label: info.label || MODULE_LABELS[key] || key,
        state: info.status,
        detail: info.detail || null,
        isLiveFeed: info.is_live_feed,
      }));
    }
    if (data?.modules && Object.keys(data.modules).length > 0) {
      return Object.entries(data.modules).map(([key, moduleState]) => ({
        key,
        label: MODULE_LABELS[key] || key,
        state: moduleState,
        detail: null,
        isLiveFeed: null,
      }));
    }
    return [];
  })();

  return (
    <section className="quant-panel p-5" aria-label="Backend API health status">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-4">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border-subtle bg-obsidian-900">
            <Server className="h-4 w-4 text-accent-cyan" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                FastAPI Backend Connectivity
              </h2>
              {status === 'online' && (
                <span className="inline-flex items-center gap-1 rounded border border-signal-positive/30 bg-signal-positive/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                  <CheckCircle2 className="h-3 w-3" />
                  API Online
                </span>
              )}
              {status === 'offline' && (
                <span className="inline-flex items-center gap-1 rounded border border-signal-negative/30 bg-signal-negative/10 px-2 py-0.5 text-[11px] font-medium text-red-300">
                  <AlertTriangle className="h-3 w-3" />
                  API Offline
                </span>
              )}
              {status === 'loading' && (
                <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-obsidian-800 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                  <Activity className="h-3 w-3" />
                  Checking API…
                </span>
              )}
            </div>
            <p className="quant-mono mt-1 text-xs text-slate-400">{HEALTH_ENDPOINT}</p>
            <p className="mt-1 text-[11px] text-slate-400">
              Monitors local FastAPI API reachability only — market prices are served from a static
              historical Coinbase dataset, not a live streaming exchange feed.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={refresh}
          disabled={status === 'loading'}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-accent-purple/60 hover:text-white disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${status === 'loading' ? 'animate-spin' : ''}`} />
          Re-check
        </button>
      </div>

      {status === 'offline' ? (
        <div className="mt-4 rounded-md border border-signal-negative/30 bg-signal-negative/10 p-3.5 text-xs text-red-200">
          <p className="font-medium text-red-100">Backend health check failed</p>
          <p className="quant-mono mt-1 text-red-300">{error}</p>
          <p className="mt-2 text-slate-300">
            Ensure the FastAPI server is running locally via{' '}
            <code className="rounded bg-obsidian-950 px-1.5 py-0.5 font-mono text-[11px] text-accent-cyan-bright">
              uvicorn app.main:app --reload
            </code>{' '}
            and that CORS allows the frontend origin.
          </p>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-md border border-slate-800/80 bg-obsidian-950/60 p-3">
              <div className="quant-label">Service</div>
              <div className="mt-1 truncate text-xs font-medium text-slate-100">
                {data ? data.service : '—'}
              </div>
            </div>
            <div className="rounded-md border border-slate-800/80 bg-obsidian-950/60 p-3">
              <div className="quant-label">Version</div>
              <div className="quant-mono mt-1 text-xs font-medium text-accent-cyan-bright">
                {data ? `v${data.version} (${data.environment})` : '—'}
              </div>
            </div>
            <div className="rounded-md border border-slate-800/80 bg-obsidian-950/60 p-3">
              <div className="quant-label">Latency</div>
              <div className="quant-mono mt-1 text-xs font-medium text-emerald-300">
                {latencyMs !== null ? `${latencyMs} ms` : '—'}
              </div>
            </div>
            <div className="rounded-md border border-slate-800/80 bg-obsidian-950/60 p-3">
              <div className="quant-label">Uptime</div>
              <div className="quant-mono mt-1 text-xs font-medium text-slate-200">
                {data ? `${data.uptime_seconds.toFixed(1)} s` : '—'}
              </div>
            </div>
          </div>

          {subsystemEntries.length > 0 && (
            <div>
              <div className="quant-label mb-2">Backend Subsystem Readiness</div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {subsystemEntries.map((item) => (
                  <div
                    key={item.key}
                    className="rounded-md border border-slate-800/80 bg-obsidian-950/50 px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-200">{item.label}</span>
                      <span
                        className={`shrink-0 rounded border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${
                          MODULE_STATE_STYLE[item.state] || MODULE_STATE_STYLE.planned
                        }`}
                      >
                        {formatStateLabel(item.state)}
                      </span>
                    </div>
                    {item.detail && (
                      <p className="mt-1.5 text-[11px] leading-relaxed text-slate-400">
                        {item.detail}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/70 pt-3 text-[11px] text-slate-500">
        <span className="quant-mono">
          API UTC: {data?.timestamp_utc || 'Unavailable'}
        </span>
        <span className="quant-mono">
          Last checked: {lastCheckedAt ? lastCheckedAt.toLocaleTimeString() : 'Pending'}
        </span>
      </div>
    </section>
  );
}
