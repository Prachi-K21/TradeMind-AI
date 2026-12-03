const BADGE_STYLES = {
  neutral: 'border-border-subtle bg-obsidian-950/70 text-slate-400',
  purple: 'border-accent-purple/40 bg-accent-purple/15 text-purple-300',
  cyan: 'border-accent-cyan-bright/30 bg-accent-cyan/10 text-accent-cyan-bright',
  positive: 'border-signal-positive/35 bg-signal-positive/10 text-emerald-300',
  negative: 'border-signal-negative/35 bg-signal-negative/10 text-red-300',
  warning: 'border-signal-warning/35 bg-signal-warning/10 text-amber-300',
};

export default function MetricCard({
  label,
  value,
  subtext,
  badge,
  badgeTone = 'neutral',
  icon: Icon,
  monoValue = false,
}) {
  return (
    <div className="quant-panel flex flex-col justify-between p-4 transition-colors hover:border-slate-600/80">
      <div className="flex items-start justify-between gap-2">
        <span className="quant-label">{label}</span>
        {Icon && (
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border-subtle bg-obsidian-900">
            <Icon className="h-3.5 w-3.5 text-accent-cyan-bright" />
          </div>
        )}
      </div>

      <div className="mt-3">
        <div
          className={`text-base font-semibold tracking-tight text-slate-100 ${
            monoValue ? 'quant-mono' : ''
          }`}
        >
          {value}
        </div>
        {subtext && (
          <p className="mt-1 text-xs leading-relaxed text-slate-400">{subtext}</p>
        )}
      </div>

      {badge && (
        <div className="mt-3 pt-2.5 border-t border-border-subtle/70">
          <span
            className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${
              BADGE_STYLES[badgeTone] || BADGE_STYLES.neutral
            }`}
          >
            {badge}
          </span>
        </div>
      )}
    </div>
  );
}
