import ModulePlaceholder from '../components/common/ModulePlaceholder';

export default function StrategyLabPage() {
  return (
    <ModulePlaceholder
      moduleCode="Module B"
      title="Strategy Lab"
      summary="Configure, parameterize, and stress-test rule-based trading strategies with explicit brokerage, statutory cost, and slippage assumptions prior to backtesting."
      technology="Python · Pandas · NumPy · FastAPI"
      plannedFeatures={[
        'EMA crossover trend-following templates',
        'RSI mean-reversion and reversal configurations',
        'MACD signal and histogram confirmation rules',
        'VWAP intraday/session benchmark strategies',
        'Bollinger Bands volatility expansion and mean-reversion models',
        'Donchian / range breakout and breakdown strategies',
        'Multi-indicator confluence builder with explicit execution rules',
        'Brokerage, transaction tax, and slippage cost model configuration',
      ]}
      guardrails={[
        'Enforce next-bar-open or explicit causal fill assumptions to prevent look-ahead bias.',
        'Require chronological train/validation/out-of-sample date boundaries on every run.',
        'Validate all API inputs and parameter bounds server-side with Pydantic schemas.',
      ]}
      dataNotice="Strategy definitions and execution runs will connect to the Python backtesting service in Module B."
    />
  );
}
