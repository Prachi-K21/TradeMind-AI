/**
 * Supported multi-asset research universe for TradeMind AI.
 * No live prices or historical performance numbers are fabricated here.
 * Each asset explicitly reports its data provider status until a licensed
 * dataset connector is configured in a later milestone.
 */
export const SUPPORTED_ASSETS = [
  {
    symbol: 'BTC',
    name: 'Bitcoin',
    assetClass: 'Digital Asset',
    benchmarkNote: 'Spot / Benchmark Exchange (TBD)',
    timezone: 'UTC',
    providerStatus: 'Not Configured',
  },
  {
    symbol: 'XAU',
    name: 'Gold',
    assetClass: 'Precious Metal',
    benchmarkNote: 'Spot / Futures Benchmark (TBD)',
    timezone: 'UTC / Exchange Local',
    providerStatus: 'Not Configured',
  },
  {
    symbol: 'NIFTY50',
    name: 'Nifty 50',
    assetClass: 'Equity Index',
    benchmarkNote: 'NSE India Benchmark Index',
    timezone: 'Asia/Kolkata (IST)',
    providerStatus: 'Not Configured',
  },
  {
    symbol: 'BANKNIFTY',
    name: 'Bank Nifty',
    assetClass: 'Sector Index',
    benchmarkNote: 'NSE India Banking Index',
    timezone: 'Asia/Kolkata (IST)',
    providerStatus: 'Not Configured',
  },
  {
    symbol: 'COAL',
    name: 'Coal',
    assetClass: 'Energy Commodity',
    benchmarkNote: 'Thermal / Futures Benchmark (TBD)',
    timezone: 'Exchange Local',
    providerStatus: 'Not Configured',
  },
];
