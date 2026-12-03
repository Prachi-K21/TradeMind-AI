import { SUPPORTED_ASSETS } from '../config/assets';

export default function AssetSelector({ selectedSymbol, onSelect }) {
  return (
    <section aria-label="Asset selector" className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="quant-label">Research Instrument</span>
        <span className="text-[11px] text-slate-500">
          Select an instrument to update workspace context
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {SUPPORTED_ASSETS.map((asset) => {
          const isSelected = asset.symbol === selectedSymbol;
          return (
            <button
              key={asset.symbol}
              type="button"
              onClick={() => onSelect(asset.symbol)}
              aria-pressed={isSelected}
              className={[
                'group flex flex-col items-start rounded-lg border px-3.5 py-2.5 text-left transition-colors',
                isSelected
                  ? 'border-accent-purple bg-accent-purple/15 text-slate-100'
                  : 'border-border-subtle bg-obsidian-800 text-slate-300 hover:border-slate-500 hover:bg-obsidian-750',
              ].join(' ')}
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-100">
                  {asset.name}
                </span>
                <span
                  className={`quant-mono rounded px-1.5 py-0.5 text-[10px] font-medium ${
                    isSelected
                      ? 'bg-accent-purple/25 text-purple-200'
                      : 'bg-obsidian-950/70 text-accent-cyan-bright'
                  }`}
                >
                  {asset.symbol}
                </span>
              </div>
              <span className="mt-1 truncate text-[11px] text-slate-400">
                {asset.assetClass}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
