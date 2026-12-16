import { Suspense, lazy, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import DashboardLayout from './layouts/DashboardLayout';
import RouteErrorBoundary from './components/common/RouteErrorBoundary';
import RouteLoadingFallback from './components/common/RouteLoadingFallback';
import { useBackendHealth } from './hooks/useBackendHealth';
import { SUPPORTED_ASSETS } from './config/assets';

// Primary 6-Item Workspace Pages (Route-Level Code Splitting)
const OverviewPage = lazy(() => import('./pages/OverviewPage'));
const MarketAnalysisPage = lazy(() => import('./pages/MarketAnalysisPage'));
const StrategyPerformancePage = lazy(() => import('./pages/StrategyPerformancePage'));
const AiAssistantPage = lazy(() => import('./pages/AiAssistantPage'));
const TradingJournalPage = lazy(() => import('./pages/TradingJournalPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));

// Advanced Research Pages (Loaded On Demand)
const AdvancedResearchPage = lazy(() => import('./pages/AdvancedResearchPage'));
const HistoricalSignalInspectorPage = lazy(() => import('./pages/HistoricalSignalInspectorPage'));
const StrategyDiagnosticsPage = lazy(() => import('./pages/StrategyDiagnosticsPage'));
const MarketRegimePage = lazy(() => import('./pages/MarketRegimePage'));
const ResearchWorkspacePage = lazy(() => import('./pages/ResearchWorkspacePage'));

function AppRoutes({ health, selectedSymbol, onSelectAsset }) {
  const location = useLocation();

  return (
    <RouteErrorBoundary resetKey={location.pathname}>
      <Suspense fallback={<RouteLoadingFallback />}>
        <Routes>
          {/* Primary 6-Item Workspace Navigation */}
          <Route
            path="/"
            element={
              <OverviewPage
                health={health}
                selectedSymbol={selectedSymbol}
                onSelectAsset={onSelectAsset}
              />
            }
          />
          <Route
            path="/markets"
            element={
              <MarketAnalysisPage
                selectedSymbol={selectedSymbol}
                onSelectAsset={onSelectAsset}
              />
            }
          />
          <Route path="/performance" element={<StrategyPerformancePage />} />
          <Route path="/ai-assistant" element={<AiAssistantPage />} />
          <Route path="/journal" element={<TradingJournalPage />} />
          <Route path="/settings" element={<SettingsPage health={health} />} />

          {/* Advanced Research Area (Technical & Audit Tools Preserved Intact) */}
          <Route path="/advanced" element={<AdvancedResearchPage />} />
          <Route path="/signal-inspector" element={<HistoricalSignalInspectorPage />} />
          <Route path="/diagnostics" element={<StrategyDiagnosticsPage />} />
          <Route path="/market-regimes" element={<MarketRegimePage />} />
          <Route path="/research" element={<ResearchWorkspacePage />} />

          {/* Legacy Route Redirects (Zero Broken Links) */}
          <Route path="/backtesting" element={<Navigate to="/performance" replace />} />
          <Route path="/strategy-lab" element={<Navigate to="/performance" replace />} />
          <Route path="/indicators" element={<Navigate to="/advanced" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </RouteErrorBoundary>
  );
}

export default function App() {
  const health = useBackendHealth();
  const [selectedSymbol, setSelectedSymbol] = useState(SUPPORTED_ASSETS[0].symbol);

  return (
    <BrowserRouter>
      <DashboardLayout health={health} onSelectAsset={setSelectedSymbol}>
        <AppRoutes
          health={health}
          selectedSymbol={selectedSymbol}
          onSelectAsset={setSelectedSymbol}
        />
      </DashboardLayout>
    </BrowserRouter>
  );
}
