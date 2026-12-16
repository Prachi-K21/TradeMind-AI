import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  Edit3,
  Eye,
  Loader2,
  MessageSquare,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  X,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import {
  createResearchConversation,
  createResearchJournalEntry,
  deleteResearchJournalEntry,
  fetchResearchConversationDetail,
  fetchResearchConversations,
  fetchResearchCurrentRegime,
  fetchResearchJournal,
  fetchResearchOverview,
  fetchResearchPerformance,
  fetchResearchSignalContext,
  fetchResearchSignals,
  updateResearchJournalEntry,
} from '../services/api';
import { fmtNum, fmtPct, fmtUsd } from '../utils/formatters';

function directionPill(dir) {
  if (dir === 'BUY') return 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300';
  if (dir === 'SELL') return 'border-signal-negative/40 bg-signal-negative/15 text-red-300';
  return 'border-border-subtle bg-obsidian-950 text-slate-300';
}

export default function ResearchWorkspacePage() {
  // Core overview, performance, regime states
  const [exitProfile, setExitProfile] = useState('scaled_33_33_34');
  const [coreLoading, setCoreLoading] = useState(true);
  const [coreError, setCoreError] = useState(null);
  const [overview, setOverview] = useState(null);
  const [performance, setPerformance] = useState(null);
  const [currentRegime, setCurrentRegime] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  // Historical signals search & pagination
  const [sigDirection, setSigDirection] = useState('');
  const [sigSearch, setSigSearch] = useState('');
  const [sigQuery, setSigQuery] = useState('');
  const [sigOffset, setSigOffset] = useState(0);
  const sigLimit = 10;
  const [sigLoading, setSigLoading] = useState(true);
  const [sigError, setSigError] = useState(null);
  const [signalsPage, setSignalsPage] = useState(null);

  // Unified signal context inspector
  const [selectedSignalId, setSelectedSignalId] = useState(null);
  const [ctxLoading, setCtxLoading] = useState(false);
  const [ctxError, setCtxError] = useState(null);
  const [signalContext, setSignalContext] = useState(null);

  // Research Journal CRUD state
  const [journalSearch, setJournalSearch] = useState('');
  const [journalDirFilter, setJournalDirFilter] = useState('');
  const [journalLoading, setJournalLoading] = useState(true);
  const [journalError, setJournalError] = useState(null);
  const [journalPage, setJournalPage] = useState(null);
  const [journalTick, setJournalTick] = useState(0);

  const [editingEntryId, setEditingEntryId] = useState(null);
  const [formTitle, setFormTitle] = useState('');
  const [formContent, setFormContent] = useState('');
  const [formSignalId, setFormSignalId] = useState('');
  const [formDirection, setFormDirection] = useState('OBSERVATION');
  const [formTags, setFormTags] = useState('');
  const [savingJournal, setSavingJournal] = useState(false);

  // Persisted SQLite conversation threads shared with the B9.2 AI Research Assistant
  const [convLoading, setConvLoading] = useState(true);
  const [convError, setConvError] = useState(null);
  const [conversationsPage, setConversationsPage] = useState(null);
  const [selectedConv, setSelectedConv] = useState(null);
  const [newConvTitle, setNewConvTitle] = useState('');
  const [creatingConv, setCreatingConv] = useState(false);
  const [convTick, setConvTick] = useState(0);

  // 1. Load Overview, Performance, Current Regime
  useEffect(() => {
    const controller = new AbortController();
    setCoreLoading(true);
    setCoreError(null);

    Promise.all([
      fetchResearchOverview({ signal: controller.signal }),
      fetchResearchPerformance({
        exitProfile,
        includeDiagnostics: false,
        includeRegimeAttribution: true,
        signal: controller.signal,
      }),
      fetchResearchCurrentRegime({ signal: controller.signal }),
    ])
      .then(([ov, perf, reg]) => {
        setOverview(ov);
        setPerformance(perf);
        setCurrentRegime(reg);
        setCoreLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setCoreError(err?.message || 'Failed to load Research Data Layer overview.');
        setCoreLoading(false);
      });

    return () => controller.abort();
  }, [exitProfile, reloadTick]);

  // 2. Load Paginated Historical Signals
  useEffect(() => {
    const controller = new AbortController();
    setSigLoading(true);
    setSigError(null);

    fetchResearchSignals({
      direction: sigDirection,
      search: sigQuery,
      limit: sigLimit,
      offset: sigOffset,
      signal: controller.signal,
    })
      .then((res) => {
        setSignalsPage(res);
        setSigLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setSigError(err?.message || 'Failed to load historical signals.');
        setSigLoading(false);
      });

    return () => controller.abort();
  }, [sigDirection, sigQuery, sigOffset, reloadTick]);

  // 3. Load Unified Signal Context when a signal is selected
  useEffect(() => {
    if (!selectedSignalId) {
      setSignalContext(null);
      return undefined;
    }
    const controller = new AbortController();
    setCtxLoading(true);
    setCtxError(null);

    fetchResearchSignalContext({
      signalId: selectedSignalId,
      exitProfile,
      signal: controller.signal,
    })
      .then((ctx) => {
        setSignalContext(ctx);
        setCtxLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setCtxError(err?.message || 'Failed to build signal research context.');
        setCtxLoading(false);
      });

    return () => controller.abort();
  }, [selectedSignalId, exitProfile, journalTick]);

  // 4. Load SQLite Research Journal
  useEffect(() => {
    const controller = new AbortController();
    setJournalLoading(true);
    setJournalError(null);

    fetchResearchJournal({
      search: journalSearch,
      direction: journalDirFilter,
      limit: 20,
      offset: 0,
      signal: controller.signal,
    })
      .then((res) => {
        setJournalPage(res);
        setJournalLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setJournalError(err?.message || 'Failed to load research journal.');
        setJournalLoading(false);
      });

    return () => controller.abort();
  }, [journalSearch, journalDirFilter, journalTick, reloadTick]);

  // 5. Load SQLite Conversations
  useEffect(() => {
    const controller = new AbortController();
    setConvLoading(true);
    setConvError(null);

    fetchResearchConversations({ limit: 15, offset: 0, signal: controller.signal })
      .then((res) => {
        setConversationsPage(res);
        setConvLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setConvError(err?.message || 'Failed to load persisted conversations.');
        setConvLoading(false);
      });

    return () => controller.abort();
  }, [convTick, reloadTick]);

  const resetJournalForm = useCallback(() => {
    setEditingEntryId(null);
    setFormTitle('');
    setFormContent('');
    setFormSignalId('');
    setFormDirection('OBSERVATION');
    setFormTags('');
  }, []);

  async function handleSaveJournal(e) {
    e.preventDefault();
    if (!formTitle.trim() || !formContent.trim()) return;
    setSavingJournal(true);
    setJournalError(null);

    const parsedTags = formTags
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    const payload = {
      title: formTitle.trim(),
      content: formContent.trim(),
      signal_id: formSignalId.trim() || null,
      symbol: 'COINBASE:BTCUSD',
      direction: formDirection,
      tags: parsedTags,
    };

    try {
      if (editingEntryId !== null) {
        await updateResearchJournalEntry(editingEntryId, payload);
      } else {
        await createResearchJournalEntry(payload);
      }
      resetJournalForm();
      setJournalTick((t) => t + 1);
      setReloadTick((t) => t + 1);
    } catch (err) {
      setJournalError(err?.message || 'Failed to save journal entry.');
    } finally {
      setSavingJournal(false);
    }
  }

  function handleEditJournal(entry) {
    setEditingEntryId(entry.id);
    setFormTitle(entry.title);
    setFormContent(entry.content);
    setFormSignalId(entry.signal_id || '');
    setFormDirection(entry.direction || 'OBSERVATION');
    setFormTags((entry.tags || []).join(', '));
  }

  async function handleDeleteJournal(entryId) {
    setJournalError(null);
    try {
      await deleteResearchJournalEntry(entryId);
      if (editingEntryId === entryId) resetJournalForm();
      setJournalTick((t) => t + 1);
      setReloadTick((t) => t + 1);
    } catch (err) {
      setJournalError(err?.message || 'Failed to delete journal entry.');
    }
  }

  async function handleCreateConversation(e) {
    e.preventDefault();
    if (!newConvTitle.trim()) return;
    setCreatingConv(true);
    setConvError(null);
    try {
      const created = await createResearchConversation({ title: newConvTitle.trim() });
      setNewConvTitle('');
      setSelectedConv(created);
      setConvTick((t) => t + 1);
      setReloadTick((t) => t + 1);
    } catch (err) {
      setConvError(err?.message || 'Failed to create conversation record.');
    } finally {
      setCreatingConv(false);
    }
  }

  async function handleSelectConversation(convId) {
    setConvError(null);
    try {
      const detail = await fetchResearchConversationDetail(convId);
      setSelectedConv(detail);
    } catch (err) {
      setConvError(err?.message || 'Failed to load conversation messages.');
    }
  }

  const baseline = performance?.baseline_cost_adjusted;
  const zeroCost = performance?.zero_cost;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accent-purple">
              Module B9.1
            </span>
            <span className="rounded border border-accent-cyan/40 bg-accent-cyan/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accent-cyan-bright">
              Research Data Layer · Grounds B9.2 AI Assistant
            </span>
            <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-signal-warning">
              Educational &amp; Research Only
            </span>
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
            Research Workspace &amp; Unified Data Layer
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">
            Validated, traceable research context unifying Module B6 historical signals, persisted
            Module B5 backtest accounting, Module B8.1 market regimes, and SQLite journal &amp;
            conversation persistence — zero fabricated records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Backtest exit profile"
            value={exitProfile}
            onChange={(e) => setExitProfile(e.target.value)}
            className="h-9 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 text-xs font-medium text-slate-200 focus:border-accent-purple focus:outline-none"
          >
            <option value="scaled_33_33_34">B5 Profile: Scaled 33/33/34</option>
            <option value="t1_full">B5 Profile: T1 Full Exit</option>
            <option value="t2_full">B5 Profile: T2 Full Exit</option>
          </select>

          <button
            type="button"
            onClick={() => setReloadTick((t) => t + 1)}
            disabled={coreLoading}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3 text-xs font-medium text-slate-200 hover:border-accent-cyan/50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${coreLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Global Core Error */}
      {coreError && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-sm text-red-200"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-signal-negative" />
          <div>
            <div className="font-semibold text-red-100">Research Data Layer Error</div>
            <p className="mt-0.5 text-xs text-red-200/90">{coreError}</p>
          </div>
        </div>
      )}

      {/* 1. Research Overview */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-100">1. Research Overview</h2>
          <span className="quant-mono text-xs text-slate-400">
            Feed: {overview?.data_source || 'COINBASE:BTC-USD'} ({overview?.timeframe || '15m'}) ·
            Parity: UNVERIFIED
          </span>
        </div>

        {coreLoading ? (
          <div className="quant-panel flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
            Loading Research Data Layer telemetry…
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Historical Signals (B6)"
                value={
                  overview?.signal_summary?.available
                    ? `${overview.signal_summary.total_signals.toLocaleString()} Setups`
                    : 'Unavailable'
                }
                subtext={
                  overview?.signal_summary?.available
                    ? `${overview.signal_summary.buy_signals} BUY · ${overview.signal_summary.sell_signals} SELL · ${overview.signal_summary.total_bars?.toLocaleString()} bars`
                    : 'Coinbase 15m CSV missing'
                }
                badge="TradingView Parity: UNVERIFIED"
                badgeTone="warning"
                icon={Database}
                monoValue
              />
              <MetricCard
                label="B5 Combined Return"
                value={
                  overview?.performance_headline
                    ? fmtPct(overview.performance_headline.combined_net_return_pct)
                    : 'Unavailable'
                }
                subtext={
                  overview?.performance_headline
                    ? `PF ${fmtNum(overview.performance_headline.combined_profit_factor, 3)} · Max DD ${fmtPct(overview.performance_headline.combined_max_drawdown_pct)} · Zero-Cost ${fmtPct(overview.performance_headline.zero_cost_combined_net_return_pct)}`
                    : 'B5 artifact missing'
                }
                badge="Full-History · Cost-Adjusted"
                badgeTone="negative"
                icon={Activity}
                monoValue
              />
              <MetricCard
                label="Current Regime (B8.1)"
                value={currentRegime?.available ? currentRegime.label : 'Unavailable'}
                subtext={
                  currentRegime?.available
                    ? `Trend: ${currentRegime.trend_classification} · Vol: ${currentRegime.volatility_classification}`
                    : currentRegime?.unavailability_reason || 'B8.1 model unavailable'
                }
                badge={
                  currentRegime?.available
                    ? `B8.1 K=${currentRegime.n_clusters} · Non-Predictive`
                    : 'No B8 Fallback'
                }
                badgeTone={currentRegime?.available ? 'cyan' : 'warning'}
                icon={Cpu}
              />
              <MetricCard
                label="Research Persistence"
                value={`${overview?.journal_stats?.total_entries ?? 0} Notes · ${overview?.conversation_stats?.total_conversations ?? 0} Threads`}
                subtext={`Signal-linked notes: ${overview?.journal_stats?.signal_linked_entries ?? 0} · Stored messages: ${overview?.conversation_stats?.total_messages ?? 0}`}
                badge="SQLite Parameterized Storage"
                badgeTone="purple"
                icon={BookOpen}
                monoValue
              />
            </div>

            {/* Connected Data Sources Strip */}
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
              {(overview?.data_sources || []).map((src) => (
                <div
                  key={src.module}
                  className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-200">{src.module}</span>
                    <span
                      className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                        src.available
                          ? 'border-signal-positive/40 bg-signal-positive/10 text-emerald-300'
                          : 'border-signal-warning/40 bg-signal-warning/10 text-amber-300'
                      }`}
                    >
                      {src.available ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : (
                        <AlertTriangle className="h-3 w-3" />
                      )}
                      {src.available ? 'Connected' : 'Unavailable'}
                    </span>
                  </div>
                  <div className="mt-1 font-medium text-slate-300">{src.name}</div>
                  <div className="mt-1 text-[11px] text-slate-400">{src.detail}</div>
                </div>
              ))}
            </div>
          </>
        )}
      </section>

      {/* 2. Historical Signal Search & Unified Context Inspector */}
      <section className="quant-panel p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              2. Historical Signal Search &amp; Context Builder (Module B6 Reuse)
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Browse historical SmartTrend v1.2 signals on COINBASE:BTCUSD (15m) and inspect the
              structured research context used to ground the AI Research Assistant.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSigOffset(0);
              setSigQuery(sigSearch.trim());
            }}
            className="flex flex-wrap items-center gap-2"
          >
            <select
              aria-label="Filter signals by direction"
              value={sigDirection}
              onChange={(e) => {
                setSigOffset(0);
                setSigDirection(e.target.value);
              }}
              className="h-8 rounded border border-border-subtle bg-obsidian-900 px-2 text-xs text-slate-200"
            >
              <option value="">All Directions</option>
              <option value="BUY">BUY Only</option>
              <option value="SELL">SELL Only</option>
            </select>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={sigSearch}
                onChange={(e) => setSigSearch(e.target.value)}
                placeholder="ID (ST-0001) or YYYY-MM-DD"
                className="h-8 w-52 rounded border border-border-subtle bg-obsidian-900 pl-8 pr-2.5 text-xs text-slate-200 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
              />
            </div>

            <button
              type="submit"
              className="h-8 rounded bg-accent-purple px-3 text-xs font-semibold text-white hover:bg-accent-purple-hover"
            >
              Search
            </button>
          </form>
        </div>

        {sigError && (
          <div className="mt-3 rounded border border-signal-negative/40 bg-signal-negative/10 px-3 py-2 text-xs text-red-200">
            {sigError}
          </div>
        )}

        {sigLoading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
            Loading historical signals…
          </div>
        ) : signalsPage?.items?.length ? (
          <>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[820px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-2">Signal ID</th>
                    <th className="px-2 py-2">UTC Timestamp</th>
                    <th className="px-2 py-2">Dir</th>
                    <th className="px-2 py-2 text-right">Entry</th>
                    <th className="px-2 py-2 text-right">Stop Loss</th>
                    <th className="px-2 py-2 text-right">T1 / T2 / T3</th>
                    <th className="px-2 py-2 text-right">RSI / ATR</th>
                    <th className="px-2 py-2">15m / 1H / 4H</th>
                    <th className="py-2 pl-2 text-right">Context</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {signalsPage.items.map((sig) => (
                    <tr
                      key={sig.signal_id}
                      className={
                        selectedSignalId === sig.signal_id ? 'bg-accent-purple/10' : 'hover:bg-obsidian-900/50'
                      }
                    >
                      <td className="quant-mono py-2 pr-2 font-semibold text-accent-cyan-bright">
                        {sig.signal_id}
                      </td>
                      <td className="quant-mono px-2 py-2 text-slate-300">{sig.timestamp_utc}</td>
                      <td className="px-2 py-2">
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${directionPill(sig.direction)}`}
                        >
                          {sig.direction}
                        </span>
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-100">
                        {fmtUsd(sig.entry)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-red-300">
                        {fmtUsd(sig.stop_loss)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-emerald-300">
                        {fmtUsd(sig.t1)} / {fmtUsd(sig.t2)} / {fmtUsd(sig.t3)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">
                        {fmtNum(sig.rsi_14, 1)} / {fmtNum(sig.atr_14, 1)}
                      </td>
                      <td className="px-2 py-2 text-[11px] text-slate-300">
                        {sig.trend_15m} · {sig.trend_1h} · {sig.trend_4h}
                      </td>
                      <td className="py-2 pl-2 text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedSignalId(sig.signal_id)}
                          className="inline-flex items-center gap-1 rounded border border-accent-cyan/40 bg-accent-cyan/10 px-2 py-1 text-[11px] font-medium text-accent-cyan-bright hover:bg-accent-cyan/20"
                        >
                          <Eye className="h-3 w-3" />
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
              <span>
                Showing {sigOffset + 1}–{Math.min(sigOffset + sigLimit, signalsPage.total)} of{' '}
                {signalsPage.total.toLocaleString()} signals ({signalsPage.symbol} ·{' '}
                {signalsPage.timeframe})
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={sigOffset === 0}
                  onClick={() => setSigOffset((o) => Math.max(0, o - sigLimit))}
                  className="inline-flex h-7 items-center gap-1 rounded border border-border-subtle bg-obsidian-900 px-2 text-slate-200 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev
                </button>
                <button
                  type="button"
                  disabled={sigOffset + sigLimit >= signalsPage.total}
                  onClick={() => setSigOffset((o) => o + sigLimit)}
                  className="inline-flex h-7 items-center gap-1 rounded border border-border-subtle bg-obsidian-900 px-2 text-slate-200 disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="mt-4 rounded border border-border-subtle bg-obsidian-900/50 p-6 text-center text-xs text-slate-400">
            No historical signals matched the current filter.
          </div>
        )}

        {/* Unified Context Builder Panel */}
        {selectedSignalId && (
          <div className="mt-5 rounded-lg border border-accent-purple/40 bg-obsidian-950/90 p-4">
            <div className="flex items-center justify-between gap-2 border-b border-border-subtle pb-2.5">
              <div>
                <span className="text-xs font-semibold text-accent-purple">
                  Unified Research Context · {selectedSignalId}
                </span>
                <p className="text-[11px] text-slate-400">
                  Structured provenance-tagged payload used by the B9.2 Gemini AI Research Assistant.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setFormSignalId(selectedSignalId);
                    if (signalContext?.signal?.direction) {
                      setFormDirection(signalContext.signal.direction);
                    }
                  }}
                  className="rounded border border-accent-cyan/40 bg-accent-cyan/10 px-2.5 py-1 text-[11px] font-medium text-accent-cyan-bright hover:bg-accent-cyan/20"
                >
                  Link to Journal Draft
                </button>
                <button
                  type="button"
                  aria-label="Close signal context"
                  onClick={() => setSelectedSignalId(null)}
                  className="rounded p-1 text-slate-400 hover:text-slate-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {ctxLoading ? (
              <div className="flex items-center gap-2 py-6 text-xs text-slate-400">
                <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
                Assembling causal signal, B8.1 regime, and B5 backtest context…
              </div>
            ) : ctxError ? (
              <div className="mt-3 text-xs text-red-300">{ctxError}</div>
            ) : signalContext ? (
              <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-3 text-xs">
                <div className="rounded border border-border-subtle bg-obsidian-900/70 p-3 space-y-1">
                  <div className="quant-label">Historical Signal &amp; Indicators</div>
                  <div className="quant-mono text-slate-200">
                    {signalContext.signal.direction} @ {fmtUsd(signalContext.signal.entry)} (SL{' '}
                    {fmtUsd(signalContext.signal.stop_loss)})
                  </div>
                  <div className="quant-mono text-[11px] text-slate-400">
                    UTC: {signalContext.signal.timestamp_utc} · Bar #{signalContext.signal.bar_index}
                  </div>
                  <div className="quant-mono text-[11px] text-slate-300">
                    RSI {fmtNum(signalContext.indicators.rsi_14, 2)} · MACD{' '}
                    {signalContext.indicators.macd_status} · ATR{' '}
                    {fmtNum(signalContext.indicators.atr_14, 2)}
                  </div>
                  <div className="text-[11px] text-amber-300">
                    Status: {signalContext.signal.verification_status}
                  </div>
                </div>

                <div className="rounded border border-border-subtle bg-obsidian-900/70 p-3 space-y-1">
                  <div className="quant-label">Contemporaneous B8.1 Regime</div>
                  {signalContext.associated_market_regime?.available ? (
                    <>
                      <div className="font-semibold text-slate-100">
                        {signalContext.associated_market_regime.label}
                      </div>
                      <div className="text-[11px] text-slate-300">
                        Trend: {signalContext.associated_market_regime.trend_classification} · Vol:{' '}
                        {signalContext.associated_market_regime.volatility_classification}
                      </div>
                      <div className="quant-mono text-[11px] text-slate-400">
                        {signalContext.associated_market_regime.cluster_code} · Conf:{' '}
                        {signalContext.associated_market_regime.confidence_tier} (
                        {fmtNum(signalContext.associated_market_regime.confidence_score, 2)}) ·{' '}
                        {signalContext.associated_market_regime.model_version}
                      </div>
                    </>
                  ) : (
                    <div className="text-[11px] text-amber-300">
                      {signalContext.associated_market_regime?.unavailability_reason ||
                        'B8.1 regime unavailable'}
                    </div>
                  )}
                </div>

                <div className="rounded border border-border-subtle bg-obsidian-900/70 p-3 space-y-1">
                  <div className="quant-label">B5 Evidence &amp; Alignment</div>
                  <div className="text-[11px] text-slate-300">
                    Cross-Source Alignment:{' '}
                    <span className="font-semibold text-accent-cyan-bright">
                      {signalContext.cross_source_alignment_verified ? 'Verified' : 'Check Notes'}
                    </span>
                  </div>
                  {signalContext.backtest_evidence?.available && (
                    <div className="quant-mono text-[11px] text-slate-300">
                      {signalContext.signal.direction}-Only Net Return:{' '}
                      {fmtPct(
                        signalContext.backtest_evidence.matching_direction_baseline_cost_adjusted
                          ?.net_return_pct,
                      )}{' '}
                      (PF{' '}
                      {fmtNum(
                        signalContext.backtest_evidence.matching_direction_baseline_cost_adjusted
                          ?.profit_factor,
                        3,
                      )}
                      )
                    </div>
                  )}
                  <div className="text-[11px] text-slate-400">
                    Linked Journal Notes: {signalContext.related_journal_entries?.length ?? 0}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </section>

      {/* 3. Performance Summary & 4. Current Market Regime */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* 3. Performance Summary */}
        <section className="quant-panel p-5 xl:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                3. Authoritative Performance Summary (Persisted Module B5)
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Independent $10,000 BUY-only, SELL-only, and Combined accounts loaded read-only
                from verified B5 JSON artifacts.
              </p>
            </div>
            <span className="rounded border border-border-subtle bg-obsidian-950 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
              Full-History Scope
            </span>
          </div>

          {baseline ? (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-2">Account · Cost Regime</th>
                    <th className="px-2 py-2 text-right">Trades</th>
                    <th className="px-2 py-2 text-right">Win %</th>
                    <th className="px-2 py-2 text-right">Net Return</th>
                    <th className="px-2 py-2 text-right">Final Equity</th>
                    <th className="px-2 py-2 text-right">Profit Factor</th>
                    <th className="px-2 py-2 text-right">Max DD</th>
                    <th className="py-2 pl-2 text-right">Avg R</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {[
                    { label: 'BUY-Only · Baseline Cost-Adjusted', row: baseline.buy_only },
                    { label: 'SELL-Only · Baseline Cost-Adjusted', row: baseline.sell_only },
                    { label: 'Combined · Baseline Cost-Adjusted', row: baseline.combined },
                    ...(zeroCost
                      ? [
                          { label: 'BUY-Only · Zero-Cost', row: zeroCost.buy_only },
                          { label: 'SELL-Only · Zero-Cost', row: zeroCost.sell_only },
                          { label: 'Combined · Zero-Cost', row: zeroCost.combined },
                        ]
                      : []),
                  ].map(({ label, row }) => (
                    <tr key={label}>
                      <td className="py-2 pr-2 font-medium text-slate-200">{label}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">
                        {row.trades_executed}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">
                        {fmtPct(row.win_rate_pct, 1)}
                      </td>
                      <td
                        className={`quant-mono px-2 py-2 text-right font-semibold ${
                          row.net_return_pct >= 0 ? 'text-signal-positive' : 'text-signal-negative'
                        }`}
                      >
                        {fmtPct(row.net_return_pct)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">
                        {fmtUsd(row.final_equity)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">
                        {fmtNum(row.profit_factor, 3)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-amber-300">
                        {fmtPct(row.max_drawdown_pct)}
                      </td>
                      <td className="quant-mono py-2 pl-2 text-right text-slate-300">
                        {fmtNum(row.average_r_multiple, 3)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {performance?.zero_cost_availability_note && (
                <p className="mt-2 text-[11px] text-slate-400">
                  {performance.zero_cost_availability_note}
                </p>
              )}
              {performance?.b8_1_regime_attribution?.available && (
                <p className="mt-2 rounded border border-border-subtle bg-obsidian-900/60 px-3 py-1.5 text-[11px] text-slate-400">
                  <span className="font-semibold text-slate-300">B8.1 Attribution Scope:</span>{' '}
                  {performance.b8_1_regime_attribution.audit_scope_note}
                </p>
              )}
            </div>
          ) : (
            <div className="mt-4 rounded border border-border-subtle bg-obsidian-900/50 p-5 text-xs text-slate-400">
              No persisted B5 performance summary loaded.
            </div>
          )}
        </section>

        {/* 4. Current Market Regime (B8.1 Only) */}
        <section className="quant-panel p-5 xl:col-span-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-100">
              4. Current Market Regime (B8.1)
            </h2>
            <span className="rounded border border-accent-cyan/40 bg-accent-cyan/10 px-2 py-0.5 text-[10px] font-semibold text-accent-cyan-bright">
              {currentRegime?.model_version || 'B8.1 Only'}
            </span>
          </div>

          {currentRegime?.available ? (
            <div className="mt-3 space-y-3 text-xs">
              <div className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3.5">
                <div className="text-base font-semibold text-slate-100">{currentRegime.label}</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-medium text-purple-200">
                    Trend: {currentRegime.trend_classification}
                  </span>
                  <span className="rounded border border-accent-cyan/40 bg-accent-cyan/10 px-2 py-0.5 text-[11px] font-medium text-accent-cyan-bright">
                    Volatility: {currentRegime.volatility_classification}
                  </span>
                </div>
                <div className="quant-mono mt-2.5 space-y-1 text-[11px] text-slate-400">
                  <div>
                    Cluster: {currentRegime.cluster_code} (ID {currentRegime.cluster_id}) · Conf:{' '}
                    {currentRegime.confidence_tier} ({fmtNum(currentRegime.confidence_score, 2)})
                  </div>
                  <div>
                    Candle: {currentRegime.candle_time_utc} · Close {fmtUsd(currentRegime.close_price)}
                  </div>
                  <div>
                    Source: {currentRegime.symbol} ({currentRegime.timeframe}) · K=
                    {currentRegime.n_clusters} ({currentRegime.feature_set_version})
                  </div>
                  <div>Trained: {currentRegime.trained_at_utc}</div>
                </div>
              </div>

              <div className="rounded border border-signal-warning/30 bg-signal-warning/10 p-2.5 text-[11px] text-amber-200">
                {currentRegime.predictive_disclaimer}
              </div>
            </div>
          ) : (
            <div className="mt-4 rounded border border-signal-warning/40 bg-signal-warning/10 p-4 text-xs text-amber-200">
              <div className="font-semibold">B8.1 Market Regime Unavailable</div>
              <p className="mt-1 text-[11px] text-amber-200/90">
                {currentRegime?.unavailability_reason ||
                  'Persisted B8.1 model is unavailable. Legacy B8 fallback is strictly disabled.'}
              </p>
            </div>
          )}
        </section>
      </div>

      {/* 5. Research Journal (SQLite CRUD) & 6. Persisted Conversation History */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* 5. Research Journal */}
        <section className="quant-panel p-5 xl:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                5. Research Journal (SQLite Persisted)
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Record evidence-backed observations optionally linked to historical signal IDs.
              </p>
            </div>
            <span className="quant-mono text-xs text-slate-400">
              {journalPage?.total ?? 0} entries
            </span>
          </div>

          {/* Create / Edit Form */}
          <form
            onSubmit={handleSaveJournal}
            className="mt-4 space-y-3 rounded-md border border-border-subtle bg-obsidian-900/60 p-3.5"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-200">
                {editingEntryId !== null ? `Edit Journal Entry #${editingEntryId}` : 'New Research Note'}
              </span>
              {editingEntryId !== null && (
                <button
                  type="button"
                  onClick={resetJournalForm}
                  className="text-[11px] text-slate-400 hover:text-slate-200"
                >
                  Cancel Edit
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <input
                type="text"
                required
                value={formTitle}
                onChange={(e) => setFormTitle(e.target.value)}
                placeholder="Note title (e.g., High-vol bearish sell review)"
                className="h-8 rounded border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={formSignalId}
                  onChange={(e) => setFormSignalId(e.target.value)}
                  placeholder="Signal ID (optional)"
                  className="h-8 rounded border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
                />
                <select
                  aria-label="Journal entry direction"
                  value={formDirection}
                  onChange={(e) => setFormDirection(e.target.value)}
                  className="h-8 rounded border border-border-subtle bg-obsidian-950 px-2 text-xs text-slate-200"
                >
                  <option value="OBSERVATION">OBSERVATION</option>
                  <option value="BUY">BUY</option>
                  <option value="SELL">SELL</option>
                  <option value="NEUTRAL">NEUTRAL</option>
                </select>
              </div>
            </div>

            <textarea
              required
              rows={3}
              value={formContent}
              onChange={(e) => setFormContent(e.target.value)}
              placeholder="Document hypothesis, regime context, execution cost impact, or manual chart check notes…"
              className="w-full rounded border border-border-subtle bg-obsidian-950 p-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
            />

            <div className="flex flex-wrap items-center justify-between gap-2">
              <input
                type="text"
                value={formTags}
                onChange={(e) => setFormTags(e.target.value)}
                placeholder="Tags (comma-separated, e.g. regime, costs, parity)"
                className="h-8 flex-1 min-w-[200px] rounded border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
              />
              <button
                type="submit"
                disabled={savingJournal}
                className="inline-flex h-8 items-center gap-1.5 rounded bg-accent-purple px-3.5 text-xs font-semibold text-white hover:bg-accent-purple-hover disabled:opacity-60"
              >
                {savingJournal ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Plus className="h-3.5 w-3.5" />
                )}
                {editingEntryId !== null ? 'Update Entry' : 'Save Entry'}
              </button>
            </div>
          </form>

          {/* Journal Filters */}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={journalSearch}
              onChange={(e) => setJournalSearch(e.target.value)}
              placeholder="Filter notes by keyword or signal ID…"
              className="h-8 flex-1 min-w-[180px] rounded border border-border-subtle bg-obsidian-900 px-2.5 text-xs text-slate-200 placeholder:text-slate-500"
            />
            <select
              aria-label="Filter journal entries by direction"
              value={journalDirFilter}
              onChange={(e) => setJournalDirFilter(e.target.value)}
              className="h-8 rounded border border-border-subtle bg-obsidian-900 px-2 text-xs text-slate-200"
            >
              <option value="">All Directions</option>
              <option value="OBSERVATION">OBSERVATION</option>
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
              <option value="NEUTRAL">NEUTRAL</option>
            </select>
          </div>

          {journalError && (
            <div className="mt-3 rounded border border-signal-negative/40 bg-signal-negative/10 px-3 py-2 text-xs text-red-200">
              {journalError}
            </div>
          )}

          {journalLoading ? (
            <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
              Loading journal entries…
            </div>
          ) : journalPage?.items?.length ? (
            <div className="mt-3 space-y-2.5">
              {journalPage.items.map((entry) => (
                <div
                  key={entry.id}
                  className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-slate-100">{entry.title}</span>
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${directionPill(entry.direction)}`}
                        >
                          {entry.direction}
                        </span>
                        {entry.signal_id && (
                          <button
                            type="button"
                            onClick={() => setSelectedSignalId(entry.signal_id)}
                            className="quant-mono rounded border border-accent-cyan/40 bg-accent-cyan/10 px-1.5 py-0.5 text-[10px] text-accent-cyan-bright hover:bg-accent-cyan/20"
                          >
                            {entry.signal_id}
                          </button>
                        )}
                      </div>
                      <div className="quant-mono mt-0.5 text-[10px] text-slate-500">
                        {entry.symbol} · Updated {entry.updated_at}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        aria-label={`Edit entry ${entry.id}`}
                        onClick={() => handleEditJournal(entry)}
                        className="rounded p-1 text-slate-400 hover:bg-obsidian-950 hover:text-slate-100"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete entry ${entry.id}`}
                        onClick={() => handleDeleteJournal(entry.id)}
                        className="rounded p-1 text-slate-400 hover:bg-obsidian-950 hover:text-red-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-slate-300">{entry.content}</p>
                  {entry.tags?.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {entry.tags.map((t) => (
                        <span
                          key={t}
                          className="rounded border border-border-subtle bg-obsidian-950 px-1.5 py-0.5 text-[10px] text-slate-400"
                        >
                          #{t}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded border border-border-subtle bg-obsidian-900/50 p-6 text-center text-xs text-slate-400">
              No research journal entries stored yet. Create your first note above — no synthetic
              sample entries are pre-populated.
            </div>
          )}
        </section>

        {/* 6. Persisted Conversation History (Shared with /ai-assistant) */}
        <section className="quant-panel p-5 xl:col-span-5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-accent-cyan-bright" />
              <h2 className="text-sm font-semibold text-slate-100">
                6. Persisted Conversation History
              </h2>
            </div>
            <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[10px] font-semibold text-accent-purple">
              Shared with AI Assistant
            </span>
          </div>

          <p className="mt-1 text-xs text-slate-400">
            Inspect SQLite research threads and evidence-tagged messages stored by the B9.2 AI
            Research Assistant. Use the AI Research Assistant page (/ai-assistant) for interactive
            Gemini chat.
          </p>

          <form onSubmit={handleCreateConversation} className="mt-3 flex gap-2">
            <input
              type="text"
              value={newConvTitle}
              onChange={(e) => setNewConvTitle(e.target.value)}
              placeholder="New research thread title…"
              className="h-8 flex-1 rounded border border-border-subtle bg-obsidian-900 px-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
            />
            <button
              type="submit"
              disabled={creatingConv}
              className="inline-flex h-8 items-center gap-1 rounded border border-accent-cyan/40 bg-accent-cyan/15 px-3 text-xs font-semibold text-accent-cyan-bright hover:bg-accent-cyan/25 disabled:opacity-60"
            >
              {creatingConv ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              Create
            </button>
          </form>

          {convError && (
            <div className="mt-3 rounded border border-signal-negative/40 bg-signal-negative/10 px-3 py-2 text-xs text-red-200">
              {convError}
            </div>
          )}

          {convLoading ? (
            <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-accent-cyan-bright" />
              Loading stored conversations…
            </div>
          ) : conversationsPage?.items?.length ? (
            <div className="mt-3 space-y-2">
              {conversationsPage.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => handleSelectConversation(c.id)}
                  className={`w-full rounded-md border p-2.5 text-left text-xs transition-colors ${
                    selectedConv?.id === c.id
                      ? 'border-accent-cyan/50 bg-accent-cyan/10'
                      : 'border-border-subtle bg-obsidian-900/60 hover:border-slate-600'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold text-slate-100">{c.title}</span>
                    <span className="quant-mono shrink-0 text-[10px] text-slate-400">
                      {c.message_count} msgs
                    </span>
                  </div>
                  <div className="quant-mono mt-0.5 text-[10px] text-slate-500">
                    Thread #{c.id} · Updated {c.updated_at}
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded border border-border-subtle bg-obsidian-900/50 p-5 text-center text-xs text-slate-400">
              No saved research conversations yet. Threads created here or in the AI Research
              Assistant persist in SQLite.
            </div>
          )}

          {selectedConv && (
            <div className="mt-4 rounded-md border border-border-subtle bg-obsidian-950 p-3 text-xs">
              <div className="flex items-center justify-between border-b border-border-subtle pb-1.5">
                <span className="font-semibold text-slate-200">
                  Thread #{selectedConv.id}: {selectedConv.title}
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedConv(null)}
                  className="text-slate-500 hover:text-slate-200"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              {selectedConv.messages?.length ? (
                <div className="mt-2 space-y-2">
                  {selectedConv.messages.map((m) => (
                    <div key={m.id} className="rounded border border-border-subtle/70 bg-obsidian-900/60 p-2">
                      <div className="quant-mono text-[10px] uppercase text-accent-cyan-bright">
                        {m.role} · {m.created_at}
                      </div>
                      <p className="mt-1 text-slate-300">{m.content}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-[11px] text-slate-500">
                  No messages in this thread yet. Open this thread in the AI Research Assistant
                  (/ai-assistant) to ask Gemini grounded questions.
                </p>
              )}
            </div>
          )}
        </section>
      </div>

      {/* Research Governance & Limitations Footer */}
      {overview?.limitations?.length > 0 && (
        <section className="quant-panel p-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
            <ShieldAlert className="h-4 w-4 text-signal-warning" />
            Data Governance &amp; Research Limitations
          </div>
          <ul className="mt-2 space-y-1 text-xs text-slate-400">
            {overview.limitations.map((lim) => (
              <li key={lim} className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-warning" />
                <span>{lim}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
