import AssetSelector from '../components/AssetSelector';
import ModulePlaceholder from '../components/common/ModulePlaceholder';
import { SUPPORTED_ASSETS } from '../config/assets';

export default function MarketAnalysisPage({ selectedSymbol, onSelectAsset }) {
  const selectedAsset =
    SUPPORTED_ASSETS.find((item) => item.symbol === selectedSymbol) ||
    SUPPORTED_ASSETS[0];

  return (
    <div className="space-y-6">
      <AssetSelector selectedSymbol={selectedAsset.symbol} onSelect={onSelectAsset} />

      <ModulePlaceholder
        moduleCode="Market Data"
        title={`Market Analysis — ${selectedAsset.name} (${selectedAsset.symbol})`}
        summary="Inspect historical OHLCV market structure, technical overlays, volatility regimes, and dataset provenance across Bitcoin, Gold, Nifty 50, Bank Nifty, and Coal."
        technology="FastAPI · Pandas · Recharts"
        plannedFeatures={[
          'Multi-asset instrument selector (BTC, Gold, Nifty 50, Bank Nifty, Coal)',
          'Standardized OHLCV ingestion with explicit provider, exchange, and timezone metadata',
          'Overlay toggles for EMA 9/21/50/200, ATR volatility bands, RSI, and MACD',
          'Volume availability indicator (hides unreliable volume feeds rather than fabricating)',
          'Historical data coverage and freshness diagnostics per instrument and timeframe',
          'Clean chronological inspection without future-bar leakage',
        ]}
        guardrails={[
          'Never fabricate live market prices, synthetic candles, or placeholder performance numbers.',
          'Always display data provider, exchange/benchmark, timeframe, timezone, range, and freshness.',
          'Render an explicit unavailable state whenever a licensed feed or dataset is offline.',
        ]}
        dataNotice={`No historical OHLCV dataset connector is enabled yet for ${selectedAsset.name} (${selectedAsset.benchmarkNote}, ${selectedAsset.timezone}).`}
      />
    </div>
  );
}
