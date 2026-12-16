import { Component } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

/**
 * Error boundary wrapping lazy-loaded route views so chunk-fetch or render
 * failures present a clean recovery UI instead of a blank screen.
 * Automatically resets when `resetKey` (e.g. route pathname) changes.
 */
export default class RouteErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: null };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'Unable to load this page module.',
    };
  }

  componentDidUpdate(prevProps) {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, errorMessage: null });
    }
  }

  handleReload = () => {
    window.location.reload();
  };

  handleRetry = () => {
    this.setState({ hasError: false, errorMessage: null });
  };

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const isChunkError =
      /dynamically imported module|chunk|loading css chunk|failed to fetch/i.test(
        this.state.errorMessage || '',
      );

    return (
      <section
        role="alert"
        className="quant-panel mx-auto my-6 max-w-lg p-6 text-center text-xs"
      >
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg border border-signal-warning/40 bg-signal-warning/15 text-signal-warning">
          <AlertTriangle className="h-5 w-5" />
        </div>
        <h2 className="mt-3 text-sm font-semibold text-slate-100">
          {isChunkError ? 'Page Module Failed to Load' : 'Something Went Wrong'}
        </h2>
        <p className="mt-1.5 leading-relaxed text-slate-400">
          {isChunkError
            ? 'A page chunk could not be fetched. Check your connection or reload the application to fetch the latest bundle.'
            : this.state.errorMessage}
        </p>
        <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
          <button
            type="button"
            onClick={this.handleRetry}
            className="inline-flex h-8.5 items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3.5 text-xs font-medium text-slate-200 transition-colors hover:border-slate-500 hover:text-white"
          >
            Try Again
          </button>
          <button
            type="button"
            onClick={this.handleReload}
            className="inline-flex h-8.5 items-center gap-1.5 rounded-md bg-accent-purple px-3.5 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Reload Page
          </button>
        </div>
      </section>
    );
  }
}
