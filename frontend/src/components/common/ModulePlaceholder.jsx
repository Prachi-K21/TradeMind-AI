import { Clock, ShieldCheck } from 'lucide-react';
import DataUnavailableState from './DataUnavailableState';

export default function ModulePlaceholder({
  moduleCode,
  title,
  summary,
  technology,
  plannedFeatures,
  guardrails,
  dataNotice,
}) {
  return (
    <div className="space-y-6">
      <section className="quant-panel p-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-purple-300">
            {moduleCode}
          </span>
          <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-obsidian-800 px-2 py-0.5 text-[11px] font-medium text-slate-300">
            <Clock className="h-3 w-3 text-accent-cyan" />
            Placeholder · Not Implemented Yet
          </span>
          <span className="quant-mono rounded border border-slate-800 bg-obsidian-950 px-2 py-0.5 text-[11px] text-slate-400">
            {technology}
          </span>
        </div>

        <h2 className="mt-3 text-xl font-semibold tracking-tight text-slate-100">{title}</h2>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-400">{summary}</p>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="quant-panel p-5 lg:col-span-2">
          <h3 className="quant-label">Planned Capabilities</h3>
          <ul className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {plannedFeatures.map((feature) => (
              <li
                key={feature}
                className="flex items-start gap-2.5 rounded-md border border-border-subtle/80 bg-obsidian-900/80 px-3 py-2.5 text-xs text-slate-300"
              >
                <span
                  aria-hidden="true"
                  className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent-purple"
                />
                <span className="leading-relaxed">{feature}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="quant-panel p-5">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-accent-cyan" />
            <h3 className="quant-label">Validation Guardrails</h3>
          </div>
          <ul className="mt-4 space-y-2.5">
            {guardrails.map((rule) => (
              <li
                key={rule}
                className="rounded-md border border-border-subtle/80 bg-obsidian-900/80 px-3 py-2.5 text-xs leading-relaxed text-slate-300"
              >
                {rule}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <DataUnavailableState
        title={`${title} — Dataset & Engine Not Connected`}
        reason={dataNotice}
      />
    </div>
  );
}
