import { useEffect } from 'react';
import { AlertTriangle, Loader2, Play, X } from 'lucide-react';

/**
 * Accessible dark-themed confirmation modal protecting against accidental
 * retraining and overwriting of the persisted B8.1 market-regime artifact.
 */
export default function ConfirmTrainDialog({
  open,
  training,
  selectedKLabel,
  currentModelSummary,
  onCancel,
  onConfirm,
}) {
  useEffect(() => {
    if (!open) return undefined;
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !training) {
        onCancel();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, training, onCancel]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-train-dialog-title"
      aria-describedby="confirm-train-dialog-desc"
    >
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/75 backdrop-blur-[1px]"
        onClick={() => {
          if (!training) onCancel();
        }}
        aria-hidden="true"
      />

      {/* Dialog Panel */}
      <div className="quant-panel-elevated relative z-10 max-h-[90vh] w-full max-w-md overflow-y-auto p-5 shadow-subtle">
        <div className="flex items-start justify-between gap-3 border-b border-border-subtle pb-3.5">
          <div className="flex items-start gap-2.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-signal-warning/40 bg-signal-warning/15 text-signal-warning">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div>
              <h2
                id="confirm-train-dialog-title"
                className="text-sm font-semibold text-slate-100"
              >
                Confirm Model Training &amp; Overwrite
              </h2>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Review before running explicit K-Means regime training.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onCancel}
            disabled={training}
            aria-label="Close confirmation dialog"
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-obsidian-800 hover:text-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Selected Configuration Summary */}
        <div className="mt-3.5 rounded-lg border border-border-subtle/80 bg-obsidian-950/75 px-3.5 py-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-slate-400">Training Mode</span>
            <span className="quant-mono font-medium text-accent-cyan-bright">{selectedKLabel}</span>
          </div>
          {currentModelSummary && (
            <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle/60 pt-1.5">
              <span className="text-slate-400">Current Persisted Model</span>
              <span className="quant-mono text-[11px] text-slate-300">{currentModelSummary}</span>
            </div>
          )}
        </div>

        {/* Explicit Overwrite & Scope Disclosures */}
        <div id="confirm-train-dialog-desc" className="mt-3.5 space-y-2 text-xs text-slate-300">
          <ul className="list-disc space-y-1.5 pl-4 leading-relaxed text-slate-300">
            <li>
              Training will run using the available static <strong>historical Coinbase BTC-USD 15m dataset</strong>.
            </li>
            <li>
              This operation <strong>may replace the currently persisted model artifact</strong> on disk.
            </li>
            <li>
              Existing cluster assignments, transition matrices, and regime results{' '}
              <strong>may change</strong> after retraining.
            </li>
            <li>
              This research action <strong>does not execute trades</strong> or connect to a live market feed.
            </li>
          </ul>
        </div>

        {/* Active Loading Feedback */}
        {training && (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 flex items-center gap-2.5 rounded-lg border border-accent-purple/40 bg-accent-purple/10 px-3.5 py-2.5 text-xs text-purple-100"
          >
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-accent-purple" />
            <span>Training and saving K-Means regime model… Please wait.</span>
          </div>
        )}

        {/* Action Buttons */}
        <div className="mt-5 flex flex-wrap items-center justify-end gap-2.5 border-t border-border-subtle pt-4">
          <button
            type="button"
            onClick={onCancel}
            disabled={training}
            className="inline-flex h-9 items-center justify-center rounded-md border border-border-subtle bg-obsidian-900 px-3.5 text-xs font-medium text-slate-200 transition-colors hover:border-slate-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            Cancel
          </button>

          <button
            type="button"
            onClick={onConfirm}
            disabled={training}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md bg-accent-purple px-4 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover disabled:cursor-not-allowed disabled:opacity-60"
          >
            {training ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Training…
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                Confirm &amp; Train
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
