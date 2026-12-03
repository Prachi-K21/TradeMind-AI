import ModulePlaceholder from '../components/common/ModulePlaceholder';

export default function BacktestingPage() {
  return (
    <ModulePlaceholder
      moduleCode="Module B"
      title="Backtesting Reports"
      summary="Inspect audited, chronological backtest outputs including equity curves, drawdown profiles, risk-adjusted returns, and trade-by-trade execution logs."
      technology="Python · Pandas · NumPy · Recharts"
      plannedFeatures={[
        'Total net P&L (gross vs. net of brokerage and slippage)',
        'Win rate, profit factor, and expectancy metrics',
        'Maximum peak-to-trough drawdown and recovery duration',
        'Annualized Sharpe ratio computed with explicit return frequency',
        'Average winning trade, average losing trade, and payoff ratio',
        'Trade count, exposure percentage, and chronological equity curve',
        'In-sample vs. out-of-sample comparison reports',
        'Exportable audit logs for external verification',
      ]}
      guardrails={[
        'Zero look-ahead bias or survivorship/data leakage in indicator computation.',
        'Never report simulated results without disclosing transaction costs and sample range.',
        'Require chronological out-of-sample testing before treating any strategy edge as meaningful.',
      ]}
      dataNotice="No backtest runs have been executed yet. Equity curves and performance tables will render only from real backend computation results."
    />
  );
}
