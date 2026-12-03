import { NavLink } from 'react-router-dom';
import { PanelLeftClose, PanelLeftOpen, X } from 'lucide-react';
import brandMarkUrl from '../assets/brand-mark.svg';
import { PRIMARY_NAV_ITEMS } from '../config/navigation';

function BrandMark({ collapsed }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-accent-purple/40 bg-accent-purple/15">
        <img
          src={brandMarkUrl}
          alt=""
          aria-hidden="true"
          className="h-4 w-4"
        />
      </div>
      {!collapsed && (
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold tracking-tight text-slate-100">
            TradeMind AI
          </div>
          <p className="truncate text-[11px] text-slate-400">Trading Intelligence</p>
        </div>
      )}
    </div>
  );
}

function SidebarContent({ collapsed, onToggleCollapse, onCloseMobile }) {
  return (
    <div className="flex h-full flex-col border-r border-border-subtle bg-obsidian-900">
      {/* Brand header */}
      <div
        className={`flex h-15 items-center border-b border-border-subtle ${
          collapsed ? 'justify-center px-2' : 'justify-between px-4'
        }`}
      >
        <BrandMark collapsed={collapsed} />

        {onCloseMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-obsidian-800 hover:text-slate-100 lg:hidden"
            aria-label="Close navigation sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          !collapsed && (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="hidden rounded-md p-1.5 text-slate-400 transition-colors hover:bg-obsidian-800 hover:text-slate-100 lg:inline-flex"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )
        )}
      </div>

      {/* Expand button when collapsed on desktop */}
      {collapsed && !onCloseMobile && (
        <div className="flex justify-center border-b border-border-subtle/70 py-2">
          <button
            type="button"
            onClick={onToggleCollapse}
            className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-obsidian-800 hover:text-slate-100"
            title="Expand sidebar"
            aria-label="Expand sidebar"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Primary navigation */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-4" aria-label="Main navigation">
        {!collapsed && (
          <div className="mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-500">
            Navigation
          </div>
        )}
        <ul className="space-y-1">
          {PRIMARY_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <li key={item.id}>
                <NavLink
                  to={item.path}
                  end={item.path === '/'}
                  onClick={onCloseMobile}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    [
                      'group relative flex items-center rounded-md text-[13px] font-medium transition-colors',
                      collapsed ? 'justify-center px-2 py-2.5' : 'gap-2.5 px-3 py-2',
                      isActive
                        ? 'bg-accent-purple/15 text-slate-100'
                        : 'text-slate-400 hover:bg-obsidian-800 hover:text-slate-100',
                    ].join(' ')
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <span
                          aria-hidden="true"
                          className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-r bg-accent-purple"
                        />
                      )}
                      <Icon
                        className={[
                          'h-4 w-4 shrink-0 transition-colors',
                          isActive
                            ? 'text-accent-purple'
                            : 'text-slate-500 group-hover:text-slate-300',
                        ].join(' ')}
                      />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </>
                  )}
                </NavLink>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Sidebar footer */}
      <div className="border-t border-border-subtle p-3">
        {collapsed ? (
          <div
            className="quant-mono text-center text-[10px] font-medium text-slate-500"
            title="Local Research Workspace · Version 0.1.0"
          >
            v0.1
          </div>
        ) : (
          <div className="rounded-md border border-border-subtle/80 bg-obsidian-950/60 px-3 py-2.5">
            <div className="text-xs font-medium text-slate-200">
              Local Research Workspace
            </div>
            <div className="quant-mono mt-0.5 flex items-center justify-between text-[11px] text-slate-400">
              <span>Version 0.1.0</span>
              <span className="text-accent-cyan-bright">Research</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}) {
  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-150 lg:block ${
          collapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="sticky top-0 h-screen">
          <SidebarContent
            collapsed={collapsed}
            onToggleCollapse={onToggleCollapse}
          />
        </div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 w-64 max-w-[82vw]">
            <SidebarContent collapsed={false} onCloseMobile={onCloseMobile} />
          </div>
        </div>
      )}
    </>
  );
}
