import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  CandlestickChart,
  Database,
  FlaskConical,
  Layers,
  LayoutDashboard,
  SearchCheck,
  Settings,
} from 'lucide-react';

/**
 * Primary 6-item navigation designed for clarity and first-time usability.
 */
export const PRIMARY_NAV_ITEMS = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    path: '/',
    icon: LayoutDashboard,
    description: 'Latest historical signal, latest available market condition, price chart, and key performance metrics.',
  },
  {
    id: 'markets',
    label: 'Market Analysis',
    path: '/markets',
    icon: CandlestickChart,
    description: 'Historical BTC-USD price action, market conditions, and recent confirmed signals.',
  },
  {
    id: 'performance',
    label: 'Strategy Performance',
    path: '/performance',
    icon: BarChart3,
    description: 'Strategy returns before and after trading costs, drawdowns, and BUY vs. SELL breakdown.',
  },
  {
    id: 'ai-assistant',
    label: 'AI Research Assistant',
    path: '/ai-assistant',
    icon: Bot,
    description: 'Ask Gemini evidence-grounded questions about historical signals, backtests, and market regimes.',
  },
  {
    id: 'journal',
    label: 'Research Journal',
    path: '/journal',
    icon: BookOpen,
    description: 'Personal research notes linked to historical signals and market observations.',
  },
  {
    id: 'settings',
    label: 'Settings',
    path: '/settings',
    icon: Settings,
    description: 'System health, API connection status, data provenance, and research guidelines.',
  },
];

/**
 * Technical verification, diagnostics, and model audit tools grouped cleanly
 * inside the Advanced Research area so primary navigation stays uncluttered.
 */
export const ADVANCED_NAV_ITEMS = [
  {
    id: 'advanced',
    label: 'Advanced Research',
    path: '/advanced',
    icon: FlaskConical,
    description: 'Hub for signal verification, model validation, diagnostics, and raw data inspection.',
  },
  {
    id: 'signal-inspector',
    label: 'Signal Verification',
    path: '/signal-inspector',
    icon: SearchCheck,
    description: 'Exact UTC timestamp lookup for historical signals and manual TradingView chart verification.',
  },
  {
    id: 'diagnostics',
    label: 'Strategy Diagnostics',
    path: '/diagnostics',
    icon: Activity,
    description: 'Monthly breakdown, cost sensitivity, regime attribution, outliers, and rolling stability.',
  },
  {
    id: 'market-regimes',
    label: 'Regime Model Lab',
    path: '/market-regimes',
    icon: Layers,
    description: 'Unsupervised K-Means regime clustering, transition matrices, and chronological fold validation.',
  },
  {
    id: 'research-data',
    label: 'Research Data Explorer',
    path: '/research',
    icon: Database,
    description: 'Unified context builder and raw data layer diagnostics across all connected modules.',
  },
];

export const ALL_NAV_ITEMS = [...PRIMARY_NAV_ITEMS, ...ADVANCED_NAV_ITEMS];
