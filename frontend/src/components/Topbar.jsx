import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, Menu, RefreshCw, Search, X } from 'lucide-react';
import { ALL_NAV_ITEMS } from '../config/navigation';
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

export default function Topbar({
  currentPage,
  health,
  onSelectAsset,
  onOpenMobile,
}) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const searchContainerRef = useRef(null);
  const searchInputRef = useRef(null);
  const notifContainerRef = useRef(null);

  const { status, latencyMs, refresh } = health;

  const trimmedQuery = query.trim().toLowerCase();

  const searchResults = useMemo(() => {
    if (!trimmedQuery) {
      return { pages: ALL_NAV_ITEMS.slice(0, 5), assets: SUPPORTED_ASSETS };
    }
    return {
      pages: ALL_NAV_ITEMS.filter(
        (item) =>
          item.label.toLowerCase().includes(trimmedQuery) ||
          item.description.toLowerCase().includes(trimmedQuery)
      ),
      assets: SUPPORTED_ASSETS.filter(
        (asset) =>
          asset.name.toLowerCase().includes(trimmedQuery) ||
          asset.symbol.toLowerCase().includes(trimmedQuery) ||
          asset.assetClass.toLowerCase().includes(trimmedQuery)
      ),
    };
  }, [trimmedQuery]);

  const hasResults = searchResults.pages.length > 0 || searchResults.assets.length > 0;

  // Close popovers on outside click and support Escape / Ctrl+K
  useEffect(() => {
    function handlePointerDown(event) {
      if (
        searchContainerRef.current &&
        !searchContainerRef.current.contains(event.target)
      ) {
        setSearchFocused(false);
      }
      if (
        notifContainerRef.current &&
        !notifContainerRef.current.contains(event.target)
      ) {
        setNotificationsOpen(false);
      }
    }

    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setSearchFocused(false);
        setNotificationsOpen(false);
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
      navigate('/');
    }
  };

  const statusText =
    status === 'online'
      ? `API Online${latencyMs ? ` · ${latencyMs}ms` : ''}`
      : status === 'offline'
        ? 'API Offline'
        : 'Checking…';

  const statusClasses =
    status === 'online'
      ? 'border-signal-positive/35 bg-signal-positive/10 text-emerald-300'
      : status === 'offline'
        ? 'border-signal-negative/35 bg-signal-negative/10 text-red-300'
        : 'border-border-subtle bg-obsidian-800 text-slate-300';

  const systemNotifications = [
    {
      id: 'api',
      title: status === 'online' ? 'FastAPI Backend Connected' : 'FastAPI Backend Unreachable',
      detail:
        status === 'online'
          ? `Health endpoint responding normally (${latencyMs ?? '—'} ms).`
          : 'Start Uvicorn on 127.0.0.1:8000 to enable backend checks.',
      tone: status === 'online' ? 'positive' : 'negative',
    },
    {
      id: 'data',
      title: 'Market Data Connectors Pending',
      detail: 'Live price feeds are not connected yet. All charts clearly label DEMO data.',
      tone: 'neutral',
    },
  ];

  return (
    <header className="sticky top-0 z-30 flex h-15 shrink-0 items-center justify-between gap-3 border-b border-border-subtle bg-obsidian-950/95 px-4 backdrop-blur sm:px-6">
      {/* Left: mobile menu button + current page title */}
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-md border border-border-subtle bg-obsidian-800 p-1.5 text-slate-300 transition-colors hover:border-slate-500 hover:text-slate-100 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex min-w-0 items-center gap-2">
          <h1 className="truncate text-sm font-semibold text-slate-100 sm:text-base">
            {currentPage.label}
          </h1>
          <span className="hidden rounded border border-border-subtle bg-obsidian-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-400 xl:inline-block">
            {currentPage.moduleTag}
          </span>
        </div>
      </div>

      {/* Center: interactive search field */}
      <div ref={searchContainerRef} className="relative hidden w-full max-w-sm md:block">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
        <input
          ref={searchInputRef}
          type="text"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onFocus={() => setSearchFocused(true)}
          placeholder="Search assets or modules…"
          aria-label="Search assets or modules"
          className="h-8.5 w-full rounded-md border border-border-subtle bg-obsidian-800 pl-9 pr-14 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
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
          <kbd className="quant-mono pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded border border-border-subtle bg-obsidian-900 px-1.5 py-0.5 text-[10px] text-slate-500">
            Ctrl K
          </kbd>
        )}

        {searchFocused && (
          <div className="absolute left-0 right-0 top-10 z-50 overflow-hidden rounded-lg border border-border-subtle bg-obsidian-800 shadow-subtle">
            {!hasResults ? (
              <div className="px-3.5 py-4 text-center text-xs text-slate-400">
                No matching modules or assets for &ldquo;{query}&rdquo;
              </div>
            ) : (
              <div className="max-h-72 overflow-y-auto divide-y divide-border-subtle/70">
                {searchResults.assets.length > 0 && (
                  <div className="p-2">
                    <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Assets
                    </div>
                    {searchResults.assets.map((asset) => (
                      <button
                        key={asset.symbol}
                        type="button"
                        onClick={() => handleChooseAsset(asset.symbol)}
                        className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-xs text-slate-200 transition-colors hover:bg-obsidian-750"
                      >
                        <span className="font-medium">{asset.name}</span>
                        <span className="quant-mono text-[11px] text-accent-cyan-bright">
                          {asset.symbol}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {searchResults.pages.length > 0 && (
                  <div className="p-2">
                    <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      Modules
                    </div>
                    {searchResults.pages.map((page) => {
                      const Icon = page.icon;
                      return (
                        <button
                          key={page.id}
                          type="button"
                          onClick={() => handleChoosePage(page.path)}
                          className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-slate-200 transition-colors hover:bg-obsidian-750"
                        >
                          <Icon className="h-3.5 w-3.5 shrink-0 text-accent-purple" />
                          <span className="truncate font-medium">{page.label}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Right: system status, notifications, user avatar */}
      <div className="flex items-center gap-2">
        <Link
          to="/settings"
          className={`inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs font-medium transition-opacity hover:opacity-90 ${statusClasses}`}
          title="View backend API health diagnostics"
        >
          <StatusDot status={status} />
          <span className="quant-mono hidden sm:inline">{statusText}</span>
          <span className="quant-mono sm:hidden">
            {status === 'online' ? 'OK' : status === 'offline' ? 'OFF' : '...'}
          </span>
        </Link>

        <button
          type="button"
          onClick={refresh}
          disabled={status === 'loading'}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border-subtle bg-obsidian-800 text-slate-400 transition-colors hover:border-slate-500 hover:text-slate-100 disabled:opacity-50"
          title="Refresh system health"
          aria-label="Refresh system health"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${status === 'loading' ? 'animate-spin' : ''}`} />
        </button>

        {/* Notifications popover */}
        <div ref={notifContainerRef} className="relative">
          <button
            type="button"
            onClick={() => setNotificationsOpen((prev) => !prev)}
            className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border border-border-subtle bg-obsidian-800 text-slate-400 transition-colors hover:border-slate-500 hover:text-slate-100"
            aria-label="System notifications"
            aria-expanded={notificationsOpen}
          >
            <Bell className="h-3.5 w-3.5" />
            <span
              aria-hidden="true"
              className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-accent-cyan-bright"
            />
          </button>

          {notificationsOpen && (
            <div className="absolute right-0 top-10 z-50 w-72 overflow-hidden rounded-lg border border-border-subtle bg-obsidian-800 shadow-subtle">
              <div className="flex items-center justify-between border-b border-border-subtle px-3.5 py-2.5">
                <span className="text-xs font-semibold text-slate-100">
                  System Notices
                </span>
                <span className="quant-mono text-[10px] text-slate-400">
                  {systemNotifications.length} items
                </span>
              </div>
              <div className="divide-y divide-border-subtle/70">
                {systemNotifications.map((notice) => (
                  <div key={notice.id} className="px-3.5 py-3">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          notice.tone === 'positive'
                            ? 'bg-signal-positive'
                            : notice.tone === 'negative'
                              ? 'bg-signal-negative'
                              : 'bg-accent-cyan-bright'
                        }`}
                      />
                      <span className="text-xs font-medium text-slate-100">
                        {notice.title}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                      {notice.detail}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* User avatar placeholder */}
        <Link
          to="/settings"
          className="inline-flex h-8 items-center gap-2 rounded-md border border-border-subtle bg-obsidian-800 px-2 text-xs text-slate-200 transition-colors hover:border-accent-purple/60"
          title="Local Research User · Settings"
        >
          <span className="flex h-5 w-5 items-center justify-center rounded bg-accent-purple/20 text-[10px] font-semibold text-purple-300">
            RQ
          </span>
          <span className="hidden text-xs font-medium text-slate-300 xl:inline">
            Researcher
          </span>
        </Link>
      </div>
    </header>
  );
}
