import { useState } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertCircle, Database } from 'lucide-react';

/**
 * Strictly illustrative normalized curves (Base = 100, synthetic steps S-01..S-16).
 * Clearly labelled as DEMO so chart layout can be inspected without fabricating
 * real currency prices or historical asset returns.
 */
const DEMO_SERIES_BY_SYMBOL = {
  BTC: [
    { step: 'S-01', demoIndex: 100.0, demoBaseline: 100.0 },
    { step: 'S-02', demoIndex: 102.4, demoBaseline: 100.8 },
    { step: 'S-03', demoIndex: 101.2, demoBaseline: 101.1 },
    { step: 'S-04', demoIndex: 104.8, demoBaseline: 102.1 },
    { step: 'S-05', demoIndex: 106.5, demoBaseline: 103.3 },
    { step: 'S-06', demoIndex: 104.1, demoBaseline: 103.6 },
    { step: 'S-07', demoIndex: 107.9, demoBaseline: 104.7 },
    { step: 'S-08', demoIndex: 109.4, demoBaseline: 105.8 },
    { step: 'S-09', demoIndex: 108.2, demoBaseline: 106.4 },
    { step: 'S-10', demoIndex: 111.0, demoBaseline: 107.5 },
    { step: 'S-11', demoIndex: 109.8, demoBaseline: 108.1 },
    { step: 'S-12', demoIndex: 112.6, demoBaseline: 109.1 },
  ],
  XAU: [
    { step: 'S-01', demoIndex: 100.0, demoBaseline: 100.0 },
    { step: 'S-02', demoIndex: 100.6, demoBaseline: 100.3 },
    { step: 'S-03', demoIndex: 101.1, demoBaseline: 100.6 },
    { step: 'S-04', demoIndex: 100.9, demoBaseline: 100.7 },
    { step: 'S-05', demoIndex: 101.8, demoBaseline: 101.0 },
    { step: 'S-06', demoIndex: 102.4, demoBaseline: 101.4 },
    { step: 'S-07', demoIndex: 102.0, demoBaseline: 101.6 },
    { step: 'S-08', demoIndex: 103.1, demoBaseline: 102.0 },
    { step: 'S-09', demoIndex: 103.5, demoBaseline: 102.4 },
    { step: 'S-10', demoIndex: 103.2, demoBaseline: 102.7 },
    { step: 'S-11', demoIndex: 104.0, demoBaseline: 103.0 },
    { step: 'S-12', demoIndex: 104.6, demoBaseline: 103.4 },
  ],
  NIFTY50: [
    { step: 'S-01', demoIndex: 100.0, demoBaseline: 100.0 },
    { step: 'S-02', demoIndex: 101.2, demoBaseline: 100.5 },
    { step: 'S-03', demoIndex: 100.8, demoBaseline: 100.7 },
    { step: 'S-04', demoIndex: 102.3, demoBaseline: 101.1 },
    { step: 'S-05', demoIndex: 103.1, demoBaseline: 101.7 },
    { step: 'S-06', demoIndex: 102.7, demoBaseline: 102.0 },
    { step: 'S-07', demoIndex: 104.0, demoBaseline: 102.6 },
    { step: 'S-08', demoIndex: 103.6, demoBaseline: 102.9 },
    { step: 'S-09', demoIndex: 105.2, demoBaseline: 103.5 },
    { step: 'S-10', demoIndex: 105.8, demoBaseline: 104.1 },
    { step: 'S-11', demoIndex: 105.4, demoBaseline: 104.4 },
    { step: 'S-12', demoIndex: 106.7, demoBaseline: 105.0 },
  ],
  BANKNIFTY: [
    { step: 'S-01', demoIndex: 100.0, demoBaseline: 100.0 },
    { step: 'S-02', demoIndex: 101.8, demoBaseline: 100.7 },
    { step: 'S-03', demoIndex: 99.6, demoBaseline: 100.4 },
    { step: 'S-04', demoIndex: 102.5, demoBaseline: 101.0 },
    { step: 'S-05', demoIndex: 103.9, demoBaseline: 101.8 },
    { step: 'S-06', demoIndex: 102.1, demoBaseline: 102.0 },
    { step: 'S-07', demoIndex: 104.7, demoBaseline: 102.7 },
    { step: 'S-08', demoIndex: 106.2, demoBaseline: 103.6 },
    { step: 'S-09', demoIndex: 104.9, demoBaseline: 104.0 },
    { step: 'S-10', demoIndex: 107.1, demoBaseline: 104.8 },
    { step: 'S-11', demoIndex: 106.3, demoBaseline: 105.2 },
    { step: 'S-12', demoIndex: 108.4, demoBaseline: 106.0 },
  ],
  COAL: [
    { step: 'S-01', demoIndex: 100.0, demoBaseline: 100.0 },
    { step: 'S-02', demoIndex: 99.4, demoBaseline: 99.8 },
    { step: 'S-03', demoIndex: 98.9, demoBaseline: 99.5 },
    { step: 'S-04', demoIndex: 99.7, demoBaseline: 99.5 },
    { step: 'S-05', demoIndex: 100.5, demoBaseline: 99.8 },
    { step: 'S-06', demoIndex: 100.1, demoBaseline: 99.9 },
    { step: 'S-07', demoIndex: 101.3, demoBaseline: 100.3 },
    { step: 'S-08', demoIndex: 100.8, demoBaseline: 100.4 },
    { step: 'S-09', demoIndex: 101.9, demoBaseline: 100.8 },
    { step: 'S-10', demoIndex: 101.4, demoBaseline: 101.0 },
    { step: 'S-11', demoIndex: 102.2, demoBaseline: 101.3 },
    { step: 'S-12', demoIndex: 102.8, demoBaseline: 101.7 },
  ],
};

