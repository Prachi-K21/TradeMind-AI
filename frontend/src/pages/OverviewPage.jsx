import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Clock,
  Layers,
  Loader2,
  ShieldAlert,
  TrendingDown,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import RealPriceChart from '../components/RealPriceChart';
import { SUPPORTED_ASSETS } from '../config/assets';
import {
  fetchMarketPriceHistory,
  fetchResearchCurrentRegime,
  fetchResearchPerformance,
  fetchResearchSignals,
} from '../services/api';
import { fmtPct, fmtUsd, fmtUtc } from '../utils/formatters';

export default function OverviewPage({ health, selectedSymbol, onSelectAsset }) {
  const selectedAsset =
    SUPPORTED_ASSETS.find((item) => item.symbol === selectedSymbol) || SUPPORTED_ASSETS[0];

  const [chartWindow, setChartWindow] = useState('oos_test');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);
  const [latestSignal, setLatestSignal] = useState(null);
  const [currentRegime, setCurrentRegime] = useState(null);
  const [performance, setPerformance] = useState(null);
  const [chartPoints, setChartPoints] = useState([]);
  const [chartLoading, setChartLoading] = useState(true);
  const [chartError, setChartError] = useState(null);

  useEffect(() => {
    if (!selectedAsset.isConnected) {
      setLoading(false);
      setErrorMsg(null);
      return undefined;
    }

    const controller = new AbortController();
    setLoading(true);
    setErrorMsg(null);

    Promise.all([
      fetchResearchSignals({ limit: 1, offset: 0, order: 'desc', signal: controller.signal }),
      fetchResearchCurrentRegime({ signal: controller.signal }),
      fetchResearchPerformance({
        exitProfile: 'scaled_33_33_34',
        includeDiagnostics: false,
        includeRegimeAttribution: false,
        signal: controller.signal,
      }),
    ])
      .then(([sigPage, reg, perf]) => {
        setLatestSignal(sigPage?.items?.[0] || null);
        setCurrentRegime(reg || null);
        setPerformance(perf || null);
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setErrorMsg(err?.message || 'Unable to reach the research backend.');
        setLoading(false);
      });

    return () => controller.abort();
  }, [selectedAsset.isConnected, health.status]);

  useEffect(() => {
    if (!selectedAsset.isConnected) {
      setChartPoints([]);
      setChartLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    setChartLoading(true);
    setChartError(null);

    fetchMarketPriceHistory({ split: chartWindow, maxPoints: 220, signal: controller.signal })
      .then((res) => {
        setChartPoints(res?.points || []);
        setChartLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setChartError(err?.message || 'Unable to load historical price chart.');
        setChartLoading(false);
      });

    return () => controller.abort();
  }, [selectedAsset.isConnected, chartWindow, health.status]);

  const combined = performance?.baseline_cost_adjusted?.combined;
  const isBuy = latestSignal?.direction === 'BUY';
  const latestDatasetUtc =
    currentRegime?.candle_time_utc ||
    (chartPoints.length > 0 ? chartPoints[chartPoints.length - 1].time_utc : null);

  return (
    <div className="space-y-4">
      {/* 1. Selected Market, Timeframe & Historical Data Freshness */}
      <section className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-slate-100">
              {selectedAsset.name} ({selectedAsset.pair})
            </h2>
            <span className="quant-mono rounded-md border border-border-subtle bg-obsidian-900 px-2 py-0.5 text-xs text-accent-cyan-bright">
              {selectedAsset.timeframe}
            </span>
            <span
              className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                selectedAsset.isConnected
                  ? 'border-border-subtle bg-obsidian-900 text-slate-300'
                  : 'border-border-subtle bg-obsidian-900 text-slate-500'
              }`}
            >
              {selectedAsset.benchmarkNote}
            </span>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="rounded border border-accent-cyan/30 bg-accent-cyan/10 px-2 py-0.5 text-[11px] font-medium text-accent-cyan-bright">
              Static Historical Snapshot (Not Live)
            </span>
            {selectedAsset.isConnected && latestDatasetUtc && (
              <span className="quant-mono inline-flex items-center gap-1 text-slate-300">
                <Clock className="h-3.5 w-3.5 text-slate-500" />
                Latest available candle: {fmtUtc(latestDatasetUtc)}
              </span>
            )}
          </div>
        </div>

        {/* Clean compact market switcher */}
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Select market">
          {SUPPORTED_ASSETS.map((asset) => {
            const active = asset.symbol === selectedAsset.symbol;
            return (
              <button
                key={asset.symbol}
                type="button"
                onClick={() => onSelectAsset(asset.symbol)}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-accent-purple bg-accent-purple/15 text-slate-100'
                    : 'border-border-subtle bg-obsidian-900 text-slate-400 hover:border-slate-500 hover:text-slate-200'
                }`}
              >
                {asset.symbol}
              </button>
            );
          })}
        </div>
      </section>

      {/* Unavailable Asset Notice (Honest, Zero Fabricated Data) */}
      {!selectedAsset.isConnected ? (
        <section className="quant-panel p-8 text-center">
          <ShieldAlert className="mx-auto h-7 w-7 text-signal-warning" />
          <h3 className="mt-3 text-base font-semibold text-slate-100">
            No Historical Feed Connected for {selectedAsset.name}
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
            TradeMind AI never displays simulated or synthetic prices. Switch back to Bitcoin
            (BTC-USD · 15m) to explore verified Coinbase historical signals, market conditions, and
            backtest results.
          </p>
          <button
            type="button"
            onClick={() => onSelectAsset('BTC')}
            className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-accent-purple px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover"
          >
            Switch to Bitcoin (BTC-USD)
          </button>
        </section>
      ) : (
        <>
          {/* Backend offline / error banner */}
          {errorMsg && (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-xs text-red-200"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
              <div>
                <div className="font-semibold text-red-100">Research Backend Unavailable</div>
                <p className="mt-0.5 text-red-200/90">{errorMsg}</p>
              </div>
            </div>
          )}

          {/* 2. Latest Historical Signal + Latest Available Market Condition */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Latest Historical Signal */}
            <section className="quant-panel flex flex-col justify-between p-5 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="quant-label">Latest Historical Signal</span>
                    <span className="rounded border border-border-subtle bg-obsidian-950 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                      Historical · Not Live
                    </span>
                  </div>
                  {latestSignal && (
                    <div className="quant-mono mt-1 flex items-center gap-1.5 text-xs text-slate-400">
                      <Clock className="h-3.5 w-3.5 text-slate-500" />
                      Signal candle: {fmtUtc(latestSignal.timestamp_utc)} · {latestSignal.signal_id}
                    </div>
                  )}
                </div>

                {latestSignal && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-semibold ${
                      isBuy
                        ? 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300'
                        : 'border-signal-negative/40 bg-signal-negative/15 text-red-300'
                    }`}
                  >
                    {isBuy ? (
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    ) : (
                      <ArrowDownRight className="h-3.5 w-3.5" />
                    )}
                    {latestSignal.direction}
                  </span>
                )}
              </div>

              {loading ? (
                <div className="flex items-center gap-2 py-10 text-xs text-slate-400">
                  <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
                  Loading latest confirmed signal…
                </div>
              ) : latestSignal ? (
                <>
                  <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
                    {[
                      { label: 'Entry', val: fmtUsd(latestSignal.entry), tone: 'text-slate-100' },
                      {
                        label: 'Stop Loss',
                        val: fmtUsd(latestSignal.stop_loss),
                        tone: 'text-red-300',
                      },
                      { label: 'Target 1', val: fmtUsd(latestSignal.t1), tone: 'text-emerald-300' },
                      { label: 'Target 2', val: fmtUsd(latestSignal.t2), tone: 'text-emerald-300' },
                      { label: 'Target 3', val: fmtUsd(latestSignal.t3), tone: 'text-emerald-300' },
                    ].map((lvl) => (
                      <div
                        key={lvl.label}
                        className="rounded-md border border-border-subtle/70 bg-obsidian-950/70 px-3 py-2.5"
                      >
                        <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                          {lvl.label}
                        </div>
                        <div className={`quant-mono mt-1 text-xs font-semibold ${lvl.tone}`}>
                          {lvl.val}
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle/70 pt-3 text-xs">
                    <span className="text-slate-400">
                      Trends: 15m {latestSignal.trend_15m} · 1H {latestSignal.trend_1h} · 4H{' '}
                      {latestSignal.trend_4h}
                    </span>
                    <Link
                      to="/markets"
                      className="inline-flex items-center gap-1 font-medium text-accent-cyan-bright hover:underline"
                    >
                      All signals
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </>
              ) : (
                <div className="py-8 text-xs text-slate-400">
                  No confirmed historical signals available.
                </div>
              )}
            </section>

            {/* Latest Available Market Condition (B8.1) */}
            <section className="quant-panel flex flex-col justify-between p-5 lg:col-span-5">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="quant-label">Latest Available Market Condition</span>
                    <span className="rounded border border-border-subtle bg-obsidian-950 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                      Historical · Not Live
                    </span>
                  </div>
                  <Layers className="h-4 w-4 shrink-0 text-accent-cyan-bright" />
                </div>

                {loading ? (
                  <div className="flex items-center gap-2 py-10 text-xs text-slate-400">
                    <Loader2 className="h-4 w-4 animate-spin text-accent-cyan-bright" />
                    Loading market regime…
                  </div>
                ) : currentRegime?.available ? (
                  <div className="mt-3">
                    <div className="text-lg font-semibold tracking-tight text-slate-100">
                      {currentRegime.label}
                    </div>
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      <span className="rounded-md border border-accent-purple/35 bg-accent-purple/10 px-2.5 py-1 text-xs font-medium text-purple-200">
                        Trend: {currentRegime.trend_classification}
                      </span>
                      <span className="rounded-md border border-accent-cyan/35 bg-accent-cyan/10 px-2.5 py-1 text-xs font-medium text-accent-cyan-bright">
                        Volatility: {currentRegime.volatility_classification}
                      </span>
                    </div>
                    <div className="quant-mono mt-3 text-xs text-slate-300">
                      Regime candle: {fmtUtc(currentRegime.candle_time_utc)}
                    </div>
                    <div className="quant-mono mt-0.5 text-[11px] text-slate-400">
                      Candle close: {fmtUsd(currentRegime.close_price)} · Bar #{currentRegime.bar_index}
                    </div>
                  </div>
                ) : (
                  <div className="mt-4 rounded-md border border-border-subtle bg-obsidian-950/60 p-3 text-xs text-slate-400">
                    {currentRegime?.unavailability_reason || 'Market regime classification unavailable.'}
                  </div>
                )}
              </div>

              <div className="mt-4 flex items-center justify-between gap-2 border-t border-border-subtle/70 pt-3 text-[11px] text-slate-400">
                <span>Describes latest closed candle only — not a live forecast.</span>
                <Link
                  to="/market-regimes"
                  className="shrink-0 font-medium text-accent-cyan-bright hover:underline"
                >
                  Details
                </Link>
              </div>
            </section>
          </div>

          {/* 3. Clear Historical Price Chart */}
          <RealPriceChart
            title="BTC-USD Historical Close Price (15m)"
            subtitle="Closed 15-minute spot candles · Coinbase local dataset (static historical snapshot, not live streaming)"
            points={chartPoints}
            loading={chartLoading}
            error={chartError}
            windowMode={chartWindow}
            onChangeWindow={setChartWindow}
            referencePrice={latestSignal?.entry ?? null}
            referenceLabel={
              latestSignal
                ? `Latest Historical ${latestSignal.direction} Entry (${latestSignal.signal_id})`
                : 'Latest Historical Signal Entry'
            }
            referenceTimestamp={latestSignal?.timestamp_utc ?? null}
            heightClass="h-60"
          />

          {/* 4. Essential Strategy Performance Metrics (Only 4 Key Numbers) */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-100">
                  Strategy Performance Summary
                </h3>
                <p className="text-xs text-slate-400">
                  Full-history simulation after estimated fees and slippage ($10,000 starting capital).
                </p>
              </div>
              <Link
                to="/performance"
                className="inline-flex items-center gap-1 text-xs font-medium text-accent-cyan-bright hover:underline"
              >
                Full breakdown
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Net Return (After Costs)"
                value={combined ? fmtPct(combined.net_return_pct) : '—'}
                subtext={combined ? `Ending equity: ${fmtUsd(combined.final_equity)}` : 'Unavailable'}
                badge="Cost-Adjusted"
                badgeTone={combined && combined.net_return_pct >= 0 ? 'positive' : 'negative'}
                icon={BarChart3}
                monoValue
              />
              <MetricCard
                label="Profit Factor"
                value={combined?.profit_factor != null ? Number(combined.profit_factor).toFixed(2) : '—'}
                subtext={combined ? `Average R: ${Number(combined.average_r_multiple).toFixed(2)}R` : 'Unavailable'}
                badge="Above 1.0 = Profitable"
                badgeTone="neutral"
                icon={Layers}
                monoValue
              />
              <MetricCard
                label="Maximum Drawdown"
                value={combined ? fmtPct(combined.max_drawdown_pct) : '—'}
                subtext={combined ? `Peak-to-trough: ${fmtUsd(combined.max_drawdown_usd)}` : 'Unavailable'}
                badge="Historical Risk"
                badgeTone="warning"
                icon={TrendingDown}
                monoValue
              />
              <MetricCard
                label="Completed Trades"
                value={combined ? combined.trades_executed.toLocaleString() : '—'}
                subtext={
                  combined
                    ? `${combined.winning_trades} wins · ${combined.losing_trades} losses (${fmtPct(combined.win_rate_pct, 1)} win rate)`
                    : 'Unavailable'
                }
                badge="15m SmartTrend"
                badgeTone="cyan"
                icon={Clock}
                monoValue
              />
            </div>
          </section>
        </>
      )}
    </div>
  );
}
