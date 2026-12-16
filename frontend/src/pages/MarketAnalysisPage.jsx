import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Eye,
  Loader2,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react';
import RealPriceChart from '../components/RealPriceChart';
import { SUPPORTED_ASSETS } from '../config/assets';
import {
  fetchMarketPriceHistory,
  fetchResearchCurrentRegime,
  fetchResearchSignalContext,
  fetchResearchSignals,
} from '../services/api';
import { fmtNum, fmtUsd, fmtUtc } from '../utils/formatters';

export default function MarketAnalysisPage({ selectedSymbol, onSelectAsset }) {
  const selectedAsset =
    SUPPORTED_ASSETS.find((item) => item.symbol === selectedSymbol) || SUPPORTED_ASSETS[0];

  const [chartWindow, setChartWindow] = useState('oos_test');
  const [chartPoints, setChartPoints] = useState([]);
  const [chartLoading, setChartLoading] = useState(true);
  const [chartError, setChartError] = useState(null);
  const [currentRegime, setCurrentRegime] = useState(null);

  // Recent signals table
  const [direction, setDirection] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 10;
  const [sigLoading, setSigLoading] = useState(true);
  const [sigError, setSigError] = useState(null);
  const [signalsPage, setSignalsPage] = useState(null);

  // Selected signal detail drawer
  const [selectedId, setSelectedId] = useState(null);
  const [ctxLoading, setCtxLoading] = useState(false);
  const [ctxError, setCtxError] = useState(null);
  const [ctxData, setCtxData] = useState(null);

  useEffect(() => {
    if (!selectedAsset.isConnected) {
      setChartLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setChartLoading(true);
    setChartError(null);

    Promise.all([
      fetchMarketPriceHistory({ split: chartWindow, maxPoints: 260, signal: controller.signal }),
      fetchResearchCurrentRegime({ signal: controller.signal }),
    ])
      .then(([hist, reg]) => {
        setChartPoints(hist?.points || []);
        setCurrentRegime(reg || null);
        setChartLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setChartError(err?.message || 'Unable to load historical candles.');
        setChartLoading(false);
      });

    return () => controller.abort();
  }, [selectedAsset.isConnected, chartWindow]);

  useEffect(() => {
    if (!selectedAsset.isConnected) {
      setSigLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setSigLoading(true);
    setSigError(null);

    fetchResearchSignals({
      direction,
      search: searchQuery,
      limit,
      offset,
      signal: controller.signal,
    })
      .then((res) => {
        setSignalsPage(res);
        setSigLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setSigError(err?.message || 'Unable to load historical signals.');
        setSigLoading(false);
      });

    return () => controller.abort();
  }, [selectedAsset.isConnected, direction, searchQuery, offset]);

  useEffect(() => {
    if (!selectedId) {
      setCtxData(null);
      setCtxError(null);
      return undefined;
    }
    const controller = new AbortController();
    setCtxLoading(true);
    setCtxError(null);
    fetchResearchSignalContext({ signalId: selectedId, signal: controller.signal })
      .then((res) => {
        setCtxData(res);
        setCtxLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setCtxError(err?.message || 'Unable to load signal inspection details.');
        setCtxLoading(false);
      });

    return () => controller.abort();
  }, [selectedId]);

  const latestDatasetUtc =
    currentRegime?.candle_time_utc ||
    (chartPoints.length > 0 ? chartPoints[chartPoints.length - 1].time_utc : null);
  const referenceSignal =
    ctxData?.signal || (signalsPage?.items?.length ? signalsPage.items[0] : null);

  return (
    <div className="space-y-5">
      {/* Header & Market Switcher */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-100">Market Analysis</h2>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="rounded border border-accent-cyan/30 bg-accent-cyan/10 px-2 py-0.5 text-[11px] font-medium text-accent-cyan-bright">
              Static Historical Snapshot (Not Live)
            </span>
            {selectedAsset.isConnected && latestDatasetUtc && (
              <span className="quant-mono text-slate-300">
                Latest available candle: {fmtUtc(latestDatasetUtc)}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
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
                {asset.name}
              </button>
            );
          })}
        </div>
      </div>

      {!selectedAsset.isConnected ? (
        <section className="quant-panel p-8 text-center">
          <ShieldAlert className="mx-auto h-7 w-7 text-signal-warning" />
          <h3 className="mt-3 text-base font-semibold text-slate-100">
            {selectedAsset.name} Data Feed Not Connected
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-xs text-slate-400">
            Historical candles are currently available for Bitcoin (BTC-USD · 15m via Coinbase).
            Unconnected instruments are never simulated.
          </p>
          <button
            type="button"
            onClick={() => onSelectAsset('BTC')}
            className="mt-4 inline-flex items-center rounded-md bg-accent-purple px-4 py-2 text-xs font-semibold text-white hover:bg-accent-purple-hover"
          >
            View Bitcoin (BTC-USD)
          </button>
        </section>
      ) : (
        <>
          {/* Latest Available Market State Strip */}
          {currentRegime?.available && (
            <section className="quant-panel flex flex-wrap items-center justify-between gap-4 px-5 py-3.5 text-xs">
              <div className="flex flex-wrap items-center gap-3">
                <span className="quant-label">Latest Available Market Condition</span>
                <span className="font-semibold text-slate-100">{currentRegime.label}</span>
                <span className="rounded border border-accent-purple/35 bg-accent-purple/10 px-2 py-0.5 text-[11px] text-purple-200">
                  Trend: {currentRegime.trend_classification}
                </span>
                <span className="rounded border border-accent-cyan/35 bg-accent-cyan/10 px-2 py-0.5 text-[11px] text-accent-cyan-bright">
                  Volatility: {currentRegime.volatility_classification}
                </span>
              </div>
              <div className="quant-mono text-slate-300">
                Regime candle: {fmtUtc(currentRegime.candle_time_utc)} · Close{' '}
                {fmtUsd(currentRegime.close_price)}
              </div>
            </section>
          )}

          {/* Price Chart */}
          <RealPriceChart
            title="BTC-USD Historical Close Price (15m)"
            subtitle="Closed Coinbase spot candles · Static historical dataset (not live streaming)"
            points={chartPoints}
            loading={chartLoading}
            error={chartError}
            windowMode={chartWindow}
            onChangeWindow={setChartWindow}
            referencePrice={referenceSignal?.entry ?? null}
            referenceLabel={
              referenceSignal
                ? `${selectedId && ctxData?.signal ? 'Selected' : 'Latest'} Historical ${referenceSignal.direction} Entry (${referenceSignal.signal_id})`
                : 'Latest Historical Signal Entry'
            }
            referenceTimestamp={referenceSignal?.timestamp_utc ?? null}
            heightClass="h-64"
          />

          {/* Historical Signals Table */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold text-slate-100">
                    Historical SmartTrend Signals
                  </h3>
                  <span className="rounded border border-border-subtle bg-obsidian-950 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                    Historical · Not Live
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-400">
                  Reference entry prices reflect closed 15m candle close values. Select any row to
                  inspect its indicators and market condition at that exact candle.
                </p>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setOffset(0);
                  setSearchQuery(searchInput.trim());
                }}
                className="flex flex-wrap items-center gap-2"
              >
                <select
                  aria-label="Filter by direction"
                  value={direction}
                  onChange={(e) => {
                    setOffset(0);
                    setDirection(e.target.value);
                  }}
                  className="h-8 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 text-xs text-slate-200"
                >
                  <option value="">All Signals</option>
                  <option value="BUY">BUY Only</option>
                  <option value="SELL">SELL Only</option>
                </select>

                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    placeholder="Search ID or date…"
                    className="h-8 w-44 rounded-md border border-border-subtle bg-obsidian-900 pl-8 pr-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
                  />
                </div>

                <button
                  type="submit"
                  className="h-8 rounded-md bg-accent-purple px-3 text-xs font-semibold text-white hover:bg-accent-purple-hover"
                >
                  Filter
                </button>
              </form>
            </div>

            {sigError && (
              <div className="mt-3 flex items-center gap-2 rounded-md border border-signal-negative/40 bg-signal-negative/10 px-3 py-2 text-xs text-red-200">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {sigError}
              </div>
            )}

            {sigLoading ? (
              <div className="flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
                <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
                Loading signals…
              </div>
            ) : signalsPage?.items?.length ? (
              <>
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border-subtle text-[11px] font-medium text-slate-400">
                        <th className="py-2.5 pr-3">Signal ID</th>
                        <th className="px-2 py-2.5">Signal Time (UTC)</th>
                        <th className="px-2 py-2.5">Direction</th>
                        <th className="px-2 py-2.5 text-right">Entry Price (USD · Close)</th>
                        <th className="px-2 py-2.5 text-right">Stop Loss (USD)</th>
                        <th className="px-2 py-2.5 text-right">Targets T1 / T2 / T3 (USD)</th>
                        <th className="px-2 py-2.5">Trends (15m / 1H / 4H)</th>
                        <th className="py-2.5 pl-2 text-right">Inspect</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/60">
                      {signalsPage.items.map((sig) => (
                        <tr
                          key={sig.signal_id}
                          className={
                            selectedId === sig.signal_id
                              ? 'bg-accent-purple/10'
                              : 'hover:bg-obsidian-900/50'
                          }
                        >
                          <td className="quant-mono py-2.5 pr-3 font-semibold text-accent-cyan-bright">
                            {sig.signal_id}
                          </td>
                          <td className="quant-mono px-2 py-2.5 text-slate-300">
                            {fmtUtc(sig.timestamp_utc)}
                          </td>
                          <td className="px-2 py-2.5">
                            <span
                              className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${
                                sig.direction === 'BUY'
                                  ? 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300'
                                  : 'border-signal-negative/40 bg-signal-negative/15 text-red-300'
                              }`}
                            >
                              {sig.direction}
                            </span>
                          </td>
                          <td className="quant-mono px-2 py-2.5 text-right text-slate-100">
                            {fmtUsd(sig.entry)}
                          </td>
                          <td className="quant-mono px-2 py-2.5 text-right text-red-300">
                            {fmtUsd(sig.stop_loss)}
                          </td>
                          <td className="quant-mono px-2 py-2.5 text-right text-emerald-300">
                            {fmtUsd(sig.t1)} / {fmtUsd(sig.t2)} / {fmtUsd(sig.t3)}
                          </td>
                          <td className="px-2 py-2.5 text-slate-300">
                            {sig.trend_15m} · {sig.trend_1h} · {sig.trend_4h}
                          </td>
                          <td className="py-2.5 pl-2 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                setSelectedId((prev) =>
                                  prev === sig.signal_id ? null : sig.signal_id,
                                )
                              }
                              className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                                selectedId === sig.signal_id
                                  ? 'border-accent-purple bg-accent-purple/20 text-purple-100'
                                  : 'border-border-subtle bg-obsidian-900 text-slate-200 hover:border-accent-cyan/50 hover:text-accent-cyan-bright'
                              }`}
                            >
                              <Eye className="h-3 w-3" />
                              {selectedId === sig.signal_id ? 'Viewing' : 'Inspect'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Pagination + Link to Advanced Lookup */}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle/70 pt-3 text-xs text-slate-400">
                  <span>
                    Showing {offset + 1}–{Math.min(offset + limit, signalsPage.total)} of{' '}
                    {signalsPage.total.toLocaleString()} signals
                  </span>

                  <div className="flex items-center gap-3">
                    <Link
                      to="/signal-inspector"
                      className="inline-flex items-center gap-1 text-accent-cyan-bright hover:underline"
                    >
                      Exact timestamp lookup
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={offset === 0}
                        onClick={() => setOffset((o) => Math.max(0, o - limit))}
                        className="inline-flex h-7 items-center gap-1 rounded border border-border-subtle bg-obsidian-900 px-2.5 text-slate-200 disabled:opacity-40"
                      >
                        <ChevronLeft className="h-3.5 w-3.5" />
                        Prev
                      </button>
                      <button
                        type="button"
                        disabled={offset + limit >= signalsPage.total}
                        onClick={() => setOffset((o) => o + limit)}
                        className="inline-flex h-7 items-center gap-1 rounded border border-border-subtle bg-obsidian-900 px-2.5 text-slate-200 disabled:opacity-40"
                      >
                        Next
                        <ChevronRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <div className="mt-4 rounded-md border border-border-subtle bg-obsidian-950/60 p-6 text-center text-xs text-slate-400">
                No signals matched your current filter.
              </div>
            )}

            {/* Selected Signal Snapshot Drawer */}
            {selectedId && (
              <div className="mt-4 rounded-lg border border-accent-purple/35 bg-obsidian-950/90 p-4 text-xs">
                <div className="flex items-center justify-between border-b border-border-subtle pb-2.5">
                  <div>
                    <span className="font-semibold text-slate-100">
                      Historical Signal Details · {selectedId}
                    </span>
                    {ctxData?.signal?.timestamp_utc && (
                      <span className="quant-mono ml-2 text-[11px] text-slate-400">
                        Candle: {fmtUtc(ctxData.signal.timestamp_utc)}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    aria-label="Close signal details"
                    onClick={() => setSelectedId(null)}
                    className="rounded p-1 text-slate-400 hover:text-slate-100"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                {ctxLoading ? (
                  <div className="flex items-center gap-2 py-5 text-slate-400">
                    <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
                    Loading signal indicators and market condition…
                  </div>
                ) : ctxError ? (
                  <div className="mt-3 flex items-center gap-2 rounded-md border border-signal-negative/40 bg-signal-negative/10 px-3 py-2 text-xs text-red-200">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {ctxError}
                  </div>
                ) : ctxData ? (
                  <div className="mt-3 space-y-3">
                    {ctxData.signal && (
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-md border border-border-subtle/70 bg-obsidian-900/70 px-3 py-2 quant-mono text-[11px]">
                        <span
                          className={`rounded border px-1.5 py-0.5 font-sans text-[10px] font-semibold ${
                            ctxData.signal.direction === 'BUY'
                              ? 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300'
                              : 'border-signal-negative/40 bg-signal-negative/15 text-red-300'
                          }`}
                        >
                          {ctxData.signal.direction}
                        </span>
                        <span className="text-slate-200">
                          Entry: {fmtUsd(ctxData.signal.entry)}
                        </span>
                        <span className="text-red-300">
                          SL: {fmtUsd(ctxData.signal.stop_loss)}
                        </span>
                        <span className="text-emerald-300">
                          T1: {fmtUsd(ctxData.signal.t1)} · T2: {fmtUsd(ctxData.signal.t2)} · T3:{' '}
                          {fmtUsd(ctxData.signal.t3)}
                        </span>
                      </div>
                    )}
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div>
                        <div className="quant-label">Indicators at Signal Candle</div>
                        <div className="quant-mono mt-1.5 space-y-1 text-slate-300">
                          <div>RSI (14): {fmtNum(ctxData.indicators?.rsi_14, 1)}</div>
                          <div>MACD: {ctxData.indicators?.macd_status || '—'}</div>
                          <div>ATR (14): {fmtUsd(ctxData.indicators?.atr_14)}</div>
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Market Condition at Signal Candle</div>
                        <div className="mt-1.5 space-y-1 text-slate-300">
                          {ctxData.associated_market_regime?.available ? (
                            <>
                              <div className="font-medium text-slate-100">
                                {ctxData.associated_market_regime.label}
                              </div>
                              <div className="text-slate-400">
                                Trend: {ctxData.associated_market_regime.trend_classification} ·
                                Volatility:{' '}
                                {ctxData.associated_market_regime.volatility_classification}
                              </div>
                              <div className="quant-mono text-[11px] text-slate-400">
                                Regime candle:{' '}
                                {fmtUtc(ctxData.associated_market_regime.candle_time_utc)}
                              </div>
                            </>
                          ) : (
                            <div className="text-slate-400">Regime unavailable at this candle</div>
                          )}
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Data Source &amp; Parity</div>
                        <div className="mt-1.5 space-y-1 text-slate-400">
                          <div>
                            Source: {ctxData.data_source} ({ctxData.timeframe} Static Historical)
                          </div>
                          <div>TradingView Parity: {ctxData.signal?.verification_status}</div>
                          <Link
                            to="/journal"
                            className="inline-flex items-center gap-1 pt-1 font-medium text-accent-cyan-bright hover:underline"
                          >
                            Log note in Research Journal
                            <ArrowRight className="h-3 w-3" />
                          </Link>
                        </div>
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
