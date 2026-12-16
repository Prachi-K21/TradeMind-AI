import { Loader2 } from 'lucide-react';

/**
 * Consistent dark-themed Suspense fallback shown inside DashboardLayout
 * while a lazy-loaded route chunk is fetched.
 */
export default function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="quant-panel flex min-h-[320px] flex-col items-center justify-center gap-3 p-8 text-xs text-slate-400"
    >
      <Loader2 className="h-5 w-5 animate-spin text-accent-purple" />
      <span>Loading workspace view…</span>
    </div>
  );
}
