import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Compass,
  Database,
  FlaskConical,
  Gauge,
  Layers,
  ShieldCheck,
  SlidersHorizontal,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import AssetSelector from '../components/AssetSelector';
import MetricCard from '../components/MetricCard';
import MarketChart from '../components/MarketChart';
import { SUPPORTED_ASSETS } from '../config/assets';

const RECENT_ACTIVITY = [
  {
    id: 'project-init',
    title: 'Project initialized',
    detail: 'Monorepo workspace, .gitignore, README, and modular folders created.',
    status: 'Completed',
  },
  {
    id: 'frontend-config',
    title: 'Frontend configured',
    detail: 'React + Vite + Tailwind CSS v4, Lucide icons, and Recharts dashboard shell.',
    status: 'Completed',
  },
  {
    id: 'backend-config',
    title: 'Backend configured',
    detail: 'FastAPI, Uvicorn, Pandas, NumPy, SQLAlchemy, CORS, and health routes.',
    status: 'Completed',
  },
];

const GETTING_STARTED_STEPS = [
  {
    step: '01',
    title: 'Connect market data',
    description: 'Configure licensed OHLCV feeds with explicit provider, exchange, and timezone metadata.',
    path: '/markets',
    icon: Database,
    tag: 'Data Layer',
  },
  {
    step: '02',
    title: 'Build TradingView indicator',
    description: 'Author non-repainting Pine Script v6 trend, momentum, volatility, and alert scripts.',
    path: '/indicators',
    icon: SlidersHorizontal,
    tag: 'Module A',
  },
  {
    step: '03',
    title: 'Configure backtesting engine',
    description: 'Define strategy rules, brokerage/slippage costs, and chronological out-of-sample splits.',
    path: '/strategy-lab',
    icon: FlaskConical,
    tag: 'Module B',
  },
  {
    step: '04',
    title: 'Analyze market regimes',
    description: 'Cluster trend and volatility regimes with Scikit-learn against rule-based baselines.',
    path: '/market-regimes',
    icon: Layers,
    tag: 'Module C',
  },
];

