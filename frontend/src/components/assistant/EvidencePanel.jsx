import { useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Clock,
  Cpu,
  Database,
  Info,
  ShieldCheck,
} from 'lucide-react';

function fmtUtc(ts) {
  if (!ts) return null;
  return String(ts).replace('T', ' ').replace('Z', ' UTC');
}

function hasUsableEvidence(evidence) {
  if (!evidence || typeof evidence !== 'object' || Array.isArray(evidence)) {
    return false;
  }
  return Boolean(
    evidence.model_used ||
      evidence.symbol ||
      evidence.latest_candle_utc ||
      (Array.isArray(evidence.sources_consulted) && evidence.sources_consulted.length > 0) ||
      (Array.isArray(evidence.signal_ids_referenced) && evidence.signal_ids_referenced.length > 0) ||
      (Array.isArray(evidence.unavailable_sources) && evidence.unavailable_sources.length > 0) ||
      (Array.isArray(evidence.limitations) && evidence.limitations.length > 0),
  );
}

/**
 * Secondary, expandable provenance panel attached to grounded assistant messages.
 * Returns null if no real evidence metadata is present so misleading empty panels are never shown.
 */
export default function EvidencePanel({ evidence }) {
  const [expanded, setExpanded] = useState(false);

  if (!hasUsableEvidence(evidence)) {
    return null;
  }

  const sourcesConsulted = Array.isArray(evidence.sources_consulted)
    ? evidence.sources_consulted.filter(Boolean)
    : [];
  const unavailableSources = Array.isArray(evidence.unavailable_sources)
    ? evidence.unavailable_sources.filter(Boolean)
    : [];
  const signalIds = Array.isArray(evidence.signal_ids_referenced)
    ? evidence.signal_ids_referenced.filter(Boolean)
    : [];
  const limitations = Array.isArray(evidence.limitations)
    ? evidence.limitations.filter(Boolean)
    : [];

  const dataSourceLabel = [evidence.symbol, evidence.timeframe].filter(Boolean).join(' · ');
  const latestCandle = fmtUtc(evidence.latest_candle_utc);
  const groundedAt = fmtUtc(evidence.grounded_at_utc);
  const isHistoricalSnapshot =
    !evidence.data_feed_type ||
    String(evidence.data_feed_type).toUpperCase().includes('HISTORICAL');

  return (
    <div className="mt-3 border-t border-border-subtle/70 pt-2.5">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full flex-wrap items-center justify-between gap-2 rounded-md px-1.5 py-1 text-left text-[11px] text-slate-400 transition-colors hover:bg-obsidian-800/70 hover:text-slate-200"
      >
        <span className="inline-flex items-center gap-1.5 font-medium">
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-accent-cyan-bright" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-slate-500" />
          )}
          <span>Evidence &amp; Data Sources</span>
          {sourcesConsulted.length > 0 && (
            <span className="quant-mono text-[10px] text-slate-500">
              ({sourcesConsulted.length})
            </span>
          )}
        </span>

        <span className="flex flex-wrap items-center gap-1.5">
          {isHistoricalSnapshot && (
            <span className="rounded border border-accent-cyan/30 bg-accent-cyan/10 px-1.5 py-0.5 text-[10px] font-medium text-accent-cyan-bright">
              Historical Data · Not Live
            </span>
          )}
          {evidence.model_used && (
            <span className="quant-mono rounded border border-border-subtle bg-obsidian-950/70 px-1.5 py-0.5 text-[10px] text-slate-400">
              {evidence.model_used}
            </span>
          )}
        </span>
      </button>

      {expanded && (
        <div className="mt-2.5 space-y-3 rounded-lg border border-border-subtle/70 bg-obsidian-950/75 p-3.5 text-xs">
          {/* Historical dataset notice */}
          <div className="flex items-start gap-2 rounded-md border border-accent-cyan/25 bg-accent-cyan/8 px-2.5 py-2 text-[11px] text-cyan-100/90">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-cyan-bright" />
            <span>
              Grounded in a <strong>static historical dataset</strong>, not a live market feed.
              {groundedAt ? ` Context captured ${groundedAt}.` : ''}
            </span>
          </div>

          {/* Core Provenance Fields */}
          <dl className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {evidence.model_used && (
              <div className="rounded-md bg-obsidian-900/70 px-2.5 py-2">
                <dt className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-slate-500">
                  <Cpu className="h-3 w-3 text-accent-purple" />
                  Model Used
                </dt>
                <dd className="quant-mono mt-1 text-[11px] text-slate-200">
                  {evidence.model_used}
                </dd>
              </div>
            )}

            {dataSourceLabel && (
              <div className="rounded-md bg-obsidian-900/70 px-2.5 py-2">
                <dt className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-slate-500">
                  <Database className="h-3 w-3 text-accent-cyan-bright" />
                  Data Source &amp; Timeframe
                </dt>
                <dd className="quant-mono mt-1 text-[11px] text-slate-200">{dataSourceLabel}</dd>
              </div>
            )}

            {latestCandle && (
              <div className="rounded-md bg-obsidian-900/70 px-2.5 py-2">
                <dt className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-slate-500">
                  <Clock className="h-3 w-3 text-accent-cyan-bright" />
                  Latest Available Candle
                </dt>
                <dd className="quant-mono mt-1 text-[11px] text-slate-200">{latestCandle}</dd>
              </div>
            )}

            {evidence.server_side_storage_disabled && (
              <div className="rounded-md bg-obsidian-900/70 px-2.5 py-2">
                <dt className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-slate-500">
                  <ShieldCheck className="h-3 w-3 text-signal-positive" />
                  Request Storage Mode
                </dt>
                <dd className="mt-1 text-[11px] text-slate-300">
                  Stateless request (<span className="quant-mono">store=False</span>)
                </dd>
              </div>
            )}
          </dl>

          {/* Sources Consulted */}
          {sourcesConsulted.length > 0 && (
            <div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                Sources Consulted
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {sourcesConsulted.map((src) => (
                  <span
                    key={src}
                    className="rounded-md border border-border-subtle bg-obsidian-900 px-2 py-0.5 text-[11px] text-slate-300"
                  >
                    {src}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Referenced Signal IDs */}
          {signalIds.length > 0 && (
            <div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                Referenced Signal IDs
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {signalIds.map((sigId) => (
                  <span
                    key={sigId}
                    className="quant-mono rounded-md border border-accent-purple/35 bg-accent-purple/10 px-2 py-0.5 text-[11px] text-purple-200"
                  >
                    {sigId}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Unavailable Sources */}
          <div>
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
              Unavailable Sources
            </div>
            {unavailableSources.length > 0 ? (
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {unavailableSources.map((src) => (
                  <span
                    key={src}
                    className="inline-flex items-center gap-1 rounded-md border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] text-amber-200"
                  >
                    <AlertTriangle className="h-3 w-3 shrink-0 text-signal-warning" />
                    {src}
                  </span>
                ))}
              </div>
            ) : (
              <div className="mt-1 text-[11px] text-slate-400">
                None — all queried local research sources were available.
              </div>
            )}
          </div>

          {/* Research Limitations */}
          {limitations.length > 0 && (
            <div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                Important Research Limitations
              </div>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] leading-relaxed text-slate-400">
                {limitations.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
