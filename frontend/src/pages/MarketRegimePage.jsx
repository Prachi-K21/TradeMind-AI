import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  GitBranch,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  X,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import ConfirmTrainDialog from '../components/regimes/ConfirmTrainDialog';
import { fetchAllMarketRegimes, trainMarketRegimeModel } from '../services/api';
import { fmtNum, fmtPct, fmtUsd } from '../utils/formatters';

const TRAIN_K_LABELS = {
  auto: 'Auto Select k (Data-Driven 3..5)',
  3: 'Override: k = 3 clusters',
  4: 'Override: k = 4 clusters',
  5: 'Override: k = 5 clusters',
};

const CLUSTER_COLORS = ['#10b981', '#ef4444', '#22d3ee', '#f59e0b', '#8b5cf6', '#ec4899'];

function zCellStyle(z) {
  if (z === null || z === undefined) return 'text-slate-500';
  if (z >= 0.75) return 'bg-signal-positive/20 text-emerald-200 font-semibold';
  if (z >= 0.3) return 'bg-signal-positive/10 text-emerald-300';
  if (z <= -0.75) return 'bg-signal-negative/20 text-red-200 font-semibold';
  if (z <= -0.3) return 'bg-signal-negative/10 text-red-300';
  return 'text-slate-300';
}

function confidenceBadge(tier) {
  if (tier === 'High') return 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300';
  if (tier === 'Moderate') return 'border-accent-cyan/40 bg-accent-cyan/15 text-accent-cyan-bright';
  return 'border-signal-warning/40 bg-signal-warning/15 text-amber-300';
}

function TimelineTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;
  const color = CLUSTER_COLORS[pt.cluster_id % CLUSTER_COLORS.length];
  return (
    <div className="rounded-md border border-border-subtle bg-obsidian-900 px-3 py-2 text-xs shadow-subtle">
      <div className="quant-mono border-b border-border-subtle pb-1 font-semibold text-slate-200">
        {pt.time_utc}
      </div>
      <div className="mt-1.5 space-y-1">
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Close</span>
          <span className="quant-mono font-semibold text-slate-100">{fmtUsd(pt.close)}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">ML Regime</span>
          <span className="font-semibold" style={{ color }}>
            {pt.label}
          </span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Split</span>
          <span className="quant-mono text-slate-300">
            {pt.split === 'oos_test' ? 'Evaluation Split (K Selection)' : 'Training Split'}
          </span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">B7 Rule</span>
          <span className="text-slate-300">
            {pt.b7_trend_regime} · {pt.b7_volatility_regime}
          </span>
        </div>
      </div>
    </div>
  );
}

function RegimeDot(props) {
  const { cx, cy, payload } = props;
  if (cx === undefined || cy === undefined || !payload) return null;
  const color = CLUSTER_COLORS[payload.cluster_id % CLUSTER_COLORS.length];
  return <circle cx={cx} cy={cy} r={2.6} fill={color} stroke="none" />;
}

function volatilityBadge(volClass) {
  if (volClass === 'High Volatility') return 'border-signal-negative/40 bg-signal-negative/15 text-red-300';
  if (volClass === 'Elevated Volatility') return 'border-signal-warning/40 bg-signal-warning/15 text-amber-300';
  if (volClass === 'Low Volatility') return 'border-accent-cyan/40 bg-accent-cyan/15 text-accent-cyan-bright';
  return 'border-border-subtle bg-obsidian-950 text-slate-300';
}

function trendBadge(trendClass) {
  if (trendClass === 'Bullish Trending') return 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300';
  if (trendClass === 'Bearish Trending') return 'border-signal-negative/40 bg-signal-negative/15 text-red-300';
  if (trendClass === 'Sideways / Low Momentum') return 'border-slate-500/40 bg-slate-500/15 text-slate-300';
  return 'border-signal-warning/40 bg-signal-warning/15 text-amber-200';
}

