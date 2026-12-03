import { Shield, Terminal } from 'lucide-react';
import HealthStatusCard from '../components/common/HealthStatusCard';
import { API_BASE_URL } from '../services/api';

const GOVERNANCE_RULES = [
  'No fabricated live prices, synthetic equity curves, or mock backtest performance.',
  'All financial datasets must expose provider, instrument, exchange/benchmark, timeframe, timezone, range, and freshness.',
  'Secrets and API keys (such as GEMINI_API_KEY) remain strictly in backend environment variables and are never committed to Git.',
  'Chronological out-of-sample testing and explicit transaction-cost modelling are mandatory for strategy evaluation.',
];

export default function SettingsPage({ health }) {
  return (
    <div className="space-y-6">
      <HealthStatusCard health={health} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="quant-panel p-5">
          <div className="flex items-center gap-2 border-b border-border-subtle pb-3">
            <Terminal className="h-4 w-4 text-accent-purple" />
            <h2 className="text-sm font-semibold text-slate-100">Client Environment</h2>
          </div>

          <dl className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between gap-4 rounded-md border border-slate-800/80 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Configured API Base URL</dt>
              <dd className="quant-mono text-accent-cyan-bright">{API_BASE_URL}</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-slate-800/80 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Frontend Mode</dt>
              <dd className="quant-mono text-slate-200">{import.meta.env.MODE}</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-slate-800/80 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Execution Mode</dt>
              <dd className="quant-mono text-slate-200">Research Only (No Live Broker)</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-slate-800/80 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Database Target</dt>
              <dd className="quant-mono text-slate-400">SQLite (Pending Module D)</dd>
            </div>
          </dl>
        </section>

        <section className="quant-panel p-5">
          <div className="flex items-center gap-2 border-b border-border-subtle pb-3">
            <Shield className="h-4 w-4 text-accent-cyan" />
            <h2 className="text-sm font-semibold text-slate-100">
              Data &amp; Research Governance
            </h2>
          </div>

          <ul className="mt-4 space-y-2.5">
            {GOVERNANCE_RULES.map((rule) => (
              <li
                key={rule}
                className="rounded-md border border-slate-800/80 bg-obsidian-950/60 px-3 py-2.5 text-xs leading-relaxed text-slate-300"
              >
                {rule}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
