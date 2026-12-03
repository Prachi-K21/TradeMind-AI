import ModulePlaceholder from '../components/common/ModulePlaceholder';

export default function MarketRegimesPage() {
  return (
    <ModulePlaceholder
      moduleCode="Module C"
      title="Market Regime Detection"
      summary="Unsupervised market state classification using Scikit-learn to distinguish bullish trending, bearish trending, sideways, high-volatility, and low-volatility regimes."
      technology="Scikit-learn · Pandas · NumPy"
      plannedFeatures={[
        'K-Means regime clustering benchmarked against transparent rule-based baselines',
        'Feature engineering: ATR, RSI, ADX, rolling volatility, log returns, MA distance, volume change',
        'Regime timeline visualization aligned to historical price action',
        'Cluster diagnostics, centroid interpretability, and transition matrix',
        'Adaptive strategy performance matrix broken down by detected market regime',
        'Strict chronological scaling and fitting to avoid train/test leakage',
      ]}
      guardrails={[
        'Fit scalers and clustering models strictly on historical training windows only.',
        'Always compare ML cluster labels against simple rule-based baselines.',
        'Report feature windows, sample size, and stability metrics alongside regime outputs.',
      ]}
      dataNotice="Machine learning pipelines are scheduled for Module C after historical OHLCV datasets and backtesting primitives are verified."
    />
  );
}
