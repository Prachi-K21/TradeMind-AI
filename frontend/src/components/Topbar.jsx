import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Menu, RefreshCw, Search, X } from 'lucide-react';
import { ADVANCED_NAV_ITEMS, PRIMARY_NAV_ITEMS } from '../config/navigation';
import { SUPPORTED_ASSETS } from '../config/assets';

function StatusDot({ status }) {
  if (status === 'online') {
    return <span className="h-2 w-2 rounded-full bg-signal-positive" aria-hidden="true" />;
  }
  if (status === 'offline') {
    return <span className="h-2 w-2 rounded-full bg-signal-negative" aria-hidden="true" />;
  }
  return <span className="h-2 w-2 rounded-full bg-signal-warning" aria-hidden="true" />;
}

export default function Topbar({ currentPage, health, onSelectAsset, onOpenMobile }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  const searchContainerRef = useRef(null);
  const searchInputRef = useRef(null);

  const { status, latencyMs, refresh } = health;
  const trimmedQuery = query.trim().toLowerCase();

  const allPages = useMemo(() => [...PRIMARY_NAV_ITEMS, ...ADVANCED_NAV_ITEMS], []);

  const searchResults = useMemo(() => {
    if (!trimmedQuery) {
      return { pages: PRIMARY_NAV_ITEMS, assets: SUPPORTED_ASSETS.filter((a) => a.isConnected) };
    }
    return {
      pages: allPages.filter(
        (item) =>
          item.label.toLowerCase().includes(trimmedQuery) ||
          item.description.toLowerCase().includes(trimmedQuery),
      ),
      assets: SUPPORTED_ASSETS.filter(
        (asset) =>
          asset.name.toLowerCase().includes(trimmedQuery) ||
          asset.symbol.toLowerCase().includes(trimmedQuery),
      ),
    };
  }, [trimmedQuery, allPages]);

  const hasResults = searchResults.pages.length > 0 || searchResults.assets.length > 0;

  useEffect(() => {
    function handlePointerDown(event) {
      if (searchContainerRef.current && !searchContainerRef.current.contains(event.target)) {
        setSearchFocused(false);
      }
    }

    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setSearchFocused(false);
        searchInputRef.current?.blur();
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        searchInputRef.current?.focus();
        setSearchFocused(true);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  const handleChoosePage = (path) => {
    navigate(path);
    setQuery('');
    setSearchFocused(false);
  };

  const handleChooseAsset = (symbol) => {
    onSelectAsset(symbol);
    setQuery('');
    setSearchFocused(false);
    if (currentPage.path !== '/' && currentPage.path !== '/markets') {
      navigate('/markets');
    }
  };

  const statusText =
    status === 'online'
      ? `Backend API Connected${latencyMs ? ` · ${latencyMs}ms` : ''}`
      : status === 'offline'
        ? 'Backend API Offline'
        : 'Checking Backend API…';

  const statusClasses =
    status === 'online'
      ? 'border-border-subtle bg-obsidian-900 text-slate-200'
      : status === 'offline'
        ? 'border-signal-negative/40 bg-signal-negative/10 text-red-200'
        : 'border-border-subtle bg-obsidian-900 text-slate-400';

  return (
    <header className="sticky top-0 z-30 flex h-15 shrink-0 items-center justify-between gap-4 border-b border-border-subtle/80 bg-obsidian-950/95 px-4 backdrop-blur sm:px-6">
      {/* Left: mobile menu button + current page title */}
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-md border border-border-subtle bg-obsidian-900 p-1.5 text-slate-300 transition-colors hover:border-slate-500 hover:text-slate-100 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>

        <h1 className="truncate text-sm font-semibold tracking-tight text-slate-100 sm:text-base">
          {currentPage.label}
        </h1>
      </div>

      {/* Center: clean quick navigation search */}
      <div ref={searchContainerRef} className="relative hidden w-full max-w-xs md:block">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
        <input
          ref={searchInputRef}
          type="text"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onFocus={() => setSearchFocused(true)}
          placeholder="Jump to page or market…"
          aria-label="Jump to page or market"
          className="h-8.5 w-full rounded-md border border-border-subtle bg-obsidian-900 pl-9 pr-14 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
        />
        {query ? (
          <button
            type="button"
            onClick={() => setQuery('')}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
            aria-label="Clear search"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : (
          <kbd className="quant-mono pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded border border-border-subtle bg-obsidian-950 px-1.5 py-0.5 text-[10px] text-slate-500">
            Ctrl K
          </kbd>
        )}

        {searchFocused && (
          <div className="absolute left-0 right-0 top-10 z-50 overflow-hidden rounded-lg border border-border-subtle bg-obsidian-900 shadow-subtle">
            {!hasResults ? (
              <div className="px-3.5 py-4 text-center text-xs text-slate-400">
                No matching pages or markets for &ldquo;{query}&rdquo;
              </div>
            ) : (
              <div className="max-h-72 overflow-y-auto divide-y divide-border-subtle/60">
                {searchResults.pages.length > 0 && (
                  <div className="p-2">
                    <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Pages
                    </div>
                    {searchResults.pages.map((page) => {
                      const Icon = page.icon;
                      return (
                        <button
                          key={page.id}
                          type="button"
                          onClick={() => handleChoosePage(page.path)}
                          className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-xs text-slate-200 transition-colors hover:bg-obsidian-800"
                        >
                          <Icon className="h-3.5 w-3.5 shrink-0 text-accent-purple" />
                          <span className="truncate font-medium">{page.label}</span>
                        </button>
                      );
                    })}
                  </div>
                )}

                {searchResults.assets.length > 0 && (
                  <div className="p-2">
                    <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Markets
                    </div>
                    {searchResults.assets.map((asset) => (
                      <button
                        key={asset.symbol}
                        type="button"
                        onClick={() => handleChooseAsset(asset.symbol)}
                        className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-xs text-slate-200 transition-colors hover:bg-obsidian-800"
                      >
                        <span className="font-medium">{asset.name}</span>
                        <span className="quant-mono text-[11px] text-accent-cyan-bright">
                          {asset.pair}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Right: backend connectivity separated clearly from historical market data */}
      <div className="flex items-center gap-2">
        <span
          className="hidden items-center rounded-md border border-accent-cyan/30 bg-accent-cyan/10 px-2 py-1.5 text-[11px] font-medium text-accent-cyan-bright md:inline-flex"
          title="Market prices and signals come from a static historical Coinbase BTC-USD 15m snapshot, not a live exchange stream."
        >
          Historical Data · Not Live
        </span>

        <Link
          to="/settings"
          className={`inline-flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors hover:border-slate-500 ${statusClasses}`}
          title="Local FastAPI backend connectivity only — does not mean Coinbase market prices are streaming live"
        >
          <StatusDot status={status} />
          <span className="quant-mono hidden sm:inline">{statusText}</span>
        </Link>

        <button
          type="button"
          onClick={refresh}
          disabled={status === 'loading'}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border-subtle bg-obsidian-900 text-slate-400 transition-colors hover:border-slate-500 hover:text-slate-100 disabled:opacity-50"
          title="Refresh connection status"
          aria-label="Refresh connection status"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${status === 'loading' ? 'animate-spin' : ''}`} />
        </button>
      </div>
    </header>
  );
}
