import {
  LayoutDashboard,
  CandlestickChart,
  FlaskConical,
  BarChart3,
  Layers,
  BookOpen,
  Bot,
  Settings,
  SlidersHorizontal,
} from 'lucide-react';

export const PRIMARY_NAV_ITEMS = [
  {
    id: 'overview',
    label: 'Overview',
    path: '/',
    icon: LayoutDashboard,
    moduleTag: 'Core',
    description: 'Workspace overview, asset selection, and research roadmap.',
  },
  {
    id: 'markets',
    label: 'Market Analysis',
    path: '/markets',
    icon: CandlestickChart,
    moduleTag: 'Data',
    description: 'Multi-asset OHLCV inspection, technical structure, and data provenance.',
  },
  {
    id: 'strategy-lab',
    label: 'Strategy Lab',
    path: '/strategy-lab',
    icon: FlaskConical,
    moduleTag: 'Module B',
    description: 'Strategy configuration, parameter rules, and transaction cost models.',
  },
  {
    id: 'backtesting',
    label: 'Backtesting',
    path: '/backtesting',
    icon: BarChart3,
    moduleTag: 'Module B',
    description: 'Chronological out-of-sample simulation reports, drawdowns, and equity curves.',
  },
  {
    id: 'market-regimes',
    label: 'Market Regimes',
    path: '/market-regimes',
    icon: Layers,
    moduleTag: 'Module C',
    description: 'Scikit-learn regime clustering compared against rule-based baselines.',
  },
  {
    id: 'journal',
    label: 'Trading Journal',
    path: '/journal',
    icon: BookOpen,
    moduleTag: 'Module D',
    description: 'CSV trade log ingestion, validation, and behavioural analytics.',
  },
  {
    id: 'ai-assistant',
    label: 'AI Assistant',
    path: '/ai-assistant',
    icon: Bot,
    moduleTag: 'Module D',
    description: 'Gemini-powered research assistant grounded strictly in calculated data.',
  },
  {
    id: 'settings',
    label: 'Settings',
    path: '/settings',
    icon: Settings,
    moduleTag: 'Config',
    description: 'Environment connectivity, API diagnostics, and research governance.',
  },
];

// Secondary routes accessible via Getting Started / deep links without cluttering the 8 primary nav items
export const SECONDARY_ROUTES = [
  {
    id: 'indicators',
    label: 'Indicator Research',
    path: '/indicators',
    icon: SlidersHorizontal,
    moduleTag: 'Module A',
    description: 'TradingView Pine Script v6 indicator specifications and alert verification.',
  },
];

export const ALL_NAV_ITEMS = [...PRIMARY_NAV_ITEMS, ...SECONDARY_ROUTES];
