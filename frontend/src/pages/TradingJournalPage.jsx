import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Edit3,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import {
  createResearchJournalEntry,
  deleteResearchJournalEntry,
  fetchResearchJournal,
  updateResearchJournalEntry,
} from '../services/api';
import { fmtUtc } from '../utils/formatters';

function directionBadge(dir) {
  if (dir === 'BUY') return 'border-signal-positive/40 bg-signal-positive/15 text-emerald-300';
  if (dir === 'SELL') return 'border-signal-negative/40 bg-signal-negative/15 text-red-300';
  return 'border-border-subtle bg-obsidian-950 text-slate-300';
}

export default function TradingJournalPage() {
  const [search, setSearch] = useState('');
  const [dirFilter, setDirFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [entriesPage, setEntriesPage] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  // Composer / edit state
  const [editingId, setEditingId] = useState(null);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [signalId, setSignalId] = useState('');
  const [direction, setDirection] = useState('OBSERVATION');
  const [tagsText, setTagsText] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchResearchJournal({
      search: search.trim(),
      direction: dirFilter,
      limit: 50,
      offset: 0,
      signal: controller.signal,
    })
      .then((res) => {
        setEntriesPage(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setError(err?.message || 'Unable to load journal entries.');
        setLoading(false);
      });

    return () => controller.abort();
  }, [search, dirFilter, reloadTick]);

  const resetForm = useCallback(() => {
    setEditingId(null);
    setTitle('');
    setContent('');
    setSignalId('');
    setDirection('OBSERVATION');
    setTagsText('');
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    setSaving(true);
    setError(null);

    const payload = {
      title: title.trim(),
      content: content.trim(),
      signal_id: signalId.trim() || null,
      symbol: 'COINBASE:BTCUSD',
      direction,
      tags: tagsText
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
    };

    try {
      if (editingId !== null) {
        await updateResearchJournalEntry(editingId, payload);
      } else {
        await createResearchJournalEntry(payload);
      }
      resetForm();
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err?.message || 'Unable to save journal note.');
    } finally {
      setSaving(false);
    }
  }

  function handleEdit(entry) {
    setEditingId(entry.id);
    setTitle(entry.title);
    setContent(entry.content);
    setSignalId(entry.signal_id || '');
    setDirection(entry.direction || 'OBSERVATION');
    setTagsText((entry.tags || []).join(', '));
  }

  async function handleDelete(entryId) {
    setError(null);
    try {
      await deleteResearchJournalEntry(entryId);
      if (editingId === entryId) resetForm();
      setReloadTick((t) => t + 1);
    } catch (err) {
      setError(err?.message || 'Unable to delete journal note.');
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-100">Research Journal</h2>
          <p className="mt-1 text-xs text-slate-400">
            Save structured observations, trade reviews, and signal notes in your local SQLite
            database.
          </p>
        </div>
        <span className="quant-mono text-xs text-slate-400">
          {entriesPage?.total ?? 0} saved {entriesPage?.total === 1 ? 'note' : 'notes'}
        </span>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-signal-negative/40 bg-signal-negative/10 p-3.5 text-xs text-red-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Clean Note Composer */}
        <section className="quant-panel h-fit p-5 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-border-subtle pb-3">
            <h3 className="text-sm font-semibold text-slate-100">
              {editingId !== null ? `Edit Note #${editingId}` : 'New Research Note'}
            </h3>
            {editingId !== null && (
              <button
                type="button"
                onClick={resetForm}
                className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-100"
              >
                <X className="h-3.5 w-3.5" />
                Cancel
              </button>
            )}
          </div>

          <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="jr-title">
                Title
              </label>
              <input
                id="jr-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., High-volatility sell setup review"
                className="h-9 w-full rounded-md border border-border-subtle bg-obsidian-950 px-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="jr-dir">
                  Category
                </label>
                <select
                  id="jr-dir"
                  value={direction}
                  onChange={(e) => setDirection(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-subtle bg-obsidian-950 px-2.5 text-xs text-slate-200 focus:border-accent-purple focus:outline-none"
                >
                  <option value="OBSERVATION">Observation</option>
                  <option value="BUY">BUY Setup</option>
                  <option value="SELL">SELL Setup</option>
                  <option value="NEUTRAL">Neutral</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="jr-sig">
                  Signal ID (optional)
                </label>
                <input
                  id="jr-sig"
                  type="text"
                  value={signalId}
                  onChange={(e) => setSignalId(e.target.value)}
                  placeholder="ST-0001"
                  className="quant-mono h-9 w-full rounded-md border border-border-subtle bg-obsidian-950 px-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="jr-content">
                Notes
              </label>
              <textarea
                id="jr-content"
                required
                rows={5}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="Write your market observation, chart check, or strategy takeaway…"
                className="w-full rounded-md border border-border-subtle bg-obsidian-950 p-3 text-xs leading-relaxed text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="jr-tags">
                Tags (comma-separated)
              </label>
              <input
                id="jr-tags"
                type="text"
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="volatility, fees, trend"
                className="h-9 w-full rounded-md border border-border-subtle bg-obsidian-950 px-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-cyan focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={saving}
              className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-md bg-accent-purple px-4 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover disabled:opacity-60"
            >
              {saving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              {editingId !== null ? 'Update Note' : 'Save Note'}
            </button>
          </form>
        </section>

        {/* Right: Saved Notes Feed */}
        <section className="quant-panel p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative flex-1 min-w-[180px]">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search notes or signal IDs…"
                className="h-8.5 w-full rounded-md border border-border-subtle bg-obsidian-900 pl-8.5 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-accent-purple focus:outline-none"
              />
            </div>
            <select
              aria-label="Filter notes by category"
              value={dirFilter}
              onChange={(e) => setDirFilter(e.target.value)}
              className="h-8.5 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 text-xs text-slate-200"
            >
              <option value="">All Categories</option>
              <option value="OBSERVATION">Observation</option>
              <option value="BUY">BUY Setup</option>
              <option value="SELL">SELL Setup</option>
              <option value="NEUTRAL">Neutral</option>
            </select>
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-accent-purple" />
              Loading journal notes…
            </div>
          ) : entriesPage?.items?.length ? (
            <div className="mt-4 space-y-3">
              {entriesPage.items.map((entry) => (
                <article
                  key={entry.id}
                  className="rounded-lg border border-border-subtle/80 bg-obsidian-900/60 p-4 text-xs"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="font-semibold text-slate-100">{entry.title}</h4>
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${directionBadge(entry.direction)}`}
                        >
                          {entry.direction}
                        </span>
                        {entry.signal_id && (
                          <span className="quant-mono rounded border border-accent-cyan/35 bg-accent-cyan/10 px-1.5 py-0.5 text-[10px] text-accent-cyan-bright">
                            {entry.signal_id}
                          </span>
                        )}
                      </div>
                      <div className="quant-mono mt-1 text-[11px] text-slate-500">
                        Updated {fmtUtc(entry.updated_at)}
                      </div>
                    </div>

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => handleEdit(entry)}
                        aria-label={`Edit note ${entry.id}`}
                        className="rounded p-1.5 text-slate-400 hover:bg-obsidian-950 hover:text-slate-100"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(entry.id)}
                        aria-label={`Delete note ${entry.id}`}
                        className="rounded p-1.5 text-slate-400 hover:bg-obsidian-950 hover:text-red-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  <p className="mt-2.5 whitespace-pre-wrap leading-relaxed text-slate-300">
                    {entry.content}
                  </p>

                  {entry.tags?.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {entry.tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded border border-border-subtle bg-obsidian-950 px-2 py-0.5 text-[10px] text-slate-400"
                        >
                          #{tag}
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="mt-6 flex flex-col items-center justify-center rounded-lg border border-border-subtle/70 bg-obsidian-950/60 px-6 py-12 text-center">
              <BookOpen className="h-6 w-6 text-slate-500" />
              <div className="mt-3 text-sm font-medium text-slate-200">No research notes yet</div>
              <p className="mt-1 max-w-sm text-xs text-slate-400">
                Create your first observation on the left. No sample notes are fabricated
                automatically.
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
