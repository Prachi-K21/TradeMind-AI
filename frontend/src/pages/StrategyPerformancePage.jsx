import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  DollarSign,
  Info,
  Loader2,
  Scale,
  TrendingDown,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import { fetchResearchPerformance } from '../services/api';
import { fmtNum, fmtPct, fmtUsd } from '../utils/formatters';

export default function StrategyPerformancePage() {
  const [exitProfile, setExitProfile] = useState('scaled_33_33_34');
  const [costView, setCostView] = useState('baseline'); // 'baseline' | 'zero_cost'
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [data, setData] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchResearchPerformance({
      exitProfile,
      includeDiagnostics: false,
      includeRegimeAttribution: true,
      signal: controller.signal,
    })
      .then((res) => {
        setData(res);
        if (!res.zero_cost && costView === 'zero_cost') {
          setCostView('baseline');
        }
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setError(err?.message || 'Unable to load strategy performance data.');
        setLoading(false);
      });

    return () => controller.abort();
  }, [exitProfile]);

  const activeSuite =
    costView === 'zero_cost' && data?.zero_cost
      ? data.zero_cost
      : data?.baseline_cost_adjusted;

  const combined = activeSuite?.combined;
  const regimeRows =
    data?.b8_1_regime_attribution?.available
      ? data.b8_1_regime_attribution.full_history_descriptive?.combined || []
      : [];

  return (
    <div className="space-y-6">
      {/* Header & Simple Controls */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-100">
            Strategy Performance
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Historical SmartTrend results on Bitcoin (BTC-USD · 15m) with independent $10,000
            accounts for BUY-only, SELL-only, and Combined trades.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Exit strategy profile"
            value={exitProfile}
            onChange={(e) => setExitProfile(e.target.value)}
            className="h-9 rounded-md border border-border-subtle bg-obsidian-900 px-3 text-xs font-medium text-slate-200 focus:border-accent-purple focus:outline-none"
          >
            <option value="scaled_33_33_34">Scaled Exit (33% / 33% / 34%)</option>
            <option value="t1_full">Full Exit at Target 1</option>
            <option value="t2_full">Full Exit at Target 2</option>
          </select>

          <div className="inline-flex rounded-md border border-border-subtle bg-obsidian-950 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setCostView('baseline')}
              className={`rounded px-3 py-1.5 font-medium transition-colors ${
                costView === 'baseline'
                  ? 'bg-accent-purple text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              After Costs
            </button>
            <button
              type="button"
              disabled={!data?.zero_cost}
              onClick={() => setCostView('zero_cost')}
              title={data?.zero_cost ? 'Compare before fees and slippage' : 'Zero-cost report only stored for Scaled Exit'}
              className={`rounded px-3 py-1.5 font-medium transition-colors disabled:opacity-40 ${
                costView === 'zero_cost'
                  ? 'bg-accent-purple text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Before Costs
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-xs text-red-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
          <div>
            <div className="font-semibold text-red-100">Performance Data Unavailable</div>
            <p className="mt-0.5 text-red-200/90">{error}</p>
          </div>
        </div>
      )}

      {loading ? (
        <div className="quant-panel flex items-center justify-center gap-2 py-14 text-xs text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
          Loading strategy backtest results…
        </div>
      ) : activeSuite ? (
        <>
          {/* 4 Headline Metrics */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Combined Net Return"
              value={fmtPct(combined.net_return_pct)}
              subtext={`Net P&L: ${fmtUsd(combined.net_pnl_usd)} across ${combined.trades_executed} trades`}
              badge={costView === 'zero_cost' ? 'Before Fees & Slippage' : 'After Fees & Slippage'}
              badgeTone={combined.net_return_pct >= 0 ? 'positive' : 'negative'}
              icon={BarChart3}
              monoValue
            />
            <MetricCard
              label="Ending Account Equity"
              value={fmtUsd(combined.final_equity)}
              subtext={`Started at ${fmtUsd(combined.initial_capital)} (1× spot cap)`}
              badge={`Win Rate: ${fmtPct(combined.win_rate_pct, 1)}`}
              badgeTone="neutral"
              icon={DollarSign}
              monoValue
            />
            <MetricCard
              label="Profit Factor"
              value={fmtNum(combined.profit_factor, 2)}
              subtext={`Average trade: ${fmtNum(combined.average_r_multiple, 2)}R`}
              badge="1.0 = Breakeven"
              badgeTone="neutral"
              icon={Scale}
              monoValue
            />
            <MetricCard
              label="Maximum Drawdown"
              value={fmtPct(combined.max_drawdown_pct)}
              subtext={`Peak-to-trough drop: ${fmtUsd(combined.max_drawdown_usd)}`}
              badge="Full History"
              badgeTone="warning"
              icon={TrendingDown}
              monoValue
            />
          </div>

          {/* BUY vs. SELL vs. Combined Table */}
          <section className="quant-panel p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-100">
                  BUY vs. SELL Account Breakdown
                </h3>
                <p className="mt-0.5 text-xs text-slate-400">
                  Each row simulates a separate $10,000 account compounding only its own realized
                  trades.
                </p>
              </div>
              <span className="quant-mono text-[11px] text-slate-400">
                {activeSuite.first_ready_time_utc?.slice(0, 10)} →{' '}
                {activeSuite.last_bar_time_utc?.slice(0, 10)}
              </span>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[740px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] font-medium text-slate-400">
                    <th className="py-2.5 pr-3">Account</th>
                    <th className="px-2 py-2.5 text-right">Trades</th>
                    <th className="px-2 py-2.5 text-right">Win Rate</th>
                    <th className="px-2 py-2.5 text-right">Gross P&amp;L</th>
                    <th className="px-2 py-2.5 text-right">Fees &amp; Slippage</th>
                    <th className="px-2 py-2.5 text-right">Net P&amp;L</th>
                    <th className="px-2 py-2.5 text-right">Net Return</th>
                    <th className="px-2 py-2.5 text-right">Profit Factor</th>
                    <th className="py-2.5 pl-2 text-right">Max Drawdown</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {[
                    { name: 'BUY-Only Account', row: activeSuite.buy_only },
                    { name: 'SELL-Only Account', row: activeSuite.sell_only },
                    { name: 'Combined Account', row: activeSuite.combined },
                  ].map(({ name, row }) => {
                    const costs = Number(row.total_fees_usd || 0) + Number(row.total_slippage_usd || 0);
                    return (
                      <tr key={name}>
                        <td className="py-3 pr-3 font-medium text-slate-100">{name}</td>
                        <td className="quant-mono px-2 py-3 text-right text-slate-300">
                          {row.trades_executed}
                        </td>
                        <td className="quant-mono px-2 py-3 text-right text-slate-300">
                          {fmtPct(row.win_rate_pct, 1)}
                        </td>
                        <td className="quant-mono px-2 py-3 text-right text-slate-300">
                          {fmtUsd(row.gross_pnl_usd)}
                        </td>
                        <td className="quant-mono px-2 py-3 text-right text-amber-300">
                          {fmtUsd(costs)}
                        </td>
                        <td
                          className={`quant-mono px-2 py-3 text-right font-semibold ${
                            row.net_pnl_usd >= 0 ? 'text-signal-positive' : 'text-signal-negative'
                          }`}
                        >
                          {fmtUsd(row.net_pnl_usd)}
                        </td>
                        <td
                          className={`quant-mono px-2 py-3 text-right font-semibold ${
                            row.net_return_pct >= 0
                              ? 'text-signal-positive'
                              : 'text-signal-negative'
                          }`}
                        >
                          {fmtPct(row.net_return_pct)}
                        </td>
                        <td className="quant-mono px-2 py-3 text-right text-slate-200">
                          {fmtNum(row.profit_factor, 2)}
                        </td>
                        <td className="quant-mono py-3 pl-2 text-right text-slate-300">
                          {fmtPct(row.max_drawdown_pct)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {data?.zero_cost_availability_note && (
              <p className="mt-3 text-[11px] text-slate-400">{data.zero_cost_availability_note}</p>
            )}
          </section>

          {/* Performance by Market Condition */}
          {regimeRows.length > 0 && (
            <section className="quant-panel p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-100">
                    Historical Performance by Market Condition
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Shows where combined strategy trades occurred across detected Bitcoin market
                    conditions (descriptive full-history view).
                  </p>
                </div>
                <Link
                  to="/market-regimes"
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent-cyan-bright hover:underline"
                >
                  Inspect regime model
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-subtle text-[11px] font-medium text-slate-400">
                      <th className="py-2.5 pr-3">Market Condition</th>
                      <th className="px-2 py-2.5 text-right">Trades</th>
                      <th className="px-2 py-2.5 text-right">Win Rate</th>
                      <th className="px-2 py-2.5 text-right">Net P&amp;L</th>
                      <th className="px-2 py-2.5 text-right">Profit Factor</th>
                      <th className="py-2.5 pl-2 text-right">Avg R</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/60">
                    {regimeRows.map((r) => (
                      <tr key={r.cluster_id}>
                        <td className="py-2.5 pr-3 font-medium text-slate-200">{r.label}</td>
                        <td className="quant-mono px-2 py-2.5 text-right text-slate-300">
                          {r.trade_count}
                        </td>
                        <td className="quant-mono px-2 py-2.5 text-right text-slate-300">
                          {fmtPct(r.win_rate_pct, 1)}
                        </td>
                        <td
                          className={`quant-mono px-2 py-2.5 text-right font-semibold ${
                            r.net_pnl_usd >= 0 ? 'text-signal-positive' : 'text-signal-negative'
                          }`}
                        >
                          {fmtUsd(r.net_pnl_usd)}
                        </td>
                        <td className="quant-mono px-2 py-2.5 text-right text-slate-200">
                          {fmtNum(r.profit_factor, 2)}
                        </td>
                        <td className="quant-mono py-2.5 pl-2 text-right text-slate-300">
                          {fmtNum(r.average_r_multiple, 2)}R
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* Clean Callout to Advanced Diagnostics */}
          <section className="quant-panel flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent-cyan-bright" />
              <div className="text-xs">
                <div className="font-semibold text-slate-100">
                  Need monthly returns, fee sensitivity, or outlier diagnostics?
                </div>
                <p className="mt-0.5 text-slate-400">
                  All detailed robustness tests, chronological stability windows, and cost stress
                  tests are available inside Advanced Research.
                </p>
              </div>
            </div>
            <Link
              to="/diagnostics"
              className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3.5 py-2 text-xs font-medium text-slate-100 transition-colors hover:border-accent-purple/60"
            >
              Open Diagnostics Lab
              <ArrowRight className="h-3.5 w-3.5 text-accent-cyan-bright" />
            </Link>
          </section>
        </>
      ) : null}
    </div>
  );
}
