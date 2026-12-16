const BADGE_STYLES = {
  neutral: 'border-border-subtle/80 bg-obsidian-950/70 text-slate-400',
  purple: 'border-accent-purple/35 bg-accent-purple/10 text-purple-300',
  cyan: 'border-accent-cyan/35 bg-accent-cyan/10 text-accent-cyan-bright',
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
    <div className="quant-panel flex flex-col justify-between p-4.5 transition-colors hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <span className="quant-label">{label}</span>
        {Icon && <Icon className="h-4 w-4 shrink-0 text-slate-500" />}
      </div>

      <div className="mt-3">
        <div
          className={`text-lg font-semibold tracking-tight text-slate-100 ${
            monoValue ? 'quant-mono' : ''
          }`}
        >
          {value}
        </div>
        {subtext && <p className="mt-1 text-xs leading-relaxed text-slate-400">{subtext}</p>}
      </div>

      {badge && (
        <div className="mt-3.5 border-t border-border-subtle/60 pt-2.5">
          <span
            className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-medium ${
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
