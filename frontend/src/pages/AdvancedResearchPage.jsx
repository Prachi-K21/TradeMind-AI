import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Database,
  Layers,
  SearchCheck,
  ShieldCheck,
} from 'lucide-react';

const ADVANCED_TOOLS = [
  {
    title: 'Signal Verification & Timestamp Lookup',
    description:
      'Look up any exact UTC 15-minute candle to confirm whether a SmartTrend BUY/SELL signal fired, inspect exact indicator values, and cross-check manual TradingView parity.',
    path: '/signal-inspector',
    icon: SearchCheck,
    tag: 'Parity & Audit',
  },
  {
    title: 'Strategy Robustness & Diagnostics',
    description:
      'Deep performance diagnostics including monthly and yearly breakdowns, trading-cost sensitivity curves, trade concentration, outlier dependency, and rolling window stability.',
    path: '/diagnostics',
    icon: Activity,
    tag: 'Performance Audit',
  },
  {
    title: 'Market Regime Model Lab',
    description:
      'Inspect unsupervised K-Means (K = 3) cluster centroids, transition probability matrices, multi-K model selection scores, expanding-window fold stability, and B7 rule comparisons.',
    path: '/market-regimes',
    icon: Layers,
    tag: 'ML Validation',
  },
  {
    title: 'Research Data Layer Explorer',
    description:
      'Inspect the unified cross-module data layer, test the signal context builder payload used by the B9.2 AI Research Assistant, and verify connectivity across persisted datasets.',
    path: '/research',
    icon: Database,
    tag: 'Data Provenance',
  },
];

export default function AdvancedResearchPage() {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-100">Advanced Research</h2>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-slate-400">
          Technical verification, statistical diagnostics, and model validation tools organized
          separately to keep the main workspace clean and easy to navigate.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {ADVANCED_TOOLS.map((tool) => {
          const Icon = tool.icon;
          return (
            <Link
              key={tool.path}
              to={tool.path}
              className="quant-panel group flex flex-col justify-between p-5 transition-colors hover:border-accent-purple/50"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-border-subtle bg-obsidian-900">
                    <Icon className="h-4 w-4 text-accent-cyan-bright" />
                  </div>
                  <span className="rounded border border-border-subtle bg-obsidian-950 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-400">
                    {tool.tag}
                  </span>
                </div>
                <h3 className="mt-4 text-sm font-semibold text-slate-100 group-hover:text-white">
                  {tool.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{tool.description}</p>
              </div>

              <div className="mt-4 flex items-center gap-1 text-xs font-medium text-accent-cyan-bright">
                <span>Open tool</span>
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </div>
            </Link>
          );
        })}
      </div>

      <section className="quant-panel flex items-start gap-3 p-4 text-xs text-slate-400">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-accent-purple" />
        <p className="leading-relaxed">
          Historical analysis tools here are strictly for research and do not execute trades or
          connect to live market feeds. While signal inspection and diagnostics are read-only, some
          advanced operations can modify local persisted state—including explicit K-Means model
          training in Regime Model Lab and SQLite journal or conversation writes in the Research
          Data Explorer. No fabricated data exists anywhere in the platform.
        </p>
      </section>
    </div>
  );
}
