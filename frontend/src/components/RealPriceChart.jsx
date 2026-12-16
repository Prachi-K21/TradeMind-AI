import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertCircle, Loader2 } from 'lucide-react';
import { fmtUsd } from '../utils/formatters';

function fmtUtcShort(ts) {
  if (!ts) return '—';
  return String(ts).replace('T', ' ').replace(':00Z', ' UTC').replace('Z', ' UTC');
}

function fmtAxisUsd(val) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '';
  return `$${Math.round(Number(val)).toLocaleString('en-US')}`;
}

function ChartTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;

  return (
    <div className="rounded-lg border border-border-subtle bg-obsidian-900 px-3 py-2 text-xs shadow-subtle">
      <div className="quant-mono text-[11px] font-medium text-slate-400">
        Candle: {fmtUtcShort(pt.time_utc)}
      </div>
      <div className="mt-1.5 flex items-baseline justify-between gap-4">
        <span className="text-slate-400">BTC-USD Close (Historical)</span>
        <span className="quant-mono font-semibold text-slate-100">{fmtUsd(pt.close)}</span>
      </div>
      {pt.label && (
        <div className="mt-1 flex items-baseline justify-between gap-4 border-t border-border-subtle/60 pt-1">
          <span className="text-slate-400">Regime Label (Metadata)</span>
          <span className="font-medium text-accent-cyan-bright">{pt.label}</span>
        </div>
      )}
    </div>
  );
}

export default function RealPriceChart({
  title = 'BTC-USD Historical Close Price',
  subtitle = 'Closed 15-minute Coinbase spot candles · Static historical snapshot (not live)',
  points = [],
  loading = false,
  error = null,
  windowMode = 'oos_test',
  onChangeWindow,
  referencePrice = null,
  referenceLabel = 'Latest Historical Signal Entry',
  referenceTimestamp = null,
  heightClass = 'h-64',
}) {
  // Strictly plot genuine numeric BTC-USD close prices (never cluster IDs or regime strings)
  const pricePoints = (Array.isArray(points) ? points : [])
    .filter((pt) => pt && pt.time_utc && Number.isFinite(Number(pt.close)))
    .map((pt) => ({
      ...pt,
      close: Number(pt.close),
    }));

  const firstTime = pricePoints.length > 0 ? pricePoints[0].time_utc : null;
  const lastPoint = pricePoints.length > 0 ? pricePoints[pricePoints.length - 1] : null;
  const lastTime = lastPoint?.time_utc || null;
  const hasRefPrice =
    referencePrice !== null && referencePrice !== undefined && Number.isFinite(Number(referencePrice));
  const numericRefPrice = hasRefPrice ? Number(referencePrice) : null;

  const yDomain = (() => {
    if (pricePoints.length === 0) return ['auto', 'auto'];
    let minVal = Infinity;
    let maxVal = -Infinity;
    for (const pt of pricePoints) {
      if (pt.close < minVal) minVal = pt.close;
      if (pt.close > maxVal) maxVal = pt.close;
    }
    if (numericRefPrice !== null) {
      if (numericRefPrice < minVal) minVal = numericRefPrice;
      if (numericRefPrice > maxVal) maxVal = numericRefPrice;
    }
    const pad = Math.max((maxVal - minVal) * 0.06, 250);
    return [Math.floor((minVal - pad) / 100) * 100, Math.ceil((maxVal + pad) / 100) * 100];
  })();

  return (
    <section className="quant-panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
          <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>
        </div>

        {onChangeWindow && (
          <div className="inline-flex rounded-md border border-border-subtle bg-obsidian-950 p-0.5 text-xs">
            {[
              { id: 'oos_test', label: 'Recent Window' },
              { id: 'all', label: 'Full History' },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => onChangeWindow(opt.id)}
                className={`rounded px-3 py-1 font-medium transition-colors ${
                  windowMode === opt.id
                    ? 'bg-accent-purple text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Series Legend & Plotted Date Range */}
      {!loading && !error && pricePoints.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-3.5 rounded-full bg-accent-purple" aria-hidden="true" />
              <span>BTC-USD Historical Close Price (USD)</span>
            </span>
            {hasRefPrice && (
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="w-3.5 border-t border-dashed border-accent-cyan-bright"
                  aria-hidden="true"
                />
                <span className="text-accent-cyan-bright">
                  {referenceLabel}: {fmtUsd(numericRefPrice)}
                  {referenceTimestamp ? ` (${fmtUtcShort(referenceTimestamp)})` : ''}
                </span>
              </span>
            )}
          </div>
          {firstTime && lastTime && (
            <span className="quant-mono text-[11px] text-slate-400">
              {String(firstTime).slice(0, 10)} → {fmtUtcShort(lastTime)}
              {lastPoint ? ` · Last close ${fmtUsd(lastPoint.close)}` : ''}
            </span>
          )}
        </div>
      )}

      <div className={`mt-3 w-full ${heightClass}`}>
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
            Loading historical close prices…
          </div>
        ) : error ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 rounded-md border border-border-subtle bg-obsidian-950/60 px-4 text-center text-xs text-slate-400">
            <AlertCircle className="h-5 w-5 text-signal-warning" />
            <p className="font-medium text-slate-200">Historical price chart unavailable</p>
            <p className="max-w-md text-[11px] text-slate-400">{error}</p>
          </div>
        ) : pricePoints.length === 0 ? (
          <div className="flex h-full items-center justify-center rounded-md border border-border-subtle bg-obsidian-950/60 text-xs text-slate-400">
            No historical candles returned for the selected range.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={pricePoints} margin={{ top: 10, right: 12, left: 4, bottom: 4 }}>
              <defs>
                <linearGradient id="tmPriceFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
              <XAxis
                dataKey="time_utc"
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                tickFormatter={(v) => String(v).slice(0, 10)}
                minTickGap={48}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                domain={yDomain}
                tickFormatter={fmtAxisUsd}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip content={<ChartTooltip />} />
              {hasRefPrice && (
                <ReferenceLine
                  y={numericRefPrice}
                  stroke="#22d3ee"
                  strokeDasharray="4 4"
                  label={{
                    value: `${referenceLabel} (${fmtUsd(numericRefPrice)})`,
                    position: 'insideTopRight',
                    fill: '#22d3ee',
                    fontSize: 10,
                  }}
                />
              )}
              <Area
                type="monotone"
                dataKey="close"
                name="BTC-USD Historical Close (USD)"
                stroke="#8b5cf6"
                strokeWidth={1.75}
                fill="url(#tmPriceFill)"
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