export default function OverviewPage({ health, selectedSymbol, onSelectAsset }) {
  const selectedAsset =
    SUPPORTED_ASSETS.find((item) => item.symbol === selectedSymbol) ||
    SUPPORTED_ASSETS[0];

  const apiOnline = health.status === 'online';

  return (
    <div className="space-y-6">
      {/* 1. Welcome section */}
      <section className="quant-panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-purple-300">
                Research Workspace
              </span>
              <span className="quant-mono rounded border border-border-subtle bg-obsidian-900 px-2 py-0.5 text-[10px] text-accent-cyan-bright">
                v0.1.0 · Day 1 Foundation
              </span>
            </div>
            <h2 className="mt-3 text-xl font-semibold tracking-tight text-slate-100 sm:text-2xl">
              Welcome to TradeMind AI
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
              Your intelligent workspace for market research and strategy analysis.
            </p>
          </div>

          <Link
            to="/settings"
            className="inline-flex items-center gap-2 rounded-md border border-border-subtle bg-obsidian-900 px-3 py-2 text-xs text-slate-300 transition-colors hover:border-accent-purple/60 hover:text-slate-100"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                apiOnline
                  ? 'bg-signal-positive'
                  : health.status === 'offline'
                    ? 'bg-signal-negative'
                    : 'bg-signal-warning'
              }`}
            />
            <span className="font-medium">
              {apiOnline
                ? 'API Online'
                : health.status === 'offline'
                  ? 'API Offline'
                  : 'Checking API…'}
            </span>
            <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
          </Link>
        </div>
      </section>

      {/* 2. Asset selector */}
      <AssetSelector selectedSymbol={selectedAsset.symbol} onSelect={onSelectAsset} />

      {/* 3. Market overview cards */}
      <section aria-label="Market overview metrics" className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-100">Market Overview</h3>
          <span className="text-[11px] text-slate-500">
            Live feeds disabled until data adapters are connected
          </span>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            label="Selected Asset"
            value={`${selectedAsset.name} (${selectedAsset.symbol})`}
            subtext={`${selectedAsset.assetClass} · ${selectedAsset.timezone}`}
            badge={selectedAsset.benchmarkNote}
            badgeTone="purple"
            icon={Compass}
          />
          <MetricCard
            label="Market Trend"
            value="Awaiting market data"
            subtext="EMA 9/21/50/200 trend structure not yet evaluated."
            badge="Data not connected"
            badgeTone="neutral"
            icon={TrendingUp}
          />
          <MetricCard
            label="Volatility"
            value="Awaiting market data"
            subtext="ATR and rolling volatility require historical OHLCV bars."
            badge="Data not connected"
            badgeTone="neutral"
            icon={Gauge}
          />
          <MetricCard
            label="Current Research Status"
            value={
              apiOnline
                ? 'API Online'
                : health.status === 'offline'
                  ? 'API Offline'
                  : 'Checking API…'
            }
            subtext={
              apiOnline
                ? `Backend responding in ${health.latencyMs ?? '—'} ms · Ready for data layer.`
                : health.status === 'offline'
                  ? 'Start FastAPI on 127.0.0.1:8000 to reconnect health checks.'
                  : 'Checking FastAPI health endpoint…'
            }
            badge={
              apiOnline
                ? 'Foundation Ready'
                : health.status === 'offline'
                  ? 'Backend Offline'
                  : 'Checking…'
            }
            badgeTone={
              apiOnline
                ? 'positive'
                : health.status === 'offline'
                  ? 'negative'
                  : 'warning'
            }
            icon={Activity}
          />
        </div>
      </section>

      {/* 4. Market Analysis chart (Recharts with explicit DEMO label) */}
      <MarketChart asset={selectedAsset} />

      {/* 5. Strategy performance section */}
      <section aria-label="Strategy performance metrics" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-100">Strategy Performance</h3>
          <Link
            to="/backtesting"
            className="inline-flex items-center gap-1 text-xs font-medium text-accent-cyan-bright hover:underline"
          >
            Open Backtesting
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            label="Total Strategies"
            value="Not calculated yet"
            subtext="Configure rule-based strategies inside Strategy Lab."
            badge="0 Active"
            badgeTone="neutral"
            icon={FlaskConical}
          />
          <MetricCard
            label="Backtests Completed"
            value="Not calculated yet"
            subtext="Chronological out-of-sample engine pending Module B."
            badge="Pending Engine"
            badgeTone="neutral"
            icon={BarChart3}
          />
          <MetricCard
            label="Best Historical Strategy"
            value="Not calculated yet"
            subtext="Ranked strictly after brokerage & slippage modelling."
            badge="Awaiting Runs"
            badgeTone="neutral"
            icon={ShieldCheck}
          />
          <MetricCard
            label="Maximum Drawdown"
            value="Not calculated yet"
            subtext="Peak-to-trough drawdown computed from real equity curve."
            badge="No Equity Curve"
            badgeTone="neutral"
            icon={TrendingDown}
          />
        </div>
      </section>

      {/* 6. Recent activity & 7. Getting started */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Recent activity */}
        <section className="quant-panel p-5 lg:col-span-2" aria-label="Recent activity">
          <div className="flex items-center justify-between border-b border-border-subtle pb-3">
            <h3 className="text-sm font-semibold text-slate-100">Recent Activity</h3>
            <span className="quant-mono text-[11px] text-slate-400">
              {RECENT_ACTIVITY.length} milestones
            </span>
          </div>

          <ol className="mt-4 space-y-3">
            {RECENT_ACTIVITY.map((item) => (
              <li
                key={item.id}
                className="flex items-start gap-3 rounded-md border border-border-subtle/80 bg-obsidian-900/80 p-3"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-signal-positive" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-100">
                      {item.title}
                    </span>
                    <span className="rounded border border-signal-positive/30 bg-signal-positive/10 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                      {item.status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                    {item.detail}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        {/* Getting started */}
        <section className="quant-panel p-5 lg:col-span-3" aria-label="Getting started">
          <div className="flex items-center justify-between border-b border-border-subtle pb-3">
            <h3 className="text-sm font-semibold text-slate-100">Getting Started</h3>
            <span className="text-[11px] text-slate-400">Next implementation milestones</span>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {GETTING_STARTED_STEPS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.step}
                  to={item.path}
                  className="group flex flex-col justify-between rounded-md border border-border-subtle/80 bg-obsidian-900/80 p-3.5 transition-colors hover:border-accent-purple/60 hover:bg-obsidian-750/60"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="quant-mono text-[11px] font-semibold text-accent-purple">
                          {item.step}
                        </span>
                        <Icon className="h-3.5 w-3.5 text-accent-cyan-bright" />
                      </div>
                      <span className="rounded border border-border-subtle bg-obsidian-950/70 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-400">
                        {item.tag}
                      </span>
                    </div>
                    <h4 className="mt-2.5 flex items-center justify-between text-xs font-semibold text-slate-100 group-hover:text-white">
                      <span>{item.title}</span>
                      <ArrowRight className="h-3.5 w-3.5 text-slate-500 transition-transform group-hover:translate-x-0.5 group-hover:text-accent-cyan-bright" />
                    </h4>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                      {item.description}
                    </p>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
