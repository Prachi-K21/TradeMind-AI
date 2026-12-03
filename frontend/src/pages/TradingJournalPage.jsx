import ModulePlaceholder from '../components/common/ModulePlaceholder';

export default function TradingJournalPage() {
  return (
    <ModulePlaceholder
      moduleCode="Module D"
      title="Trading Journal Analytics"
      summary="Upload and validate historical trade logs via CSV to analyze empirical performance across assets, strategies, risk/reward profiles, and recurring behavioural patterns."
      technology="FastAPI · Pandas · SQLite"
      plannedFeatures={[
        'Validated CSV trade-log ingestion with schema error reporting',
        'Historical win rate, expectancy, and realized P&L analytics',
        'Asset-wise performance breakdown (BTC, Gold, Nifty 50, Bank Nifty, Coal)',
        'Strategy-wise attribution and tag performance comparisons',
        'Planned vs. realized Risk/Reward distribution analysis',
        'Detection of repeated behavioural patterns (overtrading, drawdown tilt, holding losers)',
      ]}
      guardrails={[
        'Strict CSV file type, size, column schema, and timestamp validation before persistence.',
        'Never invent missing trade prices, quantities, or execution timestamps.',
        'Persist validated records in SQLite initially, structured for future multi-user PostgreSQL.',
      ]}
      dataNotice="CSV upload and SQLite journal storage will be implemented during Module D."
    />
  );
}
