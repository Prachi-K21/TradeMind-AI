import { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  BarChart3,
  Calendar,
  Database,
  DollarSign,
  Layers,
  Loader2,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import { fetchAllStrategyDiagnostics } from '../services/api';
import { fmtNum, fmtUsd } from '../utils/formatters';

const EXIT_PROFILES = [
  { id: 'scaled_33_33_34', label: 'Scaled 33/33/34 (B5 Authoritative Baseline)' },
  { id: 't1_full', label: 'T1 Full Exit (1R)' },
  { id: 't2_full', label: 'T2 Full Exit (2R)' },
];

const ACCOUNT_TABS = [
  { id: 'combined', label: 'Combined ($10k)' },
  { id: 'buy', label: 'BUY-Only ($10k)' },
  { id: 'sell', label: 'SELL-Only ($10k)' },
];

function fmtPct(val, showPlus = false) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const n = Number(val);
  return `${showPlus && n > 0 ? '+' : ''}${n.toFixed(2)}%`;
}

function DarkTooltip({ active, payload, label, suffix = '' }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-border-subtle bg-obsidian-900 px-3 py-2 text-xs shadow-subtle">
      <div className="quant-mono border-b border-border-subtle pb-1 font-semibold text-slate-200">
        {label}
      </div>
      <div className="mt-1.5 space-y-1">
        {payload.map((entry) => (
          <div key={entry.dataKey || entry.name} className="flex items-center justify-between gap-4">
            <span className="text-slate-400">{entry.name}</span>
            <span className="quant-mono font-medium text-slate-100">
              {typeof entry.value === 'number'
                ? `${entry.value.toLocaleString('en-US', { maximumFractionDigits: 2 })}${suffix}`
                : entry.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function StrategyDiagnosticsPage() {
  const [exitProfile, setExitProfile] = useState('scaled_33_33_34');
  const [selectedAccount, setSelectedAccount] = useState('combined');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);
  const [data, setData] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setErrorMsg(null);

    fetchAllStrategyDiagnostics({ exitProfile, signal: controller.signal })
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setErrorMsg(err?.message || 'Failed to load diagnostics from FastAPI backend.');
        setData(null);
        setLoading(false);
      });

    return () => controller.abort();
  }, [exitProfile, reloadTick]);

  const provenance = data?.overview?.source_provenance;
  const accounts = data?.overview?.accounts;
  const activeAcct = accounts?.[selectedAccount];
  const combinedAcct = accounts?.combined;
  const buyAcct = accounts?.buy;
  const sellAcct = accounts?.sell;

  const monthlyBucket = data?.monthly?.[selectedAccount];
  const costScenarios = data?.costSensitivity?.scenarios || [];
  const costAttr = data?.costSensitivity?.cost_drag_attribution;
  const regimes = data?.marketRegimes;
  const concentration = data?.tradeConcentration?.[selectedAccount];
  const stability = data?.stability;

  const isEmpty = !loading && !errorMsg && (!combinedAcct || combinedAcct.total_trades === 0);

  return (
    <div className="space-y-6">
      {/* Header & Profile Selector */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accent-purple">
              Module B7
            </span>
            <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-signal-warning">
              Research Diagnostics · Not Live Trading
            </span>
            <span className="rounded border border-border-subtle bg-obsidian-900 px-2 py-0.5 text-[11px] font-medium text-slate-300">
              TV Parity: UNVERIFIED
            </span>
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
            Strategy Robustness &amp; Performance Diagnostics Lab
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">
            Empirical diagnostics on TradeMind SmartTrend v1.2 using authoritative Module B5
            independent-account accounting. Quantifies directional losses, execution cost drag,
            causal market regime behavior, outlier sensitivity, and chronological stability without
            parameter optimization.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select backtest exit profile"
            value={exitProfile}
            onChange={(e) => setExitProfile(e.target.value)}
            className="h-9 rounded-md border border-border-subtle bg-obsidian-900 px-3 text-xs font-medium text-slate-100 focus:border-accent-purple focus:outline-none"
          >
            {EXIT_PROFILES.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setReloadTick((t) => t + 1)}
            disabled={loading}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3 text-xs font-medium text-slate-200 transition-colors hover:border-accent-cyan/50 hover:text-white disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Loading State */}
      {loading && (
        <div className="quant-panel flex flex-col items-center justify-center gap-3 py-16 text-sm text-slate-300">
          <Loader2 className="h-6 w-6 animate-spin text-accent-purple" />
          <span>Running Module B7 diagnostics against authoritative B5 engine…</span>
        </div>
      )}

      {/* Error State */}
      {!loading && errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-sm text-red-200"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-signal-negative" />
          <div>
            <div className="font-semibold text-red-100">Diagnostics Backend Error</div>
            <p className="mt-0.5 text-xs text-red-200/90">{errorMsg}</p>
          </div>
        </div>
      )}

      {/* Empty State */}
      {isEmpty && (
        <div className="quant-panel p-10 text-center">
          <Database className="mx-auto h-7 w-7 text-slate-500" />
          <h2 className="mt-3 text-sm font-semibold text-slate-200">
            No Executed Historical Trades Available
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            The backend returned 0 closed trades for this dataset and profile. Ensure Module B1
            Coinbase 15m OHLCV data is populated.
          </p>
        </div>
      )}

      {/* Main Diagnostics Body */}
      {!loading && !errorMsg && !isEmpty && data && (
        <div className="space-y-6">
          {/* 1. Overall Performance Summary (Authoritative B5 Baseline) */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                1. Overall Performance Summary — Authoritative B5 Baseline ({exitProfile})
              </h2>
              <span className="quant-mono text-xs text-slate-400">
                {provenance?.source_label} · {provenance?.first_ready_time_utc?.slice(0, 10)} →{' '}
                {provenance?.last_bar_time_utc?.slice(0, 10)}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Combined Net Return"
                value={fmtPct(combinedAcct.net_return_pct)}
                subtext={`Final equity ${fmtUsd(combinedAcct.final_equity)} from $10,000.00 (${combinedAcct.total_trades} trades)`}
                badge={combinedAcct.net_return_pct < 0 ? 'Unprofitable' : 'Positive'}
                badgeTone={combinedAcct.net_return_pct < 0 ? 'negative' : 'positive'}
                icon={TrendingDown}
                monoValue
              />
              <MetricCard
                label="Profit Factor & Avg R"
                value={`${fmtNum(combinedAcct.profit_factor, 4)} · ${fmtNum(combinedAcct.average_r_multiple, 4)}R`}
                subtext={`Gross Avg R: ${fmtNum(combinedAcct.gross_average_r_multiple, 4)}R · Win Rate: ${fmtPct(combinedAcct.win_rate_pct)}`}
                badge="Net vs Gross"
                badgeTone="warning"
                icon={Activity}
                monoValue
              />
              <MetricCard
                label="Combined Max Drawdown"
                value={fmtPct(combinedAcct.max_drawdown_pct)}
                subtext={`Peak-to-trough: ${fmtUsd(combinedAcct.max_drawdown_usd)} · Max consec losses: ${combinedAcct.max_consecutive_losses}`}
                badge="Peak-to-Trough"
                badgeTone="negative"
                icon={AlertTriangle}
                monoValue
              />
              <MetricCard
                label="Total Trading Costs"
                value={fmtUsd(combinedAcct.total_fees_usd + combinedAcct.total_slippage_usd)}
                subtext={`Fees ${fmtUsd(combinedAcct.total_fees_usd)} + Slippage ${fmtUsd(combinedAcct.total_slippage_usd)} vs Gross ${fmtUsd(combinedAcct.gross_pnl_usd)}`}
                badge={`Cap-bound ${combinedAcct.cap_bound_trades}/${combinedAcct.total_trades}`}
                badgeTone="cyan"
                icon={DollarSign}
                monoValue
              />
            </div>
          </section>

          {/* 2. BUY vs SELL Independent Account Comparison */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  2. BUY vs. SELL Independent Account Comparison
                </h2>
                <p className="text-xs text-slate-400">
                  Each column is a genuinely independent $10,000.00 compounded account (Module B5
                  accounting; BUY + SELL net P&amp;L do not linearly sum to Combined).
                </p>
              </div>
              <span className="quant-mono rounded border border-border-subtle bg-obsidian-900 px-2.5 py-1 text-[11px] text-accent-cyan-bright">
                Strict 1.0x Fee-Reserved Spot Cap
              </span>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-4">Metric</th>
                    <th className="px-3 py-2 text-right text-signal-positive">BUY-Only ($10k)</th>
                    <th className="px-3 py-2 text-right text-signal-negative">SELL-Only ($10k)</th>
                    <th className="py-2 pl-3 text-right text-slate-200">Combined ($10k)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {[
                    ['Total Trades', buyAcct.total_trades, sellAcct.total_trades, combinedAcct.total_trades],
                    [
                      'Winning / Losing Trades',
                      `${buyAcct.winning_trades} / ${buyAcct.losing_trades}`,
                      `${sellAcct.winning_trades} / ${sellAcct.losing_trades}`,
                      `${combinedAcct.winning_trades} / ${combinedAcct.losing_trades}`,
                    ],
                    ['Win Rate', fmtPct(buyAcct.win_rate_pct), fmtPct(sellAcct.win_rate_pct), fmtPct(combinedAcct.win_rate_pct)],
                    ['Final Equity', fmtUsd(buyAcct.final_equity), fmtUsd(sellAcct.final_equity), fmtUsd(combinedAcct.final_equity)],
                    ['Net Return', fmtPct(buyAcct.net_return_pct), fmtPct(sellAcct.net_return_pct), fmtPct(combinedAcct.net_return_pct)],
                    ['Gross P&L (Before Costs)', fmtUsd(buyAcct.gross_pnl_usd), fmtUsd(sellAcct.gross_pnl_usd), fmtUsd(combinedAcct.gross_pnl_usd)],
                    [
                      'Fees / Slippage',
                      `${fmtUsd(buyAcct.total_fees_usd)} / ${fmtUsd(buyAcct.total_slippage_usd)}`,
                      `${fmtUsd(sellAcct.total_fees_usd)} / ${fmtUsd(sellAcct.total_slippage_usd)}`,
                      `${fmtUsd(combinedAcct.total_fees_usd)} / ${fmtUsd(combinedAcct.total_slippage_usd)}`,
                    ],
                    ['Profit Factor', fmtNum(buyAcct.profit_factor, 4), fmtNum(sellAcct.profit_factor, 4), fmtNum(combinedAcct.profit_factor, 4)],
                    ['Average Net R / Gross R', `${fmtNum(buyAcct.average_r_multiple, 4)} / ${fmtNum(buyAcct.gross_average_r_multiple, 4)}`, `${fmtNum(sellAcct.average_r_multiple, 4)} / ${fmtNum(sellAcct.gross_average_r_multiple, 4)}`, `${fmtNum(combinedAcct.average_r_multiple, 4)} / ${fmtNum(combinedAcct.gross_average_r_multiple, 4)}`],
                    ['Max Drawdown (% / $)', `${fmtPct(buyAcct.max_drawdown_pct)} (${fmtUsd(buyAcct.max_drawdown_usd)})`, `${fmtPct(sellAcct.max_drawdown_pct)} (${fmtUsd(sellAcct.max_drawdown_usd)})`, `${fmtPct(combinedAcct.max_drawdown_pct)} (${fmtUsd(combinedAcct.max_drawdown_usd)})`],
                    ['Average Win / Average Loss', `${fmtUsd(buyAcct.average_win_usd)} / ${fmtUsd(buyAcct.average_loss_usd)}`, `${fmtUsd(sellAcct.average_win_usd)} / ${fmtUsd(sellAcct.average_loss_usd)}`, `${fmtUsd(combinedAcct.average_win_usd)} / ${fmtUsd(combinedAcct.average_loss_usd)}`],
                    ['Largest Win / Largest Loss', `${fmtUsd(buyAcct.largest_win_usd)} / ${fmtUsd(buyAcct.largest_loss_usd)}`, `${fmtUsd(sellAcct.largest_win_usd)} / ${fmtUsd(sellAcct.largest_loss_usd)}`, `${fmtUsd(combinedAcct.largest_win_usd)} / ${fmtUsd(combinedAcct.largest_loss_usd)}`],
                    ['Max Consecutive Wins / Losses', `${buyAcct.max_consecutive_wins} / ${buyAcct.max_consecutive_losses}`, `${sellAcct.max_consecutive_wins} / ${sellAcct.max_consecutive_losses}`, `${combinedAcct.max_consecutive_wins} / ${combinedAcct.max_consecutive_losses}`],
                    ['Configured vs. Median Actual Risk', `${fmtPct(buyAcct.configured_risk_per_trade_pct)} / ${fmtPct(buyAcct.median_actual_risk_pct)}`, `${fmtPct(sellAcct.configured_risk_per_trade_pct)} / ${fmtPct(sellAcct.median_actual_risk_pct)}`, `${fmtPct(combinedAcct.configured_risk_per_trade_pct)} / ${fmtPct(combinedAcct.median_actual_risk_pct)}`],
                  ].map(([label, bVal, sVal, cVal]) => (
                    <tr key={label}>
                      <td className="py-2 pr-4 font-medium text-slate-300">{label}</td>
                      <td className="quant-mono px-3 py-2 text-right text-slate-200">{bVal}</td>
                      <td className="quant-mono px-3 py-2 text-right text-slate-200">{sVal}</td>
                      <td className="quant-mono py-2 pl-3 text-right font-semibold text-slate-100">
                        {cVal}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Account Scope Switcher for Charts & Concentration */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border-subtle bg-obsidian-900/70 px-4 py-2.5">
            <span className="text-xs font-medium text-slate-300">
              Inspect Charts, Calendar Returns &amp; Outliers for Independent Account:
            </span>
            <div className="inline-flex rounded-md border border-border-subtle bg-obsidian-950 p-0.5 text-xs">
              {ACCOUNT_TABS.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSelectedAccount(tab.id)}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    selectedAccount === tab.id
                      ? 'bg-accent-purple text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {/* 3. Monthly Returns Chart & Yearly Breakdown */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Calendar className="h-4 w-4 text-accent-cyan-bright" />
                  <h2 className="text-sm font-semibold text-slate-100">
                    3. Monthly &amp; Yearly Performance ({selectedAccount.toUpperCase()})
                  </h2>
                </div>
                <p className="mt-0.5 text-xs text-slate-400">
                  Includes every calendar month across the evaluated period (zero-trade months are
                  preserved, never omitted).
                </p>
              </div>
              {monthlyBucket?.summary && (
                <div className="quant-mono flex flex-wrap gap-2 text-[11px]">
                  <span className="rounded border border-border-subtle bg-obsidian-900 px-2 py-1 text-slate-300">
                    Best: {monthlyBucket.summary.best_month?.period || '—'} (
                    {fmtPct(monthlyBucket.summary.best_month?.return_pct, true)})
                  </span>
                  <span className="rounded border border-signal-negative/30 bg-signal-negative/10 px-2 py-1 text-red-300">
                    Worst: {monthlyBucket.summary.worst_month?.period || '—'} (
                    {fmtPct(monthlyBucket.summary.worst_month?.return_pct)})
                  </span>
                  <span className="rounded border border-signal-warning/30 bg-signal-warning/10 px-2 py-1 text-amber-300">
                    Max Consec Neg Months: {monthlyBucket.summary.max_consecutive_negative_months}
                  </span>
                </div>
              )}
            </div>

            <div className="mt-4 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthlyBucket?.monthly || []} margin={{ top: 10, right: 12, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 10 }} interval="preserveStartEnd" />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                  <Tooltip content={<DarkTooltip suffix="%" />} />
                  <ReferenceLine y={0} stroke="#475569" />
                  <Bar dataKey="return_pct" name="Monthly Return" radius={[3, 3, 0, 0]}>
                    {(monthlyBucket?.monthly || []).map((row) => (
                      <Cell
                        key={row.period}
                        fill={
                          row.trade_count === 0
                            ? '#475569'
                            : row.return_pct >= 0
                              ? '#10b981'
                              : '#ef4444'
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Yearly Summary Table */}
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Year</th>
                    <th className="px-2 py-2 text-right">Months</th>
                    <th className="px-2 py-2 text-right">Trades (B/S)</th>
                    <th className="px-2 py-2 text-right">Win Rate</th>
                    <th className="px-2 py-2 text-right">Start → End Equity</th>
                    <th className="px-2 py-2 text-right">Net P&amp;L</th>
                    <th className="px-2 py-2 text-right">Return</th>
                    <th className="py-2 pl-2 text-right">Profit Factor</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {(monthlyBucket?.yearly || []).map((yr) => (
                    <tr key={yr.year}>
                      <td className="quant-mono py-2 pr-3 font-semibold text-slate-100">{yr.year}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{yr.months_covered}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">
                        {yr.trade_count} ({yr.buy_trades}/{yr.sell_trades})
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtPct(yr.win_rate_pct)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">
                        {fmtUsd(yr.start_equity)} → {fmtUsd(yr.end_equity)}
                      </td>
                      <td className={`quant-mono px-2 py-2 text-right ${yr.net_pnl_usd < 0 ? 'text-signal-negative' : 'text-signal-positive'}`}>
                        {fmtUsd(yr.net_pnl_usd)}
                      </td>
                      <td className={`quant-mono px-2 py-2 text-right font-semibold ${yr.return_pct < 0 ? 'text-signal-negative' : 'text-signal-positive'}`}>
                        {fmtPct(yr.return_pct, true)}
                      </td>
                      <td className="quant-mono py-2 pl-2 text-right text-slate-200">{fmtNum(yr.profit_factor, 4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 4. Equity & Drawdown Visualization */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="quant-panel p-5">
              <h2 className="text-sm font-semibold text-slate-100">
                4A. Compounded Equity Curve ({selectedAccount.toUpperCase()})
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Independent $10,000.00 starting capital across chronological closed trades.
              </p>
              <div className="mt-4 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={activeAcct?.equity_drawdown_curve || []} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="trade_index" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `$${v}`} />
                    <Tooltip content={<DarkTooltip />} />
                    <ReferenceLine y={10000} stroke="#475569" strokeDasharray="4 4" />
                    <Area
                      type="monotone"
                      dataKey="equity"
                      name="Account Equity ($)"
                      stroke="#8b5cf6"
                      fill="#8b5cf6"
                      fillOpacity={0.18}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="quant-panel p-5">
              <h2 className="text-sm font-semibold text-slate-100">
                4B. Peak-to-Trough Drawdown % ({selectedAccount.toUpperCase()})
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Max drawdown: {fmtPct(activeAcct?.max_drawdown_pct)} ({fmtUsd(activeAcct?.max_drawdown_usd)}).
              </p>
              <div className="mt-4 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={(activeAcct?.equity_drawdown_curve || []).map((p) => ({
                      ...p,
                      neg_dd_pct: -p.drawdown_pct,
                    }))}
                    margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="trade_index" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                    <Tooltip content={<DarkTooltip suffix="%" />} />
                    <ReferenceLine y={0} stroke="#475569" />
                    <Area
                      type="monotone"
                      dataKey="neg_dd_pct"
                      name="Drawdown"
                      stroke="#ef4444"
                      fill="#ef4444"
                      fillOpacity={0.22}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* 5. Trading Cost Sensitivity */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-accent-cyan-bright" />
                  <h2 className="text-sm font-semibold text-slate-100">
                    5. Trading Cost Sensitivity (Identical Signals &amp; Risk Rules)
                  </h2>
                </div>
                <p className="mt-0.5 text-xs text-slate-400">
                  Separately isolates fee drag and slippage drag relative to the Zero-Cost Baseline
                  and Authoritative B5 Baseline.
                </p>
              </div>
              {costAttr && (
                <div className="quant-mono flex flex-wrap gap-2 text-[11px]">
                  <span className="rounded border border-border-subtle bg-obsidian-900 px-2.5 py-1 text-slate-300">
                    Fees Share: {fmtPct(costAttr.b5_fee_share_of_costs_pct)}
                  </span>
                  <span className="rounded border border-border-subtle bg-obsidian-900 px-2.5 py-1 text-slate-300">
                    Slippage Share: {fmtPct(costAttr.b5_slippage_share_of_costs_pct)}
                  </span>
                  <span className="rounded border border-signal-negative/30 bg-signal-negative/10 px-2.5 py-1 text-red-300">
                    Total Cost Drag: {fmtPct(costAttr.combined_total_cost_drag_pp)}
                  </span>
                </div>
              )}
            </div>

            <div className="mt-4 h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={costScenarios.map((s) => ({
                    name: s.id.replace(/_/g, ' '),
                    Combined: s.combined.net_return_pct,
                    BUY: s.buy.net_return_pct,
                    SELL: s.sell.net_return_pct,
                  }))}
                  margin={{ top: 10, right: 12, left: 0, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                  <Tooltip content={<DarkTooltip suffix="%" />} />
                  <ReferenceLine y={0} stroke="#475569" />
                  <Bar dataKey="Combined" fill="#8b5cf6" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="BUY" fill="#10b981" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="SELL" fill="#ef4444" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Scenario</th>
                    <th className="px-2 py-2 text-right">Fee / Slip</th>
                    <th className="px-2 py-2 text-right">Combined Return</th>
                    <th className="px-2 py-2 text-right">Combined PF</th>
                    <th className="px-2 py-2 text-right">Max DD</th>
                    <th className="px-2 py-2 text-right">Total Fees / Slip</th>
                    <th className="px-2 py-2 text-right">BUY Return</th>
                    <th className="py-2 pl-2 text-right">SELL Return</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {costScenarios.map((sc) => (
                    <tr
                      key={sc.id}
                      className={sc.id === 'b5_baseline' ? 'bg-accent-purple/10' : undefined}
                    >
                      <td className="py-2.5 pr-3">
                        <div className="font-medium text-slate-100">{sc.label}</div>
                        <div className="text-[11px] text-slate-400">{sc.description}</div>
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right text-slate-300">
                        {(sc.fee_rate_per_side * 100).toFixed(2)}% / {sc.slippage_bps}+{sc.sl_extra_slippage_bps}bps
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right font-semibold text-signal-negative">
                        {fmtPct(sc.combined.net_return_pct)}
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right text-slate-200">
                        {fmtNum(sc.combined.profit_factor, 4)}
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right text-slate-300">
                        {fmtPct(sc.combined.max_drawdown_pct)}
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right text-slate-300">
                        {fmtUsd(sc.combined.total_fees_usd)} / {fmtUsd(sc.combined.total_slippage_usd)}
                      </td>
                      <td className="quant-mono px-2 py-2.5 text-right text-slate-200">
                        {fmtPct(sc.buy.net_return_pct)}
                      </td>
                      <td className="quant-mono py-2.5 pl-2 text-right text-slate-200">
                        {fmtPct(sc.sell.net_return_pct)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 6. Causal Market Regime Performance */}
          <section className="quant-panel p-5">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-accent-cyan-bright" />
              <h2 className="text-sm font-semibold text-slate-100">
                6. Causal Market Regime Performance (Zero Lookahead)
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {regimes?.methodology?.trend_classification}{' '}
              {regimes?.methodology?.volatility_classification}
            </p>

            <div className="mt-4 grid grid-cols-1 gap-6 xl:grid-cols-2">
              {[
                { title: 'Trend Regimes (Causal 4H/1H + 7d ER)', rows: regimes?.trend_regimes || [] },
                { title: 'Volatility Regimes (Causal 30d Rolling ATR% Median)', rows: regimes?.volatility_regimes || [] },
              ].map((group) => (
                <div key={group.title} className="overflow-x-auto rounded-md border border-border-subtle bg-obsidian-900/50 p-3.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    {group.title}
                  </h3>
                  <table className="mt-3 w-full min-w-[460px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="py-1.5 pr-2">Regime</th>
                        <th className="px-2 py-1.5 text-right">Time %</th>
                        <th className="px-2 py-1.5 text-right">Trades</th>
                        <th className="px-2 py-1.5 text-right">Win %</th>
                        <th className="px-2 py-1.5 text-right">Gross P&amp;L</th>
                        <th className="px-2 py-1.5 text-right">Net P&amp;L</th>
                        <th className="px-2 py-1.5 text-right">PF</th>
                        <th className="py-1.5 pl-2 text-right">Avg R</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/60">
                      {group.rows.map((r) => (
                        <tr key={r.regime}>
                          <td className="py-2 pr-2 font-medium text-slate-200">{r.regime}</td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-400">
                            {fmtPct(r.pct_of_evaluated_bars)}
                          </td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-200">
                            {r.trade_count}
                          </td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-300">
                            {fmtPct(r.win_rate_pct)}
                          </td>
                          <td className={`quant-mono px-2 py-2 text-right ${r.gross_pnl_usd >= 0 ? 'text-signal-positive' : 'text-signal-negative'}`}>
                            {fmtUsd(r.gross_pnl_usd)}
                          </td>
                          <td className={`quant-mono px-2 py-2 text-right font-semibold ${r.net_pnl_usd >= 0 ? 'text-signal-positive' : 'text-signal-negative'}`}>
                            {fmtUsd(r.net_pnl_usd)}
                          </td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-200">
                            {fmtNum(r.profit_factor, 4)}
                          </td>
                          <td className="quant-mono py-2 pl-2 text-right text-slate-300">
                            {fmtNum(r.average_r_multiple, 4)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          </section>

          {/* 7. Trade Concentration & Outlier Analysis */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  7. Trade Concentration &amp; Outlier Analysis ({selectedAccount.toUpperCase()})
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {concentration?.concentration_metrics?.assessment}
                </p>
              </div>
              <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                Outlier Removals = Diagnostic Only
              </span>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
              {[
                { title: 'Top 5 Winning Trades', rows: concentration?.top_winning_trades || [], pos: true },
                { title: 'Top 5 Largest Losing Trades', rows: concentration?.largest_losing_trades || [], pos: false },
              ].map((tbl) => (
                <div key={tbl.title} className="overflow-x-auto rounded-md border border-border-subtle bg-obsidian-900/50 p-3.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    {tbl.title}
                  </h3>
                  <table className="mt-2.5 w-full min-w-[420px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                        <th className="py-1.5 pr-2">Setup / Dir</th>
                        <th className="px-2 py-1.5">Signal UTC</th>
                        <th className="px-2 py-1.5 text-right">Net P&amp;L</th>
                        <th className="px-2 py-1.5 text-right">Net R</th>
                        <th className="py-1.5 pl-2">Exit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/60">
                      {tbl.rows.map((tr) => (
                        <tr key={tr.setup_id}>
                          <td className="quant-mono py-2 pr-2 text-slate-200">
                            #{tr.setup_id} {tr.direction}
                          </td>
                          <td className="quant-mono px-2 py-2 text-slate-400">
                            {tr.signal_time_utc.replace('T', ' ').slice(0, 16)}
                          </td>
                          <td className={`quant-mono px-2 py-2 text-right font-semibold ${tbl.pos ? 'text-signal-positive' : 'text-signal-negative'}`}>
                            {fmtUsd(tr.net_pnl_usd)}
                          </td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-300">
                            {fmtNum(tr.net_r_multiple, 2)}R
                          </td>
                          <td className="max-w-[130px] truncate py-2 pl-2 text-slate-400" title={tr.exit_reason}>
                            {tr.exit_reason}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>

            {/* Outlier-Excluded Diagnostic Sensitivity Table */}
            <div className="mt-4 overflow-x-auto rounded-md border border-signal-warning/30 bg-obsidian-900/60 p-3.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                Outlier-Excluded Sensitivity (DIAGNOSTIC ONLY — NOT ACTUAL STRATEGY PERFORMANCE)
              </div>
              <table className="mt-2.5 w-full min-w-[540px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                    <th className="py-1.5 pr-3">Diagnostic Scenario</th>
                    <th className="px-2 py-1.5 text-right">Trades</th>
                    <th className="px-2 py-1.5 text-right">Net P&amp;L</th>
                    <th className="px-2 py-1.5 text-right">Implied Return</th>
                    <th className="px-2 py-1.5 text-right">Profit Factor</th>
                    <th className="py-1.5 pl-2 text-right">Avg R</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {(concentration?.outlier_excluded_diagnostics || []).map((row) => (
                    <tr key={row.scenario}>
                      <td className="py-2 pr-3 font-medium text-slate-200">{row.scenario}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{row.trades_remaining}</td>
                      <td className="quant-mono px-2 py-2 text-right text-signal-negative">{fmtUsd(row.net_pnl_usd)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-signal-negative">{fmtPct(row.implied_return_pct)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(row.profit_factor, 4)}</td>
                      <td className="quant-mono py-2 pl-2 text-right text-slate-300">{fmtNum(row.average_r_multiple, 4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 8. Chronological Stability / Walk-Forward Evaluation */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  8. Chronological Stability Evaluation (Fixed-Rule Strategy · Zero Trainable Parameters)
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">{stability?.methodology_note}</p>
              </div>
              <span className="quant-mono rounded border border-border-subtle bg-obsidian-900 px-2.5 py-1 text-[11px] text-slate-300">
                Profitable Quarters: {stability?.stability_summary?.profitable_quarters ?? 0} /{' '}
                {stability?.stability_summary?.active_quarters ?? 0}
              </span>
            </div>

            {/* 60/40 Chronological Split Cards */}
            {stability?.chronological_split && (
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                {[
                  stability.chronological_split.in_sample_reference,
                  stability.chronological_split.out_of_sample_holdout,
                ].map((win) => (
                  <div
                    key={win.window}
                    className="rounded-md border border-border-subtle bg-obsidian-900/70 p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100">{win.window}</span>
                      <span className="quant-mono text-[11px] text-slate-400">
                        {win.start_utc.slice(0, 10)} → {win.end_utc.slice(0, 10)}
                      </span>
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <div className="quant-label">Net Return</div>
                        <div className="quant-mono mt-0.5 font-semibold text-signal-negative">
                          {fmtPct(win.net_return_pct)}
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Profit Factor</div>
                        <div className="quant-mono mt-0.5 text-slate-100">
                          {fmtNum(win.profit_factor, 4)}
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Max DD</div>
                        <div className="quant-mono mt-0.5 text-slate-200">
                          {fmtPct(win.max_drawdown_pct)}
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Trades (B/S)</div>
                        <div className="quant-mono mt-0.5 text-slate-300">
                          {win.trades_executed} ({win.buy_trades}/{win.sell_trades})
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Avg Net R</div>
                        <div className="quant-mono mt-0.5 text-slate-300">
                          {fmtNum(win.average_r_multiple, 4)}
                        </div>
                      </div>
                      <div>
                        <div className="quant-label">Win Rate</div>
                        <div className="quant-mono mt-0.5 text-slate-300">
                          {fmtPct(win.win_rate_pct)}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Quarterly Stability Bar Chart */}
            <div className="mt-5 h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stability?.quarterly_windows || []} margin={{ top: 10, right: 12, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="window" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                  <Tooltip content={<DarkTooltip suffix="%" />} />
                  <ReferenceLine y={0} stroke="#475569" />
                  <Bar dataKey="net_return_pct" name="Standalone Quarterly Return" radius={[3, 3, 0, 0]}>
                    {(stability?.quarterly_windows || []).map((q) => (
                      <Cell key={q.window} fill={q.net_return_pct >= 0 ? '#10b981' : '#ef4444'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* 9. Data Provenance & Methodology */}
          <section className="quant-panel p-5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-signal-warning" />
              <h2 className="text-sm font-semibold text-slate-100">
                9. Data Provenance, Methodology &amp; Limitations
              </h2>
            </div>

            <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Source Market Feed</div>
                <div className="quant-mono mt-1 text-slate-200">
                  {provenance?.source_label} ({provenance?.dataset_path})
                </div>
                <div className="mt-1 text-[11px] text-amber-300">
                  Not exact TradingView CRYPTO:BTCUSD
                </div>
              </div>
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Evaluated Coverage</div>
                <div className="quant-mono mt-1 text-slate-200">
                  {provenance?.evaluated_bars?.toLocaleString()} / {provenance?.total_bars?.toLocaleString()} bars
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  Warm-up: {provenance?.warmup_bars?.toLocaleString()} bars · Gaps: {provenance?.gap_events_in_dataset} ({provenance?.total_missing_candles_in_dataset} missing bars)
                </div>
              </div>
              <div className="rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Accounting Standard</div>
                <div className="mt-1 text-slate-200">{provenance?.authoritative_accounting}</div>
              </div>
            </div>

            <ul className="mt-3 space-y-1.5 text-xs text-slate-400">
              {(provenance?.limitations || []).map((lim) => (
                <li key={lim} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-warning" />
                  <span>{lim}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
