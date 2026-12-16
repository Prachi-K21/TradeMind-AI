import { Shield, Terminal } from 'lucide-react';
import HealthStatusCard from '../components/common/HealthStatusCard';
import { API_BASE_URL } from '../services/api';

const GOVERNANCE_RULES = [
  'All displayed signals, charts, and performance metrics come strictly from verified local datasets — never fabricated or simulated.',
  'Historical Bitcoin candles come from Coinbase Spot (BTC-USD, 15m UTC). Manual TradingView parity verification remains UNVERIFIED.',
  'Market regime classifications describe latest completed-candle historical states only and do not predict future price movements.',
  'API keys and credentials are kept strictly in backend environment variables and are never stored in SQLite or exposed in frontend code.',
];

export default function SettingsPage({ health }) {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-100">Settings</h2>
        <p className="mt-1 text-xs text-slate-400">
          Backend connectivity, local data sources, and research governance guidelines.
        </p>
      </div>

      <HealthStatusCard health={health} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="quant-panel p-5">
          <div className="flex items-center gap-2 border-b border-border-subtle pb-3">
            <Terminal className="h-4 w-4 text-accent-purple" />
            <h3 className="text-sm font-semibold text-slate-100">Environment &amp; Data Sources</h3>
          </div>

          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex items-center justify-between gap-4 rounded-md border border-border-subtle/70 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Backend API URL</dt>
              <dd className="quant-mono text-accent-cyan-bright">{API_BASE_URL}</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-border-subtle/70 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Historical Market Dataset</dt>
              <dd className="quant-mono text-slate-200">Coinbase BTC-USD · 15m (Not Live)</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-border-subtle/70 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Local Persistence</dt>
              <dd className="quant-mono text-emerald-300">SQLite (Journal &amp; Threads)</dd>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-md border border-border-subtle/70 bg-obsidian-950/60 px-3 py-2.5">
              <dt className="text-slate-400">Execution Mode</dt>
              <dd className="quant-mono text-slate-200">Research Only (No Live Broker)</dd>
            </div>
          </dl>
        </section>

        <section className="quant-panel p-5">
          <div className="flex items-center gap-2 border-b border-border-subtle pb-3">
            <Shield className="h-4 w-4 text-accent-cyan-bright" />
            <h3 className="text-sm font-semibold text-slate-100">Research Integrity Principles</h3>
          </div>

          <ul className="mt-4 space-y-2.5">
            {GOVERNANCE_RULES.map((rule) => (
              <li
                key={rule}
                className="rounded-md border border-border-subtle/70 bg-obsidian-950/60 px-3 py-2.5 text-xs leading-relaxed text-slate-300"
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