function DemoTooltip({ active, payload, label }) {
  if (!active || !payload?.length) {
    return null;
  }

  return (
    <div className="rounded-md border border-border-subtle bg-obsidian-900 px-3 py-2 text-xs shadow-subtle">
      <div className="flex items-center justify-between gap-3 border-b border-border-subtle pb-1">
        <span className="quant-mono font-medium text-slate-200">{label}</span>
        <span className="rounded border border-signal-warning/35 bg-signal-warning/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-amber-300">
          DEMO
        </span>
      </div>
      <div className="mt-1.5 space-y-1">
        {payload.map((entry) => (
          <div key={entry.dataKey} className="flex items-center justify-between gap-4">
            <span className="text-slate-400">{entry.name}</span>
            <span className="quant-mono font-medium text-slate-100">
              {Number(entry.value).toFixed(1)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function MarketChart({ asset }) {
  const [viewMode, setViewMode] = useState('demo'); // 'demo' | 'live'
  const chartData = DEMO_SERIES_BY_SYMBOL[asset.symbol] || DEMO_SERIES_BY_SYMBOL.BTC;

  return (
    <section className="quant-panel p-5" aria-label="Market analysis chart">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-100">
              Market Analysis — {asset.name}
            </h2>
            <span className="quant-mono rounded border border-border-subtle bg-obsidian-900 px-1.5 py-0.5 text-[11px] text-accent-cyan-bright">
              {asset.symbol}
            </span>
            <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
              DEMO · Sample Layout Only
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Normalized illustrative index (Base = 100) previewing the Recharts canvas. Not live
            market prices or historical performance.
          </p>
        </div>

        {/* Toggle between DEMO preview and strict live-data unavailable state */}
        <div className="inline-flex rounded-md border border-border-subtle bg-obsidian-900 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setViewMode('demo')}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              viewMode === 'demo'
                ? 'bg-accent-purple text-white'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            DEMO Preview
          </button>
          <button
            type="button"
            onClick={() => setViewMode('live')}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              viewMode === 'live'
                ? 'bg-obsidian-750 text-slate-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Live Feed
          </button>
        </div>
      </div>

      {viewMode === 'live' ? (
        <div className="mt-4 flex h-64 flex-col items-center justify-center rounded-md border border-dashed border-border-subtle bg-obsidian-950/60 px-6 text-center">
          <div className="flex h-10 w-10 items-center justify-center rounded-md border border-border-subtle bg-obsidian-800">
            <Database className="h-4 w-4 text-slate-400" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-slate-200">
            Data not connected for {asset.name} ({asset.symbol})
          </h3>
          <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
            Awaiting licensed historical OHLCV dataset connector. Provider, benchmark (
            {asset.benchmarkNote}), timeframe, timezone ({asset.timezone}), and freshness will
            populate once connected.
          </p>
        </div>
      ) : (
        <>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={chartData}
                margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="demoIndexFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  stroke="#263247"
                  strokeDasharray="3 3"
                  vertical={false}
                />
                <XAxis
                  dataKey="step"
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 11 }}
                  tickLine={false}
                  axisLine={{ stroke: '#263247' }}
                />
                <YAxis
                  domain={['dataMin - 2', 'dataMax + 2']}
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip content={<DemoTooltip />} />
                <Area
                  type="monotone"
                  dataKey="demoIndex"
                  name="DEMO Sample Index"
                  stroke="#8B5CF6"
                  strokeWidth={2}
                  fill="url(#demoIndexFill)"
                  dot={false}
                  activeDot={{ r: 4, fill: '#8B5CF6', stroke: '#090D16', strokeWidth: 2 }}
                />
                <Line
                  type="monotone"
                  dataKey="demoBaseline"
                  name="DEMO Moving Baseline"
                  stroke="#22D3EE"
                  strokeWidth={1.5}
                  strokeDasharray="4 4"
                  dot={false}
                  activeDot={{ r: 3.5, fill: '#22D3EE' }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle/70 pt-3 text-[11px] text-slate-400">
            <div className="flex items-center gap-1.5 text-amber-300/90">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>
                DEMO dataset only — real OHLCV candles will replace this once market data is
                connected.
              </span>
            </div>
            <div className="flex items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-accent-purple" />
                DEMO Index
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-accent-cyan-bright" />
                DEMO Baseline
              </span>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