export default function MarketRegimePage() {
  const [timelineSplit, setTimelineSplit] = useState('all');
  const [perfWindow, setPerfWindow] = useState('out_of_sample_test_window');
  const [transitionScope, setTransitionScope] = useState('transition_test');
  const [trainK, setTrainK] = useState('auto');

  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [trainFeedback, setTrainFeedback] = useState(null); // { type: 'success' | 'error', message: string }
  const [errorMsg, setErrorMsg] = useState(null);
  const [needsTraining, setNeedsTraining] = useState(false);
  const [data, setData] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  const trainingRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setErrorMsg(null);
    setNeedsTraining(false);

    fetchAllMarketRegimes({ split: timelineSplit, maxPoints: 500, signal: controller.signal })
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        if (err?.status === 404) {
          setNeedsTraining(true);
        }
        setErrorMsg(err?.message || 'Failed to load ML Market Regime outputs.');
        setData(null);
        setLoading(false);
      });

    return () => controller.abort();
  }, [timelineSplit, reloadTick]);

  function handleOpenTrainConfirm() {
    if (trainingRef.current) return;
    setTrainFeedback(null);
    setConfirmOpen(true);
  }

  function handleCancelTrainConfirm() {
    if (trainingRef.current) return;
    setConfirmOpen(false);
  }

  async function handleConfirmTrain() {
    // Synchronous guard prevents rapid double-clicks from submitting duplicate POST requests.
    if (trainingRef.current) return;
    trainingRef.current = true;
    setTraining(true);
    setTrainFeedback(null);

    try {
      const kParam = trainK === 'auto' ? null : Number(trainK);
      const res = await trainMarketRegimeModel({
        nClusters: kParam,
        compareK: [3, 4, 5],
        trainRatio: 0.7,
      });
      const trainedK = res?.metadata?.n_clusters;
      const artifactName = res?.artifact_file;
      setNeedsTraining(false);
      setErrorMsg(null);
      setConfirmOpen(false);
      setTrainFeedback({
        type: 'success',
        message: `Model trained and saved${trainedK ? ` (k = ${trainedK})` : ''}${artifactName ? ` → ${artifactName}` : ''}. Reloading updated regime classifications.`,
      });
      setReloadTick((t) => t + 1);
    } catch (err) {
      setConfirmOpen(false);
      setTrainFeedback({
        type: 'error',
        message: err?.message || 'Model training failed.',
      });
    } finally {
      trainingRef.current = false;
      setTraining(false);
    }
  }

  const meta = data?.overview?.metadata;
  const current = data?.overview?.current_completed_candle;
  const distribution = data?.overview?.distribution || [];
  const historyPoints = data?.history?.points || [];
  const profiles = data?.clusterAnalysis?.cluster_profiles || [];
  const transitionData = data?.clusterAnalysis?.[transitionScope];
  const b7Comp = data?.clusterAnalysis?.b7_comparison;
  const perfBucket = data?.strategyPerformance?.[perfWindow];
  const multiK = data?.modelMetrics?.multi_k_comparison || [];
  const chronoVal = data?.modelMetrics?.chronological_validation;

  const trainPct = Math.round((meta?.train_ratio ?? 0.7) * 100);
  const testPct = 100 - trainPct;
  const oosPersistenceBars =
    data?.clusterAnalysis?.transition_test?.mean_persistence_bars ??
    chronoVal?.summary?.mean_oos_persistence_bars;
  const oosSelfTransPct =
    data?.clusterAnalysis?.transition_test?.self_transition_pct ??
    chronoVal?.summary?.mean_oos_self_transition_pct;

  const featureNames = useMemo(() => meta?.feature_names || [], [meta]);

  return (
    <div className="space-y-6">
      {/* Header & Explicit Train Control */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-accent-purple/40 bg-accent-purple/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accent-purple">
              Module {meta?.model_version || 'B8.1'}
            </span>
            <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-signal-warning">
              Unsupervised Descriptive Research · Not Predictive
            </span>
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
            ML Market Regime Detection Engine
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">
            Strictly causal K-Means regime discovery on Coinbase 15-minute spot BTC-USD features,
            benchmarked against B7 rule-based regimes and attributed against authoritative B5
            SmartTrend v1.2 trades. Models never retrain implicitly on page load.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Cluster count k for explicit training"
            value={trainK}
            onChange={(e) => setTrainK(e.target.value)}
            disabled={training}
            className="h-9 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 text-xs font-medium text-slate-200 focus:border-accent-purple focus:outline-none"
          >
            <option value="auto">Auto Select k (Data-Driven 3..5)</option>
            <option value="3">Override: k = 3 clusters</option>
            <option value="4">Override: k = 4 clusters</option>
            <option value="5">Override: k = 5 clusters</option>
          </select>

          <button
            type="button"
            onClick={handleOpenTrainConfirm}
            disabled={training}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-accent-purple px-3.5 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover disabled:opacity-60"
          >
            {training ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Training…
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                Train &amp; Save Model
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => setReloadTick((t) => t + 1)}
            disabled={loading || training}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-3 text-xs font-medium text-slate-200 hover:border-accent-cyan/50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Reload
          </button>
        </div>
      </div>

      {/* Explicit Training Success / Failure Feedback (Preserves Existing Model View Below) */}
      {trainFeedback && (
        <div
          role={trainFeedback.type === 'error' ? 'alert' : 'status'}
          className={`flex items-start justify-between gap-3 rounded-lg border p-4 text-xs ${
            trainFeedback.type === 'success'
              ? 'border-signal-positive/40 bg-signal-positive/10 text-emerald-100'
              : 'border-signal-negative/40 bg-signal-negative/10 text-red-200'
          }`}
        >
          <div className="flex items-start gap-2.5">
            {trainFeedback.type === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-signal-positive" />
            ) : (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
            )}
            <div>
              <div className="font-semibold">
                {trainFeedback.type === 'success'
                  ? 'Model Training Complete'
                  : 'Model Training Failed'}
              </div>
              <p className="mt-0.5 opacity-90">{trainFeedback.message}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setTrainFeedback(null)}
            aria-label="Dismiss training message"
            className="rounded p-0.5 opacity-75 hover:opacity-100"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Confirmation Dialog for Explicit Retraining & Overwrite Protection */}
      <ConfirmTrainDialog
        open={confirmOpen}
        training={training}
        selectedKLabel={TRAIN_K_LABELS[trainK] || `k = ${trainK}`}
        currentModelSummary={
          meta
            ? `${meta.model_version || 'B8.1'} · k = ${meta.n_clusters}${meta.trained_at_utc ? ` · ${String(meta.trained_at_utc).slice(0, 10)}` : ''}`
            : null
        }
        onCancel={handleCancelTrainConfirm}
        onConfirm={handleConfirmTrain}
      />

      {/* Loading State */}
      {loading && (
        <div className="quant-panel flex flex-col items-center justify-center gap-3 py-16 text-sm text-slate-300">
          <Loader2 className="h-6 w-6 animate-spin text-accent-purple" />
          <span>Loading persisted ML Market Regime artifact and historical classifications…</span>
        </div>
      )}

      {/* Untrained / Missing Model Empty State */}
      {!loading && needsTraining && (
        <div className="quant-panel p-8 text-center">
          <Cpu className="mx-auto h-8 w-8 text-accent-purple" />
          <h2 className="mt-3 text-base font-semibold text-slate-100">
            No Trained ML Regime Artifact Persisted Yet
          </h2>
          <p className="mx-auto mt-1 max-w-xl text-xs text-slate-400">
            GET requests never trigger automatic retraining. Click &quot;Train &amp; Save Model&quot;
            above to fit StandardScaler + K-Means strictly on the chronological training window and
            persist the artifact.
          </p>
        </div>
      )}

      {/* Error State */}
      {!loading && errorMsg && !needsTraining && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-4 text-sm text-red-200"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-signal-negative" />
          <div>
            <div className="font-semibold text-red-100">Regime Engine Error</div>
            <p className="mt-0.5 text-xs text-red-200/90">{errorMsg}</p>
          </div>
        </div>
      )}

      {/* Main Content */}
      {!loading && !errorMsg && data && (
        <div className="space-y-6">
          {/* 1. Latest Available Completed-Candle Regime Classification */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                1. Latest Available Completed-Candle Regime Classification
              </h2>
              <span className="quant-mono text-xs text-slate-400">
                Last Closed Bar: {current?.candle_time_utc || '—'} · Close {fmtUsd(current?.close_price)}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="ML Detected Regime"
                value={current?.label || '—'}
                subtext={`Trend: ${current?.trend_classification || '—'} · Volatility: ${current?.volatility_classification || '—'} · Bar #${current?.bar_index ?? '—'} (${current?.is_in_out_of_sample_window ? 'Evaluation Split' : 'Training Split'})`}
                badge={`Confidence: ${current?.confidence_tier || '—'} (${fmtNum(current?.confidence_score, 2)})`}
                badgeTone={current?.confidence_tier === 'High' ? 'cyan' : 'warning'}
                icon={Cpu}
              />
              <MetricCard
                label="B7 Rule-Based Comparison"
                value={current?.b7_rule_trend_regime || '—'}
                subtext={`Volatility: ${current?.b7_rule_volatility_regime || '—'} · Trend AMI: ${fmtNum(data.overview.b7_comparison_summary?.trend_ami, 4)}`}
                badge={`Vol AMI: ${fmtNum(data.overview.b7_comparison_summary?.volatility_ami, 4)}`}
                badgeTone="purple"
                icon={Layers}
              />
              <MetricCard
                label="Selected Model Spec"
                value={`K-Means (k = ${meta?.n_clusters})`}
                subtext={`Train ${meta?.train_bars?.toLocaleString()} (${trainPct}%) · Eval ${meta?.test_bars?.toLocaleString()} (${testPct}%) · ${meta?.feature_names?.length ?? 11} causal features`}
                badge={meta?.selection_mode === 'auto_data_driven' ? 'Auto Data-Driven k' : 'Manual k Override'}
                badgeTone="cyan"
                icon={GitBranch}
                monoValue
              />
              <MetricCard
                label="Clustering Reproducibility"
                value={`${fmtPct(chronoVal?.summary?.mean_aligned_exact_match_pct, 2)}`}
                subtext={`Zero-Overlap Anchor ARI: ${fmtNum(chronoVal?.summary?.mean_agreement_ari, 4)} · Eval Split Persistence: ${oosPersistenceBars ?? '—'} bars (${fmtPct(oosSelfTransPct, 1)} self-trans)`}
                badge="Stability Metric · Not Predictive Accuracy"
                badgeTone="neutral"
                icon={Activity}
                monoValue
              />
            </div>

            {current && (
              <div className="flex flex-wrap items-center gap-2 rounded-md border border-border-subtle bg-obsidian-900/60 px-3.5 py-2 text-xs">
                <span className="text-slate-400">Separated Regime Characteristics:</span>
                <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${trendBadge(current.trend_classification)}`}>
                  Trend: {current.trend_classification}
                </span>
                <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${volatilityBadge(current.volatility_classification)}`}>
                  Volatility: {current.volatility_classification}
                </span>
                <span className="quant-mono ml-auto break-words text-[11px] text-slate-400">
                  Split: {meta?.train_start_utc?.slice(0, 10)} → {meta?.train_end_utc?.slice(0, 10)} ({trainPct}% Train) |{' '}
                  {meta?.test_start_utc?.slice(0, 10)} → {meta?.test_end_utc?.slice(0, 10)} ({testPct}% Eval Split · Used in K Selection)
                </span>
              </div>
            )}
          </section>

          {/* 2. Regime Distribution & Historical Timeline */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            {/* Distribution Chart */}
            <section className="quant-panel min-w-0 p-5 xl:col-span-5">
              <h2 className="text-sm font-semibold text-slate-100">
                2. Regime Distribution (Train vs. Evaluation Split)
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Comparing cluster share stability between the {trainPct}% training split and the {testPct}% evaluation split (used in K selection; not an independent holdout).
              </p>

              <div className="mt-4 h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={distribution.map((d) => ({
                      name: d.cluster_code,
                      label: d.label,
                      'Train %': d.train_share_pct,
                      'Evaluation Split %': d.test_share_pct,
                    }))}
                    margin={{ top: 10, right: 12, left: 0, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0d1220',
                        borderColor: '#263247',
                        fontSize: '12px',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Bar dataKey="Train %" fill="#8b5cf6" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Evaluation Split %" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="mt-3 space-y-1.5 text-xs">
                {distribution.map((d) => (
                  <div
                    key={d.cluster_id}
                    className="flex items-center justify-between gap-2 rounded border border-border-subtle/70 bg-obsidian-900/60 px-2.5 py-1.5"
                  >
                    <div className="flex min-w-0 items-center gap-2 truncate">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: CLUSTER_COLORS[d.cluster_id % CLUSTER_COLORS.length] }}
                      />
                      <span className="truncate font-medium text-slate-200">{d.label}</span>
                    </div>
                    <span className="quant-mono shrink-0 text-[11px] text-slate-400">
                      Tr {fmtPct(d.train_share_pct, 1)} · Eval {fmtPct(d.test_share_pct, 1)}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            {/* Historical Regime Timeline */}
            <section className="quant-panel min-w-0 p-5 xl:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">
                    3. Historical Regime Timeline (BTC-USD Close Colored by ML Regime)
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Downsampled stride {data.history.downsample_stride}x ({data.history.returned_points} points of{' '}
                    {data.history.total_valid_bars.toLocaleString()} valid closed bars).
                  </p>
                </div>
                <div className="inline-flex flex-wrap rounded-md border border-border-subtle bg-obsidian-950 p-0.5 text-xs">
                  {[
                    { id: 'all', label: 'All' },
                    { id: 'train', label: `Train (${trainPct}%)` },
                    { id: 'oos_test', label: `Eval Split (${testPct}%)` },
                  ].map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setTimelineSplit(opt.id)}
                      className={`rounded px-2.5 py-1 font-medium transition-colors ${
                        timelineSplit === opt.id
                          ? 'bg-accent-purple text-white'
                          : 'text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-4 h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={historyPoints} margin={{ top: 10, right: 12, left: 4, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis
                      dataKey="time_utc"
                      tick={{ fill: '#94a3b8', fontSize: 10 }}
                      tickFormatter={(v) => String(v).slice(0, 10)}
                      minTickGap={45}
                    />
                    <YAxis
                      tick={{ fill: '#94a3b8', fontSize: 11 }}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                    />
                    <Tooltip content={<TimelineTooltip />} />
                    <Line
                      type="monotone"
                      dataKey="close"
                      stroke="#475569"
                      strokeWidth={1.25}
                      dot={<RegimeDot />}
                      activeDot={{ r: 5, fill: '#f8fafc' }}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          {/* 4. Cluster Characteristics & Feature Profiles (Standardized Centroids) */}
          <section className="quant-panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  4. Cluster Interpretations &amp; Standardized Feature Profiles (Centroids)
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {data.clusterAnalysis.feature_profile_disclaimer}
                </p>
              </div>
              <span className="rounded border border-accent-cyan/30 bg-accent-cyan/10 px-2.5 py-1 text-[11px] font-semibold text-accent-cyan-bright">
                Not Supervised Feature Importance
              </span>
            </div>

            {/* Evidence Cards */}
            <div className={`mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 ${profiles.length === 3 ? 'xl:grid-cols-3' : 'xl:grid-cols-4'}`}>
              {profiles.map((p) => (
                <div
                  key={p.cluster_id}
                  className="rounded-md border border-border-subtle bg-obsidian-900/70 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className="h-3 w-3 shrink-0 rounded-full"
                        style={{ backgroundColor: CLUSTER_COLORS[p.cluster_id % CLUSTER_COLORS.length] }}
                      />
                      <span className="text-xs font-semibold text-slate-100">{p.label}</span>
                    </div>
                    <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${confidenceBadge(p.confidence_tier)}`}>
                      {p.confidence_tier} ({fmtNum(p.confidence_score, 2)})
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${trendBadge(p.trend_classification)}`}>
                      Trend: {p.trend_classification || '—'}
                    </span>
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${volatilityBadge(p.volatility_classification)}`}>
                      Vol: {p.volatility_classification || '—'}
                    </span>
                    {p.excessive_switching && (
                      <span className="rounded border border-signal-warning/40 bg-signal-warning/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                        Excessive Switching
                      </span>
                    )}
                  </div>
                  <div className="quant-mono mt-2 text-[11px] text-slate-400">
                    {p.cluster_code} · Trend z: {p.trend_z_score >= 0 ? '+' : ''}
                    {p.trend_z_score} · Vol z: {p.volatility_z_score >= 0 ? '+' : ''}
                    {p.volatility_z_score}
                    {p.train_self_transition_pct !== undefined && (
                      <> · Stay: {fmtPct(p.train_self_transition_pct, 1)} ({p.train_mean_persistence_bars}b)</>
                    )}
                  </div>
                  <p className="mt-2 text-[11px] leading-relaxed text-slate-300">
                    {p.evidence_notes?.[0]}
                  </p>
                  {p.evidence_notes?.[1] && (
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                      {p.evidence_notes[1]}
                    </p>
                  )}
                </div>
              ))}
            </div>

            {/* Centroid Z-Score & Raw Mean Table */}
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Causal Feature</th>
                    {profiles.map((p) => (
                      <th key={p.cluster_id} className="px-2 py-2 text-right">
                        {p.cluster_code}: {p.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {featureNames.map((fname) => (
                    <tr key={fname}>
                      <td className="quant-mono py-2 pr-3 text-slate-300">{fname}</td>
                      {profiles.map((p) => {
                        const z = p.centroid_scaled?.[fname];
                        const raw = p.centroid_raw?.[fname];
                        return (
                          <td
                            key={p.cluster_id}
                            className={`quant-mono px-2 py-2 text-right ${zCellStyle(z)}`}
                          >
                            <div>
                              {z !== undefined ? `${z >= 0 ? '+' : ''}${z.toFixed(2)}σ` : '—'}
                            </div>
                            <div className="text-[10px] font-normal text-slate-400">
                              raw: {raw !== undefined ? raw.toFixed(3) : '—'}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 5. Regime Transition Matrix & B7 Cross-Tab */}
          <div className="grid grid-cols-1 gap-6 min-[1440px]:grid-cols-2">
            {/* Transition Matrix */}
            <section className="quant-panel min-w-0 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">
                    5. Regime Transition Probability Matrix
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Mean persistence: {transitionData?.mean_persistence_bars} bars · Switch rate:{' '}
                    {fmtPct(transitionData?.transition_rate_pct)}
                  </p>
                </div>
                <select
                  aria-label="Transition matrix scope"
                  value={transitionScope}
                  onChange={(e) => setTransitionScope(e.target.value)}
                  className="h-8 max-w-full rounded border border-border-subtle bg-obsidian-900 px-2 text-xs text-slate-200"
                >
                  <option value="transition_test">Evaluation Split (Used in K Selection)</option>
                  <option value="transition_train">Training Window</option>
                  <option value="transition_full">Full Valid History</option>
                </select>
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[360px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                      <th className="py-2 pr-2">From \ To</th>
                      {profiles.map((p) => (
                        <th key={p.cluster_id} className="whitespace-nowrap px-1.5 py-2 text-right sm:px-2">
                          {p.cluster_code}
                        </th>
                      ))}
                      <th className="whitespace-nowrap py-2 pl-1.5 text-right sm:pl-2">Avg Run</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/60">
                    {(transitionData?.matrix || []).map((row) => (
                      <tr key={row.from_cluster_id}>
                        <td className="min-w-[120px] py-2 pr-2 font-medium leading-snug text-slate-200">
                          {row.from_label}
                        </td>
                        {row.probabilities_pct.map((prob, j) => (
                          <td
                            key={j}
                            className={`quant-mono whitespace-nowrap px-1.5 py-2 text-right sm:px-2 ${
                              j === row.from_cluster_id
                                ? 'bg-accent-purple/15 font-semibold text-purple-200'
                                : prob >= 5
                                  ? 'text-slate-200'
                                  : 'text-slate-500'
                            }`}
                          >
                            {prob.toFixed(1)}%
                          </td>
                        ))}
                        <td className="quant-mono whitespace-nowrap py-2 pl-1.5 text-right text-slate-300 sm:pl-2">
                          {row.mean_persistence_bars}b
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* ML vs B7 Rule-Based Cross-Tab */}
            <section className="quant-panel min-w-0 p-5">
              <h2 className="text-sm font-semibold text-slate-100">
                6. ML Clusters vs. B7 Rule-Based Regimes
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Overlap: {b7Comp?.overlap_bars?.toLocaleString()} bars · Trend AMI:{' '}
                {fmtNum(b7Comp?.trend_ami, 4)} · Volatility AMI: {fmtNum(b7Comp?.volatility_ami, 4)}
              </p>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[390px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                      <th className="py-2 pr-2">ML Regime</th>
                      <th className="whitespace-nowrap px-1.5 py-2 text-right sm:px-2">B7 Bullish</th>
                      <th className="whitespace-nowrap px-1.5 py-2 text-right sm:px-2">B7 Bearish</th>
                      <th className="whitespace-nowrap px-1.5 py-2 text-right sm:px-2">B7 Sideways</th>
                      <th className="whitespace-nowrap py-2 pl-1.5 text-right sm:pl-2">B7 High Vol</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/60">
                    {(b7Comp?.ml_vs_b7_trend || []).map((row, idx) => {
                      const vRow = b7Comp?.ml_vs_b7_volatility?.[idx];
                      return (
                        <tr key={row.cluster_id}>
                          <td className="min-w-[120px] py-2 pr-2 font-medium leading-snug text-slate-200">{row.label}</td>
                          <td className="quant-mono whitespace-nowrap px-1.5 py-2 text-right text-emerald-300 sm:px-2">
                            {fmtPct(row.shares_pct['Bullish Trend'], 1)}
                          </td>
                          <td className="quant-mono whitespace-nowrap px-1.5 py-2 text-right text-red-300 sm:px-2">
                            {fmtPct(row.shares_pct['Bearish Trend'], 1)}
                          </td>
                          <td className="quant-mono whitespace-nowrap px-1.5 py-2 text-right text-slate-300 sm:px-2">
                            {fmtPct(row.shares_pct['Sideways / Choppy'], 1)}
                          </td>
                          <td className="quant-mono whitespace-nowrap py-2 pl-1.5 text-right text-amber-300 sm:pl-2">
                            {fmtPct(vRow?.shares_pct?.['High Volatility'], 1)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          {/* 7. Strategy Performance (BUY & SELL) by ML Regime */}
          <section className="quant-panel min-w-0 p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  7. Authoritative B5 BUY &amp; SELL Performance by ML Regime
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {data.strategyPerformance.accounting_note}
                </p>
              </div>
              <div className="inline-flex flex-wrap rounded-md border border-border-subtle bg-obsidian-950 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setPerfWindow('out_of_sample_test_window')}
                  className={`rounded px-2.5 py-1 font-medium transition-colors ${
                    perfWindow === 'out_of_sample_test_window'
                      ? 'bg-accent-purple text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Evaluation Split (Used in K Selection)
                </button>
                <button
                  type="button"
                  onClick={() => setPerfWindow('full_history_descriptive')}
                  className={`rounded px-2.5 py-1 font-medium transition-colors ${
                    perfWindow === 'full_history_descriptive'
                      ? 'bg-accent-purple text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Full History (Descriptive)
                </button>
              </div>
            </div>

            <div className="mt-2 rounded border border-signal-warning/30 bg-signal-warning/10 px-3 py-1.5 text-[11px] font-medium text-amber-200">
              <span>{perfBucket?.attribution_scope}</span>
              {perfWindow === 'out_of_sample_test_window' && (
                <span className="mt-1 block text-amber-200/90">
                  Not an independent holdout: this {testPct}% evaluation split contributed to selecting k = {meta?.n_clusters ?? 3}.
                </span>
              )}
            </div>

            <div className="mt-4 grid grid-cols-1 gap-6 2xl:grid-cols-2">
              {[
                { title: `BUY-Only B5 Trades (${perfBucket?.buy_total_trades ?? 0})`, rows: perfBucket?.buy || [] },
                { title: `SELL-Only B5 Trades (${perfBucket?.sell_total_trades ?? 0})`, rows: perfBucket?.sell || [] },
              ].map((tbl) => (
                <div key={tbl.title} className="min-w-0 overflow-x-auto rounded-md border border-border-subtle bg-obsidian-900/50 p-3.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    {tbl.title}
                  </h3>
                  <table className="mt-2.5 w-full min-w-[460px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                        <th className="py-1.5 pr-2">ML Regime</th>
                        <th className="px-2 py-1.5 text-right">Trades</th>
                        <th className="px-2 py-1.5 text-right">Win %</th>
                        <th className="px-2 py-1.5 text-right">Net P&amp;L</th>
                        <th className="px-2 py-1.5 text-right">PF</th>
                        <th className="px-2 py-1.5 text-right">Avg R</th>
                        <th className="py-1.5 pl-2 text-right">Slice DD</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/60">
                      {tbl.rows.map((r) => (
                        <tr key={r.cluster_id}>
                          <td className="py-2 pr-2 font-medium text-slate-200">{r.label}</td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-300">{r.trade_count}</td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtPct(r.win_rate_pct, 1)}</td>
                          <td className={`quant-mono px-2 py-2 text-right font-semibold ${r.net_pnl_usd >= 0 ? 'text-signal-positive' : 'text-signal-negative'}`}>
                            {fmtUsd(r.net_pnl_usd)}
                          </td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(r.profit_factor, 3)}</td>
                          <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtNum(r.average_r_multiple, 3)}</td>
                          <td className="quant-mono py-2 pl-2 text-right text-slate-400">
                            {r.regime_slice_max_drawdown_usd !== null ? fmtUsd(r.regime_slice_max_drawdown_usd) : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          </section>

          {/* 8. Model Evaluation Metrics (Multi-K + Chronological Validation) */}
          <section className="quant-panel min-w-0 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                8. Multi-K Comparison (k = 3, 4, 5) — Evaluation Metrics (Model Selection)
              </h2>
              <span className="rounded border border-signal-warning/40 bg-signal-warning/10 px-2 py-0.5 text-[11px] font-semibold text-amber-200">
                Not an Independent Holdout
              </span>
            </div>
            <div className="mt-2 rounded border border-signal-warning/30 bg-signal-warning/10 px-3 py-2 text-xs text-amber-100">
              <span className="font-semibold text-amber-200">Validation Scope: </span>
              The {testPct}% chronological evaluation split contributed to selecting k = {meta?.n_clusters ?? 3}. These metrics are useful for comparing k = 3, 4, and 5, but should not be treated as independent evidence of generalization on untouched holdout data.
            </div>
            <p className="mt-2 text-xs text-slate-400">{data.modelMetrics.k_selection_rationale}</p>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                    <th className="py-2 pr-2">k</th>
                    <th className="px-2 py-2 text-right">Score</th>
                    <th className="px-2 py-2 text-right">Train Sil</th>
                    <th className="px-2 py-2 text-right">Eval Sil</th>
                    <th className="px-2 py-2 text-right">Davies-Bouldin</th>
                    <th className="px-2 py-2 text-right">Seed ARI</th>
                    <th className="px-2 py-2 text-right">Min Eval Share</th>
                    <th className="px-2 py-2 text-right">Eval Self-Trans</th>
                    <th className="py-2 pl-2 text-right">Eval Persistence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {multiK.map((row) => (
                    <tr key={row.k} className={row.is_selected ? 'bg-accent-purple/10' : undefined}>
                      <td className="quant-mono py-2 pr-2 font-semibold text-slate-100">
                        k = {row.k} {row.is_selected ? '(Selected)' : row.is_recommended ? '(Recommended)' : ''}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right font-semibold text-accent-cyan-bright">
                        {fmtNum(row.selection_score, 4)}
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(row.train_silhouette_score, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(row.test_silhouette_score, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtNum(row.davies_bouldin_score, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(row.seed_stability_ari, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtPct(row.min_test_cluster_share_pct, 1)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtPct(row.test_self_transition_pct, 2)}</td>
                      <td className="quant-mono py-2 pl-2 text-right text-slate-200">{row.test_mean_persistence_bars} bars</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Expanding-Window Folds */}
            <div className="mt-5 overflow-x-auto">
              <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Chronological Expanding-Window Stability Refits ({chronoVal?.alignment_method})
              </div>
              {chronoVal?.reference_anchor && (
                <div className="quant-mono mb-2 text-[11px] text-slate-400">
                  Earlier Reference Anchor ({Math.round(chronoVal.reference_anchor.train_ratio * 100)}%):{' '}
                  {chronoVal.reference_anchor.train_start_utc?.slice(0, 10)} →{' '}
                  {chronoVal.reference_anchor.train_end_utc?.slice(0, 10)} ({chronoVal.reference_anchor.train_bars?.toLocaleString()} bars; strictly precedes all fold evaluation windows)
                </div>
              )}
              {chronoVal?.stability_metric_disclaimer && (
                <div className="mb-2.5 rounded border border-border-subtle bg-obsidian-900/70 px-3 py-1.5 text-[11px] text-slate-300">
                  {chronoVal.stability_metric_disclaimer}
                </div>
              )}
              <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase text-slate-400">
                    <th className="py-2 pr-2">Fold</th>
                    <th className="px-2 py-2">Train Window</th>
                    <th className="px-2 py-2">Evaluation Fold Window</th>
                    <th className="px-2 py-2 text-right">Eval Sil</th>
                    <th className="px-2 py-2 text-right">Centroid Shift</th>
                    <th className="px-2 py-2 text-right">Anchor ARI</th>
                    <th className="px-2 py-2 text-right">Reproducibility</th>
                    <th className="py-2 pl-2 text-right">Eval Persistence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {(chronoVal?.folds || []).map((f) => (
                    <tr key={f.fold}>
                      <td className="quant-mono py-2 pr-2 font-semibold text-slate-200">Fold {f.fold}</td>
                      <td className="quant-mono px-2 py-2 text-slate-400">
                        {f.train_start_utc.slice(0, 10)} → {f.train_end_utc.slice(0, 10)} ({f.train_bars.toLocaleString()})
                      </td>
                      <td className="quant-mono px-2 py-2 text-slate-300">
                        {f.test_start_utc.slice(0, 10)} → {f.test_end_utc.slice(0, 10)} ({f.test_bars.toLocaleString()})
                      </td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(f.oos_silhouette_score, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-300">{fmtNum(f.mean_centroid_shift, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtNum(f.agreement_with_reference_ari, 4)}</td>
                      <td className="quant-mono px-2 py-2 text-right text-slate-200">{fmtPct(f.aligned_label_exact_match_pct, 2)}</td>
                      <td className="quant-mono py-2 pl-2 text-right text-slate-300">{f.oos_mean_persistence_bars} bars</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 9. Training Metadata & Limitations */}
          <section className="quant-panel min-w-0 p-5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-signal-warning" />
              <h2 className="text-sm font-semibold text-slate-100">
                9. Training Metadata, Provenance &amp; Research Limitations
              </h2>
            </div>

            <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
              <div className="min-w-0 rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Dataset &amp; Feed</div>
                <div className="quant-mono mt-1 break-words text-slate-200">
                  {meta?.source_label} ({meta?.dataset_file})
                </div>
                <div className="mt-1 text-[11px] text-amber-300">
                  Not TradingView CRYPTO:BTCUSD
                </div>
              </div>
              <div className="min-w-0 rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Chronological Split</div>
                <div className="quant-mono mt-1 break-words text-slate-200">
                  Train ({trainPct}%): {meta?.train_start_utc?.slice(0, 10)} → {meta?.train_end_utc?.slice(0, 10)}
                </div>
                <div className="quant-mono mt-0.5 break-words text-slate-300">
                  Eval ({testPct}% · K Selection): {meta?.test_start_utc?.slice(0, 10)} → {meta?.test_end_utc?.slice(0, 10)}
                </div>
              </div>
              <div className="min-w-0 rounded border border-border-subtle bg-obsidian-900/60 p-3">
                <div className="quant-label">Artifact Provenance</div>
                <div className="quant-mono mt-1 break-words text-slate-200">
                  Trained: {meta?.trained_at_utc}
                </div>
                <div className="mt-0.5 text-[11px] text-slate-400">
                  {meta?.scaler_type} · Seed {meta?.random_state}
                </div>
              </div>
            </div>

            <ul className="mt-3 space-y-1.5 text-xs text-slate-400">
              {(data.overview.limitations || []).map((lim) => (
                <li key={lim} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-warning" />
                  <span>{lim}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
