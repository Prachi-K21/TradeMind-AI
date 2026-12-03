import { Database } from 'lucide-react';

const REQUIRED_PROVENANCE_FIELDS = [
  'Data Provider',
  'Instrument',
  'Exchange / Benchmark',
  'Timeframe',
  'Timezone',
  'Historical Range',
  'Data Freshness',
];

export default function DataUnavailableState({
  title = 'Market & Analytical Data Unavailable',
  reason = 'No licensed dataset or calculation pipeline is connected yet during Day 1 foundation setup.',
}) {
  return (
    <div className="quant-panel border-dashed border-border-subtle p-5">
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border-subtle bg-obsidian-900">
          <Database className="h-4 w-4 text-slate-400" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
            <span className="rounded border border-slate-700 bg-obsidian-800 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Unavailable
            </span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{reason}</p>

          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            {REQUIRED_PROVENANCE_FIELDS.map((field) => (
              <div
                key={field}
                className="rounded border border-slate-800/80 bg-obsidian-950/60 px-2.5 py-2"
              >
                <div className="text-[10px] font-medium text-slate-500">{field}</div>
                <div className="quant-mono mt-0.5 text-[11px] text-slate-400">—</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
