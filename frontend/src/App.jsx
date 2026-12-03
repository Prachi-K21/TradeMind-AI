import { useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import DashboardLayout from './layouts/DashboardLayout';
import { useBackendHealth } from './hooks/useBackendHealth';
import { SUPPORTED_ASSETS } from './config/assets';
import OverviewPage from './pages/OverviewPage';
import MarketAnalysisPage from './pages/MarketAnalysisPage';
import IndicatorResearchPage from './pages/IndicatorResearchPage';
import StrategyLabPage from './pages/StrategyLabPage';
import BacktestingPage from './pages/BacktestingPage';
import MarketRegimesPage from './pages/MarketRegimesPage';
import TradingJournalPage from './pages/TradingJournalPage';
import AiAssistantPage from './pages/AiAssistantPage';
import SettingsPage from './pages/SettingsPage';

export default function App() {
  const health = useBackendHealth();
  const [selectedSymbol, setSelectedSymbol] = useState(SUPPORTED_ASSETS[0].symbol);

  return (
    <BrowserRouter>
      <DashboardLayout health={health} onSelectAsset={setSelectedSymbol}>
        <Routes>
          <Route
            path="/"
            element={
              <OverviewPage
                health={health}
                selectedSymbol={selectedSymbol}
                onSelectAsset={setSelectedSymbol}
              />
            }
          />
          <Route
            path="/markets"
            element={
              <MarketAnalysisPage
                selectedSymbol={selectedSymbol}
                onSelectAsset={setSelectedSymbol}
              />
            }
          />
          <Route path="/indicators" element={<IndicatorResearchPage />} />
          <Route path="/strategy-lab" element={<StrategyLabPage />} />
          <Route path="/backtesting" element={<BacktestingPage />} />
          <Route path="/market-regimes" element={<MarketRegimesPage />} />
          <Route path="/journal" element={<TradingJournalPage />} />
          <Route path="/ai-assistant" element={<AiAssistantPage />} />
          <Route path="/settings" element={<SettingsPage health={health} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </DashboardLayout>
    </BrowserRouter>
  );
}
